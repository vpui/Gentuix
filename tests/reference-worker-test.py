"""Exercise reference archive publication and machine identity without disk devices."""

import errno
import hashlib
import io
import json
import os
from pathlib import Path
from runpy import run_path
import socket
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
import reference_wizard


class ReferenceWorkerTests(unittest.TestCase):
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

            def failing_write(_args, _workspace, _plan, _archive, target_fd, _digest, _password, _report):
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
                    apply(args, workspace, {}, {"target": target}, b"plan", None, digest, "test-secret", report)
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

            def complete(_args, _workspace, _plan, _archive, target_fd, _digest, _password, _report):
                os.close(target_fd)
                self.assertTrue(marker.exists())
                journal.touch()

            fd = os.open(os.devnull, os.O_RDONLY)
            with patch.object(os, "unshare"), patch.dict(
                apply.__globals__, run=Mock(), identity=Mock(return_value=(target, fd)),
                assert_same=Mock(), facts_for=Mock(), gate=Mock(), perform=complete,
            ):
                apply(SimpleNamespace(target="test-target"), workspace, {}, {"target": target},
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
                apply(SimpleNamespace(target="test-target"), Path(directory), {}, {"target": target},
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
                configure(root, configuration, "root-test-uuid", "esp-test-uuid", "lab-password")
                target = root / "etc/machine-id"
                self.assertFalse(target.is_symlink())
                self.assertEqual(target.stat().st_mode & 0o777, 0o444)
                contents = target.read_text(encoding="ascii")
                self.assertRegex(contents, r"^[0-9a-f]{32}\n\Z")
                self.assertEqual((root / "etc/locale.gen").read_text(), "pl_PL.UTF-8 UTF-8\nen_US.UTF-8 UTF-8\n")
                self.assertIn("LC_TIME=en_US.UTF-8\n", (root / "etc/locale.conf").read_text())
                self.assertEqual((root / "etc/vconsole.conf").read_text(), "KEYMAP=us\n")
                run.assert_any_call("chroot", str(root), "systemctl", "--root=/", "set-default", "multi-user.target")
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
                    console_keymap="pl", graphical_keymaps="us,pl", timezone="UTC", **changes)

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

                def apply(_args, _workspace, _material, _plan, payload, _archive, approved, _password, report):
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
