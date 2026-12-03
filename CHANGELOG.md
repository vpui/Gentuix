# Changelog

## Development

- Adopted the Gentuix name and the official `vpui/Gentuix` repository for source, documentation and distribution.
- Added GitHub Actions for Linux tests and reproducible packages, and staging for signed GitHub Releases.

## 0.3.2-dev.2

- The Minimal package describes a compact graphics runtime with a signed recipe. The bootstrap assembles it from verified Gentoo ISO ranges over HTTPS and uses the existing Minimal medium.
- The Minimal recipe and LiveGUI packages contain the same Gentuix wizard. Release staging checks for the recipe before publishing a Minimal bundle.

## 0.3.2-dev.1

- The same GTK wizard runs on LiveGUI and through the compact runtime on selected official Minimal images in VirtualBox.
- Added a bootstrap that verifies the publisher signature and package integrity, then starts the appropriate wizard. Online startup was tested against a local QA HTTPS server. A previously downloaded release bundle can also start the wizard.
- Fixed resolver updates after reconnecting the virtual network and made translated installation summaries validate their named fields before approval.
- Continued qualification of Hyprland as the first graphical reference profile. See the [earlier qualification reports](docs/kwalifikacja-0.3.md) for the exact configurations.
