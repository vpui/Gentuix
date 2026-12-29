# SPDX-License-Identifier: GPL-2.0-or-later
"""Acquire and verify the fixed inputs of the Gentoo reference system."""

import gzip
import hashlib
import os
from pathlib import Path
import re
from runpy import run_path
import stat
import subprocess
import tarfile
import tempfile
import zlib
from typing import NamedTuple

from reference_storage import MIB, SAFE_ENV, Refusal
from reference_wizard import protected_path


RELEASE_KEY = "13EBBDBEDE7A12775DFDB1BABB572E0E2D182910"
REPO = "f5a036feff2b29f8008c3ebbeb6dd0789bc8e37d"
REPO_TAR_SHA256 = "d41d755c4228b9f0c511b4b19b8a9662997aa38ff06a281a20c0eb751eefed21"
REPO_TAR_SIZE = 330762240
REPO_ARCHIVE = "portage-f5a036f.tar.gz"
KERNEL_ARTIFACT = "gentoo-kernel-6.18.68-1.amd64.gpkg.tar"
KERNEL_ARTIFACT_SIZE = 476508160
KERNEL_ARTIFACT_SHA512 = (
    "48a449363b7d256ac267e8d1fcc4bccbb3002f087c01c084ffca1c3b66d64c8ac515"
    "c152e62ce7442440fb53d0ed5a305ad0eeb136ae528a19e66ccc6251f4fc"
)
MIRRORS = ("distfiles.gentoo.org", "distfiles-cdn.gentoo.org", "gentoo.osuosl.org")
AUTOBUILDS = "/releases/amd64/autobuilds/"
CURL_ERRORS = {
    6: "DNS could not resolve the mirror.",
    7: "Could not connect to the mirror.",
    18: "The transfer ended before the complete file arrived.",
    22: "The mirror did not serve the requested artifact.",
    23: "Could not write the download. Check free space and the workspace filesystem.",
    28: "The transfer timed out. Check the connection and retry.",
    35: "Could not establish a TLS connection. Check the system clock and network.",
    56: "The connection failed while receiving the artifact.",
    60: "Could not verify the mirror certificate. Check the system clock and trusted CA certificates.",
    63: "The artifact exceeds its expected download size.",
    77: "Could not load the trusted CA certificates.",
}
KERNEL_DIRECTORY = "/pub/proj/dist-kernel/binpkg/amd64/6.18/"
REPO_URL = "https://github.com/gentoo-mirror/gentoo.git"
RELEASE_KEYRING = Path(__file__).resolve().parents[1] / "data/bootstrap/gentoo-weekly.gpg"


class Sources(NamedTuple):
    stage3: Path
    digests: Path
    keyring: Path
    repo_archive: Path
    kernel_artifact: Path


class StagePin(NamedTuple):
    filename: str
    directory: str
    size_bytes: int
    sha512: str


SYSTEMD_STAGE = StagePin(
    "stage3-amd64-desktop-systemd-20261220T170102Z.tar.xz",
    AUTOBUILDS + "20261220T170102Z/", 917501540,
    "5abe014fa98bee4ee8f452ff7f0e134d1f02f63ab3084b56e4b2505728afeb28b373"
    "b540ce6c29656a0a5e9c964da643b8ce9cbab0eb2b5fd6cc703986719ae0",
)
OPENRC_STAGE = StagePin(
    "stage3-amd64-desktop-openrc-20261220T170102Z.tar.xz",
    AUTOBUILDS + "20261220T170102Z/", 913103152,
    "103b7cea5fb3a15dbe1f930c5034c79e7333d0894cbe3ea4524669c8007ed827a26f"
    "352ffd13a7f1c1cbb1685995758f5d4b48e63535ab630700853920b73487",
)


class RepositoryPin(NamedTuple):
    revision: str
    name: str
    tar_bytes: int
    tar_sha256: str


def repository_pin():
    return RepositoryPin(REPO, REPO_ARCHIVE, REPO_TAR_SIZE, REPO_TAR_SHA256)


def open_regular(path, *, trusted=True):
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or (trusted and (info.st_uid or info.st_mode & 0o022)):
        os.close(fd)
        raise Refusal(f"Expected a protected root-owned regular file: {path}")
    return os.fdopen(fd, "rb")


def verify_digests(digests, keyring, *, stage_pin=SYSTEMD_STAGE):
    with open_regular(digests, trusted=False) as signed, open_regular(keyring, trusted=False) as key:
        if os.fstat(signed.fileno()).st_size > 64 * 1024 or os.fstat(key.fileno()).st_size > MIB:
            raise Refusal("The stage3 signature or Gentoo keyring exceeds its size limit.")
        checked = subprocess.run(
            ("gpgv", "--status-fd", "2", "--output", "-", "--keyring", f"/proc/self/fd/{key.fileno()}",
             f"/proc/self/fd/{signed.fileno()}"),
            pass_fds=(key.fileno(), signed.fileno()), capture_output=True, env=SAFE_ENV, timeout=30,
        )
    if checked.returncode or not any(
        line.startswith(b"[GNUPG:] VALIDSIG ") and line.split()[-1] == RELEASE_KEY.encode("ascii")
        for line in checked.stderr.splitlines()
    ):
        raise Refusal("The stage3 DIGESTS signer is not the pinned Gentoo release key.")
    candidates = re.findall(rb"(?m)^# SHA512 HASH\r?\n([0-9a-f]{128})[ \t]+" +
                            re.escape(stage_pin.filename.encode("ascii")) + rb"\r?$", checked.stdout)
    if candidates != [stage_pin.sha512.encode("ascii")]:
        raise Refusal("The signed DIGESTS does not describe the pinned stage3 hash exactly once.")


def verify_stage(stage, digests, keyring, *, stage_pin=SYSTEMD_STAGE):
    if stage.name != stage_pin.filename:
        raise Refusal(f"Expected the pinned stage3 {stage_pin.filename}.")
    verify_digests(digests, keyring, stage_pin=stage_pin)
    with open_regular(stage, trusted=False) as source:
        size = os.fstat(source.fileno()).st_size
        if size != stage_pin.size_bytes:
            raise Refusal("The stage3 size does not match the pinned image.")
        sha512, sha256 = hashlib.sha512(), hashlib.sha256()
        for block in iter(lambda: source.read(MIB), b""):
            sha512.update(block)
            sha256.update(block)
    if sha512.hexdigest() != stage_pin.sha512:
        raise Refusal("The stage3 bytes do not match the signed manifest.")
    return {"filename": stage_pin.filename, "sha512": stage_pin.sha512, "signer": RELEASE_KEY,
            "sha256": sha256.hexdigest(), "size_bytes": size}


def verify_file(path, algorithm, checksum, size=None):
    with open_regular(path, trusted=False) as source:
        if size is not None and os.fstat(source.fileno()).st_size != size:
            raise Refusal(f"The size of {path.name} differs from its pinned size.")
        if hashlib.file_digest(source, algorithm).hexdigest() != checksum:
            raise Refusal(f"{path.name} failed pinned {algorithm.upper()} verification.")


def verify_repository(path, pin=None):
    pin = pin or repository_pin()
    with open_regular(path, trusted=False) as source:
        if os.fstat(source.fileno()).st_size > 128 * MIB:
            raise Refusal("The compressed Portage archive exceeds its size limit.")
        digest, size = hashlib.sha256(), 0
        try:
            with gzip.GzipFile(fileobj=source) as expanded:
                for block in iter(lambda: expanded.read(MIB), b""):
                    size += len(block)
                    if size > pin.tar_bytes:
                        raise Refusal("The Portage archive expands beyond its pinned size.")
                    digest.update(block)
        except (EOFError, gzip.BadGzipFile, zlib.error) as error:
            raise Refusal("The compressed Portage archive is damaged.") from error
        if size != pin.tar_bytes or digest.hexdigest() != pin.tar_sha256:
            raise Refusal("The Portage archive differs from the pinned export.")
        source.seek(0)
        with tarfile.open(fileobj=source, mode="r|gz") as archive:
            archive.next()
            if archive.pax_headers.get("comment") != pin.revision:
                raise Refusal("The Portage archive lacks the pinned Git revision.")


def verify_kernel(path):
    if path.name != KERNEL_ARTIFACT:
        raise Refusal(f"Expected the pinned distribution kernel {KERNEL_ARTIFACT}.")
    verify_file(path, "sha512", KERNEL_ARTIFACT_SHA512, KERNEL_ARTIFACT_SIZE)


OVERLAY_URL = "https://codeberg.org/hyproverlay/hyproverlay.git"


class HyprlandSources(NamedTuple):
    overlay: Path
    distfiles: Path


def run_fetch(*command, env=SAFE_ENV, timeout=630):
    subprocess.run(command, stdin=subprocess.DEVNULL, env=env, check=True, timeout=timeout)


def fetch_file(path, directory, limit, verify):
    fetch_url(path, [f"https://{mirror}{directory}{path.name}" for mirror in MIRRORS], limit, verify,
              image=directory.startswith(AUTOBUILDS))


def fetch_url(path, urls, limit, verify, *, image=False, options=()):
    failures = []
    refused = 0
    # Allow large files to complete over slower links. The idle guard still aborts stalled connections.
    seconds = max(120, min(3600, 60 + (limit + MIB - 1) // MIB * 2))
    for url in urls:
        mirror = url.split("/")[2]
        try:
            run_fetch("curl", "--disable", "--fail", "--silent", "--show-error", "--proto", "=https",
                      "--connect-timeout", "15", "--speed-limit", "1024", "--speed-time", "30",
                      "--max-time", str(seconds), "--retry", "1", "--retry-max-time", str(seconds + 15),
                      "--max-filesize", str(limit), *options, "--output", str(path), url, timeout=seconds * 2 + 20)
            verify(path)
            return
        except subprocess.CalledProcessError as error:
            detail = CURL_ERRORS.get(error.returncode, f"curl failed ({error.returncode}).")
            failures.append(f"{mirror}: {detail}")
            refused += error.returncode == 22
        except subprocess.TimeoutExpired:
            failures.append(f"{mirror}: The transfer exceeded the overall time limit.")
        except (Refusal, OSError, subprocess.SubprocessError) as error:
            failures.append(f"{mirror}: {error}")
        path.unlink(missing_ok=True)
    advice = ""
    if image and refused == len(urls):
        advice = (" Gentoo mirrors withdraw older images. As root, copy the stage3 and DIGESTS from the same Gentoo build "
                  f"to the workspace, for example as reference-sources/{path.name}, and retry.")
    raise Refusal(f"Could not acquire verified {path.name}. {'; '.join(failures)}{advice}")


def fetch_commit(repository, url, revision):
    """Fetch one commit into a new bare repository. Return the command and environment for reading it."""
    env = {**SAFE_ENV, "HOME": str(repository.parent), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1"}
    git = ("git", "-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
           "-c", "http.followRedirects=false", "-c", "http.lowSpeedLimit=1024", "-c", "http.lowSpeedTime=30")
    run_fetch(*git, "init", "--quiet", "--bare", "--template=", str(repository), env=env)
    run_fetch(*git, "-C", str(repository), "fetch", "--quiet", "--depth=1", "--no-tags",
              "--no-recurse-submodules", url, revision, env=env)
    run_fetch(*git, "-C", str(repository), "update-ref", "--no-deref", "HEAD", revision, env=env)
    return (*git, "-C", str(repository)), env


def fetch_repository(archive, pin):
    git, env = fetch_commit(archive.parent / "repository.git", REPO_URL, pin.revision)
    tar = archive.with_suffix("")
    run_fetch(*git, "archive", "--format=tar", f"--output={tar}", pin.revision, env=env)
    run_fetch("gzip", "-n", "-1", "--", str(tar))


def cached_file(cache, name, fetch, verify):
    target = cache / name
    if target.exists() or target.is_symlink():
        try:
            verify(target)
        except (OSError, Refusal, tarfile.TarError):
            pass
        else:
            return target
    with tempfile.TemporaryDirectory(prefix=".incoming-", dir=cache) as temporary:
        pending = Path(temporary) / name
        fetch(pending)
        verify(pending)
        pending.chmod(0o600)
        with open_regular(pending, trusted=False) as source:
            os.fsync(source.fileno())
        os.replace(pending, target)
        directory = os.open(cache, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    return target


def workspace_sources(workspace, desktop="none", *, stage_pin=SYSTEMD_STAGE):
    cache = workspace / "reference-sources"
    return Sources(cache / stage_pin.filename, cache / (stage_pin.filename + ".DIGESTS"), RELEASE_KEYRING,
                   cache / repository_pin().name, cache / KERNEL_ARTIFACT)


def acquire(workspace, report, desktop="none", *, stage_pin=SYSTEMD_STAGE):
    protected_path(workspace)
    paths = workspace_sources(workspace, desktop, stage_pin=stage_pin)
    pin = repository_pin()
    cache = paths.stage3.parent
    cache.mkdir(mode=0o700, exist_ok=True)
    protected_path(cache)
    if cache.stat().st_mode & 0o077:
        raise Refusal("The source cache must be accessible only to the administrator.")
    if cache.stat().st_dev != workspace.stat().st_dev:
        raise Refusal("The source cache must be on the designated workspace filesystem.")
    protected_path(RELEASE_KEYRING)

    def metadata(path):
        verify_digests(path, RELEASE_KEYRING, stage_pin=stage_pin)

    def stage_bytes(path):
        verify_file(path, "sha512", stage_pin.sha512, stage_pin.size_bytes)

    def download(name, directory, limit, verify):
        return cached_file(cache, name, lambda path: fetch_file(path, directory, limit, verify), verify)

    # Download the small signed index before spending space on large artifacts.
    report("fetch_sources")
    download(paths.digests.name, stage_pin.directory, 64 * 1024, metadata)
    report("fetch_stage3")
    download(paths.stage3.name, stage_pin.directory, stage_pin.size_bytes, stage_bytes)
    report("fetch_repository")
    cached_file(cache, paths.repo_archive.name, lambda path: fetch_repository(path, pin),
                lambda path: verify_repository(path, pin))
    report("fetch_kernel")
    download(paths.kernel_artifact.name, KERNEL_DIRECTORY, KERNEL_ARTIFACT_SIZE, verify_kernel)
    return paths


def acquire_hyprland(workspace, report):
    """Fetch the pinned Hyprland recipes and their upstream archives. The caller already owns the source cache."""
    cache = workspace / "reference-sources"
    protected_path(cache)
    script = Path(__file__).with_name("resolve-hyprland.py")
    protected_path(script)
    audit = run_path(str(script))
    revision = audit["HYPROVERLAY"]

    def verify_overlay(path):
        verify_file(path, "sha256", audit["HYPROVERLAY_EXPORT_SHA256"])

    def fetch_overlay(path):
        repository = path.parent / "overlay.git"
        _, env = fetch_commit(repository, OVERLAY_URL, revision)
        try:
            audit["export_overlay"](repository, path, env)
        except ValueError as error:
            raise Refusal(f"The Hyprland repository differs from the audited export: {error}") from error

    report("fetch_repository")
    overlay = cached_file(cache, f"hyproverlay-{revision[:7]}.tar", fetch_overlay, verify_overlay)
    records = overlay_records(overlay)
    report("fetch_sources")
    for source in audit["PUBLISHED_SOURCES"]:
        size, checksum = records[source.filename]
        cached_file(cache, source.filename,
                    # GitHub serves these archives from a second host. Only the pinned hash is trusted.
                    lambda path, source=source, size=size, checksum=checksum: fetch_url(
                        path, [audit["source_url"](source)], size,
                        lambda file: verify_file(file, "sha512", checksum, size),
                        options=("--location", "--proto-redir", "=https", "--max-redirs", "3")),
                    lambda path, size=size, checksum=checksum: verify_file(path, "sha512", checksum, size))
    return HyprlandSources(overlay, cache)


def overlay_records(overlay):
    """Read the size and SHA-512 of each upstream archive from the verified recipes."""
    records = {}
    with tarfile.open(overlay) as archive:
        for entry in archive:
            if entry.name.endswith("/Manifest"):
                for line in archive.extractfile(entry).read().decode("ascii").splitlines():
                    fields = line.split()
                    if fields and fields[0] == "DIST":
                        records[fields[1]] = int(fields[2]), dict(zip(fields[3::2], fields[4::2]))["SHA512"]
    return records
