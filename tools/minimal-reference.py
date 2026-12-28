#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Connect the compact Minimal wizard to the existing reference installer."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from reference_storage import SAFE_ENV, Refusal, check_fixture, mounts, protect_live, run, stable_device
from reference_wizard import protected_path


UUID_PATTERN = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
WORKSPACE_LABEL = "GENTUIX_WORK"
WORKER_TOOLS = ("gpgv", "sfdisk", "mkfs.ext4", "mkfs.vfat", "zstd", "tar", "blockdev",
                "chroot", "mount", "umount")
SOURCE_IMAGE = "gentuix-source.iso"
WIZARD_UID = "1000"


def workspace_tag(device, tag):
    return run("blkid", "-p", "-s", tag, "-o", "value", "--", str(device), capture=True).stdout.strip()


def workspace_volumes():
    devices = json.loads(run("lsblk", "--json", "--list", "--output", "PATH,TYPE,LABEL,UUID",
                             capture=True).stdout)
    volumes = [entry for entry in devices["blockdevices"] if entry["type"] in {"disk", "part"}]
    if any("uuid" not in entry for entry in volumes):
        raise Refusal("The workspace UUID inventory is incomplete.")
    return volumes


def labeled_workspace(volumes):
    labeled = [Path(entry["path"]) for entry in volumes if entry["label"] == WORKSPACE_LABEL]
    if len(labeled) != 1 or workspace_tag(labeled[0], "LABEL") != WORKSPACE_LABEL:
        raise Refusal(f"Attach exactly one ext4 workspace labeled {WORKSPACE_LABEL}, or specify its UUID.")
    return labeled[0]


def reference_disks(target_id, workspace_uuid):
    target = stable_device(Path(target_id))
    if workspace_uuid != "auto" and not UUID_PATTERN.fullmatch(workspace_uuid):
        raise Refusal("Specify the ext4 workspace by its filesystem UUID or use auto.")
    volumes = workspace_volumes()
    if workspace_uuid == "auto":
        workspace = labeled_workspace(volumes)
    else:
        workspace_alias = Path("/dev/disk/by-uuid") / workspace_uuid
        if not workspace_alias.is_symlink():
            raise Refusal("The dedicated workspace UUID is unavailable.")
        workspace = workspace_alias.resolve(strict=True)
    parent = run("lsblk", "-dnro", "PKNAME", "--", str(workspace), capture=True).stdout.strip()
    workspace_disk = Path("/dev") / parent if parent else workspace
    if target == workspace_disk:
        raise Refusal("The installation target and workspace must be separate virtual disks.")

    devices = json.loads(run("lsblk", "--json", "--nodeps", "--output", "PATH,TYPE,MODEL", capture=True).stdout)
    disks = {Path(entry["path"]) for entry in devices["blockdevices"]
             if entry["type"] == "disk" and (entry["model"] or "").strip() == "VBOX HARDDISK"}
    unexpected = [entry for entry in devices["blockdevices"] if entry["type"] not in ("loop", "rom")
                  and Path(entry["path"]) not in disks]
    if disks != {target, workspace_disk} or unexpected:
        raise Refusal("Attach only the two designated VirtualBox disks and optical media.")

    actual_uuid = workspace_tag(workspace, "UUID")
    if (workspace_tag(workspace, "TYPE") != "ext4" or not UUID_PATTERN.fullmatch(actual_uuid)
            or workspace_uuid not in {"auto", actual_uuid}):
        raise Refusal("The workspace filesystem or UUID differs from the requested ext4 volume.")
    # A cloned filesystem can share its UUID while only one device gets the udev link.
    matches = [Path(entry["path"]) for entry in volumes if entry["uuid"] == actual_uuid]
    if matches != [workspace]:
        raise Refusal("The workspace UUID must identify exactly one disk or partition. Check for cloned volumes.")
    alias = Path("/dev/disk/by-uuid") / actual_uuid
    if not alias.is_symlink() or alias.resolve(strict=True) != workspace:
        raise Refusal("The workspace UUID link does not match the selected device.")
    return workspace, actual_uuid


def preflight(target, workspace_uuid, prepare_console=False):
    if os.geteuid() != 0:
        raise Refusal("Run the Minimal reference launch from the guest administrator console.")
    if Path("/sys/class/dmi/id/product_name").read_text().strip() != "VirtualBox":
        raise Refusal("The Minimal reference launch requires VirtualBox.")
    if not Path("/sys/firmware/efi").is_dir():
        raise Refusal("The Minimal graphical launch requires UEFI.")
    check_fixture()
    protect_live(mounts())
    tools = WORKER_TOOLS + (("curl", "git", "gzip", "unshare", "du") if prepare_console else ())
    missing = [tool for tool in tools if shutil.which(tool, path=SAFE_ENV["PATH"]) is None]
    if missing:
        raise Refusal("The Minimal live system is missing required tools: " + ", ".join(missing))
    return reference_disks(target, workspace_uuid)


@contextmanager
def private_mount(source, options, prefix):
    directory = Path(tempfile.mkdtemp(prefix=prefix, dir="/run"))
    try:
        run("mount", "-o", options, "--", str(source), str(directory))
    except BaseException:
        directory.rmdir()
        raise
    try:
        yield directory
    finally:
        run("umount", "--", str(directory))
        directory.rmdir()


def check_runtime_filesystems():
    # Prove the running kernel can mount a real FAT32 volume before accepting any plan.
    # This sparse test image is confined to live RAM and never uses an installation disk.
    with tempfile.TemporaryDirectory(prefix="gentuix-efi-probe-", dir="/run") as directory:
        image = Path(directory) / "esp.img"
        with image.open("xb") as output:
            output.truncate(64 * 1024**2)
        try:
            run("mkfs.vfat", "-F", "32", "--", str(image), capture=True)
            with private_mount(image, "loop,ro,nosuid,nodev,noexec", "gentuix-efi-mount-"):
                pass
        except subprocess.CalledProcessError as error:
            raise Refusal("The compact kernel cannot mount the FAT32 EFI filesystem; no write was attempted.") from error


@contextmanager
def show_workspace_use(workspace, view):
    # Give the wizard the backing device in mountinfo without exposing material files.
    anchor = Path(tempfile.mkdtemp(prefix=".gui-mount-", dir=workspace))
    try:
        run("mount", "--bind", "--", str(anchor), str(view))
        try:
            run("mount", "-o", "remount,bind,ro,nosuid,nodev,noexec", "--", str(view))
            yield
        finally:
            run("umount", "--", str(view))
    finally:
        anchor.rmdir()


def launch_reference():
    tools = Path(__file__).resolve().parent
    settings = tools.parent / "settings.json"
    protected_path(settings)
    configuration = json.loads(settings.read_text(encoding="ascii"))
    target = configuration["target"]
    prepare_console = configuration.get("prepare_console", False)
    if type(prepare_console) is not bool:
        raise Refusal("The requested reference preparation mode is invalid.")
    workspace, workspace_uuid = preflight(target, configuration["workspace_uuid"], prepare_console)
    check_runtime_filesystems()
    print("The compact kernel mounted the FAT32 EFI probe successfully.", flush=True)
    options = "rw,nosuid,nodev,exec" if prepare_console else "rw,nosuid,nodev,noexec"
    if reference_disks(target, workspace_uuid) != (workspace, workspace_uuid):
        raise Refusal("The workspace device changed during the runtime filesystem check.")
    with private_mount(workspace, options, "gentuix-workspace-") as work:
        protected_path(work)
        view = tools.parent.parent / "root/run/gentuix-workspace"
        protected_path(view)
        worker = (sys.executable, "-EsB", str(tools / "install-reference.py"), "serve",
                  "--workspace", str(work), "--target", target, "--wizard-uid", WIZARD_UID)
        if prepare_console:
            with show_workspace_use(work, view):
                run(*worker, "--prepare-console")
            return
        source = work / SOURCE_IMAGE
        if source.is_symlink() or not source.is_file():
            raise Refusal(f"The workspace is missing the local {SOURCE_IMAGE} materials ISO.")
        protected_path(source)
        with (show_workspace_use(work, view),
              private_mount(source, "loop,ro,nosuid,nodev,noexec", "gentuix-stage3-") as media):
            run(*worker, "--media", str(media), "--material", "prepared-hyprland.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    check = commands.add_parser("check")
    check.add_argument("target")
    check.add_argument("workspace_uuid")
    check.add_argument("--prepare-console", action="store_true")
    check.add_argument("--print-workspace-uuid", action="store_true")
    commands.add_parser("serve")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.action == "check":
            _, workspace_uuid = preflight(args.target, args.workspace_uuid, args.prepare_console)
            if args.print_workspace_uuid:
                print(workspace_uuid)
        else:
            launch_reference()
    except (Refusal, KeyError, ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Gentuix Minimal installer: {error}\n")


if __name__ == "__main__":
    main()
