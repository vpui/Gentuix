#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose graphics drivers and firmware for the machine that will run the installed system."""

from pathlib import Path
from typing import NamedTuple

from reference_storage import Refusal, read


INTEL, AMD, NVIDIA = "0x8086", "0x1002", "0x10de"
VENDORS = {INTEL: "Intel", AMD: "AMD", NVIDIA: "NVIDIA", "0x15ad": "VMware SVGA"}
GRAPHICS_CHOICES = ("auto", "nvidia")
# Boundaries follow the chip names in pci.ids. Maxwell starts at 0x1340 and Turing at 0x1e02.
NVIDIA_580_FIRST, NVIDIA_595_FIRST = 0x1340, 0x1E00

FIRMWARE = "=sys-kernel/linux-firmware-20261019"
MICROCODE = "=sys-firmware/intel-microcode-20260925_p20260925"
SOUND_FIRMWARE = "=sys-firmware/sof-firmware-2026.09.2"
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
OPEN = HardwareProfile(OPEN_VIDEO_CARDS, (FIRMWARE, MICROCODE, SOUND_FIRMWARE), "", OPEN_LICENSES,
                       frozenset({"usr/lib/firmware"}))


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
    "nvidia-580": nvidia_profile("580.196.07"),
    "nvidia-595": nvidia_profile("595.112.07-r2"),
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
    if min(cards) < NVIDIA_580_FIRST:
        raise Refusal("This NVIDIA card is too old for the packaged drivers. Choose the automatic drivers to use nouveau.")
    branches = {"nvidia-595" if card >= NVIDIA_595_FIRST else "nvidia-580" for card in cards}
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
