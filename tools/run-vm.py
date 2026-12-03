"""Boot an unmodified Gentoo ISO, with the Stage A bundle on a read-only drive."""

import argparse
import pathlib
import shutil
import subprocess
import tempfile


def file_path(value: str) -> pathlib.Path:
    path = pathlib.Path(value).resolve()
    if not path.is_file():
        raise argparse.ArgumentTypeError(f"Nie znaleziono pliku {path}")
    return path


def drive_path(path: pathlib.Path) -> str:
    return str(path).replace(",", ",,")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iso", required=True, type=file_path)
    parser.add_argument("--uefi-code", required=True, type=file_path)
    parser.add_argument("--uefi-vars", required=True, type=file_path)
    parser.add_argument("--bundle", required=True, type=file_path)
    parser.add_argument("--qemu", default="qemu-system-x86_64")
    parser.add_argument("--memory", type=int, default=4096, help="RAM w MiB (domyślnie 4096)")
    parser.add_argument("--accel", choices=("tcg", "kvm", "whpx"), default="tcg")
    parser.add_argument("--qmp", type=int, metavar="PORT")
    parser.add_argument("--serial", type=pathlib.Path, metavar="PLIK")
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    qemu = shutil.which(args.qemu)
    if qemu is None:
        parser.error("Nie znaleziono QEMU. Podaj ścieżkę przez --qemu.")

    checksum = file_path(str(args.bundle) + ".sha256")
    with tempfile.TemporaryDirectory(prefix="gentoo-installer-vm-") as folder:
        case = pathlib.Path(folder)
        firmware_vars = case / "vars.fd"
        shutil.copyfile(args.uefi_vars, firmware_vars)
        package = case / "package"
        package.mkdir()
        shutil.copyfile(args.bundle, package / args.bundle.name)
        shutil.copyfile(checksum, package / checksum.name)

        command = [
            qemu, "-machine", "q35", "-accel", args.accel, "-m", str(args.memory),
            "-smp", "2", "-boot", "order=d", "-vga", "std", "-nic", "user",
            "-drive", f"if=pflash,unit=0,format=raw,readonly=on,file={drive_path(args.uefi_code)}",
            "-drive", f"if=pflash,unit=1,format=raw,file={drive_path(firmware_vars)}",
            "-drive", f"if=ide,media=cdrom,readonly=on,file={drive_path(args.iso)}",
            "-drive", f"if=virtio,format=raw,readonly=on,file=fat:ro:{drive_path(package)}",
            "-monitor", "none",
        ]
        if args.accel == "tcg":
            command += ["-cpu", "max"]
        if args.headless:
            command += ["-display", "none"]
        if args.qmp:
            command += ["-qmp", f"tcp:127.0.0.1:{args.qmp},server=on,wait=off"]
        if args.serial:
            command += ["-serial", f"file:{args.serial.resolve()}"]
        return subprocess.call(command)


if __name__ == "__main__":
    raise SystemExit(main())
