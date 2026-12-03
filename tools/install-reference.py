#!/usr/bin/env python3
"""Prepare an approval document and install a staged Gentoo reference system in a VM."""

import argparse
import fcntl
import getpass
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tarfile
import tempfile
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from reference_storage import (
    GIB, MIB, SAFE_ENV, Refusal, assert_same, check_fixture, identity,
    mounts, open_partition, read, run, sys_block, workspace_mount,
)
from reference_wizard import (
    PROTOCOL, preferences, protected_path, receive, serve, verify_selection,
)


VERSION = (Path(__file__).resolve().parents[1] / "VERSION").read_text(encoding="ascii").strip()
STAGE = "stage3-amd64-desktop-systemd-20261122T164601Z.tar.xz"
STAGE_SHA512 = (
    "a83a4a5b5f46b73655848931d19891579e37bbe85792e38a52e69d8f9b7205938356"
    "a5cec5157feef16bcda07560847c4f2e0319d342925b41e8499de148b955"
)
REPO = "06950562eaa70c506f4058308c71f2f24010aba4"
RELEASE_KEY = "13EBBDBEDE7A12775DFDB1BABB572E0E2D182910"
PROFILE = "default/linux/amd64/23.0/desktop/systemd"
HYPRLAND_VARIANT = "sddm-uwsm-vmsvga"
ESP = 512 * MIB
SCHEDULE = (
    "verify_stage3_signature", "verify_staged_packages_and_boot_files",
    "authorize_current_disk", "replace_gpt", "format_esp", "format_root",
    "extract_prepared_system", "configure_locale_accounts_network",
    "install_uefi_fallback", "verify_target_and_unmount",
)


def pairs(fields):
    obj = {}
    for key, value in fields:
        if key in obj:
            raise Refusal(f"Duplicated JSON member: {key}")
        obj[key] = value
    return obj


def read_json(payload):
    return json.loads(payload, object_pairs_hook=pairs)


def json_bytes(document):
    return (json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def open_regular(path, *, trusted=True):
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or (trusted and (info.st_uid or info.st_mode & 0o022)):
        os.close(fd)
        raise Refusal(f"Expected a protected root-owned regular file: {path}")
    return os.fdopen(fd, "rb")


def read_document(path):
    with open_regular(path) as source:
        payload = source.read(8 * MIB + 1)
    if len(payload) > 8 * MIB:
        raise Refusal("The plan or manifest exceeds the permitted size.")
    value = read_json(payload)
    if not isinstance(value, dict):
        raise Refusal("Expected a JSON object.")
    return payload, value


def seal_file(path, payload):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    sync_directory(path.parent)


def sync_directory(path):
    directory = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def hash_file(source, algorithm="sha256"):
    source.seek(0)
    value = hashlib.file_digest(source, algorithm).hexdigest()
    source.seek(0)
    return value


def verify_stage(media):
    entries = [item for item in mounts() if item.point == media]
    if len(entries) != 1 or entries[0].filesystem != "iso9660" or "ro" not in entries[0].flags.split(","):
        raise Refusal("The signed stage3 must be on the explicitly mounted read-only source ISO.")
    with open_regular(media / "gentoo-release.gpg", trusted=False) as key, \
         open_regular(media / (STAGE + ".DIGESTS"), trusted=False) as signatures:
        verified = run("gpgv", "--status-fd", "1", "--keyring", f"/proc/self/fd/{key.fileno()}",
                       f"/proc/self/fd/{signatures.fileno()}", capture=True,
                       pass_fds=(key.fileno(), signatures.fileno())).stdout
    if not any(line.startswith("[GNUPG:] VALIDSIG ") and line.split()[-1] == RELEASE_KEY
               for line in verified.splitlines()):
        raise Refusal("The stage3 DIGESTS signer is not the pinned Gentoo release key.")
    with open_regular(media / (STAGE + ".DIGESTS"), trusted=False) as digests:
        text = digests.read().decode("ascii")
    digest_pattern = r"(?m)^# SHA512 HASH\n" + STAGE_SHA512 + r"\s+" + re.escape(STAGE) + r"$"
    if not re.search(digest_pattern, text):
        raise Refusal("The signed DIGESTS does not describe the pinned stage3 hash.")
    with open_regular(media / STAGE, trusted=False) as stage:
        size = os.fstat(stage.fileno()).st_size
        sha512 = hashlib.sha512()
        sha256 = hashlib.sha256()
        for block in iter(lambda: stage.read(MIB), b""):
            sha512.update(block)
            sha256.update(block)
    if size != 905503944 or sha512.hexdigest() != STAGE_SHA512:
        raise Refusal("The stage3 bytes do not match the signed manifest.")
    return {"filename": STAGE, "sha512": STAGE_SHA512, "signer": RELEASE_KEY,
            "sha256": sha256.hexdigest(), "size_bytes": size}


def inspect_system_tree(archive, boot_paths):
    entries, checksums = set(), {}
    command = ["zstd", "-dc"]
    with subprocess.Popen(command, stdin=archive, stdout=subprocess.PIPE, env=SAFE_ENV) as decoder:
        try:
            with tarfile.open(fileobj=decoder.stdout, mode="r|", bufsize=MIB) as tree:
                # The stream never seeks backwards. Release metadata for entries
                # already inspected to keep memory bounded on live systems.
                while (member := tree.next()) is not None:
                    name = member.name.removeprefix("./")
                    entries.add(name)
                    if name in boot_paths:
                        if name in checksums or not member.isfile():
                            raise Refusal(f"Expected a single regular boot file: {name}")
                        with tree.extractfile(member) as content:
                            checksums[name] = hashlib.file_digest(content, "sha256").hexdigest()
                    tree.members.clear()
            # Consume any remaining padding and require the decoder to finish
            # successfully, even when tarfile has already seen the end marker.
            while decoder.stdout.read(MIB):
                pass
        except BaseException:
            decoder.kill()
            raise
        if decoder.wait():
            raise subprocess.CalledProcessError(decoder.returncode, command)
    archive.seek(0)
    return entries, checksums


def checked_boot(archive, boot, resolution, desktop="none"):
    for key in ("kernel", "initramfs"):
        if not isinstance(boot.get(key), str) or not re.fullmatch(r"boot/[A-Za-z0-9_.+-]+", boot[key]):
            raise Refusal(f"The manifest has an invalid {key} path.")
    if boot.get("loader") not in ("grub", "grub-efi"):
        raise Refusal("The reference stage requires the verified GRUB EFI chain.")
    entries, checksums = inspect_system_tree(archive, {boot["kernel"], boot["initramfs"]})
    expected = {"etc/os-release", boot["kernel"], boot["initramfs"],
                "usr/lib/systemd/systemd", "usr/bin/sudo", "usr/bin/env-update"}
    if desktop == "hyprland":
        expected.update({"usr/bin/Hyprland", "usr/bin/hyprctl", "usr/bin/uwsm",
                         "usr/share/wayland-sessions/hyprland-uwsm.desktop",
                         "etc/portage/package.accept_keywords/gentoo-installer-hyprland"})
    if not expected.issubset(entries) or not ({"usr/bin/grub-install", "usr/sbin/grub-install"} & entries):
        raise Refusal("The prepared filesystem lacks a required boot or system configuration file.")
    units = ["systemd-resolved.service"]
    units.extend(("NetworkManager.service", "sddm.service") if desktop == "hyprland"
                 else ("systemd-networkd.service",))
    for unit in units:
        if not any(name.endswith("/" + unit) for name in entries):
            raise Refusal(f"The prepared filesystem lacks {unit}.")
    declared_packages = {row["atom"].removeprefix("=").split("::", 1)[0] for row in resolution["packages"]}
    installed_packages = {
        name.removeprefix("var/db/pkg/").removesuffix("/CONTENTS")
        for name in entries if name.startswith("var/db/pkg/") and name.endswith("/CONTENTS")
    }
    if installed_packages != declared_packages or len(declared_packages) != len(resolution["packages"]):
        raise Refusal("The closure does not match the archived Portage package database.")
    for kind in ("kernel", "initramfs"):
        if checksums.get(boot[kind]) != boot.get(kind + "_sha256"):
            raise Refusal(f"The archived {kind} does not match its SHA-256.")


def usable_workspace(path):
    if path != path.resolve(strict=True):
        raise Refusal("Use the canonical path to the dedicated workspace mount.")
    workspace_mount(path, mounts())
    info = path.stat()
    if info.st_uid != 0 or info.st_mode & 0o022:
        raise Refusal("The workspace must be protected from writes by the session user.")
    return path


def manifest_path(workspace, relative):
    path = workspace / relative
    if Path(relative).is_absolute() or path != path.resolve(strict=True) or not path.is_relative_to(workspace):
        raise Refusal("The prepared material path escaped the workspace.")
    return path


def desktop_configuration(material):
    profile = material.get("desktop_profile", "none")
    variant = material.get("desktop_variant")
    if profile == "none" and "desktop_variant" not in material:
        return {"desktop_profile": profile}
    if profile == "hyprland" and variant == HYPRLAND_VARIANT:
        return {"desktop_profile": profile, "desktop_variant": variant}
    raise Refusal("The preparation uses an unsupported desktop variant.")


def check_desktop_fixture(desktop):
    if desktop != "hyprland":
        return
    devices = Path("/sys/bus/pci/devices")
    vmsvga = any(read(device / "vendor") == "0x15ad" and read(device / "device") == "0x0405" and
                 read(device / "class") == "0x030000" for device in devices.iterdir())
    if read("/sys/class/dmi/id/product_name") != "VirtualBox" or not vmsvga:
        raise Refusal("The prepared Hyprland variant requires a VirtualBox VMSVGA guest.")


def resolve_material(args, workspace, stack):
    metadata_path = manifest_path(workspace, args.material)
    protected_path(metadata_path)
    _, material = read_document(metadata_path)
    staged = material["system_tree"]
    archive_path = manifest_path(workspace, staged["path"])
    protected_path(archive_path)
    archive = stack.enter_context(open_regular(archive_path))
    stage = verify_stage(args.media)
    if any(material["stage3"].get(key) != value for key, value in stage.items()):
        raise Refusal("The prepared root's stage3 ancestry does not match the verified input.")
    if staged["sha256"] != hash_file(archive) or staged["size_bytes"] != os.fstat(archive.fileno()).st_size:
        raise Refusal("The prepared filesystem archive changed.")
    resolution = material["dependency_resolution"]
    if resolution["repository_revision"] != REPO:
        raise Refusal("This reference path requires the pinned Gentoo tree.")
    desktop = desktop_configuration(material)["desktop_profile"]
    check_desktop_fixture(desktop)
    if desktop == "hyprland":
        try:
            from hyprland_session import configure_hyprland_session, read_vmsvga_picker
            read_vmsvga_picker()
        except ImportError as error:
            raise Refusal("The matching Hyprland session adapter is missing.") from error
        except (OSError, ValueError) as error:
            raise Refusal("The matching Hyprland screen picker is missing or invalid.") from error
        if not callable(configure_hyprland_session):
            raise Refusal("The matching Hyprland session adapter is invalid.")
    checked_boot(archive, material["boot"], resolution, desktop)
    return material, archive


def valid_preferences(configuration):
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", configuration["hostname"]):
        raise Refusal("Use an ASCII hostname with lowercase letters, digits and inner hyphens.")
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", configuration["account"]) \
       or configuration["account"] in {"root", "nobody", "portage", "daemon", "bin"}:
        raise Refusal("Choose an unused ordinary account name.")
    if configuration["system_language"] not in {"en_US.UTF-8", "pl_PL.UTF-8"}:
        raise Refusal("The reference system accepts en_US.UTF-8 or pl_PL.UTF-8.")
    if configuration["timezone"] not in {"UTC", "Europe/Warsaw"}:
        raise Refusal("The reference system accepts UTC or Europe/Warsaw.")
    for key, allowed in (
        ("regional_formats", {"en_US.UTF-8", "pl_PL.UTF-8"}),
        ("console_keymap", {"pl", "us"}),
        ("graphical_keymaps", {"pl", "us", "pl,us", "us,pl"}),
    ):
        if key in configuration and configuration[key] not in allowed:
            raise Refusal(f"Unsupported {key}. Select one of: {', '.join(sorted(allowed))}.")


def make_plan(args, material, disk):
    configuration = {
        "architecture": "x86_64", "firmware": "uefi", "partitioning": "whole_disk",
        "partition_table": "gpt", "filesystem": "ext4", "init": "systemd",
        "libc": "glibc", "profile": PROFILE, **desktop_configuration(material),
        "bootloader": "grub", "kernel": material.get("kernel_package", "gentoo-kernel"), "initramfs": "dracut",
        "package_mode": material.get("package_mode", "binary_only"),
        "stability": "stable", "licenses": "@FREE", "hostname": args.hostname,
        "account": args.account, "system_language": args.system_language, "timezone": args.timezone,
    }
    for field in ("regional_formats", "console_keymap", "graphical_keymaps"):
        if hasattr(args, field):
            configuration[field] = getattr(args, field)
    valid_preferences(configuration)
    tree = material["system_tree"]
    installed = int(tree["installed_bytes"])
    minimum = max(4 * GIB, ESP + installed + max(2 * GIB, installed // 4) + 4 * MIB)
    return {
        "schema_version": 2, "state": "prepared", "installer_version": VERSION,
        "configuration": configuration, "target": disk,
        "storage": {"esp_bytes": ESP, "minimum_target_bytes": minimum,
                    "minimum_workspace_bytes": 64 * MIB, "minimum_ram_bytes": 1024 * MIB},
        "artifacts": {"stage3": material["stage3"], "system_tree": tree},
        "dependency_resolution": material["dependency_resolution"], "boot": material["boot"],
        "operations": list(SCHEDULE), "nonce": os.urandom(16).hex(),
    }


def gate_path():
    here = Path(__file__).resolve().parent
    for path in (here / "prepared-gate", here.parent / "build/prepared-gate"):
        if path.is_file():
            return path
    raise Refusal("The matching prepared-gate executable is missing.")


def facts_for(workspace, material, target, *, exclusive):
    memory = int(re.search(r"^MemTotal:\s*(\d+)\s*kB",
                           read("/proc/meminfo"), re.MULTILINE)[1]) * 1024
    vfs = os.statvfs(workspace)
    tree = material["system_tree"]
    return {
        "virtual_machine": True, "live_origin_protected": True, "target_idle": True,
        "target_exclusive": exclusive, "boot_chain_verified": True,
        "target_stable_id": target["stable_id"], "target_topology": target["topology"],
        "target_device_number": target["device_number"],
        "target_layout_sha256": target["layout_sha256"], "target_size_bytes": target["size_bytes"],
        "workspace_available_bytes": vfs.f_bavail * vfs.f_frsize, "physical_ram_bytes": memory,
        "verified_stage3_sha256": material["stage3"]["sha256"],
        "verified_stage3_size_bytes": material["stage3"]["size_bytes"],
        "verified_system_tree_sha256": tree["sha256"],
        "verified_system_tree_size_bytes": tree["size_bytes"],
        "verified_installed_bytes": tree["installed_bytes"],
        "verified_resolution_sha256": material["dependency_resolution"]["manifest_sha256"],
        "verified_repository_revision": material["dependency_resolution"]["repository_revision"],
    }


def gate(workspace, payload, facts, approval):
    with tempfile.TemporaryDirectory(prefix=".gate-", dir=workspace) as temporary:
        directory = Path(temporary)
        seal_file(directory / "plan.json", payload)
        seal_file(directory / "facts.json", json_bytes(facts))
        run(str(gate_path()), str(directory / "plan.json"), str(directory / "facts.json"), approval)


def lock(path, stack):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    stack.callback(os.close, fd)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_mode & 0o022:
        raise Refusal("The lock path is not protected.")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        raise Refusal("Another installation is using this workspace or target.") from exc


def stage(log, name, action, report):
    def mark(state):
        record = {"stage": name, "state": state, "time": datetime.now(timezone.utc).isoformat()}
        log.write(json.dumps(record) + "\n")
        log.flush()
        os.fsync(log.fileno())
        print(f"{state}: {name}", flush=True)
        report("progress", stage=name, state=state)

    mark("started")
    try:
        action()
    except BaseException:
        mark("failed")
        raise
    mark("done")


def partition(disk, expected):
    logical = read(sys_block(expected["device_number"]) / "queue/logical_block_size")
    if logical != "512":
        raise Refusal("The reference GPT layout requires 512-byte logical sectors.")
    layout = f"label: gpt\nunit: sectors\n\nstart=2048,size={ESP // 512},type=U\nstart={2048 + ESP // 512},type=L\n"
    descriptor = disk.fileno()
    pinned = f"/proc/self/fd/{descriptor}"
    # sfdisk's initial BLKRRPART conflicts with the worker's own exclusive
    # claim. Keep that claim for the write and keep a read-only pin afterwards.
    with open(pinned, "rb", buffering=0) as kernel_view:
        run("sfdisk", "--no-reread", "--no-tell-kernel", "--wipe", "always",
            "--wipe-partitions", "always", pinned, input=layout, pass_fds=(descriptor,))
        disk.close()
        fd = kernel_view.fileno()
        run("blockdev", "--rereadpt", f"/proc/self/fd/{fd}", pass_fds=(fd,))
    run("udevadm", "settle", "--timeout=20")


def unmount_owned(destination, source_number):
    active = [entry for entry in mounts() if entry.point == destination]
    if len(active) != 1 or active[0].number != source_number:
        raise Refusal(f"A mount at {destination} changed. Linux was left in its private mount namespace.")
    run("umount", str(destination))


def mount_partition(destination, source, number, stack):
    run("mount", "--", str(source), str(destination))
    stack.callback(unmount_owned, destination, number)


def uuid_of(path, filesystem):
    output = run("blkid", "-p", "-o", "export", str(path), capture=True).stdout
    values = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
    uuid = values.get("UUID", "")
    if values.get("TYPE") != filesystem or not re.fullmatch(r"[0-9A-Fa-f-]{9,36}", uuid):
        raise Refusal("The new filesystem could not be independently identified.")
    return uuid


def write_target(path, text, mode=0o644):
    if path.is_symlink():
        path.unlink()
    fd = os.open(path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        os.fchmod(output.fileno(), mode)
        output.write(text)


def enable_service(root, unit):
    for folder in ("usr/lib/systemd/system", "lib/systemd/system"):
        if (root / folder / unit).is_file():
            wants = root / "etc/systemd/system/multi-user.target.wants"
            wants.mkdir(parents=True, exist_ok=True)
            entry = wants / unit
            if not entry.is_symlink():
                entry.symlink_to("/" + folder + "/" + unit)
            return
    raise Refusal(f"The prepared stage lacks {unit}.")


def configure(root, configuration, root_uuid, esp_uuid, password):
    language, zone = configuration["system_language"], configuration["timezone"]
    hyprland = configuration.get("desktop_profile") == "hyprland"
    polish = language.startswith("pl")
    region = configuration.get("regional_formats", language)
    tty_keymap = configuration.get("console_keymap", "pl" if polish else "us")
    layouts = configuration.get("graphical_keymaps", "pl,us" if polish else "us")
    write_target(root / "etc/fstab", f"UUID={root_uuid} / ext4 defaults 0 1\nUUID={esp_uuid} /efi vfat umask=0077 0 2\n")
    write_target(root / "etc/hostname", configuration["hostname"] + "\n")
    # The shared stage3 must not supply the installed system's identity.
    write_target(root / "etc/machine-id", uuid4().hex + "\n", 0o444)
    write_target(root / "etc/locale.gen", "".join(f"{value} UTF-8\n" for value in dict.fromkeys((language, region))))
    categories = ("NUMERIC", "TIME", "MONETARY", "PAPER", "NAME", "ADDRESS",
                  "TELEPHONE", "MEASUREMENT", "IDENTIFICATION")
    formats = "".join(f"LC_{category}={region}\n" for category in categories) if region != language else ""
    write_target(root / "etc/locale.conf", f"LANG={language}\n" + formats)
    write_target(root / "etc/vconsole.conf", f"KEYMAP={tty_keymap}\n")
    zone_file = root / "usr/share/zoneinfo" / zone
    if not zone_file.is_file():
        raise Refusal("The selected timezone is absent from the staged system.")
    localtime = root / "etc/localtime"
    if localtime.exists() or localtime.is_symlink():
        localtime.unlink()
    localtime.symlink_to("/usr/share/zoneinfo/" + zone)
    if not hyprland:
        run("chroot", str(root), "systemctl", "--root=/", "set-default", "multi-user.target")
        network = root / "etc/systemd/network"
        network.mkdir(parents=True, exist_ok=True)
        write_target(network / "20-wired.network", "[Match]\nType=ether\n\n[Network]\nDHCP=yes\n")
        enable_service(root, "systemd-networkd.service")
    enable_service(root, "systemd-resolved.service")
    resolv = root / "etc/resolv.conf"
    if resolv.exists() or resolv.is_symlink():
        resolv.unlink()
    resolv.symlink_to("/run/systemd/resolve/stub-resolv.conf")
    run("chroot", str(root), "locale-gen")
    # Gentoo's shell profile sources the generated environment from stage3.
    # Regenerate it after writing locale.conf, which env.d/02locale links to.
    run("chroot", str(root), "env-update")
    name = configuration["account"]
    run("chroot", str(root), "useradd", "-m", "-G", "wheel", "-s", "/bin/bash", "--", name)
    # PAM may print password suggestions and policy messages. Keep the
    # authentication tools' output out of the installation transcript.
    try:
        run("chroot", str(root), "chpasswd", input=f"{name}:{password}\n",
            capture=True, stderr=subprocess.PIPE)
        run("chroot", str(root), "passwd", "-l", "root", capture=True, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError:
        raise Refusal("Could not configure the target account's password or lock the root account.") from None
    sudo_config = root / "etc/sudoers.d"
    sudo_config.mkdir(mode=0o750, exist_ok=True)
    write_target(sudo_config / "gentoo-installer-wheel", "%wheel ALL=(ALL:ALL) ALL\n", 0o440)
    run("chroot", str(root), "visudo", "-c")
    if hyprland:
        from hyprland_session import configure_hyprland_session
        options = "grp:alt_shift_toggle" if "," in layouts else ""
        configure_hyprland_session(root, name, xkb_layouts=layouts, xkb_options=options,
                                  language="pl" if polish else "en",
                                  vmsvga_software=configuration["desktop_variant"] == HYPRLAND_VARIANT)
    world = root / "var/lib/portage/world"
    packages = set(world.read_text(encoding="ascii").splitlines()) if world.is_file() else set()
    packages.update({"app-admin/sudo", "sys-boot/grub", "sys-kernel/dracut",
                     "sys-kernel/installkernel", "sys-kernel/" + configuration["kernel"]})
    write_target(world, "\n".join(sorted(packages)) + "\n")


def mount_runtime(root, scope):
    for special in ("/dev", "/proc", "/sys"):
        destination = root / special.removeprefix("/")
        destination.mkdir(exist_ok=True)
        if destination.is_symlink():
            raise Refusal(f"The staged system has an unexpected link at {destination}.")
        number = next(entry.number for entry in mounts() if entry.point == Path(special))
        run("mount", "--bind", special, str(destination))
        scope.callback(unmount_owned, destination, number)


def install_grub(root, boot, root_uuid):
    run("chroot", str(root), "grub-install", "--target=x86_64-efi", "--efi-directory=/efi",
        "--boot-directory=/boot", "--bootloader-id=Gentoo", "--removable", "--no-nvram")
    config = root / "boot/grub/grub.cfg"
    write_target(config, "set timeout=3\nset default=0\n"
                 "menuentry 'Gentoo Linux (reference)' {\n"
                 f"    search --no-floppy --fs-uuid --set=root {root_uuid}\n"
                 f"    linux /{boot['kernel']} root=UUID={root_uuid} ro console=tty0 console=ttyS0,115200n8\n"
                 f"    initrd /{boot['initramfs']}\n"
                 "}\n")
    efi = root / "efi/EFI/BOOT/BOOTX64.EFI"
    if not efi.is_file() or efi.stat().st_size == 0:
        raise Refusal("The removable UEFI bootloader file is missing.")


def perform(args, workspace, plan, archive, target_fd, digest, password, report):
    target = plan["target"]
    journal = workspace / ("journal-" + digest + ".jsonl")
    with ExitStack() as stack:
        disk = stack.enter_context(os.fdopen(target_fd, "rb", buffering=0))
        seal_file(journal, b"")
        log = stack.enter_context(journal.open("a", encoding="utf-8"))
        stage(log, "replace_gpt", lambda: partition(disk, target), report)
        for idx, name, command in (
            (1, "format_esp", ("mkfs.vfat", "-F", "32", "-n", "GENTOOEFI")),
            (2, "format_root", ("mkfs.ext4", "-L", "GENTOO")),
        ):
            current, fd = identity(args.target, workspace)
            os.close(fd)
            assert_same(target, current, layout=False)
            path, fd, number = open_partition(target, idx)
            try:
                stage(log, name, lambda: run(*command, f"/proc/self/fd/{fd}", pass_fds=(fd,)), report)
            finally:
                os.close(fd)
        root = Path(tempfile.mkdtemp(prefix=".install-", dir=workspace))
        try:
            fs, fsfd, fs_number = open_partition(target, 2)
            os.close(fsfd)
            esp, espfd, esp_number = open_partition(target, 1)
            os.close(espfd)
            with ExitStack() as mounts_owned:
                root_uuid = uuid_of(fs, "ext4")
                esp_uuid = uuid_of(esp, "vfat")
                mount_partition(root, fs, fs_number, mounts_owned)
                archive.seek(0)
                stage(log, "extract_prepared_system", lambda: run(
                    "tar", "--extract", "--file", f"/proc/self/fd/{archive.fileno()}",
                    "--directory", str(root), "--numeric-owner", "--same-permissions",
                    "--xattrs", "--xattrs-include=*", "--acls", pass_fds=(archive.fileno(),)), report)
                (root / "efi").mkdir(exist_ok=True)
                mount_partition(root / "efi", esp, esp_number, mounts_owned)
                with ExitStack() as runtime:
                    mount_runtime(root, runtime)
                    stage(log, "configure_locale_accounts_network", lambda: configure(
                        root, plan["configuration"], root_uuid, esp_uuid, password), report)
                    stage(log, "install_uefi_fallback", lambda: install_grub(root, plan["boot"], root_uuid), report)
                stage(log, "sync_target", lambda: run("sync", "-f", str(root)), report)
                stage(log, "sync_efi", lambda: run("sync", "-f", str(root / "efi")), report)
            stage(log, "verify_target_and_unmount", root.rmdir, report)
        except BaseException:
            # Retain the work path for diagnosis; never recursively delete a
            # path which could still have a mounted filesystem below it.
            print(f"Temporary installation mount path retained: {root}", file=sys.stderr)
            raise


def initial_target(args, workspace):
    disk, fd = identity(args.target, workspace, exclusive=True)
    os.close(fd)
    return disk


def check_floor(disk):
    if disk["size_bytes"] < 4 * GIB:
        raise Refusal("The target cannot fit even the 4 GiB reference floor; no write was attempted.")


def checked_plan(workspace, args, material, disk):
    plan = make_plan(args, material, disk)
    payload = json_bytes(plan)
    digest = hashlib.sha256(payload).hexdigest()
    gate(workspace, payload, facts_for(workspace, material, disk, exclusive=True), digest)
    return plan, payload, digest


def disk_key(disk):
    return hashlib.sha256(disk["stable_id"].encode()).hexdigest()


def incomplete_target_path(workspace, disk):
    return workspace / ("incomplete-target-" + disk_key(disk) + ".json")


def require_inactive_target(workspace, disk):
    marker = incomplete_target_path(workspace, disk)
    if marker.exists() or marker.is_symlink():
        raise Refusal(f"An unfinished installation blocks this target. Check {marker.name}, "
                      "its journal and the disk state before any new installation.")


def lock_plan(stack, workspace, disk, digest):
    lock(Path("/run/lock") / ("gentoo-installer-" + disk_key(disk)), stack)
    require_inactive_target(workspace, disk)
    if (workspace / ("journal-" + digest + ".jsonl")).exists():
        raise Refusal("A journal already exists. Check the disk state before starting a fresh plan.")


def valid_password(password):
    if not isinstance(password, str) or not 12 <= len(password) <= 255 or any(c in password for c in "\r\n\0"):
        raise Refusal("Use 12–255 password characters without line breaks.")
    try:
        password.encode("utf-8")
    except UnicodeEncodeError as error:
        raise Refusal("The account password must be valid UTF-8.") from error


def apply_plan(args, workspace, material, plan, payload, archive, digest, password, report):
    os.unshare(os.CLONE_NEWNS)
    run("mount", "--make-rprivate", "/")
    current, fd = identity(args.target, workspace, exclusive=True)
    try:
        assert_same(plan["target"], current)
        gate(workspace, payload, facts_for(workspace, material, current, exclusive=True), digest)
        marker = incomplete_target_path(workspace, current)
        seal_file(marker, json_bytes({"target": current["stable_id"], "plan_sha256": digest,
                                      "journal": "journal-" + digest + ".jsonl"}))
    except BaseException:
        os.close(fd)
        raise
    perform(args, workspace, plan, archive, fd, digest, password, report)
    marker.unlink()
    sync_directory(workspace)
    print("Filesystem installation finished. Boot from the target after detaching the ISOs.", flush=True)


WORKER_ERRORS = (Refusal, OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError,
                 RecursionError, tarfile.TarError)


def wizard_session(connection, args, workspace, authorized_disk):
    attempted = False
    connected = True

    def report(event, **details):
        nonlocal connected
        if connected:
            try:
                frame = {"protocol": PROTOCOL, "event": event, **details}
                connection.sendall((json.dumps(frame, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
            except OSError:
                connected = False
        return connected

    connection.settimeout(10)
    try:
        with connection.makefile("rb") as stream, ExitStack() as stack:
            request = receive(stream, read_json, "prepare", {"configuration", "selection"})
            if request is None:
                return False
            selected = argparse.Namespace(**preferences(request["configuration"]))
            valid_preferences(vars(selected))
            lock(workspace / ".gentoo-installer-reference.lock", stack)
            disk = initial_target(args, workspace)
            assert_same(authorized_disk, disk)
            verify_selection(request["selection"], disk)
            check_floor(disk)
            require_inactive_target(workspace, disk)
            report("verifying")
            material, archive = resolve_material(args, workspace, stack)
            if (desktop_configuration(material)["desktop_profile"] != "hyprland"
                    or material.get("kernel_package") != "gentoo-kernel-bin"
                    or material.get("package_mode") != "prefer_binary"):
                raise Refusal("The worker needs the matching prepared Hyprland archive.")
            plan, payload, digest = checked_plan(workspace, selected, material, disk)
            if not report("plan", digest=digest, plan=payload.decode("utf-8")):
                return False
            connection.settimeout(20 * 60)
            approval = receive(stream, read_json, "approve", {"digest", "password"})
            if approval is None:
                return False
            if approval["digest"] != digest:
                raise Refusal("Approval did not match this connection's current plan.")
            valid_password(approval["password"])
            connection.settimeout(1)
            lock_plan(stack, workspace, disk, digest)
            seal_file(workspace / ("wizard-plan-" + digest + ".json"), payload)
            attempted = True
            report("accepted", digest=digest)
            apply_plan(args, workspace, material, plan, payload, archive, digest, approval.pop("password"), report)
            report("finished", digest=digest)
    except WORKER_ERRORS as error:
        connection.settimeout(1)
        report("error", detail=str(error), attempted=attempted)
        if attempted:
            raise
        print(f"Wizard worker: {error}", file=sys.stderr, flush=True)
    return attempted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("probe", "plan", "apply", "serve"))
    parser.add_argument("--wizard-uid", type=int)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--media", type=Path, default=Path("/mnt/gi-media"))
    parser.add_argument("--material", default="prepared-reference.json")
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--plan-name", default="install-plan.json")
    parser.add_argument("--hostname", default="gentoo")
    parser.add_argument("--account", default="gentoo")
    parser.add_argument("--system-language", default="en_US.UTF-8")
    parser.add_argument("--timezone", default="UTC")
    args = parser.parse_args()
    if os.geteuid():
        raise Refusal("Use the separate reference worker in the root console of the disposable guest.")
    if not re.fullmatch(r"[a-zA-Z0-9_.+-]+\.json", args.plan_name):
        raise Refusal("Use a simple JSON plan filename in the dedicated workspace.")
    check_fixture()
    workspace = usable_workspace(args.workspace)
    if args.action == "serve":
        if args.wizard_uid is None:
            raise Refusal("Specify the authorized LiveGUI user's UID with --wizard-uid.")
        protected_path(Path(__file__).absolute())
        gate_executable = gate_path()
        protected_path(gate_executable)
        if not os.access(gate_executable, os.X_OK) or os.statvfs(gate_executable).f_flag & os.ST_NOEXEC:
            raise Refusal("Deploy the executor package on a filesystem that permits program execution.")
        protected_path(workspace)
        authorized_disk = initial_target(args, workspace)
        check_floor(authorized_disk)
        serve(args.wizard_uid, lambda connection: wizard_session(connection, args, workspace, authorized_disk))
        return
    plan_path = workspace / args.plan_name
    if args.action == "apply":
        payload, plan = read_document(plan_path)
        if plan.get("schema_version") != 2 or plan.get("state") != "prepared":
            raise Refusal("Drafts and unsupported schemas cannot be executed.")

    with ExitStack() as stack:
        lock(workspace / ".gentoo-installer-reference.lock", stack)
        disk = initial_target(args, workspace)
        if args.action == "probe":
            print(json_bytes(disk).decode(), end="")
            return
        check_floor(disk)
        require_inactive_target(workspace, disk)

        material, archive = resolve_material(args, workspace, stack)
        if args.action == "plan":
            plan, payload, digest = checked_plan(workspace, args, material, disk)
            seal_file(plan_path, payload)
            print(f"Prepared plan saved at {plan_path}. To review it, read the JSON.", flush=True)
            print(f"SHA-256 {digest}", flush=True)
            return

        valid_preferences(plan["configuration"])
        if desktop_configuration(plan["configuration"]) != desktop_configuration(material):
            raise Refusal("The plan desktop differs from the verified preparation result.")
        if plan["operations"] != list(SCHEDULE) or plan["boot"] != material["boot"]:
            raise Refusal("The plan changed its boot inputs or execution schedule.")
        if plan["artifacts"] != {"stage3": material["stage3"], "system_tree": material["system_tree"]} \
           or plan["dependency_resolution"] != material["dependency_resolution"]:
            raise Refusal("The plan no longer describes the verified preparation result.")
        digest = hashlib.sha256(payload).hexdigest()
        lock_plan(stack, workspace, disk, digest)
        assert_same(plan["target"], disk)
        gate(workspace, payload, facts_for(workspace, material, disk, exclusive=True), digest)
        with open("/dev/tty", "r", encoding="utf-8") as tty:
            print(f"Whole disk {disk['stable_id']} ({disk['size_bytes']} bytes) will be erased.\n"
                  f"Review {plan_path} and type ERASE {digest}", flush=True)
            if tty.readline().strip() != "ERASE " + digest:
                raise Refusal("The current plan was not authorized in this console.")
        password = getpass.getpass(f"Password for {plan['configuration']['account']}: ")
        valid_password(password)
        if password != getpass.getpass("Repeat the password: "):
            raise Refusal("The password confirmation differs.")
        apply_plan(args, workspace, material, plan, payload, archive, digest, password,
                   lambda *_args, **_details: None)


if __name__ == "__main__":
    try:
        main()
    except WORKER_ERRORS as error:
        sys.exit(f"Gentoo Installer: {error}")

