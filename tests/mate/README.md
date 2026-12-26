# MATE guest acceptance test

Use the installed Gentuix MATE profile in an isolated VirtualBox guest. Record the ext4 root UUID **from the installer format log**. Shut down the live system, detach the ISO and workspace VDI and boot from the target alone. Leave NAT and AC97 output enabled. Keep the host microphone disabled.

Sign in to the MATE X11 session through LightDM with a fresh test account. Use MATE Terminal as that user. The probes need no sudo. Copy the following files from the trusted source tree to a private directory in the guest, preserving their layout.

```text
~/gentuix-qa/tests/mate/mate.sh
~/gentuix-qa/tests/mate/mate.sha256
~/gentuix-qa/tests/lightdm.sh
~/gentuix-qa/tests/lxqt/audio.py
~/gentuix-qa/tests/lxqt/portal.c
```

Check the manifest against the trusted source and set `ROOT_UUID` to the recorded value. Run the baseline once.

```bash
cd ~/gentuix-qa/tests/mate
sha256sum --strict -c mate.sha256
bash mate.sh baseline "${ROOT_UUID:?}"
caja "$HOME/.gentuix-mate-qa" &
```

The baseline checks the active LightDM login, MATE session manager, Marco, panel, network applet, wired connection, HTTPS, GTK portal settings and audio services. It plays a 997 Hz tone and measures the output monitor. It saves the root UUID, boot ID, session ID and PipeWire PID with the test file in `~/.gentuix-mate-qa`. Use a fresh home for a new baseline.

Check that Caja lists `portal-file.txt`. Verify that the network icon on the panel opens a menu with a connected wired interface. Confirm that the sound controls show the playback device. Record these observations separately.

Run each interactive step separately.

```bash
bash mate.sh file
bash mate.sh polkit
mate-screensaver-command --lock
```

Select `portal-file.txt` in the folder opened by the “Gentuix portal QA” chooser. The probe checks the URI, file bytes and a single GTK FileChooser request on the session bus. It needs a C compiler, `pkg-config`, GIO headers and `dbus-monitor`. For polkit, confirm the MATE graphical prompt for `/usr/bin/id -u` visually. Cached authorization alone cannot confirm a prompt. Keep passwords out of logs. Verify that unlocking requires the account password.

Log out from the MATE menu, wait for the user service manager to exit, sign in again and open MATE Terminal.

```bash
cd ~/gentuix-qa/tests/mate
bash mate.sh relogin
```

Check for a different login session and PipeWire PID during the same boot. Restart through the MATE menu, sign in and repeat the interactive tests.

```bash
cd ~/gentuix-qa/tests/mate
bash mate.sh reboot
bash mate.sh file
bash mate.sh polkit
```

Keep each `QA_STEP_OK mate` line and the reported identifiers. The reboot must change the boot ID while preserving the original root and test file. The probes never request logout or restart.

For dev.31 and later, open a normal MATE Terminal with the default profile and Menta theme on a new account. Check that plain output and the colored shell prompt remain readable after reboot. Run these commands without a custom `DCONF_PROFILE`.

```bash
schema=org.mate.terminal.profile:/org/mate/terminal/profiles/default/
for key in use-theme-colors foreground-color background-color; do
    gsettings get "$schema" "$key"
    gsettings writable "$schema" "$key"
done
printf 'Gentuix MATE 0123456789\n'
```

Expect theme colors to be disabled, foreground `#EEEEEC`, background `#1E1E1E` and all three keys writable. GSettings may expand each two-digit color component to four digits. Existing user preferences take precedence.

From the development checkout, `bash tests/mate/offline.sh` exercises login, process, authorization, transition and portal checks with synthetic inputs. It does not qualify a real installation.
