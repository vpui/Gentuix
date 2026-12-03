# Małe środowisko graficzne z oficjalnego Gentoo Minimal

Pakiet `gentoo-installer-0.3.2-dev.1-minimal-x86_64.tar.gz` zawiera jądro Gentoo z DRM, dopisek do initramfs, Xorg, potrzebne biblioteki i ten sam kreator GTK co zwykły pakiet. Po zmianie jądra dracut ponownie montuje oryginalne ISO Minimal i jego nakładkę w pamięci. Usługa OpenRC uruchamia kreator automatycznie. Pełny obraz LiveGUI jest źródłem składników podczas budowy paczki. [Mechanizm hooków dracut](https://dracut-ng.github.io/dracut/man/dracut.modules.7.html#_boot_process_stages)

## Uruchomienie w VirtualBox

Przygotuj bezdyskową VM amd64 z UEFI, VMSVGA bez 3D, tabletem USB, dwiema jednostkami vCPU i 3072 MiB RAM. Ścieżka przyjmuje oficjalne Minimal `20261101T164556Z` z jądrem `6.18.57` oraz `20261129T170102Z` z jądrem `6.18.65`. Wymaga zastanego stanu Secure Boot 0. Ustaw NAT i uruchom ISO Minimal. [Minimal 20261101](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261101T164556Z/) · [Minimal 20261129](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261129T170102Z/)

Przenieś zweryfikowaną paczkę na nośniku danych albo z zaufanego serwera. W VM do przekazania plików można użyć małej płyty `INSTALLER` wygenerowanej przez `tools/make-test-disc.py`. Zaufany klucz i jego odcisk powinny być dostępne niezależnie od płyty. Sprawdź podpis i rozpakuj pakiet do prywatnego katalogu administratora zgodnie z [instrukcją](../README.pl.md). W katalogu zweryfikowanej paczki jako root wpisz jedno polecenie.

```sh
./gentoo-installer --minimal-gui
```

Polecenie kończy bieżącą sesję Minimal i przełącza jądro. Tryb `./gentoo-installer --minimal-gui-check` weryfikuje przydatność VM i sumy plików bez przełączania jądra. Kreator otwiera się na VT8. Drugie jądro używa `maxcpus=1` w tym wariancie, ponieważ próba z dwoma aktywnymi vCPU zatrzymała się podczas inicjalizacji SMP w VirtualBox na hoście z Hyper-V. Parametr dotyczy fazy startowej instalatora. Lokalna konsola działa pod Ctrl+Alt+F1, a komunikaty startowe są w `/run/gentoo-compact.log`. W tym wariancie VM ma wyłącznie napędy optyczne. Kwalifikacja instalacji z zapisem na dysk odbywa się w odrębnym scenariuszu.

Historyczną próbę z pełnym LiveGUI można uruchomić przez `--minimal-gui-optical`. [Poprzednia procedura](minimal.md)

## Budowa lokalna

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
