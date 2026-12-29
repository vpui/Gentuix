# Gentoo z Hyprlandem na pendrivie

Instrukcja prowadzi do pendrive'a, z którego uruchomisz gotowe Gentoo na komputerze z grafiką Intel albo AMD. System powstaje w VirtualBoxie na pustym dysku wirtualnym, a potem kopiujesz ten dysk na pendrive. Dysk wewnętrzny komputera pozostaje nietknięty, więc to najprostszy sposób na sprawdzenie sprzętu przed instalacją.

**Stan na 29 grudnia 2026:** obraz z Hyprlandem zbudowano w VirtualBoxie w nieco ponad 2 godziny na dwóch rdzeniach i 4,5 GB pamięci. System wystartował z tego dysku, a systemd nie zgłosił błędów usług. Obraz z Xfce uruchomiono w QEMU z emulowanego pendrive'a. Tego samego dnia obraz z Hyprlandem uruchomiono z pendrive'a na laptopie z Intel Core i3-1115G4. Sesja działała na sterowniku `i915` z akceleracją, a systemd nie zgłosił błędów usług. Działały też Wi-Fi, głośniki i mikrofon, klawisze głośności i jasności, touchpad, wskaźnik baterii, wyszukiwanie urządzeń Bluetooth, okno autoryzacji oraz wybudzenie po otwarciu klapy. Zegar był przesunięty o godzinę, co poprawia `dev.43`. Po restarcie system zachował godzinę i sam połączył się z Wi-Fi, a systemd znów nie zgłosił błędów. Próba nie objęła instalacji na dysku laptopa.

## Co przygotować

| Rzecz | Wymaganie |
| --- | --- |
| Pendrive | co najmniej 32 GB, najlepiej USB 3. **Cała jego zawartość zostanie usunięta** |
| Miejsce na dysku | około 80 GB na czas budowy |
| Pamięć | co najmniej 4 GB dla maszyny wirtualnej |
| Czas | Hyprland kilka godzin, Xfce zwykle poniżej godziny |

## Budowa

1. W VirtualBoxie utwórz maszynę Gentoo 64-bit z włączonym UEFI i wyłączonym Secure Boot. Dodaj dwa nowe dyski: docelowy 24 GiB i roboczy 48 GiB.
2. Uruchom ją z oficjalnego Gentoo Minimal albo LiveGUI. Rozpakuj pakiet Gentuix do katalogu `/root/gentuix`, który należy do roota.
3. Sprawdź nazwy dysków poleceniem `ls -l /dev/disk/by-id`. Sformatuj i zamontuj dysk roboczy:

```sh
mkfs.ext4 -L GENTUIX_WORK /dev/disk/by-id/DYSK_ROBOCZY
mkdir -p /mnt/gi-work
mount -o rw,nosuid,nodev /dev/disk/by-id/DYSK_ROBOCZY /mnt/gi-work
chmod 700 /mnt/gi-work
```

4. Zbuduj system. Program zapyta o hasło konta, a dalej pracuje sam:

```sh
cd /root/gentuix
python3 -EsB tools/build-image.py --workspace /mnt/gi-work \
  --target /dev/disk/by-id/DYSK_DOCELOWY --account gentoo
```

Program działa tylko w maszynie wirtualnej i przyjmuje wyłącznie pusty dysk docelowy. Opcja `--desktop` wybiera inny pulpit, na przykład `--desktop xfce`. Po przerwaniu już przygotowany system zostaje na dysku roboczym i nie jest budowany ponownie.

5. Wyłącz maszynę poleceniem `poweroff`.

## Nagranie

1. W Windows zamień dysk docelowy na plik obrazu. Podaj własne ścieżki:

```bat
"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" clonemedium disk docelowy.vdi gentuix.img --format RAW
```

2. W programie Rufus wybierz pendrive i plik `gentuix.img`, a potem kliknij **Start**. Sprawdź nazwę i pojemność pendrive'a, zanim się zgodzisz: ten krok bezpowrotnie usuwa jego zawartość.
3. Windows może później zaproponować sformatowanie pendrive'a. Odmów.

## Uruchomienie

1. Zapisz klucz odzyskiwania BitLocker z `account.microsoft.com/devices/recoverykey`. Zmiana Secure Boot może sprawić, że Windows o niego zapyta.
2. Wyłącz Secure Boot w ustawieniach UEFI i wybierz pendrive w menu rozruchu.
3. Zaloguj się na konto podane przy budowie. Listę rzeczy do sprawdzenia zawiera [instrukcja dla laptopa](instalacja-na-laptopie.md#co-sprawdzić-po-zalogowaniu).

Po próbie wyłącz komputer, wyjmij pendrive i włącz ponownie Secure Boot.

### Zegar przesunięty o godzinę lub dwie

Windows zapisuje w zegarze komputera czas lokalny, a Gentoo odczytuje go jako UTC. Jeżeli na tym komputerze zostaje Windows, wpisz w terminalu Gentoo:

```sh
timedatectl set-local-rtc 1 --adjust-system-clock
```

Bez tego Gentoo poprawi godzinę po połączeniu z internetem, ale przestawi zegar komputera na UTC i zły czas pokaże Windows.

## Ograniczenia

- W maszynie wirtualnej działa ekran logowania, ale Hyprland z tego obrazu kończy pracę zaraz po zalogowaniu, bo nie znajduje karty Intel ani AMD. W próbie uruchomił się po ustawieniu renderera programowego.
- Obraz ma sterowniki otwarte. Karty NVIDIA z własnościowym sterownikiem nie są obsługiwane.
- System zajmuje 24 GiB, a reszta pendrive'a pozostaje niewykorzystana.
- Pendrive jest wolniejszy od dysku SSD, więc pierwsze uruchomienie programów trwa dłużej.
- Obraz zawiera skrót hasła konta i identyfikatory systemu. Nie udostępniaj go innym osobom.
