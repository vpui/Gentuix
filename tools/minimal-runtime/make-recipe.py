#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Index compact runtime inputs inside a locally verified Gentoo LiveGUI ISO."""

import argparse
from bisect import bisect_right
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import stat

from PySquashfsImage import SquashFsImage
from PySquashfsImage.macro import SQUASHFS_COMPRESSED_BLOCK, SQUASHFS_COMPRESSED_SIZE_BLOCK

from assemble import GUI_ROOT, MAX_DOWNLOAD, MAX_RANGE, STAGE, file_hash, sha256


HOOK = Path("usr/lib/dracut/hooks/pre-pivot/75-gentoo-compact.sh")
PROJECT_FILES = {
    HOOK: "tools/minimal-runtime/pre-pivot.sh",
    STAGE / "gui/start-gui.sh": "tools/minimal-runtime/start-gui.sh",
    STAGE / "start-local": "tools/minimal-runtime/start-local",
    GUI_ROOT / "etc/fonts/fonts.conf": "tools/minimal-runtime/fonts.conf",
    GUI_ROOT / "etc/X11/installer.conf": "tools/minimal-runtime/xorg.conf",
    GUI_ROOT / "usr/share/fonts/truetype/LiberationSans-Regular.ttf": "data/bootstrap/fonts/LiberationSans-Regular.ttf",
    GUI_ROOT / "usr/share/fonts/truetype/LiberationSans-Bold.ttf": "data/bootstrap/fonts/LiberationSans-Bold.ttf",
}
PROJECT_ROOT = GUI_ROOT / "opt/gentoo-installer"
GENERATED_TEXT = {GUI_ROOT / "etc" / name for name in ("passwd", "group", "nsswitch.conf", "hosts")}
MERGE_GAP = 64 * 1024


def joined_extents(extents):
    spans = []
    for offset, size in extents:
        if spans and spans[-1][0] + spans[-1][1] == offset:
            spans[-1][1] += size
        else:
            spans.append([offset, size])
    return spans


def iso_offset(spans, offset, length):
    for start, available in spans:
        if offset < available:
            if offset + length > available:
                break
            return start + offset
        offset -= available
    raise ValueError("An input block crosses a non-contiguous ISO extent.")


def resolve_file(image, path):
    for _ in range(24):
        parts = PurePosixPath(path).parts[1:]
        for index in range(len(parts)):
            parent = "/" + "/".join(parts[:index])
            node = image.select(posixpath.join(parent, parts[index]))
            if node is None:
                return None
            if node.is_symlink:
                path = posixpath.normpath(posixpath.join(parent, os.fsdecode(node.readlink()), *parts[index + 1:]))
                break
        else:
            return node if parts and node.is_file else None
    raise ValueError(f"Too many symlinks in the Gentoo image for {path}.")


def squashfs_parts(image, node, extents):
    # PySquashfsImage exposes inode block and fragment offsets for the local ISO indexer.
    inode = node._inode
    block_size = image._sblk.block_size
    if image._sblk.compression != 4:
        raise ValueError("The recipe indexer expects XZ-compressed SquashFS data.")

    def locate(start, stored, skip, count):
        size = SQUASHFS_COMPRESSED_SIZE_BLOCK(stored)
        encoding = "xz" if SQUASHFS_COMPRESSED_BLOCK(stored) else "raw"
        return [iso_offset(extents, start, size), size, skip, count, encoding]

    parts = []
    start = inode.start
    remaining = inode.data
    if inode.blocks:
        for stored in image._read_block_list(inode.block_start, inode.block_offset, inode.blocks):
            count = min(block_size, remaining)
            if stored:
                parts.append(locate(start, stored, 0, count))
                start += SQUASHFS_COMPRESSED_SIZE_BLOCK(stored)
            else:
                parts.append([-1, 0, 0, count, "zero"])
            remaining -= count
    if inode.frag_bytes:
        start, size = image._read_fragment(inode.fragment)
        parts.append(locate(start, size, inode.offset, inode.frag_bytes))
        remaining -= inode.frag_bytes
    if remaining:
        raise ValueError(f"The Gentoo image index is incomplete for {node.name}.")
    return parts


def base_material(source, name):
    record = source["files"][name]
    pieces = []
    for start, size in joined_extents(record["spans"]):
        for position in range(start, start + size, MAX_RANGE):
            length = min(start + size - position, MAX_RANGE)
            pieces.append([position, length, 0, length, "raw"])
    return [sum(part[1] for part in pieces), record["sha256"], pieces]


def file_material(image, path, recipe_path, extents, compiler_lib):
    if recipe_path.is_relative_to(GUI_ROOT):
        relative = recipe_path.relative_to(GUI_ROOT)
        candidates = ["/" + relative.as_posix()]
        if relative.parent == Path("usr/lib64"):
            candidates.append(f"{compiler_lib}/{relative.name}")
    elif recipe_path.is_relative_to(STAGE / "modules"):
        candidates = ["/usr/lib/" + recipe_path.relative_to(STAGE).as_posix()]
    else:
        raise ValueError(f"Unknown regular runtime file {recipe_path}.")
    digest = file_hash(path)
    for candidate in candidates:
        node = resolve_file(image, candidate)
        if node is not None and sha256(node.read_bytes()) == digest:
            return [path.stat().st_size, digest, squashfs_parts(image, node, extents)]
    raise ValueError(f"Could not trace {recipe_path} to the verified Gentoo ISO.")


def index_tree(tree, image, extents, compiler_lib):
    entries = []
    for path in sorted(tree.rglob("*")):
        relative = path.relative_to(tree)
        metadata = path.lstat()
        mode = metadata.st_mode
        if stat.S_ISDIR(mode):
            kind, material = "dir", None
        elif stat.S_ISLNK(mode):
            kind, material = "link", os.readlink(path)
        elif relative in PROJECT_FILES:
            kind, material = "package", PROJECT_FILES[relative]
        elif relative.is_relative_to(PROJECT_ROOT):
            kind, material = "package", relative.relative_to(PROJECT_ROOT).as_posix()
        elif relative in GENERATED_TEXT:
            kind, material = "text", path.read_text(encoding="utf-8")
        elif stat.S_ISREG(mode):
            kind, material = "gentoo", file_material(image, path, relative, extents, compiler_lib)
        else:
            raise ValueError(f"Unsupported runtime file {relative}.")
        entries.append([relative.as_posix(), stat.S_IMODE(mode), metadata.st_uid, metadata.st_gid, kind, material])
    return entries


def index_ranges(iso, materials):
    demands = sorted({(offset, offset + size) for _, _, pieces in materials
                      for offset, size, _, _, _ in pieces if offset >= 0})
    ranges = []
    for start, end in demands:
        if ranges and start <= ranges[-1][1] + MERGE_GAP and end - ranges[-1][0] <= MAX_RANGE:
            ranges[-1][1] = max(ranges[-1][1], end)
        elif ranges and start < ranges[-1][1]:
            raise ValueError("The derived Gentoo ISO ranges overlap.")
        else:
            ranges.append([start, end])
    if sum(end - start for start, end in ranges) > MAX_DOWNLOAD:
        raise ValueError("The indexed Gentoo material exceeds the download limit.")

    starts = [start for start, _ in ranges]
    for _, _, parts in materials:
        for index, (start, size, skip, count, encoding) in enumerate(parts):
            if start < 0:
                parts[index] = [-1, 0, 0, 0, count, encoding]
            else:
                selected = bisect_right(starts, start) - 1
                parts[index] = [selected, start - starts[selected], size, skip, count, encoding]

    result = []
    with iso.open("rb") as stream:
        for start, end in ranges:
            stream.seek(start)
            data = stream.read(end - start)
            if len(data) != end - start:
                raise ValueError("The verified Gentoo ISO is incomplete.")
            result.append([start, len(data), sha256(data)])
    return result


def build(iso, files, tree, output, kernel_version, compiler_lib):
    source = json.loads((files / "source.json").read_text(encoding="ascii"))
    if source["bytes"] != iso.stat().st_size or source["iso"] != iso.name:
        raise ValueError("Use the same Gentoo ISO used by the signed extraction step.")
    kernel = base_material(source, "gentoo")
    initrd = base_material(source, "gentoo.igz")
    with SquashFsImage.from_file(files / "image.squashfs") as image:
        extents = joined_extents(source["files"]["image.squashfs"]["spans"])
        entries = index_tree(tree, image, extents, compiler_lib)
    materials = [kernel, initrd, *(entry[-1] for entry in entries if entry[-2] == "gentoo")]
    ranges = index_ranges(iso, materials)
    recipe = {"schema": 1, "iso": iso.name, "bytes": source["bytes"], "kernel_version": kernel_version,
              "kernel": kernel, "initrd": initrd, "entries": entries, "ranges": ranges}
    output.mkdir(parents=True, exist_ok=True)
    (output / "runtime.json").write_text(json.dumps(recipe, separators=(",", ":")) + "\n", encoding="ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("iso", "files", "tree", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("kernel_version")
    parser.add_argument("compiler_lib")
    args = parser.parse_args()
    try:
        build(args.iso, args.files, args.tree, args.output, args.kernel_version, args.compiler_lib)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"Gentuix recipe: {error}\n")


if __name__ == "__main__":
    main()
