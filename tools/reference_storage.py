"""Read and recheck Linux storage state for the isolated reference worker."""

import fcntl
import hashlib
import json
import os
import re
import stat
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


MIB = 1024 * 1024
GIB = 1024 * MIB
SAFE_ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C", "LANG": "C"}
SYS_BLOCK = Path("/sys/dev/block")
DEV_BLOCK = Path("/dev/block")
# Set only by the administrator's explicit --physical-machine option.
PHYSICAL_AUTHORIZED = False
UDEV_WAIT = 10


class Refusal(RuntimeError):
    """An observed fact is missing, unsafe, or incompatible with the plan."""


def run(*args, capture=False, **kwargs):
    return subprocess.run(args, check=True, env=SAFE_ENV, text=True,
                          stdout=subprocess.PIPE if capture else None, **kwargs)


def lock(path, stack):
    flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    fd = os.open(path, flags, 0o600)
    stack.callback(os.close, fd)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_mode & 0o022:
        raise Refusal("The lock path is not protected.")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        raise Refusal("Another operation is using this workspace or target.") from error


def read(path):
    return Path(path).read_text(encoding="utf-8").strip()


def device_number(info):
    return f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"


def unescape_mount(field):
    return re.sub(r'\\([0-7]{3})', lambda match: chr(int(match[1], 8)), field)


@dataclass(frozen=True)
class Mount:
    number: str
    point: Path
    filesystem: str
    source: str
    flags: str


def mounts():
    records = []
    for line in read("/proc/self/mountinfo").splitlines():
        before, after = line.split(" - ", 1)
        _, _, number, _, point, flags, *_ = before.split()
        filesystem, source, _ = after.split(" ", 2)
        records.append(Mount(number, Path(unescape_mount(point)), filesystem,
                             unescape_mount(source), flags))
    if not records or not any(entry.point == Path("/") for entry in records):
        raise Refusal("The current mount table could not be verified.")
    return records


def sys_block(number):
    directory = (SYS_BLOCK / number).resolve(strict=True)
    if not directory.is_relative_to("/sys/devices") or read(directory / "dev") != number:
        raise Refusal(f"Unverified sysfs path for {number}.")
    return directory


def children(directory):
    rows = []
    for entry in directory.iterdir():
        if entry.is_dir() and (entry / "partition").is_file():
            rows.append((int(read(entry / "partition")), read(entry / "dev"), entry))
    return sorted(rows)


def reference_vm():
    product = read("/sys/class/dmi/id/product_name")
    vendor = read("/sys/class/dmi/id/sys_vendor")
    return (product == "VirtualBox" and vendor in {"innotek GmbH", "Oracle Corporation"}
            or product in {"Standard PC (Q35 + ICH9, 2009)", "Standard PC (i440FX + PIIX, 1996)"}
            and vendor == "QEMU")


def authorize_physical_machine():
    global PHYSICAL_AUTHORIZED
    PHYSICAL_AUTHORIZED = True


def physical_machine():
    return PHYSICAL_AUTHORIZED and not reference_vm()


def check_fixture():
    if os.uname().machine != "x86_64" or not (reference_vm() or PHYSICAL_AUTHORIZED):
        raise Refusal("This reference worker requires an x86-64 VirtualBox or QEMU guest. "
                      "The experimental --physical-machine option permits another x86-64 computer.")
    if not Path("/sys/firmware/efi").is_dir():
        return  # BIOS has no Secure Boot. The plan must then use the BIOS boot loader.
    secure_variables = list(Path("/sys/firmware/efi/efivars").glob("SecureBoot-*"))
    if len(secure_variables) != 1 or secure_variables[0].read_bytes()[4:] != b"\0":
        raise Refusal("This boot chain requires Secure Boot to be off already.")


def live_medium(number):
    """Return the block IDs of an accepted live medium, or None for an unsupported device."""
    directory = sys_block(number)
    if not (directory / "partition").exists() and (directory / "device/type").is_file() \
       and read(directory / "device/type") == "5":
        return {number}
    if not physical_machine():
        return None
    # A written ISO can be mounted from the USB disk or its first partition. Protect the whole disk.
    disk = directory.parent if (directory / "partition").exists() else directory
    return {read(disk / "dev"), *(row[1] for row in children(disk))}


def protect_live(records):
    """Confirm the dracut live origin. Return all block IDs used by it or currently mounted."""
    match = re.search(r"(?:^|\s)root=live:CDLABEL=([A-Za-z0-9_.+-]+)(?=\s|$)",
                      read("/proc/cmdline"))
    if not match:
        raise Refusal("The live kernel command line has no supported CDLABEL.")
    protected = {entry.number for entry in records if (SYS_BLOCK / entry.number).exists()}
    label = match[1]
    # Validation combines the active mount, its block identity, optical type and
    # filesystem label. Merely seeing a live ISO attached proves nothing.
    candidates = []
    for entry in records:
        if entry.filesystem != "iso9660" or not re.fullmatch(r"/dev/(sr\d+|sd[a-z]+\d*|nvme\d+n\d+(p\d+)?)",
                                                             entry.source):
            continue
        if entry.point not in {Path("/run/initramfs/live"), Path("/run/initramfs/iso")}:
            continue
        info = os.stat(entry.source)
        if not stat.S_ISBLK(info.st_mode) or device_number(info) != entry.number:
            raise Refusal("The live mount does not match its block device.")
        medium = live_medium(entry.number)
        if medium is None:
            continue
        actual_label = run("blkid", "-p", "-s", "LABEL", "-o", "value",
                           entry.source, capture=True).stdout.strip()
        if actual_label == label:
            candidates.append((entry, medium))
    if len(candidates) != 1:
        raise Refusal("The current live origin could not be established uniquely.")
    origin, medium = candidates[0]
    protected |= medium
    squash = [
        entry for entry in records if entry.filesystem == "squashfs"
        and (SYS_BLOCK / entry.number / "loop/backing_file").exists()
    ]
    if not any(
        Path(read(SYS_BLOCK / entry.number / "loop/backing_file")).is_relative_to(origin.point)
        for entry in squash
    ):
        raise Refusal("No mounted squashfs loop links the live runtime to its medium.")
    return protected


def workspace_mount(workspace, records):
    matches = [entry for entry in records if entry.point == workspace]
    if len(matches) != 1 or matches[0].filesystem != "ext4" or "rw" not in matches[0].flags.split(","):
        raise Refusal("Specify the root of a dedicated, writable ext4 workspace mount.")
    if not (SYS_BLOCK / matches[0].number).exists():
        raise Refusal("The dedicated workspace does not have a resolvable block backing.")
    device = (DEV_BLOCK / matches[0].number).resolve(strict=True)
    with device.open("rb", buffering=0) as backing:
        info = os.fstat(backing.fileno())
        if not stat.S_ISBLK(info.st_mode) or device_number(info) != matches[0].number:
            raise Refusal("The backing device of the preparation workspace changed.")
        check_ext4_workspace_state(backing.fileno())
    return matches[0]


def check_ext4_workspace_state(fd):
    # s_magic and s_state are adjacent little-endian fields in the primary superblock.
    fields = os.pread(fd, 4, 1024 + 0x38)
    if len(fields) != 4 or fields[:2] != b"\x53\xef":
        raise Refusal("The preparation workspace ext4 superblock could not be verified.")
    if int.from_bytes(fields[2:], "little") & 0x0002:
        raise Refusal("The preparation workspace has ext4 errors. Unmount it and check it with e2fsck before retrying.")


def check_in_use(number, directory, protected):
    child_numbers = {item[1] for item in children(directory)}
    members = [(number, directory), *((item[1], item[2]) for item in children(directory))]
    if set([number, *child_numbers]) & protected:
        raise Refusal("The proposed target or one of its partitions is mounted.")
    for devno, member in members:
        holders = member / "holders"
        if not holders.is_dir() or any(holders.iterdir()):
            raise Refusal(f"The target member {devno} has active or unknown holders.")
    entries = read("/proc/swaps").splitlines()
    if not entries or not entries[0].startswith("Filename"):
        raise Refusal("Active swap devices could not be checked.")
    for entry in entries[1:]:
        source = Path(unescape_mount(entry.split()[0]))
        if source.is_absolute():
            try:
                info = source.stat()
            except OSError as exc:
                raise Refusal(f"An active swap source could not be checked: {source}") from exc
            if stat.S_ISBLK(info.st_mode) and device_number(info) in {number, *child_numbers}:
                raise Refusal("The target contains active swap.")
            if stat.S_ISREG(info.st_mode):
                name = f"{os.major(info.st_dev)}:{os.minor(info.st_dev)}"
                if name in {number, *child_numbers}:
                    raise Refusal("The target contains an active swap file.")


def layout_hash(fd, directory, size):
    length = min(MIB, size)
    fields = [(index, dev, read(path / "start"), read(path / "size"))
              for index, dev, path in children(directory)]
    digest = hashlib.sha256(json.dumps(fields, separators=(",", ":")).encode())
    offsets = {0, max(0, size - length)}
    for offset in sorted(offsets):
        chunk = os.pread(fd, length, offset)
        if len(chunk) != length:
            raise Refusal("The on-disk layout sample could not be read completely.")
        digest.update(chunk)
    return digest.hexdigest()


def stable_device(by_id):
    if by_id.parent != Path("/dev/disk/by-id") or not by_id.is_symlink() or not re.fullmatch(
        r"(ata|scsi|wwn|nvme|virtio|usb)-[A-Za-z0-9_.:+-]+", by_id.name
    ):
        raise Refusal("Select an explicit whole disk through /dev/disk/by-id.")
    if re.search(r"-part\d+$", by_id.name):
        raise Refusal("Select a whole disk.")
    return by_id.resolve(strict=True)


# Microsoft reserved and Windows recovery partitions.
WINDOWS_PARTITIONS = {"e3c9e316-0b5c-4db8-817d-f92df00215ae", "de94bba4-06d1-4d40-a16a-bfd50179d6ac"}


def windows_partitions(volumes):
    """Return the lsblk entries that belong to Windows or hold its file systems."""
    return [volume for volume in volumes if (volume["fstype"] or "").lower() in {"ntfs", "bitlocker", "refs"}
            or (volume["parttype"] or "").lower() in WINDOWS_PARTITIONS]


def check_windows(by_id):
    volumes = json.loads(run("lsblk", "--json", "--list", "--output", "PATH,FSTYPE,PARTTYPE", "--",
                             str(stable_device(by_id)), capture=True).stdout)["blockdevices"]
    if windows_partitions(volumes):
        raise Refusal("The target contains Windows or its data. Approval would erase it permanently. "
                      "To replace Windows, repeat the command with --erase-windows.")


def udev_properties(directory):
    # After kexec the by-id link can exist before udev restores the serial number to its database.
    deadline = time.monotonic() + UDEV_WAIT
    while True:
        properties = dict(line.split("=", 1) for line in run(
            "udevadm", "info", "--query=property", "--path", str(directory),
            capture=True).stdout.splitlines() if "=" in line)
        if properties.get("ID_WWN") or properties.get("ID_SERIAL") or time.monotonic() >= deadline:
            return properties
        time.sleep(0.5)


def identity(by_id, workspace, *, exclusive=False):
    records = mounts()
    protected = protect_live(records)
    workspace_mount(workspace, records)
    path = stable_device(by_id)
    flags = (os.O_RDWR | os.O_EXCL) if exclusive else os.O_RDONLY
    fd = os.open(path, flags | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if not stat.S_ISBLK(info.st_mode):
            raise Refusal("The chosen path does not refer to a block device.")
        number = device_number(info)
        directory = sys_block(number)
        if (directory / "partition").exists() or read(directory / "ro") != "0":
            raise Refusal("The target is read-only or a partition.")
        if read(directory / "removable") != "0" and not physical_machine():
            raise Refusal("A removable target is supported only on a physical computer.")
        if not (directory / "slaves").is_dir() or any((directory / "slaves").iterdir()):
            raise Refusal("Stacked or unidentified block targets are outside the reference path.")
        check_in_use(number, directory, protected)
        properties = udev_properties(directory)
        if properties.get("DEVTYPE") != "disk" or properties.get("DEVNAME") != str(path):
            raise Refusal("udev cannot confirm the selected whole disk.")
        stable = properties.get("ID_WWN") or properties.get("ID_SERIAL")
        if not stable or not re.fullmatch(r"[A-Za-z0-9_.:+-]{4,192}", stable):
            raise Refusal("The chosen disk lacks a usable WWN or serial number.")
        size = int(read(directory / "size")) * 512
        facts = {
            "stable_id": ("wwn:" if properties.get("ID_WWN") else "serial:") + stable,
            "topology": str(directory), "device_number": number, "size_bytes": size,
            "layout_sha256": layout_hash(fd, directory, size),
        }
        return facts, fd
    except BaseException:
        os.close(fd)
        raise


def assert_same(planned, observed, *, layout=True):
    fields = ("stable_id", "topology", "device_number", "size_bytes")
    if layout:
        fields += ("layout_sha256",)
    if any(planned[field] != observed[field] for field in fields):
        raise Refusal("The target identity or layout changed. Start a new inspection and approval.")


def open_partition(target, index):
    directory = sys_block(target["device_number"])
    found = [entry for entry in children(directory) if entry[0] == index]
    if len(found) != 1:
        raise Refusal(f"The planned partition {index} was not found uniquely.")
    number = found[0][1]
    path = (DEV_BLOCK / number).resolve(strict=True)
    claim = os.open(path, os.O_RDWR | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    finally:
        os.close(claim)
    info = os.fstat(fd)
    if not stat.S_ISBLK(info.st_mode) or device_number(info) != number:
        os.close(fd)
        raise Refusal("The opened partition differs from the planned kernel device.")
    return path, fd, number

