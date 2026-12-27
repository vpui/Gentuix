#!/bin/sh
set -eu
export LC_ALL=C
umask 022

[ "$#" -eq 2 ] || { [ "$#" -eq 3 ] && [ "$1" = binary-minimal ]; } || exit 2
kind=$1
name=$2
case "$name" in
    gentoo-installer-*) ;;
    *) exit 2 ;;
esac
case "$name" in *[!A-Za-z0-9._+-]*) exit 2;; esac

mkdir -p dist
output=$(mktemp -d dist/.bundle.XXXXXXXX)
temporary=
trap 'rm -rf -- "$output"; [ -z "$temporary" ] || rm -rf -- "$temporary"' EXIT
trap 'exit 1' HUP INT TERM
temporary=$(mktemp -d /tmp/gentoo-installer-bundle.XXXXXXXX)
base=$temporary/$name
mkdir "$base"

case "$kind" in
    binary|binary-minimal)
        mkdir -p "$base/bin" "$base/data/profiles" "$base/data/locales" "$base/data/bootstrap" "$base/tools" "$base/docs"
        install -m 755 gentoo-installer "$base/"
        install -m 644 LICENSE README.md README.pl.md THIRD_PARTY.md VERSION "$base/"
        install -m 644 assets/OFL.txt "$base/OFL.txt"
        install -m 755 build/installer-fb-dynamic "$base/bin/installer-fb"
        install -m 755 build/installer-x11 build/installer-wizard "$base/bin/"
        install -m 644 docs/*.md docs/*.txt docs/*.png docs/livegui-020-szkic.json "$base/docs/"
        install -m 644 data/wizard.css data/reviewed-packages.json data/nvidia-devices.json "$base/data/"
        install -m 644 data/profiles/*.ini "$base/data/profiles/"
        install -m 644 data/locales/*.ini "$base/data/locales/"
        install -m 644 data/bootstrap/gentoo-weekly.gpg data/bootstrap/livegui.iso.asc "$base/data/bootstrap/"
        install -D -m 644 data/patches/pipewire/x11-bell-idempotent.patch \
            "$base/data/patches/pipewire/x11-bell-idempotent.patch"
        install -m 644 data/patches/pipewire/COPYING "$base/data/patches/pipewire/"
        install -m 755 build/prepared-gate tools/install-reference.py tools/prepare-reference.py \
            tools/prepare-hyprland.py tools/render-hyprland.py tools/resolve-hyprland.py \
            tools/hyprland-live-probe.sh tools/livegui-smoke.sh tools/make-test-disc.py \
            tools/release-signature.sh build/minimal-kexec-probe tools/minimal-boot-probe.sh tools/minimal-boot-compact.sh \
            tools/minimal-inspect.sh tools/minimal-reference.py "$base/tools/"
        install -m 644 tools/reference_storage.py tools/reference_wizard.py tools/reference_sources.py tools/reference_profiles.py tools/reference_hardware.py tools/hyprland_session.py \
            tools/hyprland-share-picker.py tools/hyprland-audio-probe.py tools/hyprland-portal-probe.c "$base/tools/"
        if [ "$kind" = binary-minimal ]; then
            runtime=$3
            mkdir "$base/data/bootstrap/compact"
            if [ -f "$runtime/runtime.json" ]; then
                mkdir "$base/tools/minimal-runtime" "$base/data/bootstrap/fonts"
                install -m 644 -- "$runtime/runtime.json" "$base/data/bootstrap/compact/"
                install -m 644 -- tools/minimal-runtime/assemble.py tools/minimal-runtime/fonts.conf \
                    tools/minimal-runtime/pre-pivot.sh tools/minimal-runtime/start-gui.sh \
                    tools/minimal-runtime/start-local tools/minimal-runtime/xorg.conf "$base/tools/minimal-runtime/"
                install -m 644 -- assets/LiberationSans-Regular.ttf assets/LiberationSans-Bold.ttf \
                    "$base/data/bootstrap/fonts/"
            else
                install -m 644 -- "$runtime/gentoo" "$runtime/gentoo.igz" "$runtime/SHA256SUMS" "$base/data/bootstrap/compact/"
                (cd "$base/data/bootstrap/compact" && sha256sum --strict -c SHA256SUMS)
            fi
        fi
        ;;
    source)
        tar --exclude=__pycache__ --exclude='*.pyc' -cf "$temporary/source.tar" \
            .gitattributes .gitignore .github CHANGELOG.md CONTRIBUTING.md LICENSE README.md README.pl.md \
            THIRD_PARTY.md VERSION Makefile gentoo-installer assets data docs src tests tools
        tar -xf "$temporary/source.tar" -C "$base"
        find "$base" -type d -exec chmod 755 {} +
        find "$base" -type f -exec chmod 644 {} +
        chmod 755 "$base/gentoo-installer" "$base"/tools/*.sh
        ;;
    *)
        exit 2
        ;;
esac

(
    cd "$base"
    find . -type f ! -path ./MANIFEST.sha256 -print0 | sort -z > ../files
    xargs -0 sha256sum < ../files > MANIFEST.sha256
)
tar --format=gnu --sort=name --owner=0 --group=0 --numeric-owner \
    --mtime="@${SOURCE_DATE_EPOCH:-0}" -cf "$output/$name.tar" -C "$temporary" "$name"
gzip -n "$output/$name.tar"
(
    cd "$output"
    sha256sum -- "$name.tar.gz" > "$name.tar.gz.sha256"
)
mv -- "$output/$name.tar.gz" "$output/$name.tar.gz.sha256" dist/
