#!/bin/sh
# Build as a normal user. Use a fixed epoch unless the packager supplies one.
set -eu
cd -- "$(dirname -- "$0")"
umask 022
export LC_ALL=C
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-1797724800}"
build_dir=$(mktemp -d)
trap 'rm -rf -- "$build_dir"' EXIT
pkg="$build_dir/deb"
src="$build_dir/xdrop"
dest=dist
mkdir -p "$src" "$dest"
python3 -IB packaging/stage.py "$src"
deb_version=$(sed -n "s|^Version: ||p" "$src/packaging/control")
version=$(printf '%s' "$deb_version" | tr '~' '-')
test "$version" = "$(cd "$src" && python3 -EBs -c 'from version import VERSION; print(VERSION)')" || {
    echo 'Version mismatch between packaging/control and version.py' >&2
    exit 1
}
# Package a text heading in place of the repository artwork and demo.
sed -i '/^<!-- github-header -->$/,/^<!-- end github-header -->$/c\# XDrop\n\n**Your media. Your machine. Your rules.**\n\nSave media from public X (Twitter) posts on Linux and browse your gallery offline.' "$src/README.md"
tar --sort=name --mtime="@$SOURCE_DATE_EPOCH" --owner=0 --group=0 --numeric-owner -czf "$dest/xdrop-${version}.tar.gz" -C "$build_dir" xdrop
(
cd "$src"
install -Dm644 packaging/control "$pkg/DEBIAN/control"
install -Dm755 packaging/xdrop-local "$pkg/usr/bin/xdrop-local"
install -Dm644 packaging/xdrop-local.desktop "$pkg/usr/share/applications/xdrop-local.desktop"
install -Dm644 web/logo.svg "$pkg/usr/share/icons/hicolor/scalable/apps/xdrop-local.svg"
docdir="$pkg/usr/share/doc/xdrop-local"
install -d "$docdir"
install -m644 *.md LICENSE "$docdir/"
install -d "$docdir/guides"
install -m644 guides/*.md "$docdir/guides/"
install -Dm644 web/OFL.txt "$docdir/web/OFL.txt"
cat LICENSE web/OFL.txt > "$docdir/copyright"
mkdir -p "$pkg/usr/share/xdrop-local/web"
install -m644 ./*.py "$pkg/usr/share/xdrop-local/"
install -m644 web/* "$pkg/usr/share/xdrop-local/web/"
if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate packaging/xdrop-local.desktop
fi
)
# Debian Policy 5.6.20 counts KiB per installed object. Allocated blocks
# depend on the staging filesystem (notably for directories on tmpfs).
find "$pkg/usr" -printf '%y %s\n' > "$build_dir/sizes"
awk '
    { total += ($1 == "f" || $1 == "l") ? int(($2 + 1023) / 1024) : 1 }
    END { printf "Installed-Size: %d\n", total }
' "$build_dir/sizes" >> "$pkg/DEBIAN/control"
find "$pkg" -exec touch -d "@$SOURCE_DATE_EPOCH" {} +
dpkg-deb --root-owner-group -Zxz --build "$pkg" "$dest/xdrop-local_${deb_version}_all.deb"
(cd "$dest" && sha256sum "xdrop-local_${deb_version}_all.deb" "xdrop-${version}.tar.gz")
