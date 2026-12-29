"""Local, versioned protocol for the GTK reference installation."""

import os
import re
import socket
import stat
import struct
from pathlib import Path

from reference_profiles import online_material
from reference_storage import Refusal, read, sys_block


SOCKET_PATH = Path("/run/gentoo-installer/wizard.sock")
PROTOCOL = 1
REQUEST_LIMIT = 32768
FIXED_OPTIONS = {
    "desktop_profile": "hyprland", "init": "systemd", "libc": "glibc",
    "stage3": "auto", "portage_profile": "auto", "administrative_access": "enabled",
    "input_method": "none", "font_set": "noto", "partitioning": "whole_disk",
    "filesystem": "ext4", "kernel": "gentoo-kernel-bin",
    "bootloader": "grub", "initramfs": "dracut", "package_mode": "prefer_binary",
    "additional_packages": "", "application_set": "none", "use_flags": "",
    "stability": "stable", "licenses": "@FREE", "build_parameters": "",
    "hypr_xwayland": "disabled", "hypr_monitors": "auto", "hypr_input": "default",
    "hypr_login": "sddm", "hypr_terminal": "foot", "hypr_panel": "waybar",
    "hypr_launcher": "rofi", "hypr_wallpaper": "default", "hypr_theme": "default",
    "hypr_file_manager": "thunar", "hypr_screenshot": "enabled",
    "hypr_clipboard": "enabled", "hypr_bluetooth": "disabled",
}
PREFERENCES = {
    "hostname", "account", "system_language", "regional_formats", "console_keymap",
    "graphical_keymaps", "timezone", "graphics_driver", "firmware", "disk_encryption", "secure_boot",
}


def protected_path(path):
    """Require a canonical, administrator-controlled path and all its parents."""
    if path != path.resolve(strict=True):
        raise Refusal(f"Use a canonical protected path: {path}")
    for item in (path, *path.parents):
        info = item.stat()
        if info.st_uid != 0 or info.st_mode & 0o022:
            raise Refusal(f"Root-owned path must be protected from session writes: {item}")


def receive(stream, decode, action, fields):
    line = stream.readline(REQUEST_LIMIT + 1)
    if not line:
        return None
    if len(line) > REQUEST_LIMIT or not line.endswith(b"\n"):
        raise Refusal("The wizard message is too long or was interrupted.")
    frame = decode(line.decode("utf-8"))
    if (not isinstance(frame, dict) or set(frame) != {"protocol", "action", *fields}
            or type(frame["protocol"]) is not int or frame["protocol"] != PROTOCOL
            or frame["action"] != action):
        raise Refusal("Unexpected wizard message or incompatible worker version.")
    return frame


def preferences(values):
    if not isinstance(values, dict) or set(values) != PREFERENCES | FIXED_OPTIONS.keys():
        raise Refusal("The wizard must supply all installation options in this protocol version.")
    if any(not isinstance(value, str) or len(value) > 255 for value in values.values()):
        raise Refusal("The wizard supplied an invalid option value.")
    desktop, init = values["desktop_profile"], values["init"]
    if not online_material(desktop, init) and (desktop, init) != ("hyprland", "systemd"):
        raise Refusal("The selected desktop and init have no executable reference profile.")
    changes = [key for key, value in FIXED_OPTIONS.items()
               if key not in {"desktop_profile", "init"} and (desktop == "hyprland" or not key.startswith("hypr_"))
               and values[key] != value]
    if changes:
        raise Refusal("The selected reference profile does not implement these settings: " +
                      ", ".join(f"{key} (required: {FIXED_OPTIONS[key] or 'empty'})" for key in changes))
    return {key: values[key] for key in PREFERENCES | {"desktop_profile", "init"}}


def verify_selection(selection, disk):
    if (not isinstance(selection, dict) or set(selection) != {"device_number", "size_bytes", "by_id"}
            or type(selection["size_bytes"]) is not int or not isinstance(selection["by_id"], list)
            or len(selection["by_id"]) > 32):
        raise Refusal("Select the VM target again to refresh its hardware identifiers.")
    device = sys_block(disk["device_number"])
    # Kernel name is never sufficient. Match the root-approved serial/WWN alias
    # seen by the wizard, plus the size and device number obtained by the worker.
    prefix, identifier = disk["stable_id"].split(":", 1)
    candidate = re.compile(r"(?:ata|scsi|wwn|nvme|virtio|usb)-" + re.escape(identifier))
    observed = [alias for alias in selection["by_id"]
                if isinstance(alias, str) and candidate.fullmatch(alias)]
    if (selection["device_number"] != disk["device_number"] or
            selection["size_bytes"] != disk["size_bytes"] or not observed or
            # udev links SATA and SAS names as wwn-0x… and NVMe names as nvme-eui.… or nvme-nvme.….
            (prefix == "wwn" and not any(alias.startswith(("wwn-", "nvme-")) for alias in observed)) or
            read(device / "dev") != disk["device_number"]):
        raise Refusal("The disk selected in the wizard differs from the administrator's VM target.")


def serve(uid, handle):
    if uid <= 0 or uid >= 2**32 - 1:
        raise Refusal("Specify a non-root session UID with --wizard-uid.")
    directory = SOCKET_PATH.parent
    directory.mkdir(mode=0o755, exist_ok=True)
    protected_path(directory)
    if not stat.S_ISDIR(directory.stat().st_mode):
        raise Refusal("The wizard runtime path is not a directory.")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        # Refuse to replace an existing listener or a leftover socket automatically.
        original_umask = os.umask(0o177)
        try:
            listener.bind(str(SOCKET_PATH))
        finally:
            os.umask(original_umask)
        try:
            os.chown(SOCKET_PATH, uid, -1)
            listener.listen(1)
            print(f"Wizard worker listening for UID {uid} at {SOCKET_PATH}.", flush=True)
            while True:
                client, _ = listener.accept()
                with client:
                    credentials = client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                    struct.calcsize("3i"))
                    _, peer_uid, _ = struct.unpack("3i", credentials)
                    if peer_uid == uid and handle(client):
                        return
        finally:
            SOCKET_PATH.unlink()
