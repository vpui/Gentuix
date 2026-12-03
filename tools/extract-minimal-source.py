#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify the pinned Gentoo LiveGUI and extract the compact build inputs."""

import argparse
import os
from pathlib import Path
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


def extract(image, output):
    trust = Path(__file__).resolve().parents[1] / "data" / "bootstrap"
    with image.open("rb") as stream:
        before = os.fstat(stream.fileno())
        if before.st_size != SIZE:
            raise ValueError("use livegui-amd64-20260913T163055Z.iso")
        status = subprocess.run(
            ["gpgv", "--status-fd", "1", "--keyring", str(trust / "gentoo-weekly.gpg"),
             str(trust / "livegui.iso.asc"), "-"],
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
            source = pycdlib.PyCdlib()
            source.open_fp(stream)
            try:
                for iso_path, name in FILES.items():
                    with (staging / name).open("wb") as target:
                        source.get_file_from_iso_fp(target, rr_path=iso_path, blocksize=1024 * 1024)
            finally:
                source.close()
            after = os.fstat(stream.fileno())
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError("the ISO changed during extraction")
            for name in FILES.values():
                (staging / name).replace(output / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        extract(args.image, args.output)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
