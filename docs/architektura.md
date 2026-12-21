# Architektura Gentoo Installer

## Warstwy i stan

| Warstwa | Stan i granica |
| --- | --- |
| Launcher | Bootstrap wybiera pakiet dla bieżącego obrazu live, weryfikuje manifest podpisem wydawcy oraz sprawdza sumę paczki. Start GUI i profil systemu docelowego są niezależne. Na Minimal podpisana receptura pozwala przygotować graficzny runtime z zakresów oficjalnego obrazu Gentoo. |
| GUI | Zachowane okno diagnostyczne Xlib/framebuffer oraz kreator GTK 3 w C. Formularze i nawigacja korzystają z deklaracji `OptionSpec`. Widoki mogą ukryć opcję, jej wartość nadal pozostaje w modelu. |
| Konfiguracja | `src/model.c` przechowuje wybory bez API do zmiany dysków, zarządzania pakietami i uruchamiania poleceń. Dane w modelu mają charakter żądania. |
| Inwentarz | `src/hardware.c` czyta sysfs i procfs, rozróżnia użycie stwierdzone od nieustalonego i wiąże wybrany dysk z migawką danych. Wykonawca niezależnie sprawdza nośnik live, użycie oraz tożsamość celu w topologii obsługiwanej przez próbę referencyjną. |
| Katalog profili | `data/profiles/*.ini` zawiera metadane w schemacie 1, status, rodzaj sesji, init, źródło i pakiety wejściowe. Dodanie manifestu nie wymaga kompilacji. Status produktu pochodzi z testów pełnego rozruchu, a katalog nie może sam sobie nadać uprawnień. |
| Tłumaczenia | `data/locales/*.ini` zawiera identyfikatory wiadomości, kierunek tekstu, stan przeglądu i deklaratywne reguły liczby mnogiej dla liczb całkowitych. Katalogi są odkrywane dynamicznie. Brakujące wpisy przechodzą na angielski. |
| Walidacja | `src/validation.c` zwraca reguły z identyfikatorem i krokiem do poprawy. Konflikty blokujące i pozycje do weryfikacji mają odrębne statusy. |
| Planowanie | `src/plan.c` eksportuje szkic JSON w schemacie 1, z żądaniami, nakładką profilu, inwentarzem i konfliktami. Artefakty, wynik zależności i potwierdzenie pozostają puste do czasu wykonania odpowiednich etapów. |
| Import | `src/draft_import.c` odtwarza preferencje ze szkicu, pomija tożsamość dysku i pola wykonawcze oraz odsyła ustawienia do normalnej walidacji. |
| Przygotowanie | `tools/reference_sources.py` pobiera przypięte wejścia i akceptuje do ponownego użycia pliki po weryfikacji. `tools/prepare-reference.py` uruchamia Portage w odrębnym stage3 na wydzielonym ext4 i zapisuje obraz systemu z listą rzeczywiście zainstalowanych pakietów. Eksperymentalna ścieżka bez pulpitu uruchamia te kroki na żądanie z kreatora. |
| Wykonanie | `tools/install-reference.py` obsługuje plan schematu 2 przez `prepared-gate`. W trybie `serve` osobny proces administratora przedstawia plan kreatorowi przez gniazdo uniksowe i przyjmuje zgodę z tego samego połączenia. Ścieżka konsolowa ma własne potwierdzenie. Wspólne są kontrole dysku, blokady i dziennik. |

## Dlaczego zachowaliśmy C i dodaliśmy GTK

Bufor diagnostyczny miał ustaloną siatkę, wbudowany ograniczony zestaw glifów i własne przyciski. Złożony kreator wymaga kontrolek dla czytników ekranu, składu Unicode, bidi, zastępczych fontów, metod wprowadzania i układu reagującego na zawijanie. GTK zachowuje C oraz podział warstw. Standardowe kontrolki zapewniają fokus i interfejs ATK, a Pango kształtuje tekst z fontami sesji. Kreator używa polityki instalatora dla jego języka i skali. System docelowy ma własne ustawienia języka, regionu, klawiatury, strefy, IME i fontów. [GTK i dostępność](https://docs.gtk.org/gtk3/method.Widget.get_accessible.html), [Pango](https://docs.gtk.org/Pango/).

Polski i angielski są pierwszymi katalogami użytkowymi. Obsługa kierunku RTL i składanie pisma przez GTK są podstawą kolejnych tłumaczeń. Test modelu ładuje zewnętrzny katalog RTL z arabskim tekstem UTF-8 i sprawdza jego reguły oraz angielski tekst zastępczy dla brakującej formy. Układ GTK wymaga osobnych prób z tekstem arabskim, CJK, mieszanym bidi i IME. Kryteria dla języka obejmują przegląd człowieka, pokrycie wiadomości, reguły mnogie, widoczny fokus, czytnik ekranu i układ z dłuższym tekstem. Osoba tłumacząca dodaje osobny plik `.ini`, zachowuje identyfikatory i wypełnia pola `id`, `name`, `direction` oraz `status`. Reguły mnogie klasyfikują liczbę zapisaną cyframi, pierwsze dopasowanie wybiera kategorię, a `other` jest domyślne. Wartości `{n}` są zastępowane jako tekst.

## Przepływ do instalacji

1. Program odczytuje sprzęt, a użytkownik wybiera ustawienia z rejestru. Widoki Zalecany, Konfigurowany i Ekspercki operują na tych samych polach.
2. Resolver uruchamia Portage wobec zgodnego i zweryfikowanego stage3. Ustala repozytoria, rewizje, USE, politykę licencji, zestaw wersji oraz źródło i sumę każdego artefaktu. Tryb binarny przechodzi tylko przy pełnym dopasowaniu.
3. Warstwa planowania wiąże rozwiązane artefakty z konkretnym układem i tożsamością dysków. Podgląd pokazuje operacje i zakres utraty danych. Każda zmiana istotnego parametru wymaga nowego skrótu planu i nowej zgody.
4. Proces wykonawczy przyjmuje wyłącznie zdefiniowane operacje i weryfikuje schemat, poświadczenia lokalnego klienta i zgodę na zidentyfikowany plan. Kontroluje dysk, nośnik live, montowania, swap i zależności bezpośrednio przed rozpoczęciem. Po otwarciu urządzenia wiąże je z weryfikowaną tożsamością i odrzuca podmianę.
5. Proces zapisuje ograniczony dziennik. Oddziela stan ukończonego etapu od przerwanego i modyfikacje partycji od pracy odwracalnej. Powtórzenie formatowania wymaga odpowiedniej decyzji i nowej zgody. Hasła mogą trafić wyłącznie do oddzielnego wejścia silnika i są wyłączone z eksportu.
6. Test akceptacyjny kończy się startem z dysku bez ISO i weryfikacją rzeczywiście włączonych funkcji. Stan VM i fizycznych urządzeń jest raportowany osobno.

Ścieżki referencyjne używają wspólnego wykonawcy dla x86-64, UEFI, GPT, ESP, ext4, glibc i systemd. Wariant konsolowy i wariant graficzny Hyprland w VirtualBox mają udokumentowany rozruch z dysku. Kreator zatwierdza przygotowany plan. Przygotowanie Hyprlanda nadal korzysta z osobnego etapu. Następne profile i OpenRC wymagają własnych adapterów i testów. [Instalacja z kreatora](kreator-instalacja.md) · [Przygotowanie wersji 1.0](stabilne-wydanie.md).
