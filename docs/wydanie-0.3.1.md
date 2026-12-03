# Gentoo Installer 0.3.1

Pakiet rozwojowy powstaje lokalnie jako archiwum kodu i archiwum dla Linuksa x86-64. Każde zawiera wersję, manifest plików, dokumentację i licencję. Lista konfiguracji docelowych pozostaje w [katalogu produktu](katalog.md). Wyniki instalacji 0.3.0 mają oddzielną [macierz kwalifikacji](kwalifikacja-0.3.md). Wnioski odnoszą się do dokładnych konfiguracji wymienionych w raportach.

Ścieżka rozwojowa 0.3.2 dostarcza mały pakiet do uruchomienia tego samego kreatora z oryginalnego Minimal. [Małe środowisko graficzne](minimal-compact.md)

Wersja `0.3.1-dev.1` przeszła instalację Hyprlanda z kreatora, pierwszy rozruch i miękki restart z samego 40 GiB VDI. Dysk kontrolny zachował pełną sumę SHA-256. Wersja `0.3.1-dev.2` zmienia domyślną konfigurację Hyprlock, żeby pole hasła było widoczne również przed wpisaniem pierwszego znaku. Przyczyną było domyślne wygaszanie pustego pola w Hyprlock 0.9.7. [Konfiguracja Hyprlock 0.9.7](https://github.com/hyprwm/hyprlock/blob/v0.9.7/src/config/ConfigManager.cpp#L2021)

| Obszar | Implementacja i dowód | Potrzebne do pełnego wydania |
| --- | --- | --- |
| Środowiska startowe | LiveGUI 20260913 w VirtualBox. Oficjalny Minimal 20261101 uruchamia konsolę i eksperymentalnie przechodzi do dodatkowego kernela oraz runtime oficjalnego LiveGUI. [Raport](minimal.md) | Powtarzalne przygotowanie drugiego etapu z sieci, kolejne obrazy, wariant instalacyjny z GUI na Minimal, odrębne próby Secure Boot oraz innych Live USB. |
| Kreator | Osiem kroków GTK, trzy widoki jednego modelu, import i eksport szkicu, wyszukiwanie ustawia fokus. | Pełna próba klawiaturą i technologiami asystującymi, małe ekrany, wysoki DPI i 200%, kolejne ścieżki instalacji z GUI. |
| Języki | Katalogi INI, oddzielne locale i język GUI, UTF-8, liczba mnoga, kierunek tekstu oraz test kompletności. PL i EN wykorzystano w kwalifikacji 0.3.0. Niemiecki ma status „do weryfikacji”. | Recenzja DE przez użytkownika języka, katalogi z alfabetami nielacińskimi, próby RTL i CJK, dobór fontów i IME oraz sprawdzenie ustawień w zainstalowanym systemie. |
| Konfiguracja Gentoo | Referencyjny wykonawca amd64/glibc, systemd, GPT/UEFI i ext4 używa zweryfikowanego planu i artefaktów. | Dodatkowe konfiguracje Portage i kernela, warianty OpenRC, BIOS, Btrfs, układy ręczne, zachowanie danych, szyfrowanie i pozostałe opcje pamięci masowej. |
| Pulpity i konsola | Hyprland 0.57.2 z SDDM oraz wariant bez pulpitu uruchamiały się z VDI bez ISO w kwalifikacji 0.3.0. | Pozostałe profile z katalogu, odrębne konfiguracje init i GPU oraz testy sesji z każdej konfiguracji. |
| Sprzęt | Kwalifikacja referencyjna VirtualBox VMSVGA bez akceleracji 3D i emulowane połączenie Ethernet. | Osobne próby QEMU i sprzętu fizycznego z różnymi układami GPU, Wi-Fi, NVMe, urządzeniami wejścia oraz limitami miejsca i pamięci. |
| Granica uprawnień i awarie | Osobne procesy, zatwierdzenie planu i ponowne rozpoznanie dysku, blokada ponowienia po nieukończonym zapisie. Próbę awarii przeprowadzono w VirtualBox na dedykowanych VDI. [Raport awarii](awarie-instalacji.md) | Automatyczne wznowienie we wskazanych etapach oraz próby po utracie zasilania z trwałym dziennikiem. |
| Dystrybucja | Archiwa z manifestami i ustalonymi metadanymi, osobny podpis OpenPGP, źródła i licencja GPL-2.0-or-later. [Instrukcja budowania](../README.pl.md) | Wyznaczenie klucza publikacji i źródła jego zaufanej dystrybucji. Powtarzalny build i procedura testu każdej publikowanej wersji. |
| Pełna ścieżka instalacji | W VirtualBox zakończono instalację Hyprlanda z kreatora dev.1, rozruch z dysku i miękki restart bez ISO. Poprawkę Hyprlock z dev.2 sprawdzono na już zainstalowanym systemie. | Pełna instalacja od pustego dysku aktualnym kandydatem i odbiór pozostałych deklarowanych konfiguracji. |

## Priorytety pełnego wydania

1. **Gentoo Minimal.** Zapewnić start GUI z oficjalnego Minimal przez jedno polecenie. Launcher ma automatycznie rozpoznać środowisko, przygotować i zweryfikować potrzebne komponenty. Preferowana ścieżka używa mniejszego runtime bez drugiego pełnego ISO. Kryterium odbioru obejmuje działający obraz, wejście i sieć w uruchomionym GUI.
2. **Pełna instalacja Hyprlanda na najnowszej wersji.** Na aktualnym pakiecie przejść od uruchomienia instalatora przez wybór ustawień, weryfikację planu i instalację na pustym dysku testowym aż do logowania i sprawdzenia sesji po restarcie bez ISO. Zapisać wersję pakietu, konfigurację i wyniki.
3. **Wielojęzyczność.** Rozwijać katalogi poza PL i EN, z kontrolą kompletności i jawnym statusem recenzji. Sprawdzić długie tłumaczenia, pisma nielacińskie, układ RTL i fonty. Język kreatora, locale systemu i układy klawiatury pozostają niezależnymi ustawieniami.
4. **Kompletne pulpity.** Po kwalifikacji Hyprlanda wdrażać KDE Plasma, GNOME i Xfce w pierwszej kolejności, a następnie pozostałe profile z katalogu. Każdy profil przechodzi instalację, rozruch z dysku, logowanie i odbiór usług oraz funkcji swojej sesji.
5. **Konfiguracja Gentoo.** Rozszerzać wspólny planer i wykonawcę o OpenRC, kolejne układy dysków, szyfrowanie, systemy plików, polityki pakietów oraz profile użytkowników i zastosowań. Każdy wariant wymaga walidacji zgodności i testu faktycznego zastosowania ustawień. Warianty zachowujące dane wymagają sprawdzenia ich integralności.
6. **Różnorodny sprzęt.** Prowadzić osobne próby w VM oraz na komputerach stacjonarnych i laptopach z procesorami Intel i AMD oraz różnymi układami graficznymi. Macierz ma wskazywać sprzęt, sterownik, konfigurację i wykonane próby.
7. **Wydanie publiczne.** Przygotować odtwarzalne archiwa kodu i binarek, licencję `GPL-2.0-or-later` dla kodu projektu, podpis kluczem wydawniczym, instrukcję weryfikacji i uruchomienia oraz macierz zgodności opartą na wynikach prób. Publikacja następuje po kwalifikacji deklarowanego zakresu i uzyskaniu autoryzacji publikacji.

## Budowa i próby pakietu

Po zainstalowaniu zależności wskazanych w README uruchom `make check check-reference bundle source-bundle` na Linuksie x86-64. Odtwórz archiwum binarne z rozpakowanego archiwum źródłowego przy tym samym kompilatorze, zestawie bibliotek i `SOURCE_DATE_EPOCH`. Porównaj pliki archiwów bajt po bajcie. Podpisz sumy kontrolne oddzielnie i zweryfikuj podpis z publicznym kluczem wydawcy oraz pełnym odciskiem pobranym z niezależnego, zaufanego kanału. Czasy w podpisach i właściwości kluczy wydawcy zależą od procesu podpisywania.

Zgłoszenie powinno wskazywać wersję instalatora, model VM lub sprzętu, użyty obraz i kernel, wybrany etap, objaw oraz kroki do odtworzenia. Przy operacjach zapisu używaj dedykowanego obrazu dysku VM. Wysyłaj przejrzane logi bez haseł, kluczy i pozostałych sekretów.
