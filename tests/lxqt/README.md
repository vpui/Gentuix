# LXQt guest acceptance test

Use an isolated VirtualBox guest with the Gentuix LXQt X11 profile, a new empty home for `lxqtqa` (UID 1000, sudo access), AC97 output and a serial port writing to a private host log. Run only on a test VM with the installer media and workspace detached. The probes send non-secret session diagnostics and package hashes through `/dev/ttyS0`, play a 997 Hz tone, open a real file picker and request a logout. Keep the host microphone disabled. The recording uses the output monitor.

Keep the root filesystem UUID from the installer's format log and the SHA-256 of `usr/lib64/pipewire-0.3/libpipewire-module-x11-bell.so` from the prepared root. Both values must come from the same installation. Compare them with the running guest. Using values taken solely from the guest would miss a post-install replacement.

Log in through SDDM. Copy the contents of this directory from the trusted source tree to a new private `~/gentuix-qa` directory in the guest. The checksum list helps detect copying errors. Use a trusted channel for the list itself. Run the tests from QTerminal in the active graphical session. Set `ROOT_UUID` and `MODULE_SHA256` from the two recorded values.

```bash
cd ~/gentuix-qa
sha256sum --strict -c lxqt.sha256
sudo -v
bash lxqt.sh init "${ROOT_UUID:?}" "${MODULE_SHA256:?}"
bash lxqt.sh baseline first
cc -std=gnu17 -O2 -Wall -Wextra tray.c -lX11 $(pkg-config --cflags --libs gio-2.0) -o tray-probe
./tray-probe "$(pgrep -u "$UID" -x lxqt-panel)" "$(pgrep -u "$UID" -x nm-applet)"
pcmanfm-qt "$PWD" &
```

Open the network menu and verify that it shows a wired connection. Check the directory in PCManFM-Qt and close the window. For dev.25 and later, run the shortcut probe from QTerminal on the fresh account, then again after reboot. Press Super+E once when prompted. Verify the home directory opens without an Openbox error, then close it with Alt+F4. The probe checks the vendor and user configuration hashes, private file mode and executable of the newly focused window. It needs xprop and no elevated privileges.

```bash
bash shortcut.sh
```

Run each of the following commands separately.

```bash
bash lxqt.sh file first
bash lxqt.sh polkit first
xscreensaver-command -lock
bash lxqt.sh logout cycle1
```

Select `portal-file.txt` in the native chooser. Confirm that the D-Bus trace reaches the LXQt backend and returns the original bytes. Authenticate only the graphical request for `/usr/bin/id -u`. Check that the locker requires the account password, then unlock and confirm logout. Wait for SDDM and for the old user manager to exit. Log in again, open QTerminal and run the next check.

```bash
cd ~/gentuix-qa
sudo -v
bash lxqt.sh relogin cycle1
```

Restart the VM normally from LXQt. After the next SDDM login, run the last check in QTerminal. The reboot probe compares boot IDs and checks the previous journal. It does not reboot the guest itself.

```bash
cd ~/gentuix-qa
sudo -v
bash lxqt.sh reboot warm1
bash lxqt.sh file warm1
bash lxqt.sh polkit warm1
```

Review the serial log for failed steps, the same root UUID and module digest, different login sessions and PipeWire PIDs after logout, two boot IDs, HTTPS results, portal events and recorded tone windows. Inspect the screenshots for the locker, file manager and tray. Physical audio capture, other graphics hardware and screen sharing need independent tests.
