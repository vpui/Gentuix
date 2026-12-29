#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve every online profile in the pinned stage3, without installing a package.

The default mode compares today's binhost with data/reviewed-packages.json. The --write
mode replaces that file with the versions selected both from source and with today's
binhost. Run both in a root shell of a disposable machine.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from runpy import run_path
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from reference_hardware import HARDWARE_PROFILES
from reference_profiles import ONLINE_DESKTOPS
from reference_sources import OPENRC_STAGE, SYSTEMD_STAGE, acquire, repository_pin
from reference_storage import Refusal

REVIEW = Path(__file__).resolve().parents[1] / "data/reviewed-packages.json"
ROW = re.compile(r"^\[(binary|ebuild)\s+[^]]+\]\s+(\S+)::gentoo\s", re.MULTILINE)


class Resolved(Exception):
    """The plan is complete. Stop before Portage fetches a package."""


def official_lines(text):
    """Drop the lines of the Hyprland recipe that need its separate repository."""
    return "".join(line for line in text.splitlines(keepends=True) if "::hyproverlay" not in line)


def cases():
    yield "none", None, "openrc"
    for desktop in ("none", *ONLINE_DESKTOPS):
        yield desktop, None, "systemd"
        for hardware in HARDWARE_PROFILES:
            if desktop != "none" or hardware == "open":
                yield desktop, hardware, "systemd"
    for hardware in (None, "open"):
        yield "hyprland", hardware, "systemd"


def unpack(work, sources, destination):
    destination.mkdir()
    destination.chmod(0o755)
    work.unpack(sources.stage3, destination)
    repository = destination / "var/db/repos/gentoo"
    repository.mkdir(parents=True, exist_ok=True)
    for directory in (repository.parent, repository):
        directory.chmod(0o755)
    work.unpack(sources.repo_archive, repository)


def resolve(module, workspace, run_dir, case, bases, from_source):
    desktop, hardware, init = case
    work = module["Work"](run_dir)
    key = repository_pin().revision, init
    if key not in bases:
        sources = acquire(workspace, lambda stage: None, desktop,
                          stage_pin=OPENRC_STAGE if init == "openrc" else SYSTEMD_STAGE)
        base = run_dir / f"base-{len(bases)}"
        unpack(work, sources, base)
        bases[key] = sources, base
    sources, base = bases[key]
    upper, scratch = work.run_dir / "upper", work.run_dir / "scratch"
    upper.mkdir()
    upper.chmod(0o755)
    scratch.mkdir()
    subprocess.run(("mount", "-t", "overlay", "overlay", "-o",
                    f"lowerdir={base},upperdir={upper},workdir={scratch}", work.root), check=True)
    chroot, plans = work.chroot, []

    def limited(command, *args, **options):
        if command == "getuto" and from_source:
            return None
        if command == "emerge" and "--pretend" not in args:
            raise Refusal("The survey never installs or fetches packages.")
        if from_source:
            args = tuple("--usepkg=n" if arg == "--usepkg=y" else arg for arg in args if arg != "--getbinpkg=y")
        return chroot(command, *args, **options)

    def captured(output, *_):
        plans.append(output)
        raise Resolved

    work.chroot = limited
    prepare = module["prepare_packages"]
    try:
        if desktop == "hyprland":
            return resolve_hyprland(module, work, hardware)
        module["configure_portage"](work, desktop, init=init, hardware=hardware)
        with patch.dict(prepare.__globals__, resolution_transactions=captured):
            prepare(work, sources.kernel_artifact, {}, desktop, init=init, hardware=hardware,
                    report=lambda stage: None)
    except Resolved:
        return plans[0]
    except Refusal:
        # The working directory is temporary. Keep Portage's explanation in the output.
        print("\n".join(work.log.read_text(encoding="utf-8", errors="replace").splitlines()[-60:]), flush=True)
        raise
    finally:
        subprocess.run(("umount", work.root), check=True)
        # Only the Plasma tree lacks generated metadata. Keep what Portage computed for its next profile.
        metadata = upper / "var/cache/edb/dep"
        if metadata.is_dir():
            shutil.copytree(metadata, base / "var/cache/edb/dep", dirs_exist_ok=True)
            subprocess.run(("chown", "-R", "--reference", metadata, base / "var/cache/edb/dep"), check=True)
        shutil.rmtree(work.run_dir)
    raise Refusal("Portage did not return a plan.")


def resolve_hyprland(module, work, hardware):
    """Resolve the official packages of the Hyprland recipe. Its overlay is audited separately."""
    recipe = run_path(str(Path(__file__).with_name("prepare-hyprland.py")))
    usefile, etc = module["usefile"], work.root / "etc/portage"
    use, packages = recipe["package_policy"](hardware)
    module["configure_portage"](work, "none", hardware=hardware)
    name = "gentoo-installer-hyprland"
    usefile(etc / "package.use" / name, official_lines(use))
    usefile(etc / "package.accept_keywords" / name,
            official_lines("".join(f"{atom} ~amd64\n" for atom in recipe["KEYWORDS"])))
    usefile(etc / "sets" / name, official_lines(packages))
    if hardware is None:
        with (etc / "make.conf").open("a", encoding="ascii") as conf:
            conf.write('\nVIDEO_CARDS="vmware"\n')
    with work.runtime(), recipe["temporary_dns"](work.root, module):
        work.chroot("getuto")
        output = work.chroot(*recipe["PORTAGE_OPTIONS"], "--getbinpkg=y", "--pretend",
                             *module["REFERENCE_PACKAGES"],
                             *(HARDWARE_PROFILES[hardware].packages if hardware else ()), f"@{name}", capture=True)
    recipe["transactions"](output)
    return output


def selections(output):
    """Return exact versions. Binary rows end with a build number that is not part of the version."""
    return {re.sub(r"-[0-9]+(?=:|$)", "", row[2], count=1) if row[1] == "binary" else row[2]
            for row in ROW.finditer(output)}


def reviewed(plans):
    """Store the shared packages once and list only the additions of each hardware profile."""
    result = {}
    for (desktop, hardware, _), output in plans.items():
        if desktop == "hyprland":
            continue
        record = result.setdefault(desktop, {"revision": repository_pin().revision,
                                             "packages": set(), "hardware": {}})
        packages = selections(output)
        if hardware is None:
            record["packages"] |= packages
        else:
            record["hardware"][hardware] = packages
    for record in result.values():
        record["hardware"] = {name: sorted(packages - record["packages"])
                              for name, packages in record["hardware"].items()}
        record["packages"] = sorted(record["packages"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path, help="private directory for sources and temporary systems")
    parser.add_argument("--write", action="store_true", help="replace data/reviewed-packages.json")
    parser.add_argument("--desktop", choices=("none", *ONLINE_DESKTOPS, "hyprland"), help="check a single desktop")
    args = parser.parse_args()
    if args.write and args.desktop:
        parser.error("--write needs every desktop")
    os.umask(0o077)
    module = run_path(str(Path(__file__).with_name("prepare-reference.py")))
    if os.geteuid() != 0:
        parser.error("use a root shell on a disposable machine")
    module["isolate_mounts"]()
    workspace = args.workspace.resolve(strict=True)
    run_dir = Path(tempfile.mkdtemp(dir=workspace, prefix="survey-"))
    plans, bases, refused = {}, {}, 0
    try:
        for case in cases():
            desktop, hardware, init = case
            if args.desktop not in (None, desktop):
                continue
            name = f"{desktop}, {hardware or 'virtual machine'}, {init}"
            try:
                output = resolve(module, workspace, run_dir, case, bases, False)
                plans[case] = output
                methods = [row[1] for row in ROW.finditer(output)]
                if desktop == "hyprland":
                    pass
                elif args.write:
                    # An alternative dependency can differ between the two plans. Review both.
                    plans[case] += resolve(module, workspace, run_dir, case, bases, True)
                else:
                    module["resolution_transactions"](output, desktop, hardware)
                print(f"OK {name}: {methods.count('binary')} binary, {methods.count('ebuild')} source", flush=True)
            except (Refusal, ValueError) as error:
                refused += 1
                print(f"REFUSED {name}: {error}", flush=True)
    finally:
        shutil.rmtree(run_dir)
    if args.write and not refused:
        REVIEW.write_text(json.dumps(reviewed(plans), indent=1) + "\n", encoding="ascii")
        REVIEW.chmod(0o644)
    return bool(refused)


if __name__ == "__main__":
    sys.exit(main())
