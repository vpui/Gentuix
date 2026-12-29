#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Prepare Hyprland for Intel and AMD graphics, install it on a loop device and add a boot report.

This runs as root on a disposable build machine. It uses the real preparer, C gate and installer.
Only the checks of the live medium and of the disk's hardware identity are replaced.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from runpy import run_path
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import reference_storage as storage
from reference_profiles import online_material

MATERIAL = online_material("hyprland", "systemd", "open")
ACCOUNT = "tester"
# QEMU has no Intel graphics. Only this test disk gets the software renderer of the reference VM.
SOFTWARE_RENDERER = "export LIBGL_ALWAYS_SOFTWARE=true\nexport AQ_NO_ATOMIC=1\n"
REPORT = f"""#!/bin/sh
exec > /dev/ttyS0 2>&1
sleep 60
session() {{ systemd-run --quiet --user --machine={ACCOUNT}@.host "$@"; }}
echo REPORT-START
uname -r
session --collect /usr/bin/foot
session --wait --collect --pipe /bin/sh /usr/local/bin/hyprland-live-probe
echo "hardware keys: $(session --wait --collect --pipe /usr/bin/hyprctl binds | grep -c XF86)"
echo "layers: $(session --wait --collect --pipe /usr/bin/hyprctl layers | grep -o 'namespace: [a-z]*' | sort -u | tr '\\n' ' ')"
echo "windows: $(session --wait --collect --pipe /usr/bin/hyprctl clients | grep -o 'initialClass: .*' | tr '\\n' ' ')"
echo "failed units: $({{ systemctl --failed --no-legend; systemctl --user --machine={ACCOUNT}@.host --failed --no-legend; }} | wc -l)"
echo "system: $(systemctl is-system-running)"
systemctl --failed --no-legend
systemctl --user --machine={ACCOUNT}@.host --failed --no-legend
journalctl -b -p err --no-pager | tail -40
echo REPORT-END
"""


def prepare(workspace):
    module = run_path(str(TOOLS / "prepare-reference.py"))
    official = module["prepare_official"]
    resources = {"workspace_min_bytes": module["WORKSPACE_MIN"], "ram_min_bytes": module["RAM_MIN"]}
    with patch.dict(official.__globals__, workspace_info=lambda _: resources):
        official(workspace, lambda stage: print("STAGE", stage, flush=True), desktop="hyprland", hardware="open")


def install(workspace, device):
    worker = run_path(str(TOOLS / "install-reference.py"))
    shared = worker["apply_plan"].__globals__
    storage.authorize_physical_machine()

    def identity(path, _workspace, *, exclusive=False):
        fd = os.open(path, (os.O_RDWR | os.O_EXCL if exclusive else os.O_RDONLY) | os.O_CLOEXEC)
        number = storage.device_number(os.fstat(fd))
        directory = storage.sys_block(number)
        size = int(storage.read(directory / "size")) * 512
        return {"stable_id": "serial:disposable-loop", "topology": str(directory), "device_number": number,
                "size_bytes": size, "layout_sha256": storage.layout_hash(fd, directory, size)}, fd

    material = json.loads((workspace / MATERIAL).read_text(encoding="ascii"))
    args = argparse.Namespace(
        target=device, hostname="gentuix-intel", account=ACCOUNT, system_language="pl_PL.UTF-8",
        timezone="Europe/Warsaw", console_keymap="pl", graphical_keymaps="pl,us", init="systemd", firmware="uefi",
        disk_encryption="none", secure_boot="disabled")
    password = os.urandom(12).hex()
    with patch.dict(shared, identity=identity, live_firmware=lambda: "uefi"), \
            (workspace / material["system_tree"]["path"]).open("rb") as archive:
        worker["checked_boot"](archive, material["boot"], material["dependency_resolution"], "hyprland", hardware="open")
        disk = worker["initial_target"](args, workspace)
        plan, payload, digest = worker["checked_plan"](workspace, args, material, disk)
        print("The C gate accepted the plan.", flush=True)
        worker["apply_plan"](args, workspace, material, plan, payload, archive, digest, password,
                             lambda *_, **__: None)


def add_report(root):
    def write(path, text, mode=0o644):
        path = root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="ascii")
        path.chmod(mode)

    write("etc/sddm.conf.d/99-test.conf", f"[Autologin]\nUser={ACCOUNT}\nSession=hyprland-uwsm\n")
    write(f"home/{ACCOUNT}/.config/uwsm/env-hyprland.d/90-test", SOFTWARE_RENDERER)
    write("usr/local/bin/hyprland-live-probe", (TOOLS / "hyprland-live-probe.sh").read_text(encoding="ascii"), 0o755)
    write("usr/local/bin/test-report", REPORT, 0o755)
    write("etc/systemd/system/test-report.service",
          "[Unit]\nAfter=graphical.target\n[Service]\nExecStart=/usr/local/bin/test-report\n")
    wants = root / "etc/systemd/system/graphical.target.wants"
    wants.mkdir(parents=True, exist_ok=True)
    (wants / "test-report.service").symlink_to("../test-report.service")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "install", "report"))
    parser.add_argument("path", type=Path, help="workspace, or the mounted target for report")
    parser.add_argument("device", type=Path, nargs="?")
    args = parser.parse_args()
    if os.geteuid():
        parser.error("use a root shell on a disposable machine")
    if args.action == "report":
        os.umask(0o022)
        add_report(args.path)
        return
    os.umask(0o077)
    workspace = args.path.resolve(strict=True)
    if args.action == "prepare":
        prepare(workspace)
    else:
        install(workspace, args.device)


if __name__ == "__main__":
    try:
        main()
    except (storage.Refusal, subprocess.CalledProcessError) as error:
        sys.exit(f"Hyprland qualification stopped: {error}")
