# Hyprland jako priorytetowy profil docelowy

> Od `0.3.2-dev.36` instalator używa stage3 `20261220T170102Z` i drzewa Gentoo `f5a036f`. Na tych przypięciach `dev.40` przygotował i zainstalował Hyprland 29 grudnia 2026. [Wynik](hyprland-vm.md#powtórzenie-na-grudniowym-drzewie). Od `dev.41` kreator sam przygotowuje Hyprland online i ma dla niego profil grafiki Intel i AMD. [Wynik próby](sprzet.md#hyprland-z-profilem-intel-i-amd) Szczegółowe wyniki niżej dotyczą wcześniejszych przypięć.

**Status · rozruch i logowanie potwierdzone dla wariantu VirtualBox.** Lokalny `0.3.2-dev.3` zainstalował Hyprland 0.57.2 z oficjalnego Minimal, a po odłączeniu ISO zalogował użytkownika przez SDDM i UWSM przy pierwszym rozruchu i po restarcie. Próba używała przygotowanego zestawu pakietów, systemd, UEFI, ext4 i VMSVGA bez 3D. Poniżej znajduje się konfiguracja referencyjna oraz opcje, które nadal wymagają osobnej kwalifikacji. [Próba kreatora](kreator-instalacja.md#stan-kwalifikacji) · [Testy sesji i informacje o VM](hyprland-vm.md)

## Źródła i blokada dystrybucji

Oficjalne drzewo Gentoo usunęło `gui-wm/hyprland` 27 marca 2026. Dokumentacja Hyprlanda kieruje użytkowników Gentoo do `hyproverlay`, które rejestr Gentoo oznacza jako nieoficjalne. W oficjalnym drzewie `06950562eaa70c506f4058308c71f2f24010aba4` z 27 listopada pakiet nie występuje. Odczytałem ebuildy z osobnego checkoutu overlay bez dodawania go do konfiguracji Portage. [Usunięcie z Gentoo](https://github.com/gentoo-mirror/gentoo/commit/d42889865bddc9e7f754569722371b0627f260ed), [rejestr Gentoo](https://repos.gentoo.org/#hyproverlay), [instrukcja dla Gentoo](https://wiki.hypr.land/0.57.0/getting-started/installation/).

| Materiał | Przypięty kandydat | Stan |
| --- | --- | --- |
| Stage3 | `20261122T164601Z/stage3-amd64-desktop-systemd-20261122T164601Z.tar.xz`, 905 503 944 bajtów według indeksu | Zweryfikowano podpis indeksu i pliku DIGESTS. Pobrano archiwum i potwierdzono SHA-512 względem podpisanego DIGESTS. |
| Repo Gentoo | `06950562eaa70c506f4058308c71f2f24010aba4` | Podpis commitu zweryfikowano lokalnym, wcześniej zaufanym keyringiem Portage. |
| Repo `hyproverlay` | `https://codeberg.org/hyproverlay/hyproverlay.git`, `36437e0f1cca16bddf46b31d2487270ea30a3fff` | Sprawdzono checkout tej rewizji. Commit jest niepodpisany, a `metadata/layout.conf` deklaruje `sign-commits = false` i `sign-manifests = false`. |
| Kompozytor i dodatki | `=gui-wm/hyprland-0.57.2::hyproverlay`, `=gui-libs/xdg-desktop-portal-hyprland-1.5.0::hyproverlay`, `=gui-apps/hyprlock-0.9.7::hyproverlay`, `=gui-apps/hypridle-0.1.8::hyproverlay`, `=sys-auth/hyprpolkitagent-0.2.0::hyproverlay` | Ebuildy istnieją na wskazanej rewizji i wymagają kwalifikacji polityki `~amd64`. |
| Zarządzanie sesją | `=gui-apps/uwsm-0.27.1::gentoo`, `gui-apps/sddm::gentoo` | UWSM 0.27.1 ma `~amd64`. Istnieje też `gui-libs/greetd::gentoo` jako kandydat do osobnego adaptera. |

Rewizja Git ustala zawartość, a kwalifikacja pochodzenia wymaga dodatkowego dowodu. Wydanie instalatora powinno zawierać podpisany lock materiałów po przeglądzie użytych ebuildów, eclass, patchy i zależności. Zapisuje także zweryfikowane podpisy upstream, skróty konkretnych pobrań, zakres `~amd64` oraz zaakceptowane licencje. Podpis tagu upstream i podpis archiwum wydania weryfikuje się oddzielnie. Do czasu przeglądu overlay blokuje wykonanie planu. Portage może wykonać kod ebuildów również podczas przygotowania metadanych, dlatego kandydackie źródło kwalifikuje się w osobnej VM po przeglądzie wszystkich użytych materiałów. [Indeks stage3 desktop systemd](https://distfiles.gentoo.org/releases/amd64/autobuilds/latest-stage3-amd64-desktop-systemd.txt), [podpisy Gentoo](https://www.gentoo.org/downloads/signatures/), [rewizja overlay](https://codeberg.org/hyproverlay/hyproverlay/src/commit/36437e0f1cca16bddf46b31d2487270ea30a3fff), [wydanie Hyprland 0.57.2](https://github.com/hyprwm/Hyprland/releases/tag/v0.57.2).

Uwierzytelnione metadane stage3 mają fingerprint głównego klucza `13EBBDBEDE7A12775DFDB1BABB572E0E2D182910` i subklucza podpisującego `534E4209AB49EEE1C19D96162C44695DB9F6043D`. SHA-512 archiwum według podpisanego DIGESTS to `a83a4a5b5f46b73655848931d19891579e37bbe85792e38a52e69d8f9b7205938356a5cec5157feef16bcda07560847c4f2e0319d342925b41e8499de148b955`. Indeks zawartości, zweryfikowany względem podpisanego SHA-512, opisuje GCC 16.2.1_p20260926, systemd 261.2 i glibc 2.43-r4. W trakcie kwalifikacji sprawdza się aktywny kompilator w przygotowanym środowisku. [Podpisany DIGESTS Gentoo](https://distfiles.gentoo.org/releases/amd64/autobuilds/20261122T164601Z/stage3-amd64-desktop-systemd-20261122T164601Z.tar.xz.DIGESTS).

### Wynik audytu źródeł

Podpis commitu oficjalnego drzewa dał `VALIDSIG` i `TRUST_FULLY` przy użyciu wcześniej zaufanego keyringu Portage (`GNUPGHOME=/etc/portage/gnupg git verify-commit --raw 06950562eaa70c506f4058308c71f2f24010aba4`). Główny fingerprint klucza Gentoo Repository Mirrors to `EF9538C9E8E64311A52CDEDFA13D0EF1914E7A72`, a użyty subklucz to `F748E9B3C47E393CC24C8FAF7C2AC09CD98F2EDF`. Weryfikacja wymaga już zaufanego klucza. [Weryfikacja w Portage](https://dev.gentoo.org/~zmedico/portage/doc/man/portage.5.html).

Wszystkie pięć poniższych plików pobrano z upstream. Rozmiar, BLAKE2b i SHA-512 zgadzają się z wpisami DIST w niepodpisanym overlay. Cztery archiwa generowane z Git zawierają w nagłówku PAX dokładny commit wskazany przez odpowiadający tag. Piąty plik, ręcznie publikowany asset Hyprlanda, ma SHA-256 `34dbec0738ab88c8228caf89385662688ab1601ea58fbe5c60a6b6ab383db46d`, zgodny z metadanymi GitHub Releases. GitHub raportuje prawidłowe podpisy wszystkich pięciu commitów. Tagi są lekkimi odsyłaczami do tych commitów. Osobne podpisy archiwów pozostają niezweryfikowane. [Metadane assetu Hyprlanda](https://api.github.com/repos/hyprwm/Hyprland/releases/assets/727196656), [commit Hyprlanda](https://github.com/hyprwm/Hyprland/commit/11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947).

| Nazwa pliku w katalogu audytu | Bajty | Źródło |
| --- | ---: | --- |
| `hyprland-0.57.2.gh.tar.gz` | 55 858 187 | [Asset wydania](https://github.com/hyprwm/Hyprland/releases/download/v0.57.2/source-v0.57.2.tar.gz) |
| `xdg-desktop-portal-hyprland-1.5.0.tar.gz` | 78 251 | [Archiwum tagu](https://github.com/hyprwm/xdg-desktop-portal-hyprland/archive/refs/tags/v1.5.0.tar.gz), [commit](https://github.com/hyprwm/xdg-desktop-portal-hyprland/commit/d1467fea8d1895cb7835829c2fbb271a0d37760a) |
| `hyprlock-0.9.7.tar.gz` | 85 775 | [Archiwum tagu](https://github.com/hyprwm/Hyprlock/archive/refs/tags/v0.9.7.tar.gz), [commit](https://github.com/hyprwm/hyprlock/commit/74efcdc96ee6d08480815064dab5112e0101eb1a) |
| `hypridle-0.1.8.gh.tar.gz` | 19 972 | [Archiwum tagu](https://github.com/hyprwm/Hypridle/archive/refs/tags/v0.1.8.tar.gz), [commit](https://github.com/hyprwm/hypridle/commit/e5c01af0842bd66617f7004568df9406111d6e80) |
| `hyprpolkitagent-0.2.0.tar.gz` | 110 232 | [Archiwum tagu](https://github.com/hyprwm/Hyprpolkitagent/archive/refs/tags/v0.2.0.tar.gz), [commit](https://github.com/hyprwm/hyprpolkitagent/commit/0e4492994e211b9af9365f16a9fda35d32e106bb) |

Dziesięć dodatkowych archiwów bibliotek i narzędzi sprawdzono względem rozmiaru, BLAKE2b i SHA-512 w tym samym overlay. Nagłówki PAX wskazują commity upstream zapisane w narzędziu audytu. Hyprland 0.57.2 wywołuje `COutputState::setMaxBpc`. Kompilacja z Aquamarine 0.15.1 ujawniła brak tej metody mimo minimum 0.15.0 w metadanych kompozytora. Profil przypina Aquamarine 0.16.0 w podslocie 0.16. [Wydanie Aquamarine 0.16.0](https://github.com/hyprwm/aquamarine/releases/tag/v0.16.0)

| Dodatkowe archiwum | Bajty |
| --- | ---: |
| `aquamarine-0.16.0.tar.gz` | 125 116 |
| `hyprcursor-0.1.14.tar.gz` | 28 607 |
| `hyprgraphics-0.6.0.tar.gz` | 460 641 |
| `hyprland-guiutils-0.2.2.tar.gz` | 18 083 |
| `hyprland-protocols-0.8.0.tar.gz` | 12 311 |
| `hyprlang-0.6.8.tar.gz` | 63 562 |
| `hyprtoolkit-0.6.0.gh.tar.gz` | 624 044 |
| `hyprutils-0.14.3.gh.tar.gz` | 83 500 |
| `hyprwayland-scanner-0.4.6.tar.gz` | 11 509 |
| `hyprwire-0.3.1.gh.tar.gz` | 53 928 |

Próba VM korzysta z osobnego archiwum Git ograniczonego do tych 15 ebuildów i ich Manifestów, metadanych i profili repozytorium oraz trzech plików pomocniczych. SHA-256 archiwum to `d93f7be2ffee2788fa84a341078b9cc27aa0afc1da8176da819c766f8dc2b245`. Plik `hyprland-dbus-run-session-if-needed` uruchamia `dbus-run-session` przy braku adresu istniejącej magistrali sesji. Patche `hyprlock-0.4.1-fix-CFLAGS-CXXFLAGS.patch` i `hypridle-0.1.5-fix-CFLAGS-CXXFLAGS.patch` usuwają wymuszone `-O3` z CMake. Wyłączony `hyprpm` i brak pluginów wykluczają użycie eclass pobierającego kod pluginu według dostępnych pinów lub ruchomego HEAD.

Zapisz wszystkie 15 plików pod nazwami z tabel i uruchom audyt dla pełnego lokalnego checkoutu rewizji `36437e0f1cca16bddf46b31d2487270ea30a3fff`. Polecenie czyta ebuildy i Manifesty z obiektów Git, oblicza skróty archiwów i wypisuje CPV, commit upstream oraz SHA-256. Działa w Gentoo WSL. Rozwiązanie grafu Portage i kompilacja są sprawdzane oddzielnie w VM.

```sh
python3 tools/resolve-hyprland.py --audit-overlay /ścieżka/do/hyproverlay \
    --distfiles /ścieżka/do/archiwów
```

### Wynik wstępny Portage

W Portage 3.0.83 wykonałem `--pretend --nodeps` z odrębnym, tymczasowym root i profilem 23.0 desktop/systemd. Portage nie znalazł Hyprlanda w Gentoo, a UWSM 0.27.1 odrzucił z powodu `~amd64`. Znalazł SDDM 0.21.0_p20260819-r1 z USE `systemd`, greetd 0.10.3-r1 i foot 1.24.0. Próba użyła tylko oficjalnego drzewa i sprawdziła widoczność pojedynczych atomów. Rozwiązanie pełnego grafu wymaga przeglądu overlay i przygotowania właściwego stage3.

W przypiętym drzewie Gentoo deklarowane minima kompozytora spełniają stabilne libinput 1.31.3, libxkbcommon 1.13.2 i wayland-protocols 1.49. W oficjalnym repozytorium kwalifikujemy trzy wyjątki `~amd64` dla konkretnych wersji `=dev-cpp/glaze-8.1.0::gentoo`, `=dev-cpp/sdbus-c++-2.3.1::gentoo` i `=gui-apps/uwsm-0.27.1::gentoo`. Glaze jest zależnością budowania, a sdbus-c++ zapewnia wymagany slot `0/2` dla usług Hyprlanda. Brak zainstalowanego pakietu glaze uruchamia w CMake próbę pobrania z Git. Wariant instalacyjny powinien budować z gotowego, skontrolowanego cache bez dostępu do sieci. Wszystkie 15 dokładnie wskazanych ebuildów overlay ma `~amd64`. Pełną listę wybranych CPV i USE ustali Portage na przygotowanym root. [Ebuild Hyprlanda na przypiętej rewizji](https://codeberg.org/hyproverlay/hyproverlay/src/commit/36437e0f1cca16bddf46b31d2487270ea30a3fff/gui-wm/hyprland/hyprland-0.57.2.ebuild).

## Konfiguracja domyślna do testu

- **Baza.** Gentoo amd64 23.0, glibc, desktop/systemd, UEFI/GPT, ESP i ext4, GRUB oraz dystrybucyjny `sys-kernel/gentoo-kernel-bin` z initramfs zgodnym z danym root. Wersje kernela, generatora initramfs i bootloadera rozwiązuje się dla przypiętego stage3 i drzewa.
- **Kompozytor.** Hyprland 0.57.2 z Lua 5.4, dostępnym jako `dev-lang/lua-5.4.8::gentoo` w przypiętym drzewie. Lua 5.5 z deklaracji ebuilda wymaga oddzielnej kwalifikacji i uzgodnionego źródła pakietu. Samo wywołanie CMake z archiwum przetestowano z makietą aliasu `lua.pc` Gentoo. Wariant `lua<5.6` zaakceptował 5.4.8. Kompilację i zgodność ABI potwierdzono w tej VM z Aquamarine 0.16.0. Ebuild wymaga aktywnego GCC co najmniej 16 lub Clang co najmniej 19 przy budowaniu oraz m.in. aquamarine ≥0.15, hyprutils ≥0.14.3, hyprwire ≥0.2.1, libinput ≥1.29, xkbcommon ≥1.11 i wayland-protocols ≥1.49. Pierwsza kwalifikacja obejmuje kompozytor i narzędzia sesji bez pluginów.
- **Logowanie.** Jedno konto lokalne z PAM i logind. Wersja dla systemd używa UWSM i wpisu sesji dostarczonego przez ebuild z USE `uwsm`. SDDM pozwala wybrać tę sesję bez automatycznego logowania. Droga odzyskania przez TTY pozostaje dostępna przy awarii logowania graficznego.
- **Dostęp do sprzętu.** Aktywna sesja logind przydziela dostęp do DRM i wejścia. Sprawdzony tryb VirtualBox wykorzystuje VMSVGA i `VIDEO_CARDS=vmware` w Mesa przy wyłączonym 3D. Adapter ustawia `LIBGL_ALWAYS_SOFTWARE=true` i `AQ_NO_ATOMIC=1` w sesji UWSM. [Wynik w VirtualBox](hyprland-vm.md). QEMU z Virtio GPU i akceleracją virgl wymaga własnego ustawienia `VIDEO_CARDS=virgl` oraz oddzielnego wyniku. Sprzęt fizyczny kwalifikuje się wraz ze sterownikiem, firmware i konfiguracją wyjść.
- **Zgodność X11.** Domyślnie Wayland. Włączenie zgodności powoduje ustawienie USE `X` dla Hyprlanda i dodanie `x11-base/xwayland::gentoo`. Test obejmuje realną aplikację X11 i DPI. Udostępnianie ekranu w natywnej aplikacji Wayland stanowi osobne kryterium. [Opcje kompilacji](https://wiki.hypr.land/0.57.0/getting-started/installation/), [UWSM](https://github.com/Vladimir-csp/uwsm), [wirtualne GPU](https://wiki.hypr.land/configuring/extra/virtual-gpu/).

| Rola | Domyślny kandydat i sprawdzenie |
| --- | --- |
| Terminal i uruchamianie programów | `gui-terms/foot::gentoo`, `x11-misc/rofi::gentoo[wayland]`, skróty i pomoc w pierwszej sesji. Rofi uruchamiać jako klienta Wayland. Pomoc podaje skróty, drogę do podstawowych ustawień i naprawy sesji. |
| Panel, powiadomienia i tapeta | `gui-apps/waybar::gentoo` z zegarem i tray, `gui-apps/mako::gentoo` i `gui-apps/swaybg::gentoo` z neutralnym tłem. Moduły przestrzeni roboczych Waybara wymagają sprawdzenia zgodności z IPC Hyprlanda 0.57. Bez panelu dostęp do podstawowych funkcji zapewniają pomocnik i skróty. |
| Sieć | `net-misc/networkmanager::gentoo` z D-Bus, `gnome-extra/nm-applet::gentoo[appindicator]` dla tray i `nmtui` po dobraniu właściwego USE NetworkManager. Jeden backend zarządza interfejsem. Hasło Wi-Fi odbiera agent NetworkManager, a plan i logi zapisują wyłącznie typ połączenia i stan operacji. |
| Audio i mikrofon | `media-video/pipewire::gentoo` z serwerem dźwięku i zgodnymi opcjami ALSA/Pulse, `media-video/wireplumber::gentoo` i `media-sound/pavucontrol::gentoo`. Jeden menedżer sesji i jedna implementacja serwera Pulse. Test odtwarzania, przełączenia źródła, nagrania i uprawnień. |
| Portale | `sys-apps/xdg-desktop-portal::gentoo`, `gui-libs/xdg-desktop-portal-hyprland::hyproverlay[systemd,-elogind]` oraz `sys-apps/xdg-desktop-portal-gtk::gentoo`. W sprawdzonym wariancie VMSVGA backend Hyprlanda przechwytuje monitor przez pamięć współdzieloną. Rofi prosi użytkownika o wybór, a GTK obsługuje FileChooser. |
| Autoryzacja | `sys-auth/polkit::gentoo`. Wariant VMSVGA uruchamia jednego agenta `gnome-extra/polkit-gnome-0.105-r2::gentoo` w Wayland i sprawdza hasło administratora z `wheel`. Adapter ogólny przewiduje `sys-auth/hyprpolkitagent::hyproverlay` i wymaga oddzielnej kwalifikacji. |
| Blokada i idle | `gui-apps/hyprlock::hyproverlay` z PAM i `gui-apps/hypridle::hyproverlay`. Proponowany blok po 5 minutach, uśpienie wyjść po 10 minutach, ustawienia jawne. |
| Wejście i obraz | Preferowany tryb i skala 1 na starcie. Reguły per wyjście identyfikują monitor, pozycję, rozdzielczość, odświeżanie i skalę. Po zmianie trybu odliczane potwierdzenie pozwala wrócić do poprzedniego. Konfiguracja XKB, touchpada, szybkości myszy, listy układów i skrótów. |
| Fonty, IME, GTK i Qt | `media-fonts/noto::gentoo` z CJK/emoji według wybranych języków. Opcjonalne Fcitx5 lub IBus z silnikiem danego języka. GTK i Qt6 otrzymują spójne ikony, kursor i ustawienia per sesja. Kandydat Qt6 to `gui-apps/qt6ct::gentoo` z `dev-qt/qtwayland::gentoo`. Reguła zgodności uwzględnia konflikt qt6ct z wybranymi wersjami Plasma przy wielu sesjach. |
| Personalizacja | Panel, launcher, tapeta, motyw, ikony, kursor, `xfce-base/thunar::gentoo`, `gui-apps/grim::gentoo` i `gui-apps/slurp::gentoo`, `gui-apps/wl-clipboard::gentoo` oraz opcjonalna historia z retencją, np. kandydat `gui-apps/lxqt-clip::gentoo`. Bluetooth dodaje `net-wireless/bluez::gentoo` i opcjonalnie `net-wireless/blueman::gentoo`. Dodatkowe aplikacje i skróty po walidacji pakietów i konfliktów. |

Wymagane role, np. terminal, launcher, autoryzacja i ścieżka sterowania siecią dają się wymienić na zatwierdzony zamiennik. Portale używają aktualnego środowiska sesji D-Bus. [Portal Hyprland i wybór plików](https://wiki.hypr.land/hypr-ecosystem/user/xdg-desktop-portal-hyprland/), [udostępnianie ekranu](https://wiki.hypr.land/0.57.0/useful-utilities/screen-sharing/), [nm-applet w Gentoo](https://packages.gentoo.org/packages/gnome-extra/nm-applet).

## Konfiguracja i usługi

Generator odczytuje CPV, skrót źródła i ABI z zatwierdzonego rozwiązania Portage. Dla 0.57.2 tworzy `hyprland.lua` z szablonu 0.57, a format i położenie konfiguracji Hypridle, Hyprlock i portalu rozstrzyga według ich wersji. Seria 0.54 używa hyprlang. Od 0.55 projekt rozwija Lua. Nowa wersja wymaga zgodnego adaptera. Ciągi wejściowe koduje się dla formatu docelowego, komendy skrótów i startu pochodzą z listy ról, a ustawienia użytkownika można odtworzyć niezależnie od plików generowanych. Test `Hyprland --verify-config -c ...` wykonuje tylko wygenerowany materiał jako użytkownik testowy w VM. Wynik parsera dopełniają log i próba uruchomienia. [Konfiguracja 0.57](https://wiki.hypr.land/0.57.0/configuring/core/), [zmiana formatu](https://wiki.hypr.land/0.55.0/configuring/advanced-and-cool/expanding-functionality/).

[Generator konfiguracji do próby](../tools/render-hyprland.py) przyjmuje CPV z bazy zainstalowanych pakietów. Obsługuje `gui-wm/hyprland-0.57.2`, regułę monitora zapasowego, reguły nazwanych wyjść, listy XKB, przewijanie touchpada, szybkość wskaźnika i podstawowe skróty. Wynik zapisuje się do pliku roboczego testu. Usługi sesji konfiguruje osobny adapter.

```sh
installed=$(portageq best_version / gui-wm/hyprland)
python3 tools/render-hyprland.py --installed-cpv "$installed" \
    --xkb-layouts us,pl --xkb-options grp:alt_shift_toggle \
    --monitor DP-1,1920x1080@60,0x0,1.25 > ./candidate-hyprland.lua
Hyprland --verify-config -c "$PWD/candidate-hyprland.lua"
```

Nazwę wyjścia oraz tryb monitora w przykładzie zastępuje się wartościami potwierdzonymi na sprzęcie testu. Przy weryfikacji połączyć `hyprctl version` z CPV i planem. [Przykład Lua wydania 0.57.2](https://github.com/hyprwm/Hyprland/blob/v0.57.2/example/hyprland.lua), [reguły monitorów](https://wiki.hypr.land/0.57.0/configuring/core/monitors/).

| Adapter | Usługi systemowe | Usługi sesji |
| --- | --- | --- |
| systemd, pierwszy kandydat | D-Bus, logind/PAM, NetworkManager, SDDM i ewentualnie Bluetooth. Jednostki sprawdzane w instalowanych pakietach przed włączeniem. | UWSM ustanawia sesję i jej środowisko. PipeWire, WirePlumber, portal, idle, agent polkit i autostart są spięte z cyklem życia sesji. Zmienne sesji przechodzą przez UWSM. |
| OpenRC, oddzielna kwalifikacja | OpenRC z D-Bus, elogind/PAM albo osobno sprawdzony mechanizm sesji, NetworkManager i `display-manager-init` dla wybranego greeter. | Zgodny `start-hyprland` z sesją D-Bus, dźwiękiem uruchamianym mechanizmem ebuilda PipeWire i publikacją zmiennych do aktywacji D-Bus. Portal buduje się dla `elogind,-systemd`. Skrypt sesji zatrzymuje tylko procesy, które uruchomił. |

[Adapter systemd](../tools/hyprland_session.py) sprawdza pakiety, jednostki i ścieżkę startu SDDM przed zapisem. Konfiguruje sesję wybranego lokalnego konta w przygotowanym systemie. PipeWire i WirePlumber używają standardowych jednostek użytkownika. Backend Hyprland obsługuje przechwytywanie i zrzuty, a GTK okna wyboru pliku. NetworkManager przekazuje konfigurację DNS do systemd-resolved. Przy logowaniu SDDM wybiera się pozycję **Hyprland (uwsm-managed)**. Wariant TTY uruchamia tę samą sesję po zalogowaniu poleceniem `uwsm start -e -D Hyprland hyprland.desktop`.

```sh
python3 tools/hyprland_session.py --root /mnt/gentoo --check-stage --login sddm
python3 tools/hyprland_session.py --root /mnt/gentoo --username tester --xkb-layouts us,pl
```

Wykonawca wywołuje adapter po utworzeniu konta i rozpakowaniu przygotowanego systemu. Testy na sztucznym root sprawdzają pliki konfiguracji, dowiązania, parametry wejścia i odmowę zapisu poza celem. Rozruch SDDM i działanie usług wymagają próby w zainstalowanym systemie. [UWSM 0.27.1](https://github.com/Vladimir-csp/uwsm/tree/v0.27.1), [konfiguracja XDG Desktop Portal](https://flatpak.github.io/xdg-desktop-portal/docs/configuration-file.html).

## Próba od pobrania do rozruchu

1. Przygotuj izolowaną VM amd64 z UEFI i sprawdzoną akceleracją 3D. Podepnij LiveGUI, pusty zapisowalny obraz docelowy i osobny obraz kontrolny ze wzorcem danych. Zapisz ścieżki obrazów po stronie hosta, topologię i identyfikatory dysków w VM, rozmiary oraz hash obrazu kontrolnego. Wymagaj zgodności tych danych z planem przed zapisem. 
2. Pobierz indeks, stage3 i podpis. W katalogu dowodów sprawdź zaufany klucz Gentoo według oficjalnej listy fingerprintów.

   ```sh
   mirror=https://distfiles.gentoo.org/releases/amd64/autobuilds
   stamp=20261122T164601Z
   artifact="stage3-amd64-desktop-systemd-$stamp.tar.xz"
   curl -fSLO "$mirror/latest-stage3-amd64-desktop-systemd.txt"
   gpg --verify latest-stage3-amd64-desktop-systemd.txt
   curl -fSLO "$mirror/$stamp/$artifact"
   curl -fSLO "$mirror/$stamp/$artifact.asc"
   gpg --verify "$artifact.asc" "$artifact"
   curl -fSLO "$mirror/$stamp/$artifact.DIGESTS"
   gpg --decrypt "$artifact.DIGESTS" > DIGESTS.verified
   awk -v name="$artifact" '/^# SHA512 HASH$/{getline; if ($2==name) print}' DIGESTS.verified > SHA512SUMS
   test -s SHA512SUMS
   sha512sum -c SHA512SUMS
   ```

   Porównaj wpis w podpisanym indeksie, nazwę, rozmiar, datę i fingerprint z planem. Wymagaj kodu 0 w każdym poleceniu weryfikacji. Przy odtwarzaniu historycznej próby użyj wcześniej zapisanego podpisanego indeksu i skrótu. [Zasady podpisów Gentoo](https://www.gentoo.org/downloads/signatures/).
3. Po przeglądzie źródeł zamroź checkouty Gentoo i overlay na wskazanych rewizjach. Zapisz URL, status zaufania, skróty, licencje, zakres dopuszczonych keywords oraz pakiety źródłowe. Rozwiąż profil na root z przygotowanego stage3 w jednorazowej VM. Resolver wyłącznie binarny ma zatrzymać się przy braku zgodnego artefaktu. Przy tym profilu zakres `~amd64` wymaga akceptacji konkretnych CPV i repozytoriów. [Narzędzie preflight](../tools/resolve-hyprland.py).
   Narzędzie uruchamia się jako zwykły użytkownik w jednorazowej VM Linux x86-64. Przygotuj wydzielony root stage3 zamontowany tylko do odczytu, z czystymi checkoutami Git w `var/db/repos/gentoo` i `var/db/repos/hyproverlay` i względnym dowiązaniem `etc/portage/make.profile` do `../../var/db/repos/gentoo/profiles/default/linux/amd64/23.0/desktop/systemd`. Repozytoria muszą być czytelne dla użytkownika testowego i spełniać reguły zaufania Git. Ustaw w izolowanej konfiguracji konkretne USE i keyword zaakceptowane w planie przed przełączeniem root w tryb tylko do odczytu. W trybach binarnych narzędzie czyta `var/cache/binpkgs` z tego wydzielonego root. Cache obliczeń pozostaje w tymczasowym katalogu VM.

   ```sh
   python3 tools/resolve-hyprland.py --root /mnt/gi-preflight \
       --reviewed-overlay 36437e0f1cca16bddf46b31d2487270ea30a3fff --mode source
   ```

   Wartość `--reviewed-overlay` podaje się dopiero po przeglądzie wskazanych źródeł, patchy i eclass. Narzędzie sprawdza zgodność rewizji, profil i root. Obowiązek kwalifikacji zaufania pozostaje po stronie testu.

4. Zapisz wynik resolvera, `emerge --info`, CPV i repozytorium, build ID lub źródło, ABI, USE, wymagania kompilatora, licencje i weryfikację podpisów. Analizę binarną uruchom osobno na przygotowanym i zweryfikowanym lokalnym cache. Przenieś do instalatora lock i artefakty potrzebne do odtworzenia rozwiązania.

   ```sh
   emerge --pretend --verbose --tree --deep --complete-graph --with-bdeps=y \
       --package-moves=n --autounmask=n --autounmask-write=n --getbinpkg=n --usepkg=n @gentoo-installer-hyprland
   emerge --pretend --verbose --tree --deep --complete-graph --with-bdeps=y \
       --package-moves=n --autounmask=n --autounmask-write=n --getbinpkg=n --usepkg=y @gentoo-installer-hyprland
   emerge --pretend --verbose --tree --deep --complete-graph --with-bdeps=n \
       --package-moves=n --autounmask=n --autounmask-write=n --getbinpkg=n --usepkgonly=y @gentoo-installer-hyprland
   ```

   Są to polecenia dla docelowego środowiska testu po wygenerowaniu zestawu z zamrożonego planu. `--pretend` sprawdza rozwiązanie logiczne. Weryfikacja binarek wymaga podpisu konkretnego artefaktu i wymuszenia `binpkg-request-signature` przy rzeczywistym użyciu. [Podręcznik emerge](https://github.com/gentoo/portage/blob/master/man/emerge.1).
5. Gdy powstanie silnik zapisu, uruchom go z zatwierdzonym planem identyfikującym obrazy VM i partycje. Przed `mkfs`, zapisem GPT i instalacją GRUB silnik ponownie sprawdza tożsamość celu i bieżący stan. Pierwszy kandydat zapisuje GPT/ESP/ext4, montuje partycje celu, rozpakowuje podpisane stage3, konfiguruje `fstab`, użytkownika, locale i czas, stosuje lock Portage oraz instaluje kernel, initramfs i GRUB. Sprawdź `fstab`, initramfs i wpis UEFI. Hash obrazu kontrolnego ma pozostać zgodny. Zasymuluj zmianę celu, przerwanie i bezpieczne ponowienie.
6. Odłącz ISO i uruchom VM z docelowego dysku. Zaloguj się przez SDDM, sprawdź typ sesji, `hyprctl version`, `hyprctl monitors`, `hyprctl devices`, `loginctl` i `wpctl status`. Zweryfikuj ponowne logowanie, skróty, aplikacje, sieć, hasło Wi-Fi w wariancie Wi-Fi, audio i mikrofon, monitor i wejście, języki i fonty, wybór pliku, zgodę na udostępnienie, polkit, blokadę, idle, wylogowanie i wyłączenie. Sprawdź dodatkowe składniki w każdej deklarowanej kombinacji.
7. Prowadź odrębne raporty VM i fizycznych klas GPU. Status gotowego profilu wynika z testów scenariuszy z jego oficjalnej macierzy.

