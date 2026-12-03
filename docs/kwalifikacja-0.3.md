# Kwalifikacja konfiguracji Gentoo Installer 0.3.0

Macierz dotyczy lokalnej wersji testowej amd64. Zachowuje wyniki dla konkretnych obrazów, ustawień i dysków VM. Zmiana obrazu startowego, wariantu GPU, init, układu dysku lub pulpitu tworzy osobny przypadek.

| Pakiet z 3 grudnia 2026 | SHA-256 |
| --- | --- |
| `0.3.0-rc-local` | `242b0ce8fe49ab5c88e7510a006f0b1497829ac597dd0fd653627500c7331c0f` |
| `0.3.0-rc2-local` | `8486249b72605bbc076671d19e7a435c9208975bef37e00111bfd83750313bb2` |

Do prób użyto przypiętych obrazów. Ponownie zweryfikowano podpis Minimal `install-amd64-minimal-20261101T164556Z.iso` i odczytano SHA-256 `8a1ff6aec1355d055fad53d22d93b91138d09874e648811b5aa0e032536028d3`. [Katalog obrazu Gentoo](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261101T164556Z/).

## Przypadki z dowodem działania

| Przypadek | Konkretna konfiguracja | Dowód i granice |
| --- | --- | --- |
| Start kreatora | VirtualBox 7.2.22, UEFI, VMSVGA bez 3D, oficjalny LiveGUI `20260913`, kernel `7.2.5-gentoo-dist`, KDE Plasma i XWayland | `0.3.0-rc2-local` przeszedł zwykły start, import przez AT-SPI i test widżetów przy skali 125%. `0.3.0-wizard-dev` przeszedł także próbę odrzucenia błędnego JSON i eksportu. [Protokół startu](livegui-030.md) |
| Konsola po instalacji, PL | VirtualBox, oficjalne Minimal `20261101`, UEFI bez Secure Boot, glibc, Gentoo `23.0/desktop/systemd`, GPT/ESP/ext4/GRUB, `gentoo-kernel-bin` `6.18.65`, Ethernet z NAT. `pl_PL.UTF-8`, klawiatura `pl`, `Europe/Warsaw` | Po instalacji z konsoli uruchomiono sam 32 GiB VDI dwukrotnie. Działały logowanie, sudo, DHCP, DNS i HTTPS. [Pomiary](reference-030-vm.txt) |
| Konsola po instalacji, EN | Ta sama konfiguracja VirtualBox/UEFI/systemd/ext4. `en_US.UTF-8`, klawiatura `us`, `UTC` | Instalacja `0.3.0-rc-local` na pustym 32 GiB VDI, dwa rozruchy bez ISO, logowanie i sudo, obie partycje zamontowane, DHCP, DNS i HTTPS. Na drugim rozruchu zweryfikowano `multi-user.target` po zastosowaniu opisanej niżej poprawki. |
| Hyprland po instalacji z Minimal, PL | VirtualBox, oficjalne Minimal `20261101`, glibc, systemd, UEFI, GPT/ESP/ext4/GRUB, Hyprland `0.57.2`, SDDM/UWSM, VMSVGA bez 3D, Wayland, `pl_PL.UTF-8`, XKB `pl,us` | Na 40 GiB VDI sprawdzono sesję, portal wyboru pliku i ekranu, polkit, dźwięk cyfrowy, aplikacje i ponowne logowanie. Po wcześniejszej panice PID 1 zaliczono siedem restartów i trzy kolejne pod obciążeniem. Przyczyna pojedynczej paniki pozostaje otwarta. [Sesja i restarty](hyprland-vm.md) |
| Hyprland po instalacji z LiveGUI, EN | VirtualBox, LiveGUI `20260913`, kreator GTK przez XWayland. Ten sam wariant systemd i Hyprlanda. Interfejs PL, system `en_US.UTF-8`, regionalne `pl_PL.UTF-8`, konsola `pl`, XKB `us,pl`, `UTC` | `0.3.0-rc2-local` przeszedł zatwierdzenie w GTK, zapis na pustym VDI, kontrolę dysku sąsiedniego, dwa rozruchy i logowania bez ISO, 13 kontroli sesji oraz graficzne uwierzytelnienie polkit. Skonfigurowane locale działało od pierwszego startu. |
| Start narzędzi na Minimal | VirtualBox, oficjalne Minimal `20261101` i `20261129`, jądra `6.18.57` i `6.18.65`, UEFI i lokalna konsola | `--probe` działa również w `0.3.0-rc-local` na `20261101`. Bezpośrednie GUI jest zablokowane przez brak sesji i urządzeń `/dev/dri` oraz `/dev/fb0`. [Raport Minimal](minimal.md) |

### Konsola EN i poprawka rozruchu

Wersja `0.3.0-rc-local` ukończyła dziewięć etapów i odmontowała dysk. Plan `ac016839b2c3a5ae28415656dcdc753161ce07f3846280fe51e2783a8c1202d5` wskazywał jednorazowy VDI `4bf4f8fe-1ef9-4e61-b655-29fb22d714b3`. Podczas obu rozruchów do VM był podłączony tylko ten dysk. Identyfikatory rozruchów to `29f214f4-1104-4df0-88d3-f3b02fa76350` oraz `f4689597-7fe8-4ab0-98b2-b05906a82fa1`. `LANG` w powłoce i ustawienie systemowe miały wartość `en_US.UTF-8`, a połączenie HTTPS działało po obu logowaniach.

Pierwszy start ujawnił odziedziczone `graphical.target` ze stage3. Wykonawca `0.3.0-rc2-local` ustawia `multi-user.target` dla profilu bez pulpitu. Tę operację sprawdzono na już zainstalowanym VDI i potwierdzono poprawny cel systemd po restarcie. Pakiet `0.3.0-rc2-local` przeszedł też 38 testów C i Python, w tym sprawdzenie wywołania `systemctl --root=/ set-default multi-user.target`. Zapis planu, instalacji, ustawień i prób rozruchu jest w `build/release-030-evidence/`.

### Hyprland EN od zatwierdzenia w GTK do logowania

Wersja `0.3.0-rc2-local` uruchomiła się w sesji KDE Plasma na oficjalnym LiveGUI. Zwykły użytkownik miał UID 1000, zerowe capabilities, `NoNewPrivs=1` i seccomp. Test widżetów na XWayland sprawdził fokus, przewijanie, zachowanie wyboru z zamkniętej listy i zachowanie ustawienia eksperckiego po zmianie widoku. Właściwy kreator wczytał szkic przez AT-SPI i przyjął zgodę po wyborze docelowego VDI.

Plan `fb1eb10e7d53de28cb9d9ff54397168d3a0009d64d0553a8324c185a74044d2d` zawierał 762 pakiety i wskazywał pusty 40 GiB VDI `e63f1685-65e4-4fe4-b369-3c5aaad096bb`. Wykonawca ukończył dziewięć etapów i odmontował system. Pełny SHA-256 niezależnego kontrolnego VDI 256 MiB pozostał `a6d72ac7690f53be6ae46ba88506bd97302a093f7108472bd9efc3cefda06484`.

Po odłączeniu wszystkich ISO i pozostałych dysków Gentoo uruchomił się z ext4, a SDDM zalogował `wizardqa` do Hyprlanda 0.57.2 przez UWSM. Sonda wykonana w Foot zaliczyła 13 kontroli, między innymi wyjście i wejście, usługi sesji, urządzenia PipeWire, HTTPS, interfejsy FileChooser i ScreenCast, Noto Sans oraz schowek. `LANG=en_US.UTF-8`, `LC_TIME=pl_PL.UTF-8` i `UTC` działały od pierwszego startu. Skrót Super+F1 otworzył angielską pomoc. Sprawdzono ręczną blokadę i odblokowanie hasłem.

Miękki restart z tego samego VDI zmienił identyfikator rozruchu z `c39ce163-8426-4296-a0ff-99592315e19e` na `a4c67ac2-cb42-42ad-9fdf-f520068d7e4e`. SDDM ponownie uruchomił aktywną sesję Wayland. Kompozytor zgłosił `Virtual-1`, a HTTPS zwróciło 200. W dialogu GTK uwierzytelniono `pkexec --disable-internal-agent /usr/bin/id -u`. Polecenie zwróciło UID 0 i kod 0. Zrzuty, dziennik instalacji i wynik sondy zapisano w `build/release-030-evidence/`. Odbiór klatek ekranu, wybór pliku i odtworzenie oraz rejestrację tonu udokumentowano w wariancie PL dla tego samego profilu GPU i sesji. [Testy funkcjonalne wariantu PL](hyprland-vm.md#odbiór-po-instalacji).

## Zakres poza sprawdzonymi przypadkami

| Przypadek | Status i brakujący dowód |
| --- | --- |
| Minimal `20261101` w QEMU, system bez pulpitu | Eksperymentalny. W bieżącym laboratorium brakuje `qemu-system-x86_64`. Potrzebny pełny test OVMF, topologii, zapisu i rozruchu ze wskazanego dysku. Sprawdzoną alternatywą jest VirtualBox. |
| LiveGUI i Hyprland w QEMU z virtio-gpu/virgl | Zaplanowany. Wymaga rozwiązania pakietów z `VIDEO_CARDS=virgl`, adaptera, testów KMS/EGL i sesji. |
| Oficjalny Minimal z drugim jądrem i runtime | Eksperymentalny. Kwalifikacja 0.3.0 potwierdziła przejście do drugiego kernela, konsolę, urządzenia i DHCP. [Późniejsze próby](minimal.md#start-graficzny-031-dev1-z-przypiętego-minimal). |
| VirtualBox VMSVGA z 3D | Eksperymentalny. Zaobserwowano zatrzymanie obrazu i awarię agenta polkit. Wariant programowy bez 3D ma odrębne wyniki. [Raport GPU](hyprland-vm.md#wykonanie-instalacji) |
| Inne pulpity, OpenRC, BIOS, Secure Boot, instalacja wyłącznie z binarek, inne układy dysku i sprzęt fizyczny | Zaplanowane oddzielnie. Wymagania i kryteria odbioru pozostają w [katalogu funkcji](katalog.md). |

Wszystkie powyższe wyniki dotyczą VM. Testy z wirtualnym audio i Ethernetem nie kwalifikują fizycznego mikrofonu, Wi-Fi ani urządzeń wejściowych i GPU innych niż wskazane w protokole.
