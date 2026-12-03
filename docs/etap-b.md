# Etap B – kreator i szkic instalacji

Kreator 0.2.0 korzysta z C, GTK 3 i katalogu dziesięciu profili. Zachowano diagnostykę Xlib i framebuffer oraz paczkę 0.1.0. Każdy wybór tworzy szkic. Ekran podsumowania przedstawia błędy, wymagania do weryfikacji i JSON do skopiowania.

## Testy logiki

Na Linuksie `make check` uruchamia testy bez serwera graficznego. Obejmują zachowanie ustawień po zmianie widoku, reset kroku, odrzucanie niepoprawnych wartości, zgodność init i profilu, rozruch BIOS i UEFI, dysk w użyciu, schemat JSON i brak potwierdzenia w szkicu, polskie i angielskie reguły liczby mnogiej, podmianę dysku oraz aktualizację pakietów wejściowych zależnie od wybranych komponentów.

## Profile i zależności

Katalog oznacza Hyprland jako kandydata do prób. Metadane wskazują wersję 0.57.2 i przypiętą rewizję dodatkowego repozytorium. Próba Portage w izolowanym katalogu sprawdziła dane wybranych pakietów z oficjalnego repozytorium. Pełne rozwiązanie grafu z repozytorium dodatkowym, blokada wersji, instalacja i start z dysku są odrębnym testem akceptacyjnym. [Ścieżka Hyprlanda](hyprland.md).

## Uruchomienie i granica uprawnień

[Start z Minimal](minimal.md) i [testy izolacji](uprawnienia.md) mają osobne protokoły. Layout GTK stosuje natywne kontrolki i zawijanie tekstu. Przegląd czytnikiem ekranu, pisma RTL, CJK i innych metod wprowadzania pozostaje częścią kwalifikacji katalogów językowych.

## Próba kreatora 0.2.0 w LiveGUI

29 listopada 2026 uruchomiłem `livegui-amd64-20260913T163055Z.iso` z UEFI w VirtualBox 7.2.22. Gość działał na jądrze `7.2.5-gentoo-dist` i pulpicie KDE Plasma. Kreator wystartował przez XWayland po weryfikacji SHA-256 archiwum na hoście i na drugim, optycznym nośniku w gościu. W VM znajdował się jeden odrębny zapisywalny dysk testowy VBOX HARDDISK 256 MiB (`/dev/sda`).

- Sprawdziłem wszystkie osiem kroków, przyciski „Wstecz” i „Dalej”, przełączenie PL/EN, trzy poziomy szczegółowości i skalę 150% na ekranie powitalnym. Skrót Ctrl+F oraz Tab i Enter prowadziły z wyniku wyszukiwania do właściwego kroku. [Zrzut skali 150%](livegui-020-skala.png).
- Kreator rozpoznał jedyny dysk testowy, pozostawił wybór pusty i przyjął cel po ręcznym wskazaniu. Podsumowanie zawierało ostrzeżenie o utracie danych w planie całego dysku.
- Hyprland z OpenRC zwrócił błąd `issue.profile_init`. Po przełączeniu na systemd błąd zniknął. Status kandydata, przegląd dodatkowego repozytorium i rozwiązanie zależności pozostały do weryfikacji. [Zrzut konfliktu](livegui-020-konflikt.png).
- Odczytałem szkic ze schowka X11 w osobnym procesie i sprawdziłem jego JSON. Szkic zachował polski interfejs, język systemu `en_US.UTF-8`, układy `pl,us` i parametr `-O2 -pipe` wpisany w widoku eksperckim. W widoku zalecanym pole pozostawało ukryte. Cel miał zgodny odcisk, a potwierdzenie, wynik rozwiązania zależności i artefakty miały wartość `null`. [Podsumowanie](livegui-020-podsumowanie.png), [szkic JSON](livegui-020-szkic.json).
- Proces działał z UID 1000, GID 100 i grupami sesji, w tym `disk`. `CapInh`, `CapPrm`, `CapEff` i `CapAmb` miały wartość zero, `NoNewPrivs=1`, `Seccomp=2`. W kernelu aktywny był Landlock. W migawce deskryptorów procesu znajdowały się m.in. `/dev/null`, potoki i gniazda sesji. Przyciskiem „Zamknij” zakończyłem aplikację z kodem `0`.

**Zawartość dysku testowego pozostała identyczna.** Pobrałem z VDI 268 435 456 bajtów w formacie RAW przed uruchomieniem VM i po jej zamknięciu. Obie kopie miały SHA-256 `a6d72ac7690f53be6ae46ba88506bd97302a093f7108472bd9efc3cefda06484`. VM została wyłączona z poziomu gościa, a dysk testowy odłączony. Sześć testów `make check` przeszło pomyślnie.

**Uwagi do interfejsu.** Po wybraniu z wyszukiwarki „Parametry kompilacji” krok z pakietami otworzył się u góry, a pole trzeba było odsłonić przez przewinięcie. Kółko myszy nad listą „Stabilność pakietów” zmieniło jej wartość. Przywrócenie ustawień kroku cofnęło tę zmianę.

Próba dotyczy działania kreatora na bezpośrednio uruchomionym LiveGUI. Instalacja z rozruchem z dysku, test sprzętu fizycznego i uruchomienie okna na ścieżce `kexec` z Minimal pozostają osobnymi próbami.

## Następny etap

Następny test łączy potwierdzone stage3 z rozwiązaniem zależności w kontrolowanym środowisku. Po przypięciu artefaktów i wdrożeniu osobnego procesu wykonawczego można przejść do instalacji na dedykowanym obrazie dysku VM i próby startu bez ISO.
