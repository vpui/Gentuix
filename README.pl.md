# Gentuix

Projekt docelowo instaluje i konfiguruje Gentoo od wyboru systemu, języków i sprzętu aż do pierwszego logowania z dysku. Jeden model danych obejmuje stage3, profil i init, Portage, storage, rozruch, konta, usługi oraz środowisko pracy. Hyprland jest priorytetowym profilem graficznym. Katalog przewiduje też KDE Plasma, GNOME, Xfce, LXQt, Cinnamon, MATE, Sway, i3 i system bez pulpitu.

[Siedem priorytetów pełnego wydania](docs/wydanie-0.3.1.md#priorytety-pełnego-wydania) określa kolejność prac i kryteria odbioru.

## [Wydanie testowe Gentuix v0.3.2-dev.28](https://github.com/vpui/Gentuix/releases/tag/v0.3.2-dev.28)

Kreator obsługuje brak pliku `/proc/swaps` i blokuje instalację, gdy nie można ustalić, czy dysk jest używany. Na nowym koncie LXQt skrót Super+E otwiera katalog domowy.

**Używaj osobnego dysku testowego.** Zatwierdzenie instalacji usuwa całą zawartość wybranego dysku. [Przygotowanie maszyny wirtualnej](docs/kreator-instalacja.md)

Kreator przechodzi przez osiem kroków i tworzy szkic JSON ze statusem profilu, wejściami do rozwiązania Portage, opisem celu i wynikami walidacji. Widoki Zalecany, Konfigurowany i Ekspercki odsłaniają kolejne opcje w tej samej konfiguracji. W każdym kroku można wyszukać widoczne ustawienia i przywrócić wartości domyślne. Profil środowiska dotyczy systemu docelowego. Kreator uruchamia się w bieżącej sesji LiveGUI.

Podsumowanie pozwala skopiować szkic, a ekran powitalny pozwala wczytać zapisane preferencje JSON. Po imporcie program ponownie waliduje ustawienia. Dysk wybiera się od nowa. Wyszukiwanie przewija do wskazanej kontrolki i ustawia fokus. Przewijanie nad zamkniętą listą zachowuje jej wartość.

Przycisk **Przygotuj instalację** wymaga uruchomienia wykonawcy instalacji w dedykowanej VM. Dla profili takich jak LXQt i Cinnamon tryb `--minimal-reference` korzysta z osobnego woluminu roboczego ext4 oraz dysku docelowego. Kreator weryfikuje pakiety, pokazuje plan i identyfikator celu, a następnie prosi o zgodę na zapis. [Instrukcja instalacji z kreatora](docs/kreator-instalacja.md)

Ścieżka konsolowa w VirtualBox przeszła instalację amd64 z systemd, UEFI i ext4, start bez ISO oraz test sieci przewodowej. [Raport 0.3.0](docs/wydanie-0.3.md) · [Katalog funkcji](docs/katalog.md) · [Profil Hyprland](docs/hyprland.md).

[Macierz kwalifikacji 0.3.0](docs/kwalifikacja-0.3.md) podaje obrazy startowe, pakiety oraz sprawdzone konfiguracje konsolowe i graficzne.

Pakiet rozwojowy dodaje niemiecki katalog interfejsu do recenzji, podpisy pakietów oraz laboratoryjny start graficzny z przypiętego Gentoo Minimal. Zakres kwalifikacji i pozostałe wymagania opisuje [macierz wydania 0.3.1](docs/wydanie-0.3.1.md).

Ten sam wykonawca zainstalował Gentoo z Hyprlandem 0.57.2 na dedykowanym VDI. W VirtualBox VMSVGA z wyłączonym 3D sprawdzono rozruch bez ISO, logowanie przez SDDM, uruchamianie aplikacji, sieć i cykl sesji. Sprawdzono też agenta polkit przez rzeczywiste uwierzytelnienie, odtwarzanie i rejestrację tonu testowego w VM, wybór pliku oraz odbiór klatek z udostępnionego monitora. [Raport kwalifikacji](docs/hyprland-vm.md) zawiera procedurę, wyniki i zakres dalszych prób.

## Lokalne prace nad 1.0

Lokalny kreator `0.3.2-dev.30` zainstalował [MATE 1.28.0](docs/kwalifikacja-0.3.md#mate-1280) z Minimal na pustym dysku VirtualBox. Przeszły dwa rozruchy z samego VDI i trzy logowania przez LightDM. [Testy sesji](tests/mate/README.md) objęły panel, Marco, Caję, sieć, dźwięk, blokadę, portal GTK i polkit. Ustawienia `dev.31` poprawiły kontrast terminala w tej VM po kolejnym restarcie. Do sprawdzenia pozostaje świeża instalacja `dev.31`.

Lokalny kreator `0.3.2-dev.28` zainstalował [LXQt 2.4.0](docs/kwalifikacja-0.3.md#lxqt-240-i-supere) z Gentoo Minimal w VirtualBox. Przy pierwszym logowaniu i po restarcie Super+E otworzył katalog domowy w PCManFM-Qt. Na obu rozruchach z samego VDI przeszły kontrole portalu plików, polkit, sieci i dźwięku.

Lokalny kreator `0.3.2-dev.27` zainstalował [Cinnamon 6.6.9](docs/kwalifikacja-0.3.md#cinnamon-669) z Gentoo Minimal w VirtualBox. Sprawdzono trzy rozruchy z samego VDI i cztery logowania przez LightDM do X11 z programowym renderowaniem. Restart z okna Cinnamon przebiegł prawidłowo. Po `systemctl reboot` zamknięcie sesji zajęło około 90 s.

Wersja `0.3.2-dev.4` zainstalowała Gentoo bez pulpitu z kreatora uruchomionego na oficjalnym Minimal. Na dedykowanym VDI w VirtualBox sprawdzono pierwszy rozruch i restart po odłączeniu ISO oraz woluminu roboczego. Próba obejmowała systemd, UEFI, GPT i ext4. Lokalny `0.3.2-dev.19` zainstalował KDE Plasma 6.7.6 z oficjalnego Minimal na nowym VDI. Portage zastosowało poprawkę PipeWire podczas przygotowania. Po odłączeniu ISO i roboczego VDI przeszły trzy rozruchy i pięć logowań przez SDDM do KWin Wayland. Sprawdzono Dolphin, graficzne polkit, blokadę ekranu, portale plików i udostępniania ekranu, Ethernet i dźwięk przez monitor wyjścia AC97. Lokalny `0.3.2-dev.6` przeszedł tę samą ścieżkę z Minimal dla GNOME. Na dwóch rozruchach z docelowego VDI potwierdzono GDM, GNOME Shell z Mutterem 50.6 na Waylandzie, wybór pliku przez portal GNOME, Ethernet i odtwarzanie przez PipeWire. Lokalny `0.3.2-dev.7` zainstalował Xfce 4.20 z tego samego kreatora uruchomionego na oficjalnym Minimal. Dwa rozruchy z VDI w VirtualBox potwierdziły LightDM, Xfwm na X11, polkit, blokadę ekranu, wybór pliku przez portal GTK, Ethernet i odtwarzanie przez PipeWire. [Macierz i kryteria 1.0](docs/stabilne-wydanie.md) · [Procedura lokalnej próby Minimal](docs/kreator-instalacja.md#automatyczne-przygotowanie-wariantu-bez-pulpitu)

Lokalny `0.3.2-dev.34` działa także po wycofaniu przypiętych pakietów binarnych z serwera Gentoo. Kompiluje wtedy [sprawdzone wersje](docs/stabilne-wydanie.md#wycofane-pakiety-binarne) ze źródeł. Publiczny `dev.28` od grudnia 2026 przygotuje tylko wariant bez pulpitu.

Lokalny `0.3.2-dev.33` dodaje sterowniki Intel, AMD i NVIDIA oraz eksperymentalną instalację poza maszyną wirtualną. Zależności są sprawdzone, a próba na fizycznym komputerze pozostaje do wykonania. [Sterowniki i sprzęt](docs/sprzet.md)

## Uruchomienie z oficjalnego Minimal lub LiveGUI

Aby obejrzeć kreator, uruchom oficjalne ISO Gentoo amd64 `20261129T170102Z` i połącz się z internetem. **Na Minimal poniższe polecenie wymaga maszyny wirtualnej bez dysków twardych.** Wklej je do lokalnej konsoli administratora. Na LiveGUI użyj terminala zalogowanego użytkownika pulpitu. Polecenie sprawdzi SHA-256 skryptu startowego przed wykonaniem. Skrypt zweryfikuje podpis wydawcy i wybrany pakiet.

```sh
b=$(mktemp) && curl --disable -fsSL --proto "=https" --proto-redir "=https" -o "$b" https://github.com/vpui/Gentuix/releases/download/v0.3.2-dev.28/gentoo-bootstrap.sh && printf "%s  %s\n" c193301145988a5e079f0b1ac04f29b235cf76a71be30544a0624e323f7162a9 "$b" | sha256sum -c && bash "$b"; r=$?; [ -z "${b:-}" ] || rm -f -- "$b"; (exit "$r")
```

Publiczne polecenie sprawdzono na obu obrazach. W próbie Minimal użyto UEFI, VMSVGA bez 3D, 3072 MiB RAM, jednego vCPU, NAT i wyłączonego Secure Boot. Skrypt pobiera około 114 MiB z luster Gentoo i uruchamia kreator z oryginalnym ISO Minimal w napędzie. Podpisany manifest wygasa **21 stycznia 2027 o 18:18 UTC**. [Wydanie i wyniki testów](https://github.com/vpui/Gentuix/releases/tag/v0.3.2-dev.28) · [Weryfikacja bootstrapu](docs/bootstrap.md)

### Pakiety z własnej kompilacji

Przenieś archiwum, plik SHA-256 i podpis z `dist/` do środowiska live. Weryfikuj podpis zaufanym publicznym kluczem wydawcy oraz pełnym odciskiem uzyskanym niezależnie od plików do pobrania. Narzędzie `tools/release-signature.sh` uruchamiaj z zaufanych źródeł. Lokalny klucz QA służy wyłącznie do odtworzenia prób opisanych w macierzy. Użyj nazwy faktycznie zbudowanego archiwum. Poniższe polecenia pokazują nazwę bieżącej wersji lokalnej.

    archive=gentoo-installer-0.3.2-dev.36-linux-x86_64.tar.gz
    sh /ścieżka/do/zaufanego/release-signature.sh verify "$KEYRING" "$SIGNING_FINGERPRINT" "$archive" &&
    tar -xzf "$archive" &&
    cd "${archive%.tar.gz}" &&
    sha256sum -c MANIFEST.sha256 &&
    ./gentoo-installer

Uruchom jako użytkownik sesji, bez `sudo`, z terminala LiveGUI. Flaga `--wizard` uruchamia kreator w X11 lub XWayland, `--x11` otwiera dotychczasowe okno diagnostyczne, a `--probe` wypisuje dane środowiska. Kreator wymaga GTK 3, GLib i json-c. Diagnostyka X11 korzysta z Xlib i ma wbudowane glify. Procesy GUI wymagają dostępnego Landlock co najmniej ABI 5 i seccomp. [Granica uprawnień](docs/uprawnienia.md).

## Oficjalny Gentoo Minimal

Na oficjalnym Minimal uruchom `./gentoo-installer --probe` z konsoli po rozpakowaniu i weryfikacji pakietu. Bezpośredni start graficzny wymaga sesji X11 lub XWayland. Tryb diagnostyczny `--fb` wymaga aktywnej lokalnej konsoli, urządzenia RGB `/dev/fb0` i evdev.

Z publicznego pakietu `0.3.2-dev.28-minimal-x86_64` tryb `--minimal-gui` składa pliki rozruchowe ze zweryfikowanych fragmentów Gentoo, zmienia jądro i uruchamia kreator nad systemem plików oryginalnego Minimal. Wariant kwalifikowany używa bezdyskowej VM VirtualBox z UEFI. [Przygotowanie paczki i uruchomienie](docs/minimal-compact.md)

Instalację z konsoli wykonują `tools/prepare-reference.py` i `tools/install-reference.py` z tego samego pakietu. Referencyjna instalacja z oficjalnego Minimal 20261101 została sprawdzona w VirtualBox do rozruchu z dysku bez ISO. [Procedura konsolowa](docs/wydanie-0.3.md#próba-referencyjna-w-vm).

## Budowanie i sprawdzanie

W katalogu źródeł projektu na Linuksie x86-64 potrzebne są kompilator C11, GNU Make, GNU tar, gzip, GNU coreutils, Python 3, pkg-config, nagłówki Linuksa oraz pakiety deweloperskie GTK 3, GLib, json-c, Xlib i FreeType. Wariant diagnostyczny framebuffer w archiwum używa systemowej glibc. Statyczny wariant dla twórców buduje się przez `make diagnostics` i wymaga statycznej biblioteki C.

    make check check-reference bundle source-bundle

Polecenie `make check-ui` uruchamia próbę GTK i wymaga `xvfb-run`. `make check-reference` sprawdza m.in. zamknięcie archiwum i generowanie tożsamości systemu. Wymaga również zstd. Przy tym samym zestawie narzędzi i wejściach archiwa utrwalają kolejność plików, uprawnienia, właściciela i czas `SOURCE_DATE_EPOCH` (domyślnie 0). Podpisy OpenPGP tworzy się osobno za pomocą `sh tools/release-signature.sh sign "$SIGNING_FINGERPRINT" "$archive"`. GnuPG wymaga dostępu do własnego klucza wydawcy.

## Licencja i materiały zewnętrzne

Kod i dokumentacja projektu są dostępne na licencji SPDX `GPL-2.0-or-later` (GNU GPL w wersji 2 albo dowolnej późniejszej). Tekst licencji znajduje się w pliku [LICENSE](LICENSE). Fonty Liberation Sans i ich pochodne wygenerowane do diagnostyki korzystają z [SIL Open Font License 1.1](assets/OFL.txt). Biblioteki współdzielone i narzędzia systemowe zachowują własne licencje i pochodzą ze środowiska Gentoo. Publiczny klucz wydania Gentoo i podpis przypiętego ISO są danymi weryfikacyjnymi Gentoo Release Engineering. Pochodzenie opisuje [procedura Minimal](docs/minimal.md).

[Raport startu 0.3.0-wizard-dev na LiveGUI](docs/livegui-030.md) zawiera dokładny obraz, uruchomienie pakietu w XWayland, wyniki importu oraz instrukcję przygotowania drugiego nośnika.

Do odtworzenia historycznego testu 0.2.0 w VirtualBox uruchom oficjalne, zweryfikowane ISO Gentoo jako pierwszy napęd optyczny w VM z UEFI i VMSVGA. Drugi napęd może zawierać `dist/gentoo-installer-0.2.0-test-media.iso`. W LiveGUI jako użytkownik sesji uruchom

    sudo mkdir -p /mnt/installer &&
    sudo mount -o ro -L INSTALLER /mnt/installer &&
    cd /mnt/installer &&
    sha256sum -c gentoo-installer-0.2.0-linux-x86_64.tar.gz.sha256 &&
    testdir=$(mktemp -d /tmp/gentoo-installer.XXXXXX) &&
    tar -xzf gentoo-installer-0.2.0-linux-x86_64.tar.gz -C "$testdir" &&
    cd "$testdir/gentoo-installer-0.2.0-linux-x86_64" &&
    ./gentoo-installer

Aby odtworzyć optyczny nośnik testowy, zainstaluj PyCdlib na hoście i uruchom:

    python tools/make-test-disc.py dist/gentoo-installer-0.2.0-linux-x86_64.tar.gz dist/gentoo-installer-0.2.0-test-media.iso

Do osobnej próby w QEMU użyj `tools/run-vm.py --help`. Skrypt podłącza ISO oraz dysk FAT z pakietem tylko do odczytu i używa tymczasowej kopii zmiennych UEFI. Dyski do przyszłych prób partycjonowania tworzy się wyłącznie jako dedykowane obrazy VM.

[Architektura](docs/architektura.md) · [wyniki kreatora](docs/etap-b.md) · [katalog funkcji](docs/katalog.md) · [Hyprland](docs/hyprland.md)
