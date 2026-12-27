#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keep the reviewed package versions complete and tied to the pinned Gentoo trees."""

import json
import re
import sys
import unittest
from pathlib import Path
from runpy import run_path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from reference_hardware import HARDWARE_PROFILES
from reference_profiles import ONLINE_DESKTOPS
from reference_sources import repository_pin

REVIEW = json.loads((ROOT / "data/reviewed-packages.json").read_text(encoding="ascii"))
VERSION = re.compile(r"[a-z0-9-]+/[A-Za-z0-9+_-]+-[0-9][A-Za-z0-9._]*(-r[0-9]+)?(:[A-Za-z0-9._/+-]+)?")


class ReviewedPackagesTest(unittest.TestCase):
    def test_review_covers_every_desktop_at_its_pinned_tree(self):
        self.assertEqual(set(REVIEW), {"none", *ONLINE_DESKTOPS})
        for desktop, record in REVIEW.items():
            with self.subTest(desktop=desktop):
                self.assertEqual(record["revision"], repository_pin(desktop).revision)
                expected = {"open"} if desktop == "none" else set(HARDWARE_PROFILES)
                self.assertEqual(set(record["hardware"]), expected)

    def test_entries_are_sorted_exact_versions(self):
        for desktop, record in REVIEW.items():
            for name, packages in {"packages": record["packages"], **record["hardware"]}.items():
                with self.subTest(desktop=desktop, section=name):
                    self.assertEqual(packages, sorted(set(packages)))
                    self.assertEqual([p for p in packages if not VERSION.fullmatch(p)], [])
                    if name != "packages":
                        self.assertFalse(set(packages) & set(record["packages"]))

    def test_every_pinned_root_is_reviewed(self):
        base = run_path(str(ROOT / "tools/prepare-reference.py"))["REFERENCE_PACKAGES"]
        for desktop, record in REVIEW.items():
            known = {package.split(":")[0] for package in record["packages"]}
            roots = (*base, *(ONLINE_DESKTOPS[desktop].packages if desktop in ONLINE_DESKTOPS else ()))
            self.assertEqual({a[1:].split(":")[0] for a in roots if a.startswith("=")} - known, set(), desktop)
            for hardware, packages in record["hardware"].items():
                wanted = {atom[1:] for atom in HARDWARE_PROFILES[hardware].packages}
                self.assertEqual(wanted - known - {p.split(":")[0] for p in packages}, set(), (desktop, hardware))

    def test_survey_records_additions_of_each_hardware_profile(self):
        reviewed = run_path(str(ROOT / "tools/survey-packages.py"))["reviewed"]
        shared = '[ebuild  N     ] sys-block/parted-3.7::gentoo  USE="nls" 1,924 KiB\n'
        driver = "[ebuild  N     ] x11-drivers/nvidia-drivers-595.112.07-r2:0/595::gentoo  0 KiB\n"
        record = reviewed({("xfce", None, "systemd"): shared, ("xfce", "nvidia-595", "systemd"): shared + driver})["xfce"]
        self.assertEqual(record["packages"], ["sys-block/parted-3.7"])
        self.assertEqual(record["hardware"], {"nvidia-595": ["x11-drivers/nvidia-drivers-595.112.07-r2:0/595"]})


if __name__ == "__main__":
    unittest.main()
