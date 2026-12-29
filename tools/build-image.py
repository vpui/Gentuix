#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Install a complete system with drivers for a real computer on an empty disk of a virtual machine.

The disk can then be copied to a USB drive that starts on a computer with Intel or AMD graphics.
"""

import argparse
import getpass
import os
import sys
from contextlib import ExitStack
from pathlib import Path
from runpy import run_path

from reference_boot import live_firmware
from reference_profiles import ONLINE_DESKTOPS, online_material
from reference_storage import Refusal, check_fixture, lock, reference_vm, run, stable_device
from reference_wizard import protected_path


HARDWARE = "open"


def script(name):
    path = Path(__file__).resolve().with_name(name)
    protected_path(path)
    return run_path(str(path))


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True, help="mounted ext4 workspace")
    parser.add_argument("--target", type=Path, required=True, help="empty disk, as /dev/disk/by-id/…")
    parser.add_argument("--desktop", choices=("hyprland", *ONLINE_DESKTOPS), default="hyprland")
    parser.add_argument("--hostname", default="gentuix")
    parser.add_argument("--account", default="gentoo")
    parser.add_argument("--system-language", default="pl_PL.UTF-8")
    parser.add_argument("--timezone", default="Europe/Warsaw")
    parser.add_argument("--console-keymap", default="pl")
    parser.add_argument("--graphical-keymaps", default="pl")
    parser.add_argument("--password-stdin", action="store_true", help="read the account password from standard input")
    return parser.parse_args(argv)


def check_machine(args):
    if not reference_vm():
        raise Refusal("Obraz można zbudować tylko w maszynie wirtualnej VirtualBox albo QEMU.")
    if live_firmware() != "uefi":
        raise Refusal("Włącz UEFI w ustawieniach maszyny wirtualnej.")
    check_fixture()
    # An empty disk needs no approval to be erased.
    if run("wipefs", "--noheadings", "--", str(stable_device(args.target)), capture=True).stdout.strip():
        raise Refusal("Dysk docelowy nie jest pusty. Podłącz nowy dysk wirtualny.")


def build(args, password):
    worker = script("install-reference.py")
    material_name = online_material(args.desktop, "systemd", HARDWARE)
    selected = argparse.Namespace(**vars(args), material=material_name, prepare_console=True, init="systemd",
                                  desktop_profile=args.desktop, firmware="uefi", disk_encryption="none",
                                  secure_boot="disabled")
    worker["check_choices"](vars(selected), HARDWARE)
    workspace = args.workspace
    with ExitStack() as stack:
        lock(workspace / ".gentoo-installer-reference.lock", stack)
        disk = worker["initial_target"](selected, workspace)
        worker["check_floor"](disk)
        worker["require_inactive_target"](workspace, disk)
        if not (workspace / material_name).exists():
            script("prepare-reference.py")["prepare_official"](
                workspace, lambda stage: print("Etap:", stage, flush=True), desktop=args.desktop, hardware=HARDWARE)
        material, archive = worker["resolve_material"](selected, workspace, stack)
        plan, payload, digest = worker["checked_plan"](workspace, selected, material, disk)
        worker["lock_plan"](stack, workspace, disk, digest)
        worker["seal_file"](workspace / f"image-plan-{digest}.json", payload)
        worker["apply_plan"](selected, workspace, material, plan, payload, archive, digest, password,
                             lambda *_, **__: None)


def main():
    args = arguments()
    if os.geteuid():
        raise Refusal("Uruchom program z konsoli administratora maszyny wirtualnej.")
    os.umask(0o077)
    check_machine(args)
    worker = script("install-reference.py")
    worker["valid_preferences"](vars(args))
    args.workspace = worker["usable_workspace"](args.workspace)
    password = sys.stdin.readline().rstrip("\n") if args.password_stdin else getpass.getpass(f"Hasło dla {args.account}: ")
    worker["valid_password"](password)
    if not args.password_stdin and password != getpass.getpass("Powtórz hasło: "):
        raise Refusal("Hasła się różnią.")
    build(args, password)
    print("Obraz jest gotowy. Wyłącz maszynę i skopiuj jej dysk docelowy.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        sys.exit(f"Gentoo Installer: {error}")
