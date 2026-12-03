#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu
export LC_ALL=C

die() { printf '%s\n' "$*" >&2; exit 1; }

case "${1:-}:$#" in
    sign:3)
        mode=$1
        fingerprint=$2
        archive=$3
        ;;
    verify:4)
        mode=$1
        keyring=$(realpath -e -- "$2") || die "Public keyring not found."
        fingerprint=$3
        archive=$4
        ;;
    *)
        die "Usage: $0 sign FINGERPRINT ARCHIVE | verify PUBLIC_KEYRING FINGERPRINT ARCHIVE"
        ;;
esac
case "$fingerprint" in ''|*[!0-9A-F]*) die "Use the full uppercase key fingerprint.";; esac
[ "${#fingerprint}" -eq 40 ] || die "Expected a 40-character OpenPGP fingerprint."

directory=$(dirname -- "$archive")
filename=$(basename -- "$archive")
case "$filename" in gentoo-installer-*.tar.gz) ;; *) die "Unrecognized archive name.";; esac
case "$filename" in *[!A-Za-z0-9._+-]*) die "Invalid archive filename.";; esac
cd "$directory"
[ -f "$filename" ] || die "Archive missing."
sum=$filename.sha256
signature=$sum.asc

verify_checksum() {
    [ -f "$sum" ] || die "Checksum file missing."
    IFS=' ' read -r hash named extra < "$sum" || die "Could not read the checksum."
    case "$hash" in ''|*[!0-9a-f]*) die "Invalid SHA-256 digest.";; esac
    [ "${#hash}" -eq 64 ] && [ "$named" = "$filename" ] &&
        [ -z "$extra" ] && [ "$(wc -c < "$sum")" -eq "$((67 + ${#filename}))" ] &&
        [ "$(cat -- "$sum")" = "$hash  $filename" ] ||
        die "Expected the single canonical checksum for $filename."
    sha256sum --strict -c -- "$sum"
}

if [ "$mode" = sign ]; then
    verify_checksum
    temporary=$(mktemp ".signature.XXXXXXXX")
    trap 'rm -f -- "$temporary"' EXIT
    trap 'exit 1' HUP INT TERM
    gpg --yes --local-user "$fingerprint" --armor --detach-sign --output "$temporary" -- "$sum"
    mv -- "$temporary" "$signature"
else
    status=$(gpgv --status-fd 1 --keyring "$keyring" -- "$signature" "$sum") ||
        die "OpenPGP signature verification failed."
    printf '%s\n' "$status" | awk -v expected="$fingerprint" '
        $1 == "[GNUPG:]" && $2 == "VALIDSIG" && $NF == expected { matched = 1 }
        END { exit !matched }
    ' || die "The signature does not match the pinned primary key."
    verify_checksum
fi
