#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify an official Gentoo LiveGUI ISO and extract compact runtime inputs."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

import pycdlib


PRIMARY = "13EBBDBEDE7A12775DFDB1BABB572E0E2D182910"
SIGNER = "534E4209AB49EEE1C19D96162C44695DB9F6043D"
SIZE = 4319342592
FILES = {
    "/boot/gentoo": "gentoo",
    "/boot/gentoo.igz": "gentoo.igz",
    "/image.squashfs": "image.squashfs",
}


def iso_extents(record):
    spans = []
    while record is not None:
        spans.append([record.extent_location() * 2048, record.get_data_length()])
        record = record.data_continuation
    return spans


def extract(image, output, signature=None):
    trust = Path(__file__).resolve().parents[1] / "data" / "bootstrap"
    if signature is None:
        signature = trust / "livegui.iso.asc"
        if image.stat().st_size != SIZE:
            raise ValueError("use livegui-amd64-20260913T163055Z.iso or its official replacement with --signature")
    elif not re.fullmatch(r"livegui-amd64-\d{8}T\d{6}Z\.iso", image.name):
        raise ValueError("use the official LiveGUI ISO filename with --signature")
    with image.open("rb") as stream:
        before = os.fstat(stream.fileno())
        status = subprocess.run(
            ["gpgv", "--status-fd", "1", "--keyring", str(trust / "gentoo-weekly.gpg"),
             str(signature), "-"],
            stdin=stream, stdout=subprocess.PIPE, text=True, check=True,
        )
        if not any(
            len(row) > 4 and row[:3] == ["[GNUPG:]", "VALIDSIG", SIGNER] and row[-1] == PRIMARY
            for row in map(str.split, status.stdout.splitlines())
        ):
            raise ValueError("unexpected Gentoo signing fingerprint")
        print(f"Verified the pinned Gentoo ISO with {SIGNER}")
        stream.seek(0)
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".gentoo-source-", dir=output) as directory:
            staging = Path(directory)
            metadata = {"iso": image.name, "bytes": before.st_size, "files": {}}
            source = pycdlib.PyCdlib()
            source.open_fp(stream)
            try:
                for iso_path, name in FILES.items():
                    spans = iso_extents(source.get_record(rr_path=iso_path))
                    with (staging / name).open("wb") as target:
                        source.get_file_from_iso_fp(target, rr_path=iso_path, blocksize=1024 * 1024)
                    entry = metadata["files"][name] = {"spans": spans}
                    if name != "image.squashfs":
                        with (staging / name).open("rb") as target:
                            entry["sha256"] = hashlib.file_digest(target, "sha256").hexdigest()
            finally:
                source.close()
            after = os.fstat(stream.fileno())
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError("the ISO changed during extraction")
            for name in FILES.values():
                (staging / name).replace(output / name)
            (output / "source.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--signature", type=Path, help="detached signature published by Gentoo for this ISO")
    args = parser.parse_args()
    try:
        extract(args.image, args.output, args.signature)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
