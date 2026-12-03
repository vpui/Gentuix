#!/bin/bash
# Run manually as root in the optical-only VM described in docs/minimal.md.
set -euo pipefail

die() {
    printf '%s\n' "$*" >&2
    exit 1
}

primary=13EBBDBEDE7A12775DFDB1BABB572E0E2D182910
signer=534E4209AB49EEE1C19D96162C44695DB9F6043D
livegui_size=4319342592
livegui_label=gentoo-amd64-livegui
initial_label=Gentoo-amd64-20261101

case "${1:-}" in
    --verify|--prompt-boot|--boot-confirmed-vm|--boot-host-verified-vm) ;;
    *) die "Użycie: $0 --verify | --prompt-boot | --boot-confirmed-vm | --boot-host-verified-vm" ;;
esac
[[ $# -eq 1 && $EUID -eq 0 && $(uname -r) == 6.18.57 ]] ||
    die 'Uruchom jako root w gościu z przypiętym obrazem Minimal.'
[[ $(cat /sys/class/dmi/id/product_name) == VirtualBox ]] ||
    die 'Próba jest ograniczona do gościa VirtualBox.'
[[ $(cat /proc/cmdline) == *"root=live:CDLABEL=$initial_label "* ]] ||
    die 'Bieżące jądro nie zostało uruchomione z przypiętego obrazu Minimal.'
[[ $(cat /proc/sys/kernel/kexec_load_disabled) == 0 ]] ||
    die 'Bieżąca konfiguracja jądra wyłącza kexec.'
[[ $(cat /sys/kernel/kexec_loaded) == 0 ]] ||
    die 'W jądrze znajduje się już przygotowany obraz kexec.'
[[ -d /sys/firmware/efi ]] || die 'Próba wymaga rozruchu UEFI.'
secureboot=(/sys/firmware/efi/efivars/SecureBoot-*)
[[ ${#secureboot[@]} -eq 1 && -r ${secureboot[0]} ]] ||
    die 'Nie udało się ustalić stanu Secure Boot.'
secureboot_state=$(od -An -j4 -N1 -tu1 "${secureboot[0]}" | tr -d '[:space:]')
printf 'SecureBoot=%s\n' "$secureboot_state"
[[ $secureboot_state == 0 ]] ||
    die 'Próba wymaga gościa z Secure Boot zastanym w stanie wyłączonym.'
require_optical_guest() {
    local devices
    devices=$(lsblk -dnro TYPE) || die 'Nie udało się rozpoznać urządzeń VM.'
    [[ -n $devices ]] && awk '$0 != "loop" && $0 != "rom" { exit 1 }' <<< "$devices" ||
        die 'Gość ma urządzenie inne niż optyczne lub loop.'
}
require_optical_guest
if [[ $1 == --prompt-boot && ! -t 0 ]]; then
    die 'Potwierdzenie wymaga konsoli.'
fi

source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
metadata_dir=$source_dir
if [[ -d $source_dir/../data/bootstrap ]]; then
    metadata_dir=$source_dir/../data/bootstrap
fi
helper=$source_dir/minimal-kexec-probe
if [[ ! -x $helper ]]; then
    helper=$source_dir/../build/minimal-kexec-probe
fi
if [[ $1 != --verify && ! -x $helper ]]; then
    die 'Brakuje wykonywalnego narzędzia minimal-kexec-probe.'
fi
medium=$(readlink -e "/dev/disk/by-label/$livegui_label") ||
    die 'Brakuje drugiego nośnika optycznego LiveGUI.'
[[ $(lsblk -dnro TYPE,RO -- "$medium") == 'rom 1' ]] ||
    die 'Nośnik LiveGUI musi być urządzeniem optycznym tylko do odczytu.'

mountpoint=$(mktemp -d /run/gentoo-minimal-trial.XXXXXX)
cleanup() {
    if mountpoint -q "$mountpoint"; then
        umount -- "$mountpoint"
    fi
    rmdir -- "$mountpoint"
}
trap cleanup EXIT

if [[ $1 == --boot-host-verified-vm ]]; then
    echo 'Tryb laboratoryjny. Podpis obrazu został sprawdzony na hoście, gość sprawdza odciski plików startowych.'
else
    echo 'Sprawdzam podpis całego obrazu LiveGUI z urządzenia gościa.'
    status=$(head -c "$livegui_size" -- "$medium" |
        gpgv --status-fd 1 --keyring "$metadata_dir/gentoo-weekly.gpg" \
            "$metadata_dir/livegui.iso.asc" -) || die 'Przerwany odczyt lub błędny podpis LiveGUI.'
    awk -v primary="$primary" -v signer="$signer" '
        $1 == "[GNUPG:]" && $2 == "VALIDSIG" && $3 == signer && $NF == primary { matched = 1 }
        END { exit !matched }
    ' <<< "$status" || die 'Podpis pochodzi z innego klucza niż przypięty klucz wydania.'
    printf 'Podpis LiveGUI potwierdzony kluczem %s\n' "$signer"
fi

mount -t iso9660 -o ro,nosuid,nodev,noexec -- "$medium" "$mountpoint"
(
    cd "$mountpoint/boot"
    printf '%s\n' \
        '35a94a8810b8e297a3dbf3573e67e4b4ce3b977a6d988384c68c43f09a7a6480  gentoo' \
        'f8b518dc46c95c9e723c350cf35da9046e933f4c9a3d28866cf7472dde1d7597  gentoo.igz' |
        sha256sum --check --strict -
)

if [[ $1 == --verify ]]; then
    echo 'Weryfikacja zakończona. Gość pozostał w jądrze Minimal.'
    exit 0
fi
if [[ $1 == --prompt-boot ]]; then
    printf 'Przejście uruchomi drugie jądro i zakończy bieżącą sesję. Wpisz BOOT, aby kontynuować: '
    IFS= read -r answer && [[ $answer == BOOT ]] || die 'Anulowano. Bieżące jądro pozostało uruchomione.'
fi
require_optical_guest
"$helper" "$mountpoint"
