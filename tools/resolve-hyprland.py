#!/usr/bin/env python3
"""Audit pinned Hyprland sources or preview dependencies in a read-only Gentoo VM root."""

import argparse
import hashlib
import os
import platform
import re
import subprocess
import sys
import tarfile
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory


GENTOO = "f5a036feff2b29f8008c3ebbeb6dd0789bc8e37d"
HYPROVERLAY = "36437e0f1cca16bddf46b31d2487270ea30a3fff"
HYPROVERLAY_EXPORT_SHA256 = "d93f7be2ffee2788fa84a341078b9cc27aa0afc1da8176da819c766f8dc2b245"
PROFILE = Path("profiles/default/linux/amd64/23.0/desktop/systemd")
VM_TYPES = {"kvm", "qemu", "oracle", "vmware", "microsoft", "xen", "bhyve", "parallels"}
EXEC_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"
OFFICIAL_PACKAGES = (
    "sys-boot/grub::gentoo[grub_platforms_efi-64]",
    "sys-kernel/gentoo-kernel-bin::gentoo",
    "gui-apps/sddm::gentoo[systemd]",
    "=gui-apps/uwsm-0.27.1::gentoo",
    "sys-apps/xdg-desktop-portal::gentoo",
    "sys-apps/xdg-desktop-portal-gtk::gentoo[wayland]",
    "sys-auth/polkit::gentoo[pam,systemd]",
    "media-libs/mesa::gentoo[video_cards_virgl]",
    "media-video/pipewire::gentoo[pipewire-alsa,sound-server,systemd]",
    "media-video/wireplumber::gentoo[systemd]",
    "media-sound/pavucontrol::gentoo",
    "net-misc/networkmanager::gentoo[policykit,systemd,tools,wifi]",
    "gnome-extra/nm-applet::gentoo[appindicator]",
    "gui-terms/foot::gentoo",
    "x11-misc/rofi::gentoo[wayland]",
    "gui-apps/mako::gentoo",
    "gui-apps/waybar::gentoo[tray]",
    "gui-apps/swaybg::gentoo",
    "media-fonts/noto::gentoo",
    "gui-apps/qt6ct::gentoo",
    "dev-qt/qtwayland::gentoo",
)
HYPR_PACKAGES = (
    "=gui-libs/aquamarine-0.16.0::hyproverlay",
    "=gui-libs/xdg-desktop-portal-hyprland-1.5.0::hyproverlay[systemd,-elogind]",
    "=gui-apps/hyprlock-0.9.7::hyproverlay",
    "=gui-apps/hypridle-0.1.8::hyproverlay",
    "=sys-auth/hyprpolkitagent-0.2.0::hyproverlay",
)
PACKAGE_MODES = {
    "source": "--usepkg=n",
    "prefer-binary": "--usepkg=y",
    "binary-only": "--usepkgonly=y",
}


@dataclass(frozen=True)
class PublishedSource:
    cpv: str
    filename: str
    commit: str
    release_asset_sha256: str = ""
    upstream_name: str = "${PN^}"
    archive_path: str = "archive/refs/tags/v${PV}.tar.gz"


# Commits at the upstream release tags. Only the compositor uses a separately
# uploaded release asset. The other URLs serve Git archives with a PAX commit.
PUBLISHED_SOURCES = (
    PublishedSource(
        "gui-wm/hyprland-0.57.2", "hyprland-0.57.2.gh.tar.gz",
        "11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947",
        "34dbec0738ab88c8228caf89385662688ab1601ea58fbe5c60a6b6ab383db46d",
    ),
    PublishedSource(
        "gui-libs/xdg-desktop-portal-hyprland-1.5.0", "xdg-desktop-portal-hyprland-1.5.0.tar.gz",
        "d1467fea8d1895cb7835829c2fbb271a0d37760a",
        upstream_name="${PN}",
    ),
    PublishedSource(
        "gui-apps/hyprlock-0.9.7", "hyprlock-0.9.7.tar.gz",
        "74efcdc96ee6d08480815064dab5112e0101eb1a",
    ),
    PublishedSource(
        "gui-apps/hypridle-0.1.8", "hypridle-0.1.8.gh.tar.gz",
        "e5c01af0842bd66617f7004568df9406111d6e80",
    ),
    PublishedSource(
        "sys-auth/hyprpolkitagent-0.2.0", "hyprpolkitagent-0.2.0.tar.gz",
        "0e4492994e211b9af9365f16a9fda35d32e106bb",
    ),
    PublishedSource(
        "dev-libs/hyprlang-0.6.8", "hyprlang-0.6.8.tar.gz",
        "3a1c1b25b059dae2c6bbc46991562ba1158d125c",
    ),
    PublishedSource(
        "dev-libs/hyprgraphics-0.6.0", "hyprgraphics-0.6.0.tar.gz",
        "ade4ef0a887d2740efb9c9af2ddb175633365e1b",
    ),
    PublishedSource(
        "dev-libs/hyprland-protocols-0.8.0", "hyprland-protocols-0.8.0.tar.gz",
        "044a434ec371f985655389bcef09286b1af3d77c",
    ),
    PublishedSource(
        "dev-util/hyprwayland-scanner-0.4.6", "hyprwayland-scanner-0.4.6.tar.gz",
        "b8632713a6beaf28b56f2a7b0ab2fb7088dbb404",
    ),
    PublishedSource(
        "gui-libs/hyprtoolkit-0.6.0", "hyprtoolkit-0.6.0.gh.tar.gz",
        "f8cbaf42e1f7fdc9c7565d7be3e935f6d56c7a39",
        archive_path="archive/refs/tags/v${PV}/v${PV}.tar.gz",
    ),
    PublishedSource(
        "gui-libs/hyprutils-0.14.3", "hyprutils-0.14.3.gh.tar.gz",
        "0d13d5a624eb093b600d1b2cbe448fb613c86424",
        archive_path="archive/refs/tags/v${PV}/v${PV}.tar.gz",
    ),
    PublishedSource(
        "gui-libs/aquamarine-0.16.0", "aquamarine-0.16.0.tar.gz",
        "b77d67648336223a6c8fb88844ae316e7b72b574",
    ),
    PublishedSource(
        "gui-libs/hyprcursor-0.1.14", "hyprcursor-0.1.14.tar.gz",
        "9e6916077f3c6c20419e8e405c51952fc37aaa5b",
    ),
    PublishedSource(
        "gui-libs/hyprwire-0.3.1", "hyprwire-0.3.1.gh.tar.gz",
        "3e6865ce5fd9237b58f5b2ce5de18814df3baff5",
        archive_path="archive/refs/tags/v${PV}/v${PV}.tar.gz",
    ),
    PublishedSource(
        "gui-libs/hyprland-guiutils-0.2.2", "hyprland-guiutils-0.2.2.tar.gz",
        "a16ad89ed5fb4192c966018a80c652de8d96f748",
    ),
)


def read_output(command, env):
    return subprocess.check_output(command, env=env, text=True).strip()


def manifest_record(git, package, filename, env):
    manifest = read_output([*git, "cat-file", "blob", f"{HYPROVERLAY}:{package}/Manifest"], env)
    records = [line.split() for line in manifest.splitlines() if line.startswith(f"DIST {filename} ")]
    if len(records) != 1:
        raise ValueError(f"Oczekiwano jednego wpisu DIST dla {filename}.")
    _, _, size, *digests = records[0]
    if len(digests) != 4 or set(digests[::2]) != {"BLAKE2B", "SHA512"}:
        raise ValueError(f"Brak dokładnie dwóch skrótów w Manifest dla {filename}.")
    return int(size), dict(zip(digests[::2], digests[1::2]))


def check_distfile(path, source, size, expected):
    hashes = {"BLAKE2B": hashlib.blake2b(), "SHA512": hashlib.sha512(), "SHA256": hashlib.sha256()}
    if not path.is_file() or path.stat().st_size != size:
        raise ValueError(f"Brak pliku o rozmiarze {size} bajtów: {path}")
    with path.open("rb") as blob:
        for block in iter(lambda: blob.read(1024 * 1024), b""):
            for digest in hashes.values():
                digest.update(block)
        if any(hashes[name].hexdigest() != value for name, value in expected.items()):
            raise ValueError(f"Skrót archiwum różni się od Manifest: {path.name}")
        if source.release_asset_sha256:
            if hashes["SHA256"].hexdigest() != source.release_asset_sha256:
                raise ValueError(f"Skrót pliku różni się od metadanych wydania upstream: {path.name}")
        else:
            blob.seek(0)
            with tarfile.open(fileobj=blob, mode="r:gz") as archive:
                if archive.pax_headers.get("comment") != source.commit:
                    raise ValueError(f"Archiwum nie wskazuje commitu wydania upstream: {path.name}")
    return hashes["SHA256"].hexdigest()


def source_url(source):
    """Return the address used by the audited ebuild."""
    name, _, version = source.cpv.split("/")[1].rpartition("-")
    archive = "releases/download/v${PV}/source-v${PV}.tar.gz" if source.release_asset_sha256 else source.archive_path
    path = f"{source.upstream_name}/{archive}"
    for variable, value in (("${PN^}", name[0].upper() + name[1:]), ("${PN}", name), ("${PV}", version)):
        path = path.replace(variable, value)
    return "https://github.com/hyprwm/" + path


def audit_overlay(overlay, distfiles, env):
    git = ["git", "--no-replace-objects", "-C", str(overlay.resolve(strict=True))]
    if read_output([*git, "rev-parse", "HEAD"], env) != HYPROVERLAY:
        raise ValueError(f"Wymagana rewizja hyproverlay {HYPROVERLAY}.")
    for source in PUBLISHED_SOURCES:
        category, cp = source.cpv.split("/")
        pn, _, _ = cp.rpartition("-")
        package = f"{category}/{pn}"
        recipe = read_output([*git, "cat-file", "blob", f"{HYPROVERLAY}:{package}/{cp}.ebuild"], env)
        suffix = ".gh.tar.gz" if source.filename.endswith(".gh.tar.gz") else ".tar.gz"
        archive = ("releases/download/v${PV}/source-v${PV}.tar.gz"
                   if source.release_asset_sha256 else source.archive_path)
        uri = f"https://github.com/hyprwm/{source.upstream_name}/{archive}"
        src_uri = f'SRC_URI="{uri} -> ${{P}}{suffix}"'
        if src_uri not in (line.strip() for line in recipe.splitlines()) or \
           not re.search(r'(?m)^\s*KEYWORDS="~amd64"$', recipe):
            raise ValueError(f"Źródło lub KEYWORDS pakietu wymagają ponownego przeglądu: {source.cpv}")
        size, expected = manifest_record(git, package, source.filename, env)
        sha256 = check_distfile(distfiles / source.filename, source, size, expected)
        print(f"{source.cpv} upstream={source.commit} bytes={size} sha256={sha256}")
    print(f"Zgodność {len(PUBLISHED_SOURCES)} archiwów potwierdzona. "
          "Przegląd kodu overlay i rozwiązanie Portage są osobnymi etapami.")
    return 0


def export_overlay(overlay, output, env):
    files = [
        "metadata/layout.conf", "profiles/categories", "profiles/eapi",
        "profiles/package.mask", "profiles/repo_name",
        "gui-wm/hyprland/files/hyprland-dbus-run-session-if-needed",
        "gui-apps/hyprlock/files/hyprlock-0.4.1-fix-CFLAGS-CXXFLAGS.patch",
        "gui-apps/hypridle/files/hypridle-0.1.5-fix-CFLAGS-CXXFLAGS.patch",
    ]
    for source in PUBLISHED_SOURCES:
        category, cp = source.cpv.split("/")
        name, _, _ = cp.rpartition("-")
        package = f"{category}/{name}"
        files.extend((f"{package}/{cp}.ebuild", f"{package}/Manifest"))
    payload = subprocess.check_output(
        ["git", "--no-replace-objects", "-C", str(overlay), "-c", "tar.umask=0002",
         "archive", "--format=tar", HYPROVERLAY, "--", *sorted(files)], env=env,
    )
    checksum = hashlib.sha256(payload).hexdigest()
    if checksum != HYPROVERLAY_EXPORT_SHA256:
        raise ValueError(f"Skrót eksportu przypiętych receptur różni się od oczekiwanego: {checksum}")
    with output.open("xb") as archive:
        archive.write(payload)
    print(f"{output} sha256={checksum}")


def get_mount_path(root, relative):
    path = (root / relative).resolve(strict=True)
    if not path.is_relative_to(root) or path == root:
        raise ValueError(f"Ścieżka wykracza poza root testu: {path}")
    if not os.statvfs(path).f_flag & os.ST_RDONLY:
        raise ValueError(f"Wymagany punkt tylko do odczytu: {path}")
    return path


def verify_repo(repo, revision, env):
    git = ["git", "-c", "core.fsmonitor=false", "-C", str(repo)]
    if Path(read_output([*git, "rev-parse", "--show-toplevel"], env)) != repo:
        raise ValueError(f"Ścieżka nie wskazuje na główny katalog repozytorium: {repo}")
    if read_output([*git, "rev-parse", "HEAD"], env) != revision:
        raise ValueError(f"Wymagana rewizja {revision} w {repo}")
    if read_output([*git, "status", "--porcelain=v1", "--untracked-files=all", "--ignored"], env):
        raise ValueError(f"Checkout musi odpowiadać przypiętej rewizji: {repo}")


def get_checked_inputs(root_arg, env):
    if sys.platform != "linux" or platform.machine() != "x86_64" or os.geteuid() == 0:
        raise ValueError("Uruchom jako zwykły użytkownik w jednorazowej VM Linux x86-64.")
    container = subprocess.run(
        ["systemd-detect-virt", "--container"], env=env, capture_output=True, check=False
    )
    if container.returncode == 0 or "microsoft" in platform.release().lower():
        raise ValueError("Potrzebna jest oddzielna VM Linux. WSL i kontenery są wykluczone.")
    vm = subprocess.run(
        ["systemd-detect-virt", "--vm"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if vm.returncode or vm.stdout.strip() not in VM_TYPES:
        raise ValueError("Uruchom w jednorazowej VM z izolowanymi artefaktami testu.")

    root = root_arg.resolve(strict=True)
    if root == Path("/") or not root.is_dir() or not os.statvfs(root).f_flag & os.ST_RDONLY:
        raise ValueError("Podaj odrębny root stage3, zamontowany tylko do odczytu.")
    gentoo = get_mount_path(root, "var/db/repos/gentoo")
    overlay = get_mount_path(root, "var/db/repos/hyproverlay")
    package_db = get_mount_path(root, "var/db/pkg")
    config = get_mount_path(root, "etc/portage")
    if (config / "make.profile").resolve(strict=True) != gentoo / PROFILE:
        raise ValueError(f"Wymagany profil {gentoo / PROFILE} z dowiązaniem wewnątrz root testu.")
    if not any((package_db / "sys-libs").glob("glibc-*")) or not any(
        (package_db / "sys-apps").glob("systemd-*")
    ):
        raise ValueError("W root testu brakuje zainstalowanego glibc lub systemd.")

    verify_repo(gentoo, GENTOO, env)
    verify_repo(overlay, HYPROVERLAY, env)
    return root, gentoo, overlay


def resolve(args, root, gentoo, overlay, env):
    root_arg = f"{root}/"
    repos_conf = (
        "[DEFAULT]\nmain-repo = gentoo\nauto-sync = no\n"
        f"[gentoo]\nlocation = {gentoo}\n"
        f"[hyproverlay]\nlocation = {overlay}\nmasters = gentoo\n"
    )
    mode = PACKAGE_MODES[args.mode]
    build_deps = ["--with-bdeps=n"] if args.mode == "binary-only" else [
        "--with-bdeps=y", "--root-deps=True",
    ]
    use_x = "X" if args.xwayland else "-X"
    xwayland = ("x11-base/xwayland::gentoo",) if args.xwayland else ()
    atoms = (
        f"=gui-wm/hyprland-0.57.2::hyproverlay[systemd,uwsm,dbus-session,guiutils,"
        f"lua_single_target_lua5-4,-hyprpm,{use_x}]",
        *HYPR_PACKAGES,
        *OFFICIAL_PACKAGES,
        *xwayland,
    )

    with TemporaryDirectory(prefix="gentoo-hyprland-resolve-", dir="/tmp") as scratch:
        scratch_path = Path(scratch)
        (scratch_path / "cache").mkdir()
        (scratch_path / "distfiles").mkdir()
        env.update(
            ROOT=root_arg,
            SYSROOT=root_arg,
            PORTAGE_CONFIGROOT=root_arg,
            PORTAGE_REPOSITORIES=repos_conf,
            PORTAGE_TMPDIR=scratch,
            PORTAGE_DEPCACHEDIR=str(scratch_path / "cache"),
            DISTDIR=str(scratch_path / "distfiles"),
            PKGDIR=str(root / "var/cache/binpkgs"),
            ACCEPT_KEYWORDS="-* amd64",
        )
        if set(read_output(["portageq", "get_repos", root_arg], env).split()) != {
            "gentoo", "hyproverlay"
        }:
            raise ValueError("Portage widzi zestaw repozytoriów inny od przypiętej pary.")
        for name, repo in (("gentoo", gentoo), ("hyproverlay", overlay)):
            if Path(read_output(["portageq", "get_repo_path", root_arg, name], env)) != repo:
                raise ValueError(f"Portage widzi inną ścieżkę do repozytorium {name}.")
        if read_output(["portageq", "envvar", "CHOST"], env) != "x86_64-pc-linux-gnu":
            raise ValueError("Wymagany jest docelowy CHOST x86_64-pc-linux-gnu.")
        if args.mode != "source":
            get_mount_path(root, "var/cache/binpkgs")

        print(f"Gentoo {GENTOO}\nhyproverlay {HYPROVERLAY}\nRoot: {root}\nTryb: {args.mode}", flush=True)
        command = [
            "emerge",
            "--ignore-default-opts",
            f"--root={root_arg}",
            f"--config-root={root_arg}",
            f"--sysroot={root_arg}",
            "--pretend",
            "--verbose",
            "--tree",
            "--deep",
            "--complete-graph",
            "--package-moves=n",
            *build_deps,
            "--autounmask=n",
            "--autounmask-write=n",
            "--getbinpkg=n",
            mode,
            *atoms,
        ]
        return subprocess.run(command, env=env, cwd=scratch, check=False).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--root", type=Path, help="oddzielny root stage3 tylko do odczytu")
    inputs.add_argument("--audit-overlay", type=Path, help="statyczna weryfikacja źródeł przypiętego overlay")
    parser.add_argument("--distfiles", type=Path, help="katalog pobranych archiwów dla --audit-overlay")
    parser.add_argument("--export-overlay", type=Path, help="zapis zweryfikowanych receptur po --audit-overlay")
    parser.add_argument(
        "--reviewed-overlay", metavar="SHA",
        help="potwierdzenie przeglądu przypiętego drzewa i powiązanych materiałów",
    )
    parser.add_argument("--mode", choices=PACKAGE_MODES, default="source")
    parser.add_argument("--xwayland", action="store_true")
    args = parser.parse_args()

    env = {"PATH": EXEC_PATH, "LC_ALL": "C", "GIT_OPTIONAL_LOCKS": "0",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_NO_REPLACE_OBJECTS": "1"}
    try:
        if args.audit_overlay:
            if not args.distfiles:
                parser.error("--audit-overlay wymaga katalogu --distfiles.")
            audit_overlay(args.audit_overlay, args.distfiles, env)
            if args.export_overlay:
                export_overlay(args.audit_overlay.resolve(strict=True), args.export_overlay, env)
            return 0
        if args.distfiles or args.export_overlay:
            parser.error("--distfiles i --export-overlay wymagają --audit-overlay.")
        if args.reviewed_overlay != HYPROVERLAY:
            parser.error(f"Wymagane potwierdzenie przeglądu hyproverlay {HYPROVERLAY}.")
        root, gentoo, overlay = get_checked_inputs(args.root, env)
        return resolve(args, root, gentoo, overlay, env)
    except (ValueError, OSError, subprocess.CalledProcessError, tarfile.TarError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
