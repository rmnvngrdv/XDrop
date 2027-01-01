# Set up XDrop on Linux

[Download XDrop 2.3.0](https://github.com/rmnvngrdv/XDrop/releases/tag/v2.3.0) · [Changelog](../CHANGELOG.md) · [Back to XDrop](../README.md)

[Requirements](#requirements) · [Upgrading](#upgrading) · [Debian package](#debian-package) · [Portable installation](#portable-installation) · [Try a temporary profile](#try-a-temporary-profile) · [First launch](#first-launch) · [Local data](#local-data) · [Troubleshooting and removal](#troubleshooting-and-removal) · [Preview the site offline](#preview-the-site-offline) · [Development](#development)

XDrop saves media from public X posts to a folder you control. It runs a small Python server on your Linux computer and opens a browser tab on the same machine. No X account, API key, subscription or hosted XDrop service is required to download media.

| System | Package | Tested coverage |
| --- | --- | --- |
| Linux Mint 22.1 | DEB or portable | Tested the installed DEB and the portable archive. Compatibility checks include a disposable 2.2.4 profile. |
| Debian, Ubuntu and compatible systems | DEB if dependencies resolve | Expected to work. A desktop installation on each distribution remains unverified. |
| Other Linux distributions | Portable archive | Requires the runtime below. Package names and desktop integration vary. |

## Requirements

Use Linux with Python 3.8 or later, the standard library including SQLite, CA certificates and a current browser. No pip or npm install is needed.

- Install `xdg-utils` for folder actions and `xdg-user-dirs` for the system download location.
- Install `ffmpeg` for GIF creation, audio extraction and video thumbnails.
- [Proxy connections](proxies.md) use curl 7.68 or newer. Keyring integration requires `secret-tool` and an unlocked Secret Service. VLESS additionally requires Xray-core.
- Install a CJK font such as `fonts-noto-cjk` if Chinese characters are missing.

## Upgrading

Before upgrading from 2.2.4, finish active transfers or pause and wait for the queue to be saved. Save any session-only proxy data you want to keep and quit XDrop. Back up the XDrop folders in your XDG configuration and data directories. Install the new package over the existing one. Keep the same desktop account and keyring.

For a portable upgrade, keep the old program directory until you have checked the new copy. Extract the archive into a fresh directory. Both launchers use the same profile.

## Debian package

Download the stable DEB, close any older running instance with the power button and open the package with the system installer. Or run the following from the download directory.

```sh
sudo apt install ./xdrop-local_2.3.0_all.deb
xdrop-local
```

Run XDrop as your regular user. You can also launch it from the applications menu. There is no startup service.

## Portable installation

Extract the portable archive into a fresh directory and run the launcher. From a Git checkout, run only `sh run.sh` in the project root.

```sh
tar -xzf xdrop-2.3.0.tar.gz
cd xdrop
sh run.sh
```

### Try a temporary profile

For a test run with separate settings, use a temporary profile from the extracted directory. The regular launcher shares your existing profile with the installed application.

```sh
profile=$(mktemp -d) || exit 1
mkdir -p "$profile/downloads"
XDG_CONFIG_HOME="$profile/config" XDG_DATA_HOME="$profile/data" \
  sh run.sh --port 0 --output "$profile/downloads"
```

The temporary profile isolates settings and local databases. It still runs as your desktop user. Avoid entering credentials or connecting a real account during a test.

## First launch

XDrop opens in your browser in Russian. To switch languages, click the gear, choose **English** in the first menu and click **Сохранить**.

XDrop remembers the language you choose in Settings. Russian, English and Simplified Chinese are available in both themes.

See [your first download](../README.md#your-first-download) and [where files go](downloads.md#folders-and-file-names).

## Local data

The UI binds to IPv4 loopback. XDrop has no advertising or analytics. An online lookup sends the numeric post ID to FxTwitter and may fall back to VxTwitter or a compatible FxTwitter endpoint. Media and remote previews come from X media servers. Those services see the connection IP address. Opening a post visits X in your browser. Local gallery playback needs no network request outside this computer.

| Location | Contents |
| --- | --- |
| `~/.config/xdrop-local/routes.json` | Mode, country and opaque identifiers |
| `~/.config/xdrop-local/proxymania-key.json` | Optional random reference to a desktop keyring entry |
| `~/.local/share/xdrop-local/checks.json` | Check samples for saved entries, keyed by random ID |
| `~/.config/xdrop-local/proxymania-key.lock` | Coordinates changes to the saved key reference |
| `~/.config/xdrop-local/display-rates.json` | Optional manual and bank reference rates with their dates |
| `~/.config/xdrop-local/settings.json` | Preferences and chosen folder |
| `~/.local/share/xdrop-local/files.sqlite3` | Duplicate index with filenames, sizes, content digests and variant keys |
| `history.sqlite3` in the same data directory | Optional post IDs, names, authors, folders, timestamps and file sizes |
| `queue.sqlite3` and `queue.lock` | Optional unfinished queue and a lock file |
| `proxymania.sqlite3` | Last payment request and result per API key fingerprint, including order and affected proxy IDs when available |
| `collections.sqlite3` | File identifiers, tags and favorites. A confirmed transfer also stores local path hashes, sizes and checksums for restored gallery files. |

XDG_CONFIG_HOME and XDG_DATA_HOME override the corresponding roots. Both packages share the profile. File names may reveal handles and post IDs. The profile uses ordinary local files. Do not expose the server through a proxy or publish your profile. See [Security](../SECURITY.md).

For details about saved queues, tags and credentials, see [downloads](downloads.md#pause-and-resume), [gallery](gallery.md) and [proxies](proxies.md).

## Troubleshooting and removal

- The usual address is `http://127.0.0.1:17843/`. A second normal launch reopens the running instance. Use `sh run.sh --no-browser --port 0` to print a free address and keep the process running. Use Ctrl+C to stop it.
- `xdrop-local --output "$HOME/Videos/XDrop" --port 17844` overrides the starting destination for this process. A saved queue retains its original destination.
- A private, deleted, login-only or HLS-only post may have no direct media. Open shortened URLs first. For quotes use the original post. Individual downloads are limited to 8 GiB. External service changes can interrupt lookups.
- If playback fails, open the saved file with a local player. Browser codec support varies. Install FFmpeg and restart for conversion support.
- Quit from the power button. During ordinary use the server shuts down about five minutes after the last tab closes when idle. Run `sudo apt remove xdrop-local` or remove the portable program directory. Downloads and the user profile remain.

## Preview the site offline

To explore XDrop before installing it, choose **Code → Download ZIP** on GitHub and extract the repository. Keep the `docs` folder together and open the page for your language in a browser.

| English | Русский | 简体中文 |
| --- | --- | --- |
| `docs/index.html` | `docs/ru.html` | `docs/zh.html` |

The demo uses sample posts. Switch languages and themes offline, with no JavaScript or web server. Download links require a published release. The demo is included in the repository only.

## Development

For development and testing, see [Contributing](../CONTRIBUTING.md), the [agent instructions](../AGENTS.md) and the [publication checklist](../PUBLICATION.md).

---

[XDrop](../README.md) · [Downloads](downloads.md) · [Gallery](gallery.md) · [Proxies](proxies.md)
