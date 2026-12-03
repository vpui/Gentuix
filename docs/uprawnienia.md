# Uprawnienia kreatora i silnika

## Proces graficzny

Testowe konto Gentoo LiveGUI używa UID 1000, głównej grupy `users` i m.in. dodatkowej grupy `disk`. To ustawienie obrazu może dawać dostęp do urządzeń blokowych mimo zwykłego UID. Zabezpieczenie działa w samym procesie kreatora, od startu przed otwarciem sesji graficznej. Pierwsza wersja stosuje je w oknie X11/XWayland i kreatorze GTK. [Raport konta](livegui-probe.txt).

- Proces odrzuca UID lub GID 0 oraz rozbieżność między rzeczywistym, efektywnym, zapisanym i plikowym identyfikatorem. Wymaga zerowych zbiorów capabilities `CapPrm` i `CapEff`. Czyści `CapInh`, w tym obecne przed startem `CAP_WAKE_ALARM`, oraz capabilities ambient, ustawia `no_new_privs` i wyłącza zrzuty dostępne innym procesom. Zbiór ograniczający `CapBnd` może pozostać niepusty. [Dokumentacja no_new_privs](https://docs.kernel.org/userspace-api/no_new_privs.html).
- Landlock od ABI 5 blokuje otwarcie plików i urządzeń do zapisu, obcinanie plików, tworzenie i usuwanie ścieżek oraz uruchamianie nowych programów. Uprawnienia nadane przez grupę `disk` albo ACL nie pozwalają ominąć tej reguły. Interfejs odczytuje potrzebne pliki, a Landlock zabrania wywołań sterowników urządzeń przez `ioctl` na deskryptorach otwartych po założeniu reguł. Wspólne wywołania niezależne od sterownika podlegają regułom jądra. [Dokumentacja Landlock](https://docs.kernel.org/userspace-api/landlock.html).
- Wejście standardowe zastępuje `/dev/null`. Wyjście i błędy mogą zachować potok, pseudoterminal sesji albo `/dev/null`. Kod zamyka pozostałe typy, w tym zwykły plik podany jako wyjście i deskryptor urządzenia blokowego. Zamyka też wszystkie odziedziczone deskryptory od 3 wzwyż. Do zachowania logu użyj potoku `2>&1 | tee /tmp/installer.log`.
- Seccomp dodatkowo odrzuca `io_uring`, `pidfd_getfd`, `ptrace`, zapis pamięci innych procesów oraz `TIOCSTI` i `TIOCLINUX` na odziedziczonych terminalach. Brak mechanizmu lub błąd ustawienia zabezpieczenia kończy uruchamianie aplikacji. [Dokumentacja seccomp](https://docs.kernel.org/userspace-api/seccomp_filter.html).

Warstwa broni przed bezpośrednim zapisem przez ścieżki i odziedziczone deskryptory. X11 lub Wayland, schowek i standardowe usługi użytkownika pozostają zaufanymi elementami sesji. Protokół Wayland potrafi przekazywać deskryptory przez `SCM_RIGHTS`, więc filtr pozostawia potrzebne wywołanie `recvmsg`. Reguły nie cofają uprawnień deskryptora już otwartego przez inny proces i nie filtrują metod usług D-Bus. Izolacja od wrogiego serwera wyświetlania, arbitralnej delegacji przez usługi sesji i obcych deskryptorów wymaga osobnego pośrednika lub osobnego kontekstu bezpieczeństwa. W bieżącym kreatorze podsumowanie można kopiować przez schowek. Eksport plikowy przewidziano po stronie odrębnego procesu. [Koncepcja bezpieczeństwa Landlock](https://docs.kernel.org/security/landlock.html).

Backend framebuffer korzysta z innego modelu. Nadzorca uprzywilejowany zamyka zastane deskryptory i otwiera wyłącznie potrzebne urządzenia konsoli, grafiki i wejścia. Proces renderujący porzuca dodatkowe grupy i stosuje Landlock oraz seccomp przez `sandbox_lock_access()`. Zachowuje on wcześniej zmapowany ekran i ograniczone deskryptory wejścia. Filtr nie zmienia uprawnień wcześniej otwartych deskryptorów, więc odpowiedzialność za ich weryfikację leży po stronie nadzorcy. Ta ścieżka wymaga osobnego testu wykonania na obrazie udostępniającym `/dev/fb0`. [Kod framebuffer](../src/fb.c), [wyniki etapu A](etap-a.md).

## Kontrakt silnika wykonawczego

W próbie 0.3.0 wykonawca jest osobnym programem konsolowym uruchamianym przez administratora VM. Plan i materiał przygotowania mieszczą się na kontrolowanym woluminie roboczym. Wykonawca sam sprawdza nośnik live i wiąże plan z aktualnie otwartym urządzeniem. Potwierdzenie dotyczy skrótu bieżącego planu. Import w GUI dotyczy wyłącznie preferencji. [Zakres próby](wydanie-0.3.md).

W próbie z kreatora administrator uruchamia tego samego wykonawcę z poleceniem `serve`, jednym wskazanym VDI i konkretnym UID użytkownika live. Gniazdo uniksowe jest w katalogu kontrolowanym przez roota, a oba procesy sprawdzają tożsamość drugiej strony przez poświadczenia jądra. GUI wysyła wersjonowane żądanie z ustawieniami i tożsamością wybranego dysku. Wykonawca rozpoznaje urządzenie i porównuje je z celem podanym przy uruchomieniu. Pełny plan z pakietami i skrótem wraca do GUI. Zatwierdzenie działa tylko w połączeniu, które uzyskało ten plan. Protokół przyjmuje przygotowanie i zatwierdzenie. Prawo użycia gniazda obejmuje procesy wskazanego UID. [Instrukcja próby](kreator-instalacja.md).

Silnik sprawdza zgodność wersji, zakres operacji, tożsamość klienta i ważność potwierdzenia. Ponownie sprawdza wszystkie wybrane cele, rozmiar, aktywne systemy plików, użycie jako swap, zależności urządzeń i nośnik środowiska live tuż przed pierwszym zapisem. Zmiana celu, układu partycji albo potwierdzonego planu wymaga ponownego potwierdzenia. Błędy rozpoznania zatrzymują operację. Testy wykonania używają wyłącznie przydzielonych obrazów dysków VM.

## Powtórzenie próby

Zbuduj próbnik na x86-64 z aktualnymi nagłówkami ABI Linuksa.

```sh
mkdir -p build
cc -O2 -std=c11 -Wall -Wextra -Wpedantic -Werror -Isrc \
    tools/sandbox-probe.c src/sandbox.c -o build/sandbox-probe
```

Przenieś binarkę na testową LiveGUI i uruchom jako zwykły użytkownik. Próbnik tworzy własny plik tymczasowy. Sprawdza odczyt i odmowę zapisu, obcięcia, utworzenia i usunięcia pliku. Testuje też zamknięcie dodatkowego deskryptora oraz zastąpienie nieodpowiednich deskryptorów standardowych.

W VM można dodać próbę urządzenia blokowego z ACL. Polecenia wymagają `losetup`, `getfacl` i `setfacl`. Potwierdź przed próbą, że urządzenie loop wskazuje tymczasowy obraz i jest odmontowane. Próbnik sprawdza to w `sysfs` i `mountinfo`. Pomyłka w ścieżce zatrzymuje próbę. Sprawdzane są otwarcie urządzenia do zapisu i odczytowy `LOOP_GET_STATUS64`. Próbnik nie zapisuje danych na urządzeniu.

```sh
(
    set -e
    work=$(mktemp -d /tmp/gentoo-sandbox-disk.XXXXXX)
    dev=
    cleanup() {
        if [ -n "$dev" ]; then
            sudo setfacl -x "u:$(id -u)" "$dev" || :
            sudo losetup -d -- "$dev" || return
        fi
        rm -f -- "$work/disk.img"
        rmdir -- "$work"
    }
    trap cleanup EXIT
    truncate -s 1M "$work/disk.img"
    dev=$(sudo losetup --find --show -- "$work/disk.img")
    sudo setfacl -m "u:$(id -u):rw" "$dev"
    getfacl -cp "$dev"
    ./sandbox-probe "$dev"
)
```

Weryfikacja procesu GUI w VM polega również na sprawdzeniu grup, zbiorów capabilities i deskryptorów w `/proc/<PID>/status` oraz `/proc/<PID>/fd`. Po wyłączeniu zrzutów dostęp do spisu deskryptorów wymaga roota. Składnia buduje się z `-Werror`. WSL 1 na hoście kończy próbę błędem `ENOSYS`.

## Wyniki w VM

Próba z odrębnym obrazem loop w testowej LiveGUI potwierdziła odmowę dostępu do zapisu mimo grupy `disk` i wpisu ACL. Wyniki sesji 0.2.0 oraz osobny status regresji 0.3.0 mają własne raporty. [Etap B](etap-b.md) · [próba 0.3.0](livegui-030.md).
