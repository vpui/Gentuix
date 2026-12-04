# Gentuix

Gentuix is a graphical installer and configurator for Gentoo Linux. A C and GTK 3 wizard guides users through hardware detection, system and desktop choices, localization, storage, Portage settings and plan review. Guided, configurable and expert views share the same settings. [Dokumentacja po polsku](README.pl.md) · [Architecture](docs/architektura.md) · [Feature catalog](docs/katalog.md)

**Development version `0.3.2-dev.2`.** Test on dedicated virtual disks. Installation from the wizard is available for a specific Hyprland reference configuration. Each platform and profile is qualified separately.

## What works today

| Area | Verified scope |
| --- | --- |
| Wizard | Eight steps, hardware detection, settings search, JSON draft import and export, plan review, and separate installer language, system locale and regional formats. Polish and English were used during qualification. German is a draft translation under review. |
| Official Gentoo LiveGUI | The wizard runs as a regular user in X11 or XWayland. The public GitHub bootstrap opened the wizard on the official `20261129` amd64 LiveGUI image in VirtualBox. |
| Official Gentoo Minimal | The public GitHub bootstrap opened the wizard from official Minimal `20261129` in a diskless amd64 VirtualBox guest using UEFI and VMSVGA. It assembled the graphics runtime from verified Gentoo downloads and reused the original Minimal ISO. |
| Installation and first boot | A reference installation from LiveGUI boots from a dedicated VDI and reaches Hyprland via SDDM and UWSM. The qualified configuration uses amd64, glibc, systemd, UEFI, GPT and ext4. The separately tested console reference can boot a Gentoo base system. |
| Safety | The reference worker validates the prepared materials, disk identity and plan approval before writing. Repository tests cover invalid plans, target changes, capacity checks and installation failures. |

[Compatibility and test evidence](docs/kwalifikacja-0.3.md) · [LiveGUI installation walkthrough](docs/kreator-instalacja.md) · [Compact Minimal startup](docs/minimal-compact.md) · [Permissions](docs/uprawnienia.md)

## Getting Gentuix

Boot the official Gentoo `20261129T170102Z` image and connect to the internet. On Minimal, paste the command into the local root console. On LiveGUI, use the desktop terminal as the logged-in user. The command checks the bootstrap against the versioned SHA-256 before running it. The bootstrap then checks the publisher's OpenPGP signature and the selected package.

```sh
b=$(mktemp) && curl --disable -fsSL --proto "=https" --proto-redir "=https" -o "$b" https://github.com/vpui/Gentuix/releases/download/v0.3.2-dev.2/gentoo-bootstrap.sh && printf "%s  %s\n" f77792fd5762f3e30683dbb9a2eda9bc67d4d2c264563758f15488350019623a "$b" | sha256sum -c && bash "$b"; r=$?; [ -z "${b:-}" ] || rm -f -- "$b"; (exit "$r")
```

The Minimal preview was checked in a diskless VirtualBox guest with UEFI, VMSVGA without 3D, 3072 MiB RAM, one vCPU, NAT and Secure Boot already off. It downloads about 114 MiB from Gentoo mirrors and starts the wizard with the original Minimal ISO. The preview scope covers GUI startup. The signed release manifest expires on 2 January 2027. [Development release and test results](https://github.com/vpui/Gentuix/releases/tag/v0.3.2-dev.2) · [Minimal startup details](docs/minimal-compact.md)

For development, build the packages on x86-64 Linux, then follow the LiveGUI or Minimal procedure to transfer and verify the resulting package before running it. Gentuix uses the existing desktop session on LiveGUI. The Minimal package uses a signed recipe to assemble a compatible graphics runtime from Gentoo downloads. [Bootstrap and package verification](docs/bootstrap.md) · [Build requirements](CONTRIBUTING.md)

```sh
make -j2 check check-reference check-ui
make -j2 bundle source-bundle
```

Binary and source archives are written to `dist/`. The graphical test requires Xvfb. Building the compact Minimal package also requires the verified Gentoo input described in its [build procedure](docs/minimal-compact.md).

## Repository

| Path | Contents |
| --- | --- |
| `src/` | GTK wizard, configuration model, validation, execution protocol and process isolation |
| `data/` | Desktop profiles, translation catalogs and pinned Gentoo verification material |
| `tools/` | Packaging, bootstrap, reference preparation, VM tools and privileged worker |
| `tests/` | Model, compatibility, worker, profile and GTK tests |
| `docs/` | Architecture, compatibility matrix, qualification reports and release procedure |
| `.github/workflows/` | Automated Linux builds, tests and reproducibility checks |

## Roadmap

The next milestones are automatic installation material preparation, a securely authorized worker launched from the wizard, and complete installation from Minimal GUI. The existing profile catalog covers Hyprland, KDE Plasma, GNOME, Xfce, LXQt, Cinnamon, MATE, Sway, i3 and a console-only system. Hyprland is the priority. More locales, init systems, storage layouts and physical hardware test results are planned. An optional bootable ISO will support offline installation for profiles whose packages are included. [Release priorities](docs/wydanie-0.3.1.md#priorytety-pełnego-wydania)

[Contributing](CONTRIBUTING.md) · [Release procedure](docs/releases.md) · [Changelog](CHANGELOG.md)

Gentuix code and project documentation are licensed under [GPL-2.0-or-later](LICENSE). The Liberation fonts retain their [SIL Open Font License](assets/OFL.txt). [Third-party materials](THIRD_PARTY.md)
