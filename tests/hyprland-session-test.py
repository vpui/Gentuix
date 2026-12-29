#!/usr/bin/env python3
"""Verify offline Hyprland session setup on synthetic Linux targets."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from runpy import run_path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import hyprland_session as session


@unittest.skipUnless(sys.platform == "linux" and os.geteuid() == 0, "offline Linux target test needs root")
class HyprlandSessionTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="gentoo-hyprland-test-")
        self.addCleanup(self.temporary.cleanup)
        self.sandbox = Path(self.temporary.name)
        self.root = self.sandbox / "target"
        self.owner = 1234, 1234
        self.home = self.root / "home/example"
        self.home.mkdir(parents=True)
        os.chown(self.home, *self.owner)
        self.put("etc/passwd", "root:x:0:0:root:/root:/bin/bash\n"
                 "sddm:x:219:219:SDDM:/var/lib/sddm:/sbin/nologin\n"
                 "example:x:1234:1234:Example:/home/example:/bin/bash\n")
        for cpv, repository in session.PACKAGES:
            self.put(f"var/db/pkg/{cpv}/repository", repository + "\n")
        self.put(f"{session.SYSTEM_UNIT_DIR}/bluetooth.service", "")
        self.put(f"var/db/pkg/{session.GTK_POLKIT_CPV}/repository", "gentoo\n")
        self.put(session.GTK_POLKIT_EXECUTABLE.lstrip("/"), "", 0o755)
        self.put(f"var/db/pkg/{session.HYPRLAND_CPV}/USE", "systemd uwsm guiutils lua_single_target_lua5-4\n")
        for executable in (
            "Hyprland", "foot", "rofi", "hyprctl", "hyprlock", "mako", "nm-applet", "nmtui",
            "light", "pavucontrol", "qt6ct", "start-hyprland", "swaybg", "systemctl", "uwsm", "waybar", "wpctl", "Xorg",
        ):
            self.put(f"usr/bin/{executable}", "", 0o755)
        for unit in (
            "wayland-session@.target", "hyprpolkitagent.service", "hypridle.service", "mako.service",
            "pipewire.socket", "pipewire-pulse.socket", "wireplumber.service",
            "xdg-desktop-portal.service", "xdg-desktop-portal-hyprland.service",
            "xdg-desktop-portal-gtk.service",
        ):
            self.put(f"{session.USER_UNIT_DIR}/{unit}", "")
        for path in (
            "etc/pam.d/hyprlock", f"{session.SYSTEM_UNIT_DIR}/NetworkManager.service",
            f"{session.SYSTEM_UNIT_DIR}/sddm.service",
            "usr/share/xdg-desktop-portal/portals/gtk.portal", "usr/share/xdg-desktop-portal/portals/hyprland.portal",
        ):
            self.put(path, "")
        self.put("usr/share/wayland-sessions/hyprland.desktop", "Exec=/usr/bin/start-hyprland\n")
        self.put("usr/share/wayland-sessions/hyprland-uwsm.desktop", f"Exec={session.LOGIN_COMMAND}\n")
        self.put(f"{session.SYSTEM_UNIT_DIR}/graphical.target", "[Unit]\nWants=display-manager.service\n")
        (self.root / session.SYSTEM_UNIT_DIR / "default.target").symlink_to("graphical.target")
        self.put("etc/sddm.conf.d/01gentoo.conf", "[General]\nDisplayServer=x11\n")

    def put(self, path, text, mode=0o644):
        entry = self.root / path
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.write_text(text)
        entry.chmod(mode)

    def test_sddm_session_config_and_retry(self):
        for _ in range(2):
            session.configure_hyprland_session(
                self.root, "example", xkb_layouts="us,pl", xkb_options="grp:alt_shift_toggle",
                monitors=("DP-1,1920x1080@60,0x0,1.25",), language="pl", vmsvga_software=True,
            )
        config = self.home / ".config"
        lua = config / "hypr/hyprland.lua"
        self.assertIn('kb_layout = "us,pl"', lua.read_text())
        self.assertIn("scale = 1.25", lua.read_text())
        self.assertIn(session.LOCK_COMMAND, lua.read_text())
        self.assertIn("fade_on_empty = false", (config / "hypr/hyprlock.conf").read_text())
        self.assertEqual((lua.stat().st_uid, lua.stat().st_gid), self.owner)
        self.assertIn("Otwarcie tej pomocy", (self.root / "usr/share/gentoo-installer/hyprland-first-start.txt").read_text())
        env = (config / "uwsm/env-hyprland.d/50-gentoo-installer").read_text().splitlines()
        self.assertIn("export LIBGL_ALWAYS_SOFTWARE=true", env)
        self.assertIn("export AQ_NO_ATOMIC=1", env)
        self.assertIn("FileChooser=gtk", (config / "xdg-desktop-portal/hyprland-portals.conf").read_text())
        self.assertIn("ScreenCast=hyprland", (config / "xdg-desktop-portal/hyprland-portals.conf").read_text())
        units = config / "systemd/user"
        target_link = units / f"{session.UWSM_TARGET}.wants/{session.PROFILE_TARGET}"
        self.assertEqual(target_link.resolve(), units / session.PROFILE_TARGET)
        self.assertIn(f"{session.GTK_POLKIT_SERVICE} hypridle.service mako.service", target_link.read_text())
        self.assertNotIn("hyprpolkitagent.service", target_link.read_text())
        agent = (units / session.GTK_POLKIT_SERVICE).read_text()
        self.assertIn(f"ExecStart={session.GTK_POLKIT_EXECUTABLE}", agent)
        self.assertIn("Environment=GDK_BACKEND=wayland", agent)
        self.assertIn("Hidden=true", (config / session.GTK_POLKIT_AUTOSTART).read_text())
        rule = self.root / session.POLKIT_ADMIN_RULE_PATH
        self.assertIn('return ["unix-group:wheel"]', rule.read_text())
        self.assertEqual((rule.stat().st_uid, rule.stat().st_gid), (0, 0))
        picker = self.root / session.PICKER_PATH
        self.assertIn(f"custom_picker_binary = /{session.PICKER_PATH}", (config / "hypr/xdph.conf").read_text())
        self.assertIn("force_shm = 1", (config / "hypr/xdph.conf").read_text())
        self.assertNotIn("XF86", lua.read_text())
        self.assertFalse((self.root / "etc/systemd/system/bluetooth.target.wants").exists())
        self.assertEqual((picker.stat().st_uid, picker.stat().st_mode & 0o777), (0, 0o755))
        self.assertEqual(os.readlink(units / "sockets.target.wants/pipewire-pulse.socket"),
                         f"/{session.USER_UNIT_DIR}/pipewire-pulse.socket")
        self.assertEqual(os.readlink(self.root / "etc/systemd/system/display-manager.service"),
                         f"/{session.SYSTEM_UNIT_DIR}/sddm.service")
        state = self.root / "var/lib/sddm/state.conf"
        self.assertIn("Session=/usr/share/wayland-sessions/hyprland-uwsm.desktop", state.read_text())
        self.assertIn("User=example", state.read_text())
        self.assertEqual((state.stat().st_uid, state.stat().st_gid), (219, 219))
        self.assertTrue((self.root / "etc/systemd/system/multi-user.target.wants/NetworkManager.service").is_symlink())

    def test_real_graphics_use_the_gpu_and_laptop_controls(self):
        session.configure_hyprland_session(self.root, "example", language="pl")
        config = self.home / ".config"
        env = (config / "uwsm/env-hyprland.d/50-gentoo-installer").read_text()
        self.assertNotIn("LIBGL_ALWAYS_SOFTWARE", env)
        self.assertNotIn("AQ_NO_ATOMIC", env)
        lua = (config / "hypr/hyprland.lua").read_text()
        for key in ("XF86AudioRaiseVolume", "XF86AudioMicMute", "XF86MonBrightnessDown", 'scale = "auto"'):
            self.assertIn(key, lua)
        self.assertNotIn("force_shm", (config / "hypr/xdph.conf").read_text())
        self.assertIn('"battery"', (config / "waybar/config").read_text())
        self.assertIn(session.GTK_POLKIT_SERVICE, (config / "systemd/user" / session.PROFILE_TARGET).read_text())
        self.assertIn("bluetoothctl", (self.root / "usr/share/gentoo-installer/hyprland-first-start.txt").read_text())
        self.assertTrue((self.root / "etc/systemd/system/bluetooth.target.wants/bluetooth.service").is_symlink())
        (self.root / "usr/bin/light").unlink()
        session.check_hyprland_stage(self.root, vmsvga_software=True)
        with self.assertRaises(FileNotFoundError):
            session.check_hyprland_stage(self.root)

    def test_tty_path_without_sddm_installed(self):
        (self.root / f"{session.SYSTEM_UNIT_DIR}/sddm.service").unlink()
        (self.root / "usr/share/wayland-sessions/hyprland-uwsm.desktop").unlink()
        session.configure_hyprland_session(self.root, "example", login="tty")
        help_text = (self.root / "usr/share/gentoo-installer/hyprland-first-start.txt").read_text()
        self.assertIn(session.LOGIN_COMMAND, help_text)
        env = (self.home / ".config/uwsm/env-hyprland.d/50-gentoo-installer").read_text()
        self.assertNotIn("LIBGL_ALWAYS_SOFTWARE", env)
        self.assertNotIn("AQ_NO_ATOMIC", env)
        self.assertFalse((self.root / "etc/systemd/system/display-manager.service").is_symlink())

    def test_preflight_validates_graphical_target_and_greeter_without_writes(self):
        session.check_hyprland_stage(self.root)
        agent = self.root / session.GTK_POLKIT_EXECUTABLE.lstrip("/")
        agent.unlink()
        for software in (True, False):
            with self.assertRaises(FileNotFoundError):
                session.check_hyprland_stage(self.root, vmsvga_software=software)
        self.put(session.GTK_POLKIT_EXECUTABLE.lstrip("/"), "", 0o755)
        default = self.root / session.SYSTEM_UNIT_DIR / "default.target"
        default.unlink()
        default.symlink_to("multi-user.target")
        with self.assertRaisesRegex(ValueError, "does not reach graphical.target"):
            session.check_hyprland_stage(self.root)
        default.unlink()
        default.symlink_to("graphical.target")
        (self.root / "usr/bin/Xorg").unlink()
        with self.assertRaises(FileNotFoundError):
            session.check_hyprland_stage(self.root)
        self.assertFalse((self.home / ".config").exists())

    def test_rejects_mismatched_cpv_repository_without_writes(self):
        self.put(f"var/db/pkg/{session.HYPRLAND_CPV}/repository", "local\n")
        with self.assertRaisesRegex(ValueError, "Wrong installed repository"):
            session.configure_hyprland_session(self.root, "example")
        self.assertFalse((self.home / ".config").exists())

    def test_share_picker_rejects_malformed_or_ambiguous_outputs(self):
        picker = Path(session.__file__).with_name("hyprland-share-picker.py")
        choices = run_path(str(picker))["monitor_choices"]
        self.assertEqual(choices("5:DP-12:-100:0:1920:1080;5:HDMI1:0:0:1280:800;"), {
            "DP-12": "DP-12 (1920 x 1080)", "HDMI1": "HDMI1 (1280 x 800)",
        })
        self.assertEqual(choices("4:DP-12:0:0:1920:1080;"), {})
        self.assertEqual(choices("3:DP1:0:0:1920:1080;3:DP1:0:0:640:480;"), {})
        self.assertEqual(choices("3:DP1:0:0:0:1080;"), {})

    def test_preflight_rejects_incompatible_use_or_compositor_entry(self):
        atom = f"var/db/pkg/{session.HYPRLAND_CPV}"
        self.put(f"{atom}/USE", "systemd uwsm guiutils lua_single_target_lua5-4 hyprpm\n")
        with self.assertRaisesRegex(ValueError, "USE flags"):
            session.check_hyprland_stage(self.root)
        self.put(f"{atom}/USE", "systemd uwsm guiutils lua_single_target_lua5-4\n")
        self.put("usr/share/wayland-sessions/hyprland.desktop", "Exec=/usr/bin/other-compositor\n")
        with self.assertRaisesRegex(ValueError, "does not run the expected Hyprland launcher"):
            session.check_hyprland_stage(self.root)

    def test_rejects_link_outside_root_and_preserves_existing_content(self):
        external = self.sandbox / "external"
        external.mkdir()
        (self.home / ".config").symlink_to(external, target_is_directory=True)
        with self.assertRaises(OSError):
            session.configure_hyprland_session(self.root, "example")
        self.assertEqual(list(external.iterdir()), [])
        (self.home / ".config").unlink()
        self.put("home/example/.config/hypr/hyprland.lua", "-- my configuration\n")
        with self.assertRaisesRegex(ValueError, "Existing configuration would be overwritten"):
            session.configure_hyprland_session(self.root, "example")
        self.assertEqual((self.home / ".config/hypr/hyprland.lua").read_text(), "-- my configuration\n")

    def test_rejects_invalid_keyboard_and_host_root(self):
        with self.assertRaisesRegex(ValueError, "identyfikatorów układu XKB"):
            session.configure_hyprland_session(self.root, "example", xkb_layouts="us;unexpected-command")
        with self.assertRaisesRegex(ValueError, "offline install root"):
            session.configure_hyprland_session(Path("/"), "example")
        self.assertFalse((self.home / ".config").exists())


if __name__ == "__main__":
    unittest.main()
