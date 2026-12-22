#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Run in a terminal in the installed guest. Never log the full environment or bus.
set -eEuo pipefail
umask 077

fail() { printf 'FAIL Cinnamon %s\n' "$*" >&2; exit 1; }
usage() { echo 'Usage: bash cinnamon.sh baseline ROOT_UUID | file | polkit | relogin | reboot' >&2; exit 2; }
step=${1:-}
uuid_pattern='^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
case $step in
    baseline) [[ $# == 2 && ${2:-} =~ $uuid_pattern ]] || usage ;;
    file|polkit|relogin|reboot) [[ $# == 1 ]] || usage ;;
    *) usage ;;
esac
desktop=${XDG_CURRENT_DESKTOP:-}
[[ ${XDG_SESSION_TYPE:-} == x11 && :${desktop,,}: == *:x-cinnamon:* ]] ||
    fail 'requires a Cinnamon X11 session'
[[ $UID != 0 && -n ${DISPLAY:-} && -n ${DBUS_SESSION_BUS_ADDRESS:-} ]] ||
    fail 'run as the logged-in user in a graphical terminal'
[[ $(cat /sys/class/dmi/id/product_name) == VirtualBox ]] || fail 'requires the test VM'
trap 'printf "FAIL Cinnamon %s at line %s\n" "$step" "$LINENO" >&2' ERR
cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")"
sha256sum --strict --quiet -c cinnamon.sha256
session=${XDG_SESSION_ID:-$(loginctl show-user "$UID" -p Display --value)}
[[ $session =~ ^[a-zA-Z0-9_-]+$ ]]
property() { loginctl show-session "$session" -p "$1" --value; }
[[ $(property User) == "$UID" && $(property Service) == lightdm &&
   $(property Type) == x11 && $(property Active) == yes ]] || fail 'expected an active LightDM X11 login'
systemctl is-active --quiet lightdm.service
grep -Fxq 'user-session=cinnamon2d' /etc/lightdm/lightdm.conf.d/80-gentuix.conf
selected=${DESKTOP_SESSION:-${GDMSESSION:-}}
[[ ${selected##*/} == cinnamon2d || ${selected##*/} == cinnamon2d.desktop ]] ||
    fail 'LightDM did not report the Cinnamon software-rendering session'
pgrep -u "$UID" -x cinnamon >/dev/null
# Gentoo's launcher execs the libexec binary after selecting the session.
session_cmd='^((/usr/bin/)?cinnamon-session|/usr/libexec/cinnamon-session-binary --session cinnamon2d)([[:space:]]|$)'
pgrep -u "$UID" -f "$session_cmd" >/dev/null || fail 'Cinnamon session manager not found'
boot=$(cat /proc/sys/kernel/random/boot_id)
uuid=$(findmnt -rn -o UUID /)
[[ $boot =~ $uuid_pattern && $uuid =~ $uuid_pattern && $(findmnt -rn -o FSTYPE /) == ext4 ]]
state="$HOME/.gentuix-cinnamon-qa"
if [[ $step == baseline ]]; then
    [[ $uuid == "$2" ]] || fail 'root differs from the installer format log'
    [[ ! -e $state && ! -L $state ]] || fail 'use a fresh test home for a new baseline'
else
    [[ -d $state && ! -L $state && -O $state ]]
    (cd -P -- "$state" && sha256sum --strict --quiet -c persist.sha256)
    read -r root first_boot first_session first_pid < "$state/first"
    [[ $root == "$uuid" ]] || fail 'root changed since baseline'
fi
printf 'CINNAMON step=%s root=%s boot=%s session=%s\n' "$step" "$uuid" "$boot" "$session"

check_desktop() {
    local status sink app unit
    for app in gnome-terminal nemo cinnamon-screensaver-command; do command -v "$app" >/dev/null; done
    systemctl is-active --quiet NetworkManager.service
    LC_ALL=C nmcli -t -f TYPE,STATE device status | grep -Fx 'ethernet:connected'
    status=$(curl -q --proto =https --proto-redir =https -L --max-time 25 -fsS -o /dev/null -w '%{http_code}' https://www.gentoo.org/)
    [[ $status == 200 ]]
    echo 'PASS NetworkManager and HTTPS'
    grep -Fxq 'default=xapp;gtk' /etc/xdg-desktop-portal/x-cinnamon-portals.conf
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
    printf 'CINNAMON PipeWire PID=%s\n' "$pw_pid"
    timeout 25s python3 -B ../lxqt/audio.py
}

# Query existing name owners without activating either candidate backend.
owner_of() {
    busctl --user --timeout=5s call org.freedesktop.DBus /org/freedesktop/DBus \
        org.freedesktop.DBus GetNameOwner s "$1" 2>/dev/null |
        awk '/^s ":[0-9]+\.[0-9]+"$/ {gsub(/"/,"",$2); print $2}'
}

file_check() (
    local tmp flags rule monitor front backend owner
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
    front=$(owner_of org.freedesktop.portal.Desktop)
    [[ -n $front ]]
    for backend in xapp gtk; do
        owner=$(owner_of "org.freedesktop.impl.portal.desktop.$backend") || continue
        [[ -n $owner ]] || continue
        if awk -v src="$front" -v dst="$owner" -v name="org.freedesktop.impl.portal.desktop.$backend" '
            $1=="mc" && $4==src && $6=="/org/freedesktop/portal/desktop" &&
            $7=="org.freedesktop.impl.portal.FileChooser" && $8=="OpenFile" {
                calls++; if ($5==dst || $5==name) matched++
            }
            END {exit !(calls==1 && matched==1)}' "$tmp/events"; then
            echo "PASS FileChooser backend=$backend"
            exit 0
        fi
    done
    fail 'could not confirm one FileChooser request via XApp or GTK'
)

case $step in
    baseline)
        check_desktop
        mkdir -m 700 -- "$state"
        (cd -P -- "$state"
         printf '%s %s %s %s\n' "$uuid" "$boot" "$session" "$pw_pid" > first
         printf 'Gentuix Cinnamon %s\n' "$uuid" > portal-file.txt
         sha256sum first portal-file.txt > persist.sha256)
        ;;
    file) file_check ;;
    polkit)
        result=$(pkexec --disable-internal-agent /usr/bin/id -u)
        [[ $result == 0 ]]
        echo 'PASS pkexec returned UID 0 with its text agent disabled'
        ;;
    relogin)
        [[ $boot == "$first_boot" && $session != "$first_session" ]] ||
            fail 'log out and sign in again during the same boot'
        check_desktop
        [[ $pw_pid != "$first_pid" ]] || fail 'PipeWire PID unchanged after logout'
        ;;
    reboot)
        [[ $boot != "$first_boot" ]] || fail 'boot ID unchanged'
        check_desktop
        ;;
esac
printf 'QA_STEP_OK cinnamon %s\n' "$step"
