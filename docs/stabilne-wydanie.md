# Przygotowanie Gentuix do 1.0 Stable

## Punkt odniesienia

Lokalne `0.3.2-dev.3` ukończyło instalację Hyprlanda 0.57.2 z kreatora uruchomionego na oficjalnym Minimal. Na VirtualBox 7.2.22, UEFI, VMSVGA bez 3D, systemd i ext4 sprawdzono dwa rozruchy i logowania z samego VDI. Próba używała wcześniej przygotowanych materiałów na osobnym dysku roboczym. Wersja publiczna `0.3.2-dev.2` potwierdza start kreatora z oficjalnych Minimal i LiveGUI. [Kwalifikacja](kwalifikacja-0.3.md) · [Bootstrap](bootstrap.md)

| Obszar | Stan wejściowy i wniosek |
| --- | --- |
| Model, GUI i tłumaczenia | Kreator GTK w C, trzy poziomy i wspólny model. EN, PL i DE mają kontrolę kompletności. Architekturę katalogów zachowujemy. Pisma nielacińskie, IME, RTL, dostępność i skale 200% wymagają osobnych dowodów. |
| Przygotowanie i Portage | Działają sprawdzone ścieżki przypiętego stage3, Portage i kontroli zgodności rozwiązania z pakietami. Punkt wyjścia wymaga ręcznego zebrania materiałów i osobnego przygotowania Hyprlanda. Automatyzacja korzysta z istniejącego preparera. |
| Plan i wykonawca | Python sprawdza dysk, materiał i stan. Niezależna bramka w C waliduje plan, a nowe potwierdzenie jest związane z celem i skrótem planu. Warianty dysków i init wymagają własnych adapterów i dopuszczenia w obu warstwach. |
| Uprawnienia i odzyskiwanie | Wcześniejsze próby potwierdziły brak grupy `disk` w procesie GTK, osobny proces wykonawcy i dziennik etapów. Wznowienie bezpiecznej akwizycji i wznowienie zmian na dysku mają różne warunki. Szczegóły awarii zawiera [protokół](awarie-instalacji.md). |
| Start i wydawanie | Oficjalne obrazy dzielą kod kreatora. Minimal otrzymuje runtime z podpisanej receptury i zweryfikowanych zakresów Gentoo. Osobny obraz offline, pełna kwalifikacja procesu aktualizacji i odtwarzanie wydania na czystym sprzęcie pozostają otwarte. |

## Profile i dowody

| Profil | Zakres potwierdzony | Bramka następnej kwalifikacji |
| --- | --- | --- |
| Bez pulpitu | Oficjalny Minimal, przygotowanie online i instalacja z GTK, rozruch i ponowne logowanie bez ISO w VirtualBox. Wariant systemd, GPT/EFI/ext4. | Sprawdzić tę ścieżkę również z LiveGUI. Zautomatyzować przestrzeń roboczą i zakwalifikować oddzielny wariant OpenRC. |
| Hyprland | Kreator i rozruch z VDI w opisanej konfiguracji VirtualBox. Przygotowanie online i wariant dla grafiki Intel. [Rozruch z pendrive'a na laptopie z Intel Core i3-1115G4](obraz-na-pendrive.md) z akceleracją, Wi-Fi, dźwiękiem, Bluetooth i wybudzaniem. | Instalacja z kreatora na dysku fizycznego komputera, AMD, inne systemy init, XWayland i testy funkcjonalne portali. |
| KDE Plasma | Lokalny `0.3.2-dev.19`, oficjalny Minimal, świeży VDI 40 GiB. Poprawkę PipeWire zastosowało Portage podczas przygotowania. Po odłączeniu ISO i roboczego VDI przeszły trzy rozruchy, pięć logowań przez SDDM do Plazmy 6.7.6 na KWin Wayland, Dolphin, polkit, blokada, oba portale KDE, Ethernet i audio przez monitor AC97. Drzewo z 27 grudnia 2026: `0.3.2-dev.36` z oficjalnego Minimal `20261220`, jeden rozruch z samego dysku, panel, tapeta, sieć i brak usług z błędem.  | Sprawdzić wcześniejszą sporadyczną panikę i ostrzeżenia zegara pod NEM, LiveGUI, inne sterowniki, fizyczny mikrofon i zgodne warianty init. [Wynik świeżej instalacji](kreator-instalacja.md#świeży-vdi-z-poprawką-zastosowaną-przez-portage) |
| GNOME | `0.3.2-dev.8`, oficjalny Minimal, regresja na pustym VDI przez wspólny kreator i dwa rozruchy bez ISO i dysku roboczego. Potwierdzono GDM, Waylanda z Mutterem, wybór pliku przez portal GNOME, polkit, blokadę, Ethernet, audio i zachowanie pliku po restarcie. | Panika `ENTRY_TRAMPOLINE` po około 19 godzinach pracy drugiego rozruchu pozostawia otwartą stabilność kernela 6.18.65 pod VirtualBox 7.2.22 z NEM. Oddzielnie sprawdzić LiveGUI, inne GPU i sprzęt fizyczny. [Procedura i wynik](kreator-instalacja.md#gnome-na-minimal) |
| Xfce | `0.3.2-dev.7`, oficjalny Minimal, instalacja na pustym VDI z kreatora. W dwóch rozruchach bez ISO i dysku roboczego potwierdzono LightDM, Xfwm na X11, polkit, blokadę z PAM, portal GTK, Ethernet i odtwarzanie przez PipeWire. Próba dotyczy VirtualBox 7.2.22, systemd, UEFI, ext4 i VMSVGA bez 3D. | Sprawdzić instalację z LiveGUI, OpenRC, inne układy graficzne i sprzęt fizyczny. [Procedura i wynik](kreator-instalacja.md#xfce-na-minimal) |
| LXQt | [Świeża instalacja z Minimal](kwalifikacja-0.3.md#lxqt-240-i-supere) w `dev.28` na 1 vCPU. Super+E uruchamia PCManFM-Qt na nowym koncie i po restarcie. Dwa rozruchy z VDI, trzy logowania przez SDDM, portale, polkit, aplet sieciowy, dźwięk, blokada i zachowanie danych. | Zawieszenie live przy weryfikacji na 2 vCPU w [poprzedniej próbie](kwalifikacja-0.3.md#lxqt-240-14-grudnia-2026), start od pustego cache, skalowanie Qt, nowszy XScreenSaver i rzeczywisty sprzęt. |
| Cinnamon | [Próba 6.6.9 z Minimal](kwalifikacja-0.3.md#cinnamon-669) w `dev.27`. Po weryfikacji przygotowanego archiwum trzy rozruchy z VDI, cztery logowania przez LightDM do X11, Nemo, blokada, polkit, portal GTK, sieć i dźwięk. | Wyjaśnić około 90 s oczekiwania na zamknięcie sesji po `systemctl reboot`. Restart z okna Cinnamon przebiegł prawidłowo. Powtórzyć instalację bez przerwy od pustego cache. |
| MATE | [Świeża instalacja MATE 1.28.0 z Minimal](kwalifikacja-0.3.md#mate-1280) w `dev.30`. Dwa rozruchy, trzy logowania LightDM, Marco, panel, Caja, Ethernet, dźwięk, portal GTK, polkit i blokada ekranu. Po dodaniu ustawień `dev.31` kolejny rozruch potwierdził poprawę kontrastu terminala. | Świeża instalacja `dev.32`, wykrywanie dysku po kexec z poprawką oczekiwania na udev, pusty cache i sprzęt fizyczny. |
| Sway | Resolver profilu 1.12-r2 przewidział 99 transakcji, w tym 89 binarnych. | Działające DRM i sesja, terminal, schowek, portal i klatki ekranu. |
| i3 | Lokalny kandydat `0.3.2-dev.12` z i3 4.25.1 używa wspólnego LightDM, kont i Portage. Resolver pulpitu przewidział 137 transakcji, w tym 129 binarnych. Wariant Thunara pomija opcjonalną wtyczkę panelu Xfce. Przygotowanie sprawdza składnię konfiguracji przed zapisaniem materiałów. | Pełne przygotowanie, rozruch bez ISO, skróty, terminal, launcher, blokada i usługi. |

Wstępna próba resolvera z wcześniejszą rewizją Portage na profilu `default/linux/amd64/23.0/desktop/plasma/systemd` rozwiązała graf KDE Plasma 6.7.6 z KWin, portalem KDE, SDDM `0.21.0_p20260819-r1`, Dolphinem, Konsole, PipeWire i WirePlumberem. Próba stosowała stabilne `amd64`, licencje `@FREE`, wyłączony autounmask i `VIDEO_CARDS=vmware`. Przy preferowaniu binariów resolver przewidział 332 transakcje dla systemu docelowego, w tym 318 binarnych i 14 ze źródeł. KWin pozostał do kompilacji. Binarne warianty `kglobalacceld` i `print-manager` zostały odrzucone ze względu na zmianę zależności. Wynik historyczny pochodzi z Gentoo na WSL. W późniejszej próbie VM użyto rewizji `78e149f278c5b2c18bc06e3159c31d9a0828f34e`. Portage wykonało 352 transakcje, w tym 338 binarnych i 14 ze źródeł. Zainstalowano KWin i Plasma Workspace `6.7.6-r1`. [Rewizja Gentoo](https://github.com/gentoo-mirror/gentoo/commit/78e149f278c5b2c18bc06e3159c31d9a0828f34e)

Wstępny resolver GNOME na WSL rozwiązał konfigurację po włączeniu `gnutls` dla `net-libs/ngtcp2-1.25.0`, którego wymaga Samba. Wykonawca przypiął także GTK 4.22.5-r1, by spełnić wymaganie `libadwaita`. W kwalifikacji na Minimal Portage wykonało 299 transakcji, w tym 291 binarnych i 8 ze źródeł, przy stabilnych słowach kluczowych, licencjach `@FREE` i bez autounmask.

Dla Xfce 4.20 na systemd Portage wymagało `gtk3` dla `dev-libs/libdbusmenu-16.04.0-r4`. Po dodaniu flagi tylko dla tego pakietu graf objął LightDM, greeter GTK, blokadę ekranu, polkit, NetworkManager, portal GTK i PipeWire. W kwalifikacji Minimal pełny zestaw objął 181 transakcji, w tym 167 binarnych i 14 ze źródeł, przy stabilnych słowach kluczowych, licencjach `@FREE` i wyłączonym autounmask. [Przypięta rewizja](https://github.com/gentoo-mirror/gentoo/commit/06950562eaa70c506f4058308c71f2f24010aba4)

Każdy wynik musi podawać wersję ISO, architekturę, firmware, init, stage3, profil Portage, GPU, system plików, pakiety i sposób logowania. Dowód obejmuje dysk z odłączonym ISO, działanie systemu, restart i ponowne logowanie. QEMU/KVM i sprzęt fizyczny mają odrębne wyniki. [Pełny katalog](katalog.md)

### OpenRC i rozpoznawanie sprzętu

Wspólny weryfikator materiałów potwierdził podpis Gentoo, rozmiar i pełny SHA-512 wariantu `stage3-amd64-desktop-openrc-20261122T164601Z.tar.xz`. Próba regresji sprawdza, czy podpisany stage3 jednego wariantu init zostanie odrzucony przy oczekiwaniu drugiego. W odizolowanym drzewie OpenRC Portage rozwiązało graf konsolowy obejmujący Gentoo Kernel Bin 6.18.65, GRUB 2.14-r5, dracut 112, installkernel z flagą `dracut -systemd` oraz dhcpcd. Pierwsza próba z wyłączonymi binariami przewidziała 28 transakcji. Po sprawdzeniu podpisanych metadanych binhosta druga próba przewidziała 25 transakcji, w tym 22 binarne. Pełne przygotowanie, adapter OpenRC, rozruch i sieć w zainstalowanym systemie wymagają oddzielnych prób.

W chroot z tego stage3 sprawdzono dodanie `dhcpcd` 10.5.2 do runlevelu `default` przez `rc-update`. Wygenerowano obie lokalizacje i uzyskano angielski `LANG` oraz polskie `LC_TIME` i `LC_NUMERIC`. `locale-gen` wymagał podłączenia `/proc`, a ustawienia języka i regionu zostały przeniesione do środowiska przez `env-update` z `/etc/env.d/02locale`. Te wyniki potwierdzają konfigurację na etapie przygotowania. Test działania usługi i ustawień po rozruchu pozostaje otwarty.

Lokalny kod `0.3.2-dev.19` wiąże konsolowy OpenRC z własnym manifestem, przypiętym stage3, ustawieniami instalacji kernela i usługą dhcpcd. Wykonawca i bramka odrzucają niezgodność init ze stage3 i konfiguracją pakietów. Testy obejmują tworzenie konfiguracji OpenRC, wybór i walidację, a także rozdzielone ustawienia języka, regionu, strefy i układów `de`, `pl`, `us`. Pełna instalacja i rozruch z dysku są kryteriami kwalifikacji tego kandydata.

Kreator pokazuje wszystkie kontrolery grafiki PCI, identyfikatory producenta i urządzenia oraz bieżący sterownik. Test modelu obejmuje układ z dwoma GPU, urządzenie bez sterownika i pominięcie kontrolera sieciowego. Od `dev.33` wykonawca dobiera otwarte sterowniki albo gałąź NVIDIA 580 lub 595. Działanie na fizycznych GPU pozostaje do sprawdzenia. [Sterowniki i sprzęt](sprzet.md)

### Wycofane pakiety binarne

Serwer binarny Gentoo przechowuje tylko nowsze kompilacje, a instalator używa przypiętego drzewa Portage. 27 grudnia 2026 z serwera zniknęły `nghttp2` 1.70.0 i `parted` 3.7. Każdy pulpit z automatycznym przygotowaniem zatrzymywał się wtedy przed zapisem na dysku, również w wydaniu publicznym `dev.28`.

Od `dev.34` plik `data/reviewed-packages.json` zawiera wszystkie wersje, które wybiera przypięte drzewo, gdy żaden pakiet binarny nie jest dostępny. Portage kompiluje wersję z tej listy, jeśli podpisany pakiet zniknął. Inna wersja, podslot lub repozytorium nadal zatrzymuje przygotowanie. Źródła sprawdza Manifest z przypiętego drzewa.

`tools/survey-packages.py KATALOG` rozwiązuje wszystkie profile w prawdziwym stage3 i porównuje je z bieżącym serwerem, bez instalowania pakietów. Opcja `--write` tworzy listę od nowa po zmianie przypięć. Kontrola działa co tydzień w GitHub Actions. Od `dev.40` obejmuje też pakiety Hyprlanda z oficjalnego drzewa. Osobne repozytorium Hyprlanda sprawdza `tools/resolve-hyprland.py`.

Wraz z wiekiem przypięć rośnie liczba kompilacji. Miesięczne drzewo wymagało dla Plazmy 106 kompilacji, a odświeżone w `dev.36` tylko 12. Regularne odświeżanie przypięć pozostaje warunkiem wydania 1.0. Procedura:

1. Zmień stage3, drzewo i jądro w `tools/reference_sources.py` oraz `KERNEL_VERSION`, `MATERIAL_TREE` i `revision` w `data/profiles/`.
2. Uruchom `tools/survey-packages.py KATALOG --write` i przejrzyj różnice wersji.
3. Dostosuj wersje wymagane przez bramkę w `src/prepared.c`. Test `reviewed-packages-test.py` porównuje je z listą.
4. Powtórz pełne przygotowanie i rozruch.

## Kolejność prac

1. Dostarczyć wspólną akwizycję, izolowane przygotowanie, kontrolę zasobów i jednoznaczne błędy przed zapisem. Najpierw zakwalifikować wariant konsolowy, następnie zintegrować przygotowanie Hyprlanda. Zastąpić wymóg ręcznego dołączania roboczego VDI sposobem wyboru zaufanej przestrzeni roboczej o znanych parametrach.
2. Przenieść różnice pulpitów do profili pakietów i adapterów sesji. Kwalifikować Plasma, GNOME i Xfce przed LXQt, Cinnamon, MATE, Sway i i3. Polityka Portage, serwisy i rozruch korzystają ze wspólnego silnika. Każde odstępstwo polityki wymaga osobnego dowodu resolvera.
3. Rozszerzyć adaptery systemu o OpenRC, sterowniki i sprzęt. Kwalifikować ręczny układ, zachowanie danych, wielodyskowość i nowe systemy plików przed szyfrowaniem, LVM, RAID i hibernacją. UEFI, BIOS i Secure Boot mają odrębne ścieżki z testami rozruchu i awarii.
4. Rozszerzać równolegle dostępność, lokalizację i zestawy zastosowań. Sprawdzać zgodność wyborów po imporcie i zastosowaniu w docelowym systemie. Utrzymać wspólny model dla wszystkich poziomów.
5. Zamykać sprawdzone kombinacje w macierzy, domknąć audyt i pochodzenie składników. Przygotować odtwarzalny pakiet, procedurę rotacji kluczy, bootstrap z obsługą wygaśnięcia i opcjonalne ISO offline. Publikacja stabilna wymaga spełnionych kryteriów i zatwierdzenia właściciela.

## Pierwsze zmiany lokalne w 0.3.2-dev.4

- Wykonawca `--prepare-console` przyjmuje z kreatora wariant bez pulpitu. Pobiera podpisane metadane Gentoo, stage3 i przypięty kernel, odtwarza wskazaną rewizję Portage oraz uruchamia dotychczasowe przygotowanie. Minimal przyjmuje eksperymentalną opcję `--minimal-console` dla dedykowanych dysków VM. Materiały są pozyskiwane z sieci lub ponownie weryfikowane w prywatnym katalogu. Zgoda na dysk pojawia się po weryfikacji przygotowanego systemu.
- Pierwsza próba Minimal przerwała aktywny transfer stage3 po 300 sekundach. Czas na cały transfer zależy teraz od rozmiaru pobieranego pliku, a 30-sekundowa kontrola transferu bez postępu pozostaje aktywna. Kreator wskazuje, czy trwa weryfikacja wykazu, przygotowanie stage3, Portage lub kernela, czy rozwiązywanie zależności. Błędy pobierania wskazują lustro i przyczynę, np. DNS, TLS lub błąd zapisu.
- Pierwsza wersja wymagająca płyty akceptowała poziom kompresji konkretnego eksportu Portage. Ten sam TAR uzyskany po pobraniu wskazanego commita miał inny skrót gzip. Weryfikacja obejmuje teraz ograniczony rozmiar i skrót identycznego, rozpakowanego TAR oraz wpis rewizji. [Przypięty commit Gentoo](https://github.com/gentoo-mirror/gentoo/commit/06950562eaa70c506f4058308c71f2f24010aba4)
- Przygotowanie sprawdza gościa, pochodzenie live, uprawnienia roboczego ext4 oraz możliwość wykonania programów stage3. Pobieranie i instalacja używają tej samej blokady. Otwarcie nieprawidłowego specjalnego źródła lub blokady nie czeka na dane z potoku.
- Z nowych archiwów systemu wykluczono lokalne klucze zaufania Portage wygenerowane w przestrzeni roboczej. Test rozpakowania sprawdza brak gotowego i przerwanego katalogu kluczy oraz obecność zwykłej konfiguracji Portage.
- Przygotowanie może dokończyć się po zamknięciu GUI i pozostawić zweryfikowane materiały do ponownego użycia. Wykonawca pomija budowę planu dla połączenia, które już zniknęło.
- Przed zakwalifikowaniem wydania pozostają automatyczna przestrzeń robocza, kompletne przygotowanie pulpitów, warianty dyskowe, pełna macierz sprzętu i przegląd bezpieczeństwa. Testy parserów, sanitizery i rozruchy w VM dokumentują konkretne zachowania.
