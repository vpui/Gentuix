#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check shipped UTF-8 catalogues against the English fallback."""

import argparse
import configparser
from pathlib import Path
import re
import sys


PLURAL_MESSAGES = ("nav.position", "review.errors")
CATEGORIES = {"zero", "one", "two", "few", "many", "other"}
FIELD = re.compile(r"\{([a-z_]+)\}")
SUMMARY_FIELDS = ("account", "capacity", "desktop", "disk", "firmware", "hostname", "init", "minimum", "protection")


def load(path):
    parser = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    parser.optionxform = str
    with path.open(encoding="utf-8") as source:
        parser.read_file(source)
    if set(parser.sections()) != {"language", "integer plurals", "messages"}:
        raise ValueError(f"{path}: expected language, integer plurals and messages")
    meta = parser["language"]
    if (meta["id"] != path.stem or not re.fullmatch(r"[a-z]{2,3}(?:[-_][A-Za-z0-9]+)*", meta["id"])
            or not meta["name"] or meta["status"] not in {"review", "tested"}
            or meta["direction"] not in {"ltr", "rtl"}):
        raise ValueError(f"{path}: invalid language metadata")
    rules = parser["integer plurals"]
    if rules.keys() - CATEGORIES:
        raise ValueError(f"{path}: unknown plural category")
    for pattern in rules.values():
        if not (pattern.startswith("^") and pattern.endswith("$")):
            raise ValueError(f"{path}: integer plural rules must be anchored")
        re.compile(pattern)
    return parser["messages"], set(rules) | {"other"}


def validate(path, reference):
    messages, categories = load(path)
    plural_keys = {f"{family}.{category}" for family in PLURAL_MESSAGES for category in CATEGORIES}
    required = (reference.keys() - plural_keys) | {
        f"{family}.{category}" for family in PLURAL_MESSAGES for category in categories
    }
    missing = required - messages.keys()
    extra = messages.keys() - (reference.keys() | plural_keys)
    if missing or extra:
        raise ValueError(f"{path}: missing {sorted(missing)}, unknown {sorted(extra)}")
    for key, value in messages.items():
        if not value.strip() or (key in plural_keys and value.count("{n}") != 1):
            raise ValueError(f"{path}: empty message or invalid count in {key}")
    summary = messages["install.summary"]
    unfilled = FIELD.sub("", summary)
    if tuple(sorted(FIELD.findall(summary))) != SUMMARY_FIELDS or "{" in unfilled or "}" in unfilled:
        raise ValueError(f"{path}: install.summary: expected one instance of each named field")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory
    try:
        reference, _ = load(directory / "en.ini")
        for path in sorted(directory.glob("*.ini")):
            validate(path, reference)
            print(f"{path.name}: catalogue complete")
    except (OSError, configparser.Error, KeyError, ValueError, re.error) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
