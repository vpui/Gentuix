# Changelog

## Development

- Local `0.3.2-dev.41` adds Hyprland for Intel and AMD graphics. It uses the graphics card instead of the software renderer, installs firmware and Intel microcode, and adds volume, microphone and brightness keys, a battery and volume indicator, touchpad workspace gestures and Bluetooth. NVIDIA is not supported in this profile. A GitHub runner prepared and installed it, and the system booted in QEMU: 13 session checks passed and no service failed. No physical computer has been tested yet. [Results](docs/sprzet.md#hyprland-z-profilem-intel-i-amd)
- The wizard now prepares Hyprland online like every other desktop. It fetches the pinned recipes and upstream archives, checks them against the audited hashes and needs no manually assembled material.
- `./gentoo-installer --live-install` starts an installation on a real computer from Gentoo LiveGUI. It lists the disks with their contents, prepares the workspace disk, starts the worker and opens the wizard. A disk with Windows needs a separate confirmation, and the worker refuses it without `--erase-windows`. External USB disks can now be the target. In QEMU, Gentoo with Xfce was installed on a USB disk and started from that disk alone. [Laptop guide](docs/instalacja-na-laptopie.md)
- Every Hyprland profile uses the GTK authentication agent and the Rofi screen picker, because the original Qt ones crashed in the reference VM.
- Local `0.3.2-dev.40` installs the foot terminal under its new Gentoo name, `gui-terms/foot`. The pinned tree no longer has `gui-apps/foot`, so preparing Hyprland stopped before any package was built. The weekly package survey now also resolves the official packages of the Hyprland recipe: 160 signed binaries and 21 source builds on 29 December 2026. All 191 packages were then prepared from official Minimal `20261220` in VirtualBox. The wizard installed Hyprland on an empty disk, and the system booted from that disk alone. The session probe passed all 13 checks with no failed services. [Results](docs/hyprland-vm.md#powtórzenie-na-grudniowym-drzewie)
- Local `0.3.2-dev.39` signs every copy of the kernel for Secure Boot. dev.38 left `/boot/kernel-*` and the image in `/usr/src` unsigned, so a menu made by `grub-mkconfig` could point to a kernel that shim rejects. In QEMU a reinstalled kernel kept its signature, and the system started from the generated menu with Secure Boot on. [Updates](docs/rozruch-i-szyfrowanie.md#aktualizacje)
- Local `0.3.2-dev.38` adds three choices to the wizard: LUKS2 encryption of the system partition, BIOS boot, and Secure Boot through the signed shim. The plan names the extra partitions and steps, and the C gate checks them against the boot mode of the running computer. A plan without the requested encryption never reaches the approval form. [Guide and results](docs/rozruch-i-szyfrowanie.md)
- A real Gentoo with Xfce was installed three times on an emulated computer with an NVMe disk: UEFI with encryption and active Secure Boot, BIOS with encryption, and plain UEFI. Each installation booted from that disk alone to LightDM with no failed services. Encryption from the official LiveGUI and any physical computer are still untested.
- Hardware profiles now contain cryptsetup 2.8.8 and shim 16.1_p7. Gentoo masks shim 16.1_p8 because its vendor withdrew it. Systems prepared for hardware profiles by earlier versions stay in the workspace and are not reused.
- The Hyprland recipe follows sdbus-c++ 2.4.0, because the pinned Gentoo tree no longer has 2.3.1.
- Local `0.3.2-dev.37` keeps a prepared plan open for 12 hours. Earlier builds dropped it after 20 minutes without telling the window, so approving it later ended in a message about a lost connection. The window now reports an expired plan or a stopped worker at once and says that nothing was written to the disk.
- Local `0.3.2-dev.36` installed KDE Plasma from official Minimal `20261220` on an empty VirtualBox disk. The runtime was assembled over the network, and the Polish wizard opened after kexec. The system booted from that disk alone, and the Wayland session showed the panel and wallpaper. No system or user service failed. [Results](docs/sprzet.md#wersje-gentoo-z-grudnia-2026)
- Local `0.3.2-dev.36` moves every profile to the stage3 of 20 December 2026 and to one Gentoo tree, `f5a036f` of 27 December. The kernel is 6.18.68, GNOME 50.5, NVIDIA 580.196.11 and 595.112.13, and Intel microcode 20261110. Source builds for Plasma in a virtual machine drop from 106 to 12, and GNOME no longer builds WebKitGTK.
- The Minimal graphics recipe uses the official LiveGUI of 20 December 2026. The bootstrap and kexec helper also accept Minimal `20261220` with kernel 6.18.68. In QEMU that image assembled the runtime from a LiveGUI disc in the second optical drive and switched kernels without a network.
- Xfce from these builds booted from an emulated NVMe disk with no failed services. Plasma installed, booted and opened a Wayland session, but its wallpaper and panel did not appear on the emulated computer without a graphics card. They appear in VirtualBox. [Results](docs/sprzet.md#wersje-gentoo-z-grudnia-2026)
- PipeWire 1.6.12 contains the X11 logout fix, so Plasma and LXQt use the signed binary instead of a patched build.
- Prepared systems now carry the tree revision in their file name. Systems prepared by earlier versions stay in the workspace and are not reused. Hyprland material needs a new preparation on this tree.
- `tools/survey-packages.py --write` reviews the source and binary plans together, because an alternative dependency can differ between them. A refused plan prints Portage's explanation.
- Prepared complete Gentoo systems with Xfce for the open driver profile and the NVIDIA 580 branch. The open profile, used for Intel graphics, booted from an emulated NVMe disk and loaded the Intel graphics, Wi-Fi, Bluetooth and sound modules. No physical Intel or NVIDIA device has been tested. [Results](docs/sprzet.md#profil-intel-i-gałąź-nvidia-580)
- Local `0.3.2-dev.35` selects the NVIDIA branch from the device list published by NVIDIA. A card missing from that list, such as one newer than the driver, is refused for the proprietary driver and keeps the open one. Earlier builds gave it the 595 driver, which blocks nouveau and would have left the computer without a display.
- Local `0.3.2-dev.35` copies the reviewed package list into the Minimal runtime. The dev.34 Minimal package lacked it, so preparation from Minimal stopped before any disk change.
- Local `0.3.2-dev.34` keeps working after Gentoo withdraws binary packages. On 27 December 2026 the binhost no longer had nghttp2 1.70.0 or parted 3.7, and every graphical profile stopped before preparation, including the published dev.28. `data/reviewed-packages.json` now lists every version selected by the pinned trees. Portage builds a listed version from source when its signed binary is gone and still refuses any other version. Builds use one compiler job per 2 GiB of RAM.
- Local `0.3.2-dev.34` prepared a complete Gentoo system with Xfce and the NVIDIA 595 driver, including the kernel modules. The worker installed it on an emulated UEFI computer with an NVMe disk. It booted twice from that disk to LightDM, and the Xfce session opened with no failed services. A physical NVIDIA card has not been tested. [Results](docs/sprzet.md#gentoo-z-xfce-i-sterownikiem-nvidia-595)
- Added `tools/survey-packages.py`, which resolves all profiles in the pinned stage3 without installing packages. A weekly workflow compares the result with the live binhost.
- Local `0.3.2-dev.33` adds graphics driver profiles for Intel, AMD and NVIDIA. The wizard offers open drivers or the proprietary NVIDIA driver, and the worker picks the 580 or 595 branch from the PCI ID. Hardware profiles add firmware and Intel microcode, use the real GPU and accept licenses per package. Portage resolved every desktop with each profile on the pinned trees. No physical installation has been performed yet. [Hardware guide](docs/sprzet.md)
- Local `0.3.2-dev.33` adds the experimental `--physical-machine` worker option for x86-64 UEFI computers. It accepts a LiveGUI written to USB and protects that whole disk. NVMe drives identified by EUI or NQN data no longer fail the target comparison. The worker installed a stand-in system on an emulated UEFI computer with an NVMe disk and USB live media, and it booted from that disk alone.
- Local `0.3.2-dev.32` waits up to 10 seconds for udev to report the disk serial number or WWN. After one kexec the by-id link existed before the serial number, and the worker refused the disk. A disk without an identifier is still refused. A VM boot with this change is pending.
- Local `0.3.2-dev.32` assembles the Minimal graphics runtime from the original LiveGUI ISO when it is attached to a second optical drive. Every range is still checked against the signed recipe. The stage3 download also tries a third mirror, and the wizard explains how to continue once Gentoo withdraws a pinned build.
- Added `tools/check-pins.py` and a weekly workflow that report pinned Gentoo builds that are missing or older than 28 days.

- Local `0.3.2-dev.31` sets readable, user-editable MATE Terminal colors under Menta. The generated dconf defaults passed a further disk-only boot on the installed dev.30 guest. A fresh installation of dev.31 is still pending.
- Local `0.3.2-dev.30` installed MATE 1.28.0 from Gentoo Minimal on a blank VirtualBox disk. Two disk-only boots and three LightDM logins passed. Checks covered the panel, Caja, Marco, wired networking, audio, the GTK file chooser, polkit and screen locking.

- Local `0.3.2-dev.30` permits three more source builds in the MATE profile after the dev.29 plan stopped before disk approval. GTK 4.22.5-r1, nghttp2 1.70.0 and Marco 1.28.1-r2 matched the pinned Gentoo tree. Regression tests reject other revisions and repositories.

- Local `0.3.2-dev.29` requires MATE Panel 1.28.7 with X11 support in the package plan. Before disk approval the worker checks the panel in the prepared archive. Tests cover missing, duplicate, empty, inaccessible and non-regular entries.
- Added [MATE session checks](tests/mate/README.md) and shared the LightDM, audio and portal checks with Cinnamon. Offline tests exercise both profiles.

- Local `0.3.2-dev.28` installed LXQt 2.4.0 from Minimal on an empty VirtualBox disk. Super+E opened the home directory in PCManFM-Qt on the new account and after reboot. Two disk-only boots and three SDDM logins passed.
- Local `0.3.2-dev.28` allows 11 additional source builds for the pinned amd64 LXQt plan. Tests cover each exact Gentoo version, reject other revisions and repositories, and check that the exception stays local to LXQt.

- Local `0.3.2-dev.27` installed Cinnamon 6.6.9 from Minimal after revalidating the prepared archive. Three disk-only boots and four LightDM logins passed in VirtualBox. A direct `systemctl reboot` took about 90 seconds to stop the session. Restarting through Cinnamon completed normally. The guest probe now recognizes Gentoo's libexec session manager.
- Local `0.3.2-dev.27` allows the Cinnamon profile to build `dev-python/fastjsonschema-2.22.2::gentoo` when Portage cannot select the previous binary. Other revisions and profiles still require independent review. The GTK test now exercises review and reselection for every desktop profile.

- Local `0.3.2-dev.26` fixes a wizard crash when the swap inventory is missing or empty. The disk stays unavailable for installation when the kernel inventory is incomplete. A valid header with no swaps is accepted. Added disk usage and plan validation regression tests.

- Local `0.3.2-dev.25` prepares a private LXQt Openbox template so Super+E launches PCManFM-Qt. The worker checks its digest and mode before disk approval. Existing LXQt material stays separate. The shortcut passed a disk-only restart on a test copy of dev.24. The fresh account check passed in dev.28.
- Minimal checks workspace UUID uniqueness in automatic and explicit selection, then repeats the device checks before mounting. MATE plans and archives require the NetworkManager applet. Added Cinnamon guest probes and shared the file chooser and audio tests with LXQt.

- The local `0.3.2-dev.24` worker creates readable system desktop configuration directories under a restrictive umask. The previous LXQt trial installed a readable portal configuration inside a directory accessible only to root. The fix preserves existing directory modes and private user templates. Regression tests also reject redirected parent directories.
- In `0.3.2-dev.23`, the LXQt X11 profile builds the panel with XEmbed tray, StatusNotifier and volume controls for the selected NetworkManager applet and PipeWire. The plan checks the panel, applet and power management. This version pinned the Breeze icon fallback to 6.31.0.

- The local `0.3.2-dev.21` preparation checks Portage USE and USE_EXPAND settings, package origin, slot and binary build identity again before the offline merge. The wizard reports downloading, offline comparison, package installation and initramfs creation as separate steps. These changes do not modify the signed Plasma trial.

- The local `0.3.2-dev.20` worker checks the ext4 workspace superblock before preparing or reusing an installation plan. A filesystem marked with errors needs an offline check. The signed `.19` QA package completed a fresh Plasma installation from Minimal with the PipeWire fix applied during preparation. Three disk-only boots, two logout cycles and five SDDM logins passed in VirtualBox.

- Extended the local KDE Plasma 6.7.6 checks to Dolphin, graphical polkit, locking and unlocking, screen sharing, audio loopback and relogin.
- Backported the upstream PipeWire X11 bell logout fix to the pinned Plasma and LXQt package. The plan requires the patched source build and records the upstream revision and SHA-256. The Portage binary exclusion uses the package name and the package list pins the patched release.
- Added a separate OpenRC stage3 pin to the shared source verifier. The signature, image size and hashes passed verification for the pinned OpenRC archive. OpenRC installation remains pending.
- Added explicit workspace selection by the unique `GENTUIX_WORK` ext4 label and verified that its UUID survives the Minimal runtime transition.
- Added PCI graphics adapter and driver enumeration and the LXQt X11/Openbox reference candidate. The wizard installed LXQt from official Minimal and passed two disk-only logins in VirtualBox, graphical polkit, audio loopback and screen locking. The native LXQt portal and patched PipeWire passed relogin checks with the fixes applied to the installed test VDI.
- Added the MATE X11/Marco reference candidate. It shares the LightDM, audio, networking and polkit configuration with the Xfce reference. The disk-only qualification is pending.
- Added the Cinnamon X11 reference candidate with software rendering, XApp/GTK portals and the built-in NetworkManager agent.
- Added the i3 X11 reference candidate with LightDM, Thunar, dmenu, i3lock and shared PipeWire, polkit and network setup. Disk boot and session qualification are pending.
- Added progress messages for verifying and extracting the base files and for archiving the prepared system.
- Configured the LXQt file chooser in the first system XDG config directory used by Gentoo's LXQt session. This lets the portal find the preference before the session exports its desktop name.
- Included the PipeWire patch and its license in the Minimal preparation runtime. Allowed the pinned Plasma profile to compile stable Ki18n 6.31.0 when the matching binary has rotated off the binhost.
- Installed Plasma 6.7.6 with `0.3.2-dev.17` from official Gentoo Minimal on an empty VirtualBox VDI. The first boot and a disk-only restart passed SDDM, Wayland, KDE file selection and screen sharing, graphical polkit, Ethernet and AC97 audio loopback.
- Made the pinned X11 bell patch readable by the Portage build user for Plasma and LXQt. The executor checks access before compiling and rejects older images with inaccessible patch files. The cache uses a new manifest name for both profiles.
- Added an experimental OpenRC console path with its own signed stage3, Portage profile, verified boot inputs and dhcpcd service. The plan gate rejects mismatched init and stage3 combinations. VM boot qualification is pending.
- Extended reference settings with German locale and keymaps, independent regional formats and up to three distinct graphical keyboard layouts.
- Detected and displayed logical and physical disk sector sizes. A geometry change invalidates the previously selected disk.
- Allowed Plasma to build the exact stable Breeze Icons version after its matching signed binary rotated off the binhost. The resolver reports all unreviewed source transactions together.

- Added the local `0.3.2-dev.7` Xfce 4.20 reference. The shared wizard and executor installed it from official Gentoo Minimal onto a separate VirtualBox VDI. Two disk-only boots passed LightDM login, Xfwm on X11, a polkit prompt, PAM screen locking, GTK portal file selection, Ethernet and PipeWire playback.
- Added the local `0.3.2-dev.6` GNOME reference profile. The shared wizard and executor installed it from official Gentoo Minimal onto a separate VirtualBox VDI. Two disk-only boots passed GDM login, GNOME Shell with Mutter on Wayland, GNOME portal file selection, Ethernet and PipeWire playback.
- Added a KDE Plasma 6.7.6 reference candidate in `0.3.2-dev.5` using the existing wizard and executor. The pinned Gentoo Plasma profile completed installation from the official Minimal ISO onto a separate VirtualBox VDI. Two disk-only boots passed SDDM login, KWin Wayland, KDE portal file selection, Ethernet and PipeWire playback.
- Added `0.3.2-dev.4` console preparation from the wizard. The worker acquires and verifies its pinned Gentoo materials and reuses a private cache on the dedicated workspace volume.
- Added the experimental `--minimal-console` launch mode, separate preparation progress and regression coverage for source verification and the console approval boundary.
- Improved diagnostics for mirror failures and kept the download timeout proportional to artifact size.
- Fixed the plural fallback so that a missing translated form uses both the English rules and the English text. Added a test with an external right-to-left UTF-8 catalogue.
- Kept the workspace's local Portage trust anchor and unfinished keyrings out of newly prepared system archives.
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
