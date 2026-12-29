#!/usr/bin/env python3
"""Configure the Hyprland 0.57.2 systemd session in an offline target root."""

import argparse
import configparser
import json
import os
import re
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from uuid import uuid4

from reference_profiles import POLKIT_ADMIN_RULE, POLKIT_ADMIN_RULE_PATH


HYPRLAND_CPV = "gui-wm/hyprland-0.57.2"
SESSION_ENTRY = "hyprland.desktop"
UWSM_TARGET = f"wayland-session@{SESSION_ENTRY}.target"
PROFILE_TARGET = "gentoo-hyprland-session.target"
LOCK_SERVICE = "gentoo-hyprland-lock.service"
GTK_POLKIT_SERVICE = "gentoo-hyprland-polkit.service"
GTK_POLKIT_CPV = "gnome-extra/polkit-gnome-0.105-r2"
GTK_POLKIT_EXECUTABLE = "/usr/libexec/polkit-gnome-authentication-agent-1"
GTK_POLKIT_AUTOSTART = "autostart/polkit-gnome-authentication-agent-1.desktop"
GTK_POLKIT_HIDE_AUTOSTART = "[Desktop Entry]\nType=Application\nName=Polkit authentication agent\nHidden=true\n"
PICKER_PATH = "usr/libexec/gentoo-installer-hyprland-share-picker"
USER_UNIT_DIR = "usr/lib/systemd/user"
SYSTEM_UNIT_DIR = "usr/lib/systemd/system"
LOGIN_COMMAND = f"uwsm start -e -D Hyprland {SESSION_ENTRY}"
ACCOUNT_NAME = re.compile(r"[a-z_][a-z0-9_-]{0,30}")
PACKAGES = (
    (HYPRLAND_CPV, "hyproverlay"),
    ("gui-apps/hypridle-0.1.8", "hyproverlay"),
    ("gui-apps/hyprlock-0.9.7", "hyproverlay"),
    ("gui-libs/xdg-desktop-portal-hyprland-1.5.0", "hyproverlay"),
    ("sys-auth/hyprpolkitagent-0.2.0", "hyproverlay"),
    ("gui-apps/uwsm-0.27.1", "gentoo"),
)
SESSION_APPS = {
    "gentoo-hyprland-network-tray.service": ("Network applet", "/usr/bin/nm-applet --indicator"),
    "gentoo-hyprland-panel.service": ("Panel", "/usr/bin/waybar"),
    "gentoo-hyprland-wallpaper.service": ("Wallpaper", "/usr/bin/swaybg -c '#182635'"),
}
PORTALS = """[preferred]
default=hyprland;gtk
org.freedesktop.impl.portal.FileChooser=gtk
org.freedesktop.impl.portal.ScreenCast=hyprland
org.freedesktop.impl.portal.Screenshot=hyprland
"""
START_GUIDE = f"""Hyprland on Gentoo

Super+Enter       Terminal
Super+R           Find and run an application
Super+Q           Close the active window
Super+L           Lock the session
Super+Shift+E     Log out
Super+F1          Open this guide

The network icon opens the connection menu. Use nmtui in the terminal if needed.
Find Volume Control in the application launcher for speakers and microphones.
Find Qt6 Settings in the application launcher to change Qt application preferences.
To shut down, save your work and run systemctl poweroff in the terminal.

At the SDDM login screen choose Hyprland (uwsm-managed).
To start it after logging in at a local TTY, run:
    {LOGIN_COMMAND}
"""
START_GUIDE_HARDWARE = """
The volume, microphone and brightness keys work, also on the lock screen.
Swipe with three fingers on the touchpad to change the workspace.
Pair Bluetooth devices with bluetoothctl in the terminal.
"""
START_GUIDE_PL = f"""Hyprland w Gentoo

Super+Enter       Terminal
Super+R           Wyszukiwanie i uruchamianie aplikacji
Super+Q           Zamknięcie aktywnego okna
Super+L           Blokada ekranu
Super+Shift+E     Wylogowanie
Super+F1          Otwarcie tej pomocy

Ikona sieci otwiera menu połączeń. W terminalu można też uruchomić nmtui.
Głośniki i mikrofon można ustawić w aplikacji Sterowanie głośnością.
Wygląd aplikacji Qt zmienia program Qt6 Settings.
Przed wyłączeniem zapisz pracę i uruchom systemctl poweroff w terminalu.

Na ekranie SDDM wybierz Hyprland (uwsm-managed).
Po zalogowaniu w lokalnej konsoli TTY sesję uruchamia polecenie
    {LOGIN_COMMAND}
"""
START_GUIDE_HARDWARE_PL = """
Klawisze głośności, mikrofonu i jasności działają też przy zablokowanym ekranie.
Przesunięcie trzema palcami po touchpadzie zmienia obszar roboczy.
Urządzenia Bluetooth sparujesz poleceniem bluetoothctl w terminalu.
"""
LOCK_COMMAND = f"/usr/bin/systemctl --user start {LOCK_SERVICE}"
IDLE_CONFIG = f"""general {{
    lock_cmd = {LOCK_COMMAND}
    before_sleep_cmd = {LOCK_COMMAND}
    after_sleep_cmd = hyprctl dispatch 'hl.dsp.dpms({{action = "on"}})'
}}

listener {{
    timeout = 300
    on-timeout = {LOCK_COMMAND}
}}

listener {{
    timeout = 600
    on-timeout = hyprctl dispatch 'hl.dsp.dpms({{action = "off"}})'
    on-resume = hyprctl dispatch 'hl.dsp.dpms({{action = "on"}})'
}}
"""
LOCK_CONFIG = """general {
    hide_cursor = false
}

background {
    monitor =
    color = rgb(182635)
}

input-field {
    monitor =
    size = 320, 54
    font_family = Noto Sans
    fade_on_empty = false
    placeholder_text = Password
    fail_text = $PAMFAIL
    outer_color = rgb(89b4fa)
    inner_color = rgb(243548)
    font_color = rgb(f5f8fc)
    halign = center
    valign = center
}
"""
PANEL_CONFIG = {
    "layer": "top",
    "position": "top",
    "modules-center": ["clock"],
    "modules-right": ["tray"],
    "clock": {"format": "{:%H:%M}", "tooltip-format": "{:%A, %d %B %Y}"},
    "tray": {"spacing": 9},
}
HARDWARE_PANEL = {
    "modules-right": ["tray", "wireplumber", "battery"],
    "wireplumber": {"format": "Vol {volume}%", "format-muted": "Muted", "on-click": "/usr/bin/pavucontrol"},
    "battery": {"format": "Bat {capacity}%", "format-charging": "Bat {capacity}% +",
                "states": {"warning": 25, "critical": 10}},
}
PANEL_STYLE = """* { font-family: Noto Sans, sans-serif; font-size: 13px; }
window#waybar { background: #182635; color: #f5f8fc; }
#clock, #tray, #wireplumber, #battery { padding: 4px 12px; }
#battery.critical:not(.charging) { background: #c4314b; }
"""


class TargetRoot:
    def __init__(self, fd):
        self.fd = fd

    @contextmanager
    def directory(self, path, owner=None):
        fd = os.dup(self.fd)
        try:
            for name in PurePosixPath(path).parts:
                try:
                    child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                except FileNotFoundError:
                    if owner is None:
                        raise
                    os.mkdir(name, 0o755, dir_fd=fd)
                    child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                    try:
                        os.fchown(child, *owner)
                    except OSError:
                        os.close(child)
                        raise
                os.close(fd)
                fd = child
            yield fd
        finally:
            os.close(fd)

    def read(self, path, limit=65536):
        file_path = PurePosixPath(path)
        with self.directory(file_path.parent) as fd:
            file_fd = os.open(file_path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            with os.fdopen(file_fd, "rb") as file:
                if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                    raise ValueError(f"Expected a regular file in the install root: {path}")
                content = file.read(limit + 1)
                if len(content) > limit:
                    raise ValueError(f"File too large in the install root: {path}")
                return content

    def require_file(self, path, *, executable=False):
        file_path = PurePosixPath(path)
        with self.directory(file_path.parent) as fd:
            entry = os.stat(file_path.name, dir_fd=fd, follow_symlinks=False)
            if not stat.S_ISREG(entry.st_mode) or executable and not entry.st_mode & 0o111:
                raise ValueError(f"Unexpected file in the install root: {path}")

    def read_link(self, path):
        file_path = PurePosixPath(path)
        with self.directory(file_path.parent) as fd:
            return os.readlink(file_path.name, dir_fd=fd)

    def write(self, path, content, owner, mode=0o644):
        file_path = PurePosixPath(path)
        contents = content.encode("utf-8")
        with self.directory(file_path.parent, owner) as fd:
            temporary = f".gentoo-installer-{uuid4().hex}"
            new_fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644, dir_fd=fd)
            try:
                with os.fdopen(new_fd, "wb") as file:
                    os.fchown(file.fileno(), *owner)
                    os.fchmod(file.fileno(), mode)
                    file.write(contents)
                    file.flush()
                    os.fsync(file.fileno())
                try:
                    os.link(temporary, file_path.name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
                except FileExistsError:
                    entry = os.stat(file_path.name, dir_fd=fd, follow_symlinks=False)
                    if ((entry.st_uid, entry.st_gid) != owner or stat.S_IMODE(entry.st_mode) != mode or
                            self.read(path) != contents):
                        raise ValueError(f"Existing configuration would be overwritten: {path}")
            finally:
                os.unlink(temporary, dir_fd=fd)

    def link(self, path, destination, owner):
        file_path = PurePosixPath(path)
        with self.directory(file_path.parent, owner) as fd:
            try:
                os.symlink(destination, file_path.name, dir_fd=fd)
            except FileExistsError:
                existing = os.readlink(file_path.name, dir_fd=fd)
                if link_destination(path, existing) != link_destination(path, destination):
                    raise ValueError(f"Existing service link has a different destination: {path}")
            else:
                os.chown(file_path.name, *owner, dir_fd=fd, follow_symlinks=False)


def link_destination(path, destination):
    return os.path.normpath(os.path.join("/", str(PurePosixPath(path).parent), destination))


@contextmanager
def open_target(root):
    root = Path(root)
    if not root.is_absolute() or root == Path("/") or root.resolve(strict=True) != root:
        raise ValueError("Use the real absolute path of the offline install root.")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        yield TargetRoot(fd)
    finally:
        os.close(fd)


def read_account(target, username):
    records = [line.split(":") for line in target.read("etc/passwd").decode().splitlines()]
    matching = [record for record in records if record[0] == username]
    if len(matching) != 1 or len(matching[0]) != 7:
        raise ValueError("The chosen account is absent or ambiguous in the install root.")
    _, _, uid, gid, _, home, _ = matching[0]
    return home, (int(uid), int(gid))


def account_home(target, username):
    if not ACCOUNT_NAME.fullmatch(username):
        raise ValueError("Invalid Hyprland account name.")
    home, owner = read_account(target, username)
    if not all(1000 <= identifier < 65534 for identifier in owner) or home != f"/home/{username}":
        raise ValueError("The chosen account must be a regular local user with its own home.")
    with target.directory(home.removeprefix("/")) as fd:
        entry = os.fstat(fd)
        if (entry.st_uid, entry.st_gid) != owner:
            raise ValueError("The chosen home has an unexpected owner.")
    return home.removeprefix("/"), owner


def seed_sddm(target, username):
    home, owner = read_account(target, "sddm")
    if home != "/var/lib/sddm" or not all(0 < identifier < 1000 for identifier in owner):
        raise ValueError("The SDDM service account has an unexpected home or IDs.")
    target.write("var/lib/sddm/state.conf",
                 f"[Last]\nSession=/usr/share/wayland-sessions/hyprland-uwsm.desktop\nUser={username}\n",
                 owner)


def check_sddm(target):
    target.require_file(f"{SYSTEM_UNIT_DIR}/sddm.service")
    entry = target.read("usr/share/wayland-sessions/hyprland-uwsm.desktop").decode()
    if f"Exec={LOGIN_COMMAND}" not in entry.splitlines():
        raise ValueError("The installed SDDM entry does not select the expected UWSM session.")
    graphical = target.read(f"{SYSTEM_UNIT_DIR}/graphical.target").decode()
    if not any(line.startswith("Wants=") and "display-manager.service" in line[6:].split()
               for line in graphical.splitlines()):
        raise ValueError("The installed graphical target does not start the display manager.")
    for folder in ("etc/systemd/system", "usr/local/lib/systemd/system", SYSTEM_UNIT_DIR):
        path = f"{folder}/default.target"
        try:
            destination = target.read_link(path)
        except FileNotFoundError:
            continue
        if link_destination(path, destination) not in {
            f"/{SYSTEM_UNIT_DIR}/graphical.target", "/lib/systemd/system/graphical.target",
        }:
            raise ValueError("The default systemd target does not reach graphical.target.")
        break
    else:
        raise ValueError("The installed systemd default target is absent.")
    greeter = configparser.ConfigParser(interpolation=None)
    greeter.read_string(target.read("etc/sddm.conf.d/01gentoo.conf").decode())
    display_server = greeter.get("General", "DisplayServer", fallback="")
    if display_server == "x11":
        target.require_file("usr/bin/Xorg", executable=True)
    elif display_server == "wayland" and greeter.get("Wayland", "CompositorCommand", fallback="") == "weston --shell=kiosk":
        target.require_file("usr/bin/weston", executable=True)
    else:
        raise ValueError("The packaged SDDM greeter must use Xorg or Weston.")


def check_packages(target, login, vmsvga_software):
    for cpv, repository in (*PACKAGES, (GTK_POLKIT_CPV, "gentoo")):
        if target.read(f"var/db/pkg/{cpv}/repository", limit=64).decode().strip() != repository:
            raise ValueError(f"Wrong installed repository for {cpv}.")
    target.require_file(GTK_POLKIT_EXECUTABLE.lstrip("/"), executable=True)
    if not vmsvga_software:
        for executable in ("light", "wpctl"):
            target.require_file(f"usr/bin/{executable}", executable=True)
        target.require_file(f"{SYSTEM_UNIT_DIR}/bluetooth.service")
    compositor_use = set(target.read(f"var/db/pkg/{HYPRLAND_CPV}/USE").decode().split())
    if not {"systemd", "uwsm", "guiutils", "lua_single_target_lua5-4"} <= compositor_use or "hyprpm" in compositor_use:
        raise ValueError("The installed compositor USE flags do not match the session profile.")
    desktop = target.read(f"usr/share/wayland-sessions/{SESSION_ENTRY}").decode().splitlines()
    if not any(line in desktop for line in (
        "Exec=/usr/bin/start-hyprland",
        "Exec=/usr/libexec/hyprland-dbus-run-session-if-needed /usr/bin/start-hyprland",
    )):
        raise ValueError("The UWSM compositor entry does not run the expected Hyprland launcher.")
    for executable in (
        "Hyprland", "foot", "rofi", "hyprctl", "hyprlock", "mako", "nm-applet", "nmtui",
        "pavucontrol", "qt6ct", "start-hyprland", "swaybg", "systemctl", "uwsm", "waybar",
    ):
        target.require_file(f"usr/bin/{executable}", executable=True)
    for unit in (
        "wayland-session@.target", "hyprpolkitagent.service", "hypridle.service", "mako.service",
        "pipewire.socket", "pipewire-pulse.socket", "wireplumber.service",
        "xdg-desktop-portal.service", "xdg-desktop-portal-hyprland.service",
        "xdg-desktop-portal-gtk.service",
    ):
        target.require_file(f"{USER_UNIT_DIR}/{unit}")
    for path in (
        "etc/pam.d/hyprlock", f"{SYSTEM_UNIT_DIR}/NetworkManager.service",
        "usr/share/xdg-desktop-portal/portals/gtk.portal",
        "usr/share/xdg-desktop-portal/portals/hyprland.portal",
    ):
        target.require_file(path)
    if login == "sddm":
        check_sddm(target)
    elif login != "tty":
        raise ValueError("The Hyprland systemd adapter supports only SDDM and local TTY.")


def check_hyprland_stage(root, *, login="sddm", vmsvga_software=False):
    """Verify installed components and boot targets without writing files."""
    with open_target(root) as target:
        check_packages(target, login, vmsvga_software)


def read_picker():
    script = Path(__file__).with_name("hyprland-share-picker.py").read_text(encoding="utf-8")
    if not script.startswith("#!/usr/bin/python3\n"):
        raise ValueError("The packaged screen picker is invalid.")
    return script


def screencast_config(vmsvga_software):
    shared_memory = "    force_shm = 1\n" if vmsvga_software else ""
    return f"screencopy {{\n{shared_memory}    custom_picker_binary = /{PICKER_PATH}\n}}\n"


def render_compositor(monitors, xkb_layouts, xkb_variants, xkb_options, natural_scroll, pointer_speed,
                      hardware=False):
    script = Path(__file__).with_name("render-hyprland.py")
    argv = [
        sys.executable, "-I", str(script), f"--installed-cpv={HYPRLAND_CPV}", "--systemd-services",
        f"--xkb-layouts={xkb_layouts}", f"--xkb-variants={xkb_variants}",
        f"--xkb-options={xkb_options}", f"--pointer-speed={pointer_speed}",
    ]
    argv.extend(f"--monitor={monitor}" for monitor in monitors)
    if natural_scroll:
        argv.append("--natural-scroll")
    if hardware:
        argv.append("--hardware")
    rendered = subprocess.run(argv, capture_output=True, text=True, check=False)
    if rendered.returncode:
        raise ValueError(rendered.stderr.strip())
    return rendered.stdout


def profile_unit():
    wants = " ".join((GTK_POLKIT_SERVICE, "hypridle.service", "mako.service", *SESSION_APPS))
    return f"""[Unit]
Description=Gentoo Hyprland session services
DefaultDependencies=no
After=graphical-session.target {UWSM_TARGET}
PartOf=graphical-session.target {UWSM_TARGET}
Wants={wants}
"""


def session_service(description, command, *, restart=False, environment=None):
    settings = "Restart=on-failure\n" if restart else ""
    if environment:
        settings += f"Environment={environment}\n"
    return f"""[Unit]
Description={description}
After=graphical-session.target
PartOf={PROFILE_TARGET}
ConditionEnvironment=WAYLAND_DISPLAY

[Service]
Type=exec
ExecStart={command}
Slice=app-graphical.slice
{settings}"""


def configure_hyprland_session(root, username, *, login="sddm", xkb_layouts="us",
                              xkb_variants="", xkb_options="", monitors=(),
                              natural_scroll=False, pointer_speed="0", language="en",
                              vmsvga_software=False):
    """Write configuration for a user already created by the installer."""
    guides = {"en": (START_GUIDE, START_GUIDE_HARDWARE), "pl": (START_GUIDE_PL, START_GUIDE_HARDWARE_PL)}.get(language)
    if guides is None:
        raise ValueError("The first-start guide is available in English and Polish.")
    guide = guides[0] if vmsvga_software else "".join(guides)
    panel = PANEL_CONFIG if vmsvga_software else {**PANEL_CONFIG, **HARDWARE_PANEL}
    picker = read_picker()
    with open_target(root) as target:
        home, owner = account_home(target, username)
        check_packages(target, login, vmsvga_software)
        compositor = render_compositor(
            monitors, xkb_layouts, xkb_variants, xkb_options, natural_scroll, pointer_speed,
            hardware=not vmsvga_software,
        )
        config = f"{home}/.config"
        units = f"{config}/systemd/user"
        environment = "export XCURSOR_SIZE=24\nexport QT_QPA_PLATFORMTHEME=qt6ct\n"
        if vmsvga_software:
            environment += "export LIBGL_ALWAYS_SOFTWARE=true\nexport AQ_NO_ATOMIC=1\n"
        user_files = {
            # nm-applet is started by the Hyprland unit with StatusNotifier support.
            "autostart/nm-applet.desktop": "[Desktop Entry]\nType=Application\nName=Network\nHidden=true\n",
            "hypr/hyprland.lua": compositor,
            "hypr/hypridle.conf": IDLE_CONFIG,
            "hypr/hyprlock.conf": LOCK_CONFIG,
            "xdg-desktop-portal/hyprland-portals.conf": PORTALS,
            "waybar/config": json.dumps(panel, indent=2) + "\n",
            "waybar/style.css": PANEL_STYLE,
            "gtk-3.0/settings.ini": "[Settings]\ngtk-font-name=Noto Sans 10\ngtk-cursor-theme-size=24\n",
            "uwsm/env-hyprland.d/50-gentoo-installer": environment,
            "hypr/xdph.conf": screencast_config(vmsvga_software),
            f"systemd/user/{PROFILE_TARGET}": profile_unit(),
            f"systemd/user/{LOCK_SERVICE}": session_service("Lock Hyprland", "/usr/bin/hyprlock"),
            # hyprpolkitagent and the Qt picker crashed in the reference VM. Every profile uses the GTK agent and Rofi.
            GTK_POLKIT_AUTOSTART: GTK_POLKIT_HIDE_AUTOSTART,
            f"systemd/user/{GTK_POLKIT_SERVICE}": session_service(
                "Hyprland authentication agent (GTK)", GTK_POLKIT_EXECUTABLE,
                restart=True, environment="GDK_BACKEND=wayland",
            ),
        }
        for name, (description, command) in SESSION_APPS.items():
            user_files[f"systemd/user/{name}"] = session_service(description, command, restart=True)
        for path, content in user_files.items():
            target.write(f"{config}/{path}", content, owner)
        target.write(POLKIT_ADMIN_RULE_PATH, POLKIT_ADMIN_RULE, (0, 0))
        target.write(PICKER_PATH, picker, (0, 0), mode=0o755)
        if not vmsvga_software:
            target.link("etc/systemd/system/bluetooth.target.wants/bluetooth.service",
                        f"/{SYSTEM_UNIT_DIR}/bluetooth.service", (0, 0))
        target.write("usr/share/gentoo-installer/hyprland-first-start.txt", guide, (0, 0))
        target.write("etc/NetworkManager/conf.d/20-gentoo-installer.conf",
                     "[main]\ndns=systemd-resolved\n", (0, 0))
        target.link(f"{units}/{UWSM_TARGET}.wants/{PROFILE_TARGET}", f"../{PROFILE_TARGET}", owner)
        for unit in ("pipewire.socket", "pipewire-pulse.socket"):
            target.link(f"{units}/sockets.target.wants/{unit}", f"/{USER_UNIT_DIR}/{unit}", owner)
        target.link(f"{units}/pipewire.service.wants/wireplumber.service",
                    f"/{USER_UNIT_DIR}/wireplumber.service", owner)
        target.link("etc/systemd/system/multi-user.target.wants/NetworkManager.service",
                    f"/{SYSTEM_UNIT_DIR}/NetworkManager.service", (0, 0))
        if login == "sddm":
            seed_sddm(target, username)
            target.link("etc/systemd/system/display-manager.service",
                        f"/{SYSTEM_UNIT_DIR}/sddm.service", (0, 0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--username")
    action.add_argument("--check-stage", action="store_true")
    parser.add_argument("--login", choices=("sddm", "tty"), default="sddm")
    parser.add_argument("--xkb-layouts", default="us")
    parser.add_argument("--xkb-variants", default="")
    parser.add_argument("--xkb-options", default="")
    parser.add_argument("--monitor", action="append", default=[])
    parser.add_argument("--natural-scroll", action="store_true")
    parser.add_argument("--pointer-speed", default="0")
    parser.add_argument("--language", choices=("en", "pl"), default="en")
    parser.add_argument("--vmsvga-software", action="store_true")
    args = parser.parse_args()
    try:
        if args.check_stage:
            check_hyprland_stage(args.root, login=args.login, vmsvga_software=args.vmsvga_software)
            print("Hyprland stage components and boot targets passed preflight.")
            return
        configure_hyprland_session(
            args.root, args.username, login=args.login, xkb_layouts=args.xkb_layouts,
            xkb_variants=args.xkb_variants, xkb_options=args.xkb_options,
            monitors=args.monitor, natural_scroll=args.natural_scroll,
            pointer_speed=args.pointer_speed, language=args.language, vmsvga_software=args.vmsvga_software,
        )
    except (OSError, ValueError, configparser.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
