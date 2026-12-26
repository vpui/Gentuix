#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Exercise the shared checks with fixtures only. Do not start a guest session.
set -euo pipefail
umask 077
cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")"
source ../lightdm.sh

refuses() {
    local expected=$1 message
    shift
    if message=$("$@" 2>&1); then
        echo "Unexpected acceptance by $1 ($expected)" >&2
        exit 1
    fi
    [[ $message == *"$expected"* ]] || { echo "Unexpected refusal by $1 ($message)" >&2; exit 1; }
}

# The mocks only accept the exact lookups made by the guest probes.
loginctl() {
    [[ $1 == show-session && $2 == 42 && $3 == -p && $5 == --value ]] || return 1
    case $4 in
        User) echo "$UID" ;;
        Service) echo "${service:-lightdm}" ;;
        Type) echo x11 ;;
        Active) echo "${active:-yes}" ;;
        *) return 1 ;;
    esac
}
systemctl() { [[ $* == 'is-active --quiet lightdm.service' ]]; }
grep() { [[ $* == "-Fxq user-session=$configured /etc/lightdm/lightdm.conf.d/80-gentuix.conf" ]]; }
pgrep() {
    [[ $1 == -u && $2 == "$UID" ]] || return 1
    case $3 in
        -x) [[ $4 != "${missing:-}" && " $running " == *" $4 "* ]] ;;
        -f) [[ $command_line =~ $4 ]] ;;
        *) return 1 ;;
    esac
}
pkexec() { [[ $* == '--disable-internal-agent /usr/bin/id -u' ]] && echo "${answer:-0}"; }
owner_of() {
    case $1 in
        org.freedesktop.portal.Desktop) echo :1.11 ;;
        org.freedesktop.impl.portal.desktop.gtk) echo :1.22 ;;
        org.freedesktop.impl.portal.desktop.xapp) echo :1.33 ;;
        *) return 1 ;;
    esac
}

# Entrypoints must fail before any session query outside a guest.
refuses 'Usage:' env -i PATH="$PATH" bash mate.sh baseline invalid
refuses 'graphical terminal' env -i PATH="$PATH" bash mate.sh reboot
refuses 'graphical terminal' env -i PATH="$PATH" bash ../cinnamon/cinnamon.sh polkit

select_profile mate
unset active service missing answer
XDG_SESSION_TYPE=x11
XDG_SESSION_ID=42
XDG_CURRENT_DESKTOP=MATE
DESKTOP_SESSION=/usr/share/xsessions/mate.desktop
configured=mate
running='mate-session marco mate-panel nm-applet'
command_line=/usr/libexec/polkit-mate-authentication-agent-1
check_login
active=no refuses 'active LightDM' check_login
service=sddm refuses 'active LightDM' check_login
XDG_SESSION_TYPE=wayland refuses 'MATE X11' check_login
XDG_CURRENT_DESKTOP=MATE2 refuses 'MATE X11' check_login
DESKTOP_SESSION=xfce refuses 'did not report' check_login
configured=cinnamon2d refuses 'unexpected LightDM' check_login
for process in $running; do
    missing=$process refuses "missing process $process" check_login
done
polkit_check >/dev/null
command_line=/usr/bin/other refuses 'missing MATE polkit' polkit_check
answer=1000 refuses 'unexpected UID' polkit_check

first_boot=one first_session=7 first_pid=100
step=relogin boot=one session=9 pw_pid=120
check_transition
session=7 refuses 'sign in again' check_transition
boot=two refuses 'sign in again' check_transition
pw_pid=100 refuses 'PID unchanged' check_transition
step=reboot
refuses 'boot ID unchanged' check_transition
boot=two check_transition

events=$(mktemp)
trap 'rm -f -- "$events"' EXIT
event() { echo "mc 0 1 :1.11 $1 /org/freedesktop/portal/desktop org.freedesktop.impl.portal.FileChooser OpenFile"; }
event :1.22 > "$events"
check_file_backend "$events" >/dev/null
event :1.22 >> "$events"
refuses 'one FileChooser' check_file_backend "$events"
event :1.33 > "$events"
refuses 'one FileChooser' check_file_backend "$events"

# Preserve both Cinnamon launchers and the XApp/GTK backend choice.
select_profile cinnamon
XDG_CURRENT_DESKTOP=X-Cinnamon
DESKTOP_SESSION=cinnamon2d
configured=cinnamon2d
running=cinnamon
command_line='/usr/libexec/cinnamon-session-binary --session cinnamon2d'
check_login
command_line=cinnamon-session check_login
command_line='/usr/libexec/cinnamon-session-binary --session cinnamon' refuses 'manager not found' check_login
check_file_backend "$events" >/dev/null
event org.freedesktop.impl.portal.desktop.gtk > "$events"
check_file_backend "$events" >/dev/null
echo 'PASS offline MATE and Cinnamon guest checks'
