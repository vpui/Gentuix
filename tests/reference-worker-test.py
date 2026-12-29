"""Exercise reference archive publication and machine identity without disk devices."""

import errno
import hashlib
import io
import json
import os
from pathlib import Path
from runpy import run_path
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
from types import SimpleNamespace
import unittest
from contextlib import ExitStack
from unittest.mock import Mock, patch

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import reference_boot
import reference_storage
import reference_wizard
from reference_storage import Refusal, check_ext4_workspace_state


class ReferenceWorkerTests(unittest.TestCase):
    def setUp(self):
        # The computer that runs the tests may have started in either mode.
        firmware = patch.object(reference_boot, "live_firmware", return_value="uefi")
        firmware.start()
        self.addCleanup(firmware.stop)

    def test_workspace_ext4_errors_block_preparation(self):
        with tempfile.TemporaryFile() as backing:
            fd = backing.fileno()
            for state in (0, 1):
                os.pwrite(fd, b"\x53\xef" + state.to_bytes(2, "little"), 1024 + 0x38)
                check_ext4_workspace_state(fd)
            for state in (2, 3):
                os.pwrite(fd, b"\x53\xef" + state.to_bytes(2, "little"), 1024 + 0x38)
                with self.assertRaisesRegex(Refusal, "e2fsck"):
                    check_ext4_workspace_state(fd)
            os.pwrite(fd, b"\x00\x00", 1024 + 0x38)
            with self.assertRaisesRegex(Refusal, "superblock"):
                check_ext4_workspace_state(fd)
            os.ftruncate(fd, 0)
            with self.assertRaisesRegex(Refusal, "superblock"):
                check_ext4_workspace_state(fd)

    def test_incomplete_installation_blocks_changed_plan_for_the_same_disk(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        apply = worker["apply_plan"]
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            target = {"stable_id": "serial:vm-test", "layout_sha256": "old layout"}
            digest = "a" * 64
            args = SimpleNamespace(target="test-target")
            failure = OSError(errno.ENOSPC, "No space left on device")
            report = Mock()

            def failing_write(_args, _workspace, _plan, _archive, target_fd, _digest, _password, _report, _passphrase):
                os.close(target_fd)
                journal = workspace / f"journal-{digest}.jsonl"
                with journal.open("w", encoding="utf-8") as log:
                    worker["stage"](log, "extract_prepared_system", Mock(side_effect=failure), report)

            fd = os.open(os.devnull, os.O_RDONLY)
            with patch.object(os, "unshare"), patch.dict(
                apply.__globals__, run=Mock(), identity=Mock(return_value=(target, fd)),
                assert_same=Mock(), facts_for=Mock(), gate=Mock(), perform=failing_write,
            ):
                with self.assertRaises(OSError) as caught:
                    apply(args, workspace, {}, {"target": target, "configuration": {"disk_encryption": "none"}}, b"plan", None, digest, "test-secret", report)
                self.assertEqual(caught.exception.errno, errno.ENOSPC)

            marker = worker["incomplete_target_path"](workspace, target)
            evidence = json.loads(marker.read_text(encoding="utf-8"))
            self.assertEqual(evidence["plan_sha256"], digest)
            log = (workspace / evidence["journal"]).read_text(encoding="utf-8")
            self.assertEqual([json.loads(line)["state"] for line in log.splitlines()], ["started", "failed"])
            self.assertNotIn("test-secret", log + marker.read_text(encoding="utf-8"))

            modified = dict(target, layout_sha256="new GPT layout")
            with self.assertRaisesRegex(worker["Refusal"], "unfinished installation"):
                worker["require_inactive_target"](workspace, modified)
            with ExitStack() as stack, patch.dict(worker["lock_plan"].__globals__, lock=Mock()):
                with self.assertRaisesRegex(worker["Refusal"], "unfinished installation"):
                    worker["lock_plan"](stack, workspace, modified, "b" * 64)
                worker["lock_plan"](stack, workspace, {"stable_id": "serial:different-vm"}, "b" * 64)

    def test_completion_clears_the_disk_marker_but_preserves_the_journal(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        apply = worker["apply_plan"]
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            target = {"stable_id": "serial:vm-test"}
            digest = "c" * 64
            marker = worker["incomplete_target_path"](workspace, target)
            journal = workspace / f"journal-{digest}.jsonl"

            def complete(_args, _workspace, _plan, _archive, target_fd, _digest, _password, _report, _passphrase):
                os.close(target_fd)
                self.assertTrue(marker.exists())
                journal.touch()

            fd = os.open(os.devnull, os.O_RDONLY)
            with patch.object(os, "unshare"), patch.dict(
                apply.__globals__, run=Mock(), identity=Mock(return_value=(target, fd)),
                assert_same=Mock(), facts_for=Mock(), gate=Mock(), perform=complete,
            ):
                apply(SimpleNamespace(target="test-target"), workspace, {}, {"target": target, "configuration": {"disk_encryption": "none"}},
                      b"plan", None, digest, "test-secret", Mock())

            self.assertFalse(marker.exists())
            self.assertTrue(journal.exists())
            with ExitStack() as stack, patch.dict(worker["lock_plan"].__globals__, lock=Mock()):
                with self.assertRaisesRegex(worker["Refusal"], "journal already exists"):
                    worker["lock_plan"](stack, workspace, target, digest)
                worker["lock_plan"](stack, workspace, target, "d" * 64)

    def test_workspace_full_when_recording_intent_prevents_any_disk_write(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        apply = worker["apply_plan"]
        target = {"stable_id": "serial:vm-test"}
        write_disk = Mock()
        fd = os.open(os.devnull, os.O_RDONLY)
        full = Mock(side_effect=OSError(errno.ENOSPC, "No space left on device"))
        with tempfile.TemporaryDirectory() as directory, patch.object(os, "unshare"), patch.dict(
            apply.__globals__, run=Mock(), identity=Mock(return_value=(target, fd)),
            assert_same=Mock(), facts_for=Mock(), gate=Mock(), seal_file=full, perform=write_disk,
        ):
            with self.assertRaises(OSError) as caught:
                apply(SimpleNamespace(target="test-target"), Path(directory), {}, {"target": target, "configuration": {"disk_encryption": "none"}},
                      b"plan", None, "e" * 64, "test-secret", Mock())
            self.assertEqual(caught.exception.errno, errno.ENOSPC)
        write_disk.assert_not_called()
        with self.assertRaises(OSError) as closed:
            os.fstat(fd)
        self.assertEqual(closed.exception.errno, errno.EBADF)

    def test_archive_published_after_verification(self):
        prep = run_path(str(TOOLS / "prepare-reference.py"))
        with tempfile.TemporaryDirectory() as directory:
            work = prep["Work"](Path(directory))
            example = work.root / "example"
            example.write_bytes(b"snapshot content")
            keyring = work.root / "etc/portage/gnupg"
            keyring.mkdir(parents=True)
            (keyring / "private-key").write_bytes(b"temporary trust anchor")
            staging = keyring.with_name("gnupg.getuto.tmp")
            staging.mkdir()
            (staging / "private-key").write_bytes(b"unfinished trust anchor")
            (keyring.parent / "make.conf").touch()
            partial = work.run_dir / "rootfs.tar.zst.partial"
            partial.write_bytes(b"incomplete")
            with self.assertRaises(prep["PreparationError"]):
                prep["snapshot"](work)
            self.assertFalse((work.run_dir / "rootfs.tar.zst").exists())
            partial.unlink()
            material = prep["snapshot"](work)
            archive = work.workspace / material["path"]
            self.assertFalse(partial.exists())
            self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), material["sha256"])
            self.assertEqual(subprocess.check_output(["tar", "-xOf", archive, "./example"]), example.read_bytes())
            members = subprocess.check_output(["tar", "--list", "--file", archive], text=True).splitlines()
            self.assertIn("./etc/portage/make.conf", members)
            self.assertFalse(any(name.startswith("./etc/portage/gnupg") for name in members))

    def inspect_disk(self, replies, removable="0"):
        """Run identity() against a sysfs fixture whose udev answers arrive in the given order."""
        clock = [0.0]
        queries = []

        def udev(*args, **kwargs):
            queries.append(args)
            extra = replies[min(len(queries), len(replies)) - 1]
            return SimpleNamespace(stdout=f"DEVTYPE=disk\nDEVNAME={disk}\n{extra}")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            disk = root / "sda"
            disk.write_bytes(bytes(4096))
            block = root / "block"
            (block / "slaves").mkdir(parents=True)
            for name, value in (("ro", "0"), ("removable", removable), ("size", "8")):
                (block / name).write_text(value)
            with patch.multiple(
                reference_storage, mounts=Mock(), protect_live=Mock(return_value=set()), workspace_mount=Mock(),
                stable_device=Mock(return_value=disk), device_number=Mock(return_value="8:0"),
                sys_block=Mock(return_value=block), check_in_use=Mock(), run=udev,
            ), patch.object(reference_storage.stat, "S_ISBLK", return_value=True), \
                 patch.object(reference_storage.time, "monotonic", side_effect=lambda: clock[0]), \
                 patch.object(reference_storage.time, "sleep", side_effect=lambda delay: clock.__setitem__(0, clock[0] + delay)):
                try:
                    facts, fd = reference_storage.identity(Path("/dev/disk/by-id/ata-test"), root)
                    os.close(fd)
                    return facts, clock[0]
                except Refusal as error:
                    return error, clock[0]

    def test_removable_target_is_accepted_only_on_a_physical_machine(self):
        for physical in (True, False):
            with self.subTest(physical=physical), \
                    patch.object(reference_storage, "physical_machine", return_value=physical):
                result, _ = self.inspect_disk(["ID_SERIAL=Samsung_Flash_Drive_0123-0:0\n"], removable="1")
                if physical:
                    self.assertEqual(result["stable_id"], "serial:Samsung_Flash_Drive_0123-0:0")
                else:
                    self.assertIn("removable", str(result))

    def test_disk_identity_waits_for_a_late_udev_record(self):
        facts, elapsed = self.inspect_disk(["", "", "ID_SERIAL=VBOX_HARDDISK_VB1\n"])
        self.assertEqual(facts["stable_id"], "serial:VBOX_HARDDISK_VB1")
        self.assertGreater(elapsed, 0)

    def test_disk_identity_does_not_delay_a_complete_udev_record(self):
        facts, elapsed = self.inspect_disk(["ID_WWN=0x5000c500\nID_SERIAL=disk1\n"])
        self.assertEqual(facts["stable_id"], "wwn:0x5000c500")
        self.assertEqual(elapsed, 0)

    def test_disk_without_identity_is_refused_after_a_bounded_wait(self):
        refusal, elapsed = self.inspect_disk([""])
        self.assertIsInstance(refusal, Refusal)
        self.assertIn("lacks a usable WWN or serial number", str(refusal))
        self.assertGreaterEqual(elapsed, 5)
        self.assertLessEqual(elapsed, 15)

    def live_mount(self, root, source, *, partition=False):
        """Create the sysfs view of one live medium and return its mount records."""
        disk = root / "devices/pci/block" / source
        live = disk / (source + "1") if partition else disk
        for path, number in ((disk, "8:16"), (disk / (source + "1"), "8:17")):
            path.mkdir(parents=True, exist_ok=True)
            (path / "dev").write_text(number)
        (disk / (source + "1") / "partition").write_text("1")
        (root / "loop/loop").mkdir(parents=True)
        (root / "loop/loop/backing_file").write_text("/run/initramfs/live/image.squashfs")
        number = (live / "dev").read_text()
        mount = reference_storage.Mount
        records = [mount("0:1", Path("/"), "overlay", "LiveOS_rootfs", "rw"),
                   mount(number, Path("/run/initramfs/live"), "iso9660", f"/dev/{live.name}", "ro"),
                   mount("7:0", Path("/run/rootfsbase"), "squashfs", "/dev/loop0", "ro")]
        return records, number, live

    def protect(self, records, number, live, root, *, physical):
        class Blocks:
            def __truediv__(self, value):
                return {"7:0": root / "loop", number: live}.get(value, root / "absent")

        real_stat = os.stat

        def device_stat(path, **options):
            return SimpleNamespace(st_mode=0) if str(path).startswith("/dev/sd") else real_stat(path, **options)

        with patch.multiple(
            reference_storage, SYS_BLOCK=Blocks(), sys_block=lambda _: live, device_number=lambda _: number,
            run=lambda *a, **k: SimpleNamespace(stdout="gentoo-amd64-livegui\n"),
            read=lambda path: "root=live:CDLABEL=gentoo-amd64-livegui quiet" if str(path) == "/proc/cmdline"
            else Path(path).read_text().strip(), physical_machine=lambda: physical,
        ), patch.object(reference_storage.os, "stat", side_effect=device_stat), \
             patch.object(reference_storage.stat, "S_ISBLK", return_value=True):
            return reference_storage.protect_live(records)

    def test_usb_live_medium_protects_its_whole_disk_on_a_physical_machine(self):
        for partition in (False, True):
            with self.subTest(partition=partition), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                records, number, live = self.live_mount(root, "sdb", partition=partition)
                protected = self.protect(records, number, live, root, physical=True)
                self.assertLessEqual({"8:16", "8:17"}, protected)

    def test_usb_live_medium_is_not_accepted_in_the_reference_vm(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            records, number, live = self.live_mount(root, "sdb")
            with self.assertRaisesRegex(Refusal, "live origin"):
                self.protect(records, number, live, root, physical=False)

    def machine(self, product, vendor, *, authorized, secure_boot=b"\0"):
        variable = SimpleNamespace(read_bytes=lambda: b"\6\0\0\0" + secure_boot)
        answers = {"product_name": product, "sys_vendor": vendor}
        with patch.object(reference_storage, "read", side_effect=lambda path: answers[Path(path).name]), \
             patch.object(reference_storage, "PHYSICAL_AUTHORIZED", authorized), \
             patch.object(Path, "is_dir", return_value=True), patch.object(Path, "glob", return_value=[variable]):
            reference_storage.check_fixture()
            return reference_storage.physical_machine()

    def test_physical_machine_needs_explicit_authorization(self):
        self.assertFalse(self.machine("VirtualBox", "innotek GmbH", authorized=False))
        with self.assertRaisesRegex(Refusal, "--physical-machine"):
            self.machine("ThinkPad X1", "LENOVO", authorized=False)
        self.assertTrue(self.machine("ThinkPad X1", "LENOVO", authorized=True))
        self.assertFalse(self.machine("VirtualBox", "innotek GmbH", authorized=True))
        with self.assertRaisesRegex(Refusal, "Secure Boot"):
            self.machine("ThinkPad X1", "LENOVO", authorized=True, secure_boot=b"\1")

    def test_nvme_identifier_matches_the_alias_seen_by_the_wizard(self):
        identifier = "eui.0025385b21404a5d"
        disk = {"stable_id": "wwn:" + identifier, "device_number": "259:0", "size_bytes": 4096}
        choice = {"device_number": "259:0", "size_bytes": 4096, "by_id": ["nvme-" + identifier]}
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "dev").write_text("259:0")
            with patch.object(reference_wizard, "sys_block", return_value=Path(directory)):
                reference_wizard.verify_selection(choice, disk)
                for aliases in (["nvme-eui.0000000000000000"], ["ata-" + identifier], []):
                    with self.subTest(aliases=aliases), self.assertRaisesRegex(Refusal, "differs"):
                        reference_wizard.verify_selection({**choice, "by_id": aliases}, disk)

    def test_hardware_materials_are_separate_from_the_reference_guest(self):
        material = run_path(str(TOOLS / "prepare-reference.py"))["online_material"]
        for desktop in ("none", "plasma", "gnome", "xfce", "lxqt", "mate", "cinnamon", "i3"):
            names = {material(desktop, "systemd"), material(desktop, "systemd", "open")}
            if desktop != "none":
                names |= {material(desktop, "systemd", "nvidia-580"), material(desktop, "systemd", "nvidia-595")}
            self.assertEqual(len(names), 2 if desktop == "none" else 4)
            self.assertNotIn(None, names)
        self.assertEqual(len({material("hyprland", "systemd"), material("hyprland", "systemd", "open"), None}), 3)
        for desktop, init, hardware in (("none", "systemd", "nvidia-595"), ("none", "openrc", "open"),
                                        ("hyprland", "systemd", "nvidia-595"), ("xfce", "systemd", "unknown")):
            with self.subTest(desktop=desktop, init=init, hardware=hardware):
                self.assertIsNone(material(desktop, init, hardware))

    def configured_portage(self, desktop, hardware):
        preparer = run_path(str(TOOLS / "prepare-reference.py"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            etc = root / "etc/portage"
            etc.mkdir(parents=True)
            (etc / "make.conf").touch()
            (etc / "make.profile").symlink_to("/old/profile")
            reference = preparer["ONLINE_DESKTOPS"].get(desktop)
            profile = reference.portage_profile if reference else preparer["PROFILE"]
            (root / "var/db/repos/gentoo/profiles" / profile).mkdir(parents=True)
            preparer["configure_portage"](SimpleNamespace(root=root), desktop, hardware=hardware)
            files = {str(path.relative_to(root)): path.read_text() for path in (root / "etc").rglob("*")
                     if path.is_file() and not path.is_symlink()}
        return files

    def test_hardware_preparation_selects_drivers_firmware_and_exact_licences(self):
        files = self.configured_portage("xfce", "nvidia-595")
        self.assertIn('VIDEO_CARDS="amdgpu fbdev intel nouveau radeon radeonsi vesa nvidia"', files["etc/portage/make.conf"])
        self.assertIn('ACCEPT_LICENSE="-* @FREE"', files["etc/portage/make.conf"])
        self.assertEqual(files["etc/portage/package.license/gentuix-hardware"],
                         "=sys-kernel/linux-firmware-20261019 linux-fw-redistributable\n"
                         "=sys-firmware/intel-microcode-20261110_p20261111 intel-ucode\n"
                         "=x11-drivers/nvidia-drivers-595.112.13 NVIDIA-2025\n")
        self.assertIn("nvidia-drivers-595.112.13 X dist-kernel modules", files["etc/portage/package.use/gentuix-hardware"])
        dracut = files["etc/dracut.conf.d/90-gentoo-installer-reference.conf"]
        self.assertIn('early_microcode="yes"', dracut)
        self.assertNotIn("fw_dir", dracut)
        self.assertIn("omit_drivers", dracut)

    def test_reference_guest_preparation_is_unchanged(self):
        files = self.configured_portage("xfce", None)
        self.assertIn('VIDEO_CARDS="vmware"', files["etc/portage/make.conf"])
        self.assertNotIn("etc/portage/package.license/gentuix-hardware", files)
        self.assertIn('fw_dir="/var/empty"', files["etc/dracut.conf.d/90-gentoo-installer-reference.conf"])

    def test_driver_sources_are_allowed_only_for_their_hardware_profile(self):
        module = run_path(str(TOOLS / "prepare-reference.py"))
        read = module["resolution_transactions"]
        row = "[ebuild  N     ] x11-drivers/nvidia-drivers-595.112.13:0/595::gentoo USE=\"dist-kernel\" 42 KiB\n"
        self.assertEqual(len(read(row, "xfce", "nvidia-595")), 1)
        for hardware, line in ((None, row), ("open", row), ("nvidia-580", row),
                               ("nvidia-595", row.replace(".13:", ".14:"))):
            with self.subTest(hardware=hardware), self.assertRaises(module["PreparationError"]):
                read(line, "xfce", hardware)

    def test_hardware_plan_is_bound_to_the_prepared_drivers(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        read = worker["desktop_configuration"]
        desktop = {"desktop_profile": "xfce", "desktop_variant": "lightdm-x11", "hardware_profile": "nvidia-595"}
        self.assertEqual(read(desktop), desktop)
        self.assertEqual(read({"desktop_profile": "none", "hardware_profile": "open"}),
                         {"desktop_profile": "none", "hardware_profile": "open"})
        for change in ({"desktop_variant": "lightdm-x11-vmsvga"}, {"hardware_profile": "nvidia-390"},
                       {"desktop_profile": "hyprland", "desktop_variant": "sddm-uwsm"}):
            with self.subTest(change=change), self.assertRaises(worker["Refusal"]):
                read({**desktop, **change})
        with self.assertRaises(worker["Refusal"]):
            read({"desktop_profile": "none", "hardware_profile": "nvidia-595"})
        hyprland = {"desktop_profile": "hyprland", "desktop_variant": "sddm-uwsm", "hardware_profile": "open"}
        self.assertEqual(read(hyprland), hyprland)

    def test_hyprland_packages_follow_the_graphics_of_the_computer(self):
        policy = run_path(str(TOOLS / "prepare-hyprland.py"))["package_policy"]
        self.assertIn("mesa::gentoo[video_cards_vmware]", policy()[1])
        use, packages = policy("open")
        self.assertNotIn("vmware", packages)
        self.assertIn("mesa::gentoo[video_cards_intel]", packages)
        self.assertIn("dev-libs/light::gentoo", packages)
        self.assertIn("gui-apps/waybar pipewire", use)
        self.assertNotIn("dev-libs/light", policy()[1])

    def test_hyprland_extends_the_prepared_console_system(self):
        build = run_path(str(TOOLS / "prepare-reference.py"))["build_prepared"]
        calls = []
        console, desktop = {"packages": ["console"]}, {"packages": ["desktop"]}

        def add_desktop(_work, base, boot, overlay, distfiles, _prep, *, hardware, report):
            calls.append((base, boot, overlay, distfiles, hardware))
            return desktop

        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            root = workspace / "root"
            for path in ("usr/lib/firmware", "usr/bin/cryptsetup", "usr/share/shim/BOOTX64.EFI", "usr/share/shim/mmx64.efi"):
                (root / path).mkdir(parents=True)
            work = SimpleNamespace(root=root, log=workspace / "prepare.log", unpack=Mock())
            sources = SimpleNamespace(stage3="stage3", digests="digests", keyring="key", repo_archive="tree",
                                      kernel_artifact="kernel")
            configure, packages, publish = Mock(), Mock(return_value=console), Mock()
            with patch.dict(build.__globals__, verify_stage=Mock(return_value={}), verify_repository=Mock(),
                            verify_kernel=Mock(), isolate_mounts=Mock(), Work=lambda _: work,
                            configure_portage=configure, installed_packages=Mock(),
                            prepare_boot=Mock(return_value="boot"), prepare_packages=packages,
                            protected_path=Mock(), run_path=lambda _: {"add_desktop": add_desktop},
                            snapshot=Mock(return_value={}), publish=publish):
                build(workspace, sources, {}, Mock(), desktop="hyprland", hardware="open",
                      hyprland=SimpleNamespace(overlay="overlay", distfiles="cache"))
        self.assertEqual(calls, [(console, "boot", "overlay", "cache", "open")])
        self.assertEqual(configure.call_args.args[1], "none")
        self.assertEqual(packages.call_args.args[3], "none")
        result, name = publish.call_args.args[1:]
        self.assertEqual(result["dependency_resolution"], desktop)
        self.assertEqual((result["desktop_profile"], result["desktop_variant"], result["hardware_profile"]),
                         ("hyprland", "sddm-uwsm", "open"))
        self.assertRegex(name, "prepared-hyprland-.*-open-")

    def test_hardware_plan_records_every_accepted_licence(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        material = {"desktop_profile": "xfce", "desktop_variant": "lightdm-x11", "hardware_profile": "nvidia-580",
                    "kernel_package": "gentoo-kernel-bin", "package_mode": "prefer_binary", "stage3": {}, "boot": {},
                    "dependency_resolution": {"packages": []}, "system_tree": {"installed_bytes": 1}}
        args = SimpleNamespace(hostname="gentoo", account="tester", system_language="pl_PL.UTF-8", timezone="UTC")
        configuration = worker["make_plan"](args, material, {})["configuration"]
        self.assertEqual(configuration["licenses"], "@FREE linux-fw-redistributable intel-ucode NVIDIA-2025")
        self.assertEqual(configuration["hardware_profile"], "nvidia-580")
        self.assertEqual(configuration["desktop_variant"], "lightdm-x11")

    def test_hardware_desktop_uses_the_real_gpu(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        configure = worker["configure_lightdm_session"]
        rendering = "etc/environment.d/80-gentuix-vmsvga.conf"
        for hardware, session in ((None, "cinnamon2d"), ("open", "cinnamon")):
            run = Mock()
            with self.subTest(hardware=hardware), tempfile.TemporaryDirectory() as directory, \
                 patch.dict(configure.__globals__, run=run):
                root = Path(directory)
                configure(root, "cinnamon", "pl", hardware)
                enabled = {name for call in run.call_args_list if "enable" in call.args for name in call.args}
                self.assertIn("NetworkManager.service", enabled)
                self.assertEqual("bluetooth.service" in enabled, hardware is not None)
                self.assertEqual((root / rendering).exists(), hardware is None)
                self.assertIn(f"user-session={session}\n", (root / "etc/lightdm/lightdm.conf.d/80-gentuix.conf").read_text())

    def test_hardware_archive_needs_bluetooth_and_driver_files_before_approval(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        check = worker["checked_boot"]
        boot = {"version": "6.18-test", "kernel": "boot/vmlinuz-test", "initramfs": "boot/initramfs-test",
                "loader": "grub-efi", "kernel_sha256": "k", "initramfs_sha256": "i"}
        files = {"etc/os-release", "usr/bin/sudo", "usr/bin/env-update", "usr/bin/grub-install",
                 "usr/lib/systemd/systemd", boot["kernel"], boot["initramfs"], "usr/lib/systemd/system/NetworkManager.service",
                 "usr/lib/systemd/system/systemd-resolved.service", "usr/lib/systemd/system/lightdm.service",
                 "usr/lib/systemd/system/bluetooth.service", "usr/lib/firmware", "usr/bin/nvidia-smi",
                 "usr/bin/cryptsetup", "usr/share/shim/BOOTX64.EFI", "usr/share/shim/mmx64.efi",
                 "usr/lib/modules/6.18-test/video/nvidia.ko", "usr/lib/modules/6.18-test/video/nvidia-drm.ko",
                 *worker["ONLINE_DESKTOPS"]["xfce"].session_files}
        sums = {boot["kernel"]: "k", boot["initramfs"]: "i"}

        def verify(entries):
            with patch.dict(check.__globals__, inspect_system_tree=lambda *_: (entries, sums)):
                check(None, boot, {"packages": []}, "xfce", hardware="nvidia-595")

        verify(files)
        for missing in ("usr/lib/systemd/system/bluetooth.service", "usr/lib/modules/6.18-test/video/nvidia.ko",
                        "usr/bin/nvidia-smi"):
            with self.subTest(missing=missing), self.assertRaisesRegex(worker["Refusal"], "lacks"):
                verify(files - {missing})

    def test_hardware_boot_entry_keeps_the_console_on_the_screen(self):
        boot = {"kernel": "boot/vmlinuz-test", "initramfs": "boot/initramfs-test.img"}
        for hardware, serial in ((None, True), ("open", False)):
            with self.subTest(hardware=hardware):
                config = reference_boot.grub_config(boot, "test-uuid", hardware=hardware)
                self.assertIn("linux /boot/vmlinuz-test root=UUID=test-uuid ro", config)
                self.assertEqual("console=ttyS0" in config, serial)

    def test_target_receives_unique_machine_identity(self):
        configure = run_path(str(TOOLS / "install-reference.py"))["configure"]
        configuration = {
            "system_language": "pl_PL.UTF-8", "timezone": "Europe/Warsaw", "hostname": "test",
            "account": "vmadmin", "kernel": "gentoo-kernel-bin", "regional_formats": "en_US.UTF-8",
            "console_keymap": "us",
        }
        identities = []
        run = Mock()
        with tempfile.TemporaryDirectory() as directory, patch.dict(configure.__globals__, run=run):
            for name in ("first", "second"):
                root = Path(directory) / name
                for folder in ("etc", "usr/share/zoneinfo/Europe", "usr/lib/systemd/system", "var/lib/portage"):
                    (root / folder).mkdir(parents=True)
                (root / "usr/share/zoneinfo/Europe/Warsaw").touch()
                for unit in ("systemd-networkd.service", "systemd-resolved.service"):
                    (root / "usr/lib/systemd/system" / unit).touch()
                (root / "etc/machine-id").symlink_to("/nonexistent-old-image-id")
                configure(root, configuration, {"root": "root-test-uuid", "esp": "esp-test-uuid"}, "lab-password")
                self.assertEqual((root / "etc/fstab").read_text(), "UUID=root-test-uuid / ext4 defaults 0 1\n"
                                 "UUID=esp-test-uuid /efi vfat umask=0077 0 2\n")
                target = root / "etc/machine-id"
                self.assertFalse(target.is_symlink())
                self.assertEqual(target.stat().st_mode & 0o777, 0o444)
                contents = target.read_text(encoding="ascii")
                self.assertRegex(contents, r"^[0-9a-f]{32}\n\Z")
                self.assertEqual((root / "etc/locale.gen").read_text(), "pl_PL.UTF-8 UTF-8\nen_US.UTF-8 UTF-8\n")
                self.assertIn("LC_TIME=en_US.UTF-8\n", (root / "etc/locale.conf").read_text())
                self.assertEqual((root / "etc/vconsole.conf").read_text(), "KEYMAP=us\n")
                run.assert_any_call("chroot", str(root), "systemctl", "--root=/", "set-default", "multi-user.target")
                # The prepared machine-id skips systemd's first-boot presets, which would enable this service.
                run.assert_any_call("chroot", str(root), "systemctl", "--root=/", "enable", "systemd-timesyncd.service")
                identities.append(contents)
            self.assertNotEqual(*identities)
        authentication = [call for call in run.call_args_list if call.args[2] in {"chpasswd", "passwd"}]
        self.assertEqual(sum(call.args[2] == "env-update" for call in run.call_args_list), 2)
        self.assertEqual(len(authentication), 4)
        self.assertTrue(all(call.kwargs["capture"] and call.kwargs["stderr"] == subprocess.PIPE
                            for call in authentication))

    def test_hyprland_plan_is_bound_to_the_prepared_variant(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        desktop_configuration = worker["desktop_configuration"]
        self.assertEqual(desktop_configuration({}), {"desktop_profile": "none"})
        desktop = {"desktop_profile": "hyprland", "desktop_variant": "sddm-uwsm-vmsvga"}
        self.assertEqual(desktop_configuration(desktop), desktop)
        with self.assertRaises(worker["Refusal"]):
            desktop_configuration({"desktop_profile": "hyprland", "desktop_variant": "openrc"})
        with self.assertRaises(worker["Refusal"]):
            desktop_configuration({"desktop_profile": "none", "desktop_variant": "sddm-uwsm-vmsvga"})

    def test_plasma_enables_the_display_manager_and_user_audio_with_networkmanager(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        configure = worker["configure_plasma_session"]
        run = Mock()
        with tempfile.TemporaryDirectory() as directory, patch.dict(configure.__globals__, run=run):
            root = Path(directory)
            configure(root, "pl,us")
            self.assertIn("LayoutList=pl,us\n", (root / "etc/xdg/kxkbrc").read_text())
            self.assertIn("dns=systemd-resolved", (root / "etc/NetworkManager/conf.d/80-gentuix-dns.conf").read_text())
            self.assertIn('return ["unix-group:wheel"]', (root / worker["POLKIT_ADMIN_RULE_PATH"]).read_text())
            systemctl = ("chroot", str(root), "systemctl", "--root=/")
            run.assert_any_call(*systemctl, "enable", "NetworkManager.service", "sddm.service")
            run.assert_any_call(*systemctl, "--global", "enable", "pipewire.socket", "pipewire-pulse.socket", "wireplumber.service")
            run.assert_any_call(*systemctl, "set-default", "graphical.target")
        desktop = {"desktop_profile": "plasma", "desktop_variant": "sddm-wayland-vmsvga"}
        self.assertEqual(worker["desktop_configuration"](desktop), desktop)
        with self.assertRaises(worker["Refusal"]):
            worker["desktop_configuration"]({**desktop, "desktop_variant": "sddm-uwsm-vmsvga"})

    def test_gnome_configures_gdm_and_both_keyboard_layouts(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        configure = worker["configure_gnome_session"]
        run = Mock()
        with tempfile.TemporaryDirectory() as directory, patch.dict(configure.__globals__, run=run):
            root = Path(directory)
            configure(root, "us,pl")
            self.assertEqual((root / "etc/dconf/profile/user").read_text(), "user-db:user\nsystem-db:gentuix\n")
            self.assertIn("sources=[('xkb', 'us'), ('xkb', 'pl')]",
                          (root / "etc/dconf/db/gentuix.d/10-input").read_text())
            self.assertIn('return ["unix-group:wheel"]', (root / worker["POLKIT_ADMIN_RULE_PATH"]).read_text())
            systemctl = ("chroot", str(root), "systemctl", "--root=/")
            run.assert_any_call(*systemctl, "enable", "NetworkManager.service", "gdm.service")
            run.assert_any_call("chroot", str(root), "dconf", "update", umask=0o022)
        desktop = {"desktop_profile": "gnome", "desktop_variant": "gdm-wayland-vmsvga"}
        self.assertEqual(worker["desktop_configuration"](desktop), desktop)
        with self.assertRaises(worker["Refusal"]):
            worker["desktop_configuration"]({**desktop, "desktop_variant": "sddm-wayland-vmsvga"})

    def test_mate_terminal_defaults_preserve_user_precedence(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        configure = worker["configure_lightdm_session"]
        run = Mock()
        with tempfile.TemporaryDirectory() as directory, patch.dict(configure.__globals__, run=run):
            root = Path(directory)
            profile = root / "etc/dconf/profile/user"
            for desktop in ("xfce", "cinnamon", "i3"):
                configure(root, desktop, "pl")
                self.assertFalse(profile.exists())
            configure(root, "mate", "pl")
            self.assertEqual(profile.read_text(), "user-db:user\nsystem-db:gentuix\n")
            defaults = root / "etc/dconf/db/gentuix.d/10-mate-terminal"
            self.assertEqual(defaults.read_text(), "[org/mate/terminal/profiles/default]\n"
                             "use-theme-colors=false\nforeground-color='#EEEEEC'\nbackground-color='#1E1E1E'\n")
            self.assertEqual(stat.S_IMODE(defaults.stat().st_mode), 0o644)
            run.assert_any_call("chroot", str(root), "dconf", "update", umask=0o022)
            profile.write_text("user-db:user\nsystem-db:local\n")
            for _ in range(2):
                configure(root, "mate", "pl")
            self.assertEqual(profile.read_text(), "user-db:user\nsystem-db:local\nsystem-db:gentuix\n")

    def test_dconf_refuses_redirected_profile(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = root / "etc/dconf/profile/user"
            profile.parent.mkdir(parents=True)
            profile.symlink_to("another-profile")
            with self.assertRaisesRegex(Refusal, "Invalid dconf"):
                worker["configure_dconf_defaults"](root, "10-test", "")

    def test_xfce_configures_lightdm_x11_keyboard_and_gtk_portal(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        configure = worker["configure_lightdm_session"]
        run = Mock()
        with tempfile.TemporaryDirectory() as directory, patch.dict(configure.__globals__, run=run):
            root = Path(directory)
            configure(root, "xfce", "pl,us")
            lightdm = (root / "etc/lightdm/lightdm.conf.d/80-gentuix.conf").read_text()
            self.assertIn("user-session=xfce\ngreeter-session=lightdm-gtk-greeter\nallow-guest=false\n", lightdm)
            keyboard = root / "etc/X11/xorg.conf.d/80-gentuix-keyboard.conf"
            self.assertIn('Option "XkbLayout" "pl,us"', keyboard.read_text())
            self.assertIn('Option "XkbOptions" "grp:alt_shift_toggle"', keyboard.read_text())
            self.assertEqual((root / "etc/xdg-desktop-portal/xfce-portals.conf").read_text(), "[preferred]\ndefault=gtk\n")
            rule = root / "etc/polkit-1/rules.d/49-gentoo-installer-wheel.rules"
            self.assertIn('return ["unix-group:wheel"]', rule.read_text())
            systemctl = ("chroot", str(root), "systemctl", "--root=/")
            run.assert_any_call(*systemctl, "enable", "NetworkManager.service", "lightdm.service")
            configure(root, "xfce", "us")
            self.assertNotIn("XkbOptions", keyboard.read_text())
            configure(root, "mate", "us")
            self.assertIn("user-session=mate\n",
                          (root / "etc/lightdm/lightdm.conf.d/80-gentuix.conf").read_text())
            self.assertEqual((root / "etc/xdg-desktop-portal/mate-portals.conf").read_text(),
                             "[preferred]\ndefault=gtk\n")
            configure(root, "cinnamon", "us")
            self.assertIn("user-session=cinnamon2d\n",
                          (root / "etc/lightdm/lightdm.conf.d/80-gentuix.conf").read_text())
            self.assertEqual((root / "etc/xdg-desktop-portal/x-cinnamon-portals.conf").read_text(),
                             "[preferred]\ndefault=xapp;gtk\n")
            configure(root, "i3", "us")
            self.assertIn("user-session=gentuix-i3\n",
                          (root / "etc/lightdm/lightdm.conf.d/80-gentuix.conf").read_text())
            self.assertEqual((root / "etc/xdg-desktop-portal/i3-portals.conf").read_text(),
                             "[preferred]\ndefault=gtk\n")
        desktop = {"desktop_profile": "xfce", "desktop_variant": "lightdm-x11-vmsvga"}
        self.assertEqual(worker["desktop_configuration"](desktop), desktop)
        with self.assertRaises(worker["Refusal"]):
            worker["desktop_configuration"]({**desktop, "desktop_variant": "gdm-wayland-vmsvga"})

    def test_desktop_directories_with_private_worker_umask(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        configure = worker["configure_lxqt_session"]
        with tempfile.TemporaryDirectory() as directory, patch.dict(configure.__globals__, run=Mock()):
            root = Path(directory)
            rules = root / "etc/polkit-1/rules.d"
            rules.mkdir(parents=True)
            rules.chmod(0o750)
            previous = os.umask(0o077)
            try:
                configure(root, "us,pl")
            finally:
                os.umask(previous)
            for relative in ("xdg", "xdg/xdg-desktop-portal", "X11/xorg.conf.d", "environment.d"):
                self.assertEqual(stat.S_IMODE((root / "etc" / relative).stat().st_mode), 0o755, relative)
            self.assertEqual(stat.S_IMODE(rules.stat().st_mode), 0o750)
            self.assertEqual(stat.S_IMODE((root / "etc/skel/.config/lxqt").stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((root / "etc/xdg/xdg-desktop-portal/portals.conf").stat().st_mode),
                             0o644)

    def test_desktop_config_refuses_redirected_parents(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "etc").mkdir()
            (root / "etc/xdg").symlink_to(root)
            for name in ("etc/xdg/xdg-desktop-portal/portals.conf", "etc/../outside", "/etc/test"):
                with self.subTest(name=name), self.assertRaises(worker["Refusal"]):
                    worker["desktop_config_path"](root, name)
            self.assertFalse((root / "xdg-desktop-portal").exists())

    def test_lxqt_openbox_preserves_other_shortcuts_and_vendor_config(self):
        worker = run_path(str(TOOLS / "prepare-reference.py"))
        seed = worker["seed_lxqt_openbox"]
        self.assertIn(worker["LXQT_OPENBOX_SHA256"][:8], worker["online_material"]("lxqt", "systemd"))
        self.assertNotIn(worker["LXQT_OPENBOX_SHA256"][:8], worker["online_material"]("plasma", "systemd"))
        stock = (b'<openbox_config><keyboard><keybind key="W-e"><action name="Execute">'
                 b'<startupnotify><name>Konqueror</name></startupnotify>'
                 b'<command>kfmclient openProfile filemanagement</command></action></keybind>'
                 b'<keybind key="A-F4"><action name="Close"/></keybind></keyboard></openbox_config>')
        expected = stock.replace(b"Konqueror", b"PCManFM-Qt").replace(
            b"kfmclient openProfile filemanagement", b"/usr/bin/pcmanfm-qt")
        with tempfile.TemporaryDirectory() as directory, patch.dict(
                seed.__globals__, LXQT_OPENBOX_STOCK_SHA256=hashlib.sha256(stock).hexdigest(),
                LXQT_OPENBOX_SHA256=hashlib.sha256(expected).hexdigest()):
            root = Path(directory)
            source = root / worker["LXQT_OPENBOX_STOCK"]
            dest = root / worker["LXQT_OPENBOX_TEMPLATE"]
            source.parent.mkdir(parents=True)
            (root / "etc/skel").mkdir()
            source.write_bytes(stock + b"changed")
            with self.assertRaisesRegex(Refusal, "Unrecognized Openbox"):
                seed(root)
            self.assertFalse(dest.exists())
            source.write_bytes(stock)
            dest.parent.parent.symlink_to(source.parent)
            with self.assertRaisesRegex(Refusal, "Invalid LXQt template"):
                seed(root)
            dest.parent.parent.unlink()
            seed(root)
            self.assertEqual(source.read_bytes(), stock)
            self.assertEqual(dest.read_bytes(), expected)
            self.assertEqual(stat.S_IMODE(dest.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(dest.parent.stat().st_mode), 0o700)
            dest.write_bytes(b"custom")
            with self.assertRaisesRegex(Refusal, "overwrite"):
                seed(root)
            self.assertEqual(dest.read_bytes(), b"custom")
            dest.unlink()
            dest.symlink_to(root / "absent")
            with self.assertRaisesRegex(Refusal, "overwrite"):
                seed(root)
            self.assertFalse((root / "absent").exists())

    def test_lxqt_binding_must_be_unambiguous(self):
        render = run_path(str(TOOLS / "prepare-reference.py"))["lxqt_openbox_config"]
        for count in (0, 2):
            stock = b"<name>Konqueror</name>" + count * b"<command>kfmclient openProfile filemanagement</command>"
            with self.subTest(count=count), patch.dict(render.__globals__,
                                                       LXQT_OPENBOX_STOCK_SHA256=hashlib.sha256(stock).hexdigest()):
                with self.assertRaisesRegex(Refusal, "ambiguous"):
                    render(stock)

    def test_lxqt_refuses_old_or_changed_template_before_disk_approval(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        check = worker["checked_boot"]
        template = worker["LXQT_OPENBOX_TEMPLATE"]
        boot = {"kernel": "boot/test", "initramfs": "boot/initramfs-test", "loader": "grub-efi"}
        for files in ({}, {template: "0" * 64}):
            def inspect(archive, measured):
                self.assertIn(template, measured)
                return set(), files

            with self.subTest(files=files), patch.dict(check.__globals__, inspect_system_tree=inspect):
                with self.assertRaisesRegex(Refusal, "LXQt Openbox template"):
                    check(None, boot, {}, "lxqt")

    def test_lxqt_seeds_openbox_and_the_lxqt_file_chooser(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        configure = worker["configure_lxqt_session"]
        run = Mock()
        with tempfile.TemporaryDirectory() as directory, patch.dict(configure.__globals__, run=run):
            root = Path(directory)
            configure(root, "us,pl")
            files = root / "etc/skel/.config"
            self.assertIn("window_manager=openbox", (files / "lxqt/session.conf").read_text())
            portals = root / "etc/xdg/xdg-desktop-portal/portals.conf"
            self.assertEqual(portals.read_text(), "[preferred]\ndefault=gtk\norg.freedesktop.impl.portal.FileChooser=lxqt;gtk\n")
            self.assertFalse((files / "xdg-desktop-portal/lxqt-portals.conf").exists())
            self.assertIn('Option "XkbLayout" "us,pl"',
                          (root / "etc/X11/xorg.conf.d/80-gentuix-keyboard.conf").read_text())
            systemctl = ("chroot", str(root), "systemctl", "--root=/")
            run.assert_any_call(*systemctl, "enable", "NetworkManager.service", "sddm.service")
        desktop = {"desktop_profile": "lxqt", "desktop_variant": "sddm-x11-openbox-vmsvga"}
        self.assertEqual(worker["desktop_configuration"](desktop), desktop)
        with self.assertRaises(worker["Refusal"]):
            worker["desktop_configuration"]({**desktop, "desktop_variant": "sddm-wayland-vmsvga"})

    def test_withdrawn_binaries_are_built_from_the_reviewed_versions(self):
        """The binhost drops old builds every week. The pinned tree still defines each version."""
        module = run_path(str(TOOLS / "prepare-reference.py"))
        read = module["resolution_transactions"]
        for desktop, package, other in (
            ("xfce", "sys-block/parted-3.8", "sys-block/parted-3.7"),
            ("i3", "net-libs/nghttp2-1.72.0:0/1.14", "net-libs/nghttp2-1.72.0:0/1.15"),
            ("lxqt", "x11-libs/libfm-qt-2.4.0:0/17", "x11-libs/libfm-qt-2.4.0-r1:0/17"),
            ("mate", "app-cdr/brasero-3.12.4-r1:0/3.1", "app-cdr/brasero-3.12.4:0/3.1"),
            ("cinnamon", "net-libs/webkit-gtk-2.54.3-r410:4.1/0", "net-libs/webkit-gtk-2.54.3-r411:4.1/0"),
            ("gnome", "media-video/ffmpeg-8.1.4:0/60.62.62", "media-video/ffmpeg-8.1.3-r1:0/60.62.62"),
            ("plasma", "kde-frameworks/ki18n-6.32.0-r1:6/6.32", "kde-frameworks/ki18n-6.32.0:6/6.32"),
            ("none", "sys-boot/grub-2.14-r5:2/2.14-r5", "sys-boot/grub-2.14-r6:2/2.14-r6"),
        ):
            row = f'[ebuild  N     ] {package}::gentoo USE="-test" 42 KiB\n'
            with self.subTest(desktop=desktop, package=package):
                self.assertEqual(read(row, desktop), [("ebuild", package + "::gentoo", 'USE="-test"')])
                with self.assertRaisesRegex(module["PreparationError"], "outside the reviewed reference"):
                    read(row.replace(package, other), desktop)
                with self.assertRaisesRegex(module["PreparationError"], "Unexpected Portage origin"):
                    read(row.replace("::gentoo", "::overlay"), desktop)
        for desktop, package in (("none", "sys-block/parted-3.8"), ("xfce", "kde-plasma/kwin-6.7.6-r1:6"),
                                 ("lxqt", "dev-python/fastjsonschema-2.22.3")):
            with self.subTest(foreign=desktop), self.assertRaises(module["PreparationError"]):
                read(f"[ebuild  N     ] {package}::gentoo 0 KiB\n", desktop)

    def test_compiler_jobs_follow_processors_and_memory(self):
        jobs = run_path(str(TOOLS / "prepare-reference.py"))["compiler_jobs"]
        gib = 1024**3
        for processors, memory, expected in ((1, 16, 1), (8, 2, 1), (8, 4, 2), (8, 16, 8), (4, 1.5, 1), (32, 32, 16)):
            with self.subTest(processors=processors, memory=memory):
                self.assertEqual(jobs(processors, int(memory * gib)), expected)

    def test_reference_resolution_compares_use_build_slot_and_origin(self):
        module = run_path(str(TOOLS / "prepare-reference.py"))
        read = module["resolution_transactions"]
        row = '[binary  N g   ] gui-apps/sddm-0.21.0-r1-3:0::gentoo USE="systemd" ABI_X86="64" 3,560 KiB\n'
        local = row.replace(" g ", "   ").replace("3,560", "0")
        self.assertEqual(read(row), read(local))
        target = row.replace(" USE=", " to /mnt/target/ USE=")
        self.assertEqual(len(read(row + target)), 2)
        self.assertNotEqual(read(row), read(target))
        for before, after in (("systemd", "-systemd"), ('"64"', '"32"'), ("-3:", "-4:"), (":0::", ":1::")):
            with self.subTest(field=before):
                self.assertNotEqual(read(row), read(local.replace(before, after)))
        for invalid in (row + row, row.replace("::gentoo", "::overlay"), row.replace("::gentoo", ""),
                        row + "[ebuild  N ]\n", row + "[blocks B     ] sys-auth/elogind\n"):
            with self.assertRaises(module["PreparationError"]):
                read(invalid)

    def test_working_volume_merge_waits_for_matching_offline_resolution(self):
        module = run_path(str(TOOLS / "prepare-reference.py"))
        prepare = module["prepare_packages"]
        plan = '[binary  N g   ] app-admin/sudo-1.9.17_p2-r1-1::gentoo USE="pam" 1 KiB\n'
        for mismatch in (False, True):
            with self.subTest(mismatch=mismatch), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                kernel = root / "example.gpkg"
                kernel.write_bytes(b"test")
                resolv = root / "etc/resolv.conf"
                resolv.parent.mkdir()
                resolv.write_bytes(b"# previous\n")
                events = []

                def chroot(command, *args, offline=False, capture=False):
                    if command == "getuto":
                        return
                    if command == "dracut":
                        self.assertTrue(offline)
                        events.append("dracut")
                    elif "--pretend" in args:
                        self.assertTrue(capture)
                        self.assertIn("--getbinpkg=n" if offline else "--getbinpkg=y", args)
                        events.append("local" if offline else "online")
                        return plan.replace("pam", "-pam") if offline and mismatch else plan
                    elif "--fetchonly" in args:
                        self.assertFalse(offline)
                        events.append("fetch")
                    else:
                        self.assertEqual(command, "emerge")
                        self.assertTrue(offline)
                        self.assertIn("--getbinpkg=n", args)
                        events.append("merge")

                work = SimpleNamespace(root=root, chroot=chroot, runtime=ExitStack)
                with patch.dict(prepare.__globals__, KERNEL_ARTIFACT_SHA512=hashlib.sha512(b"test").hexdigest(),
                                package_resolution=Mock(return_value={})):
                    if mismatch:
                        with self.assertRaisesRegex(module["PreparationError"], "plan changed"):
                            prepare(work, kernel, {}, report=events.append)
                    else:
                        prepare(work, kernel, {}, report=events.append)
                expected = ["online", "fetch_packages", "fetch", "verify_packages", "local"]
                if not mismatch:
                    expected.extend(["merge_packages", "merge", "build_initramfs", "dracut"])
                self.assertEqual(events, expected)
                self.assertEqual(resolv.read_bytes(), b"# previous\n")

    def test_boot_files_and_package_database_are_checked_in_one_stream(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        with tempfile.TemporaryDirectory() as directory:
            raw = Path(directory) / "root.tar"
            archive = raw.with_suffix(".tar.zst")
            files = ("etc/os-release", "boot/vmlinuz-test", "boot/initramfs-test",
                     "usr/lib/systemd/systemd", "usr/bin/sudo", "usr/bin/env-update", "usr/bin/grub-install",
                     "usr/lib/systemd/system/systemd-networkd.service",
                     "usr/lib/systemd/system/systemd-resolved.service", "var/db/pkg/cat/pkg-1/CONTENTS")
            with tarfile.open(raw, "w", format=tarfile.PAX_FORMAT) as tree:
                for name in files:
                    entry = tarfile.TarInfo("./" + name)
                    contents = name.encode()
                    entry.size = len(contents)
                    tree.addfile(entry, io.BytesIO(contents))
            subprocess.run(["zstd", "-q", "-o", archive, "--", raw], check=True)
            boot = {"kernel": files[1], "initramfs": files[2], "loader": "grub-efi",
                    "kernel_sha256": hashlib.sha256(files[1].encode()).hexdigest(),
                    "initramfs_sha256": hashlib.sha256(files[2].encode()).hexdigest()}
            with archive.open("rb") as stream:
                worker["checked_boot"](stream, boot, {"packages": [{"atom": "=cat/pkg-1::gentoo"}]})
                self.assertEqual(stream.tell(), 0)
                with self.assertRaisesRegex(worker["Refusal"], "does not match the archived Portage"):
                    worker["checked_boot"](stream, boot, {"packages": [{"atom": "=cat/pkg-2::gentoo"}]})
                with self.assertRaisesRegex(worker["Refusal"], "initramfs does not match"):
                    worker["checked_boot"](stream, dict(boot, initramfs_sha256="0" * 64),
                                           {"packages": [{"atom": "=cat/pkg-1::gentoo"}]})

    def test_mate_requires_a_runnable_panel_in_the_archive(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        panel = "usr/bin/mate-panel"
        session = worker["ONLINE_DESKTOPS"]["mate"].session_files
        self.assertIn(panel, session)
        self.assertIn("usr/bin/dconf", session)
        boot = {"kernel": "boot/test", "initramfs": "boot/initrd", "loader": "grub-efi"}
        for kind in ("kernel", "initramfs"):
            boot[kind + "_sha256"] = hashlib.sha256(boot[kind].encode()).hexdigest()
        packages = {"packages": [{"atom": "=mate-base/mate-panel-1.28.7"}]}
        files = session | {
            boot["kernel"], boot["initramfs"], "etc/os-release", "usr/bin/sudo", "usr/bin/env-update",
            "usr/bin/grub-install", "usr/lib/systemd/systemd", "usr/lib/systemd/system/lightdm.service",
            "usr/lib/systemd/system/NetworkManager.service", "usr/lib/systemd/system/systemd-resolved.service",
            "var/db/pkg/mate-base/mate-panel-1.28.7/CONTENTS",
        }
        for case in ("valid", "missing", "private", "no-exec", "empty", "directory", "symlink", "duplicate"):
            with self.subTest(case=case), tempfile.TemporaryFile() as archive:
                raw = io.BytesIO()
                with tarfile.open(fileobj=raw, mode="w") as tree:
                    for name in sorted(files):
                        if name == panel and case == "missing":
                            continue
                        entry = tarfile.TarInfo("./" + name)
                        entry.mode = 0o755
                        contents = name.encode()
                        if name == panel:
                            if case == "private":
                                entry.mode = 0o700
                            if case == "no-exec":
                                entry.mode = 0o644
                            if case == "directory":
                                entry.type = tarfile.DIRTYPE
                            if case == "symlink":
                                entry.type = tarfile.SYMTYPE
                                entry.linkname = "mate-session"
                            if case in ("directory", "symlink", "empty"):
                                contents = b""
                        entry.size = len(contents)
                        tree.addfile(entry, io.BytesIO(contents))
                        if name == panel and case == "duplicate":
                            tree.addfile(entry, io.BytesIO(contents))
                subprocess.run(["zstd", "-q", "-c"], input=raw.getvalue(), stdout=archive, check=True)
                archive.seek(0)
                if case == "valid":
                    worker["checked_boot"](archive, boot, packages, "mate")
                    self.assertEqual(archive.tell(), 0)
                else:
                    with self.assertRaisesRegex(Refusal, "MATE panel|mate-panel|lacks a required"):
                        worker["checked_boot"](archive, boot, packages, "mate")

    def test_lxqt_template_permissions_in_the_actual_archive(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        template = worker["LXQT_OPENBOX_TEMPLATE"]
        for uid, mode in ((0, 0o600), (0, 0o644), (1000, 0o600)):
            with self.subTest(uid=uid, mode=mode), tempfile.TemporaryFile() as raw:
                with tarfile.open(fileobj=raw, mode="w") as tree:
                    entry = tarfile.TarInfo("./" + template)
                    entry.uid, entry.mode = uid, mode
                    tree.addfile(entry)
                raw.seek(0)
                with tempfile.TemporaryFile() as archive:
                    subprocess.run(["zstd", "-q", "-c"], stdin=raw, stdout=archive, check=True)
                    archive.seek(0)
                    if uid == 0 and mode == 0o600:
                        _, sums = worker["inspect_system_tree"](archive, {template})
                        self.assertEqual(sums[template], hashlib.sha256(b"").hexdigest())
                    else:
                        with self.assertRaisesRegex(Refusal, "private and root-owned"):
                            worker["inspect_system_tree"](archive, {template})

    def test_hyprland_compare_keeps_use_repository_and_binpkg_identity(self):
        transactions = run_path(str(TOOLS / "prepare-hyprland.py"))["transactions"]
        online = '[binary  N g   ] gui-apps/sddm-0.21.0-r1-3::gentoo USE="systemd" 3560 KiB\n'
        cached = '[binary  N     ] gui-apps/sddm-0.21.0-r1-3::gentoo USE="systemd" 0 KiB\n'
        self.assertEqual(transactions(online), transactions(cached))
        self.assertNotEqual(transactions(cached), transactions(cached.replace("-r1-3::", "-r1-4::")))
        self.assertNotEqual(transactions(cached), transactions(cached.replace('"systemd"', '"-systemd"')))
        with self.assertRaises(ValueError):
            transactions(cached.replace("::gentoo", "::hyproverlay"))
        with self.assertRaises(ValueError):
            transactions(cached + "[blocks B     ] sys-auth/elogind\n")

    def test_wizard_rejects_unimplemented_choices_and_protocol_fields(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        with self.assertRaisesRegex(worker["Refusal"], "filesystem"):
            reference_wizard.preferences(self.wizard_config(filesystem="btrfs"))
        unknown = b'{"protocol":1,"action":"approve","digest":"x","password":"x","target":"/dev/sda"}\n'
        with self.assertRaisesRegex(worker["Refusal"], "Unexpected wizard message"):
            reference_wizard.receive(io.BytesIO(unknown), worker["read_json"], "approve", {"digest", "password"})
        with self.assertRaisesRegex(worker["Refusal"], "too long"):
            reference_wizard.receive(io.BytesIO(b"x" * 32769), worker["read_json"], "approve", {"digest", "password"})

    def wizard_config(self, **changes):
        return dict(reference_wizard.FIXED_OPTIONS, hostname="hypr-test", account="vmadmin",
                    system_language="en_US.UTF-8", regional_formats="pl_PL.UTF-8",
                    console_keymap="pl", graphical_keymaps="us,pl", timezone="UTC",
                    **{"graphics_driver": "auto", "firmware": "uefi", "disk_encryption": "none",
                       "secure_boot": "disabled", **changes})

    def test_preparation_reports_the_current_step_before_expensive_operations(self):
        build = run_path(str(TOOLS / "prepare-reference.py"))["build_prepared"]
        events = []
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            root = workspace / "root"
            root.mkdir()
            work = SimpleNamespace(root=root, log=workspace / "prepare.log",
                                   unpack=lambda *_: events.append("extract"))
            sources = SimpleNamespace(stage3=workspace / "stage3", digests=workspace / "stage3.DIGESTS",
                                      keyring=workspace / "gentoo.gpg", repo_archive=workspace / "portage.tar.gz",
                                      kernel_artifact=workspace / "kernel")
            with patch.dict(build.__globals__, verify_stage=Mock(), verify_repository=Mock(),
                            verify_kernel=Mock(), isolate_mounts=Mock(), Work=lambda _: work,
                            configure_portage=Mock(), installed_packages=Mock(), prepare_boot=Mock(),
                            prepare_packages=lambda *_, **_options: events.append("merge"),
                            snapshot=lambda _: events.append("snapshot"), publish=Mock()):
                build(workspace, sources, {}, events.append)
        self.assertEqual(events, ["unpack_sources", "extract", "extract", "resolve_packages", "merge",
                                  "archive_system", "snapshot"])

    def test_console_prepares_on_request_and_waits_for_matching_approval(self):
        wizard_session = run_path(str(TOOLS / "install-reference.py"))["wizard_session"]
        disk = {"stable_id": "serial:vm-test", "size_bytes": 64 * 1024**3}
        material = {"kernel_package": "gentoo-kernel-bin", "package_mode": "prefer_binary"}
        args = SimpleNamespace(prepare_console=True)
        config = self.wizard_config(desktop_profile="none", hypr_terminal="kitty")
        prepare = {"protocol": 1, "action": "prepare", "configuration": config, "selection": {}}
        digest = hashlib.sha256(b"console plan").hexdigest()

        stages = ["fetch_sources", "fetch_stage3", "fetch_repository", "fetch_kernel", "unpack_sources",
                  "resolve_packages", "fetch_packages", "verify_packages", "merge_packages", "build_initramfs",
                  "archive_system"]

        def acquire(_workspace, report, *, desktop, init, hardware):
            self.assertIsNone(hardware)
            self.assertEqual(desktop, "none")
            self.assertEqual(init, "systemd")
            for stage in stages:
                report(stage)

        def plan(_workspace, selected, _material, _disk):
            self.assertEqual(selected.desktop_profile, "none")
            self.assertFalse(hasattr(selected, "hypr_terminal"))
            return {}, b"console plan", digest

        with tempfile.TemporaryDirectory() as directory:
            root, ui = socket.socketpair()
            install = Mock()
            with root, ui, ui.makefile("rb") as stream, patch.dict(wizard_session.__globals__, {
                "lock": Mock(), "initial_target": lambda *a: disk, "assert_same": Mock(),
                "verify_selection": Mock(), "protected_path": Mock(),
                "run_path": lambda *a: {"prepare_official": acquire},
                "resolve_material": lambda *a: (material, None), "checked_plan": plan, "apply_plan": install,
            }):
                thread = threading.Thread(target=wizard_session, args=(root, args, Path(directory), disk), daemon=True)
                thread.start()
                ui.settimeout(3)
                ui.sendall((json.dumps(prepare) + "\n").encode())
                messages = [json.loads(stream.readline()) for _ in range(len(stages) + 2)]
                self.assertEqual([frame["event"] for frame in messages], ["preparing"] * len(stages) + ["verifying", "plan"])
                self.assertEqual([frame["stage"] for frame in messages[:-2]], stages)
                self.assertEqual(messages[-1]["digest"], digest)
                ui.shutdown(socket.SHUT_WR)
                thread.join(3)
                self.assertFalse(thread.is_alive())
            install.assert_not_called()
        with self.assertRaisesRegex(reference_wizard.Refusal, "no executable"):
            reference_wizard.preferences(self.wizard_config(desktop_profile="sway"))

    def test_openrc_console_has_separate_material_and_rejects_graphical_choices(self):
        preparer = run_path(str(TOOLS / "prepare-reference.py"))
        worker = run_path(str(TOOLS / "install-reference.py"))
        material = preparer["online_material"]
        self.assertNotEqual(material("none", "openrc"), material("none", "systemd"))
        self.assertIsNone(material("plasma", "openrc"))
        config = reference_wizard.preferences(self.wizard_config(init="openrc", desktop_profile="none"))
        self.assertEqual(config["init"], "openrc")
        with self.assertRaisesRegex(reference_wizard.Refusal, "no executable"):
            reference_wizard.preferences(self.wizard_config(init="openrc", desktop_profile="plasma"))
        with self.assertRaisesRegex(worker["Refusal"], "unsupported desktop and init"):
            worker["material_init"]({"init": "openrc"}, "plasma")

    def test_worker_validates_independent_language_region_and_three_layouts(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        config = dict(
            self.wizard_config(), system_language="en_US.UTF-8", regional_formats="de_DE.UTF-8",
            console_keymap="pl", graphical_keymaps="us,de,pl", timezone="Europe/Berlin")
        worker["valid_preferences"](config)
        with self.assertRaisesRegex(worker["Refusal"], "distinct graphical layouts"):
            worker["valid_preferences"](dict(config, graphical_keymaps="de,pl,de"))

    def test_openrc_console_enables_dhcp_and_preserves_keymap_options(self):
        worker = run_path(str(TOOLS / "install-reference.py"))
        configure = worker["configure_openrc_console"]
        run = Mock()
        with tempfile.TemporaryDirectory() as directory, patch.dict(configure.__globals__, run=run):
            root = Path(directory)
            for name in ("etc/conf.d", "etc/env.d"):
                (root / name).mkdir(parents=True)
            keymaps = root / "etc/conf.d/keymaps"
            keymaps.write_text('keymap="us"\nwindowkeys="YES"\n')
            inittab = root / "etc/inittab"
            inittab.write_text("id:3:initdefault:\n#s0:12345:respawn:/sbin/agetty -L 115200 ttyS0 vt100\n")
            resolv = root / "etc/resolv.conf"
            resolv.symlink_to("/run/systemd/resolve/stub-resolv.conf")
            config = "LANG=en_US.UTF-8\nLC_TIME=pl_PL.UTF-8\n"
            configure(root, "pl", config)
            self.assertEqual(keymaps.read_text(), 'keymap="pl"\nwindowkeys="YES"\n')
            self.assertEqual((root / "etc/env.d/02locale").read_text(), config)
            self.assertIn("\ns0:12345:respawn:", inittab.read_text())
            self.assertEqual(resolv.read_text(), "")
            self.assertFalse(resolv.is_symlink())
            run.assert_called_once_with("chroot", str(root), "rc-update", "add", "dhcpcd", "default")

    def test_disconnect_after_preparation_skips_verification_until_the_next_request(self):
        wizard_session = run_path(str(TOOLS / "install-reference.py"))["wizard_session"]
        disk = {"stable_id": "serial:vm-test", "size_bytes": 64 * 1024**3}
        config = self.wizard_config(desktop_profile="none")
        request = {"protocol": 1, "action": "prepare", "configuration": config, "selection": {}}
        resolve = Mock()
        with tempfile.TemporaryDirectory() as directory:
            root, ui = socket.socketpair()
            prepare = Mock(side_effect=lambda *_, **_options: ui.shutdown(socket.SHUT_RDWR))
            with root, ui, patch.dict(wizard_session.__globals__, {
                "lock": Mock(), "initial_target": lambda *a: disk, "assert_same": Mock(),
                "verify_selection": Mock(), "protected_path": Mock(),
                "run_path": lambda *a: {"prepare_official": prepare}, "resolve_material": resolve,
            }):
                ui.sendall((json.dumps(request) + "\n").encode())
                self.assertFalse(wizard_session(root, SimpleNamespace(prepare_console=True), Path(directory), disk))
            prepare.assert_called_once()
        resolve.assert_not_called()

    def test_wizard_tells_the_window_that_the_approval_time_has_passed(self):
        wizard_session = run_path(str(TOOLS / "install-reference.py"))["wizard_session"]
        self.assertGreaterEqual(wizard_session.__globals__["APPROVAL_SECONDS"], 8 * 60 * 60)
        disk = {"stable_id": "serial:vm-test", "size_bytes": 64 * 1024**3}
        material = {"desktop_profile": "hyprland", "desktop_variant": "sddm-uwsm-vmsvga",
                    "kernel_package": "gentoo-kernel-bin", "package_mode": "prefer_binary"}
        digest = hashlib.sha256(b"current plan").hexdigest()
        prepare = {"protocol": 1, "action": "prepare", "configuration": self.wizard_config(), "selection": {}}
        install = Mock()
        with tempfile.TemporaryDirectory() as directory:
            root, ui = socket.socketpair()
            with root, ui, ui.makefile("rb") as stream, patch.dict(wizard_session.__globals__, {
                "lock": Mock(), "initial_target": lambda *a: disk, "assert_same": Mock(), "verify_selection": Mock(),
                "resolve_material": lambda *a: (material, None), "apply_plan": install,
                "checked_plan": lambda *a: ({}, b"current plan", digest), "APPROVAL_SECONDS": 0.1,
            }):
                ui.settimeout(3)
                ui.sendall((json.dumps(prepare) + "\n").encode())
                self.assertFalse(wizard_session(root, None, Path(directory), disk))
                events = [json.loads(stream.readline())["event"] for _ in range(3)]
        self.assertEqual(events, ["verifying", "plan", "expired"])
        install.assert_not_called()

    def test_wizard_handles_disconnection_approval_and_execution_errors(self):
        wizard_session = run_path(str(TOOLS / "install-reference.py"))["wizard_session"]
        disk = {"stable_id": "serial:vm-test", "size_bytes": 64 * 1024**3}
        material = {"desktop_profile": "hyprland", "desktop_variant": "sddm-uwsm-vmsvga",
                    "kernel_package": "gentoo-kernel-bin", "package_mode": "prefer_binary"}
        digest = hashlib.sha256(b"current plan").hexdigest()
        prepare = {"protocol": 1, "action": "prepare", "configuration": self.wizard_config(), "selection": {}}
        for supplied, failed in ((None, False), ("0" * 64, False), (digest, False), (digest, True)):
            with self.subTest(supplied=supplied, failed=failed), tempfile.TemporaryDirectory() as directory:
                root, ui = socket.socketpair()
                calls = []
                errors = []

                def apply(_args, _workspace, _material, _plan, payload, _archive, approved, _password, report, _passphrase):
                    calls.append((payload, approved))
                    if failed:
                        raise OSError(errno.ENOSPC, "No space left on device")
                    report("progress", stage="replace_gpt", state="done")

                def check_plan(_workspace, selected, _material, _disk):
                    self.assertEqual(selected.regional_formats, "pl_PL.UTF-8")
                    self.assertEqual(selected.graphical_keymaps, "us,pl")
                    return {}, b"current plan", digest

                def service():
                    with root:
                        try:
                            wizard_session(root, None, Path(directory), disk)
                        except OSError as error:
                            errors.append(error.errno)

                with patch.dict(wizard_session.__globals__,
                                lock=lambda *a: None, lock_plan=lambda *a: None,
                                initial_target=lambda *a: disk, assert_same=lambda *a: None,
                                verify_selection=lambda *a: None, resolve_material=lambda *a: (material, None),
                                apply_plan=apply, checked_plan=check_plan):
                    worker = threading.Thread(target=service, daemon=True)
                    worker.start()
                    with ui, ui.makefile("rb") as stream:
                        ui.settimeout(3)
                        ui.sendall((json.dumps(prepare) + "\n").encode())
                        self.assertEqual(json.loads(stream.readline())["event"], "verifying")
                        self.assertEqual(json.loads(stream.readline())["digest"], digest)
                        if supplied is not None:
                            approval = {"protocol": 1, "action": "approve", "digest": supplied,
                                        "password": "transient-password"}
                            ui.sendall((json.dumps(approval) + "\n").encode())
                            expected = ["error"]
                            if supplied == digest:
                                expected = ["accepted", "error"] if failed else ["accepted", "progress", "finished"]
                            frames = [json.loads(stream.readline()) for _ in expected]
                            self.assertEqual([frame["event"] for frame in frames], expected)
                            if expected[-1] == "error":
                                self.assertEqual(frames[-1]["attempted"], failed)
                        else:
                            ui.shutdown(socket.SHUT_WR)
                    worker.join(3)
                    self.assertFalse(worker.is_alive())
                self.assertEqual(calls, [(b"current plan", digest)] if supplied == digest else [])
                self.assertEqual(errors, [errno.ENOSPC] if failed else [])
                for plan in Path(directory).glob("*.json"):
                    self.assertNotIn(b"transient-password", plan.read_bytes())


if __name__ == "__main__":
    unittest.main()
