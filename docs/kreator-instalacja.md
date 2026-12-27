# Instalacja referencyjna z kreatora

Pierwsza ścieżka Hyprlanda jest przeznaczona dla amd64 w VirtualBox, z UEFI, wyłączonym Secure Boot i VMSVGA bez akceleracji 3D. System docelowy używa systemd, glibc, GPT, EFI, ext4 i GRUB. Sesję Hyprland uruchamia SDDM z UWSM. Przygotowany zestaw pakietów stosuje preferencję dla binarek i wyjątki zapisane w planie. Praca na innych pulpitach, układach dysku i sprzęcie wymaga osobnych prób.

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

Sprawdź identyfikator celu, wymagane miejsce i pełny plan z wersjami pakietów. Podczas przygotowania instalator uruchamia generator konfiguracji Hyprlanda dla wersji z profilu. Po zaznaczeniu zgody i dwukrotnym wpisaniu hasła kliknij **Wymaż dysk i zainstaluj**. Po komunikacie o ukończeniu wyłącz VM, odłącz nośniki instalacyjne oraz dysk roboczy i uruchom ją wyłącznie z docelowego VDI.

## Start ścieżki referencyjnej z Minimal

Lokalny wariant `0.3.2-dev.3` korzysta z oficjalnego Gentoo Minimal, [kompaktowej receptury graficznej](minimal-compact.md) i tego samego wykonawcy. VM ma dwa osobne dyski VirtualBox. Jeden jest celem, a drugi zawiera dedykowany ext4 z `prepared-hyprland.json`, archiwum wskazanym w tym manifeście i plikiem `gentuix-source.iso` ze zweryfikowanym stage3. Przygotuj materiały przed startem i zachowaj ich oryginalną wersję poza VM. Obraz źródłowy jest plikiem na woluminie roboczym i zostanie zamontowany tylko do odczytu. W napędzie podczas instalacji może zostać samo Minimal.

Na lokalnej konsoli administratora uruchom zweryfikowany bootstrap odpowiadający temu pakietowi, podając stabilny identyfikator całego dysku docelowego oraz UUID roboczego ext4.

```sh
bash gentoo-bootstrap.sh --minimal-install "$TARGET_BY_ID" "$WORKSPACE_UUID"
```

Tryb sprawdza dyski przed przełączeniem jądra i ponownie przed uruchomieniem wykonawcy. Przed wystawieniem gniazda wykonawcy montuje testowy FAT32 w pamięci, aby wykryć brak obsługi partycji EFI przed zapisem na celu. Kreator otwiera się automatycznie, działa z UID 1000 i łączy się z wykonawcą przez lokalne gniazdo. Wybierz dysk, konto i ustawienia w kreatorze, sprawdź przygotowany plan i zatwierdź zapis w oknie instalacji. Wykonawca zapisuje dziennik na roboczym ext4. Konsola Minimal udostępnia log startu wykonawcy w `/run/gentuix-reference.log`.

## Błędy i ponowienie

Przed zatwierdzeniem można zamknąć okno. Weryfikacja pakietów może jeszcze dobiec końca w konsoli, a zamknięta sesja traci możliwość potwierdzenia. Po zatwierdzeniu kontrola i wykonanie należą do procesu administratora. Gdy połączenie zaniknie, obserwuj jego konsolę i plik `journal-<skrót>.jsonl` w katalogu roboczym. W tym samym katalogu jest plan `wizard-plan-<skrót>.json` bez hasła. Przy błędzie sprawdź etap, tablicę partycji i montowania przed ponownym uruchomieniem usługi. Automatyczne wznowienie nie jest dostępne.

Proces administratora przyjmuje jedno zatwierdzenie na uruchomienie. Może zweryfikować nowy plan po odrzuceniu ustawień lub anulowaniu bez zgody. Inny cel, zmiana rozpoznanej tożsamości albo niezgodna opcja zatrzymują pracę przed partycjonowaniem.

Wykonawca zapisuje na roboczym ext4 plik `incomplete-target-*.json` powiązany ze stabilnym identyfikatorem dysku. Plik powstaje przed pierwszym zapisem na celu. Zawiera skrót planu i nazwę dziennika. Po awarii blokuje także nowy plan dla tego samego dysku w tym samym katalogu roboczym, nawet jeśli zmieniła się tablica partycji. Wykonawca usuwa plik po synchronizacji i odmontowaniu systemu. Gdy plik pozostał, zachowaj katalog roboczy i odczytaj stan dysku przed dalszymi operacjami.

[Próby awarii i rozłączeń w VirtualBox](awarie-instalacji.md).

## Automatyczne przygotowanie wariantu bez pulpitu

Lokalny kandydat `0.3.2-dev.4` dodaje próbę bez pulpitu na tym samym silniku. Potrzebne są oficjalne Minimal `20261101` lub `20261129`, połączenie z internetem, UEFI, osobny pusty cel VM i dedykowany roboczy ext4. Minimal działa w opisanej konfiguracji VirtualBox. W podstawowym środowisku wymagane są między innymi `gpgv`, curl, Git, gzip, GNU tar i zstd. Roboczy ext4 musi udostępniać co najmniej 20 GiB wolnego miejsca po pozyskaniu materiałów. Dla próby wybierz wolumin 40 GiB.

Na lokalnej konsoli administratora uruchom zweryfikowaną kopię bootstrapu tego kandydata. `TARGET_BY_ID` wskazuje cały przeznaczony do próby dysk, a `WORKSPACE_UUID` identyfikuje oddzielny ext4.

```sh
bash gentoo-bootstrap.sh --minimal-console "$TARGET_BY_ID" "$WORKSPACE_UUID"
```

W kreatorze wybierz **Bez pulpitu**, ustaw konto, wskaż cel i kliknij **Przygotuj instalację**. Wykonawca pobierze i uwierzytelni składniki, odtworzy przypięte drzewo Portage, rozwiąże pakiety i przygotuje system. Plan pojawi się po zakończeniu kontroli. Wymazywanie następuje dopiero po osobnej zgodzie związanej z planem.

Gdy lustra usuną przypięty stage3, użyj zachowanej kopii. Jako root umieść archiwum `stage3-*.tar.xz` i jego `.DIGESTS` z tej samej kompilacji w katalogu `reference-sources` na roboczym ext4. Katalog musi należeć do roota i mieć tryb 0700. Wykonawca sprawdza podpis, rozmiar i SHA-512 tych plików tak samo jak po pobraniu.

Wariant LiveGUI może uruchomić ten sam backend z `tools/install-reference.py serve --prepare-console`, ścieżką `--workspace`, identyfikatorem `--target` i `--wizard-uid`. Wybór przestrzeni roboczej nadal należy do administratora. Przy braku sieci zachowane i zweryfikowane wejścia można ponownie wykorzystać. Portage potrzebuje sieci, jeżeli wybranych pakietów brak w odpowiednim buforze. Log przygotowania zapisuje się w `reference-*/prepare.log` na roboczym ext4. Ścieżka dotychczasowego przygotowanego Hyprlanda nadal używa `--minimal-install`.

## KDE Plasma na Minimal

Lokalny kandydat `0.3.2-dev.5` używa wspólnego przygotowania i instalacji z kreatora. Wariant obejmuje amd64, VirtualBox z VMSVGA bez 3D, UEFI, systemd, glibc, GPT, EFI i ext4. SDDM wyświetla ekran logowania przez X11 i uruchamia sesję Plasma na Waylandzie. Profil wiąże pakiety Plasma 6.7.6, KWin i Plasma Workspace 6.7.6-r1 z przypiętą rewizją Portage. Obejmuje NetworkManager, PipeWire, WirePlumber i portal KDE. [Rewizja Gentoo](https://github.com/gentoo-mirror/gentoo/commit/78e149f278c5b2c18bc06e3159c31d9a0828f34e)

Uruchom zweryfikowany bootstrap odpowiadający lokalnemu kandydatowi. Do VM potrzebujesz pustego docelowego VDI oraz osobnego roboczego ext4 z wolnym miejscem na pakiety i przygotowany system. Drugi obraz ISO nie jest potrzebny.

```sh
bash gentoo-bootstrap.sh --minimal-reference "$TARGET_BY_ID" "$WORKSPACE_UUID"
```

W lokalnym kandydacie `0.3.2-dev.8` argument `auto` pozwala wybrać istniejący wolumin ext4 z etykietą `GENTUIX_WORK`. Wymagany jest dokładnie jeden oznaczony wolumin na drugim dysku VM. Wykonawca sprawdza jego typ i UUID, a runtime ponownie wiąże ten sam UUID po zmianie kernela.

Wybierz **KDE Plasma**, konto i docelowy VDI. W **Podsumowaniu** uruchom **Przygotuj instalację**. Poczekaj na plan, sprawdź tożsamość dysku i zaakceptuj zapis. Po komunikacie o ukończeniu wyłącz VM, odłącz Minimal i roboczy ext4, a następnie uruchom wyłącznie VDI docelowy i wybierz **Plasma (Wayland)** na ekranie SDDM.

### Rozszerzona próba KDE Plasma

Lokalny pakiet QA `0.3.2-dev.8` uruchomił kreator z oficjalnego Gentoo Minimal `20261129T170102Z` w VirtualBox 7.2.22. Argument `auto` znalazł osobny ext4 oznaczony jako `GENTUIX_WORK` i zachował jego UUID po zmianie kernela. Przed zatwierdzeniem zapisu na nowym VDI 40 GiB wykonawca ponownie zweryfikował stage3, rozruch i archiwum systemu złożone w poprzedniej próbie w 352 transakcjach Portage.

Po odłączeniu ISO i roboczego VDI potwierdzono dwa rozruchy, SDDM, sesję KWin Wayland, Dolphin, Ethernet z HTTPS, graficzne polkit hasłem administratora z grupy `wheel`, blokadę i odblokowanie oraz wylogowanie i ponowne logowanie. Portal KDE zwrócił czytelny plik z oczekiwaną zawartością i udostępnił trzy klatki 1280×800 zawierające dwie zmiany obrazu. PipeWire odtworzył sygnał i przechwycił go przez monitor wirtualnego wyjścia AC97 także po restarcie i ponownym logowaniu. Fizyczny mikrofon wymaga osobnego testu.

Przy wylogowaniu odnotowano `SIGSEGV` procesu PipeWire 1.6.9. Odczyt zrzutu z zatrzymanego VDI pokazał wywołania z `libpipewire-module-x11-bell.so` po błędzie wejścia i wyjścia warstwy X11. Plan od `0.3.2-dev.11` przypina rewizję i sumę poprawki, która obsługuje powtórne wywołanie tego samego błędu. [Poprawka PipeWire](https://github.com/PipeWire/pipewire/commit/dc117ab7ea0711334b5fe4c3f7db409b3a962985)

Na niezależnej kopii VDI z poprawionym modułem wykonano dwa wylogowania i ponowne logowania przez SDDM do KWin Wayland. W obu cyklach moduł dwukrotnie odebrał błąd X11, PipeWire zakończył pracę bez błędu segmentacji, a nowa sesja przeszła odtwarzanie i nagranie sygnału przez monitor wirtualnego wyjścia. Log i zrzuty znajdują się w `build/plasma-full-qualification/pipewire-qa/`.

11 grudnia 2026 kreator `0.3.2-dev.17` zainstalował Plasma 6.7.6 na pierwotnie pustym VDI 40 GiB z oficjalnego Minimal `20261129T170102Z`. Portage wykonało 335 transakcji binarnych i 17 ze źródeł. Rozruch i miękki restart z samego VDI potwierdziły SDDM, KWin Wayland, portal KDE, graficzny polkit, Ethernet i dwukierunkową próbę audio z wirtualnym monitorem AC97. Po osobnym wylogowaniu zarejestrowano błąd PipeWire. Ponowne logowanie i audio przeszły.

Archiwum `0.3.2-dev.17` zawierało poprawkę z katalogami `0700` i plikiem `0600`. Sprawdzenie jako `portage` potwierdziło brak dostępu. Ponowna kompilacja na zainstalowanym VDI potwierdziła zastosowanie poprawki w fazie `src_prepare`. Po przebudowie dwa wylogowania i powroty przez SDDM przeszły bez awarii PipeWire. W nowej sesji działały audio i udostępnianie ekranu. Raport i dzienniki są w `build/plasma-dev11-fresh/`.

Świeża próba `0.3.2-dev.18` na osobnym pustym VDI potwierdziła tryby `0755` dla katalogów poprawki i `0644` dla pliku, właściciela `root:root` i odczyt przez `portage`. Portage przewidziało 334 transakcje binarne i 18 źródłowych. Binhost oferował Breeze Icons `6.31.0-r1`, podczas gdy przypięte drzewo wybrało `6.31.0`. Odmowa kompilacji tej wersji zadziałała przed zapisem na dysk i przed zbudowaniem PipeWire. Lokalny `0.3.2-dev.19` dopuszcza kompilację wyłącznie przypiętej stabilnej wersji `6.31.0` i zachowuje pozostałe reguły. Dzienniki są w `build/dev18-qualification/plasma/`.

W osobnej próbie `.19` Portage zastosowało `x11-bell-idempotent.patch` w fazie przygotowania źródeł i ukończyło PipeWire 1.6.9 jako transakcję 219 z 352. Wyłączenie hosta przerwało dalsze przygotowanie. Po restarcie odczytano 336 ukończonych transakcji, bez gotowego manifestu i zapisu na docelowy VDI. Na odmontowanym dysku roboczym `e2fsck` poprawił sumy kontrolne dwóch bitmap i wpis osieroconych plików. Powtórzenie pełnego sprawdzenia w trybie odczytu zakończyło się pomyślnie. Lokalny kod `.20` odrzuca wolumin roboczy ext4 ze znacznikiem błędów. [Znaczenie stanu superbloku ext4](https://docs.kernel.org/filesystems/ext4/super.html) · [Sprawdzanie odmontowanego systemu plików](https://man7.org/linux/man-pages/man8/e2fsck.8.html)

W osobnym teście kopia VDI odtworzyła błąd `ENTRY_TRAMPOLINE` kernela 6.18.65 pod VirtualBox 7.2.22 z NEM. Panika trafiła do dziennika przed uruchomieniem SDDM, w kontekście `modprobe`, z tą samą sekwencją `irqentry_enter` i `exc_general_protection` co w późniejszej awarii GNOME. Parametr diagnostyczny `nofsgsbase` pozwolił zalogować się i ponownie uruchomić tę kopię z dysku bez ISO. Przyczyna paniki i skuteczność parametru w innych warunkach pozostają otwarte. Kandydat zachowuje dotychczasowe parametry rozruchu. [Dokumentacja parametrów kernela](https://docs.kernel.org/admin-guide/kernel-parameters.html)

### Świeży VDI z poprawką zastosowaną przez Portage

12–13 grudnia 2026 podpisany lokalnie pakiet QA `0.3.2-dev.19` przeszedł próbę KDE Plasma 6.7.6. Jedynym obrazem ISO był oficjalny Gentoo Minimal amd64 `20261129T170102Z`. Uruchomiono kompaktowe środowisko graficzne przez kexec. Bootstrap i pakiet pochodziły z serwera laboratoryjnego. Maszyna VirtualBox 7.2.22 z NEM miała 2 vCPU, 4096 MiB RAM, VMSVGA bez 3D, UEFI, Ethernet NAT i AC97. Nowy VDI 40 GiB przeznaczono na cel, nowy VDI 48 GiB na przygotowanie systemu.

Na dysku roboczym zapisano wcześniej zweryfikowane źródła stage3 z DIGESTS, migawkę Portage i pakiet jądra. Kreator zlecił przygotowanie nowego drzewa systemu. Porównanie planów online i offline potwierdziło 352 zgodne transakcje, w tym 334 binarne i 18 źródłowych. Portage odczytało poprawkę jako użytkownik `portage` i zastosowało ją przy budowaniu PipeWire 1.6.9. Plik należał do `root:root` z trybem `0644`, katalogi miały tryb `0755`. Po wygaśnięciu pierwszego okna zgody, ponownym starcie Minimal i kontroli roboczego ext4 kreator ponownie zweryfikował gotowe archiwum. Po zatwierdzeniu nowego planu zainstalował Gentoo z systemd, GPT, EFI, ext4 i GRUB. Nie przebudowywano PipeWire po instalacji.

| Kontrola na samym docelowym VDI | Wynik |
| --- | --- |
| Pierwszy rozruch i dwa miękkie restarty z pulpitu | Trzy różne identyfikatory rozruchu, ten sam UUID partycji głównej. Za każdym razem przeszły 22 kontrole sesji, w tym SDDM, KWin Wayland, Plasma, język polski, NetworkManager, HTTPS 200 i usługi dźwięku. |
| Dwa wylogowania i powroty przez SDDM | Nowe sesje i procesy PipeWire. Po każdym wylogowaniu dwukrotnie wywołano obsługę utraty połączenia X11. Usługa zatrzymała się prawidłowo. Nie odnotowano SIGSEGV ani zrzutu pamięci. Plik kontrolny zachował zawartość. |
| Aplikacje i uprawnienia | Otworzono Dolphin i Konsole. Graficzny agent polkit uwierzytelnił żądanie `pkexec --disable-internal-agent /usr/bin/id -u` z wynikiem 0. Potwierdzono blokadę i odblokowanie ekranu. |
| Portale | Sonda potwierdziła zgodność 48 bajtów pliku i odebrała trzy klatki 1280 × 800 z dwiema zmianami obrazu. Oba wywołania trafiły do właściciela usługi KDE na D-Bus. |
| PipeWire | Siedem prób odtwarzania i przechwytywania 997 Hz na monitorze wyjścia AC97 przeszło pomyślnie. Osobny odczyt z wirtualnego wejścia zwrócił 327680 bajtów. Wejście mikrofonu hosta było wyłączone. |

Suma SHA-256 załadowanego modułu `libpipewire-module-x11-bell.so` odpowiadała plikowi po kompilacji (`a99967eee0493dc23d30c9301a773aae9bca61d9af70183f8590b508484a3df2`). Dziennik zawierał ostrzeżenia zegara i planisty pod NEM. Trzy udane rozruchy pozostawiają otwartą wcześniejszą sporadyczną panikę jądra. Kwalifikacja dotyczy tej konfiguracji VM. Nie obejmuje mikrofonu fizycznego ani innych GPU. Lokalne dowody znajdują się w `build/dev19-fresh/plasma/`. Polecenie `py -B build/dev19-fresh/plasma/check-evidence.py` sprawdza zapisane dzienniki w tym laboratorium.

## GNOME na Minimal

Regresja `0.3.2-dev.8` potwierdziła ponowną instalację z oficjalnego Minimal na nowym VDI. Dwa logowania przez GDM bez ISO potwierdziły Waylanda, Muttera, Ethernet i dwie próby dźwięku. Po pierwszym rozruchu działały również graficzne polkit, blokada i odblokowanie oraz wybór pliku przez portal GNOME. Po restarcie sprawdzono SHA-256 zachowanego pliku. Po około 19 godzinach pracy drugiego rozruchu wystąpił błąd `ENTRY_TRAMPOLINE` i panika kernela 6.18.65 pod VirtualBox 7.2.22 z NEM. Zapisany stan VM i logi znajdują się w `build/regression-dev8/gnome/`. Stabilność pracy długotrwałej pozostaje otwarta.

Lokalny kandydat `0.3.2-dev.6` korzysta z tego samego kreatora i wykonawcy co wariant Plasma. Używa profilu Gentoo `default/linux/amd64/23.0/desktop/gnome/systemd` z przypiętą rewizją Portage. Obejmuje GNOME Shell i Mutter 50.6, GDM 50.3-r2, GNOME Console, Nautilusa, portal GNOME, NetworkManager oraz PipeWire i WirePlumber. [Rewizja Gentoo](https://github.com/gentoo-mirror/gentoo/commit/06950562eaa70c506f4058308c71f2f24010aba4)

Na oficjalnym Minimal uruchom zweryfikowany bootstrap odpowiadający lokalnemu kandydatowi. Podaj identyfikator osobnego pustego VDI oraz UUID dedykowanego roboczego ext4 z wolnym miejscem na pakiety i przygotowany system.

```sh
bash gentoo-bootstrap.sh --minimal-reference "$TARGET_BY_ID" "$WORKSPACE_UUID"
```

Wybierz **GNOME**, ustaw konto i wskaż docelowy VDI. W **Podsumowaniu** uruchom **Przygotuj instalację**. Poczekaj na plan, sprawdź tożsamość dysku i zaakceptuj zapis. Po komunikacie o ukończeniu wyłącz VM, odłącz Minimal i roboczy ext4, a następnie uruchom wyłącznie VDI docelowy. Zaloguj się do GNOME przez GDM.

## Xfce na Minimal

Lokalny kandydat `0.3.2-dev.7` dodaje Xfce 4.20 do wspólnego kreatora i wykonawcy. Profil Gentoo `default/linux/amd64/23.0/desktop/systemd` korzysta ze stabilnego `amd64`, licencji `@FREE`, preferowania weryfikowanych binariów i listy dopuszczonych kompilacji. Sesja Xorg z Xfwm korzysta z LightDM, greeterem GTK działającym na koncie `lightdm`, portalem GTK, agentem polkit i blokadą z PAM. Sieć obsługuje NetworkManager, a dźwięk PipeWire z WirePlumberem. [Rewizja Gentoo](https://github.com/gentoo-mirror/gentoo/commit/06950562eaa70c506f4058308c71f2f24010aba4)

Na oficjalnym Minimal uruchom zweryfikowany bootstrap odpowiadający lokalnemu kandydatowi. Podaj identyfikator osobnego pustego VDI oraz UUID dedykowanego roboczego ext4 z wolnym miejscem na pakiety i przygotowany system.

```sh
bash gentoo-bootstrap.sh --minimal-reference "$TARGET_BY_ID" "$WORKSPACE_UUID"
```

Wybierz **Xfce**, ustaw konto i wskaż docelowy VDI. W **Podsumowaniu** uruchom **Przygotuj instalację**. Poczekaj na plan, sprawdź tożsamość dysku i zaakceptuj zapis. Po komunikacie o ukończeniu wyłącz VM, odłącz Minimal i roboczy ext4, a następnie uruchom docelowy VDI i wybierz **Xfce Session** w LightDM. Kwalifikacja dotyczy wariantu VirtualBox z UEFI, systemd, GPT, ext4 i VMSVGA bez 3D.

## MATE na Minimal

Przetestowana wersja `0.3.2-dev.30` korzysta z osobnego pustego VDI i dedykowanego woluminu roboczego ext4. Użyj zweryfikowanego pakietu QA tej wersji w trybie `--minimal-reference`. Publiczne polecenie z README służy do podglądu kreatora w wersji `dev.28`.

1. Wybierz **systemd**, ustaw nazwę komputera i nowe konto. W kroku **Środowisko pracy** wybierz **MATE**.
2. W kroku **Dysk i rozruch** porównaj identyfikator pustego dysku z danymi VM. Wybierz cały dysk i ext4. W **Podsumowaniu** uruchom **Przygotuj instalację**.
3. Zaczekaj na porównanie planów Portage online i offline oraz weryfikację archiwum. W planie musi być `mate-panel-1.28.7` z obsługą X11. Wykonawca sprawdza też, czy `usr/bin/mate-panel` jest zwykłym, niepustym plikiem z prawem odczytu i wykonania dla pozostałych użytkowników.
4. Przed zatwierdzeniem zapisu ponownie sprawdź identyfikator celu. **Zatwierdzenie wymazuje cały wybrany dysk.** Zapisz UUID głównego systemu plików z dziennika formatowania. Po zakończeniu wyłącz VM i odłącz ISO oraz dysk roboczy.
5. Uruchom komputer z dysku docelowego, zaloguj się przez LightDM i przejdź [test sesji MATE](../tests/mate/README.md). [Raport](kwalifikacja-0.3.md#mate-1280) opisuje zakres sprawdzonej konfiguracji.

## Stan kwalifikacji

- 6 grudnia 2026 lokalny podpisany pakiet QA `0.3.2-dev.7` zainstalował Xfce 4.20 z kreatora uruchomionego na oficjalnym Gentoo Minimal `20261129T170102Z`. Portage wykonało 167 transakcji binarnych i 14 ze źródeł. Po odłączeniu ISO i roboczego VDI pierwszy rozruch i restart potwierdziły LightDM, Xfwm na X11, terminal, polkit, blokadę z PAM, wybór pliku przez portal GTK, Ethernet z HTTPS 200 i odtwarzanie tonu 997 Hz przez PipeWire na wyjściu AC97. Po restarcie zachowano ustawienia języka oraz skrót pliku testowego. Próba dotyczy VirtualBox 7.2.22, UEFI, systemd, glibc, GPT, EFI, ext4 i VMSVGA bez 3D. Dowody lokalne są w `build/xfce-qualification/`.

- 5 grudnia 2026 lokalny podpisany pakiet QA `0.3.2-dev.6` wystartował z oficjalnego Gentoo Minimal `20261129T170102Z` i zainstalował GNOME na pustym VDI z kreatora. Portage wykonało 291 transakcji binarnych i 8 ze źródeł. Po odłączeniu ISO i roboczego VDI pierwszy rozruch i restart potwierdziły GDM, GNOME Shell z Mutterem 50.6 na Waylandzie, wybór pliku przez portal GNOME, Ethernet z HTTPS 200 i odtwarzanie tonu 997 Hz przez PipeWire na wyjściu AC97. Próba dotyczy VirtualBox 7.2.22, UEFI, systemd, glibc, GPT, EFI, ext4 i VMSVGA bez 3D. Dowody lokalne są w `build/gnome-qualification/`.

- 5 grudnia 2026 lokalny podpisany pakiet QA `0.3.2-dev.5` rozpoczął próbę z oficjalnego Minimal `20261129T170102Z` i zainstalował KDE Plasma 6.7.6 z kreatora. Zgodnie z planem Portage wykonało 338 transakcji binarnych i 14 ze źródeł. Po odłączeniu ISO i roboczego VDI sprawdzono dwa rozruchy z docelowego VDI 40 GiB. W obu sesjach SDDM zalogował zwykłe konto do KWin Wayland. Portal KDE zwrócił jeden odczytywalny URI z oczekiwaną treścią, Ethernet osiągnął HTTPS 200 i sonda odzyskała ton 997 Hz z monitora wyjścia AC97 przez PipeWire. Test dotyczy VirtualBox 7.2.22 r175245, UEFI, systemd, glibc, GPT, EFI, ext4 i VMSVGA bez 3D. Dowody lokalne są w `build/plasma-qualification/`.

- 4 grudnia 2026 lokalny pakiet QA `0.3.2-dev.4` z opcją `--minimal-console` rozpoczął instalację z oficjalnego Gentoo Minimal `20261129T170102Z` bez drugiego ISO. Sam pobrał materiały, przygotował pakiety, przedstawił plan i wykonał dziewięć etapów na pustym VDI. W VirtualBox 7.2.22, UEFI, systemd i ext4 potwierdzono logowanie, `sudo`, sieć, HTTPS 200 i ustawienia PL przy pierwszym rozruchu oraz po restarcie z odłączonym ISO i dyskiem roboczym. Plik zwykłego użytkownika zachował skrót. Próba wymagała dedykowanego ext4 na materiały. Dowody są w lokalnym `build/stable-qualification/`.
- 4 grudnia 2026 lokalny `0.3.2-dev.3` wystartował z oficjalnego Gentoo Minimal `20261129T170102Z` w VirtualBox 7.2.22. Instalacja zatwierdzona w GTK ukończyła wszystkie dziewięć etapów na nowym VDI 40 GiB. Po odłączeniu ISO i roboczego VDI Gentoo uruchomiło się z docelowego ext4. SDDM zalogował `gixqa` do Hyprlanda 0.57.2 przez UWSM przy pierwszym rozruchu i po `systemctl reboot`. Zaliczyło 13 kontroli sesji, a osobne próby potwierdziły uruchomienie Thunara z Rofi, uwierzytelnienie w graficznym oknie polkit oraz blokadę i odblokowanie sesji. Po restarcie sprawdzono ponownie terminal Foot, katalog domowy i HTTPS 200. Próba korzystała z przygotowanego i zweryfikowanego zestawu 762 pakietów na woluminie roboczym. Dowody są w lokalnym `build/minimal-install-evidence/`.
- 3 grudnia 2026 pakiet `0.3.0-rc2-local` przeszedł ponowną instalację z oficjalnego LiveGUI na pustym VDI. Pierwszy rozruch bez ISO dał `LANG=en_US.UTF-8` i `LC_TIME=pl_PL.UTF-8` bez ręcznej zmiany konfiguracji zainstalowanego systemu. [Macierz kwalifikacji i dowody](kwalifikacja-0.3.md#hyprland-en-od-zatwierdzenia-w-gtk-do-logowania).
- `make check check-reference` potwierdziło 35 przypadków. Obejmują walidację starego szkicu, kontrolę tożsamości i pojemności dysku, oddzielenie importu od zgody, odrzucenie nieobsługiwanego ustawienia i starego skrótu, anulowanie po zamknięciu połączenia oraz wykrycie rozbieżności bazy pakietów lub sumy initramfs w jednym odczycie archiwum. Test konfiguracji systemu sprawdził także niezależne ustawienia języka i formatów.
- W oficjalnym `livegui-amd64-20260913T163055Z.iso` z jądrem 7.2.5 wykonawca rozpoznał optyczne środowisko live i nowy VDI o pojemności 40 GiB. Kreator zablokował instalację po wybraniu dysku kontrolnego o pojemności 256 MiB. Proces GTK miał UID 1000, zerowe capabilities i aktywny seccomp. Przed zapisem odczytano pełną sumę dysku kontrolnego. Dotychczasowy VDI z działającą instalacją Hyprlanda pozostawał poza tą próbą.
- Pierwsze otwarcie okna instalacji przez AT-SPI zawiesiło obsługę zdarzeń. Wykonawca zweryfikował materiały i przesłał plan, a operacje dyskowe pozostały zablokowane. Po usunięciu zagnieżdżonej pętli GTK okno reagowało na AT-SPI również podczas weryfikacji. Przycisk zapisu pozostał nieaktywny po wpisaniu obu haseł i uaktywnił się po zaznaczeniu zgody.
- Plan ukończonego przygotowania obejmował 762 pakiety, w tym 548 ze stage3, 169 binarnych i 45 przygotowanych ze źródeł. Próg wyniósł 9&nbsp;865&nbsp;908&nbsp;224 bajty. Wybrano angielskie komunikaty systemu, polskie formaty, `pl` w konsoli, `us,pl` w Hyprlandzie i strefę `UTC`. Zatwierdzenie przez GTK uruchomiło wykonawcę i zapis na wskazanym VDI.
- Po komunikacie końcowym wszystkie etapy dziennika miały stan `done`. Dysk kontrolny zachował pełną sumę SHA-256 `a6d72ac7690f53be6ae46ba88506bd97302a093f7108472bd9efc3cefda06484`. Po odłączeniu wszystkich pozostałych nośników VirtualBox 7.2.22 r175245 uruchomił Gentoo z zatwierdzonego VDI. Linux zamontował ext4 z UUID `9ee9e16c-d0c1-49a7-bf73-06e09db6799d` po zmianie nazwy urządzenia z `sdb2` na `sda2`.
- Logowanie przez SDDM do Hyprlanda 0.57.2 zadziałało po pierwszym starcie i po miękkim restarcie bez ISO. Sprawdzono Wayland, Foot, monitor `Virtual-1` 1280 × 800, lokalne sudo, układy `us,pl` i Ethernet zakończony odpowiedzią HTTPS 200. W drugim uruchomieniu sesja miała `LANG=en_US.UTF-8` i `LC_TIME=pl_PL.UTF-8`, a system przechował klawiaturę konsoli `pl` i strefę `UTC`. Thunar otworzył katalog domowy i zgłosił brak usługi generowania miniatur.
- Pierwsza sesja ujawniła starsze `LANG=C.UTF-8` w wygenerowanym przez Portage `/etc/profile.env`. Na tym VDI uruchomiono `env-update` i potwierdzono poprawne wartości po restarcie. Pakiet zawiera teraz tę operację po `locale-gen` oraz filtruje wyjście narzędzi do ustawiania haseł. Testy kodu obejmują obie poprawki. Pełna próba od pustego dysku została wykonana przed dodaniem tych dwóch zmian. [Podręcznik Gentoo o zmiennych środowiska](https://wiki.gentoo.org/wiki/Handbook:Parts/Working/EnvVar).
- Zrzuty, podsumowanie zatwierdzonego planu i skróty logów są w lokalnym `build/wizard-vm-evidence/`. Import przez AT-SPI sprawdzono oddzielnie na LiveGUI. Inne pulpity, sprzęt fizyczny i uruchomienie graficzne z Minimal mają odrębne kryteria. [Raport startu na LiveGUI](livegui-030.md).
