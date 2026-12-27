#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later

from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
CHECK = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/check-pins.py"))
SOURCES = CHECK["reference_sources"]
STAMP = SOURCES.SYSTEMD_STAGE.filename.split("-")[-1].split(".")[0]
BUILT = datetime.strptime(STAMP, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
NOW = BUILT + timedelta(days=14)
SIZES = {artifact.path: artifact.size for artifact in CHECK["pinned_artifacts"]()}


class CheckPinsTests(unittest.TestCase):
    def check(self, answers=None, *, now=NOW, max_age=28, recipe=None):
        """Answer each (mirror, path) with a status and length instead of contacting Gentoo."""
        def head(mirror, path):
            answer = (answers or {}).get((mirror, path), (200, SIZES.get(path)))
            if isinstance(answer, Exception):
                raise answer
            return answer

        output = io.StringIO()
        with redirect_stdout(output):
            passed = CHECK["check"](CHECK["pinned_artifacts"](recipe), now, max_age, head)
        return passed, output.getvalue()

    def everywhere(self, path, answer):
        return {(mirror, path): answer for mirror in SOURCES.MIRRORS}

    def test_covers_every_input_that_a_preparation_downloads_from_mirrors(self):
        names = {path.rsplit("/", 1)[1] for path in SIZES}
        for stage in (SOURCES.SYSTEMD_STAGE, SOURCES.OPENRC_STAGE):
            self.assertIn(stage.filename, names)
            self.assertIn(stage.filename + ".DIGESTS", names)
        self.assertIn(SOURCES.KERNEL_ARTIFACT, names)

    def test_available_recent_pins_pass(self):
        passed, output = self.check()
        self.assertTrue(passed)
        self.assertIn(SOURCES.SYSTEMD_STAGE.filename, output)

    def test_input_withdrawn_from_all_mirrors_fails(self):
        stage = SOURCES.OPENRC_STAGE
        passed, output = self.check(self.everywhere(stage.directory + stage.filename, (404, None)))
        self.assertFalse(passed)
        self.assertRegex(output, rf"UNAVAILABLE {stage.filename}.*HTTP 404")

    def test_one_working_mirror_is_enough(self):
        stage = SOURCES.SYSTEMD_STAGE
        answers = self.everywhere(stage.directory + stage.filename, OSError("offline"))
        del answers[SOURCES.MIRRORS[-1], stage.directory + stage.filename]
        self.assertTrue(self.check(answers)[0])

    def test_a_different_size_does_not_count_as_the_pinned_input(self):
        path = SOURCES.KERNEL_DIRECTORY + SOURCES.KERNEL_ARTIFACT
        passed, output = self.check(self.everywhere(path, (200, 12)))
        self.assertFalse(passed)
        self.assertIn("12 bytes", output)

    def test_available_but_aging_build_fails_before_gentoo_withdraws_it(self):
        passed, output = self.check(now=BUILT + timedelta(days=34))
        self.assertFalse(passed)
        self.assertRegex(output, rf"AGING {SOURCES.SYSTEMD_STAGE.filename}.*34 days")
        self.assertNotIn("AGING " + SOURCES.KERNEL_ARTIFACT, output)

    def test_minimal_recipe_adds_its_livegui_image(self):
        iso = f"livegui-amd64-{STAMP}.iso"
        with tempfile.TemporaryDirectory() as directory:
            recipe = Path(directory) / "runtime.json"
            recipe.write_text(json.dumps({"iso": iso, "bytes": 4785143808}))
            path = f"/releases/amd64/autobuilds/{STAMP}/{iso}"
            self.assertTrue(self.check({(mirror, path): (200, 4785143808) for mirror in SOURCES.MIRRORS},
                                       recipe=recipe)[0])
            passed, output = self.check(self.everywhere(path, (404, None)), recipe=recipe)
        self.assertFalse(passed)
        self.assertIn("UNAVAILABLE " + iso, output)


if __name__ == "__main__":
    unittest.main()
