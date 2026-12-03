# Uruchamianie Gentoo Installer z oficjalnych obrazów

Gentoo Minimal i Gentoo LiveGUI korzystają z jednego bootstrapu, kreatora GTK i modelu konfiguracji. Bootstrap dobiera paczkę do bieżącej sesji. Edycja bootowalna Gentoo Installer jest dodatkową formą dystrybucji i może zawierać pakiety do instalacji offline.

| Środowisko | Tryb uruchomienia |
| --- | --- |
| Oficjalny LiveGUI amd64 | Uruchom bootstrap z terminala użytkownika pulpitu w sesji X11 albo XWayland. Paczka wykorzysta tę sesję. |
| Oficjalny Minimal amd64 | Uruchom bootstrap z lokalnej konsoli administratora. Publiczna paczka składa małe środowisko z podpisanej receptury i zweryfikowanych fragmentów pobranych z luster Gentoo. [Instrukcja Minimal](minimal-compact.md) |

Pakiet Minimal działa w sprawdzonym zakresie VirtualBox, UEFI i oficjalnych obrazów `20261101` oraz `20261129`. Obecna ścieżka rozruchowa Minimal jest przeznaczona do testów w VM z napędami optycznymi. Instalacja Hyprlanda z kreatora była kwalifikowana osobno w LiveGUI z przygotowanymi materiałami i uruchomionym wykonawcą. [Instrukcja tej próby](kreator-instalacja.md)

## Pierwsze uruchomienie

Wydawca udostępnia jedno polecenie z konkretnym adresem HTTPS i SHA-256 bootstrapu. Pobierz polecenie z zaufanej strony projektu. Polecenie pobierze skrypt do prywatnego pliku i sprawdzi jego SHA-256 przed uruchomieniem. Skrót opublikowany obok pobranego pliku służy do kontroli spójności wydania. Zaufany kanał publikacji polecenia ustanawia zaufanie do bootstrapu.

Bootstrap zawiera publiczny klucz wydawcy i jego pełny odcisk. Najpierw weryfikuje podpis wersjonowanego manifestu oraz termin jego ważności. Następnie sprawdza miejsce i pobiera właściwe archiwum. Rozpakowanie następuje po sprawdzeniu długości i SHA-256 paczki. Po rozpakowaniu bootstrap sprawdza także manifest jej zawartości. Problemy z DNS, certyfikatem, zegarem, brakiem miejsca i zgodnością środowiska mają odrębne komunikaty.

Po uzyskaniu i zweryfikowaniu pliku bootstrap można ponownie uruchomić albo podać wcześniej pobrany katalog wydania. Katalog lokalny powinien zawierać `release.manifest`, `release.manifest.asc` oraz paczkę dobraną do uruchomionego obrazu.

```sh
bash gentoo-bootstrap.sh
bash gentoo-bootstrap.sh --from /mnt/materialy/wydanie
```

Opcja `--verify-only` pobiera i sprawdza paczkę. Na Minimal uruchamia także kontrolę środowiska i składa zweryfikowane pliki rozruchowe. Połóż ten sam manifest i podpis obok lokalnego archiwum. Podpis i termin ważności są sprawdzane również offline. Na publicznej ścieżce Minimal `--from` pozwala wczytać paczkę Gentuix z katalogu, a składniki Gentoo wciąż wymagają sieci.

## Przygotowanie publikacji

Potrzebne są oba archiwa tej samej wersji i zaufany klucz wydawcy dostępny dla GnuPG. Wartość `RELEASE_URL` wskazuje rzeczywisty, wersjonowany katalog HTTPS. Można wykorzystać wcześniej zbudowaną paczkę Minimal.

```sh
make bundle minimal-bundle MINIMAL_RUNTIME=build/minimal-recipe
python3 tools/build-bootstrap.py \
    --release-url "$RELEASE_URL" \
    --fingerprint "$SIGNING_FINGERPRINT" \
    --output dist/bootstrap-release
```

Wynik zawiera samodzielny `gentoo-bootstrap.sh`, jego SHA-256, podpisany `release.manifest`, oba archiwa i gotowe do skopiowania polecenie w `command.txt`. Udostępnij pliki pod wskazanym URL i umieść treść `command.txt` w zaufanej dokumentacji po sprawdzeniu pobrania. Dla kolejnego wydania wygeneruj nowy katalog, bootstrap i polecenie. Przy zmianie klucza przekazanie nowego bootstrapu również wymaga zaufanego kanału.

Lokalny zestaw QA używa certyfikatu TLS i klucza OpenPGP przeznaczonych do prób w VM. Publikacja używa adresu projektu, klucza wydawcy i wariantu Minimal z recepturą pobierania. [Pochodzenie składników](../THIRD_PARTY.md)

## Połączenie instalacji z dystrybucją

Kolejny etap dostarcza zweryfikowane materiały dla profilu wybranego w kreatorze i uruchamia ograniczonego wykonawcę po uzyskaniu uprawnień administratora. Materiały mogą pochodzić z HTTPS lub z lokalnego podpisanego nośnika. Wykonawca korzysta z chronionego katalogu roboczego i sam potwierdza tożsamość dysku, gotowość materiałów oraz zgodę przypisaną do planu. Preparowanie i sprawdzanie materiałów poprzedza zapis na dysku.

Osobna edycja ISO uruchomi tę samą aplikację w sesji graficznej przygotowanej na nośniku. Pierwszą edycję można kwalifikować z lokalnym kompletem materiałów Hyprlanda. Manifest wyznaczy konfiguracje dostępne bez sieci. Odbiór wymaga instalacji z wyłączoną siecią, odłączenia ISO i zalogowania do Hyprlanda z dysku.
