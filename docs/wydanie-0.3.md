# Gentoo Installer 0.3.0 – lokalny etap testowy

## Przegląd stanu

| Obszar | Stan | Dowód lub warunek odbioru |
| --- | --- | --- |
| Kreator C i GTK 3 | Wersja 0.3.0-wizard-dev sprawdzona w VirtualBox na Gentoo LiveGUI 20260913. | Osiem kroków i wspólny model widoków, PL/EN, inwentarz, walidacja szkicu i eksport. Testy obejmują import preferencji, odrzucenie błędnego JSON, zachowanie ustawień, fokus i przewijanie. [Próba 0.3.0](livegui-030.md) |
| Katalog pulpitów i opcje eksperckie | Częściowo zaimplementowane. | Rejestr przedstawia dostępnych kandydatów i ich ograniczenia. Formularz udostępnia wiele wyborów do walidacji i eksportu. Wykonawca ma jedną konfigurację referencyjną. [Katalog funkcji](katalog.md) |
| Przygotowanie pakietów i wykonawca | Konfiguracja konsolowa sprawdzona w VirtualBox. | Portage, potwierdzony plan schematu 2, zapis na wybranym VDI, start bez ISO, logowanie i sieć. W VM odrzucono szkic 0.2.0, dysk 128 MiB i próbę wyboru zamontowanego dysku roboczego. |
| Instalacja z kreatora | Sprawdzona dla wariantu referencyjnego Hyprlanda w VirtualBox. | LiveGUI, zatwierdzenie w GTK, zapis na osobnym VDI, niezmienny dysk kontrolny, dwa rozruchy bez ISO oraz logowanie i HTTPS. [Procedura i wynik](kreator-instalacja.md). |
| Hyprland i inne pulpity | Rozruch i podstawowa sesja Hyprlanda sprawdzone w VirtualBox. Pozostałe profile według katalogu. | VMSVGA bez 3D, SDDM i UWSM. Sprawdzono graficzną autoryzację, ton testowy audio, FileChooser i ScreenCast. Dalsza kwalifikacja obejmuje inne warianty i sprzęt. [Profil Hyprland](hyprland.md) · [Próba Hyprlanda w VM](hyprland-vm.md) |
| Odzyskiwanie | Częściowo zaimplementowane. | Dziennik i blokadę ponowienia sprawdzono po przerwaniu zapisu oraz restarcie VirtualBox. Automatyczne wznowienie wymaga ustalenia rzeczywistego stanu urządzeń. [Próby awarii](awarie-instalacji.md) |
| Dystrybucja | Zaimplementowane lokalne budowanie i manifest SHA-256. | Archiwum wymaga jawnie zgodnych zależności. Podpis wydania, pełna identyfikacja licencji i niezależna kwalifikacja dystrybucji pozostają otwarte. |

## Macierz najbliższych prób

[Raport kwalifikacji](kwalifikacja-0.3.md) przypisuje wyniki do konkretnych obrazów, pakietów i wariantów. Prototypy i plany mają osobną część raportu.

| Środowisko i architektura | Firmware, stage3, init | Sesja, GPU i logowanie | Pakiety i dysk | Język i wejście | Status |
| --- | --- | --- | --- | --- | --- |
| LiveGUI 20260913, VirtualBox amd64 | UEFI, bieżąca sesja KDE LiveGUI | XWayland i VMSVGA, użytkownik live bez eskalacji | Kreator, szkic i tryb diagnostyczny | PL/EN interfejsu, skala 100% i 125% | Sprawdzono start, import i test widżetów `0.3.0-rc2-local`. [Macierz kwalifikacji](kwalifikacja-0.3.md) |
| Minimal 20261101, VirtualBox amd64 | UEFI, bez Secure Boot, przypięty stage3 20261122, Gentoo 23.0 desktop/systemd, glibc | System bez pulpitu, lokalne konto w konsoli, VMSVGA | Preferowane binarki, stable i @FREE, dedykowany dysk 32 GiB, GPT/ESP/ext4 i GRUB EFI | Sprawdzono `pl_PL.UTF-8`, `pl`, `Europe/Warsaw` oraz `en_US.UTF-8`, `us`, `UTC`. | W obu przypadkach potwierdzono rozruch, ponowne logowanie, sudo i Ethernet. W EN sprawdzono zmianę domyślnego celu systemd. [Raport](kwalifikacja-0.3.md#konsola-en-i-poprawka-rozruchu) |
| Minimal 20261101, QEMU amd64 | UEFI, reszta jak w konfiguracji referencyjnej | Konsola na Virtio GPU | Odrębny, jednorazowy dysk VM | Jak w konfiguracji referencyjnej | Eksperymentalna. Potrzebna pełna próba QEMU i jego topologii. |
| Minimal 20261101, VirtualBox amd64 | UEFI bez Secure Boot, glibc, systemd | Hyprland 0.57.2, VMSVGA bez 3D, SDDM, UWSM i logind | Preferowane binarki, stable i @FREE z wyjątkami dla wskazanych pakietów, przypięte hyproverlay. Dedykowany VDI 40 GiB, GPT/ESP/ext4. | `pl_PL.UTF-8`, XKB `pl,us`, Noto Sans. | Rozruch bez ISO, logowanie, polkit GTK, odtwarzanie i nagranie cyfrowego sygnału, wybór pliku i udostępnianie monitora sprawdzone w VirtualBox. Jedna próba miękkiego restartu zakończyła się awarią PID 1. [Próba Hyprlanda w VM](hyprland-vm.md) |
| LiveGUI 20260913, VirtualBox amd64 | UEFI bez Secure Boot, glibc, systemd, przypięty stage3 20261122 | Kreator GTK w KDE/XWayland, Hyprland 0.57.2 po instalacji, VMSVGA bez 3D, SDDM i UWSM | Preferowane binarki z zatwierdzonymi wyjątkami, dedykowany VDI 40 GiB, GPT/ESP/ext4 | Polski interfejs, angielski system i polskie formaty od pierwszego startu RC2, `pl`, `us,pl` i `UTC`. | `0.3.0-rc2-local` przeszedł zapis z kreatora, ochronę dysku kontrolnego, dwa rozruchy i logowania z VDI, sondę sesji i graficzne uwierzytelnienie. [Raport](kwalifikacja-0.3.md#hyprland-en-od-zatwierdzenia-w-gtk-do-logowania) |
| LiveGUI, amd64 | UEFI, glibc, systemd | Hyprland 0.57.2, QEMU Virtio GPU z virgl, PAM, logind i kandydat UWSM | Gentoo i przypięte hyproverlay. GPT/ESP/ext4. | Locale systemu, XKB, fonty i IME jako odrębne wybory | Zaplanowana. Wymaga osobnego rozwiązania i próby z Virtio. |
| Minimal 20261101 i 20261129, natywny start GUI w VirtualBox | UEFI, jądra 6.18.57 i 6.18.65 z ISO | GTK wymaga sesji X11/XWayland, diagnostyka `--fb` wymaga `/dev/fb0` | Próba 20261129 bez dysku twardego | Konsola lokalna i evdev | Bezpośrednia grafika zablokowana. W 0.3.0-wizard-dev `--probe` działa na 20261129. [Raport Minimal](minimal.md) |

OpenRC, BIOS, Secure Boot, Btrfs, instalacja obok istniejącego systemu, szyfrowanie, LVM, RAID, dodatkowe GPU i pozostałe pulpity pozostają w katalogu prac. Dla sprzętu fizycznego nie zebrano wyników tej wersji.

## Wyniki próby z 1 grudnia 2026

- Poprzedni `rootfs.tar.zst` zatrzymał się na 1 167 441 920 bajtach. `zstd --test` zgłosił `premature end`. Przy ponowieniu ext4 miał 25 GiB wolnego miejsca, a pod katalogiem przygotowanego systemu nie było aktywnych montowań. Sprawdziłem podpis stage3, sumy przypiętego drzewa i kernela oraz zgodność 23 zapisanych transakcji Portage z bazą zainstalowanych pakietów, łącznie z identyfikatorami buildów. Katalog roboczy wykorzystałem w kontrolowanej próbie ponowienia archiwizacji.
- Nowe archiwum ma 1 837 934 446 bajtów i SHA-256 `2f6172633df2d38aa5263d598ff2cc53f8b1ba3aecdb4e49af4f12491096cb46`. Plan zawiera 575 pakietów, w tym 552 ze stage3, 20 binarnych i 3 transakcje ebuild. Dla drzewa systemu o rozmiarze 6 201 090 048 bajtów obliczony próg dysku wyniósł 8 889 638 912 bajtów.
- Pierwsza instalacja w VirtualBox 7.2.22r175245 uruchomiła kernel `6.18.65-gentoo-dist-bin` z samego docelowego VDI. Sprawdziłem ponowne logowanie po restarcie i `sudo`. W próbie sieci `systemd-networkd` zgłaszał błąd podczas startu DHCPv4. Ślad wywołań wykazał `ENOENT` dla `/etc/machine-id`. Po utworzeniu identyfikatora i przywróceniu pierwotnego `DHCP=yes` Ethernet uzyskał adres, trasę, DNS i dostęp HTTPS. Wykonawca zapisuje teraz odrębny identyfikator w systemie docelowym. [Dokumentacja systemd](https://www.freedesktop.org/software/systemd/man/latest/machine-id.html).
- Poprawiony wykonawca zainstalował Gentoo na drugim, pustym VDI. Do testu rozruchu przypięty był wyłącznie ten VDI o pojemności 32 GiB. System uruchomił się dwukrotnie z ext4, a `vmadmin` po obu startach przeszedł logowanie i uwierzytelnienie przez `sudo`. `systemd-networkd` przydzielił adres IPv4 i trasę z DHCP, a DNS i HTTPS działały. Dysk kontrolny zachował pełną sumę SHA-256 po obu instalacjach. [Zapis pomiarów](reference-030-vm.txt)
- Sieć sprawdzono na wirtualnej karcie Ethernet z NAT. Wi-Fi, sprzęt fizyczny, QEMU, pozostałe systemy rozruchu oraz sesje graficzne mają osobne kryteria odbioru.

## Próba referencyjna w VM

Próba używa oficjalnego Minimal `install-amd64-minimal-20261101T164556Z.iso` na pierwszym napędzie. Drugi napęd ma tylko do odczytu pięć materiałów. Przed pierwszym zapisem wymaga się zakończonego przygotowania i weryfikacji.

| Plik | Identyfikacja |
| --- | --- |
| `stage3-amd64-desktop-systemd-20261122T164601Z.tar.xz` | Oficjalny stage3 amd64, SHA-256 `485ec8772638adaaa33306811df45dc5175d276c89ed910861f87a7257d0389e`. |
| Plik `.DIGESTS` stage3 | Podpis Gentoo Release Engineering dla klucza `13EBBDBEDE7A12775DFDB1BABB572E0E2D182910`. [Oficjalny DIGESTS](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261122T164601Z/stage3-amd64-desktop-systemd-20261122T164601Z.tar.xz.DIGESTS) |
| `gentoo-release.gpg` | Binarne klucze publiczne Gentoo. [Podpisy Gentoo](https://www.gentoo.org/downloads/signatures/) |
| `portage-0695056.tar.gz` | `git archive --format=tar 06950562eaa70c506f4058308c71f2f24010aba4 \| gzip -n`. SHA-256 przypięty w preparerze. Commit zweryfikowany kluczem Gentoo Repository Mirrors `EF9538C9E8E64311A52CDEDFA13D0EF1914E7A72`. [Rewizja Gentoo](https://github.com/gentoo-mirror/gentoo/tree/06950562eaa70c506f4058308c71f2f24010aba4) |
| `gentoo-kernel-6.18.65-1.amd64.gpkg.tar` | Oficjalny artefakt Gentoo Distribution Kernel. SHA-512 z pliku Manifest przypiętej rewizji. |

Na hoście można utworzyć dodatkowe ISO narzędziem `xorriso -as mkisofs -R -V GI_SOURCES -o sources.iso katalog-z-materialami`. Pięć plików z tabeli powinno znaleźć się bezpośrednio w tym katalogu. [Stage3 i podpisane metadane](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261122T164601Z/) · [Katalog pakietów kernela](https://distfiles.gentoo.org/pub/proj/dist-kernel/binpkg/amd64/6.18/) · [Gentoo Mirrors](https://www.gentoo.org/downloads/mirrors/).

VM używa UEFI, 2304 MiB RAM, dwóch vCPU i NAT. Zawiera odrębny dysk roboczy ext4 40 GiB, docelowy 32 GiB i kontrolny 128 MiB. W oficjalnym Minimal sprawdź `lsblk -o NAME,SIZE,FSTYPE,TYPE,MOUNTPOINTS` i `ls -l /dev/disk/by-id`. Zamontuj istniejący, dedykowany roboczy ext4 pod `/mnt/gi-work`, a płytę materiałów pod `/mnt/gi-media` tylko do odczytu. Narzędzia z pakietu skopiuj do katalogu administratora. Wymagane są Python 3.12 lub nowszy, GNU tar, zstd, gpg/gpgv, util-linux, udev, dosfstools i e2fsprogs. Przygotowanie potrzebuje co najmniej 20 GiB wolnego miejsca na dysku roboczym, 1536 MiB RAM, czasu zgodnego z TLS oraz działającego dostępu do binhosta.

Przygotowanie zapisuje archiwum jako `rootfs.tar.zst.partial`. Plik uzyskuje nazwę `rootfs.tar.zst` po teście strumienia zstd i wyliczeniu SHA-256. Manifest pojawia się po ukończeniu tego etapu. Przed zapisem program mierzy rozmiar drzewa systemu i sprawdza zapas na roboczym ext4. Zatrzymanie procesu po rozpoczęciu kompresji może pozostawić plik `.partial` do diagnostyki.

```sh
m=/mnt/gi-media
w=/mnt/gi-work
stage=stage3-amd64-desktop-systemd-20261122T164601Z.tar.xz
python3 tools/prepare-reference.py --workspace "$w" --stage3 "$m/$stage" \
    --digests "$m/$stage.DIGESTS" --keyring "$m/gentoo-release.gpg" \
    --repo-archive "$m/portage-0695056.tar.gz" \
    --kernel-artifact "$m/gentoo-kernel-6.18.65-1.amd64.gpkg.tar"
```

Po otrzymaniu manifestu wynikowego ustaw `GENTOO_VM_TARGET` na weryfikowaną ścieżkę `/dev/disk/by-id/` jednorazowego celu. Weryfikator zbiera serial lub WWN, topologię, rozmiar, numer urządzenia i bieżące metadane dysku.

```sh
python3 tools/install-reference.py probe --workspace "$w" --target "$GENTOO_VM_TARGET"
python3 tools/install-reference.py plan --workspace "$w" --target "$GENTOO_VM_TARGET"
less "$w/install-plan.json"
python3 tools/install-reference.py apply --workspace "$w" --target "$GENTOO_VM_TARGET"
```

Do próby zapisu użyj wyłącznie przeznaczonego do tego obrazu VM. Potwierdzenie obejmuje skrót planu wyświetlony przez wykonawcę. Wprowadź tymczasowe hasło testowe w oddzielnym prompcie. Po ukończeniu odłącz oba ISO i pozostałe dyski. Sprawdź rozruch, dwa logowania, źródło montowania `/`, konto i sudo, zapisaną strefę oraz DHCP i DNS. Porównaj skrót całego kontrolnego VDI odczytanego jako urządzenie gościa przed i po próbie.

Przy błędzie zachowaj `prepare.log` lub `journal-*.jsonl` z katalogu roboczego i ustal faktyczny stan urządzeń. Przygotowanie po błędzie może wystartować w nowym katalogu i ponownie zweryfikować wejścia. Opcja `--binary-cache-from` przyjmuje katalog jednego z wcześniejszych podejść z tego samego woluminu roboczego. Skopiowane pakiety ponownie przechodzą kontrole Portage. Po przerwanym etapie dyskowym obejrzyj dziennik, tablicę partycji i montowania przed podjęciem następnej próby.

Archiwum lokalne zawiera plik OFL dla dołączonego fontu Liberation Sans. GTK 3, GLib, json-c i Xlib pochodzą z systemu live. Przed publicznym wydaniem trzeba uzupełnić licencję kodu projektu i obowiązki dystrybucji statycznie dołączonej biblioteki C w programie framebuffer.

## Kryteria kolejnych konfiguracji

- Dodać do procesu graficznego przygotowanie materiałów od etapu pobrania i rozwiązania Portage. Obecna ścieżka weryfikuje zestaw przygotowany na wydzielonym ext4.
- Domknąć pełny odbiór Hyprlanda i kwalifikację pochodzenia materiałów do dystrybucji. Powtórzyć kwalifikację dla kolejnych pulpitów według [katalogu](katalog.md).

