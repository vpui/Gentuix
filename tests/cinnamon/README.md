# Cinnamon guest acceptance test

Use the installed Gentuix Cinnamon X11 profile in an isolated VirtualBox guest. Record the ext4 root UUID **from the installer format log** before shutting down the live system. Detach both the ISO and the workspace VDI. Boot only the target. Leave NAT and AC97 output enabled and the host microphone disabled.

Sign in through LightDM using the Cinnamon software-rendering session (`cinnamon2d`) and a fresh test home. Open GNOME Terminal as that user. The checks use the active session bus, logind and the user service manager. They need no sudo. The separate polkit check asks the graphical agent to authorize `/usr/bin/id -u`. Keep credentials out of terminal logs.

Copy these files over a trusted channel, preserving the directory layout.

```text
~/gentuix-qa/tests/cinnamon/README.md
~/gentuix-qa/tests/cinnamon/cinnamon.sh
~/gentuix-qa/tests/cinnamon/cinnamon.sha256
~/gentuix-qa/tests/lightdm.sh
~/gentuix-qa/tests/lxqt/audio.py
~/gentuix-qa/tests/lxqt/portal.c
```

Check the manifest against the trusted source tree. Set `ROOT_UUID` to the recorded value and run the baseline once.

```bash
cd ~/gentuix-qa/tests/cinnamon
sha256sum --strict -c cinnamon.sha256
bash cinnamon.sh baseline "${ROOT_UUID:?}"
nemo "$HOME/.gentuix-cinnamon-qa" &
```

Verify that Nemo shows `portal-file.txt` and that the Cinnamon network menu shows a connected Ethernet adapter. Gentoo may replace the `cinnamon-session` launcher with `/usr/libexec/cinnamon-session-binary --session cinnamon2d`. The probe accepts both forms and independently verifies the selected session and the active LightDM login. The baseline checks the LightDM session, root filesystem, NetworkManager, HTTPS, portal settings, PipeWire and WirePlumber. It plays a 997 Hz tone and measures the output monitor. The test stores its fixture and baseline identifiers in `~/.gentuix-cinnamon-qa`. Use a fresh home for a new run.

Run each interactive step separately.

```bash
bash cinnamon.sh file
bash cinnamon.sh polkit
cinnamon-screensaver-command --lock
```

Select `portal-file.txt` from the directory opened by the chooser. The shared probe uses the title “Gentuix portal QA”. The script checks the URI and file bytes and reports which backend received the request, XApp or GTK. The compiler, `pkg-config`, GIO headers and `dbus-monitor` must be available. Verify the graphical polkit prompt visually. A cached authorization alone does not demonstrate a working prompt. Confirm that the screen lock requires authentication and unlock it.

Log out from the Cinnamon menu, wait for the user service manager to exit, then sign in again through LightDM. Open a new GNOME Terminal.

```bash
cd ~/gentuix-qa/tests/cinnamon
bash cinnamon.sh relogin
```

Check that the login session and PipeWire PID changed during the same boot. Request a restart from the Cinnamon menu or run `cinnamon-session-quit --reboot` and confirm in the dialog. Log back in and repeat the interactive checks. Record any delay before the boot loader appears. Treat a direct `systemctl reboot` from the active session as a separate trial. If shutdown stalls, inspect the previous boot with `journalctl -b -1 -u "session-${old_session}.scope"` using the session ID recorded just before that restart.

```bash
cd ~/gentuix-qa/tests/cinnamon
bash cinnamon.sh reboot
bash cinnamon.sh file
bash cinnamon.sh polkit
```

Keep the output from every step, including each `QA_STEP_OK`, the root UUID, boot IDs and session IDs. The reboot must change the boot ID and preserve the original root and test file. Record visual results for Nemo, the network menu, authentication and the screen lock separately. The probes do not log out, reboot, inspect privileged journals or write to a serial port.
