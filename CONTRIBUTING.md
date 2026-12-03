# Contributing to Gentuix

Use [GitHub Issues](https://github.com/vpui/Gentuix/issues) for reproducible bugs and feature proposals. Include the installer version or commit, the exact Gentoo live image, the boot mode, the VM or hardware configuration, the step that failed and any relevant sanitized logs. Use a disposable VM disk for installation and storage changes.

## Build and test

The development build targets Linux x86-64. Install a C11 compiler, GNU Make, pkg-config, Linux headers, Python 3, zstd, GNU tar, gzip and the development packages for GTK 3, GLib, json-c, Xlib and FreeType. Install Xvfb and xauth for the GTK test. GnuPG and curl are required for testing signed distributions.

For example, on Ubuntu 24.04:

```sh
sudo apt-get update
sudo apt-get install build-essential pkg-config python3 libgtk-3-dev libglib2.0-dev \
    libjson-c-dev libx11-dev libfreetype6-dev zstd xvfb xauth gnupg
make -j2 check check-reference check-ui
make -j2 bundle source-bundle
```

Run the GTK suite as a regular user. The build jobs exercise user interface behavior, configuration, signing input validation and packaging. VM boot, installation and physical hardware results belong in the compatibility matrix, with the exact image and installer version recorded. [Release qualification](docs/kwalifikacja-0.3.md)

The default packaging timestamp is `SOURCE_DATE_EPOCH=0`. Use the same input tree, compiler and libraries when comparing builds. Keep VM logs, installation artifacts and private configuration under ignored directories such as `build/` or `dist/`.

## Changes and review

- Keep changes in the existing model, wizard, profile or worker layer. Preserve the plan approval and disk identity checks when editing the privileged execution path.
- Add or update tests for changes to accepted settings, saved data or installation behavior. For localization changes, run `make check-locales` and note whether the catalog has been reviewed by a speaker.
- Mark results with their actual scope. An automated build, an offline dependency check and a system boot from disk are separate results.
- Submit original contributions under the project license and keep upstream notices on third-party material. [License](LICENSE) · [Third-party materials](THIRD_PARTY.md)
