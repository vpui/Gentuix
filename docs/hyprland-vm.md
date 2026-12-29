# Kwalifikacja Hyprlanda 0.57.2 w VirtualBox

Gentoo z Hyprlandem 0.57.2 zainstalowano na dedykowanym VDI i uruchomiono bez ISO 2 grudnia 2026 r. W opisanym trybie grafiki sprawdzono logowanie, aplikacje, graficzne uwierzytelnianie, odtwarzanie i nagranie tonu testowego, wybór pliku oraz strumień obrazu. Pełny odbiór profilu graficznego jest otwarty do chwili zaliczenia kontroli opisanych niżej.

[Sesja po końcowym rozruchu, wynik kontroli, sudo i powiadomienie](hyprland-vm-probe.png) · [Thunar uruchomiony przez Rofi](hyprland-vm-desktop.png) · [okno polkit](hyprland-vm-polkit.png) · [wyniki testów funkcjonalnych](hyprland-vm-functional.png)

## Powtórzenie na grudniowym drzewie

29 grudnia 2026 `0.3.2-dev.40` powtórzył całą ścieżkę w VirtualBox: oficjalny Minimal `20261220`, drzewo Gentoo `f5a036f`, jądro 6.18.68 i ta sama rewizja `hyproverlay`. Maszyna miała jeden vCPU, 4096 MiB RAM, 4 GiB swapu, UEFI i VMSVGA bez 3D.

- Przygotowanie objęło 191 pakietów i trwało około 2 godzin i 20 minut. Przed startem wymaga 20 GiB wolnego miejsca w przestrzeni roboczej.
- Pierwsza próba zatrzymała się przed budową, ponieważ Gentoo przeniosło `gui-apps/foot` do `gui-terms/foot`. `dev.40` używa nowej nazwy, a cotygodniowa kontrola pakietów obejmuje oficjalną część przepisu.
- Polski kreator po kexec pokazał do wyboru wyłącznie pusty dysk 40 GiB. Instalacja zajęła około 3 minut.
- Po odłączeniu płyt i dysku roboczego system uruchomił się z samego dysku do SDDM. Sesja Hyprland przez UWSM pokazała pasek i tapetę, a Super+Enter otworzył Foot.
- [Sonda sesji](../tools/hyprland-live-probe.sh) zaliczyła wszystkie 13 kontroli: sesję Wayland, UEFI i ext4, wersję kompozytora, wyjście obrazu, wejście, usługi, PipeWire, sieć, HTTPS, oba portale, czcionkę i schowek. Żadna usługa systemu ani użytkownika nie zgłosiła błędu.

Próba objęła jeden rozruch z dysku. Nie powtórzono testów restartu, polkit, nagrania dźwięku ani przechwytywania ekranu opisanych niżej.

## Maszyna i zakres

| Pole | Parametry próby |
| --- | --- |
| Maszyna | `gentoo-installer-hyprland`, VirtualBox 7.2.22, amd64, dwa vCPU, 2304 MiB RAM |
| Uruchomienie instalatora | Oficjalny Gentoo Minimal `install-amd64-minimal-20261101T164556Z.iso`, konsola administratora |
| Rozruch celu | UEFI bez Secure Boot, GPT, ESP FAT32, ext4, GRUB EFI, `6.18.65-gentoo-dist-bin` |
| System | Przypięty Gentoo 23.0 desktop/systemd, glibc. Hyprland 0.57.2, systemd/logind, SDDM z UWSM, bez XWayland |
| GPU | VMSVGA, PCI `15ad:0405`, Mesa `VIDEO_CARDS=vmware`. Tryb sprawdzony użytkowo ma wyłączone 3D w VirtualBox, renderowanie programowe przez Mesa i nieatomowy tryb DRM w Aquamarine |
| Sieć i dźwięk | Ethernet Intel 82540EM z NAT, wirtualny kontroler Intel HDA |
| Cel | Jednorazowy VDI 40 GiB `ata-VBOX_HARDDISK_VBe801b31a-88cdbf6d` |
| Dysk kontrolny | Oddzielny VDI 128 MiB `ata-VBOX_HARDDISK_VBb6ff7397-568c6c4a`. SHA-256 przed próbą `59262c628ed445f05f840afae590ddc376f8aeed5bbfa025c2419f28740cafb6` |

## Wyniki przygotowania

- Sprawdzono SHA-256 archiwum wcześniej uruchomionej bazy konsolowej. Rozpakowano je do nowego katalogu na ext4 roboczym i porównano 575 rekordów bazy Portage z manifestem bazy.
- Do Portage przekazano tylko 15 ustalonych receptur `hyproverlay`, ich Manifesty i potrzebne pliki pomocnicze. Rewizja i SHA-256 eksportu są zapisane w [profilu](hyprland.md).
- Thunar buduje się bez wtyczki kosza dla panelu Xfce. Domyślny zasobnik Waybara nadal korzysta z dokładnego `dev-libs/libdbusmenu-16.04.0-r4::gentoo` z USE `gtk3`.
- Portage dla VMSVGA rozwiązał 191 transakcji, w tym 149 binarnych i 42 źródłowe. Globalna polityka to stable i `@FREE`. Dokładne odstępstwa `~amd64` są przypisane do wersji i repozytorium. Rozwiązanie z binhostem wykazało pobrania o łącznym rozmiarze 271 563 KiB. Po pobraniu artefaktów Portage odtworzył identyczne transakcje w odizolowanej sieci i wskazał 0 KiB brakujących pobrań.
- Wykonawca w VM rozpoznał osobny cel po identyfikatorze, topologii i próbce danych. Odmówił utworzenia planu przed pojawieniem się zweryfikowanego `prepared-hyprland.json`. Cel był wtedy pusty.
- Po wyłączeniu VM porównano 180 zainstalowanych transakcji z lokalną bazą Portage i wznowiono pozostałe 11. Ninja wykorzystał zachowane wyniki i zaplanował 308 kroków kompilacji Hyprlanda. Kompilacja ujawniła brak `COutputState::setMaxBpc` w Aquamarine 0.15.1. Po przypięciu 0.16.0 sprawdzono plan 12 transakcji offline, w tym Aquamarine i przebudowę Hyprtoolkit po zmianie podslotu. Hyprland zbudowano z nagłówkami nowego ABI. Wykorzystano pozostałe gotowe pakiety i pliki źródłowe. Ostateczny obraz obejmuje 762 pakiety, w tym 548 ze stage3, 169 dodanych jako binarki i 45 zbudowanych ze źródeł. Zainstalowany kompozytor zweryfikował konfiguracje Lua dla PL i EN.
- Testy adaptera offline sprawdzają pliki jednostek, wybór sesji SDDM i ścieżkę TTY, ochronę plików użytkownika, zgodność CPV, USE i repozytorium oraz odrzucanie niepoprawnych ustawień.

## Wykonanie instalacji

Wykonawca zweryfikował plan `70a3067262cccabc7a13e0096d181339d45466e4dc22ce8da9c2f3e688ba0dcf`, archiwum systemu `6c0f91beda766733d829223a3d4f1373825dc2b426463eb957523dc2a32cb04e` i tożsamość pustego celu. Utworzył GPT, ESP i ext4, rozpakował system, skonfigurował konto i sesję oraz stwierdził obecność kernela, initramfs i GRUB EFI. Dziennik zakończył się wynikiem `verify_target_and_unmount done`. Po wyłączeniu live odłączono oba ISO oraz roboczy i kontrolny VDI. W maszynie został tylko docelowy VDI.

Pierwsza sesja z akceleracją 3D i atomowym DRM przyjmowała logowanie, lecz obraz zatrzymał się na pierwszej klatce. W logach pojawiły się błędy `vmwgfx`. Po wyłączeniu 3D start EGL wymagał `LIBGL_ALWAYS_SOFTWARE=true`. Dodatkowe `AQ_NO_ATOMIC=1` przywróciło aktualizowanie obrazu w oknie VirtualBox. Adapter generuje obie wartości dla wariantu `sddm-uwsm-vmsvga`. Zakres ustawień ogranicza się do środowiska tej sesji przez UWSM. Na zainstalowanym VDI przeniesiono oba ustawienia z pliku diagnostycznego do pliku `50-gentoo-installer`, zgodnie z szablonem w kodzie. Kolejny rozruch z samego VDI potwierdził obecność obu wartości w sesji oraz działanie sondy, `sudo` i powiadomień.

W dodatkowej próbie 3D z nieatomowym DRM dało się zalogować i uruchomić Foot. W logach nadal były błędy `vmwgfx`, a agent polkit uległ awarii w `libwayland-client.so.0.26.0`. Przywrócono tryb programowy. Po jednym czystym wyłączeniu gościa VirtualBox zawiesił własny proces na etapie zamykania. Dziennik gościa potwierdził synchronizację dysku i `Power down` przed zakończeniem procesu tej VM. Następne wyłączenie i rozruch z dysku przebiegły prawidłowo.

## Poprawki sesji na tym samym VDI

- Agent Hyprlanda 0.2.0 i oryginalne okno wyboru źródła z XDPH 1.5.0 ulegały awarii w konfiguracji VMSVGA bez 3D. Adapter wybiera w tym wariancie agenta GTK `gnome-extra/polkit-gnome-0.105-r2::gentoo`, dostępnego w przypiętym stage3. Ukrywa jego domyślny wpis XDG Autostart, aby systemd użytkownika uruchamiał pojedynczy egzemplarz. Reguła należąca do root wskazuje `wheel` jako tożsamość administratora przy żądaniach z uwierzytelnieniem. Root pozostaje zablokowany, a zatwierdzenie wymaga hasła. [Pakiet Gentoo](https://packages.gentoo.org/packages/gnome-extra/polkit-gnome)
- XDPH korzysta z pamięci współdzielonej i z dostarczonego okna wyboru monitora w Rofi. Wskazanie monitora wymaga działania użytkownika przy każdym nowym żądaniu. Wariant nie wydaje tokenów do automatycznego przywracania zgody. [Konfiguracja XDPH](https://wiki.hypr.land/0.57.0/hypr-ecosystem/user/xdg-desktop-portal-hyprland/)
- Po wdrożeniu na istniejącym VDI odłączono tymczasowy nośnik testowy. Jeden miękki restart zakończył się paniką jądra przed startem sesji. Zimny rozruch z tego samego VDI bez ISO powiódł się. Testy funkcjonalne zanotowane w tabeli wykonano w uruchomieniu `6fac2986-4e41-4a65-8b04-9210246f1293`.

## Diagnostyka miękkiego restartu

Pierwszy wyjątek wystąpił w jądrze `6.18.65-gentoo-dist-bin` około 22,489 s po rozruchu. `proc_alloc_inode()` wywołał alokator SLUB, a odczyt następnego wskaźnika listy wolnych obiektów użył adresu niekanonicznego. Ten sam odczyt zgłosił drugi wyjątek w kontekście PID 1 około 3 ms później, co doprowadziło do paniki. Moment powstania nieprawidłowej wartości w pamięci pozostaje nieustalony. [Alokacja inode w procfs](https://github.com/gregkh/linux/blob/v6.18.65/fs/proc/inode.c) · [Odczyt wskaźnika przez SLUB](https://github.com/gregkh/linux/blob/v6.18.65/mm/slub.c)

VirtualBox 7.2.22 odnotował zakończony reset VM przed uruchomieniem jądra. Ostrzeżenie `vmwgfx` o niewspieranym hipernadzorcy pojawiło się przy awarii i przy poprawnych rozruchach z tej samej konfiguracji.

W siedmiu próbach z użyciem `systemctl reboot` oba napędy optyczne były puste. VM pozostawała w tym samym procesie VirtualBox i uruchamiała to samo jądro z VDI `e801b31a-64c8-4d88-9479-c6166dbfcd88`. Każdy świeży identyfikator rozruchu zweryfikowano wraz z UUID systemu plików ext4, logowaniem SDDM, aktywną sesją Wayland i odpowiedzią kompozytora dla `Virtual-1`.

| Restart | Identyfikator rozruchu | Logowanie i monitor |
| --- | --- | --- |
| 1 | `dd5eb278-7ff3-4a6b-8c8f-952b6e690ebd` | Zaliczono |
| 2 | `a59a7a61-832c-4bc8-bba0-1d0955b4f9ae` | Zaliczono |
| 3 | `5010fdfb-1691-4ca1-8abd-47f691b5d797` | Zaliczono |
| 4 | `77897db6-7f5b-4811-a85b-9dd9acab58ce` | Zaliczono |
| 5 | `7be9f36e-71bf-4dcd-a390-66e74bdf248f` | Zaliczono po restarcie XDPH, przechwyceniu klatki przez `grim` i zmianie pliku zapisu UART na żywo |
| 6 | `a28d0d90-6516-4537-bbdf-91f1cd9c9120` | Zaliczono z jednorazową diagnostyką SLUB |
| 7 | `d4881fd0-c930-461d-ba04-8c6e2b441a8a` | Zaliczono po powrocie do standardowego wpisu GRUB |

W próbie 6 przekazano przez konsolę GRUB parametr `slab_debug=FZ,proc_inode_cache` na jeden rozruch. Sysfs potwierdził aktywne kontrole spójności i strefy ochronne, a ręczna walidacja `proc_inode_cache` zakończyła się bez raportu uszkodzenia. Próba 7 potwierdziła ponowne logowanie z domyślną linią poleceń jądra. [Dokumentacja diagnostyki SLUB](https://docs.kernel.org/mm/slub.html)

W sześciu standardowych rozruchach i jednym rozruchu diagnostycznym panika nie wystąpiła ponownie. Hipotezy dotyczące sterownika i hipernadzorcy pozostają niepotwierdzone. Status naprawy przyczyny pozostaje otwarty.

### Restarty pod obciążeniem

Na tym samym VDI, z pustymi napędami optycznymi, wykonano trzy restarty z zalogowanej sesji. [Sonda obciążenia](../tools/hyprland-reboot-load.py) uruchamia dwa animowane terminale Foot, dwa procesy tworzące krótkotrwałe procesy i odczytujące ich wpisy w `/proc` oraz przechwytywanie obrazu przez `grim`. Przed poleceniem `systemctl reboot` potwierdzono działanie wszystkich czterech procesów i zapisano stan jądra. Liczby klatek i cykli pochodzą z ostatniej próbki w każdej próbie.

| Próba | Parametry przed i po restarcie | CPU | Klatki / cykle `/proc` | Nowy identyfikator rozruchu | Logowanie |
| --- | --- | --- | --- | --- | --- |
| 1 | Standardowe → standardowe | 56,7–69,4% | 104 / 1450 | `581cd345-4189-4f9c-a9a9-e225169d33cf` | SDDM, aktywna sesja Wayland, `Virtual-1` |
| 2 | Standardowe → diagnostyka SLUB | 56,1–69,5% | 104 / 1450 | `17acb4d4-2193-4a76-8ba7-f18be3f7e39c` | SDDM, aktywna sesja Wayland, `Virtual-1` |
| 3 | Diagnostyka SLUB → standardowe | 62,3–77,3% | 62 / 1025 | `17735436-d9c4-4d3d-8997-948318f9c7fc` | SDDM, aktywna sesja Wayland, `Virtual-1` |

W rozruchu diagnostycznym zastosowano jednorazowo `slab_debug=FZPU,proc_inode_cache`, `log_buf_len=4M` i `ignore_loglevel`. Przed próbą 3 potwierdzono wartości 1 dla `sanity_checks`, `red_zone`, `poison` i `store_user`. Walidacja pamięci podręcznej przeszła przy aktywnym obciążeniu. Zapisano stosy alokacji i zwolnień z debugfs. Wśród alokacji występowała ta sama ścieżka `proc_alloc_inode()` → `proc_pid_lookup()`, która była widoczna przy dawnej panice.

W oryginalnym logu jądra wystąpiły dwa wyjątki ochrony ogólnej i panika około 22,49 s po rozruchu. W trzech nowych logach UART nie wystąpił taki wyjątek ani raport uszkodzenia SLUB. Inicjalizacja `vmwgfx` 2.21.0 i ostrzeżenie o hipernadzorcy wystąpiły we wszystkich czterech zapisach. Logi VirtualBox pokazują zakończony reset pod NEM i reset rejestrów KVM w każdym przypadku. Przejście `RESETTING` → `RUNNING` trwało 3,482 s przy panice oraz 3,610 s, 3,655 s i 3,959 s w nowych próbach. Te wyniki potwierdzają działanie zaobserwowanych restartów i pozostawiają źródło pierwotnego uszkodzenia otwarte.

Lokalne pliki dowodowe są w katalogu `build/hyprland-reboot-load-evidence`. Zawierają zapis UART, stan SLUB i obciążenia sprzed restartu, dane sesji po logowaniu, liczniki i stan VMSVGA z debuggera VirtualBox, logi pierwotnej paniki oraz zestawienie `comparison.csv`. Pilotaż przechwytywania danych zatrzymał się na zapisie na UART przed wywołaniem restartu. W serii właściwej dane sprzed restartu zapisano na VDI i odczytano po rozruchu.

## Powtórzenie kwalifikacji

Użyj osobnego dysku docelowego i roboczego ext4 z co najmniej 20 GiB wolnego miejsca po przygotowaniu bazy konsolowej. Przy dwóch zadaniach kompilatora w VM z 2304 MiB RAM podczas tej próby użyto 4 GiB swap na roboczym VDI. Plan Hyprlanda kompiluje pakiety bez sieci po zweryfikowaniu pobrań i porównaniu transakcji.

Z przypiętego checkoutu i wszystkich 15 archiwów wymienionych w [profilu](hyprland.md) utwórz ograniczony eksport. Polecenie sprawdza jego skrót przed zapisem.

```sh
python3 tools/resolve-hyprland.py --audit-overlay /ścieżka/do/hyproverlay \
    --distfiles /ścieżka/do/archiwów --export-overlay ./overlay.tar
```

W konsoli Minimal uruchom [przygotowanie referencyjne](wydanie-0.3.md#próba-referencyjna-w-vm). Zachowaj `prepared-reference.json` na roboczym VDI i pozostaw podpisane materiały na płycie zamontowanej tylko do odczytu. Następnie przygotuj grafikę w osobnym katalogu roboczym na tym samym woluminie.

```sh
python3 tools/prepare-hyprland.py --workspace /mnt/gi-work --media /mnt/gi-media \
    --overlay-archive /ścieżka/do/overlay.tar --distfiles /ścieżka/do/archiwów
```

Plan powstaje po uzyskaniu `prepared-hyprland.json`. Podaj potwierdzony identyfikator jednorazowego VDI w `GENTOO_VM_TARGET`. Odczytaj plan przed wywołaniem `apply` z tym samym zestawem argumentów.

```sh
python3 tools/install-reference.py plan --workspace /mnt/gi-work \
    --target "$GENTOO_VM_TARGET" --material prepared-hyprland.json \
    --plan-name install-plan-hyprland.json
less /mnt/gi-work/install-plan-hyprland.json
python3 tools/install-reference.py apply --workspace /mnt/gi-work \
    --target "$GENTOO_VM_TARGET" --material prepared-hyprland.json \
    --plan-name install-plan-hyprland.json
```

Przed startem z dysku wyłącz akcelerację 3D w ustawieniach wyświetlania tej VM i zostaw kontroler VMSVGA. W SDDM wybierz **Hyprland (uwsm-managed)**. Po rozruchu dysku i zalogowaniu uruchom [sondę sesji](../tools/hyprland-live-probe.sh) w terminalu tej sesji. Zakończ próbę czynnościami z tabeli, które wymagają decyzji lub fizycznego sygnału.

### Testy funkcjonalne w sesji

Uruchom w terminalu Wayland `pkexec --disable-internal-agent /usr/bin/id -u`. Anulowanie powinno dać kod 126. Powtórz próbę i podaj hasło konta z `wheel`. Polecenie powinno wypisać UID 0 i zwrócić kod 0. Do pomiaru dźwięku uruchom `python3 tools/hyprland-audio-probe.py`. Sonda kieruje 997 Hz na domyślne wyjście, a z nagrania jego monitora PipeWire wylicza liczbę fragmentów zawierających ton.

Skompiluj [klienta portali](../tools/hyprland-portal-probe.c) w zainstalowanym Gentoo, przygotuj niesekretny plik testowy i uruchom obie próby. Wybierz przygotowany plik w oknie GTK. W próbie ekranu wskaż w Rofi monitor i zmień zawartość okna w trakcie transmisji, np. wpisując znaki w terminalu. Klient sprawdza treść zwróconego pliku i odbiór zmieniających się klatek z deskryptora udostępnionego przez portal.

```sh
cc -std=gnu11 -Wall -Wextra -O2 tools/hyprland-portal-probe.c \
    $(pkg-config --cflags --libs gio-unix-2.0 libpipewire-0.3) -o /tmp/gi-portal-probe
printf 'Gentoo portal test document, unique contents\n' > "$HOME/gi-portal-test.txt"
/tmp/gi-portal-probe file "$HOME/gi-portal-test.txt"
/tmp/gi-portal-probe screen
```

## Odbiór po instalacji

| Obszar | Kryterium w tej VM | Stan |
| --- | --- | --- |
| Ochrona danych | Zgodny SHA-256 całego dysku kontrolnego po instalacji | Zaliczono. Hash pozostał `59262c628ed445f05f840afae590ddc376f8aeed5bbfa025c2419f28740cafb6`. |
| Start z dysku | Odłączone ISO i dyski pomocnicze. UEFI i system z docelowego ext4 | Zaliczono w VirtualBox. Rozruch z samego 40 GiB VDI. |
| Sesja | Logowanie i ponowne logowanie przez SDDM | Zaliczono w VirtualBox. Konto użytkownika uruchomiło sesję Wayland przez UWSM. |
| Grafika i wejście | Kompozytor, wyjście, skala i urządzenia | Sprawdzono odczyty `hyprctl`, działające skróty, wpisywanie w aplikacjach, polski układ XKB i odświeżanie obrazu w VirtualBox. Zmiana skali, fizyczna mysz, touchpad i dodatkowe monitory wymagają osobnych prób. |
| Aplikacje | Foot, Rofi, Thunar, panel, zrzut ekranu, schowek i powiadomienia | Uruchomiono Foot i Rofi skrótami, otwarto Thunar przez Rofi, zaobserwowano Waybar, wykonano zrzut przez `grim` i sprawdzono odczyt danych ze schowka. Powiadomienie wysłane przez `notify-send` było widoczne na ekranie. Próba pomocy pierwszego startu pozostaje otwarta. |
| Sieć | Ethernet, DNS i HTTPS w zainstalowanym systemie | Zaliczono. NetworkManager zgłosił połączenie, a żądanie HTTPS do Gentoo powiodło się. |
| Dźwięk | Odtwarzanie i nagranie rzeczywistego sygnału w VM | Odtworzono 997 Hz na wirtualnym wyjściu HDA i odzyskano ton z 20 fragmentów nagrania monitora tego wyjścia. Zarejestrowano 126 000 próbek. Fizyczny mikrofon wymaga osobnego testu. |
| Portale | Wybór pliku i udostępnianie ekranu | GTK zwrócił jeden URI i poprawną treść pliku o długości 45 bajtów. Po wyborze monitora `Virtual-1` klient odebrał trzy klatki 1280 × 800 i wykrył dwie zmiany obrazu. Próba dotyczy całego monitora w tej VM. |
| Administracja | Rzeczywiste uwierzytelnienie w GUI | Po rozruchu działał pojedynczy agent GTK. Anulowanie zwróciło 126. Poprawne hasło konta z `wheel` pozwoliło wykonać `id -u` jako root i zwróciło kod 0. |
| Cykl sesji | Blokada, idle, wylogowanie i wyłączenie | Sprawdzono blokadę i odblokowanie hasłem, wylogowanie do SDDM, ponowne logowanie i czyste wyłączenie systemu gościa. Automatyczna blokada po bezczynności pozostaje otwarta. |

Sonda uruchomiona w Foot po ponownym rozruchu bez ISO zakończyła 13 kontroli bez błędów i zwróciła kod 0. Testy `make check` objęły 20 kontroli modelu, planu i materiałów, w tym odmowę użycia Aquamarine 0.15.1. `make check-reference` objął cztery kontrole wykonawcy i siedem adaptera, w tym generowanie ustawień VMSVGA.

## Następne warianty kwalifikacji

| Wariant | Status | Osobne kryterium |
| --- | --- | --- |
| VirtualBox VMSVGA bez 3D / systemd / SDDM | Sprawdzona w tej VM w zakresie sesji i kluczowych funkcji | Pozostałe kontrole z tabeli oraz przyczyna jednorazowej awarii miękkiego restartu. |
| VirtualBox VMSVGA z 3D / systemd / SDDM | Eksperymentalna | Odświeżanie obrazu i działanie sesji z akceleracją |
| VirtualBox VMSVGA / systemd / TTY | Adapter offline | Ręczny start UWSM i test sesji po wylogowaniu |
| QEMU / Virtio z virgl | Zaplanowana | KMS i EGL w VM, osobny resolver z `VIDEO_CARDS=virgl`, próba rozruchu i sesji |
| OpenRC, greetd, XWayland | Zaplanowane oddzielne warianty | Adapter usług dla danego init, odpowiedni sposób logowania i aplikacja X11 odpowiednio do wybranej kombinacji |
| Intel, AMD, NVIDIA i wiele GPU | Zaplanowane oddzielne próby | Konkretny PCI ID, kernel, firmware, sterownik, konfiguracja złączy i test sesji po rozruchu |
| Wi-Fi, Bluetooth, touchpad, wiele ekranów, IME | Zaplanowane oddzielne próby | Sprzęt albo pasująca emulacja, odpowiednie usługi, logowanie i wykonanie czynności z macierzy |

Profile innych pulpitów i warianty storage zachowują własne kryteria w [katalogu funkcji](katalog.md).
