# Contributing to XDrop

Start with the smallest change that solves one reproducible problem. Describe the affected version, expected result and actual result. Use synthetic post IDs, paths and media in shared examples.

## Local development

Use an ordinary Linux account. A current Python 3 interpreter with SQLite is sufficient for the offline suite. Install Node.js for syntax checks and Debian tools for packaging.

```sh
python3 -B -m unittest discover -s tests -v
for script in web/*.js; do node --check "$script"; done
sh build.sh
```

For an isolated interactive session point XDrop to a disposable profile.

```sh
profile=$(mktemp -d)
XDG_CONFIG_HOME="$profile/config" XDG_DATA_HOME="$profile/data" \
  sh run.sh --no-browser --output "$profile/downloads" --port 0
```

Open the printed address on this computer. Test keyboard navigation, narrow and wide windows, light and dark themes and the affected paths in Russian, English and Simplified Chinese. The user interface is served by the Python launcher. Opening the HTML directly will bypass session setup.

For gallery work, use synthetic files and separate source and destination profiles. Test an empty destination index, renamed files, identical copies with different tags, a missing folder, concurrent tabs, cancellation and repeated import. Check that media and the duplicate index stay byte-identical. Keep all collection exports private.

Exercise page sizes 24, 48 and 96. Try a valid and invalid jump, an incomplete scan and a search immediately followed by a page or size change. Check keyboard navigation across the last item on a page. Verify that closing the gallery releases its server view and reopening it in the same tab restores the visible file.

For editor changes, keep a second draft open while the original task completes. Verify that its text never enters the active queue and that a retry respects the saved options. Check feedback with focus, hover, a hidden tab and a second warning. Record any movement of the form or its actions.

## Reproducing packages

Run `sh packaging/check.sh` from a clean checkout. It checks the installed size against the extracted files, rebuilds from the portable source archive and compares both output files byte for byte. It uses `/dev/shm` for the second build when writable. To compare machines, use the same commit, the same `SOURCE_DATE_EPOCH` (or unset it on both systems) and compare the SHA-256 lines in the build logs. For differences, record the versions of dpkg-deb, xz, GNU tar and gzip.

Keep `Installed-Size` independent of the filesystem. Follow [Debian Policy §5.6.20](https://www.debian.org/doc/debian-policy/ch-controlfields.html#installed-size) when counting files and directories. Never use allocated block counts from `du`.

## Pull requests

1. Make a branch for one fix or feature. Keep local paths, history, saved URLs and release binaries out of Git.
2. Add a regression test that reproduces the problem without network access. Prefer temporary directories and mocks at provider or stream boundaries.
3. Document visible behavior and storage changes. Keep translations, help and defaults consistent.
4. Run the checks above. Include results, remaining limitations and before/after screenshots when the UI changes. Remove identifying material from examples.
5. Review the diff, licenses and package contents. The maintainer decides when to tag and publish.

## Release checklist

- Update `version.py`, `packaging/control` and CHANGELOG together. Keep a migration path for earlier profiles.
- For a stable release, update the README links for the DEB, portable archive, SHA256SUMS and release notes together with the [setup guide](guides/setup.md) commands. Check the version and filenames against the release assets. Keep public downloads on the current stable release during candidate testing.
- Keep the GitHub artwork and download buttons inside the README header markers. Link user guides with relative paths. Verify navigation from both offline packages and the repository.
- Run the suite from the working tree, the extracted tarball and the extracted Debian payload. Validate the desktop entry. Check the font and MIT notices in both builds.
- On a disposable Mint profile, smoke-test installation, upgrade, single and batch download, pause/quit/restart, duplicate checks, gallery, CSV and shutdown. Record any environments not tested.
- Run `git diff --check`. Confirm that no personal data, generated media or secrets are tracked. Verify remote repository settings before making a public release.
- Tag the reviewed commit, then distribute the two matching packages with their SHA-256 checksums. Do not replace a published tag.

You can suggest changes in English or Russian. Contributions must be compatible with the MIT license. Retain third-party notices.

## Preparing a public repository

Check the [publication checklist](PUBLICATION.md) and [third-party notices](THIRD_PARTY.md). Check both author and committer email addresses before the first push. Keep private audit reports off GitHub.

The release manifest in packaging/files.txt lists file modes and paths, sorted in the C locale. Review each new input individually. Keep the site and repository-only graphics outside the installers. Run the package checks with GNU find, tar, coreutils, dpkg-deb, xz, gzip, Node.js, Python 3 and desktop-file-utils. The rebuild adds disposable files and a symlink to check that unrelated data stays out of both packages.
