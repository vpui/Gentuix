#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later

import gzip
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import reference_sources as sources


SYSTEMD = sources.SYSTEMD_STAGE


class ReferenceSourcesTests(unittest.TestCase):
    def test_signed_metadata_requires_the_pinned_release_and_exact_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            digest, key = root / "DIGESTS", root / "release.gpg"
            digest.touch()
            key.touch()
            payload = f"# SHA512 HASH\n{SYSTEMD.sha512}  {SYSTEMD.filename}\n".encode("ascii")
            signer = f"[GNUPG:] VALIDSIG subkey {sources.RELEASE_KEY}".encode("ascii")
            with patch.object(sources.subprocess, "run", return_value=SimpleNamespace(
                returncode=0, stdout=payload, stderr=signer,
            )) as verify:
                sources.verify_digests(digest, key)
                verify.return_value.stdout = payload * 2
                with self.assertRaisesRegex(sources.Refusal, "exactly once"):
                    sources.verify_digests(digest, key)
                verify.return_value.stderr = b"[GNUPG:] VALIDSIG other-key"
                with self.assertRaisesRegex(sources.Refusal, "not the pinned"):
                    sources.verify_digests(digest, key)

    def test_openrc_stage_pin_does_not_authorize_a_systemd_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage = sources.OPENRC_STAGE
            image = root / stage.filename
            image.write_bytes(b"mock stage3 archive")
            stage = stage._replace(size_bytes=image.stat().st_size, sha512=hashlib.sha512(image.read_bytes()).hexdigest())
            digests, key = root / (image.name + ".DIGESTS"), root / "release.gpg"
            digests.touch()
            key.touch()
            signer = f"[GNUPG:] VALIDSIG subkey {sources.RELEASE_KEY}".encode("ascii")
            payload = f"# SHA512 HASH\n{stage.sha512}  {stage.filename}\n".encode("ascii")
            with patch.object(sources.subprocess, "run", return_value=SimpleNamespace(
                returncode=0, stdout=payload, stderr=signer,
            )):
                result = sources.verify_stage(image, digests, key, stage_pin=stage)
                self.assertEqual(result["sha512"], stage.sha512)
                with self.assertRaisesRegex(sources.Refusal, "Expected the pinned stage3"):
                    sources.verify_stage(image, digests, key)
                with self.assertRaisesRegex(sources.Refusal, "Expected the pinned stage3"):
                    sources.verify_stage(root / SYSTEMD.filename, digests, key, stage_pin=stage)
                with self.assertRaisesRegex(sources.Refusal, "exactly once"):
                    sources.verify_digests(digests, key)
                image.write_bytes(b"fake stage3 archive")
                with self.assertRaisesRegex(sources.Refusal, "bytes do not match"):
                    sources.verify_stage(image, digests, key, stage_pin=stage)
            self.assertEqual(sources.workspace_sources(root, stage_pin=stage).stage3.name, stage.filename)
            self.assertEqual(sources.workspace_sources(root).stage3.name, SYSTEMD.filename)

    def test_repository_identity_is_independent_of_gzip_encoding(self):
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w", pax_headers={"comment": sources.REPO}) as tree:
            tree.addfile(tarfile.TarInfo("metadata/"))
        payload = archive.getvalue()
        with tempfile.TemporaryDirectory() as directory, patch.multiple(
            sources, REPO_TAR_SIZE=len(payload), REPO_TAR_SHA256=hashlib.sha256(payload).hexdigest(),
        ):
            path = Path(directory) / "portage.tar.gz"
            for level in (1, 9):
                path.write_bytes(gzip.compress(payload, compresslevel=level))
                sources.verify_repository(path)
            path.write_bytes(gzip.compress(payload + b"over limit"))
            with self.assertRaisesRegex(sources.Refusal, "beyond its pinned size"):
                sources.verify_repository(path)

    def test_unverified_or_interrupted_download_cannot_replace_the_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)
            name, expected = "pinned.tar", b"verified contents"
            target = cache / name
            target.write_bytes(b"corrupt existing contents")
            expected_hash = hashlib.sha256(expected).hexdigest()

            def verify(path):
                sources.verify_file(path, "sha256", expected_hash)

            def interrupted(path):
                path.write_bytes(b"unfinished")
                raise subprocess.CalledProcessError(18, "curl")

            with self.assertRaises(subprocess.CalledProcessError):
                sources.cached_file(cache, name, interrupted, verify)
            self.assertEqual(list(cache.iterdir()), [target])
            self.assertEqual(target.read_bytes(), b"corrupt existing contents")
            with self.assertRaisesRegex(sources.Refusal, "failed pinned"):
                sources.cached_file(cache, name, lambda path: path.write_bytes(b"wrong"), verify)
            self.assertEqual(sources.cached_file(cache, name, lambda path: path.write_bytes(expected), verify), target)
            offline = Mock(side_effect=AssertionError("the verified cache should be reused"))
            self.assertEqual(sources.cached_file(cache, name, offline, verify), target)
            offline.assert_not_called()

    def test_refuses_special_source_files_before_reading_them(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "digest-pipe"
            os.mkfifo(path)
            with self.assertRaisesRegex(sources.Refusal, "regular file"):
                sources.open_regular(path, trusted=False)

    def test_large_downloads_have_more_time_with_the_same_idle_guard(self):
        path = Path("incoming") / SYSTEMD.filename
        verify = Mock()
        with patch.object(sources, "run_fetch") as transfer:
            sources.fetch_file(path, SYSTEMD.directory, SYSTEMD.size_bytes, verify)
            arguments = transfer.call_args.args
            self.assertGreater(int(arguments[arguments.index("--max-time") + 1]), 300)
            self.assertEqual(arguments[arguments.index("--speed-time") + 1], "30")
            self.assertEqual(arguments[arguments.index("--max-filesize") + 1], str(SYSTEMD.size_bytes))
            verify.assert_called_once_with(path)

    def test_refused_download_names_every_failed_mirror_and_its_cause(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / SYSTEMD.filename
            path.write_bytes(b"first attempt")
            verify = Mock()
            failures = [subprocess.CalledProcessError(code, "curl") for code in (6, 60, 22)]
            with patch.object(sources, "run_fetch", side_effect=failures) as transfer:
                with self.assertRaisesRegex(sources.Refusal, 
                                            r"distfiles\.gentoo\.org: DNS .*distfiles-cdn\.gentoo\.org: .*certificate"
                                            r".*gentoo\.osuosl\.org: The mirror did not serve"):
                    sources.fetch_file(path, SYSTEMD.directory, SYSTEMD.size_bytes, verify)
            self.assertEqual(transfer.call_count, 3)
            verify.assert_not_called()
            self.assertFalse(path.exists())

    def test_withdrawn_stage3_points_to_the_verified_local_cache(self):
        withdrawn = subprocess.CalledProcessError(22, "curl")
        with tempfile.TemporaryDirectory() as directory, patch.object(sources, "protected_path"), \
             patch.object(sources, "run_fetch", side_effect=withdrawn):
            with self.assertRaises(sources.Refusal) as refused:
                sources.acquire(Path(directory), Mock())
        message = str(refused.exception)
        self.assertIn(f"reference-sources/{SYSTEMD.filename}.DIGESTS", message)
        self.assertIn("same Gentoo build", message)

    def test_network_failure_does_not_claim_that_the_stage3_was_withdrawn(self):
        offline = subprocess.CalledProcessError(6, "curl")
        with tempfile.TemporaryDirectory() as directory, patch.object(sources, "protected_path"), \
             patch.object(sources, "run_fetch", side_effect=offline):
            with self.assertRaisesRegex(sources.Refusal, "DNS") as refused:
                sources.acquire(Path(directory), Mock())
        self.assertNotIn("same Gentoo build", str(refused.exception))

    def test_acquisition_reports_the_stage_before_accessing_each_artifact(self):
        events = []
        with tempfile.TemporaryDirectory() as directory, patch.object(sources, "protected_path"), patch.object(
            sources, "cached_file", side_effect=lambda cache, name, fetch, verify: events.append(name),
        ):
            paths = sources.acquire(Path(directory), events.append)
        self.assertEqual(events, ["fetch_sources", paths.digests.name, "fetch_stage3", paths.stage3.name,
                                  "fetch_repository", paths.repo_archive.name, "fetch_kernel", paths.kernel_artifact.name])

    def test_hyprland_sources_are_checked_against_the_audited_recipes(self):
        checksum = hashlib.sha512(b"upstream").hexdigest()
        audit = {"HYPROVERLAY": "a" * 40, "HYPROVERLAY_EXPORT_SHA256": "", "source_url": lambda _: "https://example.org/a",
                 "PUBLISHED_SOURCES": [SimpleNamespace(filename="a-1.tar.gz")]}
        with tempfile.TemporaryDirectory() as directory, patch.object(sources, "protected_path"), \
             patch.object(sources, "run_path", return_value=audit):
            cache = Path(directory) / "reference-sources"
            cache.mkdir()
            overlay = cache / "hyproverlay-aaaaaaa.tar"
            manifest = f"DIST a-1.tar.gz 8 BLAKE2B 00 SHA512 {checksum}\n".encode()
            with tarfile.open(overlay, "w") as archive:
                entry = tarfile.TarInfo("gui-apps/a/Manifest")
                entry.size = len(manifest)
                archive.addfile(entry, io.BytesIO(manifest))
            audit["HYPROVERLAY_EXPORT_SHA256"] = hashlib.sha256(overlay.read_bytes()).hexdigest()

            def transfer(content):
                def run(*command, **_):
                    self.assertIn("--location", command)
                    Path(command[command.index("--output") + 1]).write_bytes(content)
                return run

            with patch.object(sources, "run_fetch", side_effect=transfer(b"tampered")), \
                 self.assertRaisesRegex(sources.Refusal, "SHA512"):
                sources.acquire_hyprland(Path(directory), Mock())
            with patch.object(sources, "run_fetch", side_effect=transfer(b"upstream")) as fetch:
                result = sources.acquire_hyprland(Path(directory), Mock())
                self.assertEqual(result, (overlay, cache))
                self.assertEqual(sources.acquire_hyprland(Path(directory), Mock()), result)
                fetch.assert_called_once()


if __name__ == "__main__":
    unittest.main()
