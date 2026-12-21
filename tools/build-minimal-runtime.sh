#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Assemble the compact addendum from the locally verified Gentoo LiveGUI tree.
set -euo pipefail
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT
umask 022

[[ ( $# -eq 3 || $# -eq 4 ) && $EUID -eq 0 ]] || {
    echo "Usage (root): $0 VERIFIED_ISO_FILES VERIFIED_SQUASHFS_TREE OUTPUT_DIRECTORY [VERIFIED_ISO_FOR_RECIPE]" >&2
    exit 2
}
project=$(cd -- "$(dirname -- "$0")/.." && pwd)
files=$(realpath -e -- "$1")
source=$(realpath -e -- "$2")
output=$(realpath -m -- "$3")
recipe_iso=
if [[ $# -eq 4 ]]; then
    recipe_iso=$(realpath -e -- "$4")
    modules_dirs=("$source/usr/lib/modules/"*)
    [[ ${#modules_dirs[@]} -eq 1 && -d ${modules_dirs[0]} ]]
    version=${modules_dirs[0]##*/}
    compiler_lib=$(find "$source/usr/lib/gcc/x86_64-pc-linux-gnu" -mindepth 2 -maxdepth 2 -name libgcc_s.so.1 -printf '%h\n' | sort -V | tail -n 1)
    [[ -d $compiler_lib ]]
    (
        cd -- "$files"
        python3 -c 'import json; d = json.load(open("source.json")); print(*(d["files"][n]["sha256"] + "  " + n for n in ("gentoo", "gentoo.igz")), sep="\n")' |
            sha256sum --strict -c
    )
else
    version=7.2.5-gentoo-dist
    compiler_lib=$source/usr/lib/gcc/x86_64-pc-linux-gnu/15
    (
        cd -- "$files"
        printf '%s\n' \
            '35a94a8810b8e297a3dbf3573e67e4b4ce3b977a6d988384c68c43f09a7a6480  gentoo' \
            'f8b518dc46c95c9e723c350cf35da9046e933f4c9a3d28866cf7472dde1d7597  gentoo.igz' |
            sha256sum --strict -c
    )
fi
[[ -d $source/usr/lib/modules/$version && -x $project/build/installer-wizard ]]

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
stage=$work/cpio/gentoo-compact-stage
root=$stage/gui/root
profile=$project/tools/minimal-runtime

copy_from_gentoo() {
    local path=$1 input=$source$1 destination=$root$1
    [[ $path == /* && -f $input ]] || { printf 'Missing Gentoo file %s\n' "$path" >&2; return 1; }
    if [[ $input == "$compiler_lib/"lib* ]]; then
        destination=$root/usr/lib64/${path##*/}
    fi
    if [[ ! -f $destination ]]; then
        install -D -m "$(stat -Lc '%a' "$input" | sed -E 's/^[0-7]+([0-7]{3})$/\1/')" \
            -- "$input" "$destination"
    fi
}

include_elf() {
    local elf=$1 dependency dependencies
    if [[ $elf == "$project/"* ]]; then
        dependencies=$(ROOT="$source" LD_LIBRARY_PATH="$compiler_lib" lddtree -l --no-auto-root "$elf")
    else
        dependencies=$(ROOT="$source" LD_LIBRARY_PATH="$compiler_lib" lddtree -l "$elf")
    fi
    while IFS= read -r dependency; do
        case "$dependency" in
            "$source/"*) copy_from_gentoo "${dependency#"$source"}" ;;
            "$project/"*) ;; # The application's files are copied separately.
            /*) copy_from_gentoo "$dependency" ;;
            *) printf 'Unresolved dependency for %s: %s\n' "$elf" "$dependency" >&2; return 1 ;;
        esac
    done <<< "$dependencies"
}

mkdir -p "$root"/{etc,usr/bin,usr/lib,usr/lib64,dev,proc,sys,run/udev,run/NetworkManager,tmp,var/log,home/installer}
chmod 1777 "$root/tmp"
chown 1000:100 "$root/home/installer"
ln -s usr/bin "$root/bin"
ln -s usr/lib "$root/lib"
ln -s usr/lib64 "$root/lib64"
ln -s bash "$root/usr/bin/sh"
printf 'root:x:0:0:root:/root:/bin/sh\ninstaller:x:1000:100:Gentoo Installer:/home/installer:/bin/sh\n' > "$root/etc/passwd"
printf 'root:x:0:\nusers:x:100:installer\n' > "$root/etc/group"
printf 'passwd: files\ngroup: files\nhosts: files dns\n' > "$root/etc/nsswitch.conf"
printf '127.0.0.1 localhost\n::1 localhost\n' > "$root/etc/hosts"
ln -s ../run/NetworkManager/resolv.conf "$root/etc/resolv.conf"

for binary in bash env Xorg xset xauth xkbcomp curl; do
    include_elf "/usr/bin/$binary"
done
include_elf "$project/build/installer-wizard"
for module in drivers/modesetting_drv.so input/libinput_drv.so libfb.so libshadow.so libwfb.so; do
    path=/usr/lib64/xorg/modules/$module
    if [[ -f $source$path ]]; then
        include_elf "$path"
    fi
done
for module in drivers/modesetting_drv.so input/libinput_drv.so; do
    [[ -f $root/usr/lib64/xorg/modules/$module ]]
done

for path in /usr/share/X11/xkb /usr/share/xkeyboard-config-2 /usr/share/X11/locale \
            /usr/share/X11/rgb.txt /usr/share/libinput /usr/share/mime; do
    if [[ -e $source$path || -L $source$path ]]; then
        mkdir -p -- "$root$(dirname -- "$path")"
        cp -a -- "$source$path" "$root$path"
    fi
done
[[ -d $root/usr/share/X11/xkb || -d $root/usr/share/xkeyboard-config-2 ]]
[[ -d $root/usr/share/libinput ]]
copy_from_gentoo /etc/ssl/certs/ca-certificates.crt
install -Dm 644 -- "$profile/fonts.conf" "$root/etc/fonts/fonts.conf"
install -Dm 644 -- "$profile/xorg.conf" "$root/etc/X11/installer.conf"
install -Dm 644 -- "$project/assets/LiberationSans-Regular.ttf" "$root/usr/share/fonts/truetype/LiberationSans-Regular.ttf"
install -Dm 644 -- "$project/assets/LiberationSans-Bold.ttf" "$root/usr/share/fonts/truetype/LiberationSans-Bold.ttf"

app=$root/opt/gentoo-installer
mkdir -p "$app/bin"
install -m 644 -- "$project/VERSION" "$app/"
install -m 755 -- "$project/build/installer-wizard" "$app/bin/"
cp -a -- "$project/data" "$app/"
rm -rf -- "$app/data/bootstrap"
chown -R 0:0 "$app"
find "$app/data" -type d -exec chmod 755 {} +
find "$app/data" -type f -exec chmod 644 {} +

modules=$stage/modules/$version
mkdir -p "$modules"
for driver in vmwgfx e1000 speakup_soft dm-multipath binfmt_misc vfat nls_cp437 nls_iso8859-1 nls_utf8; do
    drivers=$(modprobe -d "$source" -S "$version" --ignore-install --show-depends "$driver")
    while read -r action path; do
        if [[ $action == insmod && $path == "$source/"*"/$version/"* ]]; then
            install -Dm 644 -- "$path" "$modules/${path#*"/$version/"}"
        fi
    done <<< "$drivers"
done
[[ -n $(find "$modules" -name 'vmwgfx.ko*' -print -quit) ]]
for path in modules.builtin modules.builtin.modinfo modules.order; do
    install -m 644 -- "$source/usr/lib/modules/$version/$path" "$modules/"
done
install -Dm 755 -- "$profile/start-gui.sh" "$stage/gui/start-gui.sh"
install -Dm 755 -- "$profile/start-local" "$stage/start-local"
install -Dm 644 -- "$profile/pre-pivot.sh" "$work/cpio/usr/lib/dracut/hooks/pre-pivot/75-gentoo-compact.sh"

if [[ -n $recipe_iso ]]; then
    mkdir -p "$root/usr/share/i18n"
    cp -a -- "$source/usr/share/i18n/locales" "$root/usr/share/i18n/"
    copy_from_gentoo /usr/share/i18n/charmaps/UTF-8.gz
    python3 "$profile/make-recipe.py" "$recipe_iso" "$files" "$work/cpio" "$output" "$version" "${compiler_lib#"$source"}"
    exit 0
fi

mkdir -p "$root/usr/lib/locale"
localedef --no-archive -i C -f UTF-8 "$root/usr/lib/locale/C.utf8"
mkdir -p "$work/depmod/usr/lib"
ln -s usr/lib "$work/depmod/lib"
ln -s "$stage/modules" "$work/depmod/usr/lib/modules"
depmod -b "$work/depmod" "$version"
cpio=("$source/lib64/ld-linux-x86-64.so.2" --library-path "$source/lib64" "$source/usr/bin/gcpio")

mkdir -p -- "$output"
temporary=$(mktemp -d "$output/.compact.XXXXXXXX")
trap 'rm -rf -- "$work" "$temporary"' EXIT
install -m 644 -- "$files/gentoo" "$temporary/gentoo"
cat -- "$files/gentoo.igz" > "$temporary/gentoo.igz"
(
    cd -- "$work/cpio"
    find . -exec touch -h -d "@${SOURCE_DATE_EPOCH:-0}" -- {} +
    find . -print0 | sort -z | "${cpio[@]}" --null --create --format=newc --reproducible --quiet | gzip -n -1
) >> "$temporary/gentoo.igz"
(
    cd -- "$temporary"
    sha256sum gentoo gentoo.igz > SHA256SUMS
)
mv -- "$temporary/gentoo" "$temporary/gentoo.igz" "$temporary/SHA256SUMS" "$output/"
du -h -- "$output/gentoo" "$output/gentoo.igz"
