#!/bin/sh
set -eu

[ "$#" -eq 1 ] || { printf '%s\n' 'Usage: sh livegui-smoke.sh MOUNTED_TEST_CD'; exit 2; }
[ "$(id -u)" -ne 0 ] || { printf '%s\n' 'Run as the LiveGUI session user.'; exit 2; }
[ -n "${DISPLAY:-}" ] || { printf '%s\n' 'Run from a terminal in the LiveGUI desktop.'; exit 2; }

cd -- "$1"
media=$(pwd -P)
set -- "$media"/gentoo-installer-*-linux-x86_64.tar.gz
[ "$#" -eq 1 ] && [ -f "$1" ] || {
    printf '%s\n' 'The test CD must contain exactly one Gentoo Installer archive.' >&2
    exit 2
}
archive=${1##*/}
package=${archive%.tar.gz}
sha256sum -c "$archive.sha256"
umask 077
work=$(mktemp -d /tmp/gentoo-smoke-030.XXXXXXXX)
cd -- "$work"
tar -xf "$media/$package.tar.gz"
cat >draft.json <<'EOF'
{
  "schema_version": 1,
  "state": "draft",
  "confirmation": {"accepted": true},
  "dependency_resolution": {"complete": true},
  "resolved_artifacts": {"complete": true},
  "requested_config": {
    "installer_language": "en",
    "view_level": "expert",
    "text_scale": "125",
    "desktop_profile": "hyprland",
    "init": "systemd",
    "hostname": "smoke-livegui-030",
    "system_language": "en_US.UTF-8",
    "regional_formats": "pl_PL.UTF-8",
    "graphical_keymaps": "pl,us",
    "target_disk": "sda",
    "stability": "per_package",
    "build_parameters": "-O2 -pipe"
  }
}
EOF
chmod 400 draft.json
cd -- "$package"
sha256sum -c MANIFEST.sha256

printf '\nSelect this draft in the wizard: %s/draft.json\n' "$work"
printf 'Guest telemetry: %s/guest.txt\n' "$work"
{
    uname -srmo
    id
    lsblk -o NAME,TYPE,SIZE,RO,RM,MOUNTPOINTS
    if [ -r /sys/kernel/security/lsm ]; then
        cat /sys/kernel/security/lsm
    fi
    ls -l "$work/draft.json"
    sha256sum "$work/draft.json"
} | tee "$work/guest.txt"

# Connect the installed wizard to a logging pipe, as it drops writable file
# descriptors inherited on stdout or stderr. The status file retains its PID.
mkfifo wizard.log.pipe
tee "$work/wizard.txt" <wizard.log.pipe &
collector=$!
./gentoo-installer --wizard >wizard.log.pipe 2>&1 &
wizard=$!
printf 'Wizard PID: %s\n' "$wizard" | tee -a "$work/guest.txt"
attempt=0
while [ "$attempt" -lt 15 ] && kill -0 "$wizard" 2>/dev/null; do
    if grep -q '^Name:[[:space:]]*installer-wizar$' "/proc/$wizard/status" 2>/dev/null &&
       grep -q '^Seccomp:[[:space:]]*2$' "/proc/$wizard/status" 2>/dev/null; then
        grep -E '^(Name|Uid|Gid|Groups|CapInh|CapPrm|CapEff|CapAmb|NoNewPrivs|Seccomp):' "/proc/$wizard/status" |
            tee -a "$work/guest.txt"
        break
    fi
    attempt=$((attempt + 1))
    sleep 1
done

status=0
wait "$wizard" || status=$?
wait "$collector"
rm wizard.log.pipe
printf 'Wizard exit code: %s\n' "$status" | tee -a "$work/guest.txt"
sha256sum "$work/draft.json" | tee -a "$work/guest.txt"
exit "$status"
