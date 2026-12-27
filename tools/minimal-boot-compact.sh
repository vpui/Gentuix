#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
export LC_ALL=C PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077

die() { printf 'Gentoo Minimal: %s\n' "$*" >&2; exit 1; }

case "${1:-}:$#" in
    boot:1|verify:1|install:3|install-console:3) ;;
    *) die 'Użycie: minimal-boot-compact.sh boot | verify | [install | install-console] TARGET UUID_LUB_AUTO' ;;
esac
[[ $EUID -eq 0 && $(uname -m) == x86_64 ]] ||
    die 'Wymagany jest root na oficjalnym Minimal amd64.'
[[ $(cat /sys/class/dmi/id/product_name) == VirtualBox && -d /sys/firmware/efi ]] ||
    die 'Ten pakiet wymaga gościa VirtualBox z UEFI.'
tools_dir=$(cd -- "$(dirname -- "$0")" && pwd)
minimal_label=$("$tools_dir/minimal-kexec-probe" --compact-release) ||
    die 'Uruchom przypięte oficjalne Minimal 20261101, 20261129 albo 20261220.'
[[ $(cat /proc/cmdline) == *" root=live:CDLABEL=$minimal_label "* ]] ||
    die 'Brak oczekiwanej etykiety startowej Gentoo Minimal.'
medium=$(findmnt -rn --mountpoint /run/initramfs/live -o SOURCE) ||
    die 'Nie udało się potwierdzić aktywnego nośnika Minimal.'
[[ $medium =~ ^/dev/sr[0-9]+$ && $(lsblk -dnro TYPE,RO -- "$medium") == 'rom 1' &&
    $(blkid -p -s LABEL -o value -- "$medium") == "$minimal_label" ]] ||
    die 'Aktywny nośnik różni się od przypiętego ISO Minimal.'
secureboot=(/sys/firmware/efi/efivars/SecureBoot-*)
[[ ${#secureboot[@]} -eq 1 && -r ${secureboot[0]} && $(stat -c %s -- "${secureboot[0]}") -eq 5 &&
    $(od -An -j4 -N1 -tu1 "${secureboot[0]}" | tr -d '[:space:]') == 0 ]] ||
    die 'Próba wymaga gościa z potwierdzonym, zastanym stanem Secure Boot 0.'
[[ $(cat /sys/kernel/kexec_loaded) == 0 && $(cat /proc/sys/kernel/kexec_load_disabled) == 0 ]] ||
    die 'Nie można przygotować obrazu kexec w tym jądrze.'

require_optical_guest() {
    local devices
    devices=$(lsblk -dnro TYPE) || die 'Nie udało się rozpoznać urządzeń VM.'
    [[ -n $devices ]] && awk '$0 != "loop" && $0 != "rom" { exit 1 }' <<< "$devices" ||
        die 'Na czas tej kwalifikacji odłącz wszystkie dyski zapisywalne od VM.'
}
reference=()
console=()
if [[ $1 == install-console ]]; then console=(--prepare-console); fi
if [[ $1 == install* ]]; then
    workspace_uuid=$(python3 -EsB "$tools_dir/minimal-reference.py" check "$2" "$3" \
        --print-workspace-uuid "${console[@]}")
    reference=(--reference "$2" "$workspace_uuid" "${console[@]}")
else
    require_optical_guest
fi
available=$(awk '$1 == "MemAvailable:" { print $2 }' /proc/meminfo)
[[ $available =~ ^[0-9]+$ && $available -ge 1572864 ]] ||
    die 'Przed zmianą jądra wymagane jest co najmniej 1536 MiB dostępnej pamięci.'

input=$tools_dir/../data/bootstrap/compact
recipe=$input/runtime.json
kernel_pin='35a94a8810b8e297a3dbf3573e67e4b4ce3b977a6d988384c68c43f09a7a6480'
staged=$(mktemp -d /tmp/gentoo-compact.XXXXXXXX)
trap 'rm -rf -- "$staged"' EXIT
trap 'exit 1' HUP INT TERM
if [[ -f $recipe && ! -L $recipe ]]; then
    for tool in python3 localedef depmod; do
        command -v "$tool" >/dev/null || die "Brakuje narzędzia $tool w oficjalnym Minimal."
    done
    python3 -I "$tools_dir/minimal-runtime/assemble.py" "$recipe" "$tools_dir/.." "$staged" "${reference[@]}" ||
        die 'Nie udało się przygotować zweryfikowanego runtime z plików Gentoo.'
    # The assembler matches the whole kernel to the authenticated recipe before staging it.
    kernel_pin=
else
    [[ $1 != install* ]] || die 'Tryb instalacji wymaga pakietu Minimal z recepturą.'
    for name in gentoo gentoo.igz SHA256SUMS; do
        [[ -f $input/$name && ! -L $input/$name ]] ||
            die 'Brakuje małego runtime. Rozpakuj i zweryfikuj wariant pakietu minimal-x86_64.'
        # Bound reads even if the source is on removable media and changes after stat.
        case "$name" in
            gentoo) limit=33554432 ;;
            gentoo.igz) limit=268435456 ;;
            SHA256SUMS) limit=160 ;;
        esac
        head -c "$((limit + 1))" -- "$input/$name" > "$staged/$name"
        [[ $(stat -c %s -- "$staged/$name") -le $limit ]] ||
            die 'Rozmiar danych startowych przekracza dozwolony limit.'
    done
fi
(
    cd -- "$staged"
    awk -v kernel="$kernel_pin" '
        NF != 2 || length($1) != 64 || $1 !~ /^[0-9a-f]+$/ { exit 1 }
        NR == 1 && ((kernel != "" && $1 != kernel) || $2 != "gentoo") { exit 1 }
        NR == 2 && $2 != "gentoo.igz" { exit 1 }
        END { if (NR != 2) exit 1 }
    ' SHA256SUMS &&
    sha256sum --strict -c SHA256SUMS
) || die 'Kontrola małego runtime zakończyła się błędem.'
printf 'Aktywny nośnik Minimal: %s. Weryfikacja małego runtime zakończona.\n' "$medium"
[[ $1 != verify ]] || exit 0
if [[ $1 == install* ]]; then
    python3 -EsB "$tools_dir/minimal-reference.py" check "$2" "$workspace_uuid" "${console[@]}"
else
    require_optical_guest
fi
printf 'Przekazuję sterowanie do jądra graficznego. Kreator otworzy się automatycznie.\n'
"$tools_dir/minimal-kexec-probe" --compact "$staged"
