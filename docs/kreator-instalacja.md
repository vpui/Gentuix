# Instalacja Hyprlanda z kreatora

Ścieżka referencyjna jest przeznaczona dla amd64 w VirtualBox, z UEFI, wyłączonym Secure Boot i VMSVGA bez akceleracji 3D. System docelowy używa systemd, glibc, GPT, EFI, ext4 i GRUB. Sesję Hyprland uruchamia SDDM z UWSM. Przygotowany zestaw pakietów stosuje preferencję dla binarek i wyjątki zapisane w planie. Praca na innych pulpitach, układach dysku i sprzęcie wymaga osobnych prób.

## Przygotowanie VM

Pakiet tej próby można zbudować w katalogu źródeł poleceniem `make BUNDLE=gentoo-installer-0.3.0-wizard-dev-linux-x86_64 bundle`. Archiwum i plik sumy pojawią się w `dist/`.

1. Przydziel osobny pusty dysk docelowy, 40 GiB w konfiguracji referencyjnej. Użyj zweryfikowanego Gentoo LiveGUI i dodatkowego ISO z przypiętym stage3, podpisanym DIGESTS oraz kluczami Gentoo. Odrębny ext4 przeznacz na przygotowany i zweryfikowany zestaw `prepared-hyprland.json` z archiwum systemu. [Materiały do przygotowania](hyprland-vm.md).
2. Zamontuj dedykowany ext4 jako `/mnt/gi-work` i ISO materiałów jako `/mnt/gi-media` tylko do odczytu. W sesji LiveGUI odczytaj UID przez `id -u`. W konsoli administratora sprawdź dysk przez `lsblk -o NAME,SIZE,MODEL,TYPE,MOUNTPOINTS` i `ls -l /dev/disk/by-id`. Wybierz stabilny identyfikator docelowego VDI z tej VM.
3. Rozpakuj zweryfikowaną sumą kopię pakietu w wykonywalnym katalogu administratora, np. pod `/opt`. Wykonaj `sha256sum -c MANIFEST.sha256`. Wszystkie katalogi ścieżki wykonawcy i przygotowanych materiałów na ext4 muszą należeć do roota i być chronione przed zapisem przez konto live. W badanym LiveGUI `/run` ma opcję `noexec` i służy wyłącznie do plików stanu, w tym gniazda wykonawcy.
4. W konsoli administratora uruchom polecenie z katalogu pakietu. Podstaw ustalony UID i ścieżkę identyfikującą przeznaczony do tej próby dysk.

```sh
python3 -EsB tools/install-reference.py serve \
  --workspace /mnt/gi-work --media /mnt/gi-media \
  --material prepared-hyprland.json \
  --target /dev/disk/by-id/IDENTYFIKATOR_DOCELOWEGO_VDI \
  --wizard-uid UID_UZYTKOWNIKA_LIVE
```

W terminalu sesji graficznej uruchom `./gentoo-installer --wizard` jako użytkownik LiveGUI. Ustaw nazwę maszyny i konto docelowe, wybierz wyznaczony VDI i przejdź do **Podsumowanie → Przygotuj instalację**. Polski i angielski wybierasz dla systemu i formatów niezależnie. Klawiatura konsoli przyjmuje `pl` lub `us`, a sesja graficzna przyjmuje także `pl,us` i `us,pl`. Dostępne strefy to `UTC` oraz `Europe/Warsaw`.

Sprawdź identyfikator celu, wymagane miejsce i pełny plan z wersjami pakietów. Po zaznaczeniu zgody i dwukrotnym wpisaniu hasła kliknij **Wymaż dysk i zainstaluj**. Po komunikacie o ukończeniu wyłącz VM, odłącz nośniki instalacyjne oraz dysk roboczy i uruchom ją wyłącznie z docelowego VDI.

## Błędy i ponowienie

Przed zatwierdzeniem można zamknąć okno. Weryfikacja pakietów może jeszcze dobiec końca w konsoli, a zamknięta sesja traci możliwość potwierdzenia. Po zatwierdzeniu kontrola i wykonanie należą do procesu administratora. Gdy połączenie zaniknie, obserwuj jego konsolę i plik `journal-<skrót>.jsonl` w katalogu roboczym. W tym samym katalogu jest plan `wizard-plan-<skrót>.json` bez hasła. Przy błędzie sprawdź etap, tablicę partycji i montowania przed ponownym uruchomieniem usługi. Automatyczne wznowienie nie jest dostępne.

Proces administratora przyjmuje jedno zatwierdzenie na uruchomienie. Może zweryfikować nowy plan po odrzuceniu ustawień lub anulowaniu bez zgody. Inny cel, zmiana rozpoznanej tożsamości albo niezgodna opcja zatrzymują pracę przed partycjonowaniem.

Wykonawca zapisuje na roboczym ext4 plik `incomplete-target-*.json` powiązany ze stabilnym identyfikatorem dysku. Plik powstaje przed pierwszym zapisem na celu. Zawiera skrót planu i nazwę dziennika. Po awarii blokuje także nowy plan dla tego samego dysku w tym samym katalogu roboczym, nawet jeśli zmieniła się tablica partycji. Wykonawca usuwa plik po synchronizacji i odmontowaniu systemu. Gdy plik pozostał, zachowaj katalog roboczy i odczytaj stan dysku przed dalszymi operacjami.

[Próby awarii i rozłączeń w VirtualBox](awarie-instalacji.md).

## Stan kwalifikacji

- 3 grudnia 2026 pakiet `0.3.0-rc2-local` przeszedł ponowną instalację z oficjalnego LiveGUI na pustym VDI. Pierwszy rozruch bez ISO dał `LANG=en_US.UTF-8` i `LC_TIME=pl_PL.UTF-8` bez ręcznej zmiany konfiguracji zainstalowanego systemu. [Macierz kwalifikacji i dowody](kwalifikacja-0.3.md#hyprland-en-od-zatwierdzenia-w-gtk-do-logowania).
- `make check check-reference` potwierdziło 35 przypadków. Obejmują walidację starego szkicu, kontrolę tożsamości i pojemności dysku, oddzielenie importu od zgody, odrzucenie nieobsługiwanego ustawienia i starego skrótu, anulowanie po zamknięciu połączenia oraz wykrycie rozbieżności bazy pakietów lub sumy initramfs w jednym odczycie archiwum. Test konfiguracji systemu sprawdził także niezależne ustawienia języka i formatów.
- W oficjalnym `livegui-amd64-20260913T163055Z.iso` z jądrem 7.2.5 wykonawca rozpoznał optyczne środowisko live i nowy VDI o pojemności 40 GiB. Kreator zablokował instalację po wybraniu dysku kontrolnego o pojemności 256 MiB. Proces GTK miał UID 1000, zerowe capabilities i aktywny seccomp. Przed zapisem odczytano pełną sumę dysku kontrolnego. Dotychczasowy VDI z działającą instalacją Hyprlanda pozostawał poza tą próbą.
- Pierwsze otwarcie okna instalacji przez AT-SPI zawiesiło obsługę zdarzeń. Wykonawca zweryfikował materiały i przesłał plan, a operacje dyskowe pozostały zablokowane. Po usunięciu zagnieżdżonej pętli GTK okno reagowało na AT-SPI również podczas weryfikacji. Przycisk zapisu pozostał nieaktywny po wpisaniu obu haseł i uaktywnił się po zaznaczeniu zgody.
- Plan ukończonego przygotowania obejmował 762 pakiety, w tym 548 ze stage3, 169 binarnych i 45 przygotowanych ze źródeł. Próg wyniósł 9&nbsp;865&nbsp;908&nbsp;224 bajty. Wybrano angielskie komunikaty systemu, polskie formaty, `pl` w konsoli, `us,pl` w Hyprlandzie i strefę `UTC`. Zatwierdzenie przez GTK uruchomiło wykonawcę i zapis na wskazanym VDI.
- Po komunikacie końcowym wszystkie etapy dziennika miały stan `done`. Dysk kontrolny zachował pełną sumę SHA-256 `a6d72ac7690f53be6ae46ba88506bd97302a093f7108472bd9efc3cefda06484`. Po odłączeniu wszystkich pozostałych nośników VirtualBox 7.2.22 r175245 uruchomił Gentoo z zatwierdzonego VDI. Linux zamontował ext4 z UUID `9ee9e16c-d0c1-49a7-bf73-06e09db6799d` po zmianie nazwy urządzenia z `sdb2` na `sda2`.
- Logowanie przez SDDM do Hyprlanda 0.57.2 zadziałało po pierwszym starcie i po miękkim restarcie bez ISO. Sprawdzono Wayland, Foot, monitor `Virtual-1` 1280 × 800, lokalne sudo, układy `us,pl` i Ethernet zakończony odpowiedzią HTTPS 200. W drugim uruchomieniu sesja miała `LANG=en_US.UTF-8` i `LC_TIME=pl_PL.UTF-8`, a system przechował klawiaturę konsoli `pl` i strefę `UTC`. Thunar otworzył katalog domowy i zgłosił brak usługi generowania miniatur.
- Pierwsza sesja ujawniła starsze `LANG=C.UTF-8` w wygenerowanym przez Portage `/etc/profile.env`. Na tym VDI uruchomiono `env-update` i potwierdzono poprawne wartości po restarcie. Pakiet zawiera teraz tę operację po `locale-gen` oraz filtruje wyjście narzędzi do ustawiania haseł. Testy kodu obejmują obie poprawki. Pełna próba od pustego dysku została wykonana przed dodaniem tych dwóch zmian. [Podręcznik Gentoo o zmiennych środowiska](https://wiki.gentoo.org/wiki/Handbook:Parts/Working/EnvVar).
- Zrzuty, podsumowanie zatwierdzonego planu i skróty logów są w lokalnym `build/wizard-vm-evidence/`. Import przez AT-SPI sprawdzono oddzielnie na LiveGUI. Inne pulpity, sprzęt fizyczny i uruchomienie graficzne z Minimal mają odrębne kryteria. [Raport startu na LiveGUI](livegui-030.md).
