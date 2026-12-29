#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check disk selection for a real computer without touching a disk."""

import contextlib
import io
from pathlib import Path
from runpy import run_path
import sys
import unittest
from unittest.mock import Mock, patch

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import reference_storage as storage

GB = 1000**3


def volume(name, size, number, *, fstype=None, label=None, parttype=None, mounted=None, **changes):
    return {"name": name, "path": "/dev/" + name, "type": "disk", "size": size * GB, "model": "Disk " + name, "tran": "nvme",
            "ro": False, "rm": False, "fstype": fstype, "label": label, "parttype": parttype,
            "mountpoints": [mounted], "maj:min": number, **changes}


WINDOWS = volume("nvme0n1", 512, "259:0", children=[
    volume("nvme0n1p1", 1, "259:1", fstype="vfat"),
    volume("nvme0n1p3", 400, "259:3", fstype="BitLocker")])
EMPTY = volume("sda", 256, "8:0", tran="usb")
LIVE = volume("sdb", 64, "8:16", tran="usb", rm=True, children=[volume("sdb1", 4, "8:17", fstype="iso9660")])
SMALL = volume("sdc", 16, "8:32")
WORK = volume("sdd", 128, "8:48", fstype="ext4", label="GENTUIX_WORK")


class LiveInstallTests(unittest.TestCase):
    def setUp(self):
        self.tool = run_path(str(TOOLS / "live-install.py"))

    def answer(self, function, *replies, **replacements):
        names = self.tool[function].__globals__
        return patch.dict(names, input=Mock(side_effect=replies), **replacements)

    def test_windows_is_recognized_by_file_system_or_partition_type(self):
        find = storage.windows_partitions
        self.assertEqual(len(find(self.tool["members"](WINDOWS))), 1)
        self.assertTrue(find([volume("a", 1, "1:1", parttype="E3C9E316-0B5C-4DB8-817D-F92DF00215AE")]))
        self.assertTrue(find([volume("a", 1, "1:1", fstype="ntfs")]))
        self.assertFalse(find(self.tool["members"](LIVE)))
        self.assertIn("ZAWIERA WINDOWS", self.tool["describe"](WINDOWS))

    def test_only_free_fixed_disks_of_the_right_size_can_be_chosen(self):
        output = io.StringIO()
        with self.answer("choose", "2"), contextlib.redirect_stdout(output):
            chosen = self.tool["choose"]("", [LIVE, WINDOWS, SMALL, EMPTY], {"8:17"}, 20 * storage.GIB)
        self.assertIs(chosen, EMPTY)
        self.assertIn("system live", output.getvalue())
        self.assertIn("za mały", output.getvalue())
        for reply in ("", "3", "sda"):
            with self.answer("choose", reply), contextlib.redirect_stdout(io.StringIO()), \
                    self.assertRaisesRegex(storage.Refusal, "Niczego nie zmieniono"):
                self.tool["choose"]("", [LIVE, WINDOWS, SMALL, EMPTY], {"8:17"}, 20 * storage.GIB)
        mounted = volume("sde", 256, "8:64", mounted="/run/media/data")
        self.assertEqual(self.tool["problem"](mounted, set()), "jest używany")
        self.assertIsNotNone(self.tool["problem"](volume("sdf", 256, "8:80", rm=True), set()))

    def test_a_flash_drive_can_be_the_target_but_not_a_new_workspace(self):
        drive = volume("sde", 128, "8:64", tran="usb", rm=True)
        with self.answer("choose", "1"), contextlib.redirect_stdout(io.StringIO()):
            self.assertIs(self.tool["choose"]("", [LIVE, drive], {"8:17"}, 20 * storage.GIB, removable=True), drive)
        run = Mock()
        with self.answer("workspace_device", "1", "WYMAZ sde", run=run), contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(storage.Refusal, "Nie ma odpowiedniego dysku"):
            self.tool["workspace_device"]([drive], set())
        run.assert_not_called()

    def test_a_workspace_on_the_live_drive_is_found(self):
        live = volume("sdb", 16, "8:16", tran="usb", rm=True, children=[
            volume("sdb2", 5, "8:18", fstype="iso9660", mounted="/run/initramfs/live"),
            volume("sdb3", 8, "8:19", fstype="ext4", label="GENTUIX_WORK")])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.tool["workspace_device"]([live], {"8:16", "8:18", "8:19"}), "/dev/sdb3")

    def test_existing_workspace_is_used_without_formatting(self):
        run = Mock()
        with self.answer("workspace_device", run=run), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.tool["workspace_device"]([WINDOWS, WORK], set()), "/dev/sdd")
            with self.assertRaisesRegex(storage.Refusal, "kilka"):
                self.tool["workspace_device"]([WORK, WORK], set())
        run.assert_not_called()

    def test_new_workspace_is_formatted_only_after_the_exact_phrase(self):
        for phrase, allowed in (("WYMAZ sda", True), ("wymaz sda", False), ("tak", False), ("", False)):
            run = Mock()
            with self.subTest(phrase=phrase), contextlib.redirect_stdout(io.StringIO()), \
                    self.answer("workspace_device", "1", phrase, run=run):
                if allowed:
                    self.assertEqual(self.tool["workspace_device"]([EMPTY], set()), "/dev/sda")
                    self.assertIn("/dev/sda", run.call_args_list[1].args)
                else:
                    with self.assertRaisesRegex(storage.Refusal, "Brak zgody"):
                        self.tool["workspace_device"]([EMPTY], set())
                    run.assert_not_called()

    def test_worker_refuses_a_windows_disk_without_the_separate_option(self):
        reply = Mock(stdout='{"blockdevices":[{"path":"/dev/a","fstype":null,"parttype":null},'
                            '{"path":"/dev/a3","fstype":"BitLocker","parttype":null}]}')
        with patch.object(storage, "stable_device", return_value=Path("/dev/a")), \
                patch.object(storage, "run", return_value=reply):
            with self.assertRaisesRegex(storage.Refusal, "--erase-windows"):
                storage.check_windows(Path("/dev/disk/by-id/ata-a"))
            reply.stdout = '{"blockdevices":[{"path":"/dev/a","fstype":"ext4","parttype":null}]}'
            storage.check_windows(Path("/dev/disk/by-id/ata-a"))


if __name__ == "__main__":
    unittest.main()
