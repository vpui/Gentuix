#!/usr/bin/env python3
"""Prepare the selected Gentoo VM profile on a dedicated scratch mount."""

import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

from reference_hardware import HARDWARE_PROFILES, required_files
from reference_profiles import (CONSOLE_PROFILE, I3_CONFIG_PATH, I3_SESSION_CONFIG, I3_SESSION_ENTRY, I3_SESSION_PATH,
                                LXQT_OPENBOX_SHA256, LXQT_OPENBOX_STOCK, LXQT_OPENBOX_STOCK_SHA256,
                                LXQT_OPENBOX_TEMPLATE, ONLINE_DESKTOPS, OPENRC_CONSOLE_FILES, OPENRC_CONSOLE_NETWORK,
                                OPENRC_CONSOLE_PROFILE, online_material,
                                PIPEWIRE_BELL_ATOM, PIPEWIRE_BELL_DESKTOPS, PIPEWIRE_BELL_FILE,
                                PIPEWIRE_BELL_PATCH_DIRS, PIPEWIRE_BELL_REVISION,
                                PIPEWIRE_BELL_SHA256, PIPEWIRE_BELL_TARGET, PIPEWIRE_PACKAGE, session_variant)
from reference_sources import (KERNEL_ARTIFACT, KERNEL_ARTIFACT_SHA512, REPO as REVISION, OPENRC_STAGE, SYSTEMD_STAGE,
                               Sources, acquire, repository_pin, verify_kernel, verify_repository, verify_stage)
from reference_storage import Refusal, check_fixture, lock, mounts, protect_live, workspace_mount
from reference_wizard import protected_path

KERNEL_VERSION = "6.18.65"
KERNEL_RELEASE = f"{KERNEL_VERSION}-gentoo-dist-bin"
KERNEL_ATOM = f"=sys-kernel/gentoo-kernel-bin-{KERNEL_VERSION}"
BOOT_KERNEL = f"boot/vmlinuz-{KERNEL_RELEASE}"
BOOT_INITRAMFS = f"boot/initramfs-{KERNEL_RELEASE}.img"
GRUB_ATOM = "=sys-boot/grub-2.14-r5"
DRACUT_ATOM = "=sys-kernel/dracut-112"
INSTALLKERNEL_ATOM = "=sys-kernel/installkernel-68-r1"
BOOT_PACKAGES = (GRUB_ATOM, DRACUT_ATOM, INSTALLKERNEL_ATOM, KERNEL_ATOM)
REFERENCE_PACKAGES = (*BOOT_PACKAGES, "=app-admin/sudo-1.9.17_p2-r1")
REVIEWED_PACKAGES = Path(__file__).resolve().parents[1] / "data/reviewed-packages.json"
BINHOST = "https://distfiles.gentoo.org/releases/amd64/binpackages/23.0/x86-64"
PROFILE = CONSOLE_PROFILE
WORKSPACE_MIN = 20 * 1024**3
RAM_MIN = 1536 * 1024**2
CHROOT_ENV = {
    "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
    "HOME": "/root",
    "LC_ALL": "C",
    "TERM": "dumb",
}
EMERGE_ARGS = (
    "--color=n", "--quiet-build=y", "--autounmask=n",
    "--binpkg-respect-use=y", "--jobs=1",
)


class PreparationError(Refusal):
    """Preparation stopped without a completed result."""


def require(condition, message):
    if not condition:
        raise PreparationError(message)


def digest(path, algorithm="sha256"):
    result = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(data)
    return result.hexdigest()


def workspace_info(workspace):
    require(os.geteuid() == 0 and os.uname().machine == "x86_64", "Use a root shell on x86-64.")
    check_fixture()
    records = mounts()
    protect_live(records)
    workspace_mount(workspace, records)
    protected_path(workspace)
    require(workspace.stat().st_dev != Path("/").stat().st_dev, "Scratch must be on a separate filesystem.")
    require(not os.statvfs(workspace).f_flag & os.ST_NOEXEC,
            "The dedicated preparation filesystem must permit executing programs inside its stage3.")
    available = shutil.disk_usage(workspace).free
    ram_line = Path("/proc/meminfo").read_text(encoding="ascii").splitlines()[0].split()
    ram_bytes = int(ram_line[1]) * 1024
    require(available >= WORKSPACE_MIN, f"Preparation needs {WORKSPACE_MIN} available scratch bytes.")
    require(ram_bytes >= RAM_MIN, f"Preparation needs {RAM_MIN} physical RAM bytes.")
    return {"workspace_min_bytes": WORKSPACE_MIN, "ram_min_bytes": RAM_MIN,
            "workspace_available_before_bytes": available, "physical_ram_bytes": ram_bytes}


def check_regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode), f"Expected a regular file: {path}")
    return info.st_size


def isolate_mounts():
    os.unshare(os.CLONE_NEWNS)
    subprocess.run(("mount", "--make-rprivate", "/"), check=True, env=CHROOT_ENV)


class Work:
    def __init__(self, workspace):
        self.workspace = workspace
        self.run_dir = Path(tempfile.mkdtemp(dir=workspace, prefix="reference-"))
        self.root = self.run_dir / "root"
        self.root.mkdir()
        self.log = self.run_dir / "prepare.log"
        self.mounts = []

    def run(self, *argv, capture=False):
        command = [os.fspath(arg) for arg in argv]
        print(shlex.join(command), flush=True)
        with self.log.open("ab") as journal:
            journal.write(f"\n$ {shlex.join(command)}\n".encode("utf-8"))
            journal.flush()
            result = subprocess.run(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if capture else journal,
                stderr=journal, check=False, env=CHROOT_ENV, umask=0o022,
            )
            if capture:
                journal.write(result.stdout)
        require(result.returncode == 0, f"{command[0]} exited with {result.returncode}; see {self.log}")
        return result.stdout.decode("utf-8", errors="strict") if capture else None

    def chroot(self, *argv, offline=False, capture=False):
        prefix = ("unshare", "--net") if offline else ()
        return self.run(*prefix, "chroot", self.root, *argv, capture=capture)

    def mount(self, directory, filesystem, options):
        destination = self.root / directory
        require(destination.is_dir() and not destination.is_symlink(), f"Missing scratch directory {directory}.")
        self.run("mount", "-t", filesystem, "-o", options, filesystem, destination)
        self.mounts.append(destination)

    @contextlib.contextmanager
    def runtime(self):
        try:
            self.mount("proc", "proc", "nosuid,nodev,noexec")
            self.mount("sys", "sysfs", "ro,nosuid,nodev,noexec")
            self.mount("dev", "tmpfs", "size=4m,nosuid,noexec,mode=0755")
            for name, major, minor in (
                ("null", 1, 3), ("zero", 1, 5), ("full", 1, 7),
                ("random", 1, 8), ("urandom", 1, 9), ("tty", 5, 0),
            ):
                os.mknod(self.root / "dev" / name, stat.S_IFCHR | 0o666, os.makedev(major, minor))
                (self.root / "dev" / name).chmod(0o666)
            (self.root / "dev/shm").mkdir()
            (self.root / "dev/shm").chmod(0o1777)
            (self.root / "dev/pts").mkdir()
            (self.root / "dev/pts").chmod(0o755)
            self.mount("dev/pts", "devpts", "newinstance,nosuid,noexec,mode=0620,gid=5,ptmxmode=0666")
            for name, path in (("fd", "/proc/self/fd"), ("stdin", "/proc/self/fd/0"),
                               ("stdout", "/proc/self/fd/1"), ("stderr", "/proc/self/fd/2"),
                               ("ptmx", "/dev/pts/ptmx")):
                (self.root / "dev" / name).symlink_to(path)
            yield
        finally:
            for destination in reversed(self.mounts):
                self.run("umount", destination)
            self.mounts.clear()

    def unpack(self, archive, destination):
        self.run("tar", "--extract", "--file", archive, "--directory", destination,
                 "--numeric-owner", "--xattrs", "--xattrs-include=*", "--acls", "--same-permissions")


def usefile(path, content):
    path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    if path.is_symlink():
        path.unlink()
    path.write_text(content, encoding="ascii")
    path.chmod(0o644)


def lxqt_openbox_config(stock):
    """Keep the pinned Openbox defaults except the obsolete KDE launcher."""
    require(hashlib.sha256(stock).hexdigest() == LXQT_OPENBOX_STOCK_SHA256,
            "Unrecognized Openbox configuration. Review the LXQt Super+E binding before installing.")
    for original, replacement in (
            (b"<name>Konqueror</name>", b"<name>PCManFM-Qt</name>"),
            (b"<command>kfmclient openProfile filemanagement</command>", b"<command>/usr/bin/pcmanfm-qt</command>")):
        require(stock.count(original) == 1, "Missing or ambiguous LXQt file manager binding.")
        stock = stock.replace(original, replacement)
    return stock


def seed_lxqt_openbox(root):
    source = root / LXQT_OPENBOX_STOCK
    dest = root / LXQT_OPENBOX_TEMPLATE
    for directory in (root / "etc", root / "etc/xdg", source.parent, root / "etc/skel"):
        require(not directory.is_symlink() and directory.is_dir(), "Invalid LXQt configuration directory.")
    require(not source.is_symlink() and source.is_file(), "Missing regular Openbox configuration.")
    with source.open("rb") as stream:
        config = lxqt_openbox_config(stream.read(65537))
    require(hashlib.sha256(config).hexdigest() == LXQT_OPENBOX_SHA256, "Unexpected LXQt template digest.")
    for directory in (dest.parent.parent, dest.parent):
        require(not directory.is_symlink(), "Invalid LXQt template directory.")
        directory.mkdir(mode=0o700, exist_ok=True)
    require(not dest.is_symlink() and not dest.exists(), "Refusing to overwrite an existing Openbox template.")
    with dest.open("xb") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(config)


def compiler_jobs(processors, memory):
    """Give each compiler process 2 GiB of RAM."""
    return max(1, min(processors, memory // (2 * 1024**3)))


def configure_hardware(etc, profile):
    usefile(etc / "package.use/gentuix-hardware", profile.use)
    usefile(etc / "package.license/gentuix-hardware",
            "".join(f"{atom} {license}\n" for atom, license in profile.licenses.items()))


def configure_portage(work, desktop="none", *, init="systemd", hardware=None):
    etc = work.root / "etc/portage"
    profile = etc / "make.profile"
    require(profile.is_symlink(), "Stage3 Portage profile is missing.")
    profile.unlink()
    reference = ONLINE_DESKTOPS.get(desktop)
    profile_path = (OPENRC_CONSOLE_PROFILE if init == "openrc" else
                    reference.portage_profile if reference else PROFILE)
    profile.symlink_to(f"../../var/db/repos/gentoo/profiles/{profile_path}")
    require(profile.is_dir(), "Pinned Portage profile directory is missing.")
    usefile(etc / "repos.conf/gentoo.conf",
            "[gentoo]\nlocation = /var/db/repos/gentoo\nauto-sync = no\n")
    usefile(etc / "binrepos.conf/gentoo.conf",
            f"[gentoo]\npriority = 1\nsync-uri = {BINHOST}\n"
            "location = /var/cache/binpkgs\nverify-signature = true\n")
    jobs = compiler_jobs(len(os.sched_getaffinity(0)), os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
    with (etc / "make.conf").open("a", encoding="ascii") as conf:
        conf.write('\nACCEPT_LICENSE="-* @FREE"\nACCEPT_KEYWORDS="-* amd64"\n'
                   'GRUB_PLATFORMS="efi-64 pc"\n'
                   f'MAKEOPTS="-j{jobs}"\n'
                   'PKGDIR="/var/cache/binpkgs"\n'
                   'FEATURES="binpkg-request-signature"\n')
        if hardware:
            conf.write(f'VIDEO_CARDS="{HARDWARE_PROFILES[hardware].video_cards}"\n')
        elif reference:
            conf.write('VIDEO_CARDS="vmware"\n')
    if hardware:
        configure_hardware(etc, HARDWARE_PROFILES[hardware])
    if reference:
        usefile(etc / f"package.use/gentuix-{desktop}", reference.use)
    if desktop in PIPEWIRE_BELL_DESKTOPS:
        patch = Path(__file__).resolve().parents[1] / "data/patches/pipewire" / PIPEWIRE_BELL_FILE
        patch_bytes = patch.read_bytes()
        require(hashlib.sha256(patch_bytes).hexdigest() == PIPEWIRE_BELL_SHA256,
                "The pinned PipeWire X11 patch is missing or changed.")
        target = work.root / PIPEWIRE_BELL_TARGET
        target.parent.mkdir(parents=True, exist_ok=True)
        # Portage applies user patches as an unprivileged user. The private
        # preparation umask would otherwise cause it to skip this patch.
        for directory in PIPEWIRE_BELL_PATCH_DIRS:
            (work.root / directory).chmod(0o755)
        target.write_bytes(patch_bytes)
        target.chmod(0o644)
    installkernel_init = "-systemd" if init == "openrc" else "systemd"
    usefile(etc / "package.use/gentoo-installer-reference",
            "sys-boot/grub fonts -sdl -truetype themes\n"
            f"{KERNEL_ATOM} -debug -generic-uki -secureboot -test verify-sig\n"
            "sys-kernel/dracut -asciidoctor -dracut-cpio -systemd\n"
            f"sys-kernel/installkernel dracut {installkernel_init} -efistub -grub -refind -systemd-boot -ugrd -uki -ukify\n")
    dracut = 'hostonly="no"\nhostonly_cmdline="no"\n'
    if hardware:
        # Storage controllers may need firmware. NVIDIA modules load later from the root filesystem.
        dracut += ('early_microcode="yes"\nadd_drivers+=" ahci ext4 nvme "\n'
                   'omit_drivers+=" nvidia nvidia_drm nvidia_modeset nvidia_uvm "\n')
    else:
        dracut += 'early_microcode="no"\nfw_dir="/var/empty"\nadd_drivers+=" ahci ext4 "\n'
    usefile(work.root / "etc/dracut.conf.d/90-gentoo-installer-reference.conf", dracut)


def installed_packages(root):
    results = {}
    for installed in sorted((root / "var/db/pkg").glob("*/*/USE")):
        slot = installed.parent
        atom = f"={slot.parent.name}/{slot.name}"
        use = " ".join(sorted(set(installed.read_text(encoding="ascii").split())))
        counter = (slot / "COUNTER").read_text(encoding="ascii").strip()
        build_id = slot / "BUILD_ID"
        is_binpkg = build_id.is_file() and build_id.read_text(encoding="ascii").strip().isdigit()
        results[atom] = (counter, use, is_binpkg)
    require(results, "Could not read installed package state from Portage.")
    return results


def reviewed_packages(desktop, hardware=None):
    """Return the versions selected by the pinned tree when no binary package exists."""
    record = json.loads(REVIEWED_PACKAGES.read_text(encoding="ascii"))[desktop]
    require(record["revision"] == repository_pin(desktop).revision,
            "The reviewed package list belongs to another Gentoo tree.")
    return {*record["packages"], *(record["hardware"].get(hardware, ()) if hardware else ())}


def resolution_transactions(output, desktop="none", hardware=None):
    reviewed = reviewed_packages(desktop, hardware)
    records = []
    seen = set()
    unreviewed = set()
    for line in output.splitlines():
        row = re.match(r"^\[(binary|ebuild)\s+[^]]+\]\s+(\S+)(.*)$", line)
        if row is not None:
            method, selection, details = row.groups()
            cpv, _, repository = selection.partition("::")
            require(repository == "gentoo" and "/" in cpv, f"Unexpected Portage origin: {selection}")
            # With a separate ROOT, the same package may be a build dependency
            # in / and a runtime dependency in the target.
            target = re.match(r"\s+to\s+(/\S*)", details)
            key = selection, target[1].rstrip("/") if target else ""
            require(key not in seen, f"Duplicate Portage transaction: {selection}")
            seen.add(key)
            if method == "ebuild" and cpv not in reviewed:
                unreviewed.add(selection)
            # Portage omits the remote marker and changes the download size
            # after --fetchonly. Keep the slot, build ID, USE and USE_EXPAND.
            options = re.sub(r"(?:^|\s)[0-9.,]+\s+(?:B|KiB|MiB|GiB)\s*$", "", details)
            records.append((method, selection, options.strip()))
        else:
            require(not line.startswith(("[binary ", "[ebuild ")), "Malformed Portage transaction.")
            require(not line.startswith(("[blocks", "[uninstall")),
                    "Portage reports a package removal or blocker in the reference system.")
    require(not unreviewed, "Portage requires source transactions outside the reviewed reference: " +
            ", ".join(sorted(unreviewed)) + ".")
    require(records, "Portage did not report the reference package transactions.")
    return records


def reuse_binary_cache(work, previous_run):
    previous = previous_run.absolute()
    require(previous.parent == work.workspace and re.fullmatch(r"reference-[a-z0-9_]{8}", previous.name)
            and previous.resolve(strict=True) == previous,
            "Cache source must be an earlier reference work directory on this scratch mount.")
    attrs = previous.stat()
    require(attrs.st_uid == 0 and stat.S_ISDIR(attrs.st_mode) and attrs.st_mode & 0o077 == 0,
            "Earlier reference work directory must be private and owned by root.")
    dest = work.root / "var/cache/binpkgs"
    used = 0
    for relative in ("root/var/cache/binpkgs", "root/var/cache/binhost/gentoo"):
        source = previous / relative
        if not source.is_dir():
            continue
        require(source.resolve(strict=True) == source, "Symbolic links are invalid in the cache path.")
        for package in source.glob("*/*/*.gpkg.tar"):
            item = package.lstat()
            if not stat.S_ISREG(item.st_mode) or item.st_nlink != 1 or package.resolve(strict=True) != package:
                continue
            copy = dest / package.relative_to(source)
            for directory in (dest, copy.parent.parent, copy.parent):
                if not directory.is_dir():
                    directory.mkdir(parents=True)
                    directory.chmod(0o755)
            if copy.exists():
                continue
            shutil.copyfile(package, copy)
            copy.chmod(0o644)
            used += 1
    print(f"Seeded {used} binary cache files for Portage signature verification.", flush=True)


def prepare_packages(work, kernel_source, baseline, desktop="none", *, init="systemd", hardware=None, report):
    root = work.root
    distfiles = root / "var/cache/distfiles"
    distfiles.mkdir(parents=True, exist_ok=True)
    kernel_cache = distfiles / KERNEL_ARTIFACT
    shutil.copyfile(kernel_source, kernel_cache)
    kernel_cache.chmod(0o644)
    require(digest(kernel_cache, "sha512") == KERNEL_ARTIFACT_SHA512, "Kernel cache copy changed.")

    resolv = root / "etc/resolv.conf"
    previous = os.readlink(resolv) if resolv.is_symlink() else None
    previous_bytes = resolv.read_bytes() if resolv.is_file() and previous is None else None
    usefile(resolv, Path("/etc/resolv.conf").read_text(encoding="ascii"))
    reference = ONLINE_DESKTOPS.get(desktop)
    atoms = (*REFERENCE_PACKAGES, *reference.packages) if reference else REFERENCE_PACKAGES
    if init == "openrc":
        atoms += (OPENRC_CONSOLE_NETWORK,)
    if hardware:
        atoms += HARDWARE_PROFILES[hardware].packages
    emerge = ("emerge", *EMERGE_ARGS)
    if desktop in PIPEWIRE_BELL_DESKTOPS:
        # Portage accepts package names or slots in --usepkg-exclude.
        # The root atom separately pins the version that receives the patch.
        emerge += ("--usepkg-exclude=" + PIPEWIRE_PACKAGE,)
    try:
        with work.runtime():
            if desktop in PIPEWIRE_BELL_DESKTOPS:
                work.chroot("runuser", "-u", "portage", "--", "test", "-r", "/" + PIPEWIRE_BELL_TARGET,
                            offline=True)
            work.chroot("getuto")
            online = work.chroot(*emerge, "--usepkg=y", "--getbinpkg=y",
                                 "--pretend", "--verbose", *atoms, capture=True)
            expected = resolution_transactions(online, desktop, hardware)
            report("fetch_packages")
            work.chroot(*emerge, "--usepkg=y", "--getbinpkg=y", "--fetchonly",
                        *atoms)
            report("verify_packages")
            cached = work.chroot(*emerge, "--usepkg=y", "--getbinpkg=n",
                                 "--pretend", "--verbose", *atoms, offline=True, capture=True)
            require(sorted(resolution_transactions(cached, desktop, hardware)) == sorted(expected),
                    "The plan changed after fetching. Review the resolution logs before a new preparation.")
            report("merge_packages")
            work.chroot(*emerge, "--usepkg=y", "--getbinpkg=n", *atoms,
                        offline=True)
            report("build_initramfs")
            work.chroot("dracut", "--force", "--kver", KERNEL_RELEASE, "/" + BOOT_INITRAMFS, offline=True)
    finally:
        resolv.unlink()
        if previous is not None:
            resolv.symlink_to(previous)
        elif previous_bytes is not None:
            resolv.write_bytes(previous_bytes)
            resolv.chmod(0o644)

    resolution = package_resolution(root, baseline, repository_pin(desktop).revision)
    if hardware:
        missing = set(HARDWARE_PROFILES[hardware].packages) - {row["atom"] for row in resolution["packages"]}
        require(not missing, "The driver packages were not merged: " + ", ".join(sorted(missing)))
    if desktop in PIPEWIRE_BELL_DESKTOPS:
        require(any(row["atom"] == PIPEWIRE_BELL_ATOM and row["source"] == "source"
                    for row in resolution["packages"]),
                "This desktop requires PipeWire rebuilt from source with the X11 logout fix.")
        resolution["patches"] = [{"atom": PIPEWIRE_BELL_ATOM, "revision": PIPEWIRE_BELL_REVISION,
                                  "sha256": PIPEWIRE_BELL_SHA256}]
    return resolution


def package_resolution(root, baseline, revision=REVISION):
    installed = installed_packages(root)
    require(all(atom in installed for atom in REFERENCE_PACKAGES), "A required reference package was not merged.")
    packages = []
    for atom, (counter, use, binary) in sorted(installed.items()):
        prior = baseline.get(atom)
        if prior is not None and counter == prior[0]:
            source = "stage3"
        elif binary:
            source = "binary"
        else:
            source = "source"
        packages.append({"atom": atom, "source": source, "use": use})
    rows = "".join(f"{pkg['atom']}\t{pkg['source']}\t{pkg['use']}\n" for pkg in packages)
    return {"repository_revision": revision, "manifest_sha256": hashlib.sha256(rows.encode("ascii")).hexdigest(),
            "packages": packages, "exceptions": []}


def prepare_boot(work):
    root = work.root
    kernel = root / BOOT_KERNEL
    if not kernel.is_file():
        shutil.copy2(root / f"usr/src/linux-{KERNEL_RELEASE}/arch/x86/boot/bzImage", kernel)
    require(kernel.stat().st_size > 1024**2, "Prepared kernel is unexpectedly small.")
    require((root / BOOT_INITRAMFS).stat().st_size > 1024**2, "Prepared initramfs is unexpectedly small.")
    require((root / f"lib/modules/{KERNEL_RELEASE}/modules.dep").is_file(), "Kernel module index is missing.")
    require((root / "usr/lib/grub/x86_64-efi/normal.mod").is_file(), "GRUB x86-64 EFI modules are missing.")
    return {"version": KERNEL_RELEASE, "kernel": BOOT_KERNEL, "initramfs": BOOT_INITRAMFS,
            "loader": "grub-efi", "kernel_sha256": digest(root / BOOT_KERNEL),
            "initramfs_sha256": digest(root / BOOT_INITRAMFS)}


def snapshot(work):
    require(not work.mounts, "Refusing to snapshot a system tree with runtime mounts.")
    archive = work.run_dir / "rootfs.tar.zst"
    partial = archive.with_suffix(".zst.partial")
    require(not archive.exists() and not archive.is_symlink(), "A snapshot already exists in this run directory.")
    require(not partial.exists() and not partial.is_symlink(), "Review the unfinished snapshot before retrying.")
    for relative in ("var/cache/binhost", "var/cache/binpkgs", "var/cache/distfiles", "var/tmp/portage"):
        location = work.root / relative
        if location.is_dir() and not location.is_symlink():
            for entry in location.iterdir():
                if entry.is_dir() and not entry.is_symlink():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
    installed_bytes = int(work.run("du", "--one-file-system", "--summarize", "--block-size=1",
                                   work.root, capture=True).split()[0])
    available = shutil.disk_usage(work.run_dir).free
    require(available >= installed_bytes + 512 * 1024**2,
            f"Snapshot needs room for {installed_bytes} bytes of files plus 512 MiB. Available: {available} bytes.")
    partial.touch(mode=0o600, exist_ok=False)
    try:
        # Portage initializes its own trust anchor on each installed system.
        work.run("tar", "--create", "--file", partial, "--directory", work.root, "--one-file-system",
                 "--numeric-owner", "--xattrs", "--xattrs-include=*", "--acls", "--sparse",
                 "--exclude=./etc/portage/gnupg", "--exclude=./etc/portage/gnupg.getuto.tmp",
                 "--totals", "--use-compress-program=zstd -T2 -1", ".")
        work.run("zstd", "--test", "--", partial)
        with partial.open("rb") as stream:
            os.fsync(stream.fileno())
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
            size = os.fstat(stream.fileno()).st_size
        os.link(partial, archive)
    finally:
        partial.unlink()
    return {"path": archive.relative_to(work.workspace).as_posix(), "sha256": checksum,
            "size_bytes": size, "installed_bytes": installed_bytes}


def publish(work, result, filename="prepared-reference.json"):
    output = work.workspace / filename
    pending = work.run_dir / output.name
    with pending.open("x", encoding="ascii") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.link(pending, output)
    pending.unlink()
    for path in (work.run_dir, work.workspace):
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    print(f"Prepared reference system: {output}", flush=True)


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True, help="mounted ext4 scratch disk in the VM")
    parser.add_argument("--binary-cache-from", type=Path,
                        help="private reference work directory on the same scratch mount")
    parser.add_argument("--fetch-official", action="store_true", help="acquire and verify the pinned network sources")
    parser.add_argument("--init-system", choices=("systemd", "openrc"), default="systemd")
    for name in Sources._fields:
        parser.add_argument(f"--{name.replace('_', '-')}", type=Path)
    args = parser.parse_args(argv)
    local = [getattr(args, name) for name in Sources._fields]
    if args.fetch_official and any(local) or not args.fetch_official and not all(local):
        parser.error("Choose --fetch-official or supply all five read-only source files.")
    return args


def build_prepared(workspace, sources, resources, report, *, binary_cache_from=None, desktop="none", init="systemd",
                   hardware=None):
    name = online_material(desktop, init, hardware)
    require(name is not None, "No automatic preparation is defined for this desktop, init and hardware.")
    report("unpack_sources")
    stage3 = verify_stage(sources.stage3, sources.digests, sources.keyring,
                          stage_pin=OPENRC_STAGE if init == "openrc" else SYSTEMD_STAGE)
    verify_repository(sources.repo_archive, repository_pin(desktop))
    verify_kernel(sources.kernel_artifact)
    isolate_mounts()
    work = Work(workspace)
    print(f"Preparation journal: {work.log}", flush=True)
    work.unpack(sources.stage3, work.root)
    work.root.chmod(0o755)
    repository = work.root / "var/db/repos/gentoo"
    repository.mkdir(parents=True, exist_ok=True)
    repository.parent.chmod(0o755)
    repository.chmod(0o755)
    require(not any(repository.iterdir()), "Stage3 already contains an unpinned Portage repository.")
    work.unpack(sources.repo_archive, repository)
    configure_portage(work, desktop, init=init, hardware=hardware)
    if binary_cache_from is not None:
        reuse_binary_cache(work, binary_cache_from)
    report("resolve_packages")
    packages = prepare_packages(work, sources.kernel_artifact, installed_packages(work.root), desktop,
                                init=init, hardware=hardware, report=report)
    boot = prepare_boot(work)
    if desktop == "lxqt":
        seed_lxqt_openbox(work.root)
    if desktop == "i3":
        usefile(work.root / I3_CONFIG_PATH, I3_SESSION_CONFIG)
        usefile(work.root / I3_SESSION_PATH, I3_SESSION_ENTRY)
        work.chroot("i3", "-C", "-c", "/" + I3_CONFIG_PATH, offline=True)
    reference = ONLINE_DESKTOPS.get(desktop)
    required = set(OPENRC_CONSOLE_FILES if init == "openrc" else reference.session_files if reference else ())
    if hardware:
        required |= required_files(hardware, KERNEL_RELEASE)
    if required:
        missing = sorted(path for path in required if not (work.root / path).exists())
        require(not missing, f"The prepared {desktop} session lacks: " + ", ".join(missing))
    report("archive_system")
    tree = snapshot(work)
    result = {"schema_version": 1, "kernel_package": "gentoo-kernel-bin", "package_mode": "prefer_binary",
              "stage3": stage3, "system_tree": tree, "boot": boot,
              "dependency_resolution": packages, "resources": resources,
              "journal": work.log.relative_to(workspace).as_posix(),
              "kernel_artifact": {"filename": KERNEL_ARTIFACT, "sha512": KERNEL_ARTIFACT_SHA512}}
    if reference:
        result.update(desktop_profile=desktop, desktop_variant=session_variant(desktop, hardware))
    if hardware:
        result.update(desktop_profile=desktop, hardware_profile=hardware)
    if init == "openrc":
        result["init"] = init
    publish(work, result, name)


def require_new_manifest(workspace, desktop="none", *, init="systemd", hardware=None):
    name = online_material(desktop, init, hardware)
    require(name is not None, "No automatic preparation is defined for this desktop, init and hardware.")
    output = workspace / name
    require(not output.exists() and not output.is_symlink(), f"Existing result must be moved first: {output}")


def prepare_official(workspace, report, binary_cache_from=None, *, desktop="none", init="systemd", hardware=None):
    """Prepare an online reference while the caller owns the workspace lock."""
    workspace_info(workspace)
    require_new_manifest(workspace, desktop, init=init, hardware=hardware)
    sources = acquire(workspace, report, desktop, stage_pin=OPENRC_STAGE if init == "openrc" else SYSTEMD_STAGE)
    build_prepared(workspace, sources, workspace_info(workspace), report,
                   binary_cache_from=binary_cache_from, desktop=desktop, init=init, hardware=hardware)


def main(argv=None):
    os.umask(0o077)
    args = arguments(argv)

    def report(stage):
        print(stage, flush=True)

    try:
        workspace = args.workspace.resolve(strict=True)
        protected_path(workspace)
        with contextlib.ExitStack() as locks:
            resources = workspace_info(workspace)
            lock(workspace / ".gentoo-installer-reference.lock", locks)
            if args.fetch_official:
                prepare_official(workspace, report, args.binary_cache_from, init=args.init_system)
            else:
                sources = Sources(*(getattr(args, name).absolute() for name in Sources._fields))
                for source in sources:
                    check_regular(source)
                    require(os.statvfs(source).f_flag & os.ST_RDONLY, f"Source must be on a read-only mount: {source}")
                require_new_manifest(workspace, init=args.init_system)
                build_prepared(workspace, sources, resources, report, binary_cache_from=args.binary_cache_from,
                               init=args.init_system)
        return 0
    except (Refusal, OSError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(f"Preparation failed: {error}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
