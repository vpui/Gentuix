#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the image builder without touching a disk."""

import argparse
import contextlib
import io
import json
from pathlib import Path
from runpy import run_path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import reference_storage as storage

PASSWORD = "only-for-this-test"
MATERIAL = {"dependency_resolution": {}, "boot": {}, "system_tree": {}}
DISK = {"stable_id": "serial:TEST", "size_bytes": 24 * storage.GIB}


class BuildImageTests(unittest.TestCase):
    def setUp(self):
        self.tool = run_path(str(TOOLS / "build-image.py"))
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        self.args = self.tool["arguments"](["--workspace", directory.name, "--target", "/dev/disk/by-id/ata-TEST"])

    def patched(self, function, **replacements):
        return patch.dict(self.tool[function].__globals__, replacements)

    def test_only_a_uefi_virtual_machine_with_an_empty_disk_is_accepted(self):
        probe = Mock(return_value=Mock(stdout=""))
        good = {"reference_vm": lambda: True, "live_firmware": lambda: "uefi", "check_fixture": Mock(),
                "stable_device": lambda path: Path("/dev/sda"), "run": probe}
        with self.patched("check_machine", **good):
            self.tool["check_machine"](self.args)
        for change, message in (({"reference_vm": lambda: False}, "maszynie wirtualnej"),
                                ({"live_firmware": lambda: "bios"}, "UEFI"),
                                ({"run": Mock(return_value=Mock(stdout="0x438 ext4\n"))}, "nie jest pusty")):
            with self.subTest(message), self.patched("check_machine", **{**good, **change}), \
                    self.assertRaisesRegex(storage.Refusal, message):
                self.tool["check_machine"](self.args)

    def build(self, *, prepared):
        calls = []

        def record(name, result=None):
            def call(*positional, **named):
                calls.append((name, positional, named))
                return result
            return call

        worker = {name: record(name) for name in ("check_floor", "require_inactive_target", "lock_plan", "seal_file",
                                                  "check_choices", "apply_plan")}
        worker.update(initial_target=record("initial_target", DISK),
                      resolve_material=record("resolve_material", (MATERIAL, "archive")),
                      checked_plan=record("checked_plan", ({"plan": 1}, b"{}", "digest")))
        name = self.tool["online_material"]("hyprland", "systemd", "open")
        if prepared:
            (self.workspace / name).write_text(json.dumps(MATERIAL), encoding="ascii")
        scripts = {"install-reference.py": worker, "prepare-reference.py": {"prepare_official": record("prepare")}}
        with self.patched("build", script=scripts.__getitem__, lock=record("lock")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.tool["build"](self.args, PASSWORD)
        return name, calls

    def test_missing_system_is_prepared_for_real_graphics_before_the_disk_is_written(self):
        name, calls = self.build(prepared=False)
        order = [call[0] for call in calls]
        self.assertLess(order.index("prepare"), order.index("resolve_material"))
        self.assertLess(order.index("lock_plan"), order.index("apply_plan"))
        self.assertEqual(order[-1], "apply_plan")
        named = next(call[2] for call in calls if call[0] == "prepare")
        self.assertEqual((named["desktop"], named["hardware"]), ("hyprland", "open"))
        self.assertEqual(next(call[1][0].material for call in calls if call[0] == "resolve_material"), name)

    def test_prepared_system_is_reused_and_the_plan_stays_bound_to_its_digest(self):
        _, calls = self.build(prepared=True)
        self.assertNotIn("prepare", [call[0] for call in calls])
        applied = next(call[1] for call in calls if call[0] == "apply_plan")
        self.assertIn("digest", applied)
        self.assertIn(PASSWORD, applied)
        self.assertNotIn(PASSWORD, str([call for call in calls if call[0] != "apply_plan"]))

    def test_unsupported_desktops_are_refused_by_the_parser(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.tool["arguments"](["--workspace", "/w", "--target", "/dev/x", "--desktop", "none"])


if __name__ == "__main__":
    unittest.main()
