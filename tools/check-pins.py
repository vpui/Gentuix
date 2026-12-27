#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check that Gentoo mirrors still serve the pinned inputs and that their builds are recent."""

import argparse
from datetime import datetime, timezone
import http.client
import json
from pathlib import Path
import re
import sys
from typing import NamedTuple

import reference_sources


class Artifact(NamedTuple):
    path: str
    size: int | None


def pinned_artifacts(recipe=None):
    artifacts = []
    for stage in (reference_sources.SYSTEMD_STAGE, reference_sources.OPENRC_STAGE):
        artifacts += [Artifact(stage.directory + stage.filename + ".DIGESTS", None),
                      Artifact(stage.directory + stage.filename, stage.size_bytes)]
    artifacts.append(Artifact(reference_sources.KERNEL_DIRECTORY + reference_sources.KERNEL_ARTIFACT,
                              reference_sources.KERNEL_ARTIFACT_SIZE))
    if recipe is not None:
        source = json.loads(recipe.read_text(encoding="utf-8"))
        build = re.fullmatch(r"livegui-amd64-(\d{8}T\d{6}Z)\.iso", source["iso"])
        if build is None:
            raise ValueError("The recipe does not name an official LiveGUI image.")
        artifacts.append(Artifact(f"{reference_sources.AUTOBUILDS}{build[1]}/{source['iso']}", source["bytes"]))
    return artifacts


def head(mirror, path):
    connection = http.client.HTTPSConnection(mirror, timeout=20)
    try:
        connection.request("HEAD", path)
        response = connection.getresponse()
        length = response.getheader("Content-Length")
        return response.status, int(length) if length else None
    finally:
        connection.close()


def availability(artifact, probe):
    """Return the mirrors with the pinned file and the reason why each other mirror was rejected."""
    available, failures = [], []
    for mirror in reference_sources.MIRRORS:
        try:
            status, size = probe(mirror, artifact.path)
        except (OSError, http.client.HTTPException) as error:
            failures.append(f"{mirror}: {error}")
            continue
        if status != 200:
            failures.append(f"{mirror}: HTTP {status}")
        elif artifact.size is not None and size != artifact.size:
            failures.append(f"{mirror}: {size} bytes instead of {artifact.size}")
        else:
            available.append(mirror)
    return available, failures


def check(artifacts, now, max_age, probe=head):
    passed = True
    for artifact in artifacts:
        name = artifact.path.rsplit("/", 1)[1]
        available, failures = availability(artifact, probe)
        if not available:
            print(f"UNAVAILABLE {name} ({'; '.join(failures)})")
            passed = False
            continue
        print(f"available {name} ({', '.join(available)})")
        # Mirrors rotate dated autobuilds. The kernel directory keeps its older packages.
        build = re.match(re.escape(reference_sources.AUTOBUILDS) + r"(\d{8}T\d{6}Z)/", artifact.path)
        if build:
            age = (now - datetime.strptime(build[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)).days
            if age > max_age:
                print(f"AGING {name} is {age} days old. Qualify a newer Gentoo build before the mirrors withdraw it.")
                passed = False
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipe", type=Path, help="also check the LiveGUI image named by a Minimal runtime.json")
    parser.add_argument("--max-age", type=int, default=28, metavar="DAYS", help="oldest accepted build (default: 28)")
    args = parser.parse_args()
    sys.exit(not check(pinned_artifacts(args.recipe), datetime.now(timezone.utc), args.max_age))


if __name__ == "__main__":
    main()
