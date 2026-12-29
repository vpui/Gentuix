#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose the disks of a computer started from Gentoo LiveGUI and start the installation worker for the wizard."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from reference_storage import (GIB, Refusal, authorize_physical_machine, check_fixture, mounts, protect_live, run,
                               stable_device, windows_partitions)
from reference_wizard import SOCKET_PATH, protected_path


LABEL = "GENTUIX_WORK"
WORKSPACE = Path("/mnt/gi-work")
LOG = Path("/var/log/gentuix-worker.log")
MINIMUM_TARGET, MINIMUM_WORKSPACE = 20 * GIB, 40 * GIB
COLUMNS = "NAME,PATH,TYPE,SIZE,MODEL,TRAN,RO,RM,FSTYPE,LABEL,PARTTYPE,MOUNTPOINTS,MAJ:MIN"


def inventory():
    return json.loads(run("lsblk", "--json", "--bytes", "--tree", "--output", COLUMNS, capture=True).stdout)["blockdevices"]


def members(disk):
    result = [disk]
    for child in disk.get("children", ()):
        result += members(child)
    return result


def problem(disk, protected, *, removable=False):
    """Return why a disk cannot be written, or None."""
    parts = members(disk)
    if any(part["maj:min"] in protected for part in parts):
        return "działa z niego system live albo jest zamontowany"
    if any(point for part in parts for point in part["mountpoints"]):
        return "jest używany"
    if disk["ro"]:
        return "tylko do odczytu"
    if disk["rm"] and not removable:
        return "nośnik wymienny, np. pendrive"
    return None


def describe(disk):
    contents = [part["label"] or part["fstype"] for part in members(disk) if part["fstype"]]
    text = f"{(disk['model'] or 'Dysk bez nazwy').strip()} · {disk['size'] / 1000**3:.0f} GB · {disk['path']}"
    if disk["tran"]:
        text += f" · {disk['tran']}"
    if disk["rm"]:
        text += " · nośnik wymienny"
    if windows_partitions(members(disk)):
        return text + " · ZAWIERA WINDOWS"
    return text + (" · zawartość: " + ", ".join(contents) if contents else " · pusty")


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        raise Refusal("Przerwano. Niczego nie zmieniono.") from None


def choose(title, disks, protected, minimum, *, removable=False):
    print(f"\n{title}")
    allowed = {}
    for disk in disks:
        reason = problem(disk, protected, removable=removable)
        if reason is None and disk["size"] < minimum:
            reason = f"za mały, potrzeba {minimum // GIB} GiB"
        if reason:
            print(f"  -  {describe(disk)} · niedostępny: {reason}")
        else:
            allowed[str(len(allowed) + 1)] = disk
            print(f"  {len(allowed)}  {describe(disk)}")
    if not allowed:
        raise Refusal("Nie ma odpowiedniego dysku. Podłącz go i uruchom program ponownie.")
    answer = ask("Numer dysku, albo Enter, aby przerwać: ")
    if answer not in allowed:
        raise Refusal("Przerwano. Niczego nie zmieniono.")
    return allowed[answer]


def confirm(disk, consequence, phrase):
    print(f"\n{describe(disk)}\n{consequence}")
    if ask(f"Aby się zgodzić, wpisz: {phrase}\n> ") != phrase:
        raise Refusal("Brak zgody. Niczego nie zmieniono.")


def stable_alias(path):
    for alias in sorted(Path("/dev/disk/by-id").iterdir()):
        try:
            if stable_device(alias) == Path(path):
                return alias
        except Refusal:
            continue
    raise Refusal(f"Dysk {path} nie ma numeru seryjnego ani WWN. Wybierz inny.")


def workspace_device(disks, protected):
    found = [part for disk in disks for part in members(disk) if part["label"] == LABEL and part["fstype"] == "ext4"]
    if len(found) > 1:
        raise Refusal(f"Podłączono kilka dysków roboczych {LABEL}. Zostaw jeden.")
    if found:
        print(f"\nDysk roboczy: {found[0]['path']}")
        return found[0]["path"]
    disk = choose("Wybierz dysk roboczy. Instalator zbuduje na nim system. To musi być inny dysk niż docelowy.",
                  disks, protected, MINIMUM_WORKSPACE)
    confirm(disk, "Przygotowanie dysku roboczego usunie WSZYSTKIE dane z tego dysku.",
            "USUN WINDOWS" if windows_partitions(members(disk)) else "WYMAZ " + disk["name"])
    run("wipefs", "--all", "--quiet", "--", *(part["path"] for part in reversed(members(disk))))
    run("mkfs.ext4", "-q", "-F", "-L", LABEL, "--", disk["path"])
    run("udevadm", "settle", "--timeout=20")
    return disk["path"]


def installed_copy(package):
    """The worker accepts only code that the session user cannot change."""
    try:
        protected_path(package / "tools/install-reference.py")
        return package
    except Refusal:
        copy = Path(tempfile.mkdtemp(prefix="gentuix-", dir="/opt"))
        shutil.copytree(package, copy, dirs_exist_ok=True, copy_function=shutil.copyfile)
        for path in (copy, *copy.rglob("*")):
            path.chmod(0o755 if path.is_dir() or path.suffix == ".sh" or path.parent.name in {"bin", "tools"} else 0o644)
        return copy


def start_worker(package, target, uid, *, windows):
    command = [sys.executable, "-EsB", str(package / "tools/install-reference.py"), "serve", "--prepare-console",
               "--physical-machine", "--workspace", str(WORKSPACE), "--target", str(target), "--wizard-uid", str(uid)]
    if windows:
        command.append("--erase-windows")
    with LOG.open("ab") as log:
        worker = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
                                  umask=0o022)  # The session user must reach the socket directory.
    for _ in range(60):
        if SOCKET_PATH.exists():
            return
        if worker.poll() is not None:
            break
        time.sleep(0.5)
    raise Refusal("Wykonawca nie wystartował: " + LOG.read_text(encoding="utf-8", errors="replace").strip()[-600:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uid", type=int, required=True, help="the LiveGUI user who will open the wizard")
    args = parser.parse_args()
    if os.geteuid():
        raise Refusal("Uruchom ./gentoo-installer --live-install z terminala LiveGUI.")
    if SOCKET_PATH.exists():
        print("Wykonawca już działa. Otwieram kreator.")
        return
    os.umask(0o077)
    authorize_physical_machine()
    check_fixture()
    print("Do końca wyboru dysków program niczego nie zapisuje.\n"
          "Zrób kopię ważnych danych. Najbezpieczniej odłączyć dyski, których instalacja nie dotyczy.")
    protected = protect_live(mounts())
    disks = [disk for disk in inventory() if disk["type"] == "disk"]
    target = choose("Wybierz dysk, na którym ma powstać Gentoo. Instalacja usunie z niego wszystkie dane.",
                    disks, protected, MINIMUM_TARGET, removable=True)
    windows = bool(windows_partitions(members(target)))
    if windows:
        confirm(target, "Na tym dysku jest Windows. Instalacja usunie go razem ze wszystkimi plikami. "
                        "Nie da się tego cofnąć.", "USUN WINDOWS")
    elif target["rm"]:
        confirm(target, "Instalacja usunie WSZYSTKIE dane z tego pendrive'a.", "WYMAZ " + target["name"])
    alias = stable_alias(target["path"])
    device = workspace_device([disk for disk in disks if disk is not target], protected)
    WORKSPACE.mkdir(mode=0o700, exist_ok=True)
    if not any(entry.point == WORKSPACE for entry in mounts()):
        run("mount", "-o", "rw,nosuid,nodev", "--", device, str(WORKSPACE))
    WORKSPACE.chmod(0o700)
    start_worker(installed_copy(Path(__file__).resolve().parents[1]), alias, args.uid, windows=windows)
    print("\nWykonawca gotowy. Dysk docelowy zostanie wymazany dopiero po zatwierdzeniu planu w kreatorze.\n"
          f"W kreatorze wybierz ten sam dysk: {describe(target)}\nDziennik: {LOG}")


if __name__ == "__main__":
    try:
        main()
    except (Refusal, OSError, subprocess.SubprocessError, KeyError, ValueError) as error:
        sys.exit(f"Gentoo Installer: {error}")
    except KeyboardInterrupt:
        sys.exit("\nPrzerwano.")
