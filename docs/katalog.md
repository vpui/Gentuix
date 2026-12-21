# Katalog produktu i warunki ukończenia

Gentoo Installer ma składać system z wybranych profili sprzętu, systemu bazowego, pulpitu i usług. Środowisko, w którym działa instalator, jest niezależne od środowiska instalowanego. Wybór Hyprlanda jako celu można przygotować z LiveGUI w KDE Plasma.

## Statusy i zakres dowodu

| Status | Co potwierdzono |
| --- | --- |
| Zweryfikowane | Funkcja przeszła przypisany test. Wynik dotyczy wymienionych obrazów, konfiguracji i sprzętu. |
| Planowanie | Opcja może uczestniczyć w budowie planu. Deklaracje pakietów i plan wymagają kwalifikacji instalacji. |
| Kandydat | Zidentyfikowano źródła i ograniczenia, a integracja oraz próby rozruchu są przed projektem. |
| W kwalifikacji | Trwa próba techniczna i gromadzenie dowodów. |
| Planowane | Ustalono zależności i kryteria. |
| Zablokowane | Konkretne wymaganie techniczne lub brak zatwierdzonego źródła powstrzymuje dany wariant. |

W interfejsie status planowania i status instalacji są osobnymi informacjami. Profil instalacyjny kwalifikuje się do oznaczenia jako obsługiwany po instalacji, starcie z dysku bez ISO oraz wykonaniu testów dla danej macierzy init, kernela, rozruchu, systemu plików, grafiki i sesji. Raport VM i raport sprzętu fizycznego mają osobne wpisy.

## Rejestr środowisk docelowych

Wersje w tabeli pochodzą z metadanych oficjalnego drzewa Gentoo `06950562eaa70c506f4058308c71f2f24010aba4` (27 listopada 2026, 15:31 UTC). Podaję najwyższe zweryfikowane wersje metapakietów lub menedżerów z keyword `amd64` w migawce. Keyword jest wejściem do rozwiązania Portage, a wynik zależy też od profilu, USE, masek, ABI i wybranego zestawu usług.

| ID | Środowisko | Status i źródło | Zależności i konfiguracja pierwszej kwalifikacji | Testy charakterystyczne |
| --- | --- | --- | --- | --- |
| `plasma` | KDE Plasma | 6.7.6 zainstalowana z Minimal przez `0.3.2-dev.17` na pustym VDI. VirtualBox 7.2.22, systemd, UEFI, VMSVGA bez 3D i ext4. Sprawdzono ponowne logowanie po przebudowie PipeWire na tym samym VDI. | KWin Wayland, D-Bus, logind, PAM, SDDM, portal KDE, NetworkManager i PipeWire. | Dwa rozruchy bez ISO, SDDM, Dolphin, polkit, blokada, wybór pliku, udostępnianie ekranu, Ethernet i odtwarzanie z przechwyceniem przez wirtualny monitor AC97. Świeżą instalację `.18` zablokowała zmiana zawartości binhosta. Próbę powtórzono lokalnym kandydatem `.19` z dopuszczoną kompilacją przypiętego Breeze Icons. [Wynik lokalny](kreator-instalacja.md#rozszerzona-próba-kde-plasma) |
| `gnome` | GNOME | Shell i Mutter 50.6 sprawdzone w VirtualBox 7.2.22 na systemd, UEFI, VMSVGA bez 3D i ext4. | GDM, PAM, D-Bus, logind, portal GNOME, Nautilus, GNOME Console, NetworkManager i PipeWire. | Dwa rozruchy, logowanie, Wayland, wybór pliku, Ethernet i odtwarzanie sprawdzone od pustego VDI. Blokada, dostępność, dodatkowe funkcje portali i OpenRC wymagają odrębnych prób. [Wynik lokalny](kreator-instalacja.md#gnome-na-minimal) |
| `xfce` | Xfce | Xfce 4.20 sprawdzone w VirtualBox 7.2.22 na systemd, UEFI, VMSVGA bez 3D i ext4. | Xorg, Xfwm, LightDM z greeterem GTK, polkit, blokada PAM, portal GTK, NetworkManager, PipeWire i WirePlumber. | Dwa rozruchy bez ISO, logowanie, terminal, Thunar, polkit, blokada, wybór pliku, Ethernet i odtwarzanie sprawdzone od pustego VDI. Wayland, OpenRC i sprzęt fizyczny wymagają odrębnej kwalifikacji. [Wynik lokalny](kreator-instalacja.md#xfce-na-minimal) |
| `lxqt` | LXQt | Kandydat 2.4.0. Kreator z oficjalnego Minimal, dwa rozruchy bez ISO i trzy logowania w VirtualBox, UEFI, systemd, ext4, VMSVGA bez 3D, 1 vCPU. | X11, Openbox, SDDM, PCManFM-Qt, QTerminal, polkit, NetworkManager z ikoną w panelu, portal plików LXQt, PipeWire i blokada XScreenSaver. [Próba dev.23 i dev.24](kwalifikacja-0.3.md#lxqt-240-14-grudnia-2026). | Dwa vCPU, skalowanie Qt, nowsza blokada, inny sprzęt, pełna próba jednej wersji bez cache. [Gentoo Packages](https://packages.gentoo.org/packages/lxqt-base/lxqt-meta) |
| `cinnamon` | Cinnamon | Kandydat wykonawczy 6.6.9. | LightDM, Xorg z programowym renderowaniem, Muffin, polkit w powłoce, wewnętrzny agent NetworkManager, GTK i portal XApp. | Sesja i blokada Cinnamon, Nemo, sieć, dźwięk i portal plików wymagają testów po instalacji. Wayland wymaga osobnego wariantu. [Gentoo Packages](https://packages.gentoo.org/packages/gnome-extra/cinnamon) |
| `mate` | MATE | Kandydat wykonawczy 1.28.0. | LightDM, Xorg, Marco, agent MATE, PAM, portal GTK i PipeWire. | Marco, Caja, przełączanie źródeł audio, blokada i logowanie wymagają testów po instalacji. [Gentoo Packages](https://packages.gentoo.org/packages/mate-base/mate) |
| `hyprland` | Hyprland | Profil priorytetowy. Rozruch i podstawowa sesja sprawdzone w VirtualBox VMSVGA bez 3D. Pełny odbiór i pakiet do dystrybucji pozostają otwarte | Lua i konfiguracja przypisana do wersji, DRM/KMS, logind, UWSM dla pierwszego wariantu systemd, PipeWire, portal Hyprland i zestaw narzędzi sesji. | Rozruch i pełny test sesji, w tym dwa urządzenia wejścia, portal przechwytywania, lock, monitor i wylogowanie. [Projekt profilu Hyprland](hyprland.md) · [wynik w VirtualBox](hyprland-vm.md) |
| `sway` | Sway | Kandydat, `gui-wm/sway` 1.12-r2 | Wayland, odpowiedni slot wlroots, DRM/libinput i obsługa sesji przez libseat, wybrany portal wlroots, terminal, blokada, idle i powiadomienia. Flagi X używane wyłącznie dla zgodnej konfiguracji XWayland. | Konfiguracja Sway, uruchomienie terminala skrótem, portal i przechwytywanie, hotplug wyjścia i wylogowanie. [Gentoo Packages](https://packages.gentoo.org/packages/gui-wm/sway) |
| `i3` | i3 | Kandydat wykonawczy 4.25.1. | Wspólny LightDM na X11, XKB, i3status, dmenu, Thunar, terminal Xfce, polkit, NetworkManager, i3lock z PAM, PipeWire i portal GTK. | Sprawdzić świeżą instalację i rozruch, skróty, ponowne logowanie, blokadę i usługi sesji. [Gentoo Packages](https://packages.gentoo.org/packages/x11-wm/i3) |
| `none` | System bez pulpitu | Konfiguracja referencyjna 0.3.0 sprawdzona w VirtualBox | Stage3 amd64 glibc/systemd, UEFI, ext4, TTY, sudo dla konta lokalnego i Ethernet z DHCP przez systemd-networkd. Opcjonalny SSH pozostaje osobną pracą. | Z dysku bez ISO sprawdzono rozruch, logowanie, sudo, DHCP, DNS i HTTPS. [Próba referencyjna](wydanie-0.3.md) |

### Rozszerzanie rejestru

Identyfikator profilu jest trwały i niezależny od tłumaczenia. Każdy wpis powinien nosić wersję schematu, klucze tekstów, zakres init/libc/architektury, warianty GPU, wymagane i opcjonalne role, identyfikatory adapterów, politykę źródeł, warunki zgodności i odwołania do dowodów. Rejestr danych może dodawać profile i kombinacje istniejących adapterów bez przebudowania aplikacji. Nowy typ operacji wykonawczej wymaga jawnego adaptera oraz review. Definicje profilu zawierają deklaracje, których walidator użyje do wyboru zatwierdzonych, wersjonowanych typów operacji.

## Funkcje instalatora

| Obszar | Status | Zależności oraz warunek ukończenia |
| --- | --- | --- |
| Start na LiveGUI | Kreator 0.3.0-wizard-dev sprawdzony w VirtualBox na LiveGUI 20260913 | Podpisane ISO, kontrola integralności pakietu, XWayland, start z launchera, import przez AT-SPI i klawiaturę, eksport, skala 125% i zakończenie z kodem 0. [Raport startu](livegui-030.md) |
| Bezpośredni start graficzny na oficjalnym Minimal | Zablokowany na Minimal 20261101 i 20261129 sprawdzonych w VirtualBox | W 0.3.0-wizard-dev diagnostyka działa na 20261129. Brak `DISPLAY`, DRM i urządzenia framebuffer uniemożliwia uruchomienie bieżących trybów graficznych. [Raport startu](minimal.md) |
| Instalacja z konsoli oficjalnego Minimal | Wykonawca referencyjny sprawdzony w VirtualBox na 20261101 | Przygotowanie zweryfikowanych materiałów, wybór i zatwierdzenie dedykowanego VDI oraz rozruch i logowanie bez ISO. [Próba referencyjna](wydanie-0.3.md#próba-referencyjna-w-vm) |
| Oficjalny Minimal z dalszym przejściem do runtime | Eksperymentalne, sprawdzony start pulpitu w optycznej VM VirtualBox | Przypięte Minimal 20261101 i LiveGUI 20260913, UEFI, 3072 MiB RAM, DRM i ponowna konfiguracja sieci. Wariant z dyskiem do instalacji i zgodność z Secure Boot wymagają osobnych prób. [Opis](minimal.md) |
| Dedykowany nośnik graficzny | Planowane | Podpisana kompozycja ISO/runtime, testy UEFI/BIOS na odrębnych typach nośnika. Dowody odnoszą się do tego nośnika. |
| Kreator i model | Instalacja referencyjna sprawdzona w VirtualBox | Osiem kroków, szkic i import preferencji, podsumowanie i ponowna walidacja. Dla Hyprlanda można otworzyć przygotowany plan, potwierdzić cel i przeprowadzić instalację z GUI. [Wynik próby](kreator-instalacja.md) |
| Trzy poziomy obsługi | Zaimplementowane, sprawdzone w VM dla 0.2.0 | Wspólny model zachowuje ustawienia. Test 0.3.0 pod Xvfb potwierdził fokus i przewijanie do wyniku wyszukiwania oraz objaśnienie zmian ukrytych po zmianie widoku. |
| Lokalizacja interfejsu | PL i EN sprawdzone w kwalifikacji 0.3.0, DE do weryfikacji | Katalogi INI, stabilne klucze, liczba mnoga, fallback i jawny stan recenzji. Kontrola kompletności w budowie. Potrzebne testy pseudolokalizacji, alfabetów nielacińskich, układu RTL, fontów i skalowania całego układu. |
| Lokalizacja celu | Sprawdzona kombinacja PL/EN w VirtualBox | W sesji docelowej sprawdzono angielski język, polskie formaty, dwa układy graficzne i strefę UTC. Katalog fontów i IME oraz kolejne języki wymagają odrębnych prób. [Wynik próby](kreator-instalacja.md) |
| Dostępność GUI | Planowane | Semantyczne role kontrolek, widoczny fokus, przewidywalna kolejność, pełna obsługa bez myszy, zgłaszanie błędów, reflow, kontrast i czytnik ekranu. Testy klawiatury, powiększenia 200%, długiego tłumaczenia i integracji dostępności danego backendu. |
| Granica uprawnień | W kwalifikacji | Konto procesu, grupy, ACL i capabilities oraz deskryptory udokumentowane i sprawdzone przez test dostępu do nieużywanej testowej partycji VM. Silnik przyjmuje wersjonowane, typowane żądania i ponownie wiąże zweryfikowany cel z zatwierdzonym planem. |
| Profil, stage3, libc i init | Planowanie | Pierwszy kandydat amd64 23.0, glibc i systemd. OpenRC kwalifikować z odpowiednim stage3/profilem i adapterem usług, następnie osobno pozostałe biblioteki C. Testy podpisu, zgodności ABI, boot, restart i działanie usług. Profile systemowe są danymi Portage z przypiętej rewizji. |
| Podstawy, konta i uprawnienia | Planowanie | Hostname, strefa i zegar, lokalizacja, użytkownicy i jawna polityka administratora. Testy logowania zwykłego i administracyjnego, poprawnych uprawnień katalogów domowych, przekazywania sekretów spoza planu oraz ich braku w logach. |
| Portage i polityka binarna | Ścieżka referencyjna z preferencją binarek sprawdzona w VirtualBox | Portage wiąże przygotowanie z przypiętym stage3 i drzewem, używa reguł stable i @FREE oraz weryfikuje pakiety. Tryby wyłącznie binarny i dowolna kompilacja wymagają własnych przebiegów i testów. |
| Zestawy zastosowań i widok ekspert | Planowane | Pakiety dowolne, dom, programowanie, multimedia, gry i serwer jako zestawy deklaratywne. Konflikty pakietów, licencji, USE, źródeł, keywords i parametrów kompilacji mają konkretne komunikaty i dostępne rozwiązania. |
| Instalacja na jednym całym dysku | Wykonawca i zatwierdzenie z kreatora sprawdzone w VirtualBox | UEFI/GPT/ESP + ext4 z GRUB. Sprawdzono pochodzenie live, tożsamość celu przed zapisem, rozruch bez ISO i niezmienność sumy całego dysku kontrolnego. [Wynik próby](kreator-instalacja.md) |
| Ręczne partycjonowanie, istniejące partycje, instalacja obok | Planowane | Inwentaryzacja partycji, UUID i sygnatur, rozmiar i mapowanie roli, plan formatowania, jawne traktowanie ESP i innych OS. Test własnego układu, nienaruszania danych obok, oznaczenia odmontowania oraz obu wpisów rozruchowych. |
| Wiele dysków, inny ESP, oddzielenie katalogów | Planowane | Osobna zgoda na każdy cel, stabilne identyfikatory i blokada przy odłączeniu albo zmianie numeracji. Test dodatkowego dysku z bitową sumą kontrolną sprzed i po. |
| Btrfs, podwolumeny, snapshoty i inne systemy plików | Planowane | Btrfs wymaga jawnego układu podwolumenów i spójności `fstab`/initramfs. Snapshot o określonym zakresie i zachowanym trybie rozruchu. Każdy dodatkowy filesystem przechodzi własne testy tworzenia, montowania, boot i odzyskania. |
| Szyfrowanie, LVM i RAID | Planowane | Rozwiązywanie kolejności warstw, kluczy, initramfs i metadanych bootloadera. Testy odblokowania, zmiany dysku, awarii, degradacji, snapshotu metadanych i rozruchu z każdej zatwierdzonej konfiguracji. |
| Swap, zram i hibernacja | Planowane | Zram do pracy bieżącej. Hibernacja wymaga trwałego swap z odpowiednią pojemnością, poprawnego adresowania resume i polityki szyfrowania. Test hibernacji i wznowienia per kernel, filesystem i układ, również z wyłączoną funkcją przy konflikcie. |
| Kernel, initramfs, UEFI i BIOS | Planowanie dla kandydata UEFI, pozostałe warianty planowane | Weryfikacja wariantu kernela, sterowników potrzebnych do root FS, generatora initramfs i bootloadera. Macierz testów obejmuje start z dysku, aktualizację kernela, awarię wpisu i start z alternatywnego wpisu. BIOS/GPT wymaga właściwej partycji rozruchowej przy GRUB. |
| Secure Boot | Planowane | Zarządzanie podpisami artefaktów, kluczami i zaufaniem firmware. Testy z aktywnym Secure Boot, rotacją i przywróceniem, odmową złego podpisu i zachowanymi ustawieniami firmware. |
| GPU, firmware i urządzenia | Planowane | Powiązanie wykrytego identyfikatora PCI/USB z kompatybilnym sterownikiem, firmware, USE i modułami kernela. Test w VM i oddzielnie na sprzęcie Intel, AMD, NVIDIA oraz GPU hybrydowym według zadeklarowanego zakresu. |
| Sieć, audio i Bluetooth | Planowane | Jedna ścieżka zarządzania połączeniami, polkit i bezpieczne sekrety, PipeWire/WirePlumber albo sprawdzony wariant, usługi BlueZ według init. Testy DHCP, Wi-Fi z hasłem, odzyskania po rozłączeniu, odtwarzania i mikrofonu, parowania i zmiany profilu audio. |
| Laptop, monitor i wejście | Planowane | Mapowanie monitorów, odświeżanie, DPI, touchpad, klawiatura, dostępność, regulacja jasności, pokrywa i suspend. Test przyjętych możliwości monitora, podłączenia drugiego wyjścia i powrotu z uśpienia. |
| Druk, skan, SSH i inne integracje | Planowane | Jawne opt-in dla CUPS, SANE i SSH. Testy wykrycia urządzeń, czynności użytkownika i polityki autoryzacji oraz zapory. |
| Raporty, ponowienie i odzyskiwanie | Dziennik i blokada ponowienia sprawdzone w VirtualBox | Wykonawca zapisuje etapy i plik blokujący ponowny zapis na tym samym celu z tego samego katalogu roboczego po przerwaniu. Przygotowanie może przyjąć pakiety z poprzedniej próby do ponownej weryfikacji. Automatyczne wznowienie po zapisie pozostaje zaplanowane. [Próby awarii](awarie-instalacji.md) |

### Wspólna kwalifikacja gotowego profilu

1. Zapisz fingerprint podpisującego, ISO, stage3, repozytoria, artefakty, sterowniki, init, instalowaną listę pakietów i ustawienia. Odtwórz instalację na świeżym obrazie VM i uruchom dysk po odłączeniu ISO.
2. Potwierdź logowanie i ponowne logowanie, uruchomienie narzędzi, sieć, dźwięk i mikrofon, monitor i wejście, języki i fonty, portale, administracyjną autoryzację GUI, blokadę i odblokowanie oraz wylogowanie i wyłączenie. Wykonaj też testy danej ścieżki storage, init i GPU. Zapisz zakres funkcji, które w konfiguracji nie mają zastosowania.
3. Opublikuj wynik osobno dla VM i sprzętu fizycznego. Regresje po zmianie wersji komponentu, kernela, schematu planu, flag lub repozytorium mogą przywrócić status kandydata.

Źródła techniczne [oficjalna migawka Portage](https://github.com/gentoo-mirror/gentoo/tree/06950562eaa70c506f4058308c71f2f24010aba4), [Gentoo Package Manager Specification](https://projects.gentoo.org/pms/latest/pms.pdf), [podręcznik emerge](https://github.com/gentoo/portage/blob/master/man/emerge.1).

