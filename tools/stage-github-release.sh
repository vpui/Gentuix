#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
set -eu
export LC_ALL=C
umask 022

fail() { printf 'Gentuix release: %s\n' "$*" >&2; exit 1; }

[ "$#" -ge 2 ] && [ "$#" -le 3 ] ||
    fail "Usage: $0 OUTPUT_DIRECTORY RELEASE_NOTES [MINIMAL_RUNTIME | --livegui-only]"
output=$(realpath -m -- "$1")
notes=$(realpath -e -- "$2") || fail 'Release notes are missing.'
[ -f "$notes" ] || fail 'Release notes must be a regular file.'
[ ! -e "$output" ] || fail 'The release output directory already exists.'

project=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cd "$project"
keyring_file=data/bootstrap/gentuix-release.gpg
fingerprint_file=data/bootstrap/gentuix-release.fingerprint
[ -f "$keyring_file" ] && [ -f "$fingerprint_file" ] ||
    fail 'The repository needs its reviewed production public key and primary fingerprint.'
git ls-files --error-unmatch "$keyring_file" "$fingerprint_file" >/dev/null 2>&1 ||
    fail 'Commit the reviewed production trust anchor before staging a release.'
git diff --quiet && git diff --cached --quiet ||
    fail 'Use an unmodified checkout of the intended release commit.'
revision=$(git rev-parse --verify HEAD)
version=$(git show "$revision:VERSION")
case "$version" in ''|*[!0-9A-Za-z.+-]*) fail 'Invalid VERSION.';; esac
fingerprint=$(git show "$revision:$fingerprint_file")
case "$fingerprint" in ''|*[!0-9A-F]*) fail 'Expected an uppercase OpenPGP fingerprint.';; esac
[ "${#fingerprint}" -eq 40 ] || fail 'Expected the full production primary fingerprint.'
case "$fingerprint" in
    C772C05D3B1951BDC1CBB0697528833339999055|BA4225F0ACCD65957FDB399FD8F0C4E79B1269C6|\
    04671C9E01791F128C0A2A3D8D66DAA5B94A4FDF|50D21E913B6205F3AE1C4D8B722A39BBCB4E34A0)
        fail 'The local QA key cannot sign a public Gentuix release.' ;;
esac

mkdir -p -- "$(dirname -- "$output")"
temporary=$(mktemp -d -- "$(dirname -- "$output")/.gentuix-release.XXXXXXXX")
trap 'rm -rf -- "$temporary"' EXIT
trap 'exit 1' HUP INT TERM
stage=$temporary/assets
checkout=$temporary/checkout
mkdir -- "$checkout"
git archive --format=tar --output="$temporary/checkout.tar" "$revision"
tar -xf "$temporary/checkout.tar" -C "$checkout"
keyring=$checkout/$keyring_file
if [ "${3:-}" = --livegui-only ]; then
    set -- --livegui-only
    make -C "$checkout" bundle source-bundle
else
    runtime=$(realpath -e -- "${3:-$project/build/minimal-recipe}") ||
        fail 'The verified Gentoo Minimal recipe directory is missing.'
    [ -f "$runtime/runtime.json" ] || fail 'Public Minimal packages require a verified Gentoo ISO range recipe.'
    set --
    make -C "$checkout" bundle minimal-bundle source-bundle MINIMAL_RUNTIME="$runtime"
fi
archives=$checkout/dist
source_archive=gentoo-installer-$version-source.tar.gz
(cd "$archives" && sha256sum --strict -c "$source_archive.sha256") ||
    fail 'The corresponding source archive failed verification.'
python3 "$checkout/tools/build-bootstrap.py" \
    --release-url "https://github.com/vpui/Gentuix/releases/download/v$version" \
    --archives "$archives" --fingerprint "$fingerprint" --output "$stage" "$@"
install -m 644 "$archives/$source_archive" "$stage/"
install -m 644 "$notes" "$stage/RELEASE-NOTES.md"
install -m 644 "$keyring" "$stage/gentuix-release.gpg"
printf '%s\n' "$revision" > "$stage/SOURCE-COMMIT"
(
    cd "$stage"
    sha256sum -- *.tar.gz gentoo-bootstrap.sh gentoo-bootstrap.sh.sha256 \
        release.manifest release.manifest.asc gentuix-release.gpg \
        SOURCE-COMMIT RELEASE-NOTES.md command.txt > SHA256SUMS
    gpg --batch --local-user "$fingerprint" --armor --detach-sign -- SHA256SUMS
    sha256sum --strict -c SHA256SUMS
    status=$(gpgv --status-fd 1 --keyring "$keyring" -- SHA256SUMS.asc SHA256SUMS)
    printf '%s\n' "$status" | awk -v expected="$fingerprint" '
        $1 == "[GNUPG:]" && $2 == "VALIDSIG" && $NF == expected {valid=1}
        END {exit !valid}
    '
)
mv -T -- "$stage" "$output"
printf 'Staged signed release v%s at %s\n' "$version" "$output"
