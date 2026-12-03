# Etap A – uruchomienie GUI

## Wybór technologii

Do eksperymentu wybrałem małe, wspólne GUI w C z dwoma backendami. Backend konsolowy rysuje przez `/dev/fb0` i pobiera zdarzenia z evdev na obrazach, które udostępniają te interfejsy. Na LiveGUI otwiera zwykłe okno w istniejącym X11 lub XWayland. Oba backendy korzystają z tego samego widoku, obsługi przycisków i odczytu danych. Fonty są rasteryzowane podczas budowania.

| Kryterium | Bezpośredni framebuffer | Weston na DRM/KMS |
| --- | --- | --- |
| Zgodność | Wymaga lokalnej konsoli VT i urządzenia framebuffer RGB. Obsługuje też klawiaturę bez myszy. Brak `/dev/fb0` blokuje ten backend. | Korzysta z DRM/KMS i wspieranych sterowników, bez zależności od `/dev/fb0`. Wymaga dostępu do urządzeń przez menedżer sesji, zwykle seatd lub logind. |
| Pakiet | Archiwum z oboma backendami zajmuje około 653 KiB. Backend framebuffer jest statyczny. | Pakiet dla Minimal musiałby dostarczyć kompozytor, klienta Wayland i brakujące biblioteki. Rozmiar zależy od konfiguracji renderera i elementów dostępnych na obrazie. |
| Pamięć | Widok ma pojedynczy bufor RGB o pojemności około 1,49 MiB. Kernel udostępnia osobno mapowanie framebuffer. | Sesja obejmuje proces kompozytora i bufory klienta. RSS Westona wymaga pomiaru na konkretnej konfiguracji. |
| Utrzymanie | Mało zależności dystrybucyjnych w pierwszym eksperymencie. Projekt sam obsługuje formaty pikseli, wejście na konsoli i powrót do trybu tekstowego. | Kompozytor zajmuje się wejściem i sesją graficzną. Projekt musi zbudować i aktualizować pakiet tej sesji oraz obsługiwać zgodny frontend Wayland. |

Wybór framebuffer pozwala z niewielkim pakietem sprawdzić ścieżkę startu na Minimal. Na tym etapie ma zakres ograniczony do wybranych urządzeń. Przed szerszym wsparciem sprzętowym warto porównać oba warianty w tej samej VM pod kątem RSS i rozmiaru spakowanej dystrybucji. [Linux framebuffer](https://docs.kernel.org/fb/api.html), [Linux evdev](https://docs.kernel.org/input/input.html), [Weston](https://wayland.pages.freedesktop.org/weston/toc/running-weston.html).

## Uprawnienia i zakończenie

- Na Minimal proces startowy root otwiera framebuffer, konsolę i wybrane urządzenia wejściowe. Osobny proces porzuca grupy dodatkowe, przechodzi na UID i GID `nobody` oraz ustawia `no_new_privs` przed uruchomieniem GUI. Proces root czeka na jego zakończenie i przywraca konsolę.
- Na LiveGUI cały proces działa jako użytkownik sesji. Launcher odrzuca start aplikacji z uprawnieniami root. Domyślne konto obrazu dziedziczy swoje grupy, w tym `disk`.
- Esc lub „Zamknij” kończą aplikację. Na Minimal proces nadzorujący obsługuje także TERM, HUP i INT. Zabicie nadzorcy przez SIGKILL może pozostawić konsolę w trybie graficznym. Sprzęt z ekranami dotykowymi i myszami raportującymi tylko pozycje bezwzględne wymaga dalszych prac.

## Weryfikacja

### Gentoo Minimal

Uruchomiłem `install-amd64-minimal-20261101T164556Z.iso` z UEFI w VirtualBox 7.2.22, z kontrolerem VMSVGA i 1536 MiB RAM. Podpis ISO zweryfikowałem kluczem Gentoo Automated Weekly Release. Zweryfikowałem sumę paczki w gościu, rozpakowałem ją z drugiego napędu optycznego i wykonałem `--probe` na tty1.

- Obraz uruchomił Linux 6.18.57. Dostępne były m.in. Python 3, curl, wget, tar, sha256sum, gpg, gpgv, ip, lsblk i urządzenia evdev.
- UEFI udostępniło jądru konsolę w trybie 1024 × 768 × 32. Konfiguracja jądra miała wyłączone `CONFIG_FB_DEVICE` oraz `CONFIG_DRM`. Użytkowy interfejs `/dev/fb0` i węzły `/dev/dri` były niedostępne. Launcher zakończył pracę z komunikatem o braku framebuffer. Klawiatura i konsola pozostawały dostępne.
- Odczytałem też konfiguracje jądra z oficjalnych obrazów Minimal z 13 września i 22 listopada 2026. W obu te same opcje były wyłączone. Ten odczyt nie obejmował uruchamiania tych dwóch obrazów.

Na przetestowanym Minimal oba warianty blokuje brak interfejsu wyświetlania w jądrze. Lokalne GUI dla rodziny Minimal wymaga obrazu uruchomionego z jądrem udostępniającym odpowiedni interfejs graficzny. [Konfiguracja Gentoo Release Engineering](https://github.com/gentoo/releng/blob/master/releases/kconfig/amd64/dist-amd64-livecd.config), [log Minimal](minimal-probe.txt).

### Gentoo LiveGUI

Uruchomiłem `livegui-amd64-20260913T163055Z.iso` w VirtualBox 7.2.22 z UEFI, VMSVGA, tabletem USB i 3072 MiB RAM. Podpis ISO zweryfikowałem kluczem Gentoo Automated Weekly Release. Na drugim nośniku optycznym zweryfikowałem SHA-256 archiwum i rozpakowałem pakiet do tymczasowego katalogu.

- W KDE Plasma pod Waylandem uruchomiło się okno XWayland. Aplikacja działała jako użytkownik `gentoo` z UID 1000. Jądro `7.2.5-gentoo-dist` udostępniło `/dev/dri/card0`, a loader odnalazł wszystkie biblioteki X11.
- Okno pokazało UEFI, 2934 MiB RAM i wersję jądra. Enter i kliknięcie wywołały odrębne komunikaty. Tab i Enter przełączyły skalę na 125%. Obie skale wyświetliły polskie znaki. [Zrzut przy 100%](livegui-klawiatura.png), [zrzut przy 125%](livegui-mysz.png).
- Esc przywrócił Konsole z kodem wyjścia 0. Proces GUI zużywał 5376 KiB RSS w pojedynczym pomiarze po starcie przy 100%. VM widziała dwa nośniki optyczne tylko do odczytu i własny obraz squashfs. [Log LiveGUI](livegui-probe.txt).

Testy uruchomienia wykonano w VirtualBox. Skrypt QEMU ma sprawdzony interfejs CLI. Uruchomienie ISO w QEMU pozostaje do osobnej weryfikacji.

## Kolejny etap

Domknięcie etapu A wymaga przetestowania dla Minimal ścieżki startowej z jądrem udostępniającym grafikę. Etap B obejmuje wykrywanie sprzętu i dysków w trybie tylko do odczytu, model planu z wersją schematu, walidację ustawień i eksport planu. Wybór init, profilu, kernela oraz bootloadera pozostaje otwarty.