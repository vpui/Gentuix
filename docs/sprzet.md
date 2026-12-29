# Sterowniki i instalacja na prawdziwym komputerze

**Status: eksperymentalne.** Kod, testy, rozwiązanie zależności i instalacja na emulowanym komputerze UEFI z dyskiem NVMe są sprawdzone. Hyprland uruchomiono z pendrive'a na laptopie z Intel Core i3-1115G4. Działały grafika z akceleracją, Wi-Fi, dźwięk, Bluetooth, klawisze i wybudzanie. [Wynik próby](obraz-na-pendrive.md). Instalacji na dysku fizycznego komputera jeszcze nie wykonano. Wyniki takich prób trafią do [macierzy kwalifikacji](kwalifikacja-0.3.md).

## Dobór sterowników

Kreator ma na ekranie **Sprzęt** ustawienie **Sterowniki grafiki**.

| Wybór | Układy | Pakiety |
| --- | --- | --- |
| Automatycznie, otwarte (`open`) | Intel, AMD i NVIDIA przez nouveau | Mesa z obrazu stage3, sterowniki Xorg, `linux-firmware`, mikrokod Intel, SOF dla dźwięku |
| NVIDIA, własnościowy (`nvidia-595`) | Turing i nowsze, od GTX 16 i RTX 20 | Jak wyżej oraz `nvidia-drivers-595.112.13` |
| NVIDIA, własnościowy (`nvidia-580`) | Maxwell, Pascal i Volta, m.in. GTX 750, 900 i 10 | Jak wyżej oraz `nvidia-drivers-580.196.11` |

Wykonawca sam wybiera gałąź 580 lub 595 na podstawie identyfikatora PCI. Korzysta z listy producenta dołączonej do sterownika 595.112.13: 162 identyfikatory należą do gałęzi 580, a 293 do 595. Lista jest w `data/nvidia-devices.json`. Układ hybrydowy Intel lub AMD z NVIDIA jest dozwolony. Wykonawca odmawia w trzech przypadkach:

- karta jest starsza niż Maxwell,
- karty nie ma na liście, na przykład jest nowsza niż sterownik. Pakiet NVIDIA blokuje nouveau, więc taki komputer zostałby bez obrazu,
- kilka kart wymaga różnych gałęzi.

W każdym z nich pozostaje wybór automatyczny z otwartym nouveau.

### Zakres układów Intel

| Element | Stan w przygotowanym systemie |
| --- | --- |
| Grafika od 4. generacji (2006) | Mesa zawiera `crocus` i `iris`, a jądro moduły `i915` i `xe`. Obecne są wszystkie pliki firmware wymieniane przez oba moduły. |
| Vulkan | Sterowniki `intel` i `intel_hasvk`. |
| Grafika 3. generacji i starsza, m.in. GMA 900 i 950 | Obraz działa bez przyspieszenia 3D. Mesa z Gentoo nie zawiera tu sterownika `i915`. |
| Wi-Fi i Bluetooth | Firmware jest dostępny poza częścią wczesnych wersji układów `bz`, `gl`, `ma`, `sc` i `dr`, których nie ma w `linux-firmware`. |

Tabela opisuje zawartość systemu. Nie zastępuje próby na konkretnym komputerze.

Stage3 desktop zawiera już Mesę zbudowaną dla `amdgpu`, `intel`, `nouveau`, `radeon` i `radeonsi`. Profil sprzętowy zachowuje te ustawienia, więc Mesa nie wymaga kompilacji. W maszynach VirtualBox i QEMU wybór automatyczny pozostaje bez zmian i używa dotychczasowej konfiguracji referencyjnej.

Profile sprzętowe akceptują licencje tylko dla wskazanych pakietów: `linux-fw-redistributable`, `intel-ucode` i, po wyborze własnościowego sterownika, `NVIDIA-2025`. Plan zawiera ich pełną listę. Reszta systemu pozostaje przy `@FREE`.

Każdy pulpit w profilu sprzętowym zawiera NetworkManager z obsługą Wi-Fi przez `wpa_supplicant` oraz włączoną usługę Bluetooth. Działanie konkretnych kart zależy od sterownika w jądrze i wymaga prób.

Aby sprawdzić komputer bez zmian na dysku, uruchom LiveGUI i z katalogu pakietu wykonaj `./gentoo-installer --probe`. Sekcja **Dobór sterowników** pokaże wykryte karty i wynik obu wyborów.

## Próba bez instalacji

Gotowe Gentoo na pendrivie pozwala sprawdzić grafikę, Wi-Fi, dźwięk i klawisze bez zmian na dyskach komputera. Obraz budujesz w maszynie wirtualnej. [Instrukcja](obraz-na-pendrive.md)

## Instalacja

**Zatwierdzenie planu usuwa całą zawartość wybranego dysku.** Przed próbą wykonaj kopię danych i odłącz dyski, które mają pozostać nienaruszone.

Wymagania:

- procesor x86-64, rozruch UEFI albo BIOS i Secure Boot wyłączony na czas instalacji. [Szyfrowanie, BIOS i Secure Boot](rozruch-i-szyfrowanie.md),
- oficjalne Gentoo LiveGUI amd64 z płyty lub zapisane bezpośrednio na nośniku USB. Ventoy i kopiowanie systemu live do RAM nie są obsługiwane,
- dysk docelowy SATA lub NVMe z sektorem logicznym 512 B i numerem seryjnym albo WWN,
- osobny dysk z systemem plików ext4, co najmniej 40 GiB, na materiały robocze,
- połączenie z internetem.

1. W LiveGUI połącz się z internetem, rozpakuj zweryfikowany pakiet i otwórz terminal w jego katalogu.
2. Jako zwykły użytkownik, bez `sudo`, uruchom:

```sh
./gentoo-installer --live-install
```

3. Wybierz z listy dysk docelowy, a potem dysk roboczy. Program pokazuje model, pojemność i zawartość każdego dysku. Niedostępne są nośnik live i zamontowane dyski. Pendrive może być tylko dyskiem docelowym i wymaga osobnego potwierdzenia. Dysk roboczy zostanie sformatowany dopiero po wpisaniu podanego zdania. Dysk z etykietą `GENTUIX_WORK` jest używany ponownie bez formatowania.
4. Otworzy się kreator. Wybierz sterowniki, pulpit, konto i ten sam dysk docelowy, a następnie **Przygotuj instalację**. Przygotowanie Hyprlanda obejmuje kompilację i może trwać kilka godzin.
5. Przed zatwierdzeniem porównaj identyfikator dysku w planie. Po zakończeniu wyłącz komputer i odłącz nośnik live oraz dysk roboczy.

### Dysk z Windows

Jeżeli dysk docelowy zawiera Windows, program wymaga osobnej zgody na jego usunięcie. Instalator nie potrafi zachować Windows na tym samym dysku. Aby wypróbować Gentoo bez utraty Windows, użyj zewnętrznego dysku SSD na USB jako celu i osobnego dysku roboczego. Zewnętrzny dysk uruchomisz z menu rozruchu komputera. Taką instalację i rozruch sprawdzono w QEMU, ale nie na fizycznym sprzęcie. [Instrukcja krok po kroku](instalacja-na-laptopie.md)

### Ręczne uruchomienie wykonawcy

Zamontuj roboczy ext4 jako `/mnt/gi-work`. Katalog i pakiet muszą należeć do roota i być chronione przed zapisem innych użytkowników. W konsoli administratora uruchom poniższe polecenie, a kreator jako użytkownik LiveGUI przez `./gentoo-installer --wizard`. Dysk z Windows wymaga dodatkowo opcji `--erase-windows`.

```sh
python3 -EsB tools/install-reference.py serve --prepare-console --physical-machine \
  --workspace /mnt/gi-work \
  --target /dev/disk/by-id/IDENTYFIKATOR_DYSKU_DOCELOWEGO \
  --wizard-uid UID_UZYTKOWNIKA_LIVE
```

Wykonawca chroni cały nośnik USB, z którego działa system live, oraz wszystkie zamontowane dyski. W trybie UEFI instaluje GRUB w ścieżce zapasowej `EFI/BOOT/BOOTX64.EFI` i nie zmienia wpisów rozruchowych w firmware. Jeżeli komputer uruchamia inny dysk, wybierz nowy dysk w menu rozruchu.

## Ograniczenia

- Hyprland na prawdziwym sprzęcie używa otwartych sterowników Intel i AMD. Nie obsługuje własnościowego sterownika NVIDIA. Konsola OpenRC nie ma profilu sprzętowego. Wariant bez pulpitu obsługuje sieć przewodową przez DHCP.
- Własnościowy sterownik NVIDIA wymaga pulpitu. Moduł jądra jest budowany podczas przygotowania systemu.
- Sektory logiczne 4096 B i zachowanie istniejących partycji nadal wymagają osobnych prac. [Kryteria 1.0](stabilne-wydanie.md)

## Zakres sprawdzenia

Portage 3.0.77 rozwiązało zależności dla ośmiu profili z wyborem `open` i siedmiu pulpitów z obiema gałęziami NVIDIA na przypiętych drzewach Gentoo `0695056` i, dla Plasmy, `78e149f`. Lista zainstalowanych pakietów odtwarzała stage3 desktop z 22 listopada 2026. Test nie korzystał z serwera pakietów binarnych. Niezależna bramka w C przyjęła plany zbudowane z tych list. Kompilację sterownika NVIDIA sprawdziła osobna próba `dev.34`.

27 grudnia 2026 wykonawca `dev.33` przeszedł próbę na emulowanym komputerze w QEMU. DMI wskazywało laptop, a nie maszynę referencyjną. Użyto UEFI z obecnym i wyłączonym Secure Boot, systemu live z partycji ISO na nośniku USB, dysku docelowego NVMe 16 GiB i osobnego roboczego ext4.

- Bez `--physical-machine` wykonawca odmówił pracy. Z tą opcją rozpoznał komputer i objął ochroną cały nośnik USB oraz dysk roboczy. Próby wskazania ich jako celu zakończyły się odmową, również dla nośnika USB zgłoszonego jako dysk stały z możliwością zapisu.
- Dysk NVMe otrzymał identyfikator `nvme.1b36-…`. Starszy kod porównania z kreatorem wymagał nazwy `wwn-` i odrzucał takie dyski.
- Prawdziwa bramka C przyjęła plan z listą pakietów konsoli i sterowników `open`. Wykonawca ukończył partycjonowanie, formatowanie, rozpakowanie, konfigurację i instalację GRUB.
- Po odłączeniu USB i dysku roboczego komputer uruchomił się z samego NVMe przez `EFI/BOOT/BOOTX64.EFI`. Partycje, konto, nazwa komputera, język i strefa odpowiadały planowi.

System docelowy w próbie `dev.33` pochodził z Ubuntu i używał konfiguracji dracut generowanej dla profilu sprzętowego. Potwierdza to ścieżkę wykonawcy na UEFI, USB i NVMe. Nie potwierdza działania pakietów Gentoo ani sterowników graficznych.

### Gentoo z Xfce i sterownikiem NVIDIA 595

27 grudnia 2026 kod `dev.34` przygotował prawdziwe Gentoo z Xfce 4.20 i profilem `nvidia-595`. Użyto oficjalnego stage3, przypiętego drzewa Portage i bieżącego serwera pakietów binarnych. Portage wykonało 200 transakcji, w tym 175 binarnych i 25 ze źródeł. Przygotowanie na dwóch procesorach trwało 35 minut.

- Moduły `nvidia`, `nvidia-modeset`, `nvidia-drm` i `nvidia-uvm` 595.112.07 skompilowały się dla jądra `6.18.65-gentoo-dist-bin`. Obraz initramfs ich nie zawiera.
- Wykonawca zainstalował ten system na emulowanym laptopie z UEFI i dyskiem NVMe 40 GiB. Bramka C przyjęła plan.
- Po odłączeniu USB i dysku roboczego system dwukrotnie uruchomił się z samego NVMe do LightDM. Logowanie otworzyło polską sesję Xfce. `systemctl is-system-running` zwróciło `running`, a lista usług z błędem była pusta.
- Jądro załadowało kod modułu `nvidia` bez błędów symboli i zgłosiło `No NVIDIA GPU found`. Emulowany komputer nie ma karty NVIDIA.

Przygotowanie działało w kontenerze. Pominięto tam kontrolę maszyny wirtualnej i nośnika live oraz dodano certyfikat serwera proxy. Skrypt próby wywołał funkcje wykonawcy bezpośrednio, bez kreatora i bez ponownej kontroli stage3. Obraz, przyspieszenie 3D, zawieszanie i dźwięk na fizycznej karcie NVIDIA pozostają do sprawdzenia.

### Hyprland z profilem Intel i AMD

29 grudnia 2026 kod `dev.41` przygotował Hyprland 0.57.2 z profilem `open` na maszynie GitHub Actions. Użyto tej samej ścieżki online co w kreatorze, prawdziwej bramki C i wykonawcy. Przygotowanie, instalacja na dysku i rozruch zajęły około 45 minut na czterech procesorach.

- System uruchomił się w QEMU z emulowanego dysku NVMe przez UEFI. [Sonda sesji](../tools/hyprland-live-probe.sh) zaliczyła 13 kontroli, a żadna usługa systemu ani użytkownika nie zgłosiła błędu.
- Sesja pokazała pasek, tapetę i terminal. Hyprland przyjął sześć klawiszy głośności, mikrofonu i jasności.
- QEMU nie ma grafiki Intel, dlatego tylko w tej próbie włączono renderowanie programowe. Pominięto kontrolę nośnika live i sprzętowej tożsamości dysku. Przyspieszenie 3D, klawisze, bateria, Wi-Fi, Bluetooth i wybudzanie wymagają próby na laptopie.

Próbę powtarza [workflow](../.github/workflows/hyprland-hardware.yml) uruchamiany ręcznie albo przez gałąź `qualify/`.

### Profil Intel i gałąź NVIDIA 580

27 grudnia 2026 kod `dev.35` przygotował w tym samym kontenerze jeszcze dwa pełne systemy Gentoo z Xfce.

- Profil `open`, używany dla układów Intel, zainstalowano na emulowanym laptopie z UEFI i NVMe. System uruchomił się z samego dysku do LightDM, a logowanie otworzyło sesję Xfce. `systemctl is-system-running` zwróciło `running`. Jądro załadowało moduły `i915`, `xe`, `iwlwifi`, `btintel` i `snd_sof_pci_intel_mtl`. Emulowany komputer nie ma tych urządzeń, więc próba nie potwierdza obrazu, Wi-Fi ani dźwięku na sprzęcie Intel.
- Profil `nvidia-580` ukończył przygotowanie. Moduły 580.196.07 skompilowały się dla jądra `6.18.65-gentoo-dist-bin`. Tego systemu nie instalowano.

### Wersje Gentoo z grudnia 2026

27 grudnia 2026 kod `dev.36` sprawdzono ze stage3 `20261220T170102Z` i drzewem `f5a036f`.

- Wszystkie 31 kombinacji pulpitu, init i sterowników mają plan pakietów na bieżącym serwerze Gentoo. Dla 14 wariantów GNOME, MATE, Cinnamon, LXQt, i3, Xfce i konsoli pobrano pakiety i potwierdzono identyczny plan offline.
- Xfce z profilem `open` zainstalowano na emulowanym laptopie z NVMe. System z jądrem 6.18.68 uruchomił się z samego dysku, sesja Xfce i PipeWire 1.6.12 działały, a lista usług z błędem była pusta.
- Plasma z profilem `open` przeszła pełne przygotowanie, kontrolę archiwum, bramkę C, instalację i rozruch. Logowanie przez SDDM otworzyło polską sesję Wayland z oknem powitalnym i Konsolą. **Tapeta i panel nie pojawiły się przez kilkanaście minut.** `plasmashell` działał, a KWin wielokrotnie zgłaszał przeciążenie. Emulowany komputer nie ma karty graficznej z obsługą OpenGL i emuluje procesor. W VirtualBox ten sam pulpit działa, co opisuje następny punkt.
- 28 grudnia 2026 Plasmę zainstalowano kreatorem z oficjalnego Minimal `20261220` na pustym dysku 40 GiB w VirtualBox 7.2.22: jeden vCPU i3-1115G4, 4096 MiB RAM, UEFI, VMSVGA bez 3D. Przygotowanie trwało około 1 godziny 50 minut, a zapis na dysk około 7 minut. Po odpięciu obu ISO i dysku roboczego system uruchomił się z samego dysku. **Sesja Plasma (Wayland) pokazała tapetę i panel**, a menu uruchomiło Konsolę. Sieć i urządzenia dźwiękowe PipeWire były dostępne. Listy usług systemu i użytkownika z błędem były puste. Wykonano jeden rozruch. Odtwarzania dźwięku, portali i blokady ekranu nie sprawdzano ponownie.
- Pierwsze zatwierdzenie tej instalacji nie powiodło się, ponieważ wykonawca porzucał plan po 20 minutach. Dysk pozostał nietknięty, a ponowne przygotowanie z gotowych pakietów trwało około dwóch minut. Od `dev.37` plan czeka 12 godzin.
