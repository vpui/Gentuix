# BIOS, szyfrowanie dysku i Secure Boot

**Status: eksperymentalne.** Od `0.3.2-dev.38` kreator ma na ekranie **Dysk i rozruch** trzy ustawienia: szyfrowanie dysku, tryb rozruchu i Secure Boot. Sprawdzono je na emulowanym komputerze w QEMU. Fizycznego komputera jeszcze nie sprawdzono. [Wyniki prób](#wyniki-prób)

| Ustawienie | Wymagania | Czego dotyczy |
| --- | --- | --- |
| Szyfrowanie LUKS2 | Gentoo LiveGUI. W VirtualBox i QEMU także profil z pulpitem | Partycja systemowa |
| BIOS | Nośnik live uruchomiony w trybie BIOS | GPT z partycją rozruchową BIOS i GRUB |
| Secure Boot | UEFI, `--physical-machine` i otwarte sterowniki | `shim`, GRUB i jądro |

Tryb rozruchu nowego systemu musi być taki sam jak tryb uruchomionego nośnika live. Kreator ustawia go sam, a wykonawca i bramka C odmawiają przy niezgodności.

## Szyfrowanie

Zaszyfrowana jest cała partycja systemowa razem z katalogami domowymi. Partycja `/boot` o rozmiarze 1 GiB i partycja EFI pozostają jawne, ponieważ GRUB musi z nich odczytać jądro.

**Bez hasła dysku nie da się odzyskać danych.** Instalator nie tworzy klucza odzyskiwania. Zapisz hasło w bezpiecznym miejscu.

- Hasło dysku ma co najmniej 12 znaków i jest niezależne od hasła konta. Kreator przyjmuje litery bez znaków diakrytycznych, cyfry, spacje i zwykłe symbole, ponieważ innych znaków może nie dać się wpisać podczas rozruchu.
- Monit używa wybranej klawiatury konsoli.
- Binarny systemd z Gentoo nie obsługuje `cryptsetup`. Dysk odblokowują więc skrypty dracut w initramfs bez systemd. Zainstalowany system nadal używa systemd. Ustawienie jest w `/etc/dracut.conf.d/91-gentuix-encryption.conf` i obowiązuje także po aktualizacji jądra.
- Kompaktowe środowisko graficzne na Minimal nie ma modułu `dm-crypt`. Wykonawca sprawdza to przed przygotowaniem i odmawia, zanim zapisze coś na dysku.

Hasło można zmienić w zainstalowanym systemie poleceniem `cryptsetup luksChangeKey` dla partycji `crypto_LUKS`.

## Secure Boot

1. Wyłącz Secure Boot w ustawieniach firmware i uruchom LiveGUI w trybie UEFI. Wykonawca odmawia pracy przy włączonym Secure Boot.
2. W kreatorze wybierz **Podpisany rozruch przez shim** i ukończ instalację.
3. Wyłącz komputer, odłącz nośniki instalacyjne i włącz Secure Boot.
4. Przy pierwszym uruchomieniu pojawi się `Verification failed: Security Violation`. Jest to spodziewane, ponieważ firmware nie zna jeszcze klucza tego komputera. Potwierdź **OK** i w ciągu 10 sekund naciśnij dowolny klawisz.
5. Wybierz kolejno **Enroll key from disk**, `GENTOOEFI`, `gentuix-key.cer`, **Continue**, **Yes** i **Reboot**.

Klucz powstaje na instalowanym komputerze i nie opuszcza go. Jest w `/etc/portage/secureboot.pem` i może go odczytać tylko administrator. Bez szyfrowania dysku klucz może skopiować każdy, kto ma fizyczny dostęp do dysku. Dlatego Secure Boot najlepiej łączyć z szyfrowaniem.

`shim` pochodzi z Fedory i ma podpisy Microsoft z 2011 i 2023 roku. Instalator używa wersji `16.1_p7`. Gentoo zamaskowało `16.1_p8`, ponieważ dostawca ją wycofał.

Granice ochrony:

- Initramfs i konfiguracja GRUB na partycji `/boot` nie są podpisane. Secure Boot nie wykrywa ich podmiany.
- Jądro Gentoo nie włącza trybu lockdown tylko z powodu aktywnego Secure Boot.
- Własnościowy sterownik NVIDIA nie jest obsługiwany z Secure Boot, bo jego moduły nie są podpisane.

### Aktualizacje

Pliki ustawień Portage włączają `USE=secureboot` dla jądra, GRUB i `shim`. Ebuildy Gentoo podpisują wtedy nowe wersje kluczem komputera. Po aktualizacji jądra wykonaj `grub-mkconfig -o /boot/grub/grub.cfg`. Po aktualizacji GRUB skopiuj podpisany `/usr/lib/grub/grub-x86_64.efi` jako `/efi/EFI/BOOT/grubx64.efi`.

29 grudnia 2026 sprawdzono w QEMU ponowną instalację tego samego jądra przez `emerge --config` i menu utworzone przez `grub-mkconfig`. Podpis pozostał ważny, a system uruchomił się z aktywnym Secure Boot. Dysk nie był w tej próbie szyfrowany. Aktualizacji do nowszej wersji jądra, aktualizacji GRUB i aktualizacji zaszyfrowanego systemu jeszcze nie sprawdzono.

`dev.38` nie podpisywał pliku `/boot/kernel-*`. Jeśli zainstalowano nim system z Secure Boot, przed `grub-mkconfig` podpisz ten plik poleceniem `sbsign` albo użyj wpisu z `vmlinuz`.

## Wyniki prób

28 grudnia 2026 przygotowano prawdziwe Gentoo z Xfce i profilem `open`: 744 pakiety, w tym 19 zbudowanych ze źródeł. Ten sam system zainstalowano trzy razy na emulowanym laptopie z dyskiem NVMe 24 GiB. Zapis na dysk, szyfrowanie, budowę initramfs, GRUB i podpisy wykonał kod wykonawcy, a plan przyjęła bramka C.

| Próba | Wynik po odłączeniu nośników |
| --- | --- |
| UEFI, LUKS2, Secure Boot z kluczami Microsoft | Przed dodaniem klucza `shim` odrzucił GRUB. Po dodaniu klucza w MokManager system uruchomił się z aktywnym Secure Boot, zapytał o hasło i zamontował zaszyfrowaną partycję. LightDM działał. |
| BIOS, LUKS2 | GRUB z partycji rozruchowej BIOS uruchomił jądro, a hasło odblokowało dysk. LightDM działał. |
| UEFI bez szyfrowania i Secure Boot | Rozruch bez zmian względem poprzednich wersji. LightDM działał. |

W każdej próbie lista usług z błędem była pusta. Każdy wariant uruchomiono raz.

Ograniczenia prób: przygotowanie działało w kontenerze, a skrypt wywołał funkcje wykonawcy bez kreatora. System live pochodził z Ubuntu, więc szyfrowania z prawdziwego LiveGUI nie sprawdzono. Nie sprawdzono też niemieckiej klawiatury przy haśle, sesji po zalogowaniu i fizycznego sprzętu.
