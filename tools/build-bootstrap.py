#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build a versioned HTTPS release from the selected Gentoo Installer bundles."""

import argparse
import base64
import gzip
import hashlib
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
FLAVORS = ("linux-x86_64", "minimal-x86_64")
MAX_ARCHIVE = 512 * 1024**2
MAX_EXPANDED = 1024**3


def verify_layout(archive, prefix, version, flavor):
    seen = set()
    digests = {}
    manifest_lines = None
    manifest_path = PurePosixPath(prefix, "MANIFEST.sha256")
    with tarfile.open(archive, "r:gz") as packages:
        for item in packages:
            path = PurePosixPath(item.name)
            if (not path.parts or path.parts[0] != prefix or ".." in path.parts
                    or not (item.isreg() or item.isdir()) or path in seen):
                raise ValueError(f"{archive.name}: invalid archive member {item.name}")
            seen.add(path)
            if item.isreg():
                with packages.extractfile(item) as payload:
                    if path == manifest_path:
                        if item.size > 1024**2:
                            raise ValueError(f"{archive.name}: package manifest is too large")
                        manifest_lines = payload.read().decode("utf-8").splitlines()
                    else:
                        digests[path] = hashlib.file_digest(payload, "sha256").hexdigest()
        required = ["gentoo-installer", "VERSION", "bin/installer-wizard"]
        if flavor == "minimal-x86_64":
            compact = "data/bootstrap/compact/"
            if PurePosixPath(prefix, compact + "runtime.json") in digests:
                required += [compact + "runtime.json", "tools/minimal-runtime/assemble.py"]
                if any(PurePosixPath(prefix, compact + name) in digests for name in ("gentoo", "gentoo.igz")):
                    raise ValueError(f"{archive.name}: unexpected redistributed Gentoo binaries in recipe package")
            else:
                required += [compact + name for name in ("gentoo", "gentoo.igz", "SHA256SUMS")]
        if manifest_lines is None or not all(PurePosixPath(prefix, name) in digests for name in required):
            raise ValueError(f"{archive.name}: incomplete package")
        for line in manifest_lines:
            digest, separator, name = line.partition("  ./")
            if (not separator or not re.fullmatch(r"[a-f0-9]{64}", digest)
                    or digests.pop(PurePosixPath(prefix, name), None) != digest):
                raise ValueError(f"{archive.name}: invalid package checksum for {name}")
        if digests:
            raise ValueError(f"{archive.name}: package manifest does not cover every file")
        with packages.extractfile(prefix + "/VERSION") as version_file:
            if version_file.read(128).decode().strip() != version:
                raise ValueError(f"{archive.name}: unexpected VERSION")


def stage_bundle(source, target, version, flavor):
    prefix = f"gentoo-installer-{version}-{flavor}"
    archive = target / (prefix + ".tar.gz")
    shutil.copyfile(source / archive.name, archive)
    size = archive.stat().st_size
    if not 1 <= size <= MAX_ARCHIVE:
        raise ValueError(f"{archive.name}: package exceeds the download limit")
    expanded = 0
    with gzip.open(archive, "rb") as stream:
        while chunk := stream.read(1024**2):
            expanded += len(chunk)
            if expanded > MAX_EXPANDED:
                raise ValueError(f"{archive.name}: expanded package is too large")
    verify_layout(archive, prefix, version, flavor)
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return f"bundle {flavor} {archive.name} {size} {expanded} {digest}"


def build(args):
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.+-]{0,62}", version):
        raise ValueError("Invalid installer version")
    release_url = args.release_url.rstrip("/")
    url = urlsplit(release_url)
    if (url.scheme != "https" or not url.hostname or url.username or url.password
            or url.query or url.fragment or not re.fullmatch(r"[A-Za-z0-9:/._~%+\[\]-]+", release_url)):
        raise ValueError("Use the HTTPS base URL for the versioned release directory")
    if not 1 <= args.valid_days <= 365:
        raise ValueError("The manifest must have a validity period of 1–365 days")
    if not re.fullmatch(r"[0-9A-F]{40}", args.fingerprint):
        raise ValueError("Supply the full uppercase OpenPGP primary fingerprint")

    output = args.output.resolve()
    if output.exists():
        raise ValueError(f"Output directory already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    key = subprocess.check_output(["gpg", "--batch", "--export", args.fingerprint])
    if not key:
        raise ValueError("The signing key was not found in the publisher keyring")

    with tempfile.TemporaryDirectory(prefix=".bootstrap-", dir=output.parent) as temp:
        staged = Path(temp) / "release"
        staged.mkdir()
        flavors = FLAVORS[:1] if args.livegui_only else FLAVORS
        entries = [stage_bundle(args.archives, staged, version, flavor) for flavor in flavors]
        deadline = int(time.time()) + args.valid_days * 86400
        manifest = staged / "release.manifest"
        manifest.write_text(
            "\n".join(["gentoo-installer-bootstrap-v1", f"version {version}",
                       f"valid-until {deadline}", *entries, ""]),
            encoding="ascii", newline="\n",
        )
        subprocess.run(["gpg", "--batch", "--local-user", args.fingerprint, "--armor",
                        "--detach-sign", "--output", str(manifest) + ".asc", str(manifest)], check=True)
        bootstrap = (ROOT / "tools/bootstrap.sh").read_text(encoding="utf-8")
        values = {
            "@RELEASE_URL@": release_url,
            "@VERSION@": version,
            "@FINGERPRINT@": args.fingerprint,
            "@KEY_DATA@": base64.b64encode(key).decode("ascii"),
        }
        for field, value in values.items():
            bootstrap = bootstrap.replace(field, shlex.quote(value))
        script = staged / "gentoo-bootstrap.sh"
        script.write_text(bootstrap, encoding="utf-8", newline="\n")
        script.chmod(0o755)
        digest = hashlib.sha256(script.read_bytes()).hexdigest()
        (staged / "gentoo-bootstrap.sh.sha256").write_text(
            f"{digest}  {script.name}\n", encoding="ascii", newline="\n")
        command = (
            'b=$(mktemp) && curl --disable -fsSL --proto "=https" --proto-redir "=https" '
            f'-o "$b" {shlex.quote(release_url + "/" + script.name)} '
            f'&& printf "%s  %s\\n" {digest} "$b" | sha256sum -c '
            '&& bash "$b"; r=$?; [ -z "${b:-}" ] || rm -f -- "$b"; (exit "$r")'
        )
        (staged / "command.txt").write_text(command + "\n", encoding="utf-8", newline="\n")
        staged.rename(output)
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, default=ROOT / "dist")
    parser.add_argument("--release-url", required=True)
    parser.add_argument("--fingerprint", required=True)
    parser.add_argument("--valid-days", type=int, default=30)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--livegui-only", action="store_true", help="stage only the LiveGUI package")
    args = parser.parse_args()
    try:
        build(args)
    except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Gentoo Installer: {error}\n")


if __name__ == "__main__":
    main()
