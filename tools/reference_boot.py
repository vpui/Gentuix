# SPDX-License-Identifier: GPL-2.0-or-later
"""Partition layouts, disk encryption, boot loaders and Secure Boot signing for the reference installer."""

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import NamedTuple

from reference_hardware import HARDWARE_PROFILES, SHIM
from reference_storage import DEV_BLOCK, GIB, MIB, SAFE_ENV, Refusal, device_number, read, run, sys_block


FIRMWARE_CHOICES = ("uefi", "bios")
ENCRYPTION_CHOICES = ("none", "luks2")
SECURE_BOOT_CHOICES = ("disabled", "shim")

ESP = 512 * MIB
BIOS_BOOT = MIB
# The initramfs asks for the passphrase, so the kernel stays on an unencrypted partition.
BOOT = GIB
LUKS_HEADER = 16 * MIB
# Without the device-mapper udev rules cryptsetup would wait forever.
CRYPTSETUP_TIMEOUT = 300
BIOS_BOOT_TYPE = "21686148-6449-6E6F-744E-656564454649"

# Gentoo's ebuilds sign new kernels and boot loaders with this file when USE=secureboot is set.
SIGNING_KEY = "etc/portage/secureboot.pem"
SIGNING_CERTIFICATE = "etc/portage/secureboot.x509"
ENROLMENT_FILE = "gentuix-key.cer"
ENCRYPTED_INITRAMFS_CONFIG = "etc/dracut.conf.d/91-gentuix-encryption.conf"


class Partition(NamedTuple):
    role: str
    size: int | None
    type: str


def live_firmware(efi=Path("/sys/firmware/efi")):
    return "uefi" if efi.is_dir() else "bios"


def partitions(configuration):
    """Return the GPT entries in disk order. The root partition takes the remaining space."""
    rows = [Partition("esp", ESP, "U") if configuration["firmware"] == "uefi"
            else Partition("bios_boot", BIOS_BOOT, BIOS_BOOT_TYPE)]
    if configuration["disk_encryption"] == "luks2":
        rows.append(Partition("boot", BOOT, "L"))
    return (*rows, Partition("root", None, "L"))


def partition_index(configuration, role):
    return next(index for index, row in enumerate(partitions(configuration), 1) if row.role == role)


def partition_script(configuration):
    lines, start = ["label: gpt", "unit: sectors", ""], 2048
    for row in partitions(configuration):
        size = f"size={row.size // 512}," if row.size else ""
        lines.append(f"start={start},{size}type={row.type}")
        start += (row.size or 0) // 512
    return "\n".join(lines) + "\n"


def storage_sizes(configuration):
    sizes = {f"{row.role}_bytes": row.size for row in partitions(configuration) if row.size}
    overhead = sum(sizes.values()) + (LUKS_HEADER if configuration["disk_encryption"] == "luks2" else 0)
    return sizes, overhead


def schedule(configuration):
    uefi = configuration["firmware"] == "uefi"
    encrypted = configuration["disk_encryption"] == "luks2"
    return [
        "verify_stage3_signature", "verify_staged_packages_and_boot_files", "authorize_current_disk", "replace_gpt",
        *(("format_esp",) if uefi else ()),
        *(("format_boot", "encrypt_root") if encrypted else ()),
        "format_root", "extract_prepared_system", "configure_locale_accounts_network",
        *(("build_encrypted_initramfs",) if encrypted else ()),
        "install_uefi_fallback" if uefi else "install_bios_loader",
        *(("sign_boot_files",) if configuration["secure_boot"] == "shim" else ()),
        "verify_target_and_unmount",
    ]


def check_choices(configuration, hardware, *, firmware=None):
    """Refuse a combination that this computer or profile cannot boot, before any long preparation."""
    for key, allowed in (("firmware", FIRMWARE_CHOICES), ("disk_encryption", ENCRYPTION_CHOICES),
                         ("secure_boot", SECURE_BOOT_CHOICES)):
        if configuration.get(key) not in allowed:
            raise Refusal(f"Unsupported {key}. Select one of: {', '.join(allowed)}.")
    running = firmware or live_firmware()
    if configuration["firmware"] != running:
        raise Refusal(f"The live system was started in {running.upper()} mode. "
                      "Choose the same boot mode for the new system.")
    if configuration["disk_encryption"] == "luks2" and hardware is None and configuration["desktop_profile"] == "none":
        raise Refusal("The virtual machine profile without a desktop has no disk encryption support.")
    if configuration["secure_boot"] == "shim":
        if running != "uefi":
            raise Refusal("Secure Boot requires UEFI.")
        if hardware is None:
            raise Refusal("The virtual machine profile has no Secure Boot support.")
        if HARDWARE_PROFILES[hardware].driver:
            raise Refusal("Secure Boot is not available with the proprietary NVIDIA driver, "
                          "because its kernel modules are not signed. Choose the automatic drivers.")


def check_packages(configuration, resolution):
    atoms = {row["atom"].split("::", 1)[0] for row in resolution["packages"]}
    if configuration["disk_encryption"] == "luks2" and not any(
            atom.startswith("=sys-fs/cryptsetup-") for atom in atoms):
        raise Refusal("The prepared system lacks cryptsetup. Disk encryption is unavailable for this profile.")
    if configuration["secure_boot"] == "shim" and SHIM not in atoms:
        raise Refusal("The prepared system lacks the signed shim. Prepare new materials for Secure Boot.")


def check_live_encryption():
    """Prove that the live system can create an encrypted volume before the disk is erased."""
    if shutil.which("cryptsetup", path=SAFE_ENV["PATH"]) is None:
        raise Refusal("The live system lacks cryptsetup. Start the installer from Gentoo LiveGUI to encrypt the disk.")
    if not Path("/sys/module/dm_crypt").is_dir():
        try:
            run("modprobe", "dm_crypt", capture=True, stderr=subprocess.PIPE)
        except (OSError, subprocess.CalledProcessError):
            raise Refusal("The live kernel cannot encrypt disks. Start the installer from Gentoo LiveGUI "
                          "to encrypt the disk.") from None


def valid_passphrase(passphrase):
    # The boot prompt loads one console keymap. Letters outside ASCII may be impossible to type there.
    if not isinstance(passphrase, str) or not re.fullmatch(r"[ -~]{12,255}", passphrase):
        raise Refusal("Use 12–255 characters for the disk passphrase: letters without accents, digits, "
                      "spaces and common symbols.")


def encrypt_partition(fd, passphrase):
    try:
        run("cryptsetup", "luksFormat", "--batch-mode", "--type", "luks2", "--label", "GENTOO_LUKS",
            "--key-file", "-", f"/proc/self/fd/{fd}", input=passphrase, pass_fds=(fd,),
            timeout=CRYPTSETUP_TIMEOUT, capture=True, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as error:
        raise Refusal(f"Could not encrypt the root partition: {(error.stderr or '').strip()}") from None


def open_encrypted(path, number, name, passphrase, stack):
    """Open the new volume. Return its path and kernel device number, and close it with the stack."""
    mapped = Path("/dev/mapper") / name
    if mapped.exists() or mapped.is_symlink():
        raise Refusal("A mapped volume with the planned name already exists.")
    try:
        run("cryptsetup", "open", "--type", "luks2", "--key-file", "-", str(path), name, input=passphrase,
            timeout=CRYPTSETUP_TIMEOUT, capture=True, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as error:
        raise Refusal(f"Could not open the encrypted root partition: {(error.stderr or '').strip()}") from None
    stack.callback(run, "cryptsetup", "close", name)
    run("udevadm", "settle", "--timeout=20")
    device = mapped.resolve(strict=True)
    mapped_number = device_number(device.stat())
    directory = sys_block(mapped_number)
    backing = [read(entry / "dev") for entry in (directory / "slaves").iterdir()]
    if read(directory / "dm/name") != name or backing != [number]:
        raise Refusal("The opened encrypted volume does not belong to the planned partition.")
    return device, mapped_number


def target_file(root, relative, content, mode=0o644):
    path = root / relative
    for parent in reversed(path.relative_to(root).parents[:-1]):
        directory = root / parent
        if directory.is_symlink():
            raise Refusal(f"Unexpected link in the prepared system: {directory}")
        if not directory.is_dir():
            directory.mkdir()
            directory.chmod(0o755)
    fd = os.open(path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        os.fchmod(output.fileno(), mode)
        output.write(content)


def encryption_arguments(luks_uuid, keymap):
    return f"rd.luks.uuid={luks_uuid} rd.vconsole.keymap={keymap}"


def build_encrypted_initramfs(root, boot, luks_uuid, keymap):
    # Gentoo's binary systemd is built without cryptsetup. Dracut's own scripts unlock the
    # disk instead, so this image leaves out systemd. The installed system still uses it.
    target_file(root, ENCRYPTED_INITRAMFS_CONFIG,
                'add_dracutmodules+=" crypt i18n "\nomit_dracutmodules+=" systemd "\n')
    defaults = root / "etc/default/grub"
    settings = defaults.read_text(encoding="utf-8") if defaults.is_file() else ""
    target_file(root, "etc/default/grub", settings +
                "\n# Added by the installer. grub-mkconfig needs it to start the encrypted system.\n"
                f'GRUB_CMDLINE_LINUX="{encryption_arguments(luks_uuid, keymap)}"\n')
    image = "/" + boot["initramfs"]
    run("chroot", str(root), "dracut", "--force", "--quiet", "--kver", boot["version"], image, umask=0o077)
    contents = run("chroot", str(root), "lsinitrd", image, capture=True).stdout
    required = ("bin/cryptsetup", "bin/cryptroot-ask", "/dm-crypt.ko")
    missing = [name for name in required if name not in contents]
    if missing:
        raise Refusal("The new initramfs cannot unlock the disk. Missing: " + ", ".join(missing))


def boot_file(path, separate):
    """Return a boot path as GRUB sees it on the partition that holds the kernel."""
    return "/" + (path.removeprefix("boot/") if separate else path)


def grub_config(boot, root_uuid, *, boot_uuid=None, arguments="", hardware=None):
    if hardware:
        # A real computer shows messages on the screen.
        console = "console=tty0"
    elif boot_uuid:
        # The passphrase prompt uses the last console.
        console = "console=ttyS0,115200n8 console=tty0"
    else:
        # The reference VM records its boot on a serial port.
        console = "console=tty0 console=ttyS0,115200n8"
    separate = boot_uuid is not None
    options = " ".join(filter(None, (f"root=UUID={root_uuid} ro", arguments, console)))
    return ("set timeout=3\nset default=0\n"
            "menuentry 'Gentoo Linux (reference)' {\n"
            f"    search --no-floppy --fs-uuid --set=root {boot_uuid or root_uuid}\n"
            f"    linux {boot_file(boot['kernel'], separate)} {options}\n"
            f"    initrd {boot_file(boot['initramfs'], separate)}\n"
            "}\n")


def install_uefi_loader(root):
    run("chroot", str(root), "grub-install", "--target=x86_64-efi", "--efi-directory=/efi",
        "--boot-directory=/boot", "--bootloader-id=Gentoo", "--removable", "--no-nvram")
    loader = root / "efi/EFI/BOOT/BOOTX64.EFI"
    if not loader.is_file() or loader.stat().st_size == 0:
        raise Refusal("The removable UEFI bootloader file is missing.")


def install_bios_loader(root, target):
    device = (DEV_BLOCK / target["device_number"]).resolve(strict=True)
    if read(sys_block(target["device_number"]) / "dev") != target["device_number"]:
        raise Refusal("The target disk changed before the boot loader was written.")
    run("chroot", str(root), "grub-install", "--target=i386-pc", "--boot-directory=/boot", str(device))
    with device.open("rb", buffering=0) as disk:
        if b"GRUB" not in disk.read(512) or not (root / "boot/grub/i386-pc/core.img").is_file():
            raise Refusal("The BIOS boot loader is missing from the target disk.")


def sign_boot_files(root, boot, hostname, filesystem_uuid, *, separate_boot):
    """Let Microsoft's certificate start shim, and a key of this computer start GRUB and the kernel."""
    chroot = ("chroot", str(root))
    key, loaders = "/" + SIGNING_KEY, root / "efi/EFI/BOOT"
    run(*chroot, "openssl", "req", "-new", "-batch", "-nodes", "-utf8", "-sha256", "-days", "3650", "-x509",
        "-newkey", "rsa:2048", "-subj", f"/CN=Gentuix boot key for {hostname}/",
        "-outform", "PEM", "-out", key, "-keyform", "PEM", "-keyout", key,
        umask=0o077, capture=True, stderr=subprocess.PIPE)
    (root / SIGNING_KEY).chmod(0o600)
    run(*chroot, "openssl", "x509", "-in", key, "-outform", "DER", "-out", "/" + SIGNING_CERTIFICATE)
    (root / SIGNING_CERTIFICATE).chmod(0o644)
    # Later updates of these packages are signed by Portage with the same key.
    target_file(root, "etc/portage/package.use/gentuix-secure-boot",
                "sys-boot/grub secureboot\nsys-boot/shim secureboot\nsys-kernel/gentoo-kernel-bin secureboot\n")

    # The same standalone image that Gentoo's GRUB ebuild builds with USE=secureboot.
    entry = root / "boot/grub/gentuix-standalone.cfg"
    target_file(root, entry.relative_to(root), "configfile ${cmdpath}/grub.cfg\n")
    run(*chroot, "grub-mkstandalone", "--format=x86_64-efi", "--modules=part_gpt part_msdos",
        "--sbat=/usr/share/grub/sbat.csv", "--output=/boot/grub/grubx64.efi",
        "boot/grub/grub.cfg=/" + str(entry.relative_to(root)))
    entry.unlink()
    # GRUB's menu generator lists both kernel names in /boot. Reinstalling the kernel copies the image in /usr/src.
    version = boot["version"]
    kernels = (boot["kernel"], f"boot/kernel-{version}", f"usr/src/linux-{version}/arch/x86/boot/bzImage")
    images = [("boot/grub/grubx64.efi", "efi/EFI/BOOT/grubx64.efi"),
              *((name, name) for name in kernels if (root / name).is_file())]
    for source, signed in images:
        run(*chroot, "sbsign", "--key", key, "--cert", key, "--output", f"/{signed}.signed", "/" + source,
            capture=True, stderr=subprocess.PIPE)
        (root / f"{signed}.signed").chmod(0o644)
        os.replace(root / f"{signed}.signed", root / signed)
        run(*chroot, "sbverify", "--cert", key, "/" + signed, capture=True)
    (root / "boot/grub/grubx64.efi").unlink()
    prefix = "/grub" if separate_boot else "/boot/grub"
    target_file(root, "efi/EFI/BOOT/grub.cfg",
                f"search --no-floppy --fs-uuid --set=root {filesystem_uuid}\nconfigfile ($root){prefix}/grub.cfg\n")
    for name, source in (("BOOTX64.EFI", "BOOTX64.EFI"), ("mmx64.efi", "mmx64.efi")):
        shutil.copyfile(root / "usr/share/shim" / source, loaders / name)
    shutil.copyfile(root / SIGNING_CERTIFICATE, root / "efi" / ENROLMENT_FILE)
