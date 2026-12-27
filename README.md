# Gentuix

Gentuix is a graphical installer and configurator for Gentoo Linux. A C and GTK 3 wizard guides users through hardware detection, system and desktop choices, localization, storage, Portage settings and plan review. Guided, configurable and expert views share the same settings. [Dokumentacja po polsku](README.pl.md) · [Architecture](docs/architektura.md) · [Feature catalog](docs/katalog.md)

**[Gentuix v0.3.2-dev.28 development preview](https://github.com/vpui/Gentuix/releases/tag/v0.3.2-dev.28)** for testing in VirtualBox. The wizard handles missing swap information and blocks installation if disk usage is uncertain. New LXQt accounts can open the home directory with Super+E.

**Use a dedicated test disk.** Confirming an installation erases the entire selected disk. [Reference VM setup](docs/kreator-instalacja.md)

## What works today

| Area | Verified scope |
| --- | --- |
| Wizard | Eight steps, hardware detection, settings search, JSON draft import and export, plan review, and separate installer language, system locale and regional formats. Polish and English were used during qualification. German is a draft translation under review. |
| Official Gentoo LiveGUI | The wizard runs as a regular user in X11 or XWayland. The public GitHub bootstrap opened the wizard on the official `20261129` amd64 LiveGUI image in VirtualBox. |
| Official Gentoo Minimal | The public GitHub bootstrap opened the wizard from official Minimal `20261129` in a diskless amd64 VirtualBox guest using UEFI and VMSVGA. It assembled the graphics runtime from verified Gentoo downloads and reused the original Minimal ISO. |
| Installation and first boot | Local MATE 1.28.0 on dev.30 passed two disk-only boots and three LightDM logins. LXQt 2.4.0 on dev.28 passed two boots and three SDDM logins. Cinnamon 6.6.9 on dev.27 passed three boots and four LightDM logins. All three used Gentoo Minimal, separate virtual disks, amd64, systemd, UEFI, GPT and ext4. [Results and limitations](docs/kwalifikacja-0.3.md) |
| Safety | The reference worker validates the prepared materials, disk identity and plan approval before writing. Repository tests cover invalid plans, target changes, capacity checks and installation failures. |

[Compatibility and test evidence](docs/kwalifikacja-0.3.md) · [LiveGUI installation walkthrough](docs/kreator-instalacja.md) · [Compact Minimal startup](docs/minimal-compact.md) · [Permissions](docs/uprawnienia.md)

## Getting Gentuix

To preview the wizard, boot the official Gentoo amd64 `20261129T170102Z` image and connect to the internet. **Minimal requires a diskless VM for the command below.** Use its local root console. On LiveGUI, use the desktop terminal as the logged-in user. The command checks the bootstrap against the versioned SHA-256 before running it. The bootstrap verifies the publisher's OpenPGP signature and the selected package.

```sh
b=$(mktemp) && curl --disable -fsSL --proto "=https" --proto-redir "=https" -o "$b" https://github.com/vpui/Gentuix/releases/download/v0.3.2-dev.28/gentoo-bootstrap.sh && printf "%s  %s\n" c193301145988a5e079f0b1ac04f29b235cf76a71be30544a0624e323f7162a9 "$b" | sha256sum -c && bash "$b"; r=$?; [ -z "${b:-}" ] || rm -f -- "$b"; (exit "$r")
```

The public command passed on both images. On Minimal we tested UEFI, VMSVGA without 3D, 3072 MiB RAM, one vCPU, NAT and Secure Boot off. Minimal downloads about 114 MiB from Gentoo mirrors and uses the original ISO. The signed manifest expires on **21 January 2027 at 18:18 UTC**. [Release and test results](https://github.com/vpui/Gentuix/releases/tag/v0.3.2-dev.28) · [Minimal startup details](docs/minimal-compact.md)

For development, build the packages on x86-64 Linux, then follow the LiveGUI or Minimal procedure to transfer and verify the resulting package before running it. Gentuix uses the existing desktop session on LiveGUI. The Minimal package uses a signed recipe to assemble a compatible graphics runtime from Gentoo downloads. [Bootstrap and package verification](docs/bootstrap.md) · [Build requirements](CONTRIBUTING.md)

```sh
make -j2 check check-reference check-ui
make -j2 bundle source-bundle
```

Binary and source archives are written to `dist/`. The graphical test requires Xvfb. Building the compact Minimal package also requires the verified Gentoo input described in its [build procedure](docs/minimal-compact.md).

Local `0.3.2-dev.34` keeps working when Gentoo withdraws pinned binary packages. It builds the [reviewed versions](data/reviewed-packages.json) from source. The published `dev.28` can prepare only the profile without a desktop since the binhost changed in December 2026.

Local `0.3.2-dev.33` adds Intel, AMD and NVIDIA driver profiles and an experimental installation path for physical UEFI machines. Dependency resolution has been checked. An installation on physical hardware is still pending. [Hardware guide, in Polish](docs/sprzet.md)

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

The local `0.3.2-dev.30` wizard installed [MATE 1.28.0](docs/kwalifikacja-0.3.md#mate-1280) on a fresh VirtualBox disk. The [guest tests](tests/mate/README.md) covered the panel, Marco, Caja, Ethernet, audio, screen locking, the GTK file chooser and graphical authorization. Menta made ordinary terminal text hard to read. The `dev.31` dconf defaults fixed the contrast on that guest after another reboot. A fresh installation of `dev.31` remains to be tested.

The local `0.3.2-dev.28` wizard installed [LXQt 2.4.0](docs/kwalifikacja-0.3.md#lxqt-240-i-supere) from Gentoo Minimal in VirtualBox. Super+E opened the home directory in PCManFM-Qt at first login and after reboot. Both disk-only boots passed the file chooser, polkit, network and audio checks.

The local `0.3.2-dev.27` wizard installed [Cinnamon 6.6.9](docs/kwalifikacja-0.3.md#cinnamon-669) from Gentoo Minimal in VirtualBox. Three disk-only boots and four LightDM logins passed with software rendering on X11. Restarting through Cinnamon worked normally. A direct `systemctl reboot` took about 90 seconds to stop the session.

The local `0.3.2-dev.4` console reference was prepared online and installed from the wizard booted on official Gentoo Minimal. It reached a working console from the target disk on the first boot and after a reboot in VirtualBox. The test used a dedicated ext4 workspace and an amd64 UEFI systemd target with GPT and ext4. The local `0.3.2-dev.19` wizard installed KDE Plasma 6.7.6 from official Minimal on a fresh VirtualBox VDI. The system passed three disk-only boots and five SDDM logins to KWin Wayland. Tests covered Dolphin, graphical polkit, screen locking, KDE file and screen sharing portals, Ethernet and PipeWire audio loopback. Portage applied the PipeWire fix during preparation. The local `0.3.2-dev.6` GNOME reference completed the same Minimal-to-VDI path. Two disk-only boots passed GDM login, GNOME Shell with Mutter 50.6 on Wayland, the GNOME file chooser portal, Ethernet and PipeWire playback. The local `0.3.2-dev.7` installed Xfce 4.20 through the same wizard on official Minimal. Two VirtualBox disk-only boots passed LightDM login, Xfwm on X11, polkit authentication, screen locking, GTK portal file selection, Ethernet and PipeWire playback. The profile catalog also tracks Hyprland, Sway and i3. Future qualification covers additional init systems, storage layouts, accessibility and hardware. An optional image will support offline installation for profiles whose packages are included. [1.0 audit and milestones](docs/stabilne-wydanie.md)

[Contributing](CONTRIBUTING.md) · [Release procedure](docs/releases.md) · [Changelog](CHANGELOG.md)

Gentuix code and project documentation are licensed under [GPL-2.0-or-later](LICENSE). The Liberation fonts retain their [SIL Open Font License](assets/OFL.txt). [Third-party materials](THIRD_PARTY.md)
