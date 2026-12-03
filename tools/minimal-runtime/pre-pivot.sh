#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Sourced by dracut once the Minimal live overlay has been mounted.
install_gentoo_compact() {
    local stage=/gentoo-compact-stage
    test -d "$stage/gui/root" &&
        mkdir -p "$NEWROOT/opt" "$NEWROOT/usr/lib/modules" "$NEWROOT/etc/local.d" &&
        cp -a "$stage/modules/." "$NEWROOT/usr/lib/modules/" &&
        cp -a "$stage/gui" "$NEWROOT/opt/gentoo-compact" &&
        cp -a "$stage/start-local" "$NEWROOT/etc/local.d/gentoo-compact.start" &&
        rm -rf -- "$stage"
}
install_gentoo_compact || warn 'Gentoo Installer compact runtime could not be staged. Use the Minimal console.'
unset -f install_gentoo_compact
