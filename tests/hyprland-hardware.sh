#!/bin/bash
# Build, install and boot Hyprland for real graphics on a disposable machine with KVM. Results go to OUTPUT.
set -euo pipefail
source=$(cd "$(dirname "$0")/.." && pwd); work=$1; output=$2
[ "$(id -u)" = 0 ] && [ -d "$work" ] || { echo "usage: hyprland-hardware.sh DIRECTORY OUTPUT, as root" >&2; exit 2; }
mkdir -p "$output" "$work/mnt" "$work/target"
truncate -s 45G "$work/workspace.img"; mkfs.ext4 -q -F "$work/workspace.img"; mount -o loop "$work/workspace.img" "$work/mnt"
chmod 700 "$work/mnt"
finish() {
    cp "$work"/mnt/reference-*/prepare.log "$output/" 2>/dev/null || true
    cp "$work"/mnt/prepared-hyprland-*.json "$output/" 2>/dev/null || true
    chmod -R a+rX "$output"
}
trap finish EXIT
run() { python3 -EsB "$source/tests/hyprland-hardware.py" "$@"; }
time run prepare "$work/mnt"
rm -rf --one-file-system "$work"/mnt/reference-*/root "$work/mnt/reference-sources"
truncate -s 24G "$work/disk.img"
device=$(losetup --find --show --partscan "$work/disk.img")
run install "$work/mnt" "$device"
udevadm settle
mount "${device}p2" "$work/target"; run report "$work/target"; umount "$work/target"
losetup --detach "$device"; sync
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars.fd"
timeout 600 qemu-system-x86_64 -machine q35,accel=kvm -cpu host -smp 4 -m 6144 -display none -vga std -no-reboot \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive if=pflash,format=raw,file="$work/vars.fd" \
    -drive if=none,id=disk,format=raw,cache=unsafe,file="$work/disk.img" -device nvme,drive=disk,serial=TEST0001 \
    -audiodev none,id=sound -device intel-hda -device hda-duplex,audiodev=sound \
    -netdev user,id=net -device e1000e,netdev=net \
    -serial "file:$output/serial.log" -monitor "unix:$work/monitor,server,nowait" &
emulator=$!
for _ in $(seq 100); do
    sleep 5; grep -q REPORT-END "$output/serial.log" && break; kill -0 $emulator 2>/dev/null || break
done
printf 'screendump %s/screen.ppm\n' "$work" | socat - "UNIX-CONNECT:$work/monitor" >/dev/null; sleep 3
convert "$work/screen.ppm" "$output/screen.png" || true
printf 'system_powerdown\n' | socat - "UNIX-CONNECT:$work/monitor" >/dev/null || true
wait $emulator || true
sed -n '/REPORT-START/,/REPORT-END/p' "$output/serial.log" | tee "$output/report.txt"
tr -d '\r' < "$output/report.txt" > "$output/summary.tmp"
grep -E '^(PASS|FAIL|[0-9]+ probe|hardware keys|layers|windows|failed units|system)' "$output/summary.tmp" > "$output/summary.txt"
rm "$output/summary.tmp"
grep -q '^0 probe failures' "$output/summary.txt"
grep -q '^failed units: 0$' "$output/summary.txt"
grep -q '^layers:.*waybar' "$output/summary.txt"
grep -q '^windows:.*foot' "$output/summary.txt"
