#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Run in a terminal in the installed guest.
set -eEuo pipefail
umask 077
cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")"
sha256sum --strict --quiet -c cinnamon.sha256
source ../lightdm.sh
run_probe cinnamon "$@"
