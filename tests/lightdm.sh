# SPDX-License-Identifier: GPL-2.0-or-later
# Shared by the Cinnamon and MATE guest probes. The entry points verify this
# helper before sourcing it. Never log the full environment or session bus.

fail() { printf 'FAIL %s %s\n' "$label" "$*" >&2; exit 1; }
usage() {
    echo "Usage: bash $profile.sh baseline ROOT_UUID | file | polkit | relogin | reboot" >&2
    exit 2
}

select_profile() {
    profile=$1
    case $profile in
        mate)
            label=MATE
            desktop_id=mate
            selected_session=mate
            backends=(gtk)
            tools=(mate-terminal caja mate-screensaver-command)
            processes=(mate-session marco mate-panel nm-applet)
            ;;
        cinnamon)
            label=Cinnamon
            desktop_id=x-cinnamon
            selected_session=cinnamon2d
            backends=(xapp gtk)
            tools=(gnome-terminal nemo cinnamon-screensaver-command)
            processes=(cinnamon)
            ;;
        *) echo "Unsupported LightDM profile" >&2; exit 2 ;;
    esac
}

property() { loginctl show-session "$session" -p "$1" --value; }

check_login() {
    local desktop=${XDG_CURRENT_DESKTOP:-} selected=${DESKTOP_SESSION:-${GDMSESSION:-}} app session_cmd
    [[ ${XDG_SESSION_TYPE:-} == x11 && :${desktop,,}: == *:"$desktop_id":* ]] ||
        fail "requires a $label X11 session"
    session=${XDG_SESSION_ID:-$(loginctl show-user "$UID" -p Display --value)}
    [[ $session =~ ^[a-zA-Z0-9_-]+$ ]] || fail 'invalid login session'
    [[ $(property User) == "$UID" && $(property Service) == lightdm &&
       $(property Type) == x11 && $(property Active) == yes ]] || fail 'expected an active LightDM X11 login'
    systemctl is-active --quiet lightdm.service || fail 'LightDM is inactive'
    grep -Fxq "user-session=$selected_session" /etc/lightdm/lightdm.conf.d/80-gentuix.conf ||
        fail 'unexpected LightDM configuration'
    [[ ${selected##*/} == "$selected_session" || ${selected##*/} == "$selected_session.desktop" ]] ||
        fail "LightDM did not report the $selected_session session"
    for app in "${processes[@]}"; do
        pgrep -u "$UID" -x "$app" >/dev/null || fail "missing process $app"
    done
    if [[ $profile == cinnamon ]]; then
        # Gentoo's launcher execs the libexec binary after selecting the session.
        session_cmd='^((/usr/bin/)?cinnamon-session|/usr/libexec/cinnamon-session-binary --session cinnamon2d)([[:space:]]|$)'
        pgrep -u "$UID" -f "$session_cmd" >/dev/null || fail 'Cinnamon session manager not found'
    fi
}

check_desktop() {
    local status sink app unit preferred
    for app in "${tools[@]}"; do command -v "$app" >/dev/null || fail "missing command $app"; done
    systemctl is-active --quiet NetworkManager.service
    LC_ALL=C nmcli -t -f TYPE,STATE device status | grep -Fx 'ethernet:connected'
    status=$(curl -q --proto =https --proto-redir =https -L --max-time 25 -fsS -o /dev/null -w '%{http_code}' https://www.gentoo.org/)
    [[ $status == 200 ]]
    echo 'PASS NetworkManager and HTTPS'
    preferred=$(IFS=';'; echo "${backends[*]}")
    grep -Fxq "default=$preferred" "/etc/xdg-desktop-portal/$desktop_id-portals.conf"
    busctl --user --timeout=12s call org.freedesktop.portal.Desktop /org/freedesktop/portal/desktop \
        org.freedesktop.portal.Settings ReadAll as 0 >/dev/null
    echo 'PASS portal configuration and Settings.ReadAll'
    sink=$(pactl get-default-sink)
    [[ $sink == alsa_output.* ]] || fail 'expected an ALSA output in the guest'
    for unit in pipewire pipewire-pulse wireplumber; do
        systemctl --user is-active --quiet "$unit.service"
    done
    pw_pid=$(systemctl --user show -p MainPID --value pipewire.service)
    [[ $pw_pid =~ ^[1-9][0-9]*$ ]]
    printf '%s PipeWire PID=%s\n' "${profile^^}" "$pw_pid"
    timeout 25s python3 -B ../lxqt/audio.py
}

# Query existing name owners without activating any candidate backend.
owner_of() {
    busctl --user --timeout=5s call org.freedesktop.DBus /org/freedesktop/DBus \
        org.freedesktop.DBus GetNameOwner s "$1" 2>/dev/null |
        awk '/^s ":[0-9]+\.[0-9]+"$/ {gsub(/"/,"",$2); print $2}'
}

check_file_backend() {
    local front backend owner
    front=$(owner_of org.freedesktop.portal.Desktop)
    [[ -n $front ]] || fail 'portal frontend has no owner'
    for backend in "${backends[@]}"; do
        owner=$(owner_of "org.freedesktop.impl.portal.desktop.$backend") || continue
        [[ -n $owner ]] || continue
        if awk -v src="$front" -v dst="$owner" -v name="org.freedesktop.impl.portal.desktop.$backend" '
            $1=="mc" && $4==src && $6=="/org/freedesktop/portal/desktop" &&
            $7=="org.freedesktop.impl.portal.FileChooser" && $8=="OpenFile" {
                calls++; if ($5==dst || $5==name) matched++
            }
            END {exit !(calls==1 && matched==1)}' "$1"; then
            echo "PASS FileChooser backend=$backend"
            return 0
        fi
    done
    fail "could not confirm one FileChooser request via ${backends[*]}"
}

file_check() (
    local tmp flags rule monitor
    tmp=$(mktemp -d "$state/portal.XXXXXXXX")
    trap 'if [[ -n ${monitor:-} ]]; then kill "$monitor" 2>/dev/null || true; fi
          rm -f -- "$tmp/probe" "$tmp/events"
          rmdir -- "$tmp"' EXIT
    flags=$(pkg-config --cflags --libs gio-2.0)
    cc -Wall -Wextra -O2 ../lxqt/portal.c $flags -o "$tmp/probe"
    rule="type='method_call',interface='org.freedesktop.impl.portal.FileChooser',member='OpenFile'"
    stdbuf -oL dbus-monitor --session --profile "$rule" > "$tmp/events" &
    monitor=$!
    sleep 1
    kill -0 "$monitor"
    "$tmp/probe" "$state/portal-file.txt"
    check_file_backend "$tmp/events"
)

polkit_check() {
    local result
    if [[ $profile == mate ]]; then
        # The executable name exceeds Linux's short process name limit.
        pgrep -u "$UID" -f '^(/usr/libexec/)?polkit-mate-authentication-agent-1([[:space:]]|$)' >/dev/null ||
            fail 'missing MATE polkit agent'
    fi
    result=$(pkexec --disable-internal-agent /usr/bin/id -u) || fail 'graphical authorization failed'
    [[ $result == 0 ]] || fail 'unexpected UID from pkexec'
    echo 'PASS pkexec returned UID 0 with its text agent disabled'
}

check_transition() {
    case $step in
        relogin)
            [[ $boot == "$first_boot" && $session != "$first_session" ]] ||
                fail 'log out and sign in again during the same boot'
            [[ $pw_pid != "$first_pid" ]] || fail 'PipeWire PID unchanged after logout'
            ;;
        reboot) [[ $boot != "$first_boot" ]] || fail 'boot ID unchanged' ;;
    esac
}

run_probe() {
    select_profile "$1"
    shift
    step=${1:-}
    local uuid_pattern='^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
    case $step in
        baseline) [[ $# == 2 && ${2:-} =~ $uuid_pattern ]] || usage ;;
        file|polkit|relogin|reboot) [[ $# == 1 ]] || usage ;;
        *) usage ;;
    esac
    [[ $UID != 0 && -n ${DISPLAY:-} && -n ${DBUS_SESSION_BUS_ADDRESS:-} ]] ||
        fail 'run as the logged-in user in a graphical terminal'
    [[ $(cat /sys/class/dmi/id/product_name) == VirtualBox ]] || fail 'requires the test VM'
    trap 'printf "FAIL %s %s at line %s\n" "$label" "$step" "$LINENO" >&2' ERR
    check_login
    boot=$(cat /proc/sys/kernel/random/boot_id)
    uuid=$(findmnt -rn -o UUID /)
    [[ $boot =~ $uuid_pattern && $uuid =~ $uuid_pattern && $(findmnt -rn -o FSTYPE /) == ext4 ]]
    state="$HOME/.gentuix-$profile-qa"
    if [[ $step == baseline ]]; then
        [[ $uuid == "$2" ]] || fail 'root differs from the installer format log'
        [[ ! -e $state && ! -L $state ]] || fail 'use a fresh test home for a new baseline'
    else
        [[ -d $state && ! -L $state && -O $state ]]
        (cd -P -- "$state" && sha256sum --strict --quiet -c persist.sha256)
        read -r root first_boot first_session first_pid < "$state/first"
        [[ $root == "$uuid" ]] || fail 'root changed since baseline'
    fi
    printf '%s step=%s root=%s boot=%s session=%s\n' "${profile^^}" "$step" "$uuid" "$boot" "$session"
    case $step in
        baseline)
            check_desktop
            mkdir -m 700 -- "$state"
            (cd -P -- "$state"
             printf '%s %s %s %s\n' "$uuid" "$boot" "$session" "$pw_pid" > first
             printf 'Gentuix %s %s\n' "$label" "$uuid" > portal-file.txt
             sha256sum first portal-file.txt > persist.sha256)
            ;;
        file) file_check ;;
        polkit) polkit_check ;;
        relogin|reboot)
            check_desktop
            check_transition
            ;;
    esac
    printf 'QA_STEP_OK %s %s\n' "$profile" "$step"
}
