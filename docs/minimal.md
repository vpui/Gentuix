# Start z oficjalnego Gentoo Minimal

[Start GUI z małym pakietem 0.3.2](minimal-compact.md) wykorzystuje system plików oryginalnego Minimal. Poniżej opisano wcześniejsze próby, w tym wariant z pełnym LiveGUI.

## Co blokuje bezpośredni start

Na Gentoo Minimal samo dodanie bibliotek GUI nie zapewni lokalnego obrazu. W zbadanych konfiguracjach jądro włącza konsolę framebuffer, a wyłącza urządzenie framebuffer dla aplikacji i cały DRM. W próbie UEFI widać było konsolę 1024 × 768 × 32. Dostępne były urządzenia evdev do obsługi wejścia. Zarówno backend aplikacji oparty na `/dev/fb0`, jak i kompozytor oparty na `/dev/dri` wymagają interfejsu, którego w uruchomionym jądrze zabrakło. [Log bezpośredniego startu](minimal-probe.txt) · [Konfiguracja jądra Gentoo Minimal](https://github.com/gentoo/releng/blob/master/releases/kconfig/amd64/dist-amd64-livecd.config)

| Oficjalny obraz | Jądro | Grafika dla aplikacji | Wynik |
| --- | --- | --- | --- |
| `install-amd64-minimal-20260913T163055Z.iso` | 6.18.48 | DRM i FB_DEVICE wyłączone | Odczyt konfiguracji jądra z ISO |
| `install-amd64-minimal-20261101T164556Z.iso` | 6.18.57 | DRM i FB_DEVICE wyłączone | Uruchomiony w VirtualBox z UEFI. Evdev działał, dwa węzły graficzne były niedostępne |
| `install-amd64-minimal-20261122T164601Z.iso` | 6.18.64-p1 | DRM i FB_DEVICE wyłączone | Odczyt konfiguracji jądra z pobranego pliku `/boot/gentoo` |
| `install-amd64-minimal-20261129T170102Z.iso` | 6.18.65 | DRM i FB_DEVICE wyłączone | Oficjalny obraz uruchomiony w VirtualBox. Diagnostyka 0.3.0-wizard-dev działa. Launcher i oba wejścia graficzne zgłaszają brak urządzenia lub sesji |
| `livegui-amd64-20260913T163055Z.iso` | 7.2.5-gentoo-dist | DRM włączone, FB_DEVICE wyłączone | Sprawdzony osobny start w VirtualBox z UEFI i uruchomienie okna w XWayland |

Odrębna próba 0.3.0 wykorzystuje konsolę oficjalnego Minimal 20261101 do przygotowania pakietów i wykonawcy referencyjnego. Wykrywanie nośnika live, obsługa drugiej płyty, walidacja celu i zapis instalacji przeszły na oryginalnym kernelu 6.18.57. System docelowy uruchomił się później z dysku bez ISO. Próba dotyczy ścieżki konsolowej. [Próba referencyjna 0.3.0](wydanie-0.3.md).

## Bezpośredni start pakietu 0.3.0-wizard-dev z Minimal 20261129

2 grudnia 2026 VirtualBox 7.2.22 uruchomił oficjalny obraz `install-amd64-minimal-20261129T170102Z.iso` w UEFI, z 1792 MiB RAM, 2 vCPU, VMSVGA bez 3D i NAT. Gość miał dwa napędy optyczne tylko do odczytu i żadnego dysku twardego. Druga płyta zawierała pakiet instalatora i sumę kontrolną. Minimal osiągnął lokalną konsolę `/dev/tty1` na jądrze `6.18.65`. [Oficjalny katalog obrazu i podpisu](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261129T170102Z/).

- Podpis obrazu zweryfikowano kluczem wydania Gentoo. SHA-256 ISO to `b967877a9116cc11068ad83b056458b3f987c309e3191bc374d936f57249e531`. Pakiet miał SHA-256 `171c65294e556a2e0c6f73b24eaddaafef119411a1b6cf5e686ce1b946fb9ced`. W gościu sprawdzono sumę archiwum i 60 wpisów manifestu.
- `./gentoo-installer --probe` zakończył się kodem `0`. Dostępnych było osiem urządzeń evdev, trasa IPv4 z DHCP oraz odpowiedź HTTPS `200` z serwera Gentoo.
- Wywołanie bez argumentów i `--fb` zakończyły się kodem `1` z komunikatem o braku `/dev/fb0`. Nie było też `/dev/dri`; konfiguracja uruchomionego jądra miała wyłączone `CONFIG_DRM` i `CONFIG_FB_DEVICE`. `--wizard` uruchomiony jako `nobody` zakończył się kodem `1` z komunikatem o braku `DISPLAY`. `ldd` wskazał również brak bibliotek GTK 3 i jej zależności.
- Pomoc `prepare-reference.py` i `install-reference.py` uruchomiła się w Pythonie 3.14.10. Na tym wydaniu wykonano próbę startu bez zapisu dyskowego. Wyniki pełnej instalacji konsolowej z obrazu 20261101 podano wyżej. Zapis konsoli, weryfikacja podpisu i zrzuty znajdują się lokalnie w `build/minimal-start-evidence/`.

Po zweryfikowaniu i rozpakowaniu pakietu diagnozę można powtórzyć z konsoli Minimal poleceniem `./gentoo-installer --probe`. Ścieżka instalacji z konsoli używa [wykonawcy referencyjnego](wydanie-0.3.md#próba-referencyjna-w-vm).

## Start graficzny 0.3.1-dev.1 z przypiętego Minimal

Ścieżka laboratoryjna używa dwóch oficjalnych obrazów i pakietu instalatora. Najpierw uruchom zweryfikowany `install-amd64-minimal-20261101T164556Z.iso` z jądrem 6.18.57. Drugim nośnikiem jest zweryfikowany `livegui-amd64-20260913T163055Z.iso` z jądrem 7.2.5-gentoo-dist. Zestaw sprawdzano w VirtualBox 7.2.22, z UEFI, Secure Boot zastanym w stanie wyłączonym, 3072 MiB RAM, 2 vCPU, VMSVGA bez 3D, tabletem USB, NAT i płytami na kontrolerze SATA. VM ma wyłącznie nośniki optyczne tylko do odczytu. [Obraz Minimal](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261101T164556Z/) · [Obraz LiveGUI i jego podpis](https://distfiles.gentoo.org/releases/amd64/autobuilds/20260913T163055Z/) · [Klucze Gentoo](https://www.gentoo.org/downloads/signatures/)

1. Na trzecim nośniku umieść pakiet instalatora i materiały do jego weryfikacji. W konsoli Minimal zweryfikuj pakiet według README i rozpakuj jako administrator w nowym, prywatnym katalogu `mktemp -d`. Sprawdź manifest poleceniem `sha256sum -c MANIFEST.sha256`.
2. W katalogu zweryfikowanego pakietu uruchom jako root `./gentoo-installer --minimal-gui`. Narzędzie odczytuje całe ISO LiveGUI z wirtualnego napędu, sprawdza jego podpis i dwie osobne sumy plików startowych. Do weryfikacji dostarczono certyfikat publiczny Automated Weekly Release Key i podpis wskazanego ISO. Po sprawdzeniu wpisz `BOOT`, aby potwierdzić zmianę jądra i zakończenie sesji Minimal.
3. W KDE otwórz Konsole. Ponownie zamontuj trzeci nośnik i rozpakuj zweryfikowany pakiet z konta użytkownika sesji. Uruchom `./gentoo-installer` bez `sudo`. Środowisko pamięciowe pierwszego etapu kończy pracę przy przekazaniu sterowania, więc rozpakowane pliki należy udostępnić ponownie.

W próbie z 3 grudnia 2026 osiągnięto pulpit KDE z markera `gentoo_installer_kexec_trial=1`. Dostępne były DRM, evdev, XWayland i sieć. Ponowne połączenie HTTPS zwróciło 200. Tryb laboratoryjny pozostaje ograniczony do wskazanej VM bez dysku zapisu. Na standardowym kernelu Minimal nadal działa tryb konsolowy i diagnostyka.

## Mechanizm przekazania sterowania

Wariant badawczy zaczyna się w konsoli oficjalnego Minimal. Ładuje przez `kexec_file_load` jądro i initramfs z osobnego, oficjalnego LiveGUI. Parametry rozruchu wskazują optyczny obraz LiveGUI przez jego etykietę i powodują start jego własnego runtime z domyślnym overlay w pamięci. Przejście wymienia jądro i środowisko użytkownika. Od nowa uruchamia się wykrywanie urządzeń, uzyskiwanie adresu sieciowego i sesję graficzną. Na wymianę stanu sieciowego i sesji graficznej wpływają sterowniki oraz zachowanie urządzeń po ciepłym reboocie, dlatego badanie obejmuje odczyt przed i po zmianie jądra. [Parametry dracut](https://dracut-ng.github.io/dracut/man/dracut.cmdline.7.html) · [Mechanizm kexec w jądrze](https://github.com/torvalds/linux/blob/master/kernel/kexec_file.c)

`CONFIG_KEXEC=y` i `CONFIG_KEXEC_FILE=y` odczytano z konfiguracji jądra 6.18.57. `CONFIG_KEXEC_SIG` oraz `CONFIG_SECURITY_LOCKDOWN_LSM` były wyłączone. Sprawdzenie podpisu i wybór artefaktów następują przed ładowaniem. Narzędzie `tools/minimal-boot-probe.sh` przypina obraz, etykietę, wersję jądra początkowego i odciski kluczy. W trybach `--verify`, `--prompt-boot` i `--boot-confirmed-vm` odczytuje wszystkie 4 319 342 592 bajtów LiveGUI z urządzenia tylko do odczytu i wymaga poprawnego podpisu wydania. Sprawdza przypięte sumy SHA-256 kernela i initramfs po zamontowaniu tego samego obrazu. Osobny wariant laboratoryjny `--boot-host-verified-vm` polega na potwierdzeniu pełnego podpisu przez zaufany host, który następnie bezpośrednio podpina ten obraz tylko do odczytu. W tym wariancie gość sprawdza obie sumy plików startowych. Wywołanie `--verify` kończy się po weryfikacji. [Kconfig kexec](https://github.com/torvalds/linux/blob/master/kernel/Kconfig.kexec) · [Podpisy Gentoo](https://www.gentoo.org/downloads/signatures/)

### Odtworzenie pierwotnej próby z osobnym nośnikiem narzędzi

1. Pobierz oba przypięte oficjalne ISO i ich podpisy `.iso.asc`. Zweryfikuj oba podpisy kluczem Gentoo Automated Weekly Release pobranym z zaufanego źródła i przypnij pełne odciski klucza głównego i podklucza znane z instrukcji Gentoo. W tej próbie główny klucz to `13EBBDBEDE7A12775DFDB1BABB572E0E2D182910`, a podklucz podpisujący to `534E4209AB49EEE1C19D96162C44695DB9F6043D`.
2. Skompiluj `tools/minimal-kexec-probe.c` na Linuksie x86-64. Polecenie `cc -std=c11 -O2 -static -Wall -Wextra -Wpedantic -Werror tools/minimal-kexec-probe.c -o minimal-kexec-probe` przygotowuje plik dla gościa bez zależności współdzielonych.
3. Przygotuj mały obraz ISO9660 z Rock Ridge. Do katalogu głównego dodaj skompilowane `minimal-kexec-probe`, skrypty `minimal-boot-probe.sh` i `minimal-inspect.sh`, klucz wydania w pliku `gentoo-weekly.gpg` oraz podpis obrazu LiveGUI pod nazwą `livegui.iso.asc`. Możesz dodać lokalny obraz z testowym archiwum instalatora. Zachowaj prawa wykonywania narzędzi.
4. Załóż osobnego gościa VirtualBox x86-64 z UEFI, 2560 MiB RAM, 2 vCPU, VMSVGA, tabletem USB i NAT. Na kontrolerze SATA umieść oficjalny Minimal jako pierwszą płytę, oficjalny LiveGUI jako drugą i nośnik narzędzi jako trzecią. Używaj wyłącznie tych trzech nośników optycznych i ustaw start z DVD. Plik portu COM1 pozwala zachować log po zmianie jądra.
5. Po starcie Minimal zamontuj trzecią płytę tylko do odczytu pod `/mnt/probe` i uruchom `/mnt/probe/minimal-inspect.sh`. Odczytaj UEFI, stan Secure Boot i ewentualny lockdown. Skrypt próby akceptuje wyłącznie zastany Secure Boot w stanie `0`. Brak ustalonego stanu zatrzymuje próbę.
6. Na ekranie gościa uruchom `/mnt/probe/minimal-boot-probe.sh --verify`, żeby zbadać podpis bez rebootu, lub po świadomym zatwierdzeniu próby uruchom `/mnt/probe/minimal-boot-probe.sh --boot-confirmed-vm`. W kontrolowanej VM możesz użyć `--boot-host-verified-vm` po sprawdzeniu podpisu tej samej płyty na hoście. Wynik pomiaru kolejnego startu musi zawierać parametr `gentoo_installer_kexec_trial=1` oraz wersję nowego jądra. Ten parametr służy do odróżnienia przejścia od normalnego startu LiveGUI z DVD.
7. W drugim środowisku ponownie zamontuj nośnik narzędzi i wykonaj pomiar. Sprawdź urządzenia optyczne i root overlay, `/dev/dri`, XWayland, klawiaturę, mysz, `MemAvailable`, trasę domyślną oraz połączenie HTTPS po ponownym przygotowaniu sieci. Uruchom GUI z konta sesji. Do sprawdzenia zapisu używaj później osobnego jednorazowego dysku VM.

## Wynik pomiaru z 28 listopada

Próba z 28 listopada 2026 wykorzystywała VirtualBox 7.2.22r175245 i trzy napędy optyczne tylko do odczytu. Host zweryfikował podpisy obu oficjalnych ISO kluczem Gentoo Automated Weekly Release z podkluczem `534E4209AB49EEE1C19D96162C44695DB9F6043D`. Pełne czytanie drugiej płyty przez gościa okazało się wolne. Przerwano je przed zakończeniem i wykonano przejście w trybie laboratoryjnym z weryfikacją pełnego podpisu na hoście. W gościu obie sumy plików startowych przeszły kontrolę.

Początkowy Minimal 6.18.57 miał `kexec_loaded=0`, `kexec_load_disabled=0`, `SecureBoot=0` i dostępny `/usr/bin/kexec`. Przy 2560 MiB przydzielonych VM `MemTotal` wynosiło 2 491 944 KiB, a `MemAvailable` 2 240 300 KiB po starcie. E1000 działał jako `enp0s3` z adresem DHCP `10.0.2.15/24` i bramą `10.0.2.2`. Dostępne były evdev, nośniki ISO9660 i LiveOS na SquashFS. `/dev/fb0` i `/dev/dri` nie wystąpiły.

Log szeregowy potwierdził zaakceptowanie pary przez `kexec_file_load`, wejście do jądra `7.2.5-gentoo-dist` z markerem `gentoo_installer_kexec_trial=1` oraz przełączenie do rootfs LiveGUI z etykiety `gentoo-amd64-livegui`. Dracut zamontował SquashFS z overlay tmpfs. Drugie jądro ponownie wykryło kontroler SATA, E1000 i tablet USB VirtualBox. OpenRC uruchomił drugi runtime.

W drugim runtime `MemTotal` wynosiło 2 488 708 KiB, a `MemAvailable` 1 091 324 KiB. `/dev/dri/card0` i siedem urządzeń evdev były dostępne. `sr1` z LiveGUI stał się właściwym nośnikiem `/run/initramfs/live`, podczas gdy Minimal pozostał osobnym węzłem `sr0`. Wszystkie trzy napędy raportowały `RO=1`. NetworkManager ponownie skonfigurował `enp0s3` z adresem `10.0.2.15/24` i trasą `default via 10.0.2.2 ... proto dhcp`. Pomiar obejmuje stan DHCP. Odpowiedzi HTTPS nie zarejestrowano przed zakończeniem próby.

Po ekranie startowym KDE Plasma wyświetlacz pozostał czarny. `Ctrl+Alt+F1` przełączył VT i dał działającą powłokę użytkownika `gentoo` na 7.2.5. Stwierdzono obecność `/usr/lib64/libgtk-3.so.0` oraz `/usr/lib64/libjson-c.so.5` (5.4.0). Kontrola wejścia objęła klawiaturę i obecność urządzenia USB Tablet. Działanie wskaźnika i okna instalatora w sesji po kexec pozostało nieweryfikowane. [Zrzut VT1 po przejściu](minimal-kexec-vt1.png)

Pierwsza próba potwierdziła przejście do innego kernela i runtime, odzyskanie środowiska tekstowego oraz dostępność DRM i nośników. Wynik późniejszej próby z dostępnym pulpitem podano wyżej. [Pomiar osobnego startu LiveGUI](etap-a.md#gentoo-livegui)

Wybrane wiersze z próby

```text
gentoo: OK
gentoo.igz: OK
kexec_file_load accepted the kernel and initramfs.
[    0.000000] Linux version 7.2.5-gentoo-dist
[  100.276056] dracut: Mounted root filesystem LiveOS_rootfs
[  100.629537] dracut: Switching root
CONFIG_DRM=y
CONFIG_DRM_VMWGFX=m
```

## Granice dalszego wdrożenia

- Wariant z mniejszym runtime wymaga przypiętego kernela z DRM/KMS i sterownikami obsługiwanego GPU oraz sparowanego initramfs. Pakiet musi zawierać sterowniki storage, obsługę live root, wejścia i firmware oraz narzędzia potrzebne do ponownej konfiguracji sieci. Identyfikację plików, powiązanie wersji, podpisy, limit pobrania i pamięci oraz wynik przygotowania musi potwierdzić launcher przed wyświetleniem opcji przejścia. Próba optyczna eliminuje konieczność pobierania nowego runtime do RAM przed startem.
- Przypadek Secure Boot wymaga osobnego projektu zaufania. Podpis OpenPGP całego ISO służy do weryfikacji wydania. Akceptacja podpisu obrazu przez firmware, `kexec_file_load` i politykę lockdown oraz integralność zewnętrznego initramfs wymagają odrębnej weryfikacji. Podpisany UKI może wiązać kernel, initramfs i parametry przy starcie przez firmware w osobnej ścieżce. Akceptacji UKI przez wywołanie kexec nie zakładamy. [Format UKI](https://uapi-group.org/specifications/specs/unified_kernel_image/) · [Mechanizm podpisywania modułów](https://docs.kernel.org/admin-guide/module-signing.html)
- Obsługę NAT i wirtualnego GPU w VirtualBox raportuje się odrębnie od fizycznych GPU, Wi‑Fi, NVMe, kontrolerów USB, zmiany nośnika i limitów pamięci. Produkcyjny wariant musi mieć sprawdzone zachowanie po odrzuceniu podpisu, błędzie kexec, braku nośnika, nieudanym DHCP i braku obrazu.
- Własny nośnik graficzny uruchamiany z firmware jest odrębną drogą. Podstawową ścieżką rozwijania kreatora pozostaje sprawdzona sesja LiveGUI.
