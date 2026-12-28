# Kwalifikacja konfiguracji Gentoo Installer 0.3.x

## MATE 1.28.0

26 grudnia 2026. Przygotowanie z oficjalnego Gentoo Minimal amd64 `20261129T170102Z` w osobnej VM VirtualBox z UEFI, VMSVGA bez 3D, 1 vCPU, 3072 MiB RAM, NAT i AC97 z wyłączonym wejściem hosta. Cel stanowił pusty VDI 40 GiB. Osobny VDI 48 GiB z ext4 zawierał lokalne kopie stage3, DIGESTS, drzewa Gentoo i pakietu jądra. Pakiety instalatora podpisano lokalnie do testów.

- Przy pierwszym starcie `dev.29` po zmianie jądra wykonawca nie uzyskał identyfikatora dysku z udev i odmówił otwarcia kreatora. Późniejszy odczyt zwrócił prawidłowy numer. Ręcznie wznowiony interfejs nie reagował na klawiaturę i mysz. Po pełnym restarcie z Minimal zadziałały kontrola dysku i obsługa okna. Dowiązanie w `/dev/disk/by-id` już istniało, a baza udev jeszcze nie zwracała `ID_SERIAL`. `dev.32` czeka na ten wpis do 10 sekund. Poprawka ma testy kodu i wymaga próby w VM. Przyczyna braku reakcji wznowionego interfejsu pozostaje do wyjaśnienia.
- Portage w `dev.29` wybrało 256 operacji, w tym 244 binarne. Przygotowanie zatrzymało się przed zapisem na celu. Porównano sumy SHA-256 trzech dodatkowych ebuildów w VM z przypiętym drzewem `06950562eaa70c506f4058308c71f2f24010aba4` i potwierdzono stabilne oznaczenie amd64. W `dev.30` do listy MATE dołączono `gui-libs/gtk-4.22.5-r1`, `net-libs/nghttp2-1.70.0` i `x11-wm/marco-1.28.1-r2` z repozytorium Gentoo.
- W `dev.30` plany online i offline były zgodne. Po pobraniu Portage wymagało 0 KiB z sieci. Na woluminie roboczym zakończyło się 256 operacji, w tym 244 binarne i 12 ze źródeł. Przed zatwierdzeniem zapisu instalator sprawdził archiwum, w tym zwykły plik wykonywalny `/usr/bin/mate-panel`. Plan wymagał panelu 1.28.7 z flagą X.
- Kreator zainstalował systemd, GPT, ESP 512 MiB, ext4, GRUB EFI i jądro `6.18.65-gentoo-dist-bin`. Po odłączeniu ISO i roboczego VDI przeszły dwa rozruchy oraz trzy logowania przez LightDM do MATE na X11. Po wylogowaniu zmieniły się identyfikator sesji i PID PipeWire. Po restarcie zmienił się identyfikator rozruchu. UUID partycji głównej odpowiadał dziennikowi formatowania, a plik testowy zachował treść.
- Działały Marco, panel, Caja, aplet NetworkManager, Ethernet, HTTPS oraz blokowanie i odblokowanie ekranu hasłem. Przed restartem i po nim portal GTK zwrócił prawidłowe 50 bajtów pliku, a graficzny agent polkit uwierzytelnił `/usr/bin/id -u` z wyłączonym agentem tekstowym. Trzy pomiary wykryły sygnał 997 Hz na monitorze wyjścia AC97.
- Motyw Menta w `dev.30` wyświetlał bardzo ciemny tekst terminala na czarnym tle. Po testach zainstalowano na tej samej VM dwa pliki wygenerowane przez wykonawcę `dev.31` i wykonano `dconf update`. Po trzecim rozruchu oraz czwartym logowaniu zwykłe uruchomienie MATE Terminal dało jasny tekst na ciemnym tle. Wszystkie trzy klucze kolorów pozostały zapisywalne. Ponownie przeszły testy sieci, dźwięku i trwałości danych.

Próba nie obejmuje pełnej instalacji `dev.31` lub nowszej wersji, pustej pamięci podręcznej źródeł ani sprzętu fizycznego.

[Procedura instalacji](kreator-instalacja.md#mate-na-minimal) · [Test sesji](../tests/mate/README.md)

## LXQt 2.4.0 i Super+E

22 grudnia 2026. Świeża instalacja z oficjalnego Minimal amd64 `20261129T170102Z` w osobnej VM potwierdziła poprawkę skrótu z `dev.25`. Po pierwszym logowaniu i po restarcie Super+E otworzył katalog domowy. [Sonda](../tests/lxqt/shortcut.sh) sprawdziła aktywne okno X11 i potwierdziła, że jego proces uruchomił `/usr/bin/pcmanfm-qt`. Konto otrzymało konfigurację przy tworzeniu. Nie wymagało ręcznego kopiowania pliku ani przeładowywania Openboxa.

- **Środowisko.** VirtualBox, 1 vCPU, 3072 MiB RAM, VMSVGA bez 3D, UEFI, NAT, AC97 z wyłączonym wejściem hosta. Pusty cel 40 GiB i osobny wolumin roboczy ext4 48 GiB. Użyto lokalnych kopii stage3, DIGESTS, drzewa Gentoo i pakietu jądra. Pakiety instalatora podpisano lokalnie do testów.
- **Plan.** W `dev.27` kontrola zatrzymała przygotowanie przed zapisem na celu. Portage wybrało 11 dodatkowych ebuildów. Sprawdzono oznaczenie stabilności amd64 i porównano sumy SHA-256 każdego ebuilda w VM z przypiętym drzewem `06950562eaa70c506f4058308c71f2f24010aba4`. W `dev.28` dopuszczono te wersje w profilu LXQt. Powtórzenie z Minimal na zachowanym woluminie roboczym dało zgodne plany online i offline. Wykonano 178 operacji, w tym 155 binarnych i 23 ze źródeł.
- **Instalacja.** Ten sam kreator `0.3.2-dev.28` przygotował i zweryfikował archiwum, a następnie zainstalował system na pustym VDI. Sprawdzono systemd, GPT, ESP, ext4, jądro `6.18.65-gentoo-dist-bin` i GRUB EFI. Po odłączeniu ISO i roboczego VDI przeszły dwa rozruchy z celu i trzy logowania SDDM do LXQt na X11. UUID partycji głównej odpowiadał dziennikowi formatowania, identyfikator rozruchu zmienił się po restarcie, a plik testowy zachował treść.
- **Openbox.** W przygotowanym systemie `/etc/skel/.config/openbox/rc.xml` miał tryb 0600, a katalog 0700. Na nowym koncie właścicielem obu był użytkownik i tryby pozostały takie same. Przed restartem i po nim plik użytkownika miał sumę SHA-256 `8b3a91d721c1d72a4c97c4f166a836744f8a239c755f58b64dadec9458f450c2`. Suma oryginalnego `/etc/xdg/openbox/rc.xml` pozostała zgodna z pakietem.
- **Sesja.** Sprawdzono QTerminal, aplet NetworkManager na panelu, Ethernet, HTTPS i blokadę z uwierzytelnieniem. Przed restartem i po nim potwierdzono graficzne polkit i wybór pliku przez natywny portal LXQt, w tym wywołanie D-Bus i zawartość pliku. Zmieniły się identyfikator sesji i PID PipeWire po wylogowaniu. Załadowany moduł dzwonka X11 odpowiadał sumie z kompilacji, a cztery pomiary wykryły sygnał 997 Hz na monitorze wyjścia AC97. Po wylogowaniu stwierdzono dwa wywołania obsługi dzwonka bez wykrytej awarii w sprawdzonych dziennikach.

[Procedura testu](../tests/lxqt/README.md). XScreenSaver 6.12 nadal ostrzega o starej wersji. Próba nie obejmuje startu od pustego cache, dwóch vCPU ani sprzętu fizycznego.

## Cinnamon 6.6.9

21–22 grudnia 2026. Lokalny pakiet QA `0.3.2-dev.27` zainstalował Gentoo z kreatora GTK uruchomionego na oficjalnym Minimal amd64 `20261129T170102Z`. Próba obejmowała VirtualBox 7.2.22, 1 vCPU, 3072 MiB RAM, VMSVGA bez 3D, NAT i AC97 z wyłączonym wejściem hosta. Celem był pusty VDI 40 GiB. Osobny VDI 48 GiB zawierał wolumin ext4 `GENTUIX_WORK` i lokalne kopie stage3, DIGESTS, repozytorium i pakietu jądra.

1. W `dev.26` Portage wybrało ebuild zamiast wcześniejszego pakietu binarnego. Kontrola planu zatrzymała przygotowanie. Po sprawdzeniu ebuilda w repozytorium `06950562eaa70c506f4058308c71f2f24010aba4` dodano do profilu Cinnamon dokładnie `dev-python/fastjsonschema-2.22.2::gentoo`. W `dev.27` plany online i offline były zgodne. Portage wykonało 232 transakcje, w tym kompilację tego pakietu w kroku 140.
2. Przygotowanie zakończyło się 21 grudnia. Upłynął czas na zatwierdzenie zapisu. Następnego dnia po ponownym starcie z Minimal odtworzono dziennik ext4 woluminu roboczego i sprawdzono go ponownie offline. Kreator zweryfikował przygotowane archiwum i po zatwierdzeniu zainstalował systemd, GPT, ESP, ext4 i GRUB EFI. Wykonawca potwierdził synchronizację i odmontowanie systemu. Próba objęła wznowienie z przygotowanego archiwum.
3. Po odłączeniu ISO i roboczego VDI potwierdzono trzy rozruchy z celu oraz cztery logowania przez LightDM do `cinnamon2d` na X11. UUID partycji głównej odpowiadał zapisowi z formatowania. Wylogowanie i ponowne logowanie zmieniły identyfikator sesji i PID PipeWire. Oba restarty zmieniły identyfikator rozruchu. Suma pliku testowego pozostała zgodna.
4. Sprawdzono Nemo, terminal, stan połączenia w panelu, Ethernet i HTTPS, blokadę i odblokowanie oraz odczyt ustawień przez portal. Przed pierwszym restartem i po nim potwierdzono graficzne uwierzytelnienie polkit i wybór pliku przez portal. Ślad D-Bus wskazał GTK. Zgadzały się ścieżka i zawartość pliku. PipeWire i WirePlumber działały po każdym logowaniu. Sonda wykryła sygnał 997 Hz na monitorze wyjścia AC97.

**Otwarte opóźnienie przy restarcie.** Po `systemctl reboot` z aktywnego terminala graficznego systemd czekał około 90 s na zamknięcie `session-7.scope`, a następnie zakończył pięć procesów pomocniczych Cinnamon. Podczas drugiego restartu przez `cinnamon-session-quit --reboot` z potwierdzeniem w oknie Cinnamon poprzednia sesja zakończyła się prawidłowo. GRUB pojawił się po około 10 s. Przyczyna różnicy pozostaje do ustalenia. Końcowe wyłączenie z menu zakończyło się synchronizacją dysków i wyłączeniem VM.

[Procedura i sondy](../tests/cinnamon/README.md) uwzględniają nazwę procesu rozpoznaną w Gentoo. Sondę poprawiono po zbudowaniu pakietu QA. Do powtórzenia pozostają oba warianty restartu oraz nieprzerwana instalacja od pustego cache. Wyniki dotyczą programowego renderowania w tej VM.

## LXQt, regresja Super+E, 21 grudnia 2026

Na dysku różnicowym z systemem zainstalowanym przez `dev.24` odtworzono błąd Openboxa. Super+E wywoływał nieobecny `kfmclient`. W gościu wykonano funkcję generującą konfigurację z `dev.25` na domyślnym pliku Openbox 3.6.1-r11. Wynik trafił na konto testowe w `~/.config/openbox/rc.xml` z trybem 0600 w katalogu 0700. Suma SHA-256 pliku pakietu pozostała bez zmian. Po przeładowaniu Openboxa oraz po miękkim restarcie i ponownym logowaniu przez SDDM skrót otworzył katalog domowy. X11 potwierdził klasę okna `pcmanfm-qt`.

Użyto VirtualBox, UEFI, VMSVGA, 1 vCPU, 3072 MiB i samego VDI. Sieć i dźwięk były odłączone. Ten test obejmuje istniejącą sesję. W nowej instalacji preparer tworzy szablon w `/etc/skel`, a wykonawca sprawdza jego sumę, właściciela i tryb w archiwum. Nazwa manifestu LXQt zawiera prefiks sumy szablonu. Starsze materiały pozostają na woluminie. Utworzenie nowego konta z tym szablonem potwierdziła [kolejna próba z Minimal](#lxqt-240-i-supere). [Procedura](../tests/lxqt/README.md).

## LXQt 2.4.0, 14 grudnia 2026

Próba objęła lokalne pakiety QA dla amd64. Użyto oficjalnego Gentoo Minimal `20261129T170102Z`, jednego napędu optycznego i bootstrapu z lokalnego serwera TLS. Bootstrap pobrał 114,4 MiB ze 122 zakresów LiveGUI. Uruchomienie kreatora wymagało przejścia do dołączonego środowiska graficznego z innym jądrem. Próba nie obejmowała GitHub Releases.

1. Na pustym VDI 40 GiB i osobnym roboczym VDI 48 GiB kreator `0.3.2-dev.23` przygotował 178 transakcji z repozytorium Gentoo `06950562eaa70c506f4058308c71f2f24010aba4`. Użyto lokalnej kopii stage3, DIGESTS, repozytorium i pakietu jądra. Plan online i powtórzenie offline były zgodne. Portage wykonał 166 operacji binarnych i 12 ebuildów. Sprawdzono użycie poprawki PipeWire 1.6.9 podczas kompilacji, tryb 0644 pliku i 0755 katalogów. Panel 2.4.1-r2 zbudowano z obsługą XEmbed dla nm-applet.
2. Pierwszy system uruchomił się bez ISO. Po zalogowaniu odczyt `/etc/xdg/xdg-desktop-portal/portals.conf` zakończył się odmową z powodu 0700 na katalogu nadrzędnym. Poprawiono wspólnego wykonawcę konfiguracji pulpitów. Przy tworzeniu katalogów publicznych ustawia on 0755 niezależnie od umask. Zachowuje uprawnienia istniejących katalogów i prywatne katalogi użytkownika.
3. Na kolejnym pustym VDI 40 GiB uruchomiono kreator `0.3.2-dev.24` z Minimal i zweryfikowano ponownie archiwum przygotowane przez dev.23. Podczas pierwszej weryfikacji maszyna z 2 vCPU i 4096 MiB przestała odpowiadać. Przyczyna pozostaje nieustalona. Cel był nadal pusty. Po ponownym starcie i sprawdzeniu ext4 dysku roboczego offline ukończono instalację z 1 vCPU i 3072 MiB. Bez ręcznej zmiany konfiguracji na zainstalowanym systemie. Środowisko testowe obejmowało VirtualBox, UEFI, GPT, ext4, systemd, jądro 6.18.65, GRUB EFI, VMSVGA bez 3D, NAT i AC97.
4. Odłączono ISO i dysk roboczy. Sprawdzono dwa rozruchy z celu, w tym miękki restart z aktywnego pulpitu, i trzy logowania przez SDDM. Po wylogowaniu zmieniły się identyfikator sesji i PID PipeWire. Przeszły kontrole X11, Openbox, QTerminala, PCManFM-Qt, panelu i menu NetworkManagera, Ethernetu i HTTPS, ustawień portali XDG i GTK, graficznego polkit, blokady i odblokowania. Przed restartem i po nim portal LXQt zwrócił wybrany plik. Potwierdzono ścieżkę wywołania przez D-Bus i zawartość pliku. Zachowano locale pl_PL.UTF-8, układy pl,us oraz Europe/Warsaw.
5. Załadowany moduł PipeWire odpowiadał sumie z kompilacji. Cztery próby wykryły sygnał 997 Hz na monitorze wyjścia AC97. Po wylogowaniu odnotowano dwa wywołania obsługi dzwonka X11 bez wykrytej awarii w sprawdzonych dziennikach. Host nie udostępniał mikrofonu.

[Procedura i sondy sesji](../tests/lxqt/README.md) dotyczą tego wariantu. Pozostają do sprawdzenia powtarzalność z dwoma vCPU, pełny proces bez przygotowanego cache na jednym pakiecie, inny sprzęt, OpenRC, skalowanie Qt, fizyczne wejście audio oraz udostępnianie ekranu. XScreenSaver 6.12 wyświetla ostrzeżenie o starej wersji. Nowszy wariant wymaga kolejnej próby logowania i blokady.

## Wcześniejsze próby 0.3.0

Macierz dotyczy lokalnej wersji testowej amd64. Zachowuje wyniki dla konkretnych obrazów, ustawień i dysków VM. Zmiana obrazu startowego, wariantu GPU, init, układu dysku lub pulpitu tworzy osobny przypadek.

| Pakiet z 3 grudnia 2026 | SHA-256 |
| --- | --- |
| `0.3.0-rc-local` | `242b0ce8fe49ab5c88e7510a006f0b1497829ac597dd0fd653627500c7331c0f` |
| `0.3.0-rc2-local` | `8486249b72605bbc076671d19e7a435c9208975bef37e00111bfd83750313bb2` |

Do prób użyto przypiętych obrazów. Ponownie zweryfikowano podpis Minimal `install-amd64-minimal-20261101T164556Z.iso` i odczytano SHA-256 `8a1ff6aec1355d055fad53d22d93b91138d09874e648811b5aa0e032536028d3`. [Katalog obrazu Gentoo](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261101T164556Z/).

## Przypadki z dowodem działania

| Przypadek | Konkretna konfiguracja | Dowód i granice |
| --- | --- | --- |
| Start kreatora | VirtualBox 7.2.22, UEFI, VMSVGA bez 3D, oficjalny LiveGUI `20260913`, kernel `7.2.5-gentoo-dist`, KDE Plasma i XWayland | `0.3.0-rc2-local` przeszedł zwykły start, import przez AT-SPI i test widżetów przy skali 125%. `0.3.0-wizard-dev` przeszedł także próbę odrzucenia błędnego JSON i eksportu. [Protokół startu](livegui-030.md) |
| Konsola po instalacji, PL | VirtualBox, oficjalne Minimal `20261101`, UEFI bez Secure Boot, glibc, Gentoo `23.0/desktop/systemd`, GPT/ESP/ext4/GRUB, `gentoo-kernel-bin` `6.18.65`, Ethernet z NAT. `pl_PL.UTF-8`, klawiatura `pl`, `Europe/Warsaw` | Po instalacji z konsoli uruchomiono sam 32 GiB VDI dwukrotnie. Działały logowanie, sudo, DHCP, DNS i HTTPS. [Pomiary](reference-030-vm.txt) |
| Konsola po instalacji, EN | Ta sama konfiguracja VirtualBox/UEFI/systemd/ext4. `en_US.UTF-8`, klawiatura `us`, `UTC` | Instalacja `0.3.0-rc-local` na pustym 32 GiB VDI, dwa rozruchy bez ISO, logowanie i sudo, obie partycje zamontowane, DHCP, DNS i HTTPS. Na drugim rozruchu zweryfikowano `multi-user.target` po zastosowaniu opisanej niżej poprawki. |
| Hyprland po instalacji z Minimal, PL | VirtualBox, oficjalne Minimal `20261101`, glibc, systemd, UEFI, GPT/ESP/ext4/GRUB, Hyprland `0.57.2`, SDDM/UWSM, VMSVGA bez 3D, Wayland, `pl_PL.UTF-8`, XKB `pl,us` | Na 40 GiB VDI sprawdzono sesję, portal wyboru pliku i ekranu, polkit, dźwięk cyfrowy, aplikacje i ponowne logowanie. Po wcześniejszej panice PID 1 zaliczono siedem restartów i trzy kolejne pod obciążeniem. Przyczyna pojedynczej paniki pozostaje otwarta. [Sesja i restarty](hyprland-vm.md) |
| Hyprland po instalacji z LiveGUI, EN | VirtualBox, LiveGUI `20260913`, kreator GTK przez XWayland. Ten sam wariant systemd i Hyprlanda. Interfejs PL, system `en_US.UTF-8`, regionalne `pl_PL.UTF-8`, konsola `pl`, XKB `us,pl`, `UTC` | `0.3.0-rc2-local` przeszedł zatwierdzenie w GTK, zapis na pustym VDI, kontrolę dysku sąsiedniego, dwa rozruchy i logowania bez ISO, 13 kontroli sesji oraz graficzne uwierzytelnienie polkit. Skonfigurowane locale działało od pierwszego startu. |
| Hyprland z kreatora uruchomionego na oficjalnym Minimal | VirtualBox 7.2.22, Minimal `20261129`, kompaktowe jądro graficzne, GTK/Xorg, UEFI, VMSVGA bez 3D, systemd, GPT/ESP/ext4/GRUB, Hyprland `0.57.2`, język PL | Lokalny `0.3.2-dev.3` zweryfikował wcześniej przygotowane materiały, przyjął zgodę w GTK i ukończył instalację na pustym VDI 40 GiB. Dwa rozruchy i logowania przez SDDM do Wayland z samego VDI, 13 zaliczonych kontroli sesji oraz osobno Rofi z Thunarem, polkit i blokada ekranu. [Procedura i wynik](kreator-instalacja.md#stan-kwalifikacji). |
| Start narzędzi na Minimal | VirtualBox, oficjalne Minimal `20261101` i `20261129`, jądra `6.18.57` i `6.18.65`, UEFI i lokalna konsola | `--probe` działa również w `0.3.0-rc-local` na `20261101`. Bezpośrednie GUI jest zablokowane przez brak sesji i urządzeń `/dev/dri` oraz `/dev/fb0`. [Raport Minimal](minimal.md) |

### Konsola EN i poprawka rozruchu

Wersja `0.3.0-rc-local` ukończyła dziewięć etapów i odmontowała dysk. Plan `ac016839b2c3a5ae28415656dcdc753161ce07f3846280fe51e2783a8c1202d5` wskazywał jednorazowy VDI `4bf4f8fe-1ef9-4e61-b655-29fb22d714b3`. Podczas obu rozruchów do VM był podłączony tylko ten dysk. Identyfikatory rozruchów to `29f214f4-1104-4df0-88d3-f3b02fa76350` oraz `f4689597-7fe8-4ab0-98b2-b05906a82fa1`. `LANG` w powłoce i ustawienie systemowe miały wartość `en_US.UTF-8`, a połączenie HTTPS działało po obu logowaniach.

Pierwszy start ujawnił odziedziczone `graphical.target` ze stage3. Wykonawca `0.3.0-rc2-local` ustawia `multi-user.target` dla profilu bez pulpitu. Tę operację sprawdzono na już zainstalowanym VDI i potwierdzono poprawny cel systemd po restarcie. Pakiet `0.3.0-rc2-local` przeszedł też 38 testów C i Python, w tym sprawdzenie wywołania `systemctl --root=/ set-default multi-user.target`. Zapis planu, instalacji, ustawień i prób rozruchu jest w `build/release-030-evidence/`.

### Hyprland EN od zatwierdzenia w GTK do logowania

Wersja `0.3.0-rc2-local` uruchomiła się w sesji KDE Plasma na oficjalnym LiveGUI. Zwykły użytkownik miał UID 1000, zerowe capabilities, `NoNewPrivs=1` i seccomp. Test widżetów na XWayland sprawdził fokus, przewijanie, zachowanie wyboru z zamkniętej listy i zachowanie ustawienia eksperckiego po zmianie widoku. Właściwy kreator wczytał szkic przez AT-SPI i przyjął zgodę po wyborze docelowego VDI.

Plan `fb1eb10e7d53de28cb9d9ff54397168d3a0009d64d0553a8324c185a74044d2d` zawierał 762 pakiety i wskazywał pusty 40 GiB VDI `e63f1685-65e4-4fe4-b369-3c5aaad096bb`. Wykonawca ukończył dziewięć etapów i odmontował system. Pełny SHA-256 niezależnego kontrolnego VDI 256 MiB pozostał `a6d72ac7690f53be6ae46ba88506bd97302a093f7108472bd9efc3cefda06484`.

Po odłączeniu wszystkich ISO i pozostałych dysków Gentoo uruchomił się z ext4, a SDDM zalogował `wizardqa` do Hyprlanda 0.57.2 przez UWSM. Sonda wykonana w Foot zaliczyła 13 kontroli, między innymi wyjście i wejście, usługi sesji, urządzenia PipeWire, HTTPS, interfejsy FileChooser i ScreenCast, Noto Sans oraz schowek. `LANG=en_US.UTF-8`, `LC_TIME=pl_PL.UTF-8` i `UTC` działały od pierwszego startu. Skrót Super+F1 otworzył angielską pomoc. Sprawdzono ręczną blokadę i odblokowanie hasłem.

Miękki restart z tego samego VDI zmienił identyfikator rozruchu z `c39ce163-8426-4296-a0ff-99592315e19e` na `a4c67ac2-cb42-42ad-9fdf-f520068d7e4e`. SDDM ponownie uruchomił aktywną sesję Wayland. Kompozytor zgłosił `Virtual-1`, a HTTPS zwróciło 200. W dialogu GTK uwierzytelniono `pkexec --disable-internal-agent /usr/bin/id -u`. Polecenie zwróciło UID 0 i kod 0. Zrzuty, dziennik instalacji i wynik sondy zapisano w `build/release-030-evidence/`. Odbiór klatek ekranu, wybór pliku i odtworzenie oraz rejestrację tonu udokumentowano w wariancie PL dla tego samego profilu GPU i sesji. [Testy funkcjonalne wariantu PL](hyprland-vm.md#odbiór-po-instalacji).

## Zakres poza sprawdzonymi przypadkami

| Przypadek | Status i brakujący dowód |
| --- | --- |
| Minimal `20261101` w QEMU, system bez pulpitu | Eksperymentalny. W bieżącym laboratorium brakuje `qemu-system-x86_64`. Potrzebny pełny test OVMF, topologii, zapisu i rozruchu ze wskazanego dysku. Sprawdzoną alternatywą jest VirtualBox. |
| LiveGUI i Hyprland w QEMU z virtio-gpu/virgl | Zaplanowany. Wymaga rozwiązania pakietów z `VIDEO_CARDS=virgl`, adaptera, testów KMS/EGL i sesji. |
| Oficjalny Minimal z drugim jądrem i runtime | Eksperymentalny. Kwalifikacja 0.3.0 potwierdziła przejście do drugiego kernela, konsolę, urządzenia i DHCP. [Późniejsze próby](minimal.md#start-graficzny-031-dev1-z-przypiętego-minimal). |
| VirtualBox VMSVGA z 3D | Eksperymentalny. Zaobserwowano zatrzymanie obrazu i awarię agenta polkit. Wariant programowy bez 3D ma odrębne wyniki. [Raport GPU](hyprland-vm.md#wykonanie-instalacji) |
| Inne pulpity, OpenRC, BIOS i Secure Boot ([nowsze próby w QEMU](rozruch-i-szyfrowanie.md)), instalacja wyłącznie z binarek, inne układy dysku i sprzęt fizyczny | Zaplanowane oddzielnie. Wymagania i kryteria odbioru pozostają w [katalogu funkcji](katalog.md). |

Wszystkie powyższe wyniki dotyczą VM. Testy z wirtualnym audio i Ethernetem nie kwalifikują fizycznego mikrofonu, Wi-Fi ani urządzeń wejściowych i GPU innych niż wskazane w protokole.
