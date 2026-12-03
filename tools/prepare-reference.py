#!/usr/bin/env python3
"""Prepare the pinned Gentoo console VM system in a dedicated scratch mount."""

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

STAGE3 = "stage3-amd64-desktop-systemd-20261122T164601Z.tar.xz"
RELEASE_SIGNER = "13EBBDBEDE7A12775DFDB1BABB572E0E2D182910"
REVISION = "06950562eaa70c506f4058308c71f2f24010aba4"
REPO_SHA256 = "5754cfef1898200cccc3623e0a33f602c884e54ca6c76d323993fc54c2dd5f79"
KERNEL_VERSION = "6.18.65"
KERNEL_RELEASE = f"{KERNEL_VERSION}-gentoo-dist-bin"
KERNEL_ATOM = f"=sys-kernel/gentoo-kernel-bin-{KERNEL_VERSION}"
KERNEL_ARTIFACT = f"gentoo-kernel-{KERNEL_VERSION}-1.amd64.gpkg.tar"
KERNEL_ARTIFACT_SIZE = 475852800
KERNEL_ARTIFACT_SHA512 = (
    "c727da2d55399b72c1f54a279258b06c98fb743169a02539316f65470cefed76152"
    "bf08428817484be0e3ac16d8f2f623da5974d720f93301b0fb7817308ecf0"
)
BOOT_KERNEL = f"boot/vmlinuz-{KERNEL_RELEASE}"
BOOT_INITRAMFS = f"boot/initramfs-{KERNEL_RELEASE}.img"
GRUB_ATOM = "=sys-boot/grub-2.14-r5"
DRACUT_ATOM = "=sys-kernel/dracut-112"
INSTALLKERNEL_ATOM = "=sys-kernel/installkernel-68-r1"
BOOT_PACKAGES = (GRUB_ATOM, DRACUT_ATOM, INSTALLKERNEL_ATOM, KERNEL_ATOM)
REFERENCE_PACKAGES = (*BOOT_PACKAGES, "=app-admin/sudo-1.9.17_p2-r1")
REVIEWED_EBUILDS = {
    f"{KERNEL_ATOM[1:]}:{KERNEL_VERSION}::gentoo",
    f"virtual/dist-kernel-{KERNEL_VERSION}:0/{KERNEL_VERSION}::gentoo",
    "sec-keys/openpgp-keys-kernel-20250702::gentoo",
}
BINHOST = "https://distfiles.gentoo.org/releases/amd64/binpackages/23.0/x86-64"
PROFILE = "default/linux/amd64/23.0/desktop/systemd"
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


class PreparationError(RuntimeError):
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
    require(os.geteuid() == 0 and os.uname().machine == "x86_64", "Use a root shell in an x86-64 VM.")
    require(os.path.ismount(workspace) and workspace != Path("/"), "Mount a dedicated scratch filesystem first.")
    attrs = workspace.stat()
    require(attrs.st_uid == 0 and attrs.st_mode & 0o022 == 0, "Scratch mount must be owned by root.")
    require(attrs.st_dev != Path("/").stat().st_dev, "Scratch must be on a separate filesystem.")
    mounts = subprocess.check_output(
        ["findmnt", "--noheadings", "--output", "FSTYPE", "--mountpoint", workspace],
        text=True, env=CHROOT_ENV,
    ).strip()
    require(mounts == "ext4", "This preparation path expects a dedicated ext4 scratch mount.")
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


def verify_sources(work, args):
    for source in (args.stage3, args.digests, args.keyring, args.repo_archive, args.kernel_artifact):
        check_regular(source)
    require(args.stage3.name == STAGE3, f"Expected the pinned stage3 {STAGE3}.")
    signed_payload = work.run_dir / "stage3-digests.txt"
    gpg_home = work.run_dir / "gpg"
    gpg_home.mkdir(mode=0o700)
    status = work.run("gpg", "--homedir", gpg_home, "--no-autostart", "--batch", "--no-default-keyring",
                      "--no-auto-key-retrieve", "--keyring", args.keyring, "--status-fd", "1",
                      "--output", signed_payload, "--decrypt", args.digests, capture=True)
    signatures = [line.split() for line in status.splitlines() if line.startswith("[GNUPG:] VALIDSIG ")]
    require(any(fields[-1] == RELEASE_SIGNER or fields[2] == RELEASE_SIGNER for fields in signatures),
            "DIGESTS lacks the pinned Gentoo Release Engineering signer.")
    section = ""
    candidates = []
    for line in signed_payload.read_text(encoding="ascii").splitlines():
        if line.startswith("#"):
            section = line[1:].strip()
        elif section == "SHA512 HASH":
            fields = line.split()
            if len(fields) == 2 and fields[1] == STAGE3:
                candidates.append(fields[0])
    require(len(candidates) == 1 and re.fullmatch("[0-9a-f]{128}", candidates[0]),
            "Signed DIGESTS does not identify the pinned stage3 exactly once.")
    require(digest(args.stage3, "sha512") == candidates[0], "Stage3 failed signed SHA512 verification.")
    require(digest(args.repo_archive) == REPO_SHA256, "Portage archive failed pinned SHA256 verification.")
    with tarfile.open(args.repo_archive, "r|*") as archive:
        archive.next()
        require(archive.pax_headers.get("comment") == REVISION, "Portage archive lacks the pinned Git revision.")
    require(args.kernel_artifact.name == KERNEL_ARTIFACT and
            args.kernel_artifact.stat().st_size == KERNEL_ARTIFACT_SIZE and
            digest(args.kernel_artifact, "sha512") == KERNEL_ARTIFACT_SHA512,
            "The upstream binary distribution kernel failed pinned size or SHA512 verification.")
    return {"sha256": digest(args.stage3), "size_bytes": args.stage3.stat().st_size,
            "filename": STAGE3, "sha512": candidates[0], "signer": RELEASE_SIGNER}


def usefile(path, content):
    path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    if path.is_symlink():
        path.unlink()
    path.write_text(content, encoding="ascii")
    path.chmod(0o644)


def configure_portage(work):
    etc = work.root / "etc/portage"
    profile = etc / "make.profile"
    require(profile.is_symlink(), "Stage3 Portage profile is missing.")
    profile.unlink()
    profile.symlink_to(f"../../var/db/repos/gentoo/profiles/{PROFILE}")
    require(profile.is_dir(), "Pinned Portage profile directory is missing.")
    usefile(etc / "repos.conf/gentoo.conf",
            "[gentoo]\nlocation = /var/db/repos/gentoo\nauto-sync = no\n")
    usefile(etc / "binrepos.conf/gentoo.conf",
            f"[gentoo]\npriority = 1\nsync-uri = {BINHOST}\n"
            "location = /var/cache/binpkgs\nverify-signature = true\n")
    with (etc / "make.conf").open("a", encoding="ascii") as conf:
        conf.write('\nACCEPT_LICENSE="-* @FREE"\nACCEPT_KEYWORDS="-* amd64"\n'
                   'GRUB_PLATFORMS="efi-64 pc"\nMAKEOPTS="-j1"\nPKGDIR="/var/cache/binpkgs"\n'
                   'FEATURES="binpkg-request-signature"\n')
    usefile(etc / "package.use/gentoo-installer-reference",
            "sys-boot/grub fonts -sdl -truetype themes\n"
            f"{KERNEL_ATOM} -debug -generic-uki -secureboot -test verify-sig\n"
            "sys-kernel/dracut -asciidoctor -dracut-cpio -systemd\n"
            "sys-kernel/installkernel dracut systemd -efistub -grub -refind -systemd-boot -ugrd -uki -ukify\n")
    usefile(work.root / "etc/dracut.conf.d/90-gentoo-installer-reference.conf",
            'hostonly="no"\nhostonly_cmdline="no"\nearly_microcode="no"\n'
            'fw_dir="/var/empty"\nadd_drivers+=" ahci ext4 "\n')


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


def resolution_transactions(output):
    records = []
    for line in output.splitlines():
        row = re.match(r"^\[(binary|ebuild)\s+[^]]+\]\s+(\S+)", line)
        if row is not None:
            method, selection = row.groups()
            require(method == "binary" or selection in REVIEWED_EBUILDS,
                    f"Portage requires a source transaction outside the reviewed reference: {selection}.")
            records.append((method, selection))
        else:
            require(not line.startswith(("[blocks", "[uninstall")),
                    "Portage reports a package removal or blocker in the reference system.")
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


def prepare_packages(work, kernel_source, baseline):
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
    try:
        with work.runtime():
            work.chroot("getuto")
            online = work.chroot("emerge", *EMERGE_ARGS, "--usepkg=y", "--getbinpkg=y",
                                 "--pretend", "--verbose", *REFERENCE_PACKAGES, capture=True)
            expected = resolution_transactions(online)
            work.chroot("emerge", *EMERGE_ARGS, "--usepkg=y", "--getbinpkg=y", "--fetchonly",
                        *REFERENCE_PACKAGES)
            cached = work.chroot("emerge", *EMERGE_ARGS, "--usepkg=y", "--getbinpkg=n",
                                 "--pretend", "--verbose", *REFERENCE_PACKAGES, offline=True, capture=True)
            require(sorted(resolution_transactions(cached)) == sorted(expected),
                    "The plan changed after fetching. Review the resolution logs before a new preparation.")
            work.chroot("emerge", *EMERGE_ARGS, "--usepkg=y", "--getbinpkg=n", *REFERENCE_PACKAGES,
                        offline=True)
            work.chroot("dracut", "--force", "--kver", KERNEL_RELEASE, "/" + BOOT_INITRAMFS, offline=True)
    finally:
        resolv.unlink()
        if previous is not None:
            resolv.symlink_to(previous)
        elif previous_bytes is not None:
            resolv.write_bytes(previous_bytes)
            resolv.chmod(0o644)

    return package_resolution(root, baseline)


def package_resolution(root, baseline):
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
    return {"repository_revision": REVISION, "manifest_sha256": hashlib.sha256(rows.encode("ascii")).hexdigest(),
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
        work.run("tar", "--create", "--file", partial, "--directory", work.root, "--one-file-system",
                 "--numeric-owner", "--xattrs", "--xattrs-include=*", "--acls", "--sparse",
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
    for name in ("stage3", "digests", "keyring", "repo-archive", "kernel-artifact"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv=None):
    os.umask(0o077)
    args = arguments(argv)
    try:
        args.workspace = args.workspace.resolve(strict=True)
        for name in ("stage3", "digests", "keyring", "repo_archive", "kernel_artifact"):
            source = getattr(args, name).absolute()
            check_regular(source)
            require(os.statvfs(source).f_flag & os.ST_RDONLY, f"Source must be on a read-only mount: {source}")
            setattr(args, name, source)
        resources = workspace_info(args.workspace)
        output = args.workspace / "prepared-reference.json"
        require(not output.exists() and not output.is_symlink(), f"Existing result must be moved first: {output}")
        isolate_mounts()
        work = Work(args.workspace)
        print(f"Preparation journal: {work.log}", flush=True)
        stage3 = verify_sources(work, args)
        work.unpack(args.stage3, work.root)
        work.root.chmod(0o755)
        repository = work.root / "var/db/repos/gentoo"
        repository.mkdir(parents=True, exist_ok=True)
        repository.parent.chmod(0o755)
        repository.chmod(0o755)
        require(not any(repository.iterdir()), "Stage3 already contains an unpinned Portage repository.")
        work.unpack(args.repo_archive, repository)
        configure_portage(work)
        if args.binary_cache_from is not None:
            reuse_binary_cache(work, args.binary_cache_from)
        packages = prepare_packages(work, args.kernel_artifact, installed_packages(work.root))
        boot = prepare_boot(work)
        tree = snapshot(work)
        result = {"schema_version": 1, "kernel_package": "gentoo-kernel-bin", "package_mode": "prefer_binary",
                  "stage3": stage3, "system_tree": tree, "boot": boot,
                  "dependency_resolution": packages, "resources": resources,
                  "journal": work.log.relative_to(args.workspace).as_posix(),
                  "kernel_artifact": {"filename": KERNEL_ARTIFACT, "sha512": KERNEL_ARTIFACT_SHA512}}
        publish(work, result)
        return 0
    except (PreparationError, OSError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(f"Preparation failed: {error}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
