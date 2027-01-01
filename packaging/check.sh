#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
export XDG_CONFIG_HOME="$stage/config" XDG_DATA_HOME="$stage/data"
for script in web/*.js; do node --check "$script"; done
node tests/money.js
python3 -B -m unittest discover -s tests
sh build.sh
deb_version=$(sed -n 's/^Version: //p' packaging/control)
version=$(printf '%s' "$deb_version" | tr '~' '-')
deb="xdrop-local_${deb_version}_all.deb"
archive="xdrop-$version.tar.gz"
test "$(dpkg-deb -f "dist/$deb" Version)" = "$deb_version"
case "$deb_version" in
  *~rc.*) dpkg --compare-versions "$deb_version" lt "${deb_version%%~*}" ;;
esac
dpkg-deb -x "dist/$deb" "$stage/deb"
# Compare the archived modes even when the caller uses a restrictive umask.
tar xzpf "dist/$archive" -C "$stage"

# The manifest covers every regular file and its mode in the portable tree.
(cd "$stage/xdrop" && LC_ALL=C find . -type f -printf '%m %P\n' | LC_ALL=C sort) > "$stage/actual"
cmp packaging/files.txt "$stage/actual"
test -z "$(find "$stage/xdrop" "$stage/deb" -type l -print -quit)"
doc="$stage/deb/usr/share/doc/xdrop-local"
python3 -IB packaging/check_docs.py . "$stage/xdrop" "$doc"
cat LICENSE web/OFL.txt | cmp - "$doc/copyright"
cmp LICENSE "$stage/xdrop/LICENSE"
cmp web/OFL.txt "$doc/web/OFL.txt"
cmp web/OFL.txt "$stage/xdrop/web/OFL.txt"
cmp web/Manrope.ttf "$stage/xdrop/web/Manrope.ttf"
if [ -d docs/visit ]; then
    cmp web/OFL.txt docs/visit/OFL.txt
    cmp web/Manrope.ttf docs/visit/Manrope.ttf
fi
# Fail closed on links in reviewed paths, including a linked directory.
(
    cd "$stage/xdrop"
    mv web web-source
    ln -s web-source web
    if python3 -IB packaging/stage.py "$stage/rejected" 2>"$stage/error"; then
        echo 'Accepted a linked package directory' >&2
        exit 1
    fi
    grep -q 'Missing or linked build input: web/' "$stage/error"
    rm web
    mv web-source web
)
echo "Verified release manifest and license notices"

# Check the actual installed tree, excluding the extraction root and DEBIAN.
size=$(dpkg-deb -f "dist/$deb" Installed-Size)
python3 -I - "$stage/deb" "$size" <<'PYTHON'
from pathlib import Path
import stat
import sys

total = 0
for path in Path(sys.argv[1]).rglob("*"):
    info = path.lstat()
    if stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
        total += (info.st_size + 1023) // 1024
    else:
        total += 1
if total != int(sys.argv[2]):
    sys.exit(f"Installed-Size mismatch: expected {total}, got {sys.argv[2]}")
print(f"Verified Installed-Size: {total} KiB")
PYTHON

# Rebuild from the portable archive. Prefer memory-backed staging where
# available, to catch filesystem-dependent metadata on disk-based runners.
rebuild_tmp="$stage"
if [ -d /dev/shm ] && [ -w /dev/shm ]; then
    rebuild_tmp=/dev/shm
fi
# Ignored or local files must never enter either artifact.
(
    cd "$stage/xdrop"
    touch web/local.csv tests/.env packaging/local.pem .github/local.log local.py guides/private.md
    mkdir web/private
    ln -s ../tests/.env web/private/link
    TMPDIR="$rebuild_tmp" TZ=UTC sh build.sh
    rm web/local.csv tests/.env packaging/local.pem .github/local.log local.py guides/private.md web/private/link
    rmdir web/private
)
cmp "dist/$deb" "$stage/xdrop/dist/$deb"
cmp "dist/$archive" "$stage/xdrop/dist/$archive"
echo "Verified byte-identical DEB and portable archive"
desktop-file-validate "$stage/deb/usr/share/applications/xdrop-local.desktop"
mkdir "$stage/runtime"
cp -r "$stage/xdrop/"*.py "$stage/xdrop/web" "$stage/runtime/"
diff -r "$stage/runtime" "$stage/deb/usr/share/xdrop-local"
(cd "$stage/xdrop" && python3 -B -m unittest discover -s tests)
(cd "$stage/deb/usr/share/xdrop-local" && PYTHONPATH=. python3 -B -m unittest discover -s "$stage/xdrop/tests")
