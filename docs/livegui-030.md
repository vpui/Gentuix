# Start Gentoo Installer na oficjalnym LiveGUI

## Próba pakietu 0.3.0-wizard-dev z 2 grudnia 2026

Próba zaczęła się od wyłączonej VM `gentoo-installer-livegui-start` bez dysku twardego. VirtualBox 7.2.22 r175245 uruchomił Gentoo LiveGUI w UEFI z 3072 MiB RAM, dwoma vCPU i VMSVGA z wyłączonym 3D. Pakiet testowy znajdował się na drugim, zamontowanym tylko do odczytu nośniku optycznym.

| Składnik | Stan i identyfikacja |
| --- | --- |
| Oficjalny obraz | `livegui-amd64-20260913T163055Z.iso`, SHA-256 `d27a05ede7d568cc243f7503187ab7b60d1b0d70f2a5c18d5ffd601637239b3a`. Potwierdzono podpis Gentoo Automated Weekly Release z kluczem głównym `13EBBDBEDE7A12775DFDB1BABB572E0E2D182910`. |
| Środowisko graficzne | Jądro `7.2.5-gentoo-dist`, KDE Plasma w sesji Wayland, kreator GTK przez XWayland. Skrypt startowy OpenRC zgłosił błąd `xdm`, po czym uruchomiła się automatyczna sesja graficzna. |
| Archiwum instalatora | `gentoo-installer-0.3.0-wizard-dev-linux-x86_64.tar.gz`, SHA-256 `171c65294e556a2e0c6f73b24eaddaafef119411a1b6cf5e686ce1b946fb9ced`. W gościu sprawdzono sumę archiwum i wszystkie wpisy manifestu. |

## Wyniki

- Kreator wystartował z `--wizard` i przy zwykłym uruchomieniu launchera. Proces GUI miał UID 1000, zerowe capabilities, `NoNewPrivs=1` i `Seccomp=2`. Gość rozpoznał mechanizm Landlock, dysk optyczny LiveGUI i nośnik testowy. Zamknięcie kreatora zwróciło kod 0.
- Okno importu i komunikat błędu korzystają z głównej pętli GTK. Wywołanie importu przez AT-SPI działało wraz ze skrótem Ctrl+L i zatwierdzeniem klawiaturą. Poprawny szkic odtworzył angielski interfejs, widok ekspercki, skalę 125%, nazwę komputera i ustawienia Portage. Odrzucono uszkodzony JSON bez zmiany poprzednich preferencji.
- Eksport do schowka zachował zaimportowane ustawienia i wyczyścił dysk docelowy, potwierdzenie, wynik resolvera oraz artefakty. Kreator zablokował przygotowanie instalacji. Suma wczytanego pliku była identyczna przed uruchomieniem i po zamknięciu.
- Test widżetów uruchomiony bezpośrednio w XWayland potwierdził fokus i przewinięcie do wyniku wyszukiwania przy skali 125%, przewijanie bez zmiany zamkniętej listy i zachowanie ustawienia eksperckiego po przejściu do widoku prowadzonego. `make check check-reference` potwierdziło 35 pozostałych przypadków.
- Log GTK zawiera ostrzeżenia o blokadzie zapisu historii ostatnich plików przez sandbox oraz komunikat `gtk_popover_get_modal`. Import, zamykanie okien dialogowych i ponowne uruchomienie przeszły próbę. Artefakty są w lokalnym `build/livegui-start-evidence/`.

## Powtórzenie próby bieżącego pakietu

```sh
package=gentoo-installer-0.3.0-wizard-dev-linux-x86_64
make BUNDLE="$package" bundle
python3 tools/make-test-disc.py "dist/$package.tar.gz" "build/livegui-start-media.iso" --livegui-smoke
```

Uruchom oficjalne LiveGUI z pierwszego napędu i podłącz utworzone ISO do drugiego. W terminalu sesji KDE wykonaj

```sh
sudo mkdir -p /mnt/installer-test
sudo mount -o ro -L INSTALLER /mnt/installer-test
sh /mnt/installer-test/livegui-smoke.sh /mnt/installer-test
```

Skrypt wypisze ścieżkę szkicu i raportu gościa. Użyj pozycji **Wczytaj szkic JSON**, a następnie Ctrl+L. Po wczytaniu skopiuj szkic z podsumowania i sprawdź zachowanie ustawień oraz puste pola wykonawcze. Szerszą próbę zapisu i rozruchu z VDI opisuje [raport instalacji z kreatora](kreator-instalacja.md).

## Historyczna próba pierwotnego pakietu 0.3.0

Test widżetów GTK 3 w Xvfb sprawdził wyszukanie parametrów kompilacji i przeniesienie fokusu na widoczne pole przy skali 125%. Kółko myszy nad zamkniętą listą stabilności przewinęło formularz i zachowało wartość `per_package`. Podsumowanie w widoku prowadzonym zawierało zmianę wprowadzoną wcześniej w widoku eksperckim. Trzy testy modelu sprawdziły ponowny import ustawień, pomijanie pól wykonawczych oraz odrzucenie uszkodzonych danych.

Utworzono `dist/gentoo-installer-0.3.0-test-media.iso` i sprawdzono, że zawartość obrazu jest bajtowo zgodna z archiwum, plikiem sumy i skryptem testowym na hoście.

| Składnik | SHA-256 |
| --- | --- |
| Archiwum 0.3.0 na ISO | `8b5d9f52362f22e9902bf360732a47ec7962bb58279a750073ecac9aa7f70306` |
| `bin/installer-wizard` w tym archiwum | `a6ac637c20d2a96764616fdfb6d36c587042c74d0095d4ac7ed69b672c2c5f81` |
| `gentoo-installer-0.3.0-test-media.iso` | `b65a1f598b7349883e5d4b5c5669fe4d31bf6fdf8863d477f13d5a582fea3b42` |

### Procedura używana z pierwotnym pakietem

Na Linuksie z zależnościami budowania i modułem Python `pycdlib` przygotuj oddzielny nośnik optyczny.

```sh
make bundle
python3 tools/make-test-disc.py dist/gentoo-installer-0.3.0-linux-x86_64.tar.gz \
  dist/gentoo-installer-0.3.0-test-media.iso --livegui-smoke
```

Uruchom VirtualBox w UEFI z `livegui-amd64-20260913T163055Z.iso` na pierwszym napędzie i przygotowanym ISO na drugim. Do tej próby wystarczą oba napędy optyczne. Jeśli gość zamontował nośnik testowy automatycznie, użyj jego punktu montowania w poleceniu skryptu. W przeciwnym razie sprawdź poleceniem `lsblk`, który napęd jest drugim nośnikiem, i zamontuj go tylko do odczytu. Skrypt uruchom z terminala otwartego w sesji LiveGUI, jako jej zwykły użytkownik.

```sh
sudo mkdir -p /mnt/installer-test
sudo mount -o ro /dev/sr1 /mnt/installer-test
sh /mnt/installer-test/livegui-smoke.sh /mnt/installer-test
```

- Skrypt sprawdza sumę archiwum i manifest, rozpakowuje wersję 0.3.0 do nowego katalogu w `/tmp`, uruchamia pakiet i zapisuje parametry sesji oraz stan procesu w `guest.txt`.
- Wybierz import szkicu na ekranie powitalnym. W oknie wyboru pliku użyj Ctrl+L i wprowadź ścieżkę do pliku `draft.json` wskazaną przez skrypt. Plik należy do bieżącego użytkownika i ma tryb `0400`.
- Po imporcie sprawdź angielski interfejs, widok ekspercki, skalę 125%, nazwę `smoke-livegui-030` oraz brak wybranego dysku. Eksport szkicu z podsumowania ma zawierać `null` w polach `confirmation`, `dependency_resolution` i `resolved_artifacts`, niezależnie od wartości w pliku wejściowym.
- Wyszukaj `Compiler settings` i wybierz wynik. Pole `-O2 -pipe` ma być widoczne i aktywne. Przewiń nad zamkniętą listą stabilności. Formularz ma się przesunąć, a ustawienie `Per-package policy` pozostać wybrane. Wróć do ekranu powitalnego, przełącz widok na prowadzony i sprawdź obecność zmiany parametrów kompilacji w podsumowaniu.
- Zamknij kreator. Porównaj sumy pliku `draft.json` zapisane przed i po próbie oraz odczytaj kod wyjścia i stan procesu w `guest.txt`. Zachowaj ten raport oraz zrzuty wybranego pola i podsumowania.
