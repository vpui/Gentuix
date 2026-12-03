#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later

import gzip
from io import BytesIO
import lzma
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/minimal-runtime"))
import assemble


class MinimalRuntimeTests(unittest.TestCase):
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
