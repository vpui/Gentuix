# SPDX-License-Identifier: GPL-2.0-or-later
"""Acquire and verify the fixed inputs of the Gentoo reference system."""

import gzip
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import tarfile
import tempfile
import zlib
from typing import NamedTuple

from reference_storage import MIB, SAFE_ENV, Refusal
from reference_wizard import protected_path


RELEASE_KEY = "13EBBDBEDE7A12775DFDB1BABB572E0E2D182910"
REPO = "06950562eaa70c506f4058308c71f2f24010aba4"
REPO_TAR_SHA256 = "2ffdb026b8dad3b6dbfa8612193f3fda020a4ca4333d653b8e53f2ba29fbf4b9"
REPO_TAR_SIZE = 333547520
REPO_ARCHIVE = "portage-0695056.tar.gz"
KERNEL_ARTIFACT = "gentoo-kernel-6.18.65-1.amd64.gpkg.tar"
KERNEL_ARTIFACT_SIZE = 475852800
KERNEL_ARTIFACT_SHA512 = (
    "c727da2d55399b72c1f54a279258b06c98fb743169a02539316f65470cefed76152"
    "bf08428817484be0e3ac16d8f2f623da5974d720f93301b0fb7817308ecf0"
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
    "stage3-amd64-desktop-systemd-20261122T164601Z.tar.xz",
    AUTOBUILDS + "20261122T164601Z/", 905503944,
    "a83a4a5b5f46b73655848931d19891579e37bbe85792e38a52e69d8f9b7205938356"
    "a5cec5157feef16bcda07560847c4f2e0319d342925b41e8499de148b955",
)
OPENRC_STAGE = StagePin(
    "stage3-amd64-desktop-openrc-20261122T164601Z.tar.xz",
    AUTOBUILDS + "20261122T164601Z/", 898364208,
    "7303caf1ce26ba6830625e4ac271032d8c1a7231c75501834b2e09ba79b6ae56b7bb"
    "7c95fe5ed8ff6582caf2ff57fe41b7f9265207ad6838d7e396ec46fc2c85",
)


class RepositoryPin(NamedTuple):
    revision: str
    name: str
    tar_bytes: int
    tar_sha256: str


PLASMA_REPOSITORY = RepositoryPin(
    "78e149f278c5b2c18bc06e3159c31d9a0828f34e", "portage-78e149f.tar.gz", 221194240,
    "0445c4a69caa8e2158ca7c642fe66246c9ec94f57391c3e2e0be61ffff748c5b",
)


def repository_pin(desktop="none"):
    if desktop == "plasma":
        return PLASMA_REPOSITORY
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


def run_fetch(*command, env=SAFE_ENV, timeout=630):
    subprocess.run(command, stdin=subprocess.DEVNULL, env=env, check=True, timeout=timeout)


def fetch_file(path, directory, limit, verify):
    failures = []
    refused = 0
    # Allow large files to complete over slower links. The idle guard still aborts stalled connections.
    seconds = max(120, min(3600, 60 + (limit + MIB - 1) // MIB * 2))
    for mirror in MIRRORS:
        url = f"https://{mirror}{directory}{path.name}"
        try:
            run_fetch("curl", "--disable", "--fail", "--silent", "--show-error", "--proto", "=https",
                      "--connect-timeout", "15", "--speed-limit", "1024", "--speed-time", "30",
                      "--max-time", str(seconds), "--retry", "1", "--retry-max-time", str(seconds + 15),
                      "--max-filesize", str(limit), "--output", str(path), url, timeout=seconds * 2 + 20)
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
    if refused == len(MIRRORS) and directory.startswith(AUTOBUILDS):
        advice = (" Gentoo mirrors withdraw older images. As root, copy the stage3 and DIGESTS from the same Gentoo build "
                  f"to the workspace, for example as reference-sources/{path.name}, and retry.")
    raise Refusal(f"Could not acquire verified {path.name}. {'; '.join(failures)}{advice}")


def fetch_repository(archive, pin):
    repository = archive.parent / "repository.git"
    env = {**SAFE_ENV, "HOME": str(archive.parent), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"}
    git = ("git", "-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
           "-c", "http.followRedirects=false", "-c", "http.lowSpeedLimit=1024", "-c", "http.lowSpeedTime=30")
    run_fetch(*git, "init", "--quiet", "--bare", "--template=", str(repository), env=env)
    run_fetch(*git, "-C", str(repository), "fetch", "--quiet", "--depth=1", "--no-tags",
              "--no-recurse-submodules", REPO_URL, pin.revision, env=env)
    tar = archive.with_suffix("")
    run_fetch(*git, "-C", str(repository), "archive", "--format=tar", f"--output={tar}", pin.revision, env=env)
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
                   cache / repository_pin(desktop).name, cache / KERNEL_ARTIFACT)


def acquire(workspace, report, desktop="none", *, stage_pin=SYSTEMD_STAGE):
    protected_path(workspace)
    paths = workspace_sources(workspace, desktop, stage_pin=stage_pin)
    pin = repository_pin(desktop)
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
