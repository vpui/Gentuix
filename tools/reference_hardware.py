#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose graphics drivers and firmware for the machine that will run the installed system."""

import json
from pathlib import Path
from typing import NamedTuple

from reference_storage import Refusal, read


INTEL, AMD, NVIDIA = "0x8086", "0x1002", "0x10de"
VENDORS = {INTEL: "Intel", AMD: "AMD", NVIDIA: "NVIDIA", "0x15ad": "VMware SVGA"}
GRAPHICS_CHOICES = ("auto", "nvidia")
# PCI IDs from supported-gpus.json in NVIDIA 595.112.13. That file assigns older cards to the 580 branch.
NVIDIA_DEVICES = json.loads((Path(__file__).resolve().parents[1] / "data/nvidia-devices.json").read_text(encoding="ascii"))
NVIDIA_OLDEST = 0x1340

FIRMWARE = "=sys-kernel/linux-firmware-20261019"
MICROCODE = "=sys-firmware/intel-microcode-20261110_p20261111"
SOUND_FIRMWARE = "=sys-firmware/sof-firmware-2026.09.2"
# Disk encryption and Secure Boot use these on a real computer.
CRYPTSETUP = "=sys-fs/cryptsetup-2.8.8"
# Gentoo masks 16.1_p8, because its vendor withdrew that build.
SHIM = "=sys-boot/shim-16.1_p7"
# The desktop stage3 builds Mesa with these drivers. Keeping its VIDEO_CARDS avoids a rebuild.
OPEN_VIDEO_CARDS = "amdgpu fbdev intel nouveau radeon radeonsi vesa"


class Adapter(NamedTuple):
    vendor: str
    device: str


class HardwareProfile(NamedTuple):
    video_cards: str
    packages: tuple
    use: str
    licenses: dict
    files: frozenset
    driver: str | None = None


OPEN_LICENSES = {FIRMWARE: "linux-fw-redistributable", MICROCODE: "intel-ucode"}
OPEN = HardwareProfile(OPEN_VIDEO_CARDS, (FIRMWARE, MICROCODE, SOUND_FIRMWARE, CRYPTSETUP, SHIM), "", OPEN_LICENSES,
                       frozenset({"usr/lib/firmware", "usr/bin/cryptsetup", "usr/share/shim/BOOTX64.EFI",
                                  "usr/share/shim/mmx64.efi"}))


def nvidia_profile(version):
    driver = f"=x11-drivers/nvidia-drivers-{version}"
    return HardwareProfile(
        OPEN_VIDEO_CARDS + " nvidia", OPEN.packages + (driver,),
        # The module must follow the distribution kernel, including after later kernel updates.
        f"{driver} X dist-kernel modules tools wayland\n", {**OPEN_LICENSES, driver: "NVIDIA-2025"},
        OPEN.files | {"usr/bin/nvidia-smi"}, driver,
    )


HARDWARE_PROFILES = {
    "open": OPEN,
    "nvidia-580": nvidia_profile("580.196.11"),
    "nvidia-595": nvidia_profile("595.112.13"),
}


def required_files(name, kernel_release):
    profile = HARDWARE_PROFILES[name]
    modules = ("nvidia", "nvidia-drm") if profile.driver else ()
    return profile.files | {f"usr/lib/modules/{kernel_release}/video/{module}.ko" for module in modules}


def licenses(name):
    return " ".join(("@FREE", *HARDWARE_PROFILES[name].licenses.values())) if name else "@FREE"


def graphics_adapters(devices=Path("/sys/bus/pci/devices")):
    return [Adapter(read(device / "vendor"), read(device / "device")) for device in sorted(devices.iterdir())
            if read(device / "class").startswith("0x03")]


def reference_guest(adapters):
    return Adapter("0x15ad", "0x0405") in adapters


def nvidia_branch(adapters):
    cards = [int(adapter.device, 16) for adapter in adapters if adapter.vendor == NVIDIA]
    if not cards:
        raise Refusal("No NVIDIA graphics adapter was found. Choose the automatic drivers.")
    if min(cards) < NVIDIA_OLDEST:
        raise Refusal("This NVIDIA card is too old for the packaged drivers. Choose the automatic drivers to use nouveau.")
    supported = {int(device, 16): branch for branch, devices in NVIDIA_DEVICES.items() for device in devices}
    unlisted = sorted(set(cards) - set(supported))
    if unlisted:
        # The proprietary package blocks nouveau. An unsupported card would then have no driver.
        raise Refusal(f"The packaged NVIDIA driver does not list the card {unlisted[0]:#06x}. Choose the automatic drivers.")
    branches = {supported[card] for card in cards}
    if len(branches) != 1:
        raise Refusal("The NVIDIA cards need different driver branches. Choose the automatic drivers.")
    return branches.pop()


def select(choice, adapters, *, physical):
    """Return a hardware profile name, or None for the drivers of the reference VM."""
    if choice not in GRAPHICS_CHOICES:
        raise Refusal("Unsupported graphics driver choice.")
    if choice == "nvidia":
        return nvidia_branch(adapters)
    return "open" if physical else None


def report(adapters, *, physical):
    for adapter in adapters:
        print(f"Graphics adapter: {adapter.vendor}:{adapter.device} ({VENDORS.get(adapter.vendor, 'unknown vendor')})")
    if not adapters:
        print("Graphics adapter: none found on PCI")
    for choice in GRAPHICS_CHOICES:
        try:
            print(f"{choice}: {select(choice, adapters, physical=physical) or 'VirtualBox reference'}")
        except Refusal as refusal:
            print(f"{choice}: unavailable. {refusal}")


if __name__ == "__main__":
    found = graphics_adapters()
    report(found, physical=not reference_guest(found))
