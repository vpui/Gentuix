#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later

from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import reference_hardware as hardware
from reference_storage import Refusal


VMSVGA = hardware.Adapter("0x15ad", "0x0405")
INTEL = hardware.Adapter("0x8086", "0x46a6")
AMD = hardware.Adapter("0x1002", "0x73df")
RTX = hardware.Adapter("0x10de", "0x2684")
GTX1080 = hardware.Adapter("0x10de", "0x1b80")
GTX780 = hardware.Adapter("0x10de", "0x1004")


class HardwareTests(unittest.TestCase):
    def test_reads_display_and_3d_controllers_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for address, code, vendor, device in (
                ("0000:01:00.0", "0x030200", "0x10de", "0x2684"),
                ("0000:00:02.0", "0x030000", "0x8086", "0x46a6"),
                ("0000:01:00.1", "0x040300", "0x10de", "0x22ba"),
            ):
                (root / address).mkdir()
                for name, value in (("class", code), ("vendor", vendor), ("device", device)):
                    (root / address / name).write_text(value + "\n")
            self.assertEqual(hardware.graphics_adapters(root), [INTEL, RTX])

    def test_virtual_machines_keep_the_qualified_reference_drivers(self):
        for adapters in ([VMSVGA], []):
            self.assertIsNone(hardware.select("auto", adapters, physical=False))
        with self.assertRaisesRegex(Refusal, "NVIDIA"):
            hardware.select("nvidia", [VMSVGA], physical=False)

    def test_open_drivers_cover_every_vendor_by_default(self):
        for adapters in ([INTEL], [AMD], [RTX], [GTX780], [INTEL, RTX], []):
            with self.subTest(adapters=adapters):
                self.assertEqual(hardware.select("auto", adapters, physical=True), "open")

    def test_nvidia_choice_follows_the_generation_of_the_card(self):
        self.assertEqual(hardware.select("nvidia", [INTEL, RTX], physical=True), "nvidia-595")
        self.assertEqual(hardware.select("nvidia", [GTX1080], physical=True), "nvidia-580")
        # First and last devices of the generations on both sides of the driver split.
        for device, branch in (("0x1340", "nvidia-580"), ("0x1df6", "nvidia-580"), ("0x1e02", "nvidia-595"),
                               ("0x2182", "nvidia-595"), ("0x2c05", "nvidia-595")):
            with self.subTest(device=device):
                adapter = hardware.Adapter("0x10de", device)
                self.assertEqual(hardware.select("nvidia", [adapter], physical=True), branch)

    def test_nvidia_choice_refuses_cards_without_a_supported_driver(self):
        for adapters, reason in (([INTEL], "No NVIDIA"), ([GTX780], "too old"), ([GTX1080, RTX], "different driver")):
            with self.subTest(adapters=adapters), self.assertRaisesRegex(Refusal, reason):
                hardware.select("nvidia", adapters, physical=True)

    def test_every_listed_card_receives_its_own_branch(self):
        self.assertEqual(set(hardware.NVIDIA_DEVICES), {"nvidia-580", "nvidia-595"})
        for branch, devices in hardware.NVIDIA_DEVICES.items():
            self.assertGreater(len(devices), 100)
            for device in devices:
                self.assertEqual(hardware.select("nvidia", [hardware.Adapter(hardware.NVIDIA, device)], physical=True),
                                 branch, device)

    def test_cards_newer_than_the_driver_keep_working_with_open_drivers(self):
        """The proprietary package blocks nouveau, so an unlisted card would lose its display."""
        for device in ("0x3fff", "0x1dff", "0x2fff"):
            card = hardware.Adapter(hardware.NVIDIA, device)
            with self.subTest(device=device):
                with self.assertRaisesRegex(Refusal, "does not list"):
                    hardware.select("nvidia", [card], physical=True)
                with self.assertRaisesRegex(Refusal, "does not list"):
                    hardware.select("nvidia", [RTX, card], physical=True)
                self.assertEqual(hardware.select("auto", [card], physical=True), "open")

    def test_unknown_choice_is_refused(self):
        with self.assertRaises(Refusal):
            hardware.select("nouveau", [RTX], physical=True)

    def test_only_nvidia_profiles_accept_its_licence(self):
        profiles = hardware.HARDWARE_PROFILES
        self.assertEqual(set(profiles), {"open", "nvidia-580", "nvidia-595"})
        self.assertNotIn("NVIDIA", " ".join(profiles["open"].licenses.values()))
        for branch in ("nvidia-580", "nvidia-595"):
            self.assertEqual([atom for atom, name in profiles[branch].licenses.items() if "NVIDIA" in name],
                             [profiles[branch].driver])
            self.assertIn(profiles[branch].driver, profiles[branch].packages)

    def test_independent_gate_uses_the_same_drivers_and_licences(self):
        gate = (Path(__file__).resolve().parents[1] / "src/prepared.c").read_text(encoding="utf-8")
        for name, profile in hardware.HARDWARE_PROFILES.items():
            self.assertIn(f'{{"{name}", "{hardware.licenses(name)}",', gate)
            for atom in profile.packages:
                self.assertIn(f'"{atom}"', gate)

    def test_report_explains_the_choice_without_changing_anything(self):
        output = io.StringIO()
        with redirect_stdout(output):
            hardware.report([INTEL, RTX], physical=True)
        self.assertIn("0x8086:0x46a6", output.getvalue())
        self.assertIn("auto: open", output.getvalue())
        self.assertIn("nvidia: nvidia-595", output.getvalue())
        output = io.StringIO()
        with redirect_stdout(output):
            hardware.report([GTX780], physical=True)
        self.assertRegex(output.getvalue(), "nvidia: unavailable.*too old")


if __name__ == "__main__":
    unittest.main()
