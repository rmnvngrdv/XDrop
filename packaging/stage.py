"""Copy reviewed inputs into an empty portable tree without requiring Git."""
from pathlib import Path
import re
import shutil
import sys


def stage(target):
    manifest = Path("packaging/files.txt")
    if manifest.is_symlink() or manifest.parent.is_symlink():
        sys.exit("Refusing a linked release manifest")
    for line in manifest.read_text(encoding="utf-8").splitlines():
        # A fixed mode makes builds independent of the checkout and umask.
        match = re.fullmatch(r"(644|755) ([A-Za-z0-9._/-]+)", line)
        if not match or any(p in ("", ".", "..") for p in match[2].split("/")):
            sys.exit("Invalid path or mode in release manifest")
        source = Path(match[2])
        if any(p.is_symlink() for p in (source, *source.parents)) or not source.is_file():
            sys.exit(f"Missing or linked build input: {source}")
        dest = target / source
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            sys.exit(f"Duplicate build input: {source}")
        shutil.copyfile(source, dest)
        dest.chmod(int(match[1], 8))


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
