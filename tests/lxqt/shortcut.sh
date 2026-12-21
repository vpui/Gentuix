#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Run in QTerminal. Confirm that the shortcut activates the real file manager.
set -euo pipefail
export LC_ALL=C
[[ $UID != 0 && ${XDG_SESSION_TYPE:-} == x11 && -n ${DISPLAY:-} ]]
pgrep -u "$UID" -x openbox >/dev/null
stock=/etc/xdg/openbox/rc.xml
config="$HOME/.config/openbox/rc.xml"
[[ -O $config && ! -L $config && $(stat -c %a "$config") == 600 ]]
printf '%s  %s\n' '506a6decede8ea916462d2bae63ac572e1beca6626666cf3f220a8f2a7b07e2a' "$stock" \
    '8b3a91d721c1d72a4c97c4f166a836744f8a239c755f58b64dadec9458f450c2' "$config" | sha256sum --strict -c
echo 'Press Super+E within 20 seconds and leave the file manager focused.'
for ((n=0; n<80; ++n)); do
    win=$(xprop -root _NET_ACTIVE_WINDOW | awk '{print $NF}')
    if [[ $win =~ ^0x[0-9a-fA-F]+$ && $win != 0x0 ]]; then
        pid=$(xprop -id "$win" _NET_WM_PID 2>/dev/null | awk '{print $NF}') || pid=
        if [[ $pid =~ ^[1-9][0-9]*$ && -O /proc/$pid && /proc/$pid/exe -ef /usr/bin/pcmanfm-qt ]]; then
            echo "PASS focused PCManFM-Qt window=$win pid=$pid"
            exit 0
        fi
    fi
    sleep 0.25
done
echo 'FAIL PCManFM-Qt did not get focus' >&2
exit 1
