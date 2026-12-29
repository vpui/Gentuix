#!/usr/bin/env python3
"""Print a candidate Hyprland 0.57.2 Lua config for the systemd profile."""

import argparse
import json
import re
from decimal import Decimal
from typing import NamedTuple


CANDIDATE_CPV = "gui-wm/hyprland-0.57.2"
DEVICE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
EXPLICIT_MODE = re.compile(r"([1-9][0-9]{1,4})x([1-9][0-9]{1,4})@([1-9][0-9]{0,3}(?:\.[0-9]{1,5})?)")
POSITION = re.compile(r"-?[0-9]{1,5}x-?[0-9]{1,5}")
NUMBER = re.compile(r"-?[0-9]{1,2}(?:\.[0-9]{1,4})?")
XKB_LAYOUT = re.compile(r"[a-z0-9_]{1,32}")
XKB_VARIANT = re.compile(r"[A-Za-z0-9_-]{0,40}")
XKB_OPTION = re.compile(r"[A-Za-z0-9_-]+(?::[A-Za-z0-9_-]+)?")


class Monitor(NamedTuple):
    output: str
    mode: str
    position: str
    scale: Decimal


def matched_number(value, lower, upper):
    if not NUMBER.fullmatch(value):
        raise ValueError(f"Nieprawidłowa liczba: {value}")
    number = Decimal(value)
    if not lower <= number <= upper:
        raise ValueError(f"Wartość {value} poza zakresem od {lower} do {upper}.")
    return number


def parse_monitor(value):
    fields = value.split(",")
    if len(fields) != 4:
        raise argparse.ArgumentTypeError("Użyj wyjście,tryb,pozycja,skala.")
    output, mode, position, scale = fields
    modespec = EXPLICIT_MODE.fullmatch(mode)
    if not DEVICE_NAME.fullmatch(output) or (
        mode != "preferred" and not modespec
    ) or (
        position != "auto" and not POSITION.fullmatch(position)
    ):
        raise argparse.ArgumentTypeError("Nieprawidłowe wyjście, tryb lub pozycja monitora.")
    try:
        factor = matched_number(scale, Decimal("0.5"), Decimal(4))
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
    if modespec and any(Decimal(modespec.group(i)) % factor for i in (1, 2)):
        raise argparse.ArgumentTypeError("Skala musi dzielić wymiary trybu na pełne piksele.")
    return Monitor(output, mode, position, factor)


def lua_monitor(monitor):
    return (
        "hl.monitor({ "
        f"output = {json.dumps(monitor.output)}, mode = {json.dumps(monitor.mode)}, "
        f"position = {json.dumps(monitor.position)}, scale = {monitor.scale:f} "
        "})"
    )


# XF86 keys of a laptop or keyboard. They also work while the screen is locked.
HARDWARE_KEYS = """local held = { locked = true, repeating = true }
hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("/usr/bin/wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+"), held)
hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("/usr/bin/wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"), held)
hl.bind("XF86AudioMute", hl.dsp.exec_cmd("/usr/bin/wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"), { locked = true })
hl.bind("XF86AudioMicMute", hl.dsp.exec_cmd("/usr/bin/wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"), { locked = true })
hl.bind("XF86MonBrightnessUp", hl.dsp.exec_cmd("/usr/bin/light -A 5"), held)
hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("/usr/bin/light -N 1 && /usr/bin/light -U 5"), held)
hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })
"""


def render(monitors, layouts, variants, options, natural_scroll, speed, *, systemd_services=False, hardware=False):
    fallback = Monitor("", "preferred", "auto", Decimal(1))
    default = lua_monitor(fallback)
    if hardware:
        default = default.replace("scale = 1 ", 'scale = "auto" ')
    monitors_lua = "\n".join((default, *(lua_monitor(monitor) for monitor in monitors)))
    terminal = "foot"
    launcher = "rofi -show drun"
    lock = "hyprlock"
    guide = ""
    if systemd_services:
        terminal = "/usr/bin/uwsm app -- /usr/bin/foot"
        launcher = "/usr/bin/uwsm app -- /usr/bin/rofi -show drun"
        lock = "/usr/bin/systemctl --user start gentoo-hyprland-lock.service"
        guide_command = (
            "/usr/bin/uwsm app -- /usr/bin/foot --hold /usr/bin/cat "
            "/usr/share/gentoo-installer/hyprland-first-start.txt"
        )
        guide = f'hl.bind(mod .. " + F1", hl.dsp.exec_cmd({json.dumps(guide_command)}))\n'
    return f"""-- Gentoo Installer test config · Hyprland 0.57.2 / systemd + UWSM
-- Session services and environment originate from the selected init adapter.

{monitors_lua}

hl.config({{
    input = {{
        kb_layout = {json.dumps(layouts)},
        kb_variant = {json.dumps(variants)},
        kb_options = {json.dumps(options)},
        sensitivity = {speed:f},
        touchpad = {{ natural_scroll = {str(natural_scroll).lower()} }},
    }},
    misc = {{ force_default_wallpaper = 0, disable_hyprland_logo = true }},
}})

local mod = "SUPER"
hl.bind(mod .. " + Return", hl.dsp.exec_cmd({json.dumps(terminal)}))
hl.bind(mod .. " + R", hl.dsp.exec_cmd({json.dumps(launcher)}))
hl.bind(mod .. " + Q", hl.dsp.window.close())
hl.bind(mod .. " + L", hl.dsp.exec_cmd({json.dumps(lock)}))
hl.bind(mod .. " + SHIFT + E", hl.dsp.exec_cmd("uwsm stop"))
{guide}{HARDWARE_KEYS if hardware else ""}for _, direction in ipairs({{"left", "right", "up", "down"}}) do
    hl.bind(mod .. " + " .. direction, hl.dsp.focus({{ direction = direction }}))
end
for workspace = 1, 9 do
    hl.bind(mod .. " + " .. workspace, hl.dsp.focus({{ workspace = workspace }}))
    hl.bind(mod .. " + SHIFT + " .. workspace, hl.dsp.window.move({{ workspace = workspace }}))
end
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-cpv", required=True, help="wynik portageq best_version dla zainstalowanego kompozytora")
    parser.add_argument(
        "--monitor", type=parse_monitor, action="append", default=[],
        metavar="WYJŚCIE,TRYB,POZYCJA,SKALA",
    )
    parser.add_argument("--xkb-layouts", default="us")
    parser.add_argument("--xkb-variants", default="")
    parser.add_argument("--xkb-options", default="")
    parser.add_argument("--natural-scroll", action="store_true")
    parser.add_argument("--pointer-speed", default="0")
    parser.add_argument("--systemd-services", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--hardware", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.installed_cpv != CANDIDATE_CPV:
        parser.error(f"Szablon obsługuje {CANDIDATE_CPV}.")
    if len({monitor.output for monitor in args.monitor}) != len(args.monitor):
        parser.error("Każde wyjście monitora musi mieć jedną regułę.")
    layouts = args.xkb_layouts.split(",")
    if len(layouts) > 4 or not all(XKB_LAYOUT.fullmatch(value) for value in layouts):
        parser.error("Podaj od jednego do czterech identyfikatorów układu XKB.")
    if args.xkb_variants:
        variants = args.xkb_variants.split(",")
        if len(variants) != len(layouts) or not all(XKB_VARIANT.fullmatch(value) for value in variants):
            parser.error("Liczba wariantów XKB musi zgadzać się z liczbą układów.")
    if args.xkb_options and not all(XKB_OPTION.fullmatch(value) for value in args.xkb_options.split(",")):
        parser.error("Opcje XKB muszą mieć postać listy identyfikatorów.")
    try:
        speed = matched_number(args.pointer_speed, Decimal(-1), Decimal(1))
    except ValueError as error:
        parser.error(str(error))

    print(render(
        args.monitor, args.xkb_layouts, args.xkb_variants, args.xkb_options,
        args.natural_scroll, speed, systemd_services=args.systemd_services, hardware=args.hardware,
    ), end="")


if __name__ == "__main__":
    main()
