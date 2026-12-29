# Próba na laptopie z grafiką Intel

Instrukcja prowadzi przez instalację na **zewnętrznym dysku USB** albo dużym pendrivie. Windows na dysku wewnętrznym zostaje nietknięty. Instalator nie potrafi zachować Windows, jeżeli jako cel wybierzesz ten sam dysk.

Jeżeli masz tylko jeden pendrive, zacznij od [gotowego systemu na pendrivie](obraz-na-pendrive.md). Nie wymaga on dodatkowych dysków.

**Stan:** instalację Gentoo z Xfce na dysku USB i rozruch z samego tego dysku sprawdzono w QEMU 29 grudnia 2026. Na fizycznym laptopie uruchomiono dotąd tylko gotowy system z pendrive'a, bez instalacji.

## Co przygotować

| Rzecz | Wymaganie |
| --- | --- |
| Pendrive na LiveGUI | co najmniej 8 GB. Jego zawartość zostanie usunięta |
| Dysk docelowy | zewnętrzny SSD lub HDD na USB, co najmniej 64 GB, albo osobny pendrive tej wielkości. Jego zawartość zostanie usunięta. Wybór pendrive'a trzeba potwierdzić wpisaniem `WYMAZ` i nazwy urządzenia |
| Dysk roboczy | drugi zewnętrzny dysk, co najmniej 64 GB, nie pendrive. Jego zawartość zostanie usunięta |
| Internet | kabel albo Wi-Fi w LiveGUI |
| Czas | Xfce zwykle poniżej godziny, Hyprland kilka godzin. Laptop podłączony do zasilania |

## Przed próbą

1. Skopiuj ważne pliki poza laptop.
2. Zapisz klucz odzyskiwania BitLocker. Zmiana Secure Boot może sprawić, że Windows o niego zapyta. Klucz znajdziesz na `account.microsoft.com/devices/recoverykey`. Stan szyfrowania pokazuje `manage-bde -status` w konsoli administratora.
3. Nagraj oficjalny obraz LiveGUI programem Rufus. Na pytanie o tryb zapisu wybierz **obraz DD**. Ventoy nie jest obsługiwany.
4. Skopiuj `gentoo-installer-WERSJA-linux-x86_64.tar.gz` na inny pendrive albo pobierz go później w LiveGUI.
5. W ustawieniach UEFI wyłącz Secure Boot. Niczego więcej tam nie zmieniaj.

## Instalacja

1. Uruchom laptop z pendrive'a LiveGUI i połącz się z internetem.
2. Rozpakuj pakiet, otwórz terminal w jego katalogu i sprawdź komputer. To polecenie niczego nie zapisuje:

```sh
./gentoo-installer --probe
```

3. Podłącz dysk docelowy i roboczy, a potem uruchom bez `sudo`:

```sh
./gentoo-installer --live-install
```

4. Jako cel wybierz zewnętrzny dysk. Porównaj model i pojemność. **Jeżeli przy wybranym dysku widzisz `ZAWIERA WINDOWS`, to zły dysk: naciśnij Enter, aby przerwać.**
5. W kreatorze wybierz pulpit, konto i ten sam dysk. Przy pierwszej próbie zalecany jest Xfce, bo przygotowuje się najszybciej.
6. Po komunikacie o zakończeniu wyłącz laptop, odłącz pendrive i dysk roboczy, a z menu rozruchu uruchom dysk docelowy.

## Co sprawdzić po zalogowaniu

- obraz i płynność. `ls /dev/dri` powinno pokazać `renderD128`, a `lsmod | grep -E 'i915|xe'` sterownik Intel,
- Wi-Fi, Bluetooth, głośniki, mikrofon i słuchawki,
- klawisze głośności i jasności, touchpad, zamknięcie klapy i wybudzenie,
- godzina. Jeżeli jest przesunięta, a na komputerze zostaje Windows, [ustaw czas lokalny](obraz-na-pendrive.md#zegar-przesunięty-o-godzinę-lub-dwie),
- `systemctl --failed` i `systemctl --user --failed` bez wpisów.

Aby wrócić do Windows, wyłącz laptop, odłącz dysk z Gentoo i włącz ponownie Secure Boot.
