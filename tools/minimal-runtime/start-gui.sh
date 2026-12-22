#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
umask 022

root=/opt/gentoo-compact/root
uid=1000
gid=100
auth=/tmp/installer-auth
display=:0
xpid=

exec 8>/run/gentoo-compact.lock
flock -n 8 || { echo 'The compact wizard is already starting or running.'; exit 1; }

cleanup() {
    if [ -n "$xpid" ]; then
        kill "$xpid" 2>/dev/null || :
        wait "$xpid" || :
    fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

modprobe vmwgfx
udevadm settle --timeout=10
[ -c /dev/dri/card0 ] || { echo 'No DRM device for Xorg.'; exit 1; }
# Give the chroot its own root entry in /proc/self/mountinfo.
mount --bind "$root" "$root"
# These mounts exist only in this launcher and its children.
mount --rbind /dev "$root/dev"
for system_directory in proc sys run/udev; do
    mount --bind "/$system_directory" "$root/$system_directory"
    mount -o remount,bind,ro "$root/$system_directory"
done
mount -t tmpfs -o mode=1777,nosuid,nodev tmpfs "$root/tmp"

reference=/opt/gentoo-compact/reference
if [ -f "$reference/settings.json" ]; then
    socket=/run/gentoo-installer/wizard.sock
    mkdir -m 0755 /run/gentoo-installer
    mkdir "$root/run/gentuix-workspace"
    (umask 077; exec python3 -EsB "$reference/tools/minimal-reference.py" serve) \
        </dev/null >/run/gentuix-reference.log 2>&1 &
    worker=$!
    for attempt in $(seq 1 30); do
        kill -0 "$worker" || break
        [ ! -S "$socket" ] || break
        sleep 1
    done
    [ -S "$socket" ] || { echo 'The reference worker did not start. See /run/gentuix-reference.log.'; exit 1; }
    mkdir "$root/run/gentoo-installer"
    mount --bind /run/gentoo-installer "$root/run/gentoo-installer"
    mount -o remount,bind,ro "$root/run/gentoo-installer"
fi

if [ -d /run/NetworkManager ]; then
    # Bind the directory so atomic resolver updates remain visible in the chroot.
    mount --bind /run/NetworkManager "$root/run/NetworkManager"
    mount -o remount,bind,ro "$root/run/NetworkManager"
fi

cookie=$(od -An -N16 -tx1 /dev/urandom | tr -d '[:space:]')
[ "${#cookie}" -eq 32 ]
(
    umask 077
    printf 'add %s MIT-MAGIC-COOKIE-1 %s\n' "$display" "$cookie" |
        chroot "$root" /usr/bin/xauth -q -f "$auth" source -
)
unset cookie
chown "$uid:$gid" "$root$auth"

chroot "$root" /usr/bin/Xorg "$display" vt8 -nolisten tcp -noreset \
    -auth "$auth" -config /etc/X11/installer.conf -logfile /var/log/Xorg.log &
xpid=$!
for attempt in $(seq 1 15); do
    kill -0 "$xpid" || exit 1
    if DISPLAY="$display" XAUTHORITY="$auth" chroot "$root" /usr/bin/xset q >/dev/null 2>&1; then
        printf 'GRAPHICS_READY display=%s attempt=%s\n' "$display" "$attempt"
        break
    fi
    sleep 1
done
DISPLAY="$display" XAUTHORITY="$auth" chroot "$root" /usr/bin/xset q >/dev/null

chroot --userspec="$uid:$gid" --groups="$gid" "$root" \
    /usr/bin/env HOME=/home/installer USER=installer LOGNAME=installer TMPDIR=/tmp \
    DISPLAY="$display" XAUTHORITY="$auth" GDK_BACKEND=x11 LC_ALL=C.UTF-8 \
    GENTOO_INSTALLER_DATA=/opt/gentoo-installer/data GENTOO_INSTALLER_COMPACT_GUI=1 \
    /opt/gentoo-installer/bin/installer-wizard
