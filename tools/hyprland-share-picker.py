#!/usr/bin/python3
"""Interactive monitor picker for XDPH 1.5.0 on the VMSVGA reference profile."""

import os
import re
import subprocess
import sys


OUTPUT = re.compile(r"([0-9]{1,2}):([A-Za-z0-9_.-]{1,63}):-?[0-9]+:-?[0-9]+:([0-9]{1,5}):([0-9]{1,5})")


def monitor_choices(outputs):
    if not outputs.endswith(";") or len(outputs) > 8192:
        return {}
    monitors = {}
    for output in outputs[:-1].split(";"):
        match = OUTPUT.fullmatch(output)
        if not match:
            return {}
        length, connector, width, height = match.groups()
        if int(length) != len(connector) or not int(width) or not int(height) or connector in monitors:
            return {}
        monitors[connector] = f"{connector} ({width} x {height})"
    return monitors


def main():
    monitors = monitor_choices(os.environ.get("XDPH_OUTPUT_SHARING_LIST", ""))
    if not monitors or not os.environ.get("WAYLAND_DISPLAY"):
        return 1
    try:
        result = subprocess.run(
            ["/usr/bin/rofi", "-no-config", "-dmenu", "-no-custom", "-no-auto-select",
             "-format", "i", "-p", "Share a monitor"],
            input="\n".join(monitors.values()) + "\n", text=True, stdout=subprocess.PIPE,
            timeout=90, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return 1
    index = result.stdout.strip()
    if result.returncode != 0 or not re.fullmatch(r"[0-9]{1,3}", index) or int(index) >= len(monitors):
        return 1
    print("[SELECTION]/screen:" + list(monitors)[int(index)])
    return 0


if __name__ == "__main__":
    sys.exit(main())
