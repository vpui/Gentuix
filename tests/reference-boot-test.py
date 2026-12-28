#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check partition layouts, encryption and boot choices without touching a disk."""

from itertools import product
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import reference_boot as boot
from reference_storage import GIB, MIB, Refusal

ENTRY = {"version": "6.18-test", "kernel": "boot/vmlinuz-6.18-test", "initramfs": "boot/initramfs-6.18-test.img"}


def choices(**changes):
    return {"firmware": "uefi", "disk_encryption": "none", "secure_boot": "disabled", "desktop_profile": "plasma",
            **changes}


class ReferenceBootTests(unittest.TestCase):
    def test_partition_tables(self):
        gpt = "label: gpt\nunit: sectors\n\n"
        self.assertEqual(boot.partition_script(choices()), gpt + "start=2048,size=1048576,type=U\nstart=1050624,type=L\n")
        self.assertEqual(boot.partition_script(choices(firmware="bios")),
                         gpt + f"start=2048,size=2048,type={boot.BIOS_BOOT_TYPE}\nstart=4096,type=L\n")
        self.assertEqual(boot.partition_script(choices(disk_encryption="luks2")),
                         gpt + "start=2048,size=1048576,type=U\nstart=1050624,size=2097152,type=L\nstart=3147776,type=L\n")

    def test_partition_tables_are_accepted_by_sfdisk(self):
        for firmware, encryption in product(boot.FIRMWARE_CHOICES, boot.ENCRYPTION_CHOICES):
            configuration = choices(firmware=firmware, disk_encryption=encryption)
            with self.subTest(firmware=firmware, encryption=encryption), tempfile.NamedTemporaryFile() as disk:
                disk.truncate(8 * GIB)
                subprocess.run(("sfdisk", "--quiet", disk.name), input=boot.partition_script(configuration), text=True,
                               check=True)
                rows = subprocess.run(("sfdisk", "--dump", disk.name), capture_output=True, text=True, check=True).stdout
                self.assertEqual(rows.count("start="), len(boot.partitions(configuration)))
                self.assertEqual(rows.count(boot.BIOS_BOOT_TYPE), int(firmware == "bios"))

    def test_space_for_the_boot_partition_and_encryption_header(self):
        self.assertEqual(boot.storage_sizes(choices()), ({"esp_bytes": 512 * MIB}, 512 * MIB))
        sizes, overhead = boot.storage_sizes(choices(firmware="bios", disk_encryption="luks2"))
        self.assertEqual(sizes, {"bios_boot_bytes": MIB, "boot_bytes": GIB})
        self.assertEqual(overhead, GIB + 17 * MIB)

    def test_schedule_names_every_write(self):
        self.assertEqual(boot.schedule(choices())[3:], [
            "replace_gpt", "format_esp", "format_root", "extract_prepared_system", "configure_locale_accounts_network",
            "install_uefi_fallback", "verify_target_and_unmount"])
        self.assertEqual(boot.schedule(choices(firmware="bios", disk_encryption="luks2"))[3:], [
            "replace_gpt", "format_boot", "encrypt_root", "format_root", "extract_prepared_system",
            "configure_locale_accounts_network", "build_encrypted_initramfs", "install_bios_loader",
            "verify_target_and_unmount"])
        self.assertIn("sign_boot_files", boot.schedule(choices(secure_boot="shim")))

    def test_impossible_choices_are_refused_before_preparation(self):
        boot.check_choices(choices(secure_boot="shim", disk_encryption="luks2"), "open", firmware="uefi")
        boot.check_choices(choices(firmware="bios", disk_encryption="luks2"), None, firmware="bios")
        for configuration, hardware, running, reason in (
                (choices(), None, "bios", "started in BIOS mode"),
                (choices(firmware="bios"), None, "uefi", "started in UEFI mode"),
                (choices(firmware="bios", secure_boot="shim"), "open", "bios", "requires UEFI"),
                (choices(secure_boot="shim"), None, "uefi", "virtual machine"),
                (choices(secure_boot="shim"), "nvidia-595", "uefi", "NVIDIA"),
                (choices(disk_encryption="luks2", desktop_profile="none"), None, "uefi", "without a desktop"),
                (choices(disk_encryption="luks1"), None, "uefi", "disk_encryption")):
            with self.subTest(reason=reason), self.assertRaisesRegex(Refusal, reason):
                boot.check_choices(configuration, hardware, firmware=running)

    def test_packages_for_the_chosen_protection_are_required(self):
        packages = {"packages": [{"atom": "=sys-fs/cryptsetup-2.8.8"}, {"atom": boot.SHIM}]}
        boot.check_packages(choices(disk_encryption="luks2", secure_boot="shim"), packages)
        for configuration, reason in ((choices(disk_encryption="luks2"), "cryptsetup"),
                                      (choices(secure_boot="shim"), "shim")):
            with self.subTest(reason=reason), self.assertRaisesRegex(Refusal, reason):
                boot.check_packages(configuration, {"packages": []})

    def test_passphrase_can_be_typed_at_the_boot_prompt(self):
        boot.valid_passphrase("correct horse battery")
        for passphrase in (None, "short", "zażółć gęślą jaźń", "a" * 256, "line one\nline two"):
            with self.subTest(passphrase=passphrase), self.assertRaises(Refusal):
                boot.valid_passphrase(passphrase)

    def test_encryption_errors_do_not_contain_the_passphrase(self):
        failure = subprocess.CalledProcessError(1, ("cryptsetup",), stderr="Device is too small.")
        with patch.object(boot, "run", side_effect=failure), self.assertRaisesRegex(Refusal, "too small") as caught:
            boot.encrypt_partition(3, "correct horse battery")
        self.assertNotIn("horse", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)

    def test_live_system_without_encryption_support_is_refused(self):
        with patch.object(boot.shutil, "which", return_value=None), self.assertRaisesRegex(Refusal, "LiveGUI"):
            boot.check_live_encryption()
        failure = subprocess.CalledProcessError(1, ("modprobe",))
        with patch.object(boot.shutil, "which", return_value="/usr/bin/cryptsetup"), \
             patch.object(Path, "is_dir", return_value=False), patch.object(boot, "run", side_effect=failure), \
             self.assertRaisesRegex(Refusal, "cannot encrypt"):
            boot.check_live_encryption()

    def test_encrypted_boot_entry_unlocks_the_root_and_asks_on_the_screen(self):
        arguments = boot.encryption_arguments("luks-uuid", "pl")
        config = boot.grub_config(ENTRY, "root-uuid", boot_uuid="boot-uuid", arguments=arguments)
        self.assertIn("--set=root boot-uuid\n", config)
        self.assertIn("linux /vmlinuz-6.18-test root=UUID=root-uuid ro rd.luks.uuid=luks-uuid rd.vconsole.keymap=pl",
                      config)
        self.assertIn("initrd /initramfs-6.18-test.img\n", config)
        # Linux sends the passphrase prompt to the last console.
        self.assertRegex(config, r"console=tty0\n")

    def test_initramfs_without_unlocking_tools_stops_the_installation(self):
        complete = "usr/bin/cryptsetup\nusr/bin/cryptroot-ask\nkernel/drivers/md/dm-crypt.ko\n"
        for contents, accepted in ((complete, True), (complete.replace("cryptroot-ask", "other"), False)):
            run = Mock(return_value=Mock(stdout=contents))
            with self.subTest(accepted=accepted), tempfile.TemporaryDirectory() as directory, \
                 patch.object(boot, "run", run):
                root = Path(directory)
                (root / "etc/default").mkdir(parents=True)
                (root / "etc/default/grub").write_text("GRUB_TIMEOUT=5\n")
                if accepted:
                    boot.build_encrypted_initramfs(root, ENTRY, "luks-uuid", "pl")
                else:
                    with self.assertRaisesRegex(Refusal, "cryptroot-ask"):
                        boot.build_encrypted_initramfs(root, ENTRY, "luks-uuid", "pl")
                defaults = (root / "etc/default/grub").read_text()
                self.assertIn("GRUB_TIMEOUT=5\n", defaults)
                self.assertIn('GRUB_CMDLINE_LINUX="rd.luks.uuid=luks-uuid rd.vconsole.keymap=pl"\n', defaults)
                self.assertIn("crypt", (root / boot.ENCRYPTED_INITRAMFS_CONFIG).read_text())

    def test_every_copy_of_the_kernel_is_signed(self):
        """GRUB lists both names in /boot, and reinstalling the kernel copies the image kept in /usr/src."""
        copies = ("boot/vmlinuz-6.18-test", "boot/kernel-6.18-test", "usr/src/linux-6.18-test/arch/x86/boot/bzImage")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (*copies, "boot/grub/x", "efi/EFI/BOOT/BOOTX64.EFI", "usr/share/shim/BOOTX64.EFI",
                         "usr/share/shim/mmx64.efi", "etc/portage/make.conf"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(b"plain")

            def run(*command, **_options):
                arguments = command[2:]
                if arguments[0] == "openssl":
                    (root / arguments[arguments.index("-out") + 1].lstrip("/")).write_bytes(b"key")
                elif arguments[0] == "grub-mkstandalone":
                    (root / "boot/grub/grubx64.efi").write_bytes(b"plain")
                elif arguments[0] == "sbsign":
                    source, output = arguments[-1], arguments[arguments.index("--output") + 1]
                    self.assertEqual((root / source.lstrip("/")).read_bytes(), b"plain")
                    (root / output.lstrip("/")).write_bytes(b"signed")

            with patch.object(boot, "run", side_effect=run):
                boot.sign_boot_files(root, ENTRY, "gentoo", "uuid", separate_boot=False)
            for name in (*copies, "efi/EFI/BOOT/grubx64.efi"):
                self.assertEqual((root / name).read_bytes(), b"signed", name)
            self.assertEqual((root / "boot/kernel-6.18-test").stat().st_mode & 0o777, 0o644)
            self.assertEqual((root / "etc/portage/secureboot.pem").stat().st_mode & 0o777, 0o600)

    def test_configuration_does_not_follow_links(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "root"
            root.mkdir()
            (root / "etc").symlink_to(directory)
            with self.assertRaisesRegex(Refusal, "Unexpected link"):
                boot.target_file(root, "etc/default/grub", "x")


if __name__ == "__main__":
    unittest.main()
