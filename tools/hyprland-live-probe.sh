#!/bin/sh
# Run from a terminal in the installed Hyprland session as a normal user.
set -u
failures=0

check() {
    label=$1
    shift
    printf '\n%s\n' "$label"
    if "$@"; then
        printf 'PASS %s\n' "$label"
    else
        printf 'FAIL %s\n' "$label"
        failures=$((failures + 1))
    fi
}

home_session() {
    test "$(id -u)" -ne 0 &&
    test "${XDG_SESSION_TYPE-}" = wayland &&
    test -n "${WAYLAND_DISPLAY-}" &&
    test -n "${HYPRLAND_INSTANCE_SIGNATURE-}"
}

boot_from_ext4() {
    findmnt -rn -o SOURCE,FSTYPE /
    test "$(findmnt -rn -o FSTYPE /)" = ext4 &&
    test -d /sys/firmware/efi &&
    test -z "$(lsblk --noheadings --output TYPE,FSTYPE | awk '$1 == "rom" && NF > 1')"
}

clipboard() {
    wl-copy --type text/plain 'gentoo-hyprland-vm'
    test "$(wl-paste --no-newline)" = gentoo-hyprland-vm
}

audio_graph() {
    wpctl status &&
    user_units_active pipewire.service pipewire-pulse.socket wireplumber.service &&
    wpctl inspect @DEFAULT_AUDIO_SINK@ &&
    wpctl inspect @DEFAULT_AUDIO_SOURCE@
}

user_units_active() {
    for service in "$@"; do
        systemctl --user is-active "$service" || return
    done
}

session_services() {
    wants=$(systemctl --user show --property=Wants --value gentoo-hyprland-session.target) || return
    case " $wants " in
        *" gentoo-hyprland-polkit.service "*) polkit=gentoo-hyprland-polkit.service ;;
        *) polkit=hyprpolkitagent.service ;;
    esac
    user_units_active graphical-session.target gentoo-hyprland-session.target hypridle.service "$polkit" mako.service
}

compositor_version() {
    version=$(hyprctl version) || return
    printf '%s\n' "$version"
    printf '%s\n' "$version" | grep -Eq '(^|[^0-9])0\.57\.2([^0-9]|$)'
}

network_manager() {
    nmcli general status &&
    test "$(LC_ALL=C nmcli -g STATE general)" = connected
}

portal_interface() {
    busctl --user introspect org.freedesktop.portal.Desktop /org/freedesktop/portal/desktop "$1"
}

noto_font() {
    font=$(fc-match --format '%{family}' 'Noto Sans') || return
    printf '%s\n' "$font"
    test "$font" = 'Noto Sans'
}

check "Ordinary Wayland session" home_session
check "UEFI and root ext4 without mounted ISO" boot_from_ext4
check "Installed compositor version" compositor_version
check "Output and scale" hyprctl -j monitors
check "Input devices" hyprctl -j devices
check "Session services" session_services
check "Default PipeWire devices and session manager" audio_graph
check "NetworkManager state" network_manager
check "Network over HTTPS" curl --fail --silent --show-error --max-time 15 --output /dev/null https://www.gentoo.org/
check "File chooser portal interface" portal_interface org.freedesktop.portal.FileChooser
check "Screen capture portal interface" portal_interface org.freedesktop.portal.ScreenCast
check "Noto font match" noto_font
check "Wayland clipboard round-trip" clipboard
printf '\n%d probe failures\n' "$failures"
test "$failures" -eq 0
