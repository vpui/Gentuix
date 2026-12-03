# Gentuix

Gentuix is a graphical installer and configurator for Gentoo Linux. A C and GTK 3 wizard guides users through hardware detection, system and desktop choices, localization, storage, Portage settings and plan review. Guided, configurable and expert views share the same settings. [Dokumentacja po polsku](README.pl.md) · [Architecture](docs/architektura.md) · [Feature catalog](docs/katalog.md)

**Development version `0.3.2-dev.1`.** Test on dedicated virtual disks. Installation from the wizard is available for a specific Hyprland reference configuration. Each platform and profile is qualified separately.

## What works today

| Area | Verified scope |
| --- | --- |
| Wizard | Eight steps, hardware detection, settings search, JSON draft import and export, plan review, and separate installer language, system locale and regional formats. Polish and English were used during qualification. German is a draft translation under review. |
| Official Gentoo LiveGUI | The wizard runs as a regular user in X11 or XWayland. HTTPS bootstrap and reuse of a previously downloaded bundle were checked on the `20260913` amd64 image in VirtualBox. |
| Official Gentoo Minimal | Automatic GTK startup was verified on `20261101` and `20261129` in diskless amd64 VirtualBox guests using UEFI and VMSVGA. The bootstrap was tested over HTTPS on `20261101`. This path loads a compact graphics runtime and mounts the original Minimal image again. |
| Installation and first boot | A reference installation from LiveGUI boots from a dedicated VDI and reaches Hyprland via SDDM and UWSM. The qualified configuration uses amd64, glibc, systemd, UEFI, GPT and ext4. The separately tested console reference can boot a Gentoo base system. |
| Safety | The reference worker validates the prepared materials, disk identity and plan approval before writing. Repository tests cover invalid plans, target changes, capacity checks and installation failures. |

[Compatibility and test evidence](docs/kwalifikacja-0.3.md) · [LiveGUI installation walkthrough](docs/kreator-instalacja.md) · [Compact Minimal startup](docs/minimal-compact.md) · [Permissions](docs/uprawnienia.md)

## Getting Gentuix

[GitHub Releases](https://github.com/vpui/Gentuix/releases) is the Gentuix release channel. The public bootstrap command is pending a release signed with the production key and a successful download test on both official Gentoo images.

For development, build the packages on x86-64 Linux, then follow the LiveGUI or Minimal procedure to transfer and verify the resulting package before running it. Gentuix uses the existing desktop session on LiveGUI. The compact Minimal package supplies a kernel, initramfs and graphics runtime for the tested VM configuration. [Bootstrap and package verification](docs/bootstrap.md) · [Build requirements](CONTRIBUTING.md)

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
