#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Test only the installed system. Runs from QTerminal in the target LXQt session.
set -eEuo pipefail
umask 077
cd -P -- "$HOME/gentuix-qa"
[[ $PWD == "$HOME/gentuix-qa" && -O . && $UID == 1000 && $(id -un) == lxqtqa ]]
export TMPDIR="$PWD" PYTHONDONTWRITEBYTECODE=1
step=${1:?choose init, baseline, file, polkit, logout, relogin or reboot}
case "$step" in
    init) test "$#" -eq 3; label=init ;;
    baseline|file|polkit|logout|relogin|reboot) test "$#" -eq 2; label=$2 ;;
    *) exit 2 ;;
esac
[[ $label =~ ^[a-z0-9-]{1,28}$ && -c /dev/ttyS0 ]]
sha256sum --strict --quiet -c lxqt.sha256
sudo -n true
session=${XDG_SESSION_ID:-$(loginctl show-user "$UID" -p Display --value)}
boot=$(cat /proc/sys/kernel/random/boot_id)
[[ $session =~ ^[a-zA-Z0-9_-]+$ && $boot =~ ^[0-9a-f-]{36}$ ]]
log=$(mktemp "./$step-$label.XXXXXXXX")
printf 'QA_LXQT_BEGIN step=%s label=%s session=%s boot=%s\n' "$step" "$label" "$session" "$boot" | sudo -n tee /dev/ttyS0
exec > >(tee "$log" | sudo -n tee /dev/ttyS0) 2>&1
trap 'printf "FAIL LXQT step=%s label=%s line=%s\n" "$step" "$label" "$LINENO"' ERR
date -Iseconds
test "$(ps -p 1 -o comm=)" = systemd
test "$(loginctl show-session "$session" -p User --value)" = "$UID"
test "$(loginctl show-session "$session" -p Service --value)" = sddm
test "$(loginctl show-session "$session" -p Type --value)" = x11
test "$(loginctl show-session "$session" -p Active --value)" = yes
test "${XDG_SESSION_TYPE:-}" = x11
desktop=${XDG_CURRENT_DESKTOP:-}
[[ :${desktop,,}: == *:lxqt:* ]]
test "$(findmnt -rn -o FSTYPE /)" = ext4
uuid=$(findmnt -rn -o UUID /)
test -n "$uuid"
mod=/usr/lib64/pipewire-0.3/libpipewire-module-x11-bell.so

if [[ $step == init ]]; then
    [[ $2 =~ ^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$ && $3 =~ ^[a-f0-9]{64}$ ]]
    test "$2" = "$uuid"
    printf '%s  %s\n' "$3" "$mod" | sha256sum --strict -c
    if [[ -f persist.sha256 ]]; then
        sha256sum --strict -c persist.sha256
        test "$(cat root-uuid)" = "$2"
        test "$(cat module-sha)" = "$3"
        test "$(cat first-boot)" = "$boot"
    else
        ( set -o noclobber
          echo "$2" > root-uuid
          echo "$3" > module-sha
          echo "$boot" > first-boot
          echo "Gentuix LXQt $uuid" > portal-file.txt
          sha256sum root-uuid module-sha first-boot portal-file.txt > persist.sha256 )
    fi
fi
sha256sum --strict -c persist.sha256
test "$(cat root-uuid)" = "$uuid"
expected=$(cat module-sha)
[[ $expected =~ ^[a-f0-9]{64}$ ]]
printf 'LXQT_USER=%s DESKTOP=%s SESSION=%s ROOT=%s KERNEL=%s\n' "$(id -un)" "$desktop" "$session" "$uuid" "$(uname -r)"

audio() {
    local sink path patch
    sink=$(pactl get-default-sink)
    echo "LXQT_SINK=$sink"
    [[ $sink == alsa_output.* ]]
    for unit in pipewire pipewire-pulse wireplumber; do
        systemctl --user is-active --quiet "$unit"
        echo "PASS $unit"
    done
    pw_pid=$(systemctl --user show -p MainPID --value pipewire.service)
    [[ $pw_pid =~ ^[1-9][0-9]*$ ]]
    echo "LXQT_PIPEWIRE_PID=$pw_pid"
    patch=/etc/portage/patches/media-video/pipewire-1.6.9/x11-bell-idempotent.patch
    for path in /etc/portage/patches /etc/portage/patches/media-video "${patch%/*}"; do
        [[ ! -L $path && -d $path && $(stat -c '%u:%g:%a' "$path") == 0:0:755 ]]
    done
    [[ ! -L $patch && -f $patch && $(stat -c '%u:%g:%a' "$patch") == 0:0:644 ]]
    printf '47716e4142d428106f3cef4f3b4641a51dd71b2bd9ca21dd5882c0566968c0f3  %s\n' "$patch" | sha256sum --strict -c
    sudo -n runuser -u portage -- test -r "$patch"
    printf '%s  %s\n' "$expected" "$mod" | sha256sum --strict -c
    sha256sum "$mod"
    awk -v file="$mod" '$2 ~ /x/ && $6 == file && NF == 6 {present=1} END{exit !present}' "/proc/$pw_pid/maps"
    echo "PASS loaded PipeWire module matches prepared build"
    timeout 25s python3 -B audio.py
}

# Query the actual journal for this boot or a cursor interval. Never print
# unfiltered messages, sudo arguments, network profiles or environment data.
journal_check() {
    local records
    records=$(sudo -n journalctl -q --no-pager -o cat "$@" _COMM=pipewire + _COMM=pipewire-pulse + _COMM=systemd + _TRANSPORT=kernel + SYSLOG_IDENTIFIER=systemd-coredump)
    test -n "$records"
    printf 'X11 bell callbacks %s\n' "$(grep -ic 'x11-bell.*error handler called' <<< "$records" || true)"
    if grep -Eiq 'segfault|dumped core|core-dump|kernel panic|general protection fault|sigsegv|status=11/SEGV|Oops:|BUG:|pipewire.*failed with result' <<< "$records"; then
        echo 'FAIL inspect this boot journal locally for crashes'
        return 1
    fi
    echo 'PASS no crash signatures in journal'
}

baseline() {
    local code interfaces
    systemctl is-active --quiet sddm
    loginctl show-session "$session" -p State -p Type -p Service -p Desktop
    test "$(timedatectl show -p Timezone --value)" = Europe/Warsaw
    grep -Fxq 'LANG=pl_PL.UTF-8' /etc/locale.conf
    echo 'PASS SDDM X11 and system locale'
    for process in lxqt-session lxqt-panel openbox xscreensaver nm-applet; do
        pgrep -u "$UID" -x "$process" >/dev/null
        echo "PASS $process"
    done
    pgrep -u "$UID" -f '^(/usr/bin/)?lxqt-policykit-agent( |$)' >/dev/null
    echo 'PASS LXQt polkit process'
    for app in pcmanfm-qt qterminal xscreensaver-command; do command -v "$app"; done
    systemctl is-active --quiet NetworkManager
    LC_ALL=C nmcli -t -f TYPE,STATE device status | grep -Fx 'ethernet:connected'
    code=$(curl -q --proto =https --max-time 25 -fsS -o /dev/null -w '%{http_code}' https://www.gentoo.org/)
    echo "HTTPS $code"
    test "$code" = 200
    echo 'PASS NetworkManager ethernet and HTTPS'
    grep -Fx 'default=gtk' /etc/xdg/xdg-desktop-portal/portals.conf
    grep -Fx 'org.freedesktop.impl.portal.FileChooser=lxqt;gtk' /etc/xdg/xdg-desktop-portal/portals.conf
    # Exercise frontend and fallback without forcing activation of LXQt FileChooser.
    for backend in org.freedesktop.portal.Desktop org.freedesktop.impl.portal.desktop.gtk; do
        if [[ $backend == org.freedesktop.portal.Desktop ]]; then
            interface=org.freedesktop.portal.Settings
        else
            interface=org.freedesktop.impl.portal.Settings
        fi
        busctl --user --timeout=12s call "$backend" /org/freedesktop/portal/desktop "$interface" ReadAll as 0 >/dev/null
        echo "PASS $backend Settings.ReadAll"
    done
    interfaces=$(gdbus introspect --session --dest org.freedesktop.portal.Desktop --object-path /org/freedesktop/portal/desktop)
    grep -Fq org.freedesktop.portal.FileChooser <<< "$interfaces"
    echo 'PASS FileChooser API'
    audio
    journal_check -b 0
}

file_check() {
    local front backend owner rule tmp
    tmp=$(mktemp "./portal-$label.XXXXXXXX")
    rule="type='method_call',interface='org.freedesktop.impl.portal.FileChooser',member='OpenFile'"
    stdbuf -oL dbus-monitor --session --profile "$rule" > "$tmp" 2>&1 &
    monitor=$!
    trap 'kill "$monitor" 2>/dev/null || true' EXIT
    sleep 1
    kill -0 "$monitor"
    ./portal-probe "$PWD/portal-file.txt"
    front=$(owner_of org.freedesktop.portal.Desktop)
    backend=$(owner_of org.freedesktop.impl.portal.desktop.lxqt)
    [[ $front =~ ^:[0-9]+[.][0-9]+$ && $backend =~ ^:[0-9]+[.][0-9]+$ ]]
    printf 'LXQT_FILECHOOSER frontend=%s backend=%s\n' "$front" "$backend"
    # dbus-monitor --profile reports sender and destination in fields 4 and 5.
    awk -v src="$front" -v dst="$backend" '
        $1=="mc" && $4==src && ($5==dst || $5=="org.freedesktop.impl.portal.desktop.lxqt") &&
        $6=="/org/freedesktop/portal/desktop" && $7=="org.freedesktop.impl.portal.FileChooser" &&
        $8=="OpenFile" {print; ok++}
        END{exit ok!=1}' "$tmp"
    echo 'PASS user selected test bytes via native LXQt FileChooser'
}

owner_of() {
    busctl --user call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus GetNameOwner s "$1" |
        awk '/^s ":[0-9]+\.[0-9]+"$/ {gsub(/"/,"",$2); print $2}'
}

case "$step" in
    init)
        flags=$(pkg-config --cflags --libs gio-2.0)
        cc -Wall -Wextra -O2 portal.c $flags -o portal-probe
        sha256sum portal-probe > portal-bin.sha256
        ;;
    baseline) baseline ;;
    reboot)
        test "$boot" != "$(cat first-boot)"
        journal_check -b -1
        baseline
        ;;
    file)
        sha256sum --strict -c portal-bin.sha256
        file_check
        ;;
    polkit)
        pgrep -u "$UID" -f '^(/usr/bin/)?lxqt-policykit-agent( |$)' >/dev/null
        result=$(pkexec --disable-internal-agent /usr/bin/id -u)
        test "$result" = 0
        echo "PASS graphical pkexec UID=$result"
        ;;
    logout)
        audio
        cursor=$(sudo -n journalctl -b -n1 --show-cursor -q | sed -n 's/^-- cursor: //p')
        [[ -n $cursor ]]
        ( set -o noclobber
          printf '%s\n' "$boot" "$session" "$pw_pid" "$cursor" > "before-$label" )
        echo "QA_LXQT_LOGOUT_REQUEST $label"
        lxqt-leave --logout
        exit 0
        ;;
    relogin)
        mapfile -t before < "before-$label"
        [[ ${#before[@]} == 4 && $boot == "${before[0]}" && $session != "${before[1]}" ]]
        baseline
        test "$pw_pid" != "${before[2]}"
        journal_check -b 0 --after-cursor="${before[3]}"
        printf 'SDDM session %s -> %s, PipeWire PID %s -> %s\n' "${before[1]}" "$session" "${before[2]}" "$pw_pid"
        ;;
esac
echo "QA_STEP_OK lxqt $step $label"
