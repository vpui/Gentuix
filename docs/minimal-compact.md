# Małe środowisko graficzne z oficjalnego Gentoo Minimal

Publiczny pakiet `minimal-x86_64` zawiera ten sam kreator GTK co pakiet LiveGUI, fonty i recepturę pobrania składników Gentoo. Bootstrap weryfikuje podpis i sumę paczki przed uruchomieniem receptury. Receptura wskazuje dokładny obraz LiveGUI i sumy SHA-256 zakresów, które tworzą jądro, initramfs, Xorg i jego zależności. Gość pobiera wyłącznie wymagane zakresy i weryfikuje je przed złożeniem środowiska w pamięci.

Po zmianie jądra dracut ponownie montuje oryginalne ISO Minimal i jego nakładkę w pamięci. Usługa OpenRC uruchamia kreator automatycznie. [Mechanizm hooków dracut](https://dracut-ng.github.io/dracut/man/dracut.modules.7.html#_boot_process_stages)

## Uruchomienie w VirtualBox

Przygotuj bezdyskową VM amd64 z UEFI, VMSVGA bez 3D, tabletem USB, 3072 MiB RAM i NAT. Ścieżka przyjmuje oficjalne Minimal `20261101T164556Z` z jądrem `6.18.57`, `20261129T170102Z` z jądrem `6.18.65` oraz `20261220T170102Z` z jądrem `6.18.68`. Dla obrazów `20261129` i `20261220` użyj jednego vCPU. Wymagany jest zastany stan Secure Boot 0. [Minimal 20261101](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261101T164556Z/) · [Minimal 20261129](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261129T170102Z/) · [Minimal 20261220](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261220T170102Z/)

Na lokalnej konsoli administratora użyj zweryfikowanego [bootstrapu wydania](bootstrap.md). Publiczna ścieżka wymaga dostępu do GitHuba i do przynajmniej jednego lustra Gentoo z przypiętym obrazem. Pozostaw w napędzie tylko oficjalne Minimal. Bootstrap pokazuje rozmiar danych Gentoo przed pobraniem i odmawia uruchomienia przy niezgodnym obrazie lub uszkodzonym zakresie.

Lustra Gentoo usuwają starsze obrazy po około sześciu tygodniach. Od `0.3.2-dev.32` można wtedy podłączyć oryginalne ISO LiveGUI wskazane w recepturze do drugiego napędu optycznego VM. Oficjalne Minimal pozostaje w pierwszym. Program rozpoznaje obraz po dokładnym rozmiarze i sprawdza SHA-256 każdego odczytanego zakresu. Fragmentów nie pobiera wtedy z sieci. 27 grudnia 2026 sprawdzono go w QEMU z identyfikacją VirtualBox i bez sieci: oficjalne Minimal `20261220` odczytało składniki z LiveGUI w drugim napędzie, złożyło środowisko i przeszło na jądro `7.3.10-gentoo-dist`. System wystartował, a Xorg nie, ponieważ `vmwgfx` nie obsługuje karty VMware emulowanej przez QEMU. 28 grudnia 2026 na VirtualBox 7.2.22 z VMSVGA bez 3D to samo Minimal złożyło środowisko z sieci, przeszło na nowe jądro i otworzyło polski kreator.

Można też pobrać i zweryfikować paczkę wcześniej. Z jej katalogu uruchom:

```sh
./gentoo-installer --minimal-gui
```

Polecenie kończy bieżącą sesję Minimal i przełącza jądro. Tryb `./gentoo-installer --minimal-gui-check` weryfikuje przydatność VM i sumy plików bez przełączania jądra. Kreator otwiera się na VT8. Drugie jądro używa `maxcpus=1` w tym wariancie, ponieważ próba z dwoma aktywnymi vCPU zatrzymała się podczas inicjalizacji SMP w VirtualBox na hoście z Hyper-V. Parametr dotyczy fazy startowej instalatora. Lokalna konsola działa pod Ctrl+Alt+F1, a komunikaty startowe są w `/run/gentoo-compact.log`. W tym wariancie VM ma wyłącznie napędy optyczne. Kwalifikacja instalacji z zapisem na dysk odbywa się w odrębnym scenariuszu.

Historyczną próbę z pełnym LiveGUI można uruchomić przez `--minimal-gui-optical`. [Poprzednia procedura](minimal.md)

## Budowa receptury do publikacji

Pełne ISO LiveGUI jest wejściem na komputerze wydawcy. Zweryfikowany obraz i jego podpis są dostępne w archiwum Gentoo z konkretnej daty. PyCdlib 1.22.0 i PySquashfsImage 0.9.0 są zależnościami narzędzi wydawcy.

```sh
make bundle
python3 tools/extract-minimal-source.py "$LIVEGUI_ISO" "$WORK/iso" --signature "$LIVEGUI_SIGNATURE"
unsquashfs -processors 2 -no-xattrs -d "$WORK/source" "$WORK/iso/image.squashfs" \
    bin lib lib64 usr/bin usr/lib/modules usr/lib/gcc 'usr/lib64/*.so*' usr/lib64/xorg/modules \
    usr/share/X11 usr/share/xkeyboard-config-2 usr/share/libinput usr/share/mime \
    usr/share/i18n/locales usr/share/i18n/charmaps/UTF-8.gz etc/ssl/certs/ca-certificates.crt \
    etc/ld.so.conf 'etc/ld.so.conf.d/*'
bash tools/build-minimal-runtime.sh "$WORK/iso" "$WORK/source" build/minimal-recipe "$LIVEGUI_ISO"
make minimal-bundle source-bundle MINIMAL_RUNTIME=build/minimal-recipe
```

Ekstrakcję i indeksowanie wykonaj na systemie plików Linuksa z konta administratora, żeby zachować identyfikatory i tryby plików. `--signature` wskazuje oryginalny podpis Gentoo dla wybranego ISO. Receptura przyjmuje drzewo z jednym jądrem. Ustaw `WORK` na prywatny katalog roboczy. Od `0.3.2-dev.36` receptura wskazuje LiveGUI `20261220T170102Z`, a jego podpis jest w `data/bootstrap/livegui-20261220.iso.asc`. [Źródło i podpis LiveGUI 20261220](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261220T170102Z/)

## Pełny pakiet do kwalifikacji lokalnej

Potrzebne są standardowe zależności budowania kreatora dla amd64, Python z PyCdlib, GnuPG, `unsquashfs`, pax-utils, kmod i glibc z `localedef`. Budowa runtime używa narzędzia GNU cpio z przypiętego obrazu, bibliotek glibc 2.43 i katalogu `C.UTF-8` dla tej wersji.

```sh
make bundle
work=$(mktemp -d)
python3 tools/extract-minimal-source.py /ścieżka/do/livegui-amd64-20260913T163055Z.iso "$work/iso"
unsquashfs -processors 2 -no-xattrs -d "$work/source" "$work/iso/image.squashfs" \
    bin lib lib64 usr/bin usr/lib/modules/7.2.5-gentoo-dist \
    usr/lib/gcc/x86_64-pc-linux-gnu/15 'usr/lib64/*.so*' usr/lib64/xorg/modules \
    usr/share/X11 usr/share/xkeyboard-config-2 usr/share/libinput usr/share/mime \
    etc/ssl/certs/ca-certificates.crt
bash tools/build-minimal-runtime.sh "$work/iso" "$work/source" build/minimal-runtime
make minimal-bundle source-bundle
```

Wykonaj ekstrakcję i złożenie pakietu na systemie plików Linuksa z konta administratora, żeby zachować identyfikatory i tryby plików. Skrypt ekstrakcji sprawdza podpis całego przypiętego ISO certyfikatem Gentoo Release Engineering w `data/bootstrap/gentoo-weekly.gpg`. Archiwa projektu podpisuje się oddzielnie. Publiczna dystrybucja wariantu zawierającego binaria Gentoo wymaga ustalenia źródeł odpowiadających tym binariom i zachowania licencji składników. [Źródło i podpis LiveGUI](https://distfiles.gentoo.org/releases/amd64/autobuilds/20260913T163055Z/)
