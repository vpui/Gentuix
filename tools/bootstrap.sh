#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# The release builder substitutes the URL, version and publisher trust anchor.
set -euo pipefail
export LC_ALL=C PATH=/usr/sbin:/usr/bin:/sbin:/bin
unset TAR_OPTIONS GZIP GNUPGHOME POSIXLY_CORRECT
umask 077

readonly release_url=@RELEASE_URL@
readonly version=@VERSION@
readonly fingerprint=@FINGERPRINT@
readonly key_data=@KEY_DATA@

fail() { printf 'Gentoo Installer: %s\n' "$*" >&2; exit 1; }
note() { printf 'Gentoo Installer: %s\n' "$*" >&2; }

local_release=
verify_only=false
install_args=()
while (($#)); do
    case "$1" in
        --from)
            [[ $# -ge 2 && -z $local_release && -n $2 ]] || fail 'Use --from DIRECTORY once.'
            local_release=$2
            shift 2 ;;
        --verify-only) verify_only=true; shift ;;
        --minimal-install|--minimal-console|--minimal-reference)
            [[ $# -ge 3 && ${#install_args[@]} -eq 0 ]] ||
                fail 'Supply one Minimal installation mode with TARGET and a workspace UUID or auto.'
            install_args=("$1" "$2" "$3")
            shift 3 ;;
        --help)
            printf 'Usage: bash gentoo-bootstrap.sh [--from DIRECTORY] [--verify-only] [MODE TARGET UUID_OR_AUTO]\nModes: --minimal-install, --minimal-reference\n'
            exit 0 ;;
        *) fail "Unknown option: $1" ;;
    esac
done

[[ $release_url == https://* && $fingerprint =~ ^[0-9A-F]{40}$ ]] ||
    fail 'Use the generated bootstrap from a signed release.'
[[ $(uname -s) == Linux && $(uname -m) == x86_64 ]] ||
    fail 'This release supports Gentoo Linux on x86-64.'
grep -Eq "^ID=(gentoo|'gentoo'|\"gentoo\")$" /etc/os-release ||
    fail 'Boot an official Gentoo Minimal or LiveGUI image.'
findmnt -rn --mountpoint /run/initramfs/live >/dev/null ||
    fail 'The Gentoo live filesystem was not found.'
[[ -z ${DISPLAY:-} || ${#install_args[@]} -eq 0 ]] ||
    fail 'Use the Minimal installation modes from the local console.'

if [[ -n ${DISPLAY:-} && $EUID -ne 0 ]]; then
    flavor=linux-x86_64
    mode=--wizard
elif [[ -n ${DISPLAY:-} ]]; then
    fail 'Run this command as the LiveGUI desktop user, without sudo.'
else
    [[ $EUID -eq 0 && -t 0 ]] ||
        fail 'On Minimal, use the local administrator console. On LiveGUI, use the desktop terminal.'
    [[ -d /sys/firmware/efi && $(cat /sys/class/dmi/id/product_name 2>/dev/null) == VirtualBox ]] ||
        fail 'The available Minimal graphics runtime requires VirtualBox with UEFI.'
    case "$(uname -r)" in
        6.18.57|6.18.65|6.18.68) ;;
        *) fail 'This runtime supports Minimal 20261101, 20261129 and 20261220. Use LiveGUI for other images.' ;;
    esac
    if ((${#install_args[@]} == 0)); then
        devices=$(lsblk -dnro TYPE) || fail 'Could not identify attached devices.'
        [[ -n $devices ]] && awk '$0 != "loop" && $0 != "rom" {exit 1}' <<< "$devices" ||
            fail 'The Minimal preview requires optical drives only. Use --minimal-install for the dedicated reference VM.'
    fi
    available=$(awk '$1 == "MemAvailable:" {print $2}' /proc/meminfo)
    [[ $available =~ ^[0-9]+$ && $available -ge 1835008 ]] ||
        fail 'The Minimal runtime needs at least 1792 MiB of available memory before download.'
    flavor=minimal-x86_64
    mode=--minimal-gui
fi

for tool in gpg base64 sha256sum tar df mktemp stat head; do
    command -v "$tool" >/dev/null || fail "Required tool missing: $tool."
done
if [[ -n $local_release ]]; then
    local_release=$(realpath -e -- "$local_release") || fail 'Local release directory is unavailable.'
    [[ -d $local_release ]] || fail 'Expected a local release directory.'
else
    command -v curl >/dev/null || fail 'curl is missing. Supply the release directory with --from.'
fi

work_parent=${TMPDIR:-/tmp}
if [[ $mode == --minimal-gui ]]; then work_parent=/tmp; fi
work=$(mktemp -d -- "$work_parent/gentoo-bootstrap.XXXXXXXX") || fail 'Could not create a private working directory.'
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
work=$(realpath -e -- "$work")
mount_options=$(findmnt -rn -o OPTIONS --target "$work") || fail 'Could not identify the working filesystem.'
[[ ,$mount_options, != *,noexec,* ]] ||
    fail 'The working directory is on a noexec filesystem. Use an executable working filesystem.'
mkdir -- "$work/gnupg"
printf '%s' "$key_data" | base64 --decode > "$work/publisher.gpg" ||
    fail 'The embedded publisher key is unreadable.'

get_file() {
    local name=$1 limit=$2 status code
    if [[ -n $local_release ]]; then
        [[ -f $local_release/$name && ! -L $local_release/$name ]] ||
            fail "Local release file missing: $name."
        head -c "$((limit + 1))" -- "$local_release/$name" > "$work/$name" ||
            fail "Could not stage $name. Check free space and the source medium."
    else
        # A file size limit also bounds transfers with no declared Content-Length.
        if status=$(ulimit -f "$(((limit + 1023) / 1024 + 1))"; curl --disable \
            --fail --silent --show-error --location --max-redirs 5 \
            --proto '=https' --proto-redir '=https' --connect-timeout 12 \
            --retry 2 --retry-max-time 180 --max-time 1200 --max-filesize "$limit" \
            --output "$work/$name" --write-out '%{http_code}' -- "$release_url/$name"); then
            [[ $status == 200 ]] || fail "Server returned HTTP $status for $name."
        else
            code=$?
            case "$code" in
                5|6) fail 'DNS lookup failed. Check name resolution and proxy settings.' ;;
                35|51|60|77|83|90|91) fail 'TLS verification failed. Check the system clock and trusted CA certificates.' ;;
                7|18|28|52|55|56) fail 'Could not complete the download. Check the connection and try again.' ;;
                22) fail "The release server could not serve $name (HTTP $status)." ;;
                23) fail "Could not write $name. Check free space and directory permissions." ;;
                63|153) fail "$name exceeded its maximum allowed size." ;;
                *) fail "Download of $name failed (curl $code)." ;;
            esac
        fi
    fi
    [[ $(stat -c %s -- "$work/$name") -le $limit ]] ||
        fail "$name exceeded its maximum allowed size."
}

note "Selected $flavor for $version."
get_file release.manifest 16384
get_file release.manifest.asc 16384
if ! signature=$(gpg --no-options --batch --homedir "$work/gnupg" \
    --no-default-keyring --keyring "$work/publisher.gpg" --no-auto-key-retrieve \
    --trust-model always --status-fd 1 --verify \
    "$work/release.manifest.asc" "$work/release.manifest" 2>"$work/verify.log"); then
    cat -- "$work/verify.log" >&2
    fail 'Release signature verification failed. Check the date and obtain a fresh trusted bootstrap.'
fi
awk -v expected="$fingerprint" '
    $1 == "[GNUPG:]" && $2 == "VALIDSIG" && $NF == expected {valid++}
    $1 == "[GNUPG:]" && $2 ~ /^(EXPSIG|EXPKEYSIG|REVKEYSIG|KEYEXPIRED|SIGEXPIRED|BADSIG|ERRSIG|NO_PUBKEY)$/ {bad=1}
    END {exit !(valid == 1 && !bad)}
' <<< "$signature" || fail 'The manifest is not signed by the active pinned publisher.'
note "Release manifest authenticated by publisher $fingerprint."

manifest=$work/release.manifest
{
    IFS= read -r schema && IFS= read -r release && IFS= read -r valid_until
} < "$manifest" || fail 'The signed manifest is incomplete.'
[[ $schema == gentoo-installer-bootstrap-v1 && $release == "version $version" &&
   $valid_until =~ ^valid-until\ ([0-9]{10})$ ]] ||
    fail 'Manifest schema or release version does not match this bootstrap.'
deadline=${BASH_REMATCH[1]}
now=$(date +%s)
(( now <= deadline )) || fail 'The signed release manifest has expired. Check the date and fetch an updated bootstrap.'

archive=gentoo-installer-$version-$flavor.tar.gz
entry=$(awk -v chosen="$flavor" -v prefix="gentoo-installer-$version-" '
    NR <= 3 { next }
    NF != 6 || $1 != "bundle" || $2 !~ /^(linux|minimal)-x86_64$/ ||
    $3 != prefix $2 ".tar.gz" || ++seen[$2] != 1 ||
    $4 !~ /^[1-9][0-9]*$/ || $5 !~ /^[1-9][0-9]*$/ ||
    length($4) > 9 || length($5) > 10 || length($6) != 64 || $6 !~ /^[0-9a-f]+$/ {bad=1}
    $2 == chosen { entry=$4 " " $5 " " $6 }
    END { if (bad || seen["linux-x86_64"] != 1 || NR < 4 || NR > 5) exit 1; print entry }
' "$manifest") || fail 'Invalid or missing package entry for this environment.'
[[ -n $entry ]] || fail 'This signed release does not provide a package for Gentoo Minimal. Use the official LiveGUI image.'
read -r size expanded digest <<< "$entry"
(( size <= 536870912 && expanded <= 1073741824 && expanded >= size )) ||
    fail 'The published package exceeds the supported size limits.'
reserve=$(( (size + expanded + 67108864 + 1023) / 1024 ))
free=$(df -Pk -- "$work" | awk 'END {print $4}')
[[ $free =~ ^[0-9]+$ && $free -ge $reserve ]] ||
    fail "Not enough working space in $work_parent. At least $reserve KiB is required."

get_file "$archive" "$size"
[[ $(stat -c %s -- "$work/$archive") == "$size" ]] || fail 'Package length does not match the manifest.'
printf '%s  %s\n' "$digest" "$archive" > "$work/archive.sha256"
(cd "$work" && sha256sum --strict -c archive.sha256) || fail 'Package SHA-256 verification failed.'
tar --extract --gzip --no-same-owner --no-same-permissions \
    --file "$work/$archive" --directory "$work" || fail 'Could not extract the verified package.'
package=$work/${archive%.tar.gz}
[[ -x $package/gentoo-installer && $(cat -- "$package/VERSION") == "$version" ]] ||
    fail 'The verified package has an unexpected layout or version.'
(cd "$package" && sha256sum --strict -c MANIFEST.sha256 >/dev/null) ||
    fail 'Extracted package verification failed.'
rm -- "$work/$archive"
note "Verified publisher, release and package for $flavor."
if [[ $verify_only == true ]]; then
    if ((${#install_args[@]})); then
        check_args=()
        if [[ ${install_args[0]} != --minimal-install ]]; then check_args=(--prepare-console); fi
        python3 -EsB "$package/tools/minimal-reference.py" check "${install_args[@]:1}" "${check_args[@]}"
    elif [[ $mode == --minimal-gui ]]; then
        "$package/gentoo-installer" --minimal-gui-check
    fi
    exit 0
fi
note 'Launching the Gentoo Installer wizard.'
if ((${#install_args[@]})); then
    "$package/gentoo-installer" "${install_args[@]}"
else
    "$package/gentoo-installer" "$mode"
fi
