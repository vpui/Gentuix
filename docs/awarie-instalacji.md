# Próby awarii instalatora

2 grudnia 2026 użyto osobnej VM `gentoo-installer-fault-tests` w VirtualBox 7.2.22 r175245, z UEFI, Gentoo Minimal `install-amd64-minimal-20261129T170102Z.iso` i jądrem `6.18.65`. Pierwsze próby używały pakietu `0.3.0-fault-test` o SHA-256 `c3431bca114c0e4840952860f6ca5bfb30c9c992e806f4faca8265b332537a90`. Przygotowane materiały Hyprlanda odczytywano z dysku różnicowego. Do zapisu przeznaczono nowe VDI, a osobny dysk 256 MiB służył do kontroli odmowy i porównania danych. Rozłączenia sprawdzano przez rzeczywiste gniazdo wykonawcy. Klient testowy uruchomiony jako `nobody` używa protokołu aplikacji GTK.

## Kontrole przed zapisem

- Próba planu dla dysku 256 MiB zwróciła kod 1 przed zmianą układu.
- Wykonawca zweryfikował podpis stage3, po czym odrzucił osobne, celowo uszkodzone archiwum. Klient otrzymał zdarzenie błędu z `attempted=false`.
- W próbie rozłączenia klient nie wysyłał zgody. Odczyty wykonane poleceniem `probe` miały identyczne skróty przed próbami, po odrzuceniu archiwum i po rozłączeniu. Serwer przyjął kolejne połączenie. Test kodu sprawdził też rozłączenie po odebraniu planu, przed jego zatwierdzeniem.

## Przerwanie zapisu

Wyłączono wirtualny kabel sieciowy. `ip` pokazało `NO-CARRIER`, a próba HTTPS zakończyła się błędem DNS. Z lokalnymi artefaktami wykonawca przyjął zgodę i kontynuował po zamknięciu połączenia. W osobnej konsoli potwierdzono działanie `tar` i wysłano `SIGKILL` do grupy procesu wykonawcy. Dziennik miał `done` dla GPT, FAT32 i ext4 oraz ostatni wpis `started` dla `extract_prepared_system`. Wynik `probe` potwierdził zmianę układu dysku. Partycje celu były odmontowane po zakończeniu grupy procesów. Pełny SHA-256 dysku kontrolnego pozostał `a6d72ac7690f53be6ae46ba88506bd97302a093f7108472bd9efc3cefda06484`.

## Ponowienie po restarcie

Po `SIGKILL` pozostało gniazdo w `/run`. Ponowny rozruch z Minimal usunął stan z `/run`, a ten sam roboczy ext4 zachował plik blokady i dziennik. Pakiet `0.3.0-recovery-dev` o SHA-256 `8c2a64a378da7ca2af074c8f32635ae0ff5df24599c8721b3ebd90cb76327466` sprawdza blokadę przed odczytem pakietów. `plan` dla tego samego dysku i `apply` istniejącego planu zwróciły kod 1. To samo żądanie przez gniazdo kreatora otrzymało błąd z `attempted=false`. Komunikaty wskazały niedokończoną instalację, a odczyt układu partycji pozostał identyczny przed odmowami i po nich.

## Ukończenie po rozłączeniu i bez sieci

Przy nadal odłączonej sieci uruchomiono pakiet `0.3.0-recovery-dev` dla drugiego, pustego VDI. Klient odebrał potwierdzenie przyjęcia zgody i rozłączył się. Wykonawca ukończył wszystkie dziewięć etapów zapisu, łącznie z instalacją rozruchu UEFI, synchronizacją, sprawdzeniem i odmontowaniem celu. Zwrócił kod 0, usunął blokadę ukończonego celu i zachował blokadę przerwanego celu. Końcowy SHA-256 dysku kontrolnego był identyczny jak przed próbami. Ta próba kwalifikuje wykonanie instalacji do odmontowania dysku. Rozruch Hyprlanda z dysku opisano w [osobnej próbie](kreator-instalacja.md#stan-kwalifikacji).

## Brak miejsca w testach kodu

`make check check-reference` zaliczyło 38 przypadków, w tym trzy dodatkowe testy stanów awaryjnych. Symulowane `ENOSPC` podczas zapisu pliku blokady kończy próbę przed wywołaniem operacji na dysku. Symulowany brak miejsca w trakcie rozpakowywania zostawia wpisy `started` i `failed` oraz blokadę celu. Osobny przypadek potwierdził usunięcie blokady po sukcesie, zachowanie dziennika i dalsze odrzucanie tego samego zatwierdzonego planu. Końcowa poprawka w kodzie przekazuje błąd po zatwierdzeniu do procesu nadrzędnego. Test gniazda z wstrzykniętym `ENOSPC` potwierdził zdarzenie błędu i propagację wyjątku. Tę poprawkę sprawdzono w testach lokalnych po zbudowaniu pakietów użytych w VM.

## Interpretacja dziennika

`incomplete-target-*.json` łączy stabilny identyfikator dysku ze skrótem planu i nazwą dziennika. Plik jest synchronizowany na roboczym ext4 przed modyfikacją GPT. `started` bez późniejszego `done` lub `failed` oznacza nieustalony wynik operacji. Po twardym przerwaniu zachowaj katalog roboczy i odczytaj tablicę partycji oraz montowania. Wykonawca blokuje nową próbę na tym samym celu w tym samym katalogu. Automatyczne wznowienie nie jest dostępne.

## Powtórzenie i zakres

Użyj tych samych [materiałów Hyprlanda](kreator-instalacja.md#przygotowanie-vm) i pustych dysków VM. Zbuduj lokalny pakiet poleceniem `make BUNDLE=gentoo-installer-0.3.0-recovery-dev-linux-x86_64 bundle`. Przed pierwszą próbą odczytaj cel poleceniem `probe` i oblicz SHA-256 całego dysku kontrolnego. Polecenia konsoli, identyfikatory oraz klient testowy są w `build/fault-test-evidence/`. Klient przyjmuje `close-before`, `close-after` lub `reject`, stabilną ścieżkę celu i dla `reject` fragment oczekiwanego komunikatu. Tryb `close-after` zatwierdza wymazanie celu wskazanego przez uruchomionego wykonawcę.

Próba sieci obejmuje wykonanie z lokalnych artefaktów po odłączeniu sieci. Pobieranie i odzyskiwanie niedokończonych transferów to osobny test. Trwałość dziennika sprawdzono podczas normalnego restartu po `SIGKILL`. Utrata zasilania wymaga oddzielnej próby. Test okna GTK przez `make check-ui` w WSL wymaga brakującego tam `xvfb-run`.
