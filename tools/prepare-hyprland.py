#!/usr/bin/env python3
"""Prepare the pinned systemd/SDDM Hyprland profile on a dedicated VM workspace."""

import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
from runpy import run_path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from hyprland_session import check_hyprland_stage, render_compositor
from reference_profiles import HYPRLAND_VARIANT, online_material
from reference_storage import Refusal, check_fixture, mounts, protect_live

HERE = Path(__file__).resolve().parent
OVERLAY_REVISION = "36437e0f1cca16bddf46b31d2487270ea30a3fff"
OVERLAY_SHA256 = "d93f7be2ffee2788fa84a341078b9cc27aa0afc1da8176da819c766f8dc2b245"
KEYWORDS = (
    "=dev-cpp/glaze-8.1.0::gentoo",
    "=dev-cpp/sdbus-c++-2.4.0::gentoo",
    "=dev-libs/hyprgraphics-0.6.0::hyproverlay",
    "=dev-libs/hyprland-protocols-0.8.0::hyproverlay",
    "=dev-libs/hyprlang-0.6.8::hyproverlay",
    "=dev-util/hyprwayland-scanner-0.4.6::hyproverlay",
    "=gui-apps/hypridle-0.1.8::hyproverlay",
    "=gui-apps/hyprlock-0.9.7::hyproverlay",
    "=gui-apps/uwsm-0.27.1::gentoo",
    "=gui-libs/aquamarine-0.16.0::hyproverlay",
    "=gui-libs/hyprcursor-0.1.14::hyproverlay",
    "=gui-libs/hyprland-guiutils-0.2.2::hyproverlay",
    "=gui-libs/hyprtoolkit-0.6.0::hyproverlay",
    "=gui-libs/hyprutils-0.14.3::hyproverlay",
    "=gui-libs/hyprwire-0.3.1::hyproverlay",
    "=gui-libs/xdg-desktop-portal-hyprland-1.5.0::hyproverlay",
    "=gui-wm/hyprland-0.57.2::hyproverlay",
    "=sys-auth/hyprpolkitagent-0.2.0::hyproverlay",
)
PORTAGE_USE = """=gui-wm/hyprland-0.57.2::hyproverlay -X -hyprpm lua_single_target_lua5-4 systemd uwsm
gui-libs/xdg-desktop-portal-hyprland systemd -elogind
gui-apps/sddm systemd -elogind
sys-auth/polkit pam systemd -elogind
sys-apps/xdg-desktop-portal-gtk wayland
media-video/pipewire pipewire-alsa sound-server systemd
media-video/wireplumber systemd
net-misc/networkmanager policykit systemd tools wifi
gnome-extra/nm-applet appindicator -modemmanager
x11-misc/rofi wayland
gui-apps/waybar tray
dev-cpp/sdbus-c++ systemd -elogind
media-libs/libheif aom
sys-auth/seatd systemd -elogind -server
xfce-base/thunar -trash-panel-plugin
=dev-libs/libdbusmenu-16.04.0-r4::gentoo gtk3
"""
PORTAGE_SET = """=gui-wm/hyprland-0.57.2::hyproverlay
=gui-libs/aquamarine-0.16.0::hyproverlay
=gui-libs/xdg-desktop-portal-hyprland-1.5.0::hyproverlay
=gui-apps/hyprlock-0.9.7::hyproverlay
=gui-apps/hypridle-0.1.8::hyproverlay
=sys-auth/hyprpolkitagent-0.2.0::hyproverlay
=gui-apps/uwsm-0.27.1::gentoo
gui-apps/sddm::gentoo
sys-apps/xdg-desktop-portal::gentoo
sys-apps/xdg-desktop-portal-gtk::gentoo
sys-auth/polkit::gentoo
=gnome-extra/polkit-gnome-0.105-r2::gentoo
media-libs/mesa::gentoo[video_cards_vmware]
media-video/pipewire::gentoo
media-video/wireplumber::gentoo
media-sound/pavucontrol::gentoo
net-misc/networkmanager::gentoo
gnome-extra/nm-applet::gentoo
gui-terms/foot::gentoo
x11-misc/rofi::gentoo
gui-apps/mako::gentoo
gui-apps/waybar::gentoo
gui-apps/swaybg::gentoo
media-fonts/noto::gentoo
gui-apps/qt6ct::gentoo
dev-qt/qtwayland::gentoo
xfce-base/thunar::gentoo
gui-apps/grim::gentoo
gui-apps/slurp::gentoo
gui-apps/wl-clipboard::gentoo
x11-themes/adwaita-icon-theme::gentoo
"""
# A physical computer keeps the Mesa drivers of its hardware profile and gets backlight and volume controls.
HARDWARE_USE = """dev-libs/light udev
gui-apps/waybar pipewire
"""
HARDWARE_SET = """media-libs/mesa::gentoo[video_cards_intel]
dev-libs/light::gentoo
net-wireless/bluez::gentoo
"""
REFERENCE_MESA = "media-libs/mesa::gentoo[video_cards_vmware]\n"
PORTAGE_OPTIONS = (
    "emerge", "--color=n", "--verbose", "--quiet-build=y", "--jobs=1", "--backtrack=20",
    "--complete-graph=y", "--with-bdeps=y", "--package-moves=n", "--binpkg-respect-use=y",
    "--autounmask=n", "--usepkg=y",
)


def package_policy(hardware=None):
    if hardware is None:
        return PORTAGE_USE, PORTAGE_SET
    return PORTAGE_USE + HARDWARE_USE, PORTAGE_SET.replace(REFERENCE_MESA, "") + HARDWARE_SET


def installed(root):
    packages = {}
    for entry in sorted((root / "var/db/pkg").glob("*/*/CONTENTS")):
        pkg = entry.parent
        repository = (pkg / "repository").read_text(encoding="ascii").strip()
        slot = (pkg / "SLOT").read_text(encoding="ascii").strip()
        use = " ".join(sorted(set((pkg / "USE").read_text(encoding="ascii").split())))
        counter = int((pkg / "COUNTER").read_text(encoding="ascii").strip())
        build = (pkg / "BUILD_ID").read_text(encoding="ascii").strip() if (pkg / "BUILD_ID").is_file() else ""
        cpv = f"{pkg.parent.name}/{pkg.name}"
        if repository not in {"gentoo", "hyproverlay"} or build and not build.isdecimal():
            raise ValueError(f"Unverified repository or build ID for {cpv}")
        packages[cpv] = dict(repository=repository, slot=slot, use=use, counter=counter, build=build)
    if not packages:
        raise ValueError("The installed package database is missing")
    return packages


def transactions(output):
    result = {}
    for line in output.splitlines():
        if line.startswith(("[blocks", "[uninstall")):
            raise ValueError("Portage reported a package blocker or removal")
        match = re.match(r"^\[(binary|ebuild)\s+[^]]+\]\s+(\S+)(.*)$", line)
        if not match:
            continue
        method, selection, details = match.groups()
        full, repo = selection.rsplit("::", 1)
        key, _, slot = full.partition(":")
        if repo not in {"gentoo", "hyproverlay"} or (method == "binary" and repo != "gentoo"):
            raise ValueError(f"Unexpected package source: {selection}")
        pkg = method, key, repo
        if pkg in result:
            raise ValueError(f"Duplicate resolver transaction: {selection}")
        options = re.sub(r"(?:^|\s)[0-9.,]+\s+(?:B|KiB|MiB|GiB)\s*$", "", details)
        result[pkg] = slot, options.strip()
    if not result:
        raise ValueError("The resolver did not list any package transactions")
    return result


def make_resolution(root, baseline, expected, revision):
    entries = []
    observed = {}
    installed_now = installed(root)
    cpv_by_atom = {}
    for cpv, row in installed_now.items():
        repo = row["repository"]
        atom = f"={cpv}::{repo}"
        cpv_by_atom[atom] = cpv
        if baseline.get(cpv, {}).get("counter") == row["counter"]:
            method = baseline[cpv]["source"]
            if {k: v for k, v in baseline[cpv].items() if k != "source"} != row:
                raise ValueError(f"Package changed without a new transaction: {atom}")
        elif row["build"]:
            method = "binary"
            observed[method, f"{cpv}-{row['build']}", repo] = row["slot"]
        else:
            method = "source"
            observed["ebuild", cpv, repo] = row["slot"]
        entries.append(dict(atom=atom, repository=repo, source=method, use=row["use"]))
    entries.sort(key=lambda package: package["atom"])
    if observed.keys() != expected.keys():
        raise ValueError(f"Installed transactions differ from Portage: {observed.keys() ^ expected.keys()}")
    if any(slot and slot != observed[pkg] for pkg, (slot, _) in expected.items()):
        raise ValueError("Installed package slots differ from Portage")
    allowed_keywords = root / "etc/portage/package.accept_keywords/gentoo-installer-hyprland"
    exceptions = []
    for line in allowed_keywords.read_text(encoding="ascii").splitlines():
        atom, keyword = line.split()
        if keyword != "~amd64":
            raise ValueError(f"Unexpected keyword exception: {line}")
        if atom in cpv_by_atom:
            exceptions.append(dict(atom=atom, keyword=keyword))
    canonical = "".join(f"{p['atom']}\t{p['source']}\t{p['use']}\n" for p in entries)
    return dict(repository_revision=revision, overlay_revision=OVERLAY_REVISION, overlay_sha256=OVERLAY_SHA256,
                manifest_sha256=hashlib.sha256(canonical.encode("ascii")).hexdigest(),
                packages=entries, exceptions=exceptions)


def package_baseline(root, recorded):
    baseline = installed(root)
    if len(baseline) != len(recorded):
        raise Refusal("The console base package count differs from the verified manifest.")
    for row in recorded:
        cpv = row["atom"].removeprefix("=").split("::")[0]
        if baseline[cpv]["use"] != row["use"] or baseline[cpv]["repository"] != "gentoo":
            raise Refusal(f"The console base package differs from the verified manifest: {cpv}")
        baseline[cpv]["source"] = row["source"]
    return baseline


def apply_package_policy(work, overlay, distfiles, prep, hardware=None):
    if prep["digest"](overlay) != OVERLAY_SHA256:
        raise Refusal("Expected the audited, restricted Hyprland overlay archive.")
    with tarfile.open(overlay, "r|*") as archive:
        archive.next()
        if archive.pax_headers.get("comment") != OVERLAY_REVISION:
            raise Refusal("The Hyprland overlay archive is missing the pinned Git revision.")
    repo = work.root / "var/db/repos/hyproverlay"
    repo.mkdir(mode=0o755)
    repo.chmod(0o755)
    work.unpack(overlay, repo)
    etc = work.root / "etc/portage"
    usefile = prep["usefile"]
    usefile(etc / "repos.conf/hyproverlay.conf",
            "[hyproverlay]\nlocation = /var/db/repos/hyproverlay\nmasters = gentoo\nauto-sync = no\n")
    use, packages = package_policy(hardware)
    usefile(etc / "package.use/gentoo-installer-hyprland", use)
    usefile(etc / "package.accept_keywords/gentoo-installer-hyprland",
            "".join(f"{atom} ~amd64\n" for atom in KEYWORDS))
    usefile(etc / "sets/gentoo-installer-hyprland", packages)
    if hardware is None:
        with (etc / "make.conf").open("a", encoding="ascii") as conf:
            conf.write('\nVIDEO_CARDS="vmware"\n')
    cache = work.root / "var/cache/distfiles"
    cache.mkdir(parents=True, exist_ok=True)
    for atom in KEYWORDS:
        if not atom.endswith("::hyproverlay"):
            continue
        category, pv = atom.removeprefix("=").removesuffix("::hyproverlay").split("/")
        name = re.sub(r"-[0-9].*$", "", pv)
        contents = (repo / category / name / "Manifest").read_text(encoding="ascii")
        files = [line.split() for line in contents.splitlines()
                 if line.startswith(f"DIST {pv}.")]
        if len(files) != 1:
            raise Refusal(f"Expected one pinned upstream archive for {atom}")
        _, filename, size, *fingerprints = files[0]
        source = distfiles / filename
        if prep["check_regular"](source) != int(size):
            raise Refusal(f"Unexpected size of {filename}")
        hashes = dict(zip(fingerprints[::2], fingerprints[1::2], strict=True))
        copy = cache / filename
        shutil.copyfile(source, copy)
        copy.chmod(0o644)
        if prep["digest"](copy, "sha512") != hashes["SHA512"] or \
           prep["digest"](copy, "blake2b") != hashes["BLAKE2B"]:
            raise Refusal(f"Audited distfile failed verification: {filename}")


@contextmanager
def temporary_dns(root, prep):
    dns = root / "etc/resolv.conf"
    saved = dns.with_name("resolv.conf.gentoo-installer")
    if saved.exists() or saved.is_symlink():
        raise Refusal("The prepared system contains an unexpected resolver backup.")
    if dns.exists() or dns.is_symlink():
        dns.rename(saved)
    try:
        prep["usefile"](dns, Path("/etc/resolv.conf").read_text(encoding="ascii"))
        yield
    finally:
        dns.unlink(missing_ok=True)
        if saved.exists() or saved.is_symlink():
            saved.rename(dns)


def resolve_and_merge(work, prep, report=lambda stage: None):
    target = "@gentoo-installer-hyprland"
    with work.runtime(), temporary_dns(work.root, prep):
        work.chroot("getuto")
        online = work.chroot(*PORTAGE_OPTIONS, "--getbinpkg=y", "--pretend", target, capture=True)
        report("fetch_packages")
        work.chroot(*PORTAGE_OPTIONS, "--getbinpkg=y", "--fetchonly", target)
        report("verify_packages")
        cached = work.chroot(*PORTAGE_OPTIONS, "--getbinpkg=n", "--pretend", target, offline=True, capture=True)
        expected = transactions(cached)
        if transactions(online) != expected:
            raise Refusal("The cached transactions differ from the online resolver. See the preparation journal.")
        print(f"Identical online and offline Portage transactions: {len(expected)}", flush=True)
        report("merge_packages")
        work.chroot(*PORTAGE_OPTIONS, "--getbinpkg=n", target, offline=True)
    return expected


def verify_compositor_config(work, hardware=None):
    scratch = work.root / "tmp"
    if not scratch.is_dir() or scratch.is_symlink():
        raise Refusal("The prepared system needs a regular /tmp directory for the configuration check.")
    with TemporaryDirectory(prefix="gi-hyprland-config-", dir=scratch) as temporary:
        directory = Path(temporary)
        os.chown(directory, 65534, 65534)
        config = directory / "hyprland.lua"
        inside = "/" + directory.relative_to(work.root).as_posix()
        with work.runtime():
            for layouts, options in (("us", ""), ("pl,us", "grp:alt_shift_toggle")):
                config.write_text(render_compositor((), layouts, "", options, False, "0",
                                                    hardware=hardware is not None), encoding="utf-8")
                config.chmod(0o644)
                work.run("unshare", "--net", "chroot", "--userspec=65534:65534", "--groups=65534",
                         work.root, "env", f"HOME={inside}", f"XDG_RUNTIME_DIR={inside}",
                         "/usr/bin/Hyprland", "--verify-config", "-c", f"{inside}/{config.name}")


def add_desktop(work, base, boot, overlay, distfiles, prep, *, hardware=None, report=lambda stage: None):
    """Turn the prepared console system in work.root into Hyprland. Return the new package manifest."""
    baseline = package_baseline(work.root, base["packages"])
    apply_package_policy(work, overlay, distfiles, prep, hardware)
    expected = resolve_and_merge(work, prep, report)
    resolution = make_resolution(work.root, baseline, expected, prep["REVISION"])
    check_hyprland_stage(work.root, vmsvga_software=hardware is None)
    verify_compositor_config(work, hardware)
    if prep["prepare_boot"](work) != boot:
        raise Refusal("The package preparation changed the pinned boot chain.")
    return resolution


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--media", type=Path, default=Path("/mnt/gi-media"))
    parser.add_argument("--overlay-archive", type=Path, required=True)
    parser.add_argument("--distfiles", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    prep = run_path(str(HERE / "prepare-reference.py"))
    args.material = online_material("none", "systemd")
    worker = run_path(str(HERE / "install-reference.py"))
    check_fixture()
    worker["check_desktop_fixture"]("hyprland")
    protect_live(mounts())
    workspace = worker["usable_workspace"](args.workspace)
    resources = prep["workspace_info"](workspace)
    prep["check_regular"](args.overlay_archive)
    prep["isolate_mounts"]()
    with ExitStack() as locks:
        worker["lock"](workspace / ".gentoo-installer-reference.lock", locks)
        output = workspace / "prepared-hyprland.json"
        if output.exists() or output.is_symlink():
            raise Refusal("Move the verified previous result before repeating preparation.")
        base, _ = worker["resolve_material"](args, workspace, locks)
        if (worker["desktop_configuration"](base) != {"desktop_profile": "none"} or
                base.get("kernel_package") != "gentoo-kernel-bin" or
                base.get("package_mode") != "prefer_binary" or
                base["boot"].get("version") != prep["KERNEL_RELEASE"]):
            raise Refusal("The reference Hyprland profile requires the verified console base.")
        work = prep["Work"](workspace)
        print(f"Preparation journal: {work.log}", flush=True)
        work.root.chmod(0o755)
        work.unpack(worker["manifest_path"](workspace, base["system_tree"]["path"]), work.root)
        resolution = add_desktop(work, base["dependency_resolution"], base["boot"],
                                 args.overlay_archive, args.distfiles, prep)
        tree = prep["snapshot"](work)
        result = {**base, "desktop_profile": "hyprland", "desktop_variant": HYPRLAND_VARIANT,
                  "system_tree": tree, "resources": resources,
                  "dependency_resolution": resolution, "journal": work.log.relative_to(workspace).as_posix()}
        prep["publish"](work, result, filename=output.name)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError, tarfile.TarError, ValueError, RuntimeError, KeyError) as error:
        sys.exit(f"Hyprland preparation stopped: {error}")
