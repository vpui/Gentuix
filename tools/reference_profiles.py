# SPDX-License-Identifier: GPL-2.0-or-later
"""Profiles assembled online by the reference preparer."""

from typing import NamedTuple

from reference_hardware import HARDWARE_PROFILES


# Raise this number when the hardware packages change, so that older prepared systems are not reused.
HARDWARE_REVISION = 2


CONSOLE_PROFILE = "default/linux/amd64/23.0/desktop/systemd"
OPENRC_CONSOLE_PROFILE = "default/linux/amd64/23.0/desktop"
OPENRC_CONSOLE_NETWORK = "=net-misc/dhcpcd-10.5.2"
OPENRC_CONSOLE_FILES = {
    "etc/inittab", "etc/conf.d/keymaps", "etc/init.d/dhcpcd", "etc/init.d/keymaps",
    "usr/bin/init", "usr/bin/openrc-run", "usr/bin/rc-update", "usr/bin/dhcpcd",
}
LIGHTDM_VARIANT = "lightdm-x11-vmsvga"
LIGHTDM_ROOTS = ("=x11-misc/lightdm-1.32.0-r5", "=x11-misc/lightdm-gtk-greeter-2.0.9-r1")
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
# This release contains the X11 logout fix that earlier installers applied as a patch.
PIPEWIRE_ATOM = "=media-video/pipewire-1.6.12"

PLASMA_ROOTS = (
    "=kde-plasma/plasma-meta-6.7.6", "=kde-plasma/kwin-6.7.6-r1", "=kde-plasma/plasma-workspace-6.7.6-r1",
    "kde-apps/dolphin", "kde-apps/konsole",
    # virtual/minizip accepts zlib or minizip-ng. An explicit zlib keeps the online and offline plans identical.
    "sys-libs/zlib",
    PIPEWIRE_ATOM, "media-video/wireplumber", "media-fonts/noto",
)
PLASMA_USE = (
    "kde-plasma/plasma-meta systemd -elogind display-manager sddm networkmanager bluetooth pulseaudio xwayland\n"
    "media-video/pipewire X sound-server\n"
)
PLASMA_SESSION_FILES = {
    "usr/bin/sddm", "usr/bin/kwin_wayland", "usr/bin/plasmashell", "usr/bin/startplasma-wayland",
    "usr/bin/konsole", "usr/bin/dolphin", "usr/bin/wpctl", "usr/share/wayland-sessions/plasma.desktop",
    "usr/share/xdg-desktop-portal/portals/kde.portal", "usr/lib/systemd/user/pipewire.socket",
    "usr/lib/systemd/user/pipewire-pulse.socket", "usr/lib/systemd/user/wireplumber.service",
}


GNOME_PROFILE = "default/linux/amd64/23.0/desktop/gnome/systemd"
GNOME_VARIANT = "gdm-wayland-vmsvga"
GNOME_ROOTS = (
    "=gnome-base/gnome-50.5", "=gnome-base/gnome-shell-50.6", "=x11-wm/mutter-50.6",
    "=gnome-base/gdm-50.3-r2", "=gui-libs/gtk-4.22.5-r2:4", "sys-apps/xdg-desktop-portal-gnome",
    PIPEWIRE_ATOM,
    "media-video/wireplumber", "media-fonts/noto",
)
GNOME_USE = (
    "gnome-base/gnome -classic -extras\n"
    "media-video/pipewire sound-server\n"
    "=net-libs/ngtcp2-1.26.0 gnutls\n"
)
GNOME_SESSION_FILES = {
    "usr/bin/dconf", "usr/bin/gnome-shell", "usr/bin/gnome-session", "usr/bin/kgx", "usr/bin/nautilus", "usr/bin/wpctl",
    "usr/share/wayland-sessions/gnome.desktop", "usr/share/xdg-desktop-portal/portals/gnome.portal",
    "usr/lib/systemd/user/xdg-desktop-portal-gnome.service", "usr/lib/systemd/user/pipewire.socket",
    "usr/lib/systemd/user/pipewire-pulse.socket", "usr/lib/systemd/user/wireplumber.service",
}


XFCE_ROOTS = (
    "=xfce-base/xfce4-meta-4.20", *LIGHTDM_ROOTS,
    "xfce-extra/xfce4-screensaver", "gnome-extra/polkit-gnome", "gnome-extra/nm-applet", "net-misc/networkmanager",
    "sys-apps/xdg-desktop-portal-gtk", PIPEWIRE_ATOM, "media-video/wireplumber", "media-fonts/noto",
)
XFCE_USE = (
    "xfce-base/xfce4-meta -cdr editor pulseaudio upower\n"
    "xfce-extra/xfce4-screensaver X locking pam systemd\n"
    "x11-misc/lightdm X non-root systemd\n"
    "media-video/pipewire sound-server\n"
    "=dev-libs/libdbusmenu-16.04.0-r4 gtk3\n"
)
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
    PIPEWIRE_ATOM, "media-video/wireplumber", "media-fonts/noto",
)
LXQT_USE = (
    # nm-applet uses XEmbed on this X11 profile. StatusNotifier alone cannot show it.
    "lxqt-base/lxqt-panel tray statusnotifier pulseaudio volume\n"
    "lxqt-base/lxqt-meta -wayland -window-manager powermanagement\n"
    "x11-misc/xscreensaver X locking pam systemd -wayland\n"
    "media-video/pipewire X sound-server\n"
)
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
    PIPEWIRE_ATOM, "media-video/wireplumber", "media-fonts/noto",
)
MATE_USE = (
    "x11-misc/lightdm X non-root systemd\n"
    "media-video/pipewire sound-server\n"
    "=dev-libs/libdbusmenu-16.04.0-r4 gtk3\n"
)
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
    PIPEWIRE_ATOM, "media-video/wireplumber", "media-fonts/noto",
)
CINNAMON_USE = (
    "gnome-extra/cinnamon -wayland networkmanager\n"
    "x11-misc/lightdm X non-root systemd\n"
    "media-video/pipewire sound-server\n"
    "=dev-libs/libdbusmenu-16.04.0-r4 gtk3\n"
    "=x11-libs/xapp-3.2.3 introspection\n"
    "=dev-libs/libxmlb-0.3.28 introspection\n"
)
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
    "sys-apps/xdg-desktop-portal-gtk", PIPEWIRE_ATOM, "media-video/wireplumber", "media-fonts/noto",
)
I3_USE = (
    "x11-misc/lightdm X non-root systemd\n"
    "media-video/pipewire sound-server\n"
    "xfce-base/thunar -trash-panel-plugin\n"
)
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


# tools/prepare-hyprland.py adds this desktop to the console system from a separately audited repository.
HYPRLAND_VARIANT = "sddm-uwsm-vmsvga"


class DesktopReference(NamedTuple):
    portage_profile: str
    variant: str
    packages: tuple
    use: str
    session_files: set
    display_manager: str


ONLINE_DESKTOPS = {
    "plasma": DesktopReference(PLASMA_PROFILE, PLASMA_VARIANT, PLASMA_ROOTS, PLASMA_USE,
                               PLASMA_SESSION_FILES, "sddm.service"),
    "gnome": DesktopReference(GNOME_PROFILE, GNOME_VARIANT, GNOME_ROOTS, GNOME_USE,
                              GNOME_SESSION_FILES, "gdm.service"),
    "xfce": DesktopReference(CONSOLE_PROFILE, LIGHTDM_VARIANT, XFCE_ROOTS, XFCE_USE,
                             XFCE_SESSION_FILES, "lightdm.service"),
    "lxqt": DesktopReference(CONSOLE_PROFILE, LXQT_VARIANT, LXQT_ROOTS, LXQT_USE,
                             LXQT_SESSION_FILES, "sddm.service"),
    "mate": DesktopReference(CONSOLE_PROFILE, LIGHTDM_VARIANT, MATE_ROOTS, MATE_USE,
                             MATE_SESSION_FILES, "lightdm.service"),
    "cinnamon": DesktopReference(CONSOLE_PROFILE, LIGHTDM_VARIANT, CINNAMON_ROOTS, CINNAMON_USE,
                                 CINNAMON_SESSION_FILES, "lightdm.service"),
    "i3": DesktopReference(CONSOLE_PROFILE, LIGHTDM_VARIANT, I3_ROOTS, I3_USE,
                           I3_SESSION_FILES, "lightdm.service"),
}
# Systems prepared from another Gentoo tree keep their own names and are never reused with this one.
MATERIAL_TREE = "f5a036f"
ONLINE_MATERIALS = {"none": f"prepared-reference-{MATERIAL_TREE}.json",
                    **{desktop: f"prepared-{desktop}-{MATERIAL_TREE}.json" for desktop in ONLINE_DESKTOPS},
                    "hyprland": f"prepared-hyprland-{MATERIAL_TREE}.json",
                    "lxqt": f"prepared-lxqt-{MATERIAL_TREE}-{LXQT_OPENBOX_SHA256[:8]}.json"}


def session_variant(desktop, hardware):
    """The reference variants name their VMSVGA renderer. Hardware profiles use the same session without it."""
    variant = HYPRLAND_VARIANT if desktop == "hyprland" else ONLINE_DESKTOPS[desktop].variant
    return variant.removesuffix("-vmsvga") if hardware else variant


def hardware_supported(desktop, hardware):
    return hardware in HARDWARE_PROFILES and (
        desktop in ONLINE_DESKTOPS or (desktop in {"none", "hyprland"} and hardware == "open"))


def online_material(desktop, init, hardware=None):
    if hardware is not None:
        if init != "systemd" or not hardware_supported(desktop, hardware):
            return None
        return ONLINE_MATERIALS[desktop].removesuffix(".json") + f"-{hardware}-{HARDWARE_REVISION}.json"
    if init == "openrc" and desktop == "none":
        return ONLINE_MATERIALS["none"].removesuffix(".json") + "-openrc.json"
    if init == "systemd":
        return ONLINE_MATERIALS.get(desktop)
    return None
