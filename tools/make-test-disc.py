"""Pack the local build and its verification files onto a secondary virtual CD."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import pycdlib


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output_iso", type=Path)
    parser.add_argument("--livegui-smoke", action="store_true", help="include the guest smoke procedure")
    parser.add_argument("--public-keyring", type=Path, help="include a public keyring for an already signed build")
    args = parser.parse_args()

    bundle = args.bundle
    checksum = bundle.with_name(bundle.name + ".sha256")
    signature = checksum.with_name(checksum.name + ".asc")
    if args.public_keyring and not signature.is_file():
        parser.error("--public-keyring requires a signed checksum")
    inputs = [bundle, checksum, signature]
    if args.public_keyring:
        inputs.append(args.public_keyring)
    if args.output_iso.resolve() in {entry.resolve() for entry in inputs}:
        parser.error("output ISO must be separate from its inputs")
    disc = pycdlib.PyCdlib()
    disc.new(interchange_level=3, rock_ridge="1.09", vol_ident="INSTALLER")
    try:
        disc.add_file(str(bundle), iso_path="/BUNDLE.TGZ;1", rr_name=bundle.name)
        disc.add_file(str(checksum), iso_path="/BUNDLE.SHA;1", rr_name=checksum.name)
        if signature.is_file():
            disc.add_file(str(signature), iso_path="/BUNDLE.ASC;1", rr_name=signature.name)
        if args.public_keyring:
            disc.add_file(str(args.public_keyring), iso_path="/KEYRING.GPG;1", rr_name="publisher.gpg")
        if args.livegui_smoke:
            probe = Path(__file__).with_name("livegui-smoke.sh")
            disc.add_file(str(probe), iso_path="/SMOKE.SH;1", rr_name=probe.name)
        with TemporaryDirectory(prefix=".installer-disc-", dir=args.output_iso.parent) as directory:
            temporary = Path(directory) / "installer.iso"
            disc.write(str(temporary))
            temporary.replace(args.output_iso)
    finally:
        disc.close()


if __name__ == "__main__":
    main()
