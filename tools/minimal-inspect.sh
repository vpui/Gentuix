#!/bin/sh
# Collect the same read-only measurements before and after the handoff.
set -eu
export LC_ALL=C

printf '== Kernel ==\n'
uname -a
cat /proc/cmdline
if [ -r /proc/config.gz ]; then
    zcat /proc/config.gz |
        grep -E '^(# )?CONFIG_(KEXEC|KEXEC_FILE|KEXEC_SIG|DRM|DRM_VMWGFX|FB_DEVICE|INPUT_EVDEV|HID_GENERIC|USB_HID|SATA_AHCI|BLK_DEV_SR|OVERLAY_FS|ISO9660_FS|SQUASHFS|E1000|SECURITY_LOCKDOWN_LSM)(=| )' ||
        true
fi
printf '== kexec and firmware ==\n'
for value in /sys/kernel/kexec_loaded /proc/sys/kernel/kexec_load_disabled /sys/kernel/security/lockdown; do
    if [ -r "$value" ]; then printf '%s = ' "$value"; cat "$value"; fi
done
for value in /sys/firmware/efi/efivars/SecureBoot-*; do
    if [ -r "$value" ]; then printf 'SecureBoot ='; od -An -j4 -N1 -tu1 "$value"; fi
done
printf '== Available tools ==\n'
for tool in kexec gpgv curl lsblk ip; do
    command -v "$tool" || printf 'missing: %s\n' "$tool"
done
printf '== Memory ==\n'
grep -E '^(MemTotal|MemAvailable):' /proc/meminfo
printf '== Storage ==\n'
lsblk -o NAME,TYPE,FSTYPE,LABEL,RO,SIZE,MOUNTPOINTS
printf '== Graphics and input ==\n'
for device in /dev/fb0 /dev/dri/card* /dev/input/event*; do
    if [ -e "$device" ]; then ls -l -- "$device"; fi
done
printf '== Network (configured) ==\n'
ip -brief link
ip -brief address
ip route show default
