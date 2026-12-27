# SPDX-License-Identifier: GPL-2.0-or-later
"""Profiles assembled online by the reference preparer."""

from typing import NamedTuple

from reference_hardware import HARDWARE_PROFILES


CONSOLE_PROFILE = "default/linux/amd64/23.0/desktop/systemd"
OPENRC_CONSOLE_PROFILE = "default/linux/amd64/23.0/desktop"
OPENRC_CONSOLE_NETWORK = "=net-misc/dhcpcd-10.5.2"
OPENRC_CONSOLE_FILES = {
    "etc/inittab", "etc/conf.d/keymaps", "etc/init.d/dhcpcd", "etc/init.d/keymaps",
    "usr/bin/init", "usr/bin/openrc-run", "usr/bin/rc-update", "usr/bin/dhcpcd",
}
LIGHTDM_VARIANT = "lightdm-x11-vmsvga"
LIGHTDM_ROOTS = ("=x11-misc/lightdm-1.32.0-r5", "=x11-misc/lightdm-gtk-greeter-2.0.9-r1")
LIGHTDM_SOURCE_ATOMS = {
    "acct-group/lightdm-0-r2", "acct-user/lightdm-0-r1", "x11-base/xorg-drivers-21.1-r2",
    "x11-misc/lightdm-1.32.0-r5", "x11-misc/lightdm-gtk-greeter-2.0.9-r1",
}
LIGHTDM_SESSION_FILES = {
    "etc/pam.d/lightdm", "usr/bin/lightdm", "usr/bin/lightdm-gtk-greeter",
    "usr/share/xgreeters/lightdm-gtk-greeter.desktop",
}
POLKIT_ADMIN_RULE_PATH = "etc/polkit-1/rules.d/49-gentoo-installer-wheel.rules"
POLKIT_ADMIN_RULE = """// Match the installer administrator group's PAM identity.
polkit.addAdminRule(function(action, subject) {
    return ["unix-group:wheel"];
});
"""

PLASMA_PROFILE = "default/linux/amd64/23.0/desktop/plasma/systemd"
PLASMA_VARIANT = "sddm-wayland-vmsvga"
PIPEWIRE_PACKAGE = "media-video/pipewire"
PIPEWIRE_BELL_ATOM = f"={PIPEWIRE_PACKAGE}-1.6.9"
PIPEWIRE_BELL_REVISION = "dc117ab7ea0711334b5fe4c3f7db409b3a962985"
PIPEWIRE_BELL_SHA256 = "47716e4142d428106f3cef4f3b4641a51dd71b2bd9ca21dd5882c0566968c0f3"
PIPEWIRE_BELL_FILE = "x11-bell-idempotent.patch"
PIPEWIRE_BELL_PATCH_DIRS = (
    "etc/portage/patches",
    "etc/portage/patches/media-video",
    f"etc/portage/patches/{PIPEWIRE_BELL_ATOM[1:]}",
)
PIPEWIRE_BELL_TARGET = f"{PIPEWIRE_BELL_PATCH_DIRS[-1]}/{PIPEWIRE_BELL_FILE}"
PIPEWIRE_BELL_DESKTOPS = frozenset({"plasma", "lxqt"})

PLASMA_ROOTS = (
    "=kde-plasma/plasma-meta-6.7.6", "=kde-plasma/kwin-6.7.6-r1", "=kde-plasma/plasma-workspace-6.7.6-r1",
    "kde-apps/dolphin", "kde-apps/konsole",
    PIPEWIRE_BELL_ATOM, "media-video/wireplumber", "media-fonts/noto",
)
PLASMA_USE = (
    "kde-plasma/plasma-meta systemd -elogind display-manager sddm networkmanager bluetooth pulseaudio xwayland\n"
    "media-video/pipewire X sound-server\n"
)
PLASMA_SOURCE_ATOMS = {
    "dev-python/pyinotify-0.9.6-r1", "dev-python/python-linux-procfs-0.7.4",
    "dev-python/pyudev-0.24.5", "dev-python/six-1.17.0", "kde-frameworks/breeze-icons-6.31.0",
    "kde-frameworks/kcoreaddons-6.31.0",
    "kde-frameworks/ki18n-6.31.0",
    "kde-plasma/kglobalacceld-6.7.6", "kde-plasma/kwin-6.7.6-r1", "kde-plasma/plasma-meta-6.7.6",
    "kde-plasma/plasma-workspace-6.7.6-r1", "kde-plasma/print-manager-6.7.6",
    "sys-apps/ethtool-7.0", "sys-apps/tuned-2.27.0-r2", "sys-power/switcheroo-control-3.0",
    "x11-base/xorg-drivers-21.1-r2", PIPEWIRE_BELL_ATOM[1:],
}
PLASMA_SESSION_FILES = {
    "usr/bin/sddm", "usr/bin/kwin_wayland", "usr/bin/plasmashell", "usr/bin/startplasma-wayland",
    "usr/bin/konsole", "usr/bin/dolphin", "usr/bin/wpctl", "usr/share/wayland-sessions/plasma.desktop",
    "usr/share/xdg-desktop-portal/portals/kde.portal", "usr/lib/systemd/user/pipewire.socket",
    "usr/lib/systemd/user/pipewire-pulse.socket", "usr/lib/systemd/user/wireplumber.service",
}


GNOME_PROFILE = "default/linux/amd64/23.0/desktop/gnome/systemd"
GNOME_VARIANT = "gdm-wayland-vmsvga"
GNOME_ROOTS = (
    "=gnome-base/gnome-48.0", "=gnome-base/gnome-shell-50.6", "=x11-wm/mutter-50.6",
    "=gnome-base/gdm-50.3-r2", "=gui-libs/gtk-4.22.5-r1:4", "sys-apps/xdg-desktop-portal-gnome",
    "media-video/pipewire",
    "media-video/wireplumber", "media-fonts/noto",
)
GNOME_USE = (
    "gnome-base/gnome -classic -extras\n"
    "media-video/pipewire sound-server\n"
    "=net-libs/ngtcp2-1.25.0 gnutls\n"
)
GNOME_SOURCE_ATOMS = {
    "dev-util/sysprof-50.0-r1", "gnome-base/gnome-48.0", "gui-apps/gnome-console-50.0",
    "gui-libs/vte-0.84.1", "x11-base/xorg-drivers-21.1-r2",
}
GNOME_SESSION_FILES = {
    "usr/bin/dconf", "usr/bin/gnome-shell", "usr/bin/gnome-session", "usr/bin/kgx", "usr/bin/nautilus", "usr/bin/wpctl",
    "usr/share/wayland-sessions/gnome.desktop", "usr/share/xdg-desktop-portal/portals/gnome.portal",
    "usr/lib/systemd/user/xdg-desktop-portal-gnome.service", "usr/lib/systemd/user/pipewire.socket",
    "usr/lib/systemd/user/pipewire-pulse.socket", "usr/lib/systemd/user/wireplumber.service",
}


XFCE_ROOTS = (
    "=xfce-base/xfce4-meta-4.20", *LIGHTDM_ROOTS,
    "xfce-extra/xfce4-screensaver", "gnome-extra/polkit-gnome", "gnome-extra/nm-applet", "net-misc/networkmanager",
    "sys-apps/xdg-desktop-portal-gtk", "media-video/pipewire", "media-video/wireplumber", "media-fonts/noto",
)
XFCE_USE = (
    "xfce-base/xfce4-meta -cdr editor pulseaudio upower\n"
    "xfce-extra/xfce4-screensaver X locking pam systemd\n"
    "x11-misc/lightdm X non-root systemd\n"
    "media-video/pipewire sound-server\n"
    "=dev-libs/libdbusmenu-16.04.0-r4 gtk3\n"
)
XFCE_SOURCE_ATOMS = LIGHTDM_SOURCE_ATOMS | {
    "app-editors/mousepad-0.7.0", "xfce-base/thunar-4.20.10",
    "xfce-base/tumbler-4.20.2", "xfce-base/xfce4-meta-4.20", "xfce-base/xfce4-panel-4.20.8", "xfce-base/xfce4-settings-4.20.5",
}
XFCE_SESSION_FILES = LIGHTDM_SESSION_FILES | {
    "etc/xdg/autostart/polkit-gnome-authentication-agent-1.desktop",
    "usr/libexec/polkit-gnome-authentication-agent-1",
    "usr/bin/xfce4-session", "usr/bin/xfce4-panel", "usr/bin/xfwm4",
    "usr/bin/xfce4-screensaver", "usr/bin/xfce4-terminal", "usr/bin/wpctl",
    "usr/share/xsessions/xfce.desktop",
    "usr/share/xdg-desktop-portal/portals/gtk.portal", "usr/lib/systemd/user/pipewire.socket",
    "usr/lib/systemd/user/pipewire-pulse.socket", "usr/lib/systemd/user/wireplumber.service",
}


LXQT_VARIANT = "sddm-x11-openbox-vmsvga"
LXQT_ROOTS = (
    "=lxqt-base/lxqt-meta-2.4.0", "=x11-wm/openbox-3.6.1-r11", "=x11-misc/xscreensaver-6.12-r2",
    "gnome-extra/nm-applet", "net-misc/networkmanager", "sys-apps/xdg-desktop-portal-gtk",
    PIPEWIRE_BELL_ATOM, "media-video/wireplumber", "media-fonts/noto",
)
LXQT_USE = (
    # nm-applet uses XEmbed on this X11 profile. StatusNotifier alone cannot show it.
    "lxqt-base/lxqt-panel tray statusnotifier pulseaudio volume\n"
    "lxqt-base/lxqt-meta -wayland -window-manager powermanagement\n"
    "x11-misc/xscreensaver X locking pam systemd -wayland\n"
    "media-video/pipewire X sound-server\n"
)
LXQT_SOURCE_ATOMS = {
    # Stable amd64 versions from the LXQt plan at Gentoo 0695056.
    "dev-libs/libqtxdg-4.4.0", "kde-frameworks/breeze-icons-6.31.0",
    "kde-frameworks/kconfig-6.31.0", "kde-frameworks/kidletime-6.31.0",
    "kde-frameworks/solid-6.31.0", "kde-plasma/layer-shell-qt-6.7.6",
    "kde-plasma/libkscreen-6.7.6", "lxqt-base/lxqt-meta-2.4.0",
    "lxqt-base/lxqt-panel-2.4.1-r2", "lxqt-base/lxqt-powermanagement-2.4.0",
    "lxqt-base/lxqt-qtplugin-2.4.0", "net-libs/nghttp2-1.70.0",
    "x11-apps/xwininfo-1.1.7", "x11-base/xorg-drivers-21.1-r2",
    "x11-libs/libfm-qt-2.4.0", "x11-libs/xcb-util-errors-1.0.1-r2",
    "x11-misc/screengrab-3.2.0-r2", "x11-misc/xscreensaver-6.12-r2",
    "x11-terms/qterminal-2.4.0", PIPEWIRE_BELL_ATOM[1:],
}
# x11-wm/openbox-3.6.1-r11. Recheck Super+E when updating the package.
LXQT_OPENBOX_STOCK = "etc/xdg/openbox/rc.xml"
LXQT_OPENBOX_TEMPLATE = "etc/skel/.config/openbox/rc.xml"
LXQT_OPENBOX_STOCK_SHA256 = "506a6decede8ea916462d2bae63ac572e1beca6626666cf3f220a8f2a7b07e2a"
LXQT_OPENBOX_SHA256 = "8b3a91d721c1d72a4c97c4f166a836744f8a239c755f58b64dadec9458f450c2"
LXQT_SESSION_FILES = {
    LXQT_OPENBOX_STOCK, LXQT_OPENBOX_TEMPLATE,
    "etc/pam.d/xscreensaver", "etc/xdg/autostart/lxqt-xscreensaver-autostart.desktop",
    "etc/xdg/autostart/lxqt-policykit-agent.desktop", "usr/bin/lxqt-session", "usr/bin/lxqt-policykit-agent",
    "usr/bin/lxqt-panel", "usr/bin/nm-applet", "usr/share/xdg-desktop-portal/portals/gtk.portal",
    "usr/bin/openbox", "usr/bin/pcmanfm-qt", "usr/bin/qterminal", "usr/bin/sddm", "usr/bin/startlxqt",
    "usr/bin/wpctl", "usr/bin/xscreensaver", "usr/bin/xscreensaver-command", "usr/share/xsessions/lxqt.desktop",
    "usr/share/xdg-desktop-portal/portals/lxqt.portal", "usr/lib/systemd/user/pipewire.socket",
    "usr/lib/systemd/user/pipewire-pulse.socket", "usr/lib/systemd/user/wireplumber.service",
}


MATE_ROOTS = (
    "=mate-base/mate-1.28.0", "mate-extra/mate-polkit", "mate-extra/mate-screensaver",
    "x11-terms/mate-terminal", *LIGHTDM_ROOTS,
    "gnome-extra/nm-applet", "net-misc/networkmanager", "sys-apps/xdg-desktop-portal-gtk",
    "media-video/pipewire", "media-video/wireplumber", "media-fonts/noto",
)
MATE_USE = (
    "x11-misc/lightdm X non-root systemd\n"
    "media-video/pipewire sound-server\n"
    "=dev-libs/libdbusmenu-16.04.0-r4 gtk3\n"
)
MATE_SOURCE_ATOMS = LIGHTDM_SOURCE_ATOMS | {
    "mate-base/mate-applets-meta-1.28.0",
    # Stable amd64 builds selected by the MATE plan at Gentoo 0695056.
    "gui-libs/gtk-4.22.5-r1", "net-libs/nghttp2-1.70.0", "x11-wm/marco-1.28.1-r2",
}
MATE_PANEL = "usr/bin/mate-panel"
MATE_SESSION_FILES = LIGHTDM_SESSION_FILES | {
    "etc/pam.d/mate-screensaver", "etc/xdg/autostart/polkit-mate-authentication-agent-1.desktop",
    "usr/bin/caja", "usr/bin/dconf", "usr/bin/marco", MATE_PANEL, "usr/bin/mate-screensaver",
    "usr/bin/mate-session", "usr/bin/mate-terminal", "usr/bin/nm-applet", "usr/bin/wpctl",
    "usr/libexec/polkit-mate-authentication-agent-1", "usr/share/xsessions/mate.desktop",
    "usr/share/xdg-desktop-portal/portals/gtk.portal",
    "usr/lib/systemd/user/pipewire.socket", "usr/lib/systemd/user/pipewire-pulse.socket",
    "usr/lib/systemd/user/wireplumber.service",
}


CINNAMON_ROOTS = (
    "=gnome-extra/cinnamon-6.6.9", "gnome-extra/cinnamon-screensaver", "x11-terms/gnome-terminal",
    *LIGHTDM_ROOTS, "net-misc/networkmanager",
    "sys-apps/xdg-desktop-portal-gtk", "sys-apps/xdg-desktop-portal-xapp",
    "media-video/pipewire", "media-video/wireplumber", "media-fonts/noto",
)
CINNAMON_USE = (
    "gnome-extra/cinnamon -wayland networkmanager\n"
    "x11-misc/lightdm X non-root systemd\n"
    "media-video/pipewire sound-server\n"
    "=dev-libs/libdbusmenu-16.04.0-r4 gtk3\n"
    "=x11-libs/xapp-3.2.3 introspection\n"
    "=dev-libs/libxmlb-0.3.28 introspection\n"
)
CINNAMON_SOURCE_ATOMS = LIGHTDM_SOURCE_ATOMS | {
    "dev-python/fastjsonschema-2.22.2",
    "app-accessibility/caribou-0.4.21-r9", "dev-python/pyinotify-0.9.6-r1", "dev-python/python-pam-2.1.0",
    "dev-python/python3-xapp-3.0.2", "dev-python/pytz-2026.5", "dev-python/setproctitle-1.3.8",
    "dev-python/six-1.17.0", "gnome-extra/cinnamon-6.6.9", "gnome-extra/cinnamon-control-center-6.6.0",
    "gnome-extra/cinnamon-menus-6.6.0", "gnome-extra/cinnamon-screensaver-6.6.1", "gnome-extra/cinnamon-session-6.6.4",
    "gnome-extra/cinnamon-settings-daemon-6.6.4", "gnome-extra/cjs-140.1", "gnome-extra/nemo-6.6.4",
    "net-libs/gnome-online-accounts-3.58.1", "sys-power/switcheroo-control-3.0", "x11-terms/gnome-terminal-3.58.0",
    "x11-wm/muffin-6.6.3",
}
CINNAMON_SESSION_FILES = LIGHTDM_SESSION_FILES | {
    "etc/pam.d/cinnamon-screensaver", "usr/bin/cinnamon", "usr/bin/cinnamon-screensaver",
    "usr/bin/cinnamon-session", "usr/bin/gnome-terminal", "usr/bin/nemo", "usr/bin/wpctl",
    "usr/share/xsessions/cinnamon2d.desktop", "usr/share/cinnamon/js/ui/polkitAuthenticationAgent.js",
    "usr/share/xdg-desktop-portal/portals/gtk.portal", "usr/share/xdg-desktop-portal/portals/xapp.portal",
    "usr/lib/systemd/user/pipewire.socket", "usr/lib/systemd/user/pipewire-pulse.socket",
    "usr/lib/systemd/user/wireplumber.service",
}


I3_ROOTS = (
    "=x11-wm/i3-4.25.1", "=x11-misc/i3status-2.15", "=x11-misc/i3lock-2.16", "=x11-misc/dmenu-5.4",
    "x11-terms/xfce4-terminal", "xfce-base/thunar", *LIGHTDM_ROOTS,
    "gnome-extra/polkit-gnome", "gnome-extra/nm-applet", "net-misc/networkmanager",
    "sys-apps/xdg-desktop-portal-gtk", "media-video/pipewire", "media-video/wireplumber", "media-fonts/noto",
)
I3_USE = (
    "x11-misc/lightdm X non-root systemd\n"
    "media-video/pipewire sound-server\n"
    "xfce-base/thunar -trash-panel-plugin\n"
)
I3_SOURCE_ATOMS = LIGHTDM_SOURCE_ATOMS | {
    "x11-misc/i3lock-2.16", "x11-misc/i3status-2.15", "xfce-base/thunar-4.20.10",
}
I3_CONFIG_PATH = "etc/skel/.config/i3/config"
I3_SESSION_PATH = "usr/share/xsessions/gentuix-i3.desktop"
I3_SESSION_CONFIG = """# i3 config file (v4)
set $mod Mod4
font pango:Noto Sans 10
floating_modifier $mod
bindsym $mod+Return exec --no-startup-id xfce4-terminal
bindsym $mod+d exec --no-startup-id dmenu_run
bindsym $mod+e exec --no-startup-id thunar
bindsym $mod+Shift+q kill
bindsym $mod+Left focus left
bindsym $mod+Down focus down
bindsym $mod+Up focus up
bindsym $mod+Right focus right
bindsym $mod+Shift+Left move left
bindsym $mod+Shift+Down move down
bindsym $mod+Shift+Up move up
bindsym $mod+Shift+Right move right
bindsym $mod+h split h
bindsym $mod+v split v
bindsym $mod+f fullscreen toggle
bindsym $mod+Shift+space floating toggle
bindsym $mod+Shift+l exec --no-startup-id i3lock -c 20242a
bindsym $mod+Shift+e exec --no-startup-id i3-nagbar -t warning -m 'End i3 session?' -B 'Log out' 'i3-msg exit'
bindsym XF86AudioRaiseVolume exec --no-startup-id wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+
bindsym XF86AudioLowerVolume exec --no-startup-id wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-
bindsym XF86AudioMute exec --no-startup-id wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle
exec --no-startup-id dbus-update-activation-environment --systemd DISPLAY XAUTHORITY XDG_CURRENT_DESKTOP
exec --no-startup-id /usr/libexec/polkit-gnome-authentication-agent-1
exec --no-startup-id nm-applet
bar {
    status_command i3status
}
""" + "".join(f"bindsym $mod+{number % 10} workspace number {number}\n"
              f"bindsym $mod+Shift+{number % 10} move container to workspace number {number}\n"
              for number in range(1, 11))
I3_SESSION_ENTRY = """[Desktop Entry]
Name=Gentuix i3
Type=Application
Exec=env XDG_CURRENT_DESKTOP=i3 /usr/bin/i3
TryExec=/usr/bin/i3
DesktopNames=i3;
"""
I3_SESSION_FILES = LIGHTDM_SESSION_FILES | {
    "etc/pam.d/i3lock", "usr/bin/i3", "usr/bin/i3-msg", "usr/bin/i3-nagbar", "usr/bin/i3lock", "usr/bin/i3status",
    "usr/bin/dbus-update-activation-environment", "usr/bin/dmenu_run", "usr/bin/nm-applet", "usr/bin/thunar",
    "usr/bin/xfce4-terminal", "usr/bin/wpctl", I3_CONFIG_PATH, I3_SESSION_PATH,
    "usr/libexec/polkit-gnome-authentication-agent-1", "usr/share/xdg-desktop-portal/portals/gtk.portal",
    "usr/lib/systemd/user/pipewire.socket", "usr/lib/systemd/user/pipewire-pulse.socket",
    "usr/lib/systemd/user/wireplumber.service",
}


class DesktopReference(NamedTuple):
    portage_profile: str
    variant: str
    packages: tuple
    use: str
    source_atoms: set
    session_files: set
    display_manager: str


ONLINE_DESKTOPS = {
    "plasma": DesktopReference(PLASMA_PROFILE, PLASMA_VARIANT, PLASMA_ROOTS, PLASMA_USE,
                               PLASMA_SOURCE_ATOMS, PLASMA_SESSION_FILES, "sddm.service"),
    "gnome": DesktopReference(GNOME_PROFILE, GNOME_VARIANT, GNOME_ROOTS, GNOME_USE,
                              GNOME_SOURCE_ATOMS, GNOME_SESSION_FILES, "gdm.service"),
    "xfce": DesktopReference(CONSOLE_PROFILE, LIGHTDM_VARIANT, XFCE_ROOTS, XFCE_USE,
                             XFCE_SOURCE_ATOMS, XFCE_SESSION_FILES, "lightdm.service"),
    "lxqt": DesktopReference(CONSOLE_PROFILE, LXQT_VARIANT, LXQT_ROOTS, LXQT_USE,
                             LXQT_SOURCE_ATOMS, LXQT_SESSION_FILES, "sddm.service"),
    "mate": DesktopReference(CONSOLE_PROFILE, LIGHTDM_VARIANT, MATE_ROOTS, MATE_USE,
                             MATE_SOURCE_ATOMS, MATE_SESSION_FILES, "lightdm.service"),
    "cinnamon": DesktopReference(CONSOLE_PROFILE, LIGHTDM_VARIANT, CINNAMON_ROOTS, CINNAMON_USE,
                                 CINNAMON_SOURCE_ATOMS, CINNAMON_SESSION_FILES, "lightdm.service"),
    "i3": DesktopReference(CONSOLE_PROFILE, LIGHTDM_VARIANT, I3_ROOTS, I3_USE,
                           I3_SOURCE_ATOMS, I3_SESSION_FILES, "lightdm.service"),
}
ONLINE_MATERIALS = {"none": "prepared-reference.json",
                    **{desktop: f"prepared-{desktop}.json" for desktop in ONLINE_DESKTOPS},
                    **{desktop: f"prepared-{desktop}-{PIPEWIRE_BELL_REVISION[:8]}-2.json"
                       for desktop in PIPEWIRE_BELL_DESKTOPS},
                    "lxqt": f"prepared-lxqt-{PIPEWIRE_BELL_REVISION[:8]}-2-{LXQT_OPENBOX_SHA256[:8]}.json"}


def session_variant(desktop, hardware):
    """The reference variants name their VMSVGA renderer. Hardware profiles use the same session without it."""
    variant = ONLINE_DESKTOPS[desktop].variant
    return variant.removesuffix("-vmsvga") if hardware else variant


def hardware_supported(desktop, hardware):
    return hardware in HARDWARE_PROFILES and (desktop in ONLINE_DESKTOPS or (desktop == "none" and hardware == "open"))


def online_material(desktop, init, hardware=None):
    if hardware is not None:
        if init != "systemd" or not hardware_supported(desktop, hardware):
            return None
        return ONLINE_MATERIALS[desktop].removesuffix(".json") + f"-{hardware}.json"
    if init == "openrc" and desktop == "none":
        return "prepared-reference-openrc.json"
    if init == "systemd":
        return ONLINE_MATERIALS.get(desktop)
    return None
