#!/usr/bin/env python3
"""Prepare an approval document and install a staged Gentoo reference system in a VM."""

import argparse
import getpass
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from runpy import run_path
from uuid import uuid4

from reference_boot import (
    ENCRYPTION_CHOICES, SECURE_BOOT_CHOICES, build_encrypted_initramfs, check_choices, check_live_encryption,
    check_packages,
    encrypt_partition, encryption_arguments, grub_config, install_bios_loader, install_uefi_loader, live_firmware,
    open_encrypted, partition_index, partition_script, schedule, sign_boot_files, storage_sizes, valid_passphrase,
)
from reference_hardware import (HARDWARE_PROFILES, graphics_adapters, licenses, nvidia_branch, required_files,
                                select)
from reference_profiles import (CONSOLE_PROFILE, HYPRLAND_VARIANT, ONLINE_DESKTOPS, OPENRC_CONSOLE_FILES, OPENRC_CONSOLE_PROFILE,
                                LXQT_OPENBOX_SHA256, LXQT_OPENBOX_TEMPLATE, MATE_PANEL, online_material,
                                POLKIT_ADMIN_RULE, POLKIT_ADMIN_RULE_PATH,
                                hardware_supported, session_variant)
from reference_sources import (
    OPENRC_STAGE, SYSTEMD_STAGE, open_regular, repository_pin, verify_stage as check_stage, workspace_sources,
)
from reference_storage import (
    GIB, MIB, SAFE_ENV, Refusal, assert_same, authorize_physical_machine, check_fixture, check_windows, identity, lock,
    mounts, open_partition, physical_machine, read, reference_vm, run, sys_block, workspace_mount,
)
from reference_wizard import (
    PROTOCOL, preferences, protected_path, receive, serve, verify_selection,
)


VERSION = (Path(__file__).resolve().parents[1] / "VERSION").read_text(encoding="ascii").strip()
CONSOLE_MATERIAL = online_material("none", "systemd")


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


def verify_stage(media, stage_pin=SYSTEMD_STAGE):
    entries = [item for item in mounts() if item.point == media]
    if len(entries) != 1 or entries[0].filesystem != "iso9660" or "ro" not in entries[0].flags.split(","):
        raise Refusal("The signed stage3 must be on the explicitly mounted read-only source ISO.")
    filename = stage_pin.filename
    return check_stage(media / filename, media / (filename + ".DIGESTS"), media / "gentoo-release.gpg",
                       stage_pin=stage_pin)


def inspect_system_tree(archive, measured_paths):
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
                    if name in measured_paths:
                        if name in checksums or not member.isfile():
                            raise Refusal(f"Expected a single regular verified file: {name}")
                        if name == MATE_PANEL and (not member.size or member.mode & 0o005 != 0o005):
                            raise Refusal("The MATE panel must be a nonempty executable accessible to the desktop user.")
                        if name == LXQT_OPENBOX_TEMPLATE and (member.uid != 0 or member.mode != 0o600):
                            raise Refusal("The LXQt Openbox template must be private and root-owned.")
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


def checked_boot(archive, boot, resolution, desktop="none", *, init="systemd", hardware=None):
    for key in ("kernel", "initramfs"):
        if not isinstance(boot.get(key), str) or not re.fullmatch(r"boot/[A-Za-z0-9_.+-]+", boot[key]):
            raise Refusal(f"The manifest has an invalid {key} path.")
    if boot.get("loader") not in ("grub", "grub-efi"):
        raise Refusal("The reference stage requires the verified GRUB EFI chain.")
    measured = {boot["kernel"], boot["initramfs"]}
    if desktop == "lxqt":
        measured.add(LXQT_OPENBOX_TEMPLATE)
    if desktop == "mate":
        measured.add(MATE_PANEL)
    entries, checksums = inspect_system_tree(archive, measured)
    if desktop == "lxqt" and checksums.get(LXQT_OPENBOX_TEMPLATE) != LXQT_OPENBOX_SHA256:
        raise Refusal("The LXQt Openbox template is missing or changed. Prepare new materials.")
    expected = {"etc/os-release", boot["kernel"], boot["initramfs"], "usr/bin/sudo", "usr/bin/env-update"}
    expected.update(OPENRC_CONSOLE_FILES if init == "openrc" else {"usr/lib/systemd/systemd"})
    if desktop == "hyprland":
        expected.update({"usr/bin/Hyprland", "usr/bin/hyprctl", "usr/bin/uwsm",
                         "usr/share/wayland-sessions/hyprland-uwsm.desktop",
                         "etc/portage/package.accept_keywords/gentoo-installer-hyprland"})
    reference = ONLINE_DESKTOPS.get(desktop)
    if reference:
        expected.update(reference.session_files)
    if hardware:
        expected.update(required_files(hardware, boot["version"]))
        if desktop == "cinnamon":
            expected.add("usr/share/xsessions/cinnamon.desktop")
    if not expected.issubset(entries) or not ({"usr/bin/grub-install", "usr/sbin/grub-install"} & entries):
        raise Refusal("The prepared filesystem lacks a required boot or system configuration file.")
    units = []
    if init == "systemd":
        units.append("systemd-resolved.service")
        if desktop == "none":
            units.append("systemd-networkd.service")
        else:
            units.extend(("NetworkManager.service", reference.display_manager if reference else "sddm.service"))
            if hardware:
                units.append("bluetooth.service")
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
    if "hardware_profile" in material:
        hardware = material["hardware_profile"]
        if not isinstance(profile, str) or not isinstance(hardware, str) or not hardware_supported(profile, hardware):
            raise Refusal("The preparation uses an unsupported hardware profile.")
        configuration = {"desktop_profile": profile, "hardware_profile": hardware}
        if profile != "none":
            configuration["desktop_variant"] = session_variant(profile, hardware)
        if variant != configuration.get("desktop_variant"):
            raise Refusal("The preparation uses an unsupported desktop variant.")
        return configuration
    if profile == "none" and "desktop_variant" not in material:
        return {"desktop_profile": profile}
    reference = ONLINE_DESKTOPS.get(profile) if isinstance(profile, str) else None
    if (profile == "hyprland" and variant == HYPRLAND_VARIANT) or (reference and variant == reference.variant):
        return {"desktop_profile": profile, "desktop_variant": variant}
    raise Refusal("The preparation uses an unsupported desktop variant.")


def material_init(material, desktop):
    init = material.get("init", "systemd")
    if init == "systemd" or (init == "openrc" and desktop == "none"):
        return init
    raise Refusal("The preparation uses an unsupported desktop and init combination.")


def check_desktop_fixture(desktop, hardware=None):
    if hardware:
        if HARDWARE_PROFILES[hardware].driver and nvidia_branch(graphics_adapters()) != hardware:
            raise Refusal("The prepared NVIDIA driver does not support the graphics card in this computer.")
        return
    if desktop == "none":
        return
    devices = Path("/sys/bus/pci/devices")
    vmsvga = any(read(device / "vendor") == "0x15ad" and read(device / "device") == "0x0405" and
                 read(device / "class") == "0x030000" for device in devices.iterdir())
    if read("/sys/class/dmi/id/product_name") != "VirtualBox" or not vmsvga:
        raise Refusal(f"The prepared {desktop} variant requires a VirtualBox VMSVGA guest.")


def check_desktop_adapter(desktop):
    if desktop != "hyprland":
        return
    try:
        from hyprland_session import configure_hyprland_session, read_picker, render_compositor
        read_picker()
        rendered = render_compositor((), "us", "", "", False, "0")
    except (ImportError, OSError, ValueError) as error:
        raise Refusal(f"The Hyprland session adapter is incomplete or invalid: {error}") from error
    if not callable(configure_hyprland_session) or not rendered.strip():
        raise Refusal("The matching Hyprland session adapter is invalid.")


def resolve_material(args, workspace, stack):
    metadata_path = manifest_path(workspace, args.material)
    protected_path(metadata_path)
    _, material = read_document(metadata_path)
    prepared = desktop_configuration(material)
    desktop, hardware = prepared["desktop_profile"], prepared.get("hardware_profile")
    init = material_init(material, desktop)
    stage_pin = OPENRC_STAGE if init == "openrc" else SYSTEMD_STAGE
    check_desktop_fixture(desktop, hardware)
    check_desktop_adapter(desktop)
    staged = material["system_tree"]
    archive_path = manifest_path(workspace, staged["path"])
    protected_path(archive_path)
    archive = stack.enter_context(open_regular(archive_path))
    if getattr(args, "prepare_console", False):
        sources = workspace_sources(workspace, desktop, stage_pin=stage_pin)
        for path in (sources.stage3, sources.digests, sources.keyring):
            protected_path(path)
        stage = check_stage(sources.stage3, sources.digests, sources.keyring, stage_pin=stage_pin)
    else:
        stage = verify_stage(args.media, stage_pin)
    if any(material["stage3"].get(key) != value for key, value in stage.items()):
        raise Refusal("The prepared root's stage3 ancestry does not match the verified input.")
    if staged["sha256"] != hash_file(archive) or staged["size_bytes"] != os.fstat(archive.fileno()).st_size:
        raise Refusal("The prepared filesystem archive changed.")
    resolution = material["dependency_resolution"]
    if resolution["repository_revision"] != repository_pin().revision:
        raise Refusal("This reference path requires the pinned Gentoo tree.")
    checked_boot(archive, material["boot"], resolution, desktop, init=init, hardware=hardware)
    return material, archive


def valid_preferences(configuration):
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", configuration["hostname"]):
        raise Refusal("Use an ASCII hostname with lowercase letters, digits and inner hyphens.")
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", configuration["account"]) \
       or configuration["account"] in {"root", "nobody", "portage", "daemon", "bin"}:
        raise Refusal("Choose an unused ordinary account name.")
    locales = {"de_DE.UTF-8", "en_US.UTF-8", "pl_PL.UTF-8"}
    keymaps = {"de", "pl", "us"}
    if configuration["system_language"] not in locales:
        raise Refusal("The reference system accepts de_DE.UTF-8, en_US.UTF-8 or pl_PL.UTF-8.")
    if configuration["timezone"] not in {"UTC", "Europe/Berlin", "Europe/Warsaw"}:
        raise Refusal("The reference system accepts UTC, Europe/Berlin or Europe/Warsaw.")
    for key, allowed in (
        ("regional_formats", locales),
        ("console_keymap", keymaps),
    ):
        if key in configuration and configuration[key] not in allowed:
            raise Refusal(f"Unsupported {key}. Select one of: {', '.join(sorted(allowed))}.")
    if "graphical_keymaps" in configuration:
        layouts = configuration["graphical_keymaps"].split(",")
        if not set(layouts) <= keymaps or len(layouts) != len(set(layouts)):
            raise Refusal("Select distinct graphical layouts from de, pl and us.")


def make_plan(args, material, disk):
    desktop = desktop_configuration(material)
    reference = ONLINE_DESKTOPS.get(desktop["desktop_profile"])
    init = material_init(material, desktop["desktop_profile"])
    profile = (OPENRC_CONSOLE_PROFILE if init == "openrc" else
               reference.portage_profile if reference else CONSOLE_PROFILE)
    if getattr(args, "init", init) != init:
        raise Refusal("The selected init differs from the verified preparation result.")
    configuration = {
        "architecture": "x86_64", "firmware": getattr(args, "firmware", None) or live_firmware(),
        "disk_encryption": getattr(args, "disk_encryption", "none"),
        "secure_boot": getattr(args, "secure_boot", "disabled"), "partitioning": "whole_disk",
        "partition_table": "gpt", "filesystem": "ext4", "init": init,
        "libc": "glibc", "profile": profile,
        **desktop,
        "bootloader": "grub", "kernel": material.get("kernel_package", "gentoo-kernel"), "initramfs": "dracut",
        "package_mode": material.get("package_mode", "binary_only"),
        "stability": "stable", "licenses": licenses(desktop.get("hardware_profile")), "hostname": args.hostname,
        "account": args.account, "system_language": args.system_language, "timezone": args.timezone,
    }
    for field in ("regional_formats", "console_keymap", "graphical_keymaps"):
        if hasattr(args, field):
            configuration[field] = getattr(args, field)
    valid_preferences(configuration)
    check_choices(configuration, desktop.get("hardware_profile"))
    check_packages(configuration, material["dependency_resolution"])
    tree = material["system_tree"]
    installed = int(tree["installed_bytes"])
    sizes, overhead = storage_sizes(configuration)
    minimum = max(4 * GIB, overhead + installed + max(2 * GIB, installed // 4) + 4 * MIB)
    return {
        "schema_version": 2, "state": "prepared", "installer_version": VERSION,
        "configuration": configuration, "target": disk,
        "storage": {**sizes, "minimum_target_bytes": minimum,
                    "minimum_workspace_bytes": 64 * MIB, "minimum_ram_bytes": 1024 * MIB},
        "artifacts": {"stage3": material["stage3"], "system_tree": tree},
        "dependency_resolution": material["dependency_resolution"], "boot": material["boot"],
        "operations": schedule(configuration), "nonce": os.urandom(16).hex(),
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
        "boot_firmware": live_firmware(),
        "virtual_machine": reference_vm(), "physical_machine_authorized": physical_machine(),
        "live_origin_protected": True, "target_idle": True,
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


def partition(disk, expected, configuration):
    logical = read(sys_block(expected["device_number"]) / "queue/logical_block_size")
    if logical != "512":
        raise Refusal("The reference GPT layout requires 512-byte logical sectors.")
    layout = partition_script(configuration)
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


def desktop_config_path(root, relative):
    """Create readable system settings even with the worker's private umask."""
    parts = Path(relative).parts
    if len(parts) < 2 or parts[0] != "etc" or ".." in parts:
        raise Refusal("Invalid desktop configuration path.")
    parent = root
    for index, name in enumerate(parts[:-1]):
        parent /= name
        private = index >= 2 and parts[1] == "skel"
        try:
            parent.mkdir(mode=0o700)
        except FileExistsError:
            if parent.is_symlink() or not parent.is_dir():
                raise Refusal(f"Invalid desktop configuration directory: {parent}")
        else:
            # Preserve package-managed permissions and private user templates.
            if not private:
                parent.chmod(0o755)
    return parent / parts[-1]


def configure_desktop(root, display_manager, settings, hardware=None):
    files = {
        "etc/NetworkManager/conf.d/80-gentuix-dns.conf": "[main]\ndns=systemd-resolved\n",
        POLKIT_ADMIN_RULE_PATH: POLKIT_ADMIN_RULE,
        **settings,
    }
    if hardware is None:
        files["etc/environment.d/80-gentuix-vmsvga.conf"] = "LIBGL_ALWAYS_SOFTWARE=true\n"
    for relative, content in files.items():
        write_target(desktop_config_path(root, relative), content)
    systemctl = ("chroot", str(root), "systemctl", "--root=/")
    run(*systemctl, "disable", "systemd-networkd.socket", "systemd-networkd.service")
    services = ("bluetooth.service",) if hardware else ()
    run(*systemctl, "enable", "NetworkManager.service", display_manager, *services)
    run(*systemctl, "--global", "enable", "pipewire.socket", "pipewire-pulse.socket", "wireplumber.service")
    run(*systemctl, "set-default", "graphical.target")


def configure_plasma_session(root, layouts, hardware=None):
    configure_desktop(root, ONLINE_DESKTOPS["plasma"].display_manager, {
        "etc/sddm.conf.d/80-gentuix.conf": "[General]\nDisplayServer=x11\n",
        "etc/xdg/kxkbrc": f"[Layout]\nUse=true\nLayoutList={layouts}\n",
    }, hardware)


def configure_dconf_defaults(root, filename, content):
    profile = desktop_config_path(root, "etc/dconf/profile/user")
    if profile.is_symlink() or (profile.exists() and not profile.is_file()):
        raise Refusal("Invalid dconf user profile.")
    databases = profile.read_text(encoding="utf-8").splitlines() if profile.is_file() else ["user-db:user"]
    if "system-db:gentuix" not in databases:
        databases.append("system-db:gentuix")
    write_target(profile, "\n".join(databases) + "\n")
    write_target(desktop_config_path(root, f"etc/dconf/db/gentuix.d/{filename}"), content)
    # The worker may inherit umask 077. Every session must be able to read the compiled database.
    run("chroot", str(root), "dconf", "update", umask=0o022)


def configure_gnome_session(root, layouts, hardware=None):
    sources = ", ".join(f"('xkb', '{layout}')" for layout in layouts.split(","))
    configure_desktop(root, ONLINE_DESKTOPS["gnome"].display_manager, {}, hardware)
    configure_dconf_defaults(root, "10-input", f"[org/gnome/desktop/input-sources]\nsources=[{sources}]\n")


def xorg_keyboard(layouts):
    switch_layout = '    Option "XkbOptions" "grp:alt_shift_toggle"\n' if "," in layouts else ""
    return ('Section "InputClass"\n'
            '    Identifier "Gentuix keyboard"\n'
            '    MatchIsKeyboard "on"\n'
            f'    Option "XkbLayout" "{layouts}"\n'
            f'{switch_layout}EndSection\n')


def configure_lightdm_session(root, desktop, layouts, hardware=None):
    # cinnamon2d renders in software for the VMSVGA guest.
    session = {"cinnamon": "cinnamon" if hardware else "cinnamon2d", "i3": "gentuix-i3"}.get(desktop, desktop)
    portal = "x-cinnamon" if desktop == "cinnamon" else desktop
    backends = "xapp;gtk" if desktop == "cinnamon" else "gtk"
    configure_desktop(root, ONLINE_DESKTOPS[desktop].display_manager, {
        "etc/lightdm/lightdm.conf.d/80-gentuix.conf": f"[Seat:*]\nuser-session={session}\n"
                                                     "greeter-session=lightdm-gtk-greeter\nallow-guest=false\n",
        "etc/X11/xorg.conf.d/80-gentuix-keyboard.conf": xorg_keyboard(layouts),
        f"etc/xdg-desktop-portal/{portal}-portals.conf": f"[preferred]\ndefault={backends}\n",
    }, hardware)
    if desktop == "mate":
        # Menta renders the default terminal text nearly black on black in the reference VM.
        configure_dconf_defaults(root, "10-mate-terminal",
                                 "[org/mate/terminal/profiles/default]\n"
                                 "use-theme-colors=false\n"
                                 "foreground-color='#EEEEEC'\n"
                                 "background-color='#1E1E1E'\n")


def configure_lxqt_session(root, layouts, hardware=None):
    configure_desktop(root, ONLINE_DESKTOPS["lxqt"].display_manager, {
        "etc/sddm.conf.d/80-gentuix.conf": "[General]\nDisplayServer=x11\n",
        "etc/X11/xorg.conf.d/80-gentuix-keyboard.conf": xorg_keyboard(layouts),
        "etc/skel/.config/lxqt/session.conf": "[General]\nwindow_manager=openbox\nleave_confirmation=true\n",
        # The portal starts before LXQt exports its desktop name. Gentoo's
        # LXQt searches /etc/xdg:/usr/share before the portal's sysconfdir.
        "etc/xdg/xdg-desktop-portal/portals.conf":
            "[preferred]\ndefault=gtk\norg.freedesktop.impl.portal.FileChooser=lxqt;gtk\n",
    }, hardware)


def configure_openrc_console(root, tty_keymap, locale_settings):
    write_target(root / "etc/env.d/02locale", locale_settings)
    keymaps = root / "etc/conf.d/keymaps"
    settings = keymaps.read_text(encoding="utf-8")
    settings, replaced = re.subn(r"^keymap=.*$", f'keymap="{tty_keymap}"', settings, count=1, flags=re.MULTILINE)
    if not replaced:
        settings += f'\nkeymap="{tty_keymap}"\n'
    write_target(keymaps, settings)
    inittab = root / "etc/inittab"
    entries = inittab.read_text(encoding="utf-8")
    serial_console = "#s0:12345:respawn:/sbin/agetty -L 115200 ttyS0 vt100"
    if serial_console in entries.splitlines():
        write_target(inittab, entries.replace("\n" + serial_console + "\n", "\n" + serial_console[1:] + "\n"))
    write_target(root / "etc/resolv.conf", "")
    run("chroot", str(root), "rc-update", "add", "dhcpcd", "default")


def console_keymap(configuration):
    return configuration.get("console_keymap", "pl" if configuration["system_language"].startswith("pl") else "us")


def configure(root, configuration, volumes, password):
    language, zone = configuration["system_language"], configuration["timezone"]
    desktop = configuration.get("desktop_profile", "none")
    init = material_init(configuration, desktop)
    hardware = configuration.get("hardware_profile")
    polish = language.startswith("pl")
    region = configuration.get("regional_formats", language)
    tty_keymap = console_keymap(configuration)
    layouts = configuration.get("graphical_keymaps", "pl,us" if polish else "us")
    entries = [("root", "/", "ext4 defaults 0 1"), ("boot", "/boot", "ext4 defaults 0 2"),
               ("esp", "/efi", "vfat umask=0077 0 2")]
    write_target(root / "etc/fstab", "".join(
        f"UUID={volumes[name]} {point} {options}\n" for name, point, options in entries if name in volumes))
    write_target(root / "etc/hostname", configuration["hostname"] + "\n")
    # The shared stage3 must not supply the installed system's identity.
    write_target(root / "etc/machine-id", uuid4().hex + "\n", 0o444)
    write_target(root / "etc/locale.gen", "".join(f"{value} UTF-8\n" for value in dict.fromkeys((language, region))))
    categories = ("NUMERIC", "TIME", "MONETARY", "PAPER", "NAME", "ADDRESS",
                  "TELEPHONE", "MEASUREMENT", "IDENTIFICATION")
    formats = "".join(f"LC_{category}={region}\n" for category in categories) if region != language else ""
    locale_settings = f"LANG={language}\n" + formats
    write_target(root / "etc/locale.conf", locale_settings)
    zone_file = root / "usr/share/zoneinfo" / zone
    if not zone_file.is_file():
        raise Refusal("The selected timezone is absent from the staged system.")
    localtime = root / "etc/localtime"
    if localtime.exists() or localtime.is_symlink():
        localtime.unlink()
    localtime.symlink_to("/usr/share/zoneinfo/" + zone)
    if init == "openrc":
        configure_openrc_console(root, tty_keymap, locale_settings)
    else:
        write_target(root / "etc/vconsole.conf", f"KEYMAP={tty_keymap}\n")
        if desktop == "none":
            run("chroot", str(root), "systemctl", "--root=/", "set-default", "multi-user.target")
            network = root / "etc/systemd/network"
            network.mkdir(parents=True, exist_ok=True)
            write_target(network / "20-wired.network", "[Match]\nType=ether\n\n[Network]\nDHCP=yes\n")
            enable_service(root, "systemd-networkd.service")
        enable_service(root, "systemd-resolved.service")
        # The machine-id written above skips the first-boot presets, which would enable this service.
        run("chroot", str(root), "systemctl", "--root=/", "enable", "systemd-timesyncd.service")
        resolv = root / "etc/resolv.conf"
        if resolv.exists() or resolv.is_symlink():
            resolv.unlink()
        resolv.symlink_to("/run/systemd/resolve/stub-resolv.conf")
    run("chroot", str(root), "locale-gen")
    # Gentoo's login shell sources the environment generated from /etc/env.d.
    run("chroot", str(root), "env-update")
    if desktop == "lxqt":
        configure_lxqt_session(root, layouts, hardware)
    name = configuration["account"]
    # The proprietary driver restricts its device nodes to the video group. In Hyprland the group controls the backlight.
    groups = "wheel,video" if hardware and (HARDWARE_PROFILES[hardware].driver or desktop == "hyprland") else "wheel"
    run("chroot", str(root), "useradd", "-m", "-G", groups, "-s", "/bin/bash", "--", name)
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
    if desktop == "hyprland":
        from hyprland_session import configure_hyprland_session
        options = "grp:alt_shift_toggle" if "," in layouts else ""
        configure_hyprland_session(root, name, xkb_layouts=layouts, xkb_options=options,
                                  language="pl" if polish else "en",
                                  vmsvga_software=hardware is None)
    elif desktop == "plasma":
        configure_plasma_session(root, layouts, hardware)
    elif desktop == "gnome":
        configure_gnome_session(root, layouts, hardware)
    elif desktop in {"xfce", "mate", "cinnamon", "i3"}:
        configure_lightdm_session(root, desktop, layouts, hardware)
    world = root / "var/lib/portage/world"
    packages = set(world.read_text(encoding="ascii").splitlines()) if world.is_file() else set()
    packages.update({"app-admin/sudo", "sys-boot/grub", "sys-kernel/dracut",
                     "sys-kernel/installkernel", "sys-kernel/" + configuration["kernel"]})
    if init == "openrc":
        packages.add("net-misc/dhcpcd")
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


def install_loader(root, plan, volumes):
    configuration, boot = plan["configuration"], plan["boot"]
    if configuration["firmware"] == "uefi":
        install_uefi_loader(root)
    else:
        install_bios_loader(root, plan["target"])
    arguments = encryption_arguments(volumes["luks"], console_keymap(configuration)) if "luks" in volumes else ""
    write_target(root / "boot/grub/grub.cfg", grub_config(
        boot, volumes["root"], boot_uuid=volumes.get("boot"), arguments=arguments,
        hardware=configuration.get("hardware_profile")))


def format_partition(args, workspace, target, index, action):
    """Recheck the whole disk, then let one action write to one of its partitions."""
    current, fd = identity(args.target, workspace)
    os.close(fd)
    assert_same(target, current, layout=False)
    _, fd, _ = open_partition(target, index)
    try:
        action(fd)
    finally:
        os.close(fd)


def make_filesystem(*command):
    return lambda fd: run(*command, f"/proc/self/fd/{fd}", pass_fds=(fd,))


def closed_partition(target, index):
    path, fd, number = open_partition(target, index)
    os.close(fd)
    return path, number


def perform(args, workspace, plan, archive, target_fd, digest, password, report, passphrase=None):
    target, configuration = plan["target"], plan["configuration"]
    encrypted = configuration["disk_encryption"] == "luks2"
    uefi = configuration["firmware"] == "uefi"
    root_index = partition_index(configuration, "root")
    ext4 = ("mkfs.ext4", "-L", "GENTOO")
    journal = workspace / ("journal-" + digest + ".jsonl")
    with ExitStack() as stack:
        disk = stack.enter_context(os.fdopen(target_fd, "rb", buffering=0))
        seal_file(journal, b"")
        log = stack.enter_context(journal.open("a", encoding="utf-8"))

        def write(name, role, action):
            stage(log, name, lambda: format_partition(
                args, workspace, target, partition_index(configuration, role), action), report)

        stage(log, "replace_gpt", lambda: partition(disk, target, configuration), report)
        if uefi:
            write("format_esp", "esp", make_filesystem("mkfs.vfat", "-F", "32", "-n", "GENTOOEFI"))
        if encrypted:
            write("format_boot", "boot", make_filesystem("mkfs.ext4", "-L", "GENTOO_BOOT"))
            write("encrypt_root", "root", lambda fd: encrypt_partition(fd, passphrase))
        else:
            write("format_root", "root", make_filesystem(*ext4))
        root = Path(tempfile.mkdtemp(prefix=".install-", dir=workspace))
        try:
            with ExitStack() as mounts_owned:
                volumes = {}
                filesystem, number = closed_partition(target, root_index)
                if encrypted:
                    volumes["luks"] = uuid_of(filesystem, "crypto_LUKS")
                    filesystem, number = open_encrypted(filesystem, number, "gentuix-" + digest[:12], passphrase,
                                                        mounts_owned)
                    stage(log, "format_root", lambda: run(*ext4, str(filesystem)), report)
                volumes["root"] = uuid_of(filesystem, "ext4")
                mount_partition(root, filesystem, number, mounts_owned)
                if encrypted:
                    # The archive fills this partition with the kernel and GRUB files.
                    boot, boot_number = closed_partition(target, partition_index(configuration, "boot"))
                    volumes["boot"] = uuid_of(boot, "ext4")
                    (root / "boot").mkdir()
                    mount_partition(root / "boot", boot, boot_number, mounts_owned)
                archive.seek(0)
                stage(log, "extract_prepared_system", lambda: run(
                    "tar", "--extract", "--file", f"/proc/self/fd/{archive.fileno()}",
                    "--directory", str(root), "--numeric-owner", "--same-permissions",
                    "--xattrs", "--xattrs-include=*", "--acls", pass_fds=(archive.fileno(),)), report)
                if uefi:
                    esp, esp_number = closed_partition(target, partition_index(configuration, "esp"))
                    volumes["esp"] = uuid_of(esp, "vfat")
                    (root / "efi").mkdir(exist_ok=True)
                    mount_partition(root / "efi", esp, esp_number, mounts_owned)
                with ExitStack() as runtime:
                    mount_runtime(root, runtime)
                    stage(log, "configure_locale_accounts_network", lambda: configure(
                        root, configuration, volumes, password), report)
                    if encrypted:
                        stage(log, "build_encrypted_initramfs", lambda: build_encrypted_initramfs(
                            root, plan["boot"], volumes["luks"], console_keymap(configuration)), report)
                    stage(log, "install_uefi_fallback" if uefi else "install_bios_loader",
                          lambda: install_loader(root, plan, volumes), report)
                    if configuration["secure_boot"] == "shim":
                        stage(log, "sign_boot_files", lambda: sign_boot_files(
                            root, plan["boot"], configuration["hostname"], volumes.get("boot", volumes["root"]),
                            separate_boot=encrypted), report)
                stage(log, "sync_target", lambda: run("sync", "-f", str(root)), report)
                if encrypted:
                    stage(log, "sync_boot", lambda: run("sync", "-f", str(root / "boot")), report)
                if uefi:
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


def apply_plan(args, workspace, material, plan, payload, archive, digest, password, report, passphrase=None):
    if plan["configuration"]["disk_encryption"] == "luks2":
        valid_passphrase(passphrase)
        check_live_encryption()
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
    perform(args, workspace, plan, archive, fd, digest, password, report, passphrase)
    marker.unlink()
    sync_directory(workspace)
    print("Filesystem installation finished. Boot from the target after detaching the ISOs.", flush=True)


WORKER_ERRORS = (Refusal, OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError,
                 RecursionError, tarfile.TarError)


# Preparation can take hours, so the user is often away when the plan appears.
# The plan stays bound to its digest and the disk is checked again before writing.
APPROVAL_SECONDS = 12 * 60 * 60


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
            hardware = None
            if getattr(args, "prepare_console", False):
                desktop = selected.desktop_profile
                hardware = select(selected.graphics_driver, graphics_adapters(), physical=physical_machine())
                check_choices(vars(selected), hardware)
                if selected.disk_encryption == "luks2":
                    check_live_encryption()
                name = online_material(desktop, selected.init, hardware)
                if name is None:
                    raise Refusal("The selected profile has no automatic preparation for these graphics drivers. "
                                  "Choose another desktop or the automatic drivers.")
                check_desktop_fixture(desktop, hardware)
                args = argparse.Namespace(**{**vars(args), "material": name})
                manifest = workspace / args.material
                if not manifest.exists() and not manifest.is_symlink():
                    script = Path(__file__).with_name("prepare-reference.py")
                    protected_path(script)
                    prep = run_path(str(script))
                    prep["prepare_official"](workspace, lambda stage: report("preparing", stage=stage),
                                             desktop=desktop, init=selected.init, hardware=hardware)
            elif selected.graphics_driver != "auto":
                raise Refusal("The prepared Hyprland reference supports only the automatic graphics drivers.")
            check_choices(vars(selected), hardware)
            if not report("verifying"):
                return False
            material, archive = resolve_material(args, workspace, stack)
            prepared = desktop_configuration(material)
            if (prepared["desktop_profile"] != selected.desktop_profile
                    or prepared.get("hardware_profile") != hardware
                    or material.get("kernel_package") != "gentoo-kernel-bin"
                    or material.get("package_mode") != "prefer_binary"):
                raise Refusal("The prepared system does not match the selected reference profile and package policy.")
            plan, payload, digest = checked_plan(workspace, selected, material, disk)
            if not report("plan", digest=digest, plan=payload.decode("utf-8")):
                return False
            connection.settimeout(APPROVAL_SECONDS)
            secrets = {"password"} | ({"disk_passphrase"} if selected.disk_encryption == "luks2" else set())
            try:
                approval = receive(stream, read_json, "approve", {"digest", *secrets})
            except TimeoutError:
                connection.settimeout(1)
                report("expired")
                return False
            if approval is None:
                return False
            if approval["digest"] != digest:
                raise Refusal("Approval did not match this connection's current plan.")
            valid_password(approval["password"])
            if "disk_passphrase" in secrets:
                valid_passphrase(approval["disk_passphrase"])
            connection.settimeout(1)
            lock_plan(stack, workspace, disk, digest)
            seal_file(workspace / ("wizard-plan-" + digest + ".json"), payload)
            attempted = True
            report("accepted", digest=digest)
            apply_plan(args, workspace, material, plan, payload, archive, digest, approval.pop("password"), report,
                       approval.pop("disk_passphrase", None))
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
    parser.add_argument("--material", default=CONSOLE_MATERIAL)
    parser.add_argument("--prepare-console", action="store_true",
                        help="prepare the selected online reference profile on demand")
    parser.add_argument("--physical-machine", action="store_true",
                        help="experimental: allow another x86-64 UEFI computer. Approval erases the whole target disk")
    parser.add_argument("--erase-windows", action="store_true",
                        help="allow a target disk that contains Windows")
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--plan-name", default="install-plan.json")
    parser.add_argument("--hostname", default="gentoo")
    parser.add_argument("--account", default="gentoo")
    parser.add_argument("--system-language", default="en_US.UTF-8")
    parser.add_argument("--timezone", default="UTC")
    parser.add_argument("--disk-encryption", choices=ENCRYPTION_CHOICES, default="none")
    parser.add_argument("--secure-boot", choices=SECURE_BOOT_CHOICES, default="disabled")
    args = parser.parse_args()
    if args.prepare_console and (args.action != "serve" or args.material != CONSOLE_MATERIAL):
        parser.error("--prepare-console requires serve with the default reference material.")
    if os.geteuid():
        raise Refusal("Use the separate reference worker in a root console.")
    if args.physical_machine:
        if args.action not in ("probe", "serve") or (args.action == "serve" and not args.prepare_console):
            parser.error("--physical-machine requires probe, or serve with --prepare-console.")
        authorize_physical_machine()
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
        if not args.erase_windows:
            check_windows(args.target)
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
        prepared_desktop = desktop_configuration(material)
        if desktop_configuration(plan["configuration"]) != prepared_desktop:
            raise Refusal("The plan desktop differs from the verified preparation result.")
        if plan["configuration"].get("init") != material_init(material, prepared_desktop["desktop_profile"]):
            raise Refusal("The plan init differs from the verified preparation result.")
        if plan["operations"] != schedule(plan["configuration"]) or plan["boot"] != material["boot"]:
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
        passphrase = None
        if plan["configuration"]["disk_encryption"] == "luks2":
            passphrase = getpass.getpass("Disk passphrase: ")
            valid_passphrase(passphrase)
            if passphrase != getpass.getpass("Repeat the disk passphrase: "):
                raise Refusal("The disk passphrase confirmation differs.")
        apply_plan(args, workspace, material, plan, payload, archive, digest, password,
                   lambda *_args, **_details: None, passphrase)


if __name__ == "__main__":
    try:
        main()
    except WORKER_ERRORS as error:
        sys.exit(f"Gentoo Installer: {error}")

