"""Verify the manual in the checkout, portable tree and Debian documentation directory."""
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

GUIDES = ("setup", "downloads", "gallery", "proxies")
BADGES = (
    ("LICENSE", "mit"),
    ("#installation-on-linux", "linux"),
    ("guides/setup.md#requirements", "python"),
    ("#installation-on-linux", "packages"),
    ("#privacy-and-network-access", "privacy"),
)
RELEASES = "https://github.com/rmnvngrdv/XDrop/releases/"


def check_header(readme):
    header, separator, _ = readme.partition("<!-- end github-header -->")
    if not separator or not header.startswith("<!-- github-header -->\n"):
        sys.exit("Missing GitHub header markers")
    if '<img src="docs/readme/xdrop.svg"' not in header or 'srcset="docs/readme/xdrop-small.svg"' not in header:
        sys.exit("Missing desktop or mobile banner")
    badges = re.findall(r'<a href="([^"]+)"><img src="docs/readme/(\w+)\.svg" alt="[^"]+"></a>', header)
    if tuple(badges) != BADGES:
        sys.exit("Incorrect badge links or order")
    tag = re.search(re.escape(RELEASES) + r"tag/v(\d+\.\d+\.\d+)\)", readme)
    if not tag:
        sys.exit("Missing stable release tag")
    version = tag[1]
    files = (f"xdrop-local_{version}_all.deb", f"xdrop-{version}.tar.gz", "SHA256SUMS")
    intro = header.partition("docs/visit/")[0]
    for name in files:
        if f'href="{RELEASES}download/v{version}/{name}"' not in intro:
            sys.exit(f"Missing download above the preview: {name}")


def check_links(root, documents):
    # Only open Markdown files named in the release manifest. The manual uses
    # inline links and plain ATX headings, including Russian and Chinese titles.
    headings = {}
    for file, text in documents.items():
        titles = re.findall(r"^#{1,6} (.+)$", text, re.M)
        headings[file] = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in titles}
    for file, text in documents.items():
        for number, line in enumerate(text.splitlines(), 1):
            where = f"{file.name}:{number}"
            for match in re.finditer(r'(!?)\[[^]]*\]\(([^)]+)\)|(href|src|srcset)="([^"]+)"', line):
                image, markdown, attr, html = match.groups()
                try:
                    url = urlsplit(markdown or html)
                except ValueError:
                    sys.exit(f"Malformed link in {where}")
                if url.scheme == "https" and url.hostname:
                    if image or attr in ("src", "srcset"):
                        sys.exit(f"External artwork in {where}")
                    continue
                target = (file.parent / unquote(url.path)).resolve() if url.path else file
                if url.scheme or url.netloc or root not in target.parents or not target.is_file():
                    sys.exit(f"Invalid local link in {where}")
                if url.fragment and unquote(url.fragment) not in headings.get(target, ()):
                    sys.exit(f"Missing heading for link in {where}")


def check_docs(root, paths, repository):
    docs = {}
    for path in paths:
        file = root / path
        if file.resolve() != file or not file.is_file():
            sys.exit(f"Missing or linked documentation: {path}")
        docs[file] = file.read_text(encoding="utf-8")
    readme = docs[root / "README.md"]
    if repository:
        check_header(readme)
    elif not readme.startswith("# XDrop\n") or "docs/" in readme or "github-header" in readme:
        sys.exit("Repository artwork in offline README")
    for name in GUIDES:
        path = f"guides/{name}.md"
        if f"]({path})" not in readme or "](../README.md)" not in docs.get(root / path, ""):
            sys.exit(f"Missing guide navigation for {name}")
    check_links(root, docs)


if __name__ == "__main__":
    source, portable, deb = (Path(arg).resolve() for arg in sys.argv[1:])
    entries = (source / "packaging/files.txt").read_text(encoding="utf-8").splitlines()
    paths = [line.split()[1] for line in entries if re.fullmatch(r"644 (guides/)?[^/]+\.md", line)]
    check_docs(source, paths, (source / "docs").is_dir())
    check_docs(portable, paths, False)
    check_docs(deb, paths, False)
    for path in paths:
        content = (portable / path).read_bytes()
        if content != (deb / path).read_bytes() or (path != "README.md" and content != (source / path).read_bytes()):
            sys.exit(f"Packaged documentation differs: {path}")
    print("Verified documentation, links and headings in all three trees")
