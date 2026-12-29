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
from reference_profiles import MATERIAL_TREE, ONLINE_DESKTOPS
from reference_sources import repository_pin

REVIEW = json.loads((ROOT / "data/reviewed-packages.json").read_text(encoding="ascii"))
VERSION = re.compile(r"[a-z0-9-]+/[A-Za-z0-9+_-]+-[0-9][A-Za-z0-9._]*(-r[0-9]+)?(:[A-Za-z0-9._/+-]+)?")


class ReviewedPackagesTest(unittest.TestCase):
    def test_review_covers_every_desktop_at_its_pinned_tree(self):
        self.assertEqual(set(REVIEW), {"none", *ONLINE_DESKTOPS})
        for desktop, record in REVIEW.items():
            with self.subTest(desktop=desktop):
                self.assertEqual(record["revision"], repository_pin().revision)
                expected = {"open"} if desktop == "none" else set(HARDWARE_PROFILES)
                self.assertEqual(set(record["hardware"]), expected)

    def test_one_tree_names_the_materials_and_desktop_profiles(self):
        revision = repository_pin().revision
        self.assertEqual(MATERIAL_TREE, revision[:7])
        for desktop in ONLINE_DESKTOPS:
            profile = (ROOT / f"data/profiles/{desktop}.ini").read_text(encoding="utf-8")
            self.assertIn(f"revision={revision}\n", profile, desktop)

    def test_the_independent_gate_requires_reviewed_versions(self):
        gate = (ROOT / "src/prepared.c").read_text(encoding="utf-8")
        # Hyprland rows name their repository and belong to its separate qualification.
        required = set(re.findall(r'"=([a-z0-9-]+/[^"]+-[0-9][^"/:]*)"', gate))
        known = {package.split(":")[0] for record in REVIEW.values()
                 for packages in (record["packages"], *record["hardware"].values()) for package in packages}
        self.assertGreater(len(required), 40)
        self.assertEqual(required - known, set())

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
        binary = "[binary  N g   ] sys-block/parted-3.7-2::gentoo  1 KiB\n[binary   R    ] dev-libs/a-1-r2-13:0/3::gentoo  0 KiB\n"
        self.assertEqual(run_path(str(ROOT / "tools/survey-packages.py"))["selections"](shared + binary),
                         {"sys-block/parted-3.7", "dev-libs/a-1-r2:0/3"})
        driver = "[ebuild  N     ] x11-drivers/nvidia-drivers-595.112.13:0/595::gentoo  0 KiB\n"
        record = reviewed({("xfce", None, "systemd"): shared, ("xfce", "nvidia-595", "systemd"): shared + driver})["xfce"]
        self.assertEqual(record["packages"], ["sys-block/parted-3.7"])
        self.assertEqual(record["hardware"], {"nvidia-595": ["x11-drivers/nvidia-drivers-595.112.13:0/595"]})

    def test_survey_checks_the_official_part_of_hyprland(self):
        extract = run_path(str(ROOT / "tools/survey-packages.py"))["official_lines"]
        self.assertEqual(extract("=a/b-1::hyproverlay x\nc/d::gentoo y\ne/f z\n"), "c/d::gentoo y\ne/f z\n")
        recipe = run_path(str(ROOT / "tools/prepare-hyprland.py"))
        roots = extract(recipe["package_policy"]("open")[1]).splitlines()
        self.assertIn("gui-terms/foot::gentoo", roots)
        self.assertTrue(all("::gentoo" in atom for atom in roots))


if __name__ == "__main__":
    unittest.main()
