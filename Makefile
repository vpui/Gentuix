CC ?= cc
CFLAGS ?= -O2 -g0
override CFLAGS += -std=c11 -Wall -Wextra -Wpedantic -D_DEFAULT_SOURCE
VERSION := $(strip $(file <VERSION))
override CPPFLAGS += -DGENTOO_INSTALLER_VERSION='"$(VERSION)"'
BUNDLE := gentoo-installer-$(VERSION)-linux-x86_64
SOURCE_BUNDLE := gentoo-installer-$(VERSION)-source
MINIMAL_BUNDLE := gentoo-installer-$(VERSION)-minimal-x86_64
MINIMAL_RUNTIME ?= build/minimal-runtime
CORE := model i18n profiles hardware validation plan execution draft_import
CORE_OBJECTS := $(addprefix build/,$(addsuffix .o,$(CORE)))
HEADERS := $(wildcard src/*.h) VERSION

.PHONY: all diagnostics bundle minimal-bundle source-bundle check check-ui check-reference check-locales
all: diagnostics build/installer-wizard build/prepared-gate
diagnostics: build/installer-fb build/installer-x11

build:
	mkdir -p $@

build/rasterize: tools/rasterize.c | build
	$(CC) $(CPPFLAGS) $(CFLAGS) $< $$(pkg-config --cflags --libs freetype2) -o $@

build/font.inc: build/rasterize assets/LiberationSans-Regular.ttf assets/LiberationSans-Bold.ttf
	$^ > $@.tmp
	mv $@.tmp $@

build/ui.o: src/ui.c src/ui.h build/font.inc
	$(CC) $(CPPFLAGS) $(CFLAGS) -Ibuild -c $< -o $@

build/sandbox.o: src/sandbox.c src/sandbox.h | build
	$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@

build/installer-fb: src/fb.c src/ui.h build/ui.o build/sandbox.o
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -static -s $< build/ui.o build/sandbox.o -o $@

build/installer-fb-dynamic: src/fb.c src/ui.h build/ui.o build/sandbox.o
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -s $< build/ui.o build/sandbox.o -o $@

build/installer-x11: src/x11.c src/ui.h build/ui.o build/sandbox.o
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -s $< build/ui.o build/sandbox.o $$(pkg-config --cflags --libs x11) -o $@

build/%.o: src/%.c $(HEADERS) | build
	$(CC) $(CPPFLAGS) $(CFLAGS) $$(pkg-config --cflags glib-2.0 json-c) -c $< -o $@

build/install_ui.o: src/install_ui.c $(HEADERS) | build
	$(CC) $(CPPFLAGS) $(CFLAGS) $$(pkg-config --cflags gtk+-3.0 json-c) -c $< -o $@

build/installer-wizard: src/wizard.c $(HEADERS) $(CORE_OBJECTS) build/install_ui.o build/sandbox.o
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -s $< $(CORE_OBJECTS) build/install_ui.o build/sandbox.o $$(pkg-config --cflags --libs gtk+-3.0 json-c) -o $@

build/model-test: tests/model-test.c $(HEADERS) $(CORE_OBJECTS)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -Isrc $< $(CORE_OBJECTS) $$(pkg-config --cflags --libs glib-2.0 json-c) -o $@

build/draft-import-test: tests/draft-import-test.c $(HEADERS) $(CORE_OBJECTS)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -Isrc $< $(CORE_OBJECTS) $$(pkg-config --cflags --libs glib-2.0 json-c) -o $@

build/prepared-gate: tools/prepared-gate.c build/prepared.o src/prepared.h
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -Isrc $< build/prepared.o $$(pkg-config --cflags --libs glib-2.0 json-c) -o $@

build/prepared-test: tests/prepared-test.c build/prepared.o src/prepared.h
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -Isrc $< build/prepared.o $$(pkg-config --cflags --libs glib-2.0 json-c) -o $@

build/minimal-kexec-probe: tools/minimal-kexec-probe.c | build
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -s $< -o $@

build/wizard-ui-test: tests/wizard-ui-test.c src/wizard.c $(HEADERS) $(CORE_OBJECTS) build/install_ui.o build/sandbox.o
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -Isrc $< $(CORE_OBJECTS) build/install_ui.o build/sandbox.o $$(pkg-config --cflags --libs gtk+-3.0 json-c) -o $@

build/install-ui-test: tests/install-ui-test.c src/install_ui.c $(HEADERS) $(CORE_OBJECTS)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -Isrc $< $(CORE_OBJECTS) $$(pkg-config --cflags --libs gtk+-3.0 gio-unix-2.0 json-c) -o $@

check: build/model-test build/draft-import-test build/prepared-test check-locales
	./build/model-test
	./build/draft-import-test
	./build/prepared-test

check-ui: build/wizard-ui-test build/install-ui-test
	xvfb-run -a ./build/wizard-ui-test
	xvfb-run -a ./build/install-ui-test

check-reference:
	cd tests/lxqt && sha256sum --strict -c lxqt.sha256 && bash -n lxqt.sh && bash -n shortcut.sh
	cd tests/cinnamon && sha256sum --strict -c cinnamon.sha256 && bash -n cinnamon.sh
	cd tests/mate && sha256sum --strict -c mate.sha256 && bash -n mate.sh
	bash -n tests/lightdm.sh && bash tests/mate/offline.sh && bash -n tests/hyprland-hardware.sh
	python3 tests/reference-worker-test.py
	python3 tests/reference-hardware-test.py
	python3 tests/reference-boot-test.py
	python3 tests/reviewed-packages-test.py
	python3 tests/reference-sources-test.py
	python3 tests/check-pins-test.py
	python3 tests/hyprland-session-test.py
	python3 tests/live-install-test.py
	python3 tests/build-image-test.py
	python3 tests/minimal-runtime-test.py

check-locales:
	python3 tools/check-locales.py data/locales

bundle: build/installer-fb-dynamic build/installer-x11 build/installer-wizard build/prepared-gate build/minimal-kexec-probe check-locales
	sh tools/build-bundle.sh binary "$(BUNDLE)"

minimal-bundle: build/installer-fb-dynamic build/installer-x11 build/installer-wizard build/prepared-gate build/minimal-kexec-probe check-locales
	sh tools/build-bundle.sh binary-minimal "$(MINIMAL_BUNDLE)" "$(MINIMAL_RUNTIME)"

source-bundle:
	sh tools/build-bundle.sh source "$(SOURCE_BUNDLE)"

