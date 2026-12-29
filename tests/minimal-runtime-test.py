#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later

import gzip
from io import BytesIO
import json
import lzma
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/minimal-runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import assemble


class MinimalRuntimeTests(unittest.TestCase):
    def test_staged_reference_can_render_hyprland_before_an_installation(self):
        repository = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            package = root / "package"
            tools = package / "tools"
            tools.mkdir(parents=True)
            for name in assemble.WORKER_TOOLS:
                shutil.copyfile(repository / "tools" / name, tools / name)
            shutil.copyfile(repository / "VERSION", package / "VERSION")
            for name in assemble.PREPARATION_TOOLS:
                shutil.copyfile(repository / "tools" / name, tools / name)
            keyring = Path("data/bootstrap/gentoo-weekly.gpg")
            for path in assemble.WORKER_DATA + assemble.PREPARATION_DATA:
                (package / path.parent).mkdir(parents=True, exist_ok=True)
                shutil.copyfile(repository / path, package / path)
            (tools / "prepared-gate").touch()
            (root / assemble.STAGE / "gui").mkdir(parents=True)
            assemble.stage_reference(root, package, "/dev/disk/by-id/ata-test", "test-uuid", prepare_console=True)
            staged = root / assemble.STAGE / "gui/reference/tools"
            self.assertTrue((staged / "prepare-reference.py").is_file())
            self.assertEqual((staged.parent / keyring).read_bytes(), (repository / keyring).read_bytes())
            for branch in (None, "nvidia-595"):
                review = [sys.executable, "-EsB", "-c",
                          "import runpy; assert runpy.run_path('prepare-reference.py')"
                          f"['reviewed_packages']('xfce', {branch!r})"]
                result = subprocess.run(review, cwd=staged, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
            recipe = [sys.executable, "-EsB", "-c",
                      "import runpy; assert runpy.run_path('prepare-hyprland.py')['add_desktop']; "
                      "assert runpy.run_path('resolve-hyprland.py')['PUBLISHED_SOURCES']"]
            result = subprocess.run(recipe, cwd=staged, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            check = [sys.executable, "-EsB", "-c",
                     "import runpy; runpy.run_path('install-reference.py')['check_desktop_adapter']('hyprland')"]
            result = subprocess.run(check, cwd=staged, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            (staged / "render-hyprland.py").unlink()
            result = subprocess.run(check, cwd=staged, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("The Hyprland session adapter is incomplete or invalid", result.stderr)

    def test_bootstrap_and_kexec_accept_the_same_official_images(self):
        tools = Path(__file__).resolve().parents[1] / "tools"
        launcher = (tools / "bootstrap.sh").read_text(encoding="utf-8")
        accepted = re.search(r'case "\$\(uname -r\)" in\n\s+([0-9.|]+)\) ;;', launcher)[1].split("|")
        probe = (tools / "minimal-kexec-probe.c").read_text(encoding="utf-8")
        labels = dict(re.findall(r'release, "([0-9.]+)"\) == 0\)\n\s+return "Gentoo-amd64-([0-9]{8})"', probe))
        self.assertEqual(set(accepted), set(labels))
        self.assertEqual(labels["6.18.68"], "20261220")
        for date in labels.values():
            self.assertIn(date, launcher)

    def test_reference_refuses_a_kernel_without_a_working_efi_filesystem(self):
        script = Path(__file__).resolve().parents[1] / "tools/minimal-reference.py"
        module = runpy.run_path(str(script))
        check = module["check_runtime_filesystems"]

        def fail_mount(image, options, prefix):
            self.assertEqual(image.name, "esp.img")
            self.assertEqual(image.stat().st_size, 64 * 1024**2)
            self.assertEqual(options, "loop,ro,nosuid,nodev,noexec")
            raise subprocess.CalledProcessError(32, "mount")

        create_directory = tempfile.TemporaryDirectory
        with patch.object(tempfile, "TemporaryDirectory", side_effect=lambda **_: create_directory()), \
             patch.dict(check.__globals__, {"run": lambda *args, **kwargs: None, "private_mount": fail_mount}):
            with self.assertRaisesRegex(module["Refusal"], "FAT32 EFI filesystem; no write was attempted"):
                check()

    def test_reference_admits_only_the_separate_virtual_target_and_workspace(self):
        script = Path(__file__).resolve().parents[1] / "tools/minimal-reference.py"
        module = runpy.run_path(str(script))
        check_disks = module["reference_disks"]
        workspace_uuid = "12345678-abcd-1234-abcd-000000000000"
        attached = [{"path": f"/dev/{name}", "type": "disk", "model": "VBOX HARDDISK"}
                    for name in ("sda", "sdb")]
        attached.append({"path": "/dev/sr0", "type": "rom", "model": "VBOX CD-ROM"})
        volumes = [{"path": "/dev/sdb1", "type": "part", "uuid": workspace_uuid, "label": None}]

        def commands(*args, **kwargs):
            if "PKNAME" in args:
                stdout = "sdb\n"
            elif "--json" in args:
                stdout = json.dumps({"blockdevices": volumes if "--list" in args else attached})
            else:
                stdout = "ext4" if "TYPE" in args else workspace_uuid
            return SimpleNamespace(stdout=stdout)

        with patch.object(Path, "is_symlink", return_value=True), \
             patch.object(Path, "resolve", return_value=Path("/dev/sdb1")), \
             patch.dict(check_disks.__globals__, {"run": commands,
                        "stable_device": lambda _: Path("/dev/sda")}):
            self.assertEqual(check_disks("/dev/disk/by-id/ata-test", workspace_uuid), (Path("/dev/sdb1"), workspace_uuid))
            attached.append({"path": "/dev/sdc", "type": "disk", "model": "VBOX HARDDISK"})
            with self.assertRaisesRegex(module["Refusal"], "two designated"):
                check_disks("/dev/disk/by-id/ata-test", workspace_uuid)

    def test_auto_workspace_requires_a_unique_marked_ext4_on_the_other_disk(self):
        script = Path(__file__).resolve().parents[1] / "tools/minimal-reference.py"
        module = runpy.run_path(str(script))
        check_disks = module["reference_disks"]
        workspace_uuid = "12345678-abcd-1234-abcd-000000000000"
        labeled = [{"path": "/dev/sdb1", "type": "part", "label": "GENTUIX_WORK", "uuid": workspace_uuid}]
        attached = [{"path": f"/dev/{name}", "type": "disk", "model": "VBOX HARDDISK"}
                    for name in ("sda", "sdb")]
        tags = {"LABEL": "GENTUIX_WORK", "TYPE": "ext4", "UUID": workspace_uuid}

        def commands(*args, **kwargs):
            if "PKNAME" in args:
                stdout = "sda\n" if args[-1] == "/dev/sda1" else "sdb\n"
            else:
                entries = labeled if "--list" in args else attached
                stdout = json.dumps({"blockdevices": entries})
            return SimpleNamespace(stdout=stdout)

        with patch.object(Path, "is_symlink", return_value=True), \
             patch.object(Path, "resolve", return_value=Path("/dev/sdb1")), \
             patch.dict(check_disks.__globals__, {"run": commands,
                        "stable_device": lambda _: Path("/dev/sda"),
                        "workspace_tag": lambda _, key: tags[key]}):
            self.assertEqual(check_disks("/dev/disk/by-id/ata-test", "auto"), (Path("/dev/sdb1"), workspace_uuid))
            tags["TYPE"] = "vfat"
            with self.assertRaisesRegex(module["Refusal"], "requested ext4"):
                check_disks("/dev/disk/by-id/ata-test", "auto")
            tags["TYPE"] = "ext4"
            labeled.append({"path": "/dev/sda1", "type": "part", "label": "GENTUIX_WORK", "uuid": None})
            with self.assertRaisesRegex(module["Refusal"], "exactly one"):
                check_disks("/dev/disk/by-id/ata-test", "auto")
            labeled.pop(0)
            with self.assertRaisesRegex(module["Refusal"], "separate virtual disks"):
                check_disks("/dev/disk/by-id/ata-test", "auto")

    def test_workspace_uuid_must_be_unique_even_if_the_udev_link_and_label_match(self):
        module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/minimal-reference.py"))
        check_disks = module["reference_disks"]
        workspace_uuid = "12345678-abcd-1234-abcd-000000000000"
        target = "/dev/disk/by-id/ata-test"
        attached = [{"path": f"/dev/{name}", "type": "disk", "model": "VBOX HARDDISK"}
                    for name in ("sda", "sdb")]
        work = {"path": "/dev/sdb", "type": "disk", "label": "GENTUIX_WORK", "uuid": workspace_uuid}
        clone = {"path": "/dev/sda1", "type": "part", "label": "OTHER", "uuid": workspace_uuid}
        tags = {"LABEL": work["label"], "TYPE": "ext4", "UUID": workspace_uuid}
        volumes = [work, clone]

        def commands(*args, **kwargs):
            if "PKNAME" in args:
                return SimpleNamespace(stdout="")
            if "--list" in args:
                self.assertIn("UUID", args[-1].split(","))
            return SimpleNamespace(stdout=json.dumps({"blockdevices": volumes if "--list" in args else attached}))

        with patch.object(Path, "is_symlink", return_value=True), \
             patch.object(Path, "resolve", return_value=Path("/dev/sdb")) as alias, \
             patch.dict(check_disks.__globals__, {"run": commands, "stable_device": lambda _: Path("/dev/sda"),
                                                  "workspace_tag": lambda _, key: tags[key]}):
            for selection in ("auto", workspace_uuid):
                with self.subTest(selection=selection):
                    with self.assertRaisesRegex(module["Refusal"], "exactly one disk or partition"):
                        check_disks(target, selection)
                    volumes.pop()
                    work["uuid"] = None
                    with self.assertRaisesRegex(module["Refusal"], "exactly one disk or partition"):
                        check_disks(target, selection)
                    work["uuid"] = workspace_uuid
                    self.assertEqual(check_disks(target, selection), (Path("/dev/sdb"), workspace_uuid))
                    volumes.append(clone)
            volumes.pop()
            alias.return_value = Path("/dev/sda1")
            with self.assertRaisesRegex(module["Refusal"], "UUID link"):
                check_disks(target, "auto")
            alias.side_effect = [Path("/dev/sdb"), Path("/dev/sda1")]
            with self.assertRaisesRegex(module["Refusal"], "UUID link"):
                check_disks(target, workspace_uuid)
            del work["uuid"]
            with self.assertRaisesRegex(module["Refusal"], "inventory is incomplete"):
                check_disks(target, workspace_uuid)

    def test_workspace_change_during_efi_probe_prevents_mount(self):
        module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/minimal-reference.py"))
        launch = module["launch_reference"]
        uuid = "12345678-abcd-1234-abcd-000000000000"
        settings = {"target": "/dev/disk/by-id/ata-test", "workspace_uuid": uuid}
        with patch.object(Path, "read_text", return_value=json.dumps(settings)), \
             patch.dict(launch.__globals__, {"protected_path": lambda _: None,
                                             "preflight": lambda *_: (Path("/dev/sdb1"), uuid),
                                             "check_runtime_filesystems": lambda: None,
                                             "reference_disks": lambda *_: (Path("/dev/sdb2"), uuid),
                                             "private_mount": lambda *_: self.fail("unexpected mount")}):
            with self.assertRaisesRegex(module["Refusal"], "device changed"):
                launch()

    def test_refuses_a_mirror_that_ignores_range_without_reading_the_body(self):
        header = {"iso": "livegui-amd64-20261129T170102Z.iso", "bytes": 20}
        with patch.object(assemble.http.client, "HTTPSConnection") as connection:
            server = connection.return_value
            response = server.getresponse.return_value
            response.status = 200
            with self.assertRaisesRegex(OSError, "HTTP 200"):
                assemble.fetch_range(header, (0, 4, assemble.sha256(b"test")), None)
            self.assertEqual(connection.call_count, len(assemble.MIRRORS))
            response.read.assert_not_called()

    def test_reads_only_the_requested_verified_iso_range(self):
        with tempfile.TemporaryDirectory() as work:
            iso = Path(work) / "image.iso"
            iso.write_bytes(b"outsideprefixselectedsuffix")
            span = (13, 8, assemble.sha256(b"selected"))
            self.assertEqual(assemble.fetch_range({}, span, iso), b"selected")
            iso.write_bytes(b"outsideprefixreplaced suffix")
            with self.assertRaisesRegex(ValueError, "failed verification"):
                assemble.fetch_range({}, span, iso)

    def test_uses_a_livegui_image_attached_to_a_second_optical_drive(self):
        with tempfile.TemporaryDirectory() as work:
            devices = Path(work)
            (devices / "sr0").write_bytes(b"official Minimal medium")
            (devices / "sr1").write_bytes(b"livegui image")
            (devices / "sda").write_bytes(b"livegui image")
            self.assertEqual(assemble.optical_source(len(b"livegui image"), devices), devices / "sr1")
            self.assertIsNone(assemble.optical_source(4096, devices))

    def test_an_empty_optical_drive_does_not_stop_the_mirror_download(self):
        with tempfile.TemporaryDirectory() as work:
            devices = Path(work)
            (devices / "sr1").symlink_to(devices / "no-medium")
            self.assertIsNone(assemble.optical_source(13, devices))

    def test_assembly_reads_the_attached_image_before_trying_the_mirrors(self):
        class Selected(Exception):
            pass

        def selected(recipe, directory, local_iso):
            raise Selected(local_iso)

        recipe = {"schema": 1, "iso": "livegui-amd64-20261129T170102Z.iso", "bytes": 13, "kernel_version": "7.3.6"}
        with tempfile.TemporaryDirectory() as work:
            image = Path(work) / "sr1"
            image.write_bytes(b"livegui image")
            path = Path(work) / "runtime.json"
            path.write_text(json.dumps(recipe))
            space = SimpleNamespace(free=2 * 1024**3)
            with patch.object(assemble, "OPTICAL_DEVICES", Path(work)), patch.object(assemble, "cache_ranges", selected), \
                 patch.object(assemble.shutil, "disk_usage", return_value=space):
                with self.assertRaises(Selected) as chosen:
                    assemble.prepare(path, Path(work), Path(work) / "output", None)
        self.assertEqual(chosen.exception.args, (image,))

    def test_measures_a_block_device_whose_stat_size_is_zero(self):
        with tempfile.TemporaryDirectory() as work:
            image = Path(work) / "sr1"
            image.write_bytes(b"livegui image")
            with patch.object(Path, "stat", return_value=SimpleNamespace(st_size=0)):
                self.assertEqual(assemble.source_size(image), len(b"livegui image"))

    def test_unavailable_range_explains_how_to_continue_without_the_mirrors(self):
        header = {"iso": "livegui-amd64-20261129T170102Z.iso", "bytes": 20}
        with patch.object(assemble.http.client, "HTTPSConnection") as connection:
            connection.return_value.getresponse.return_value.status = 404
            with self.assertRaisesRegex(OSError, "second optical drive"):
                assemble.fetch_range(header, (0, 4, assemble.sha256(b"test")), None)

    def test_extracts_the_full_iso_file_when_rock_ridge_returns_the_last_extent(self):
        script = Path(__file__).resolve().parents[1] / "tools/extract-minimal-source.py"
        extractor = runpy.run_path(str(script))
        identifier = lambda: b"IMAGE.SQUASHFS;1"
        trailing = SimpleNamespace(extent_location=lambda: 2, data_length=3, file_flags=0,
                                   data_continuation=None, file_identifier=identifier)
        first = SimpleNamespace(extent_location=lambda: 1, data_length=4, file_flags=0x80,
                                data_continuation=trailing, file_identifier=identifier)
        image = SimpleNamespace(get_record=lambda **kwargs: trailing,
                                list_children=lambda **kwargs: [first, trailing])
        spans = extractor["iso_extents"](image, "/image.squashfs", 8192)
        self.assertEqual(spans, [(2048, 4), (4096, 3)])
        copied = BytesIO()
        source = BytesIO(bytes(2048) + b"both" + bytes(2044) + b"end")
        extractor["copy_extents"](source, copied, spans)
        self.assertEqual(copied.getvalue(), b"bothend")

    def test_reconstructs_a_fragment_and_checks_the_file_digest(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            packed = lzma.compress(b"Other bytes. SELECTED Payload.")
            (directory / "0").write_bytes(packed)
            recipe = {"ranges": [[0, len(packed), assemble.sha256(packed)]]}
            parts = [[0, 0, len(packed), 13, 8, "xz"], [-1, 0, 0, 0, 2, "zero"]]
            expected = b"SELECTED\x00\x00"
            material = (len(expected), assemble.sha256(expected), parts)
            target = directory / "reconstructed"
            assemble.write_parts(material, recipe, directory, target, 64)
            self.assertEqual(target.read_bytes(), expected)
            with self.assertRaisesRegex(ValueError, "failed SHA-256"):
                assemble.write_parts((len(expected), "0" * 64, parts), recipe, directory, directory / "bad", 64)

    def test_writes_an_aligned_newc_archive_after_the_existing_initramfs(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            tree = directory / "tree"
            tree.mkdir()
            (tree / "nested").mkdir()
            (tree / "nested/value").write_bytes(b"abc")
            (tree / "shortcut").symlink_to("nested/value")
            initrd = directory / "initrd"
            initrd.write_bytes(b"original bytes")
            assemble.append_initramfs(initrd, tree)
            data = initrd.read_bytes()
            self.assertTrue(data.startswith(b"original bytes"))
            archive = BytesIO(gzip.decompress(data[len(b"original bytes"):]))
            entries = {}
            while True:
                header = archive.read(110)
                self.assertEqual(header[:6], b"070701")
                size = int(header[54:62], 16)
                name_size = int(header[94:102], 16)
                name = archive.read(name_size)[:-1].decode()
                archive.read(-(110 + name_size) % 4)
                if name == "TRAILER!!!":
                    break
                entries[name] = archive.read(size)
                archive.read(-size % 4)
            self.assertEqual(entries, {"nested": b"", "nested/value": b"abc", "shortcut": b"nested/value"})

    def test_rejects_noncanonical_archive_paths(self):
        for path in ("../outside", "/absolute", "path/../escape", "a//b", "path/."):
            with self.subTest(path=path), self.assertRaises(ValueError):
                assemble.check_path(path)


if __name__ == "__main__":
    unittest.main()
