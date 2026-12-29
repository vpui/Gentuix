#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Assemble the signed Gentuix recipe using byte ranges from Gentoo mirrors."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import hashlib
import http.client
import json
import lzma
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile


MIB = 1024**2
MAX_RANGE = 8 * MIB
MAX_DOWNLOAD = 384 * MIB
MAX_TREE = 384 * MIB
MAX_BLOCK = 1024**2
MIRRORS = ("distfiles.gentoo.org", "distfiles-cdn.gentoo.org", "gentoo.osuosl.org")
OPTICAL_DEVICES = Path("/dev")
STAGE = Path("gentoo-compact-stage")
GUI_ROOT = STAGE / "gui/root"
WORKER_TOOLS = (
    "install-reference.py", "minimal-reference.py", "reference_storage.py", "reference_wizard.py", "reference_sources.py",
    "reference_profiles.py", "reference_hardware.py", "reference_boot.py",
    "hyprland_session.py", "hyprland-share-picker.py", "render-hyprland.py",
)
WORKER_DATA = (Path("data/nvidia-devices.json"),)
PREPARATION_TOOLS = ("prepare-reference.py", "prepare-hyprland.py", "resolve-hyprland.py")
PREPARATION_DATA = (
    Path("data/bootstrap/gentoo-weekly.gpg"),
    Path("data/reviewed-packages.json"),
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_path(value):
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or '..' in path.parts or str(path) != value or '\0' in value:
        raise ValueError(f"Invalid recipe path {value!r}.")
    return Path(path)


def source_size(path):
    # stat() reports zero for block devices. Seeking also measures an attached optical image.
    with path.open("rb") as stream:
        return stream.seek(0, os.SEEK_END)


def optical_source(size, devices=None):
    """Find an attached image with the recipe's exact size. Every range is still verified by SHA-256."""
    for device in sorted((devices or OPTICAL_DEVICES).glob("sr[0-9]*")):
        try:
            if source_size(device) == size:
                return device
        except OSError:
            continue  # An empty drive reports a missing medium.
    return None


def fetch_range(header, span, local_iso):
    start, size, expected = span
    last = start + size - 1
    if local_iso is not None:
        with local_iso.open("rb") as stream:
            stream.seek(start)
            data = stream.read(size)
        if len(data) != size or sha256(data) != expected:
            raise ValueError(f"ISO range {start}-{last} failed verification.")
        return data

    iso = header["iso"]
    date = iso.removeprefix("livegui-amd64-").removesuffix(".iso")
    path = f"/releases/amd64/autobuilds/{date}/{iso}"
    content_range = f"bytes {start}-{last}/{header['bytes']}"
    failures = []
    for mirror in MIRRORS:
        connection = http.client.HTTPSConnection(mirror, timeout=20)
        try:
            connection.request("GET", path, headers={"Range": f"bytes={start}-{last}",
                                                     "Accept-Encoding": "identity"})
            response = connection.getresponse()
            if response.status != 206 or response.getheader("Content-Range") != content_range:
                failures.append(f"{mirror} HTTP {response.status} or unexpected range")
                continue
            data = response.read(size + 1)
            if len(data) == size and sha256(data) == expected:
                return data
            failures.append(f"{mirror} failed length or SHA-256 verification")
        except (OSError, http.client.HTTPException) as error:
            failures.append(f"{mirror} {error}")
        finally:
            connection.close()
    raise OSError(f"Gentoo ISO range {start}-{last} unavailable ({', '.join(failures)}). "
                  f"Gentoo mirrors withdraw older images. Attach the original {iso} to a second optical drive and retry.")


def cache_ranges(recipe, directory, local_iso):
    spans = recipe["ranges"]
    if not 1 <= len(spans) <= 4096:
        raise ValueError("Invalid count of Gentoo ISO ranges.")
    end = total = 0
    for start, size, digest in spans:
        if (not end <= start < recipe["bytes"] or not 1 <= size <= MAX_RANGE
                or start + size > recipe["bytes"] or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise ValueError("Invalid Gentoo ISO range.")
        end = start + size
        total += size
    if total > MAX_DOWNLOAD:
        raise ValueError("Gentoo material exceeds the download limit.")
    print(f"Verifying {total / MIB:.1f} MiB in {len(spans)} ranges from {recipe['iso']}.", flush=True)

    def store(entry):
        index, span = entry
        (directory / str(index)).write_bytes(fetch_range(recipe, span, local_iso))

    with ThreadPoolExecutor(max_workers=8) as executor:
        downloads = [executor.submit(store, entry) for entry in enumerate(spans)]
        try:
            for count, future in enumerate(as_completed(downloads), 1):
                future.result()
                if count % 32 == 0 and count < len(spans):
                    print(f"Verified {count}/{len(spans)} Gentoo ranges.", flush=True)
        finally:
            for future in downloads:
                future.cancel()


def write_parts(material, recipe, directory, target, limit):
    size, digest, parts = material
    if not 0 <= size <= limit:
        raise ValueError(f"Invalid material size for {target.name}.")
    written = 0
    checksum = hashlib.sha256()
    with target.open("xb") as stream:
        for index, offset, stored, skip, count, encoding in parts:
            if not 1 <= count <= MAX_RANGE or written + count > size:
                raise ValueError(f"Invalid output length for {target.name}.")
            if encoding == "zero":
                if [index, offset, stored, skip] != [-1, 0, 0, 0] or count > MAX_BLOCK:
                    raise ValueError(f"Invalid sparse block for {target.name}.")
                data = bytes(count)
            else:
                if (not 0 <= index < len(recipe["ranges"]) or not 0 < stored <= MAX_RANGE
                        or not 0 <= offset <= recipe["ranges"][index][1] - stored or skip < 0):
                    raise ValueError(f"Invalid stored block for {target.name}.")
                with (directory / str(index)).open("rb") as cache:
                    cache.seek(offset)
                    data = cache.read(stored)
                if encoding == "xz":
                    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=64 * MIB)
                    data = decoder.decompress(data, max_length=MAX_BLOCK + 1)
                    if not decoder.eof or decoder.unused_data or len(data) > MAX_BLOCK:
                        raise ValueError(f"Invalid XZ block for {target.name}.")
                elif encoding != "raw":
                    raise ValueError(f"Unknown material encoding {encoding!r}.")
                data = data[skip:skip + count]
            if len(data) != count:
                raise ValueError(f"Incomplete block for {target.name}.")
            stream.write(data)
            checksum.update(data)
            written += count
    if written != size or checksum.hexdigest() != digest:
        raise ValueError(f"Assembled file {target.name} failed SHA-256 verification.")


def assemble_tree(recipe, directory, package, root):
    directories = {Path('.')}
    size = 0
    if not 1 <= len(recipe["entries"]) <= 20000:
        raise ValueError("Invalid compact runtime file count.")
    for name, mode, uid, gid, kind, value in recipe["entries"]:
        relative = check_path(name)
        if relative.parent not in directories or not 0 <= mode <= 0o1777 or uid not in (0, 1000) or gid not in (0, 100):
            raise ValueError(f"Invalid metadata for {name}.")
        target = root / relative
        if kind == "dir":
            target.mkdir()
            directories.add(relative)
        elif kind == "link":
            target.symlink_to(value)
        elif kind == "package":
            source = package / check_path(value)
            size += source.stat().st_size
            shutil.copyfile(source, target)
        elif kind == "text":
            data = value.encode("utf-8")
            if len(data) > 4096:
                raise ValueError(f"Too much generated text in {name}.")
            size += len(data)
            target.write_bytes(data)
        elif kind == "gentoo":
            size += value[0]
            write_parts(value, recipe, directory, target, MAX_TREE)
        else:
            raise ValueError(f"Unexpected recipe entry {kind!r}.")
        if size > MAX_TREE:
            raise ValueError("Compact runtime exceeds the expanded size limit.")
        os.chown(target, uid, gid, follow_symlinks=False)
        if kind != "link":
            target.chmod(mode)


def generate_indexes(root, workspace, version):
    modules = root / STAGE / "modules"
    basedir = workspace / "depmod"
    (basedir / "lib").mkdir(parents=True)
    (basedir / "lib/modules").symlink_to(modules)
    subprocess.run(["depmod", "-b", str(basedir), version], check=True)

    locale_dir = root / GUI_ROOT / "usr/lib/locale"
    sources = root / GUI_ROOT / "usr/share/i18n"
    locale_dir.mkdir(parents=True, exist_ok=True)
    charmap = workspace / "UTF-8"
    with gzip.open(sources / "charmaps/UTF-8.gz", "rb") as compressed, charmap.open("wb") as plain:
        shutil.copyfileobj(compressed, plain, MIB)
    subprocess.run(["localedef", "--no-archive", "-i", str(sources / "locales/C"),
                    "-f", str(charmap), str(locale_dir / "C.utf8")],
                   env={**os.environ, "I18NPATH": str(sources)}, check=True)
    shutil.rmtree(sources)


def padded(stream, size):
    stream.write(bytes(-size % 4))


def cpio_header(stream, name, inode, mode=0, uid=0, gid=0, size=0):
    path = os.fsencode(name) + b"\x00"
    fields = (inode, mode, uid, gid, 1, 0, size, 0, 0, 0, 0, len(path), 0)
    header = ("070701" + "".join(f"{value:08x}" for value in fields)).encode("ascii")
    stream.write(header + path)
    padded(stream, len(header) + len(path))


def append_initramfs(base, root):
    with base.open("ab") as target, gzip.GzipFile(fileobj=target, mode="wb", mtime=0, compresslevel=1) as stream:
        for inode, path in enumerate(sorted(root.rglob("*")), 1):
            metadata = path.lstat()
            mode = metadata.st_mode
            size = metadata.st_size if not stat.S_ISDIR(mode) else 0
            cpio_header(stream, path.relative_to(root), inode, mode, metadata.st_uid, metadata.st_gid, size)
            if stat.S_ISREG(mode):
                with path.open("rb") as source:
                    shutil.copyfileobj(source, stream, MIB)
            elif stat.S_ISLNK(mode):
                stream.write(os.fsencode(os.readlink(path)))
            padded(stream, size)
        cpio_header(stream, "TRAILER!!!", 0)


def stage_reference(root, package, target, workspace_uuid, prepare_console=False):
    destination = root / STAGE / "gui/reference"
    tools = destination / "tools"
    destination.mkdir(mode=0o700)
    tools.mkdir()
    for name in WORKER_TOOLS:
        shutil.copyfile(package / "tools" / name, tools / name)
    if prepare_console:
        for name in PREPARATION_TOOLS:
            shutil.copyfile(package / "tools" / name, tools / name)
    for path in WORKER_DATA + (PREPARATION_DATA if prepare_console else ()):
        (destination / path.parent).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(package / path, destination / path)
    shutil.copyfile(package / "VERSION", destination / "VERSION")
    shutil.copyfile(package / "tools/prepared-gate", tools / "prepared-gate.bin")
    gate = tools / "prepared-gate"
    gate.write_text(
        '#!/bin/sh\n'
        'runtime=/opt/gentoo-compact/root/usr/lib64\n'
        'exec "$runtime/ld-linux-x86-64.so.2" --library-path "$runtime" '
        '/opt/gentoo-compact/reference/tools/prepared-gate.bin "$@"\n', encoding="ascii",
    )
    gate.chmod(0o755)
    (tools / "prepared-gate.bin").chmod(0o755)
    (destination / "settings.json").write_text(json.dumps({"target": target, "workspace_uuid": workspace_uuid,
                                                             "prepare_console": prepare_console}),
                                                encoding="ascii")


def prepare(recipe_path, package, output, local_iso, reference=None, prepare_console=False):
    if recipe_path.stat().st_size > 4 * MIB:
        raise ValueError("Minimal recipe is too large.")
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    if (recipe["schema"] != 1 or not re.fullmatch(r"livegui-amd64-\d{8}T\d{6}Z\.iso", recipe["iso"])
            or not 0 < recipe["bytes"] <= 12 * 1024 * MIB
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", recipe["kernel_version"])):
        raise ValueError("Unsupported Minimal recipe.")
    if local_iso is None:
        local_iso = optical_source(recipe["bytes"])
        if local_iso is not None:
            print(f"Using the attached {recipe['iso']} in {local_iso}.", flush=True)
    elif source_size(local_iso) != recipe["bytes"]:
        raise ValueError("Local ISO size does not match the recipe.")
    if shutil.disk_usage(output.parent).free < MAX_DOWNLOAD + MAX_TREE + 192 * MIB:
        raise ValueError("At least 960 MiB of free space is required for Minimal runtime assembly.")
    with tempfile.TemporaryDirectory(prefix=".gentuix-runtime-", dir=output.parent) as work:
        workspace = Path(work)
        cache = workspace / "ranges"
        root = workspace / "cpio"
        cache.mkdir()
        root.mkdir()
        cache_ranges(recipe, cache, local_iso)
        kernel = workspace / "gentoo"
        initrd = workspace / "gentoo.igz"
        write_parts(recipe["kernel"], recipe, cache, kernel, 32 * MIB)
        write_parts(recipe["initrd"], recipe, cache, initrd, 192 * MIB)
        assemble_tree(recipe, cache, package, root)
        if reference:
            stage_reference(root, package, *reference, prepare_console=prepare_console)
        generate_indexes(root, workspace, recipe["kernel_version"])
        append_initramfs(initrd, root)
        if initrd.stat().st_size > 256 * MIB:
            raise ValueError("Assembled initramfs exceeds the boot limit.")
        checksums = "".join(f"{file_hash(path)}  {path.name}\n" for path in (kernel, initrd))
        (workspace / "SHA256SUMS").write_text(checksums, encoding="ascii")
        for name in ("gentoo", "gentoo.igz", "SHA256SUMS"):
            (workspace / name).rename(output / name)
    print("Verified and assembled the compact Gentoo graphics runtime.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("recipe", "package", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--iso", type=Path, help="use local ISO bytes instead of a Gentoo mirror")
    parser.add_argument("--reference", nargs=2, metavar=("TARGET", "WORKSPACE_UUID"))
    parser.add_argument("--prepare-console", action="store_true")
    args = parser.parse_args()
    if args.prepare_console and not args.reference:
        parser.error("--prepare-console requires --reference TARGET WORKSPACE_UUID.")
    try:
        prepare(args.recipe, args.package, args.output, args.iso, args.reference, args.prepare_console)
    except (OSError, ValueError, TypeError, KeyError, subprocess.CalledProcessError, lzma.LZMAError) as error:
        parser.exit(1, f"Gentuix Minimal: {error}\n")


if __name__ == "__main__":
    main()
