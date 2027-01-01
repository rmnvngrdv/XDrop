<!-- github-header -->
<h1 align="center">
<picture>
  <source media="(max-width: 640px)" srcset="docs/readme/xdrop-small.svg">
  <img src="docs/readme/xdrop.svg" width="100%" alt="XDrop — Your media. Your machine. Your rules.">
</picture>
</h1>

<p align="center">
  <a href="LICENSE"><img src="docs/readme/mit.svg" alt="MIT License"></a>
  <a href="#installation-on-linux"><img src="docs/readme/linux.svg" alt="Linux"></a>
  <a href="guides/setup.md#requirements"><img src="docs/readme/python.svg" alt="Python 3.8+"></a>
  <a href="#installation-on-linux"><img src="docs/readme/packages.svg" alt="DEB and portable packages"></a>
  <a href="#privacy-and-network-access"><img src="docs/readme/privacy.svg" alt="No telemetry"></a>
</p>

<p align="center">
  <strong>Download photos, videos and GIFs from public X (Twitter) posts on Linux.</strong><br>
  Paste one link or a list. Resume a saved queue and browse your gallery offline.<br>
  No X account required. No ads or telemetry.
</p>

<p align="center">
  <strong><a href="https://github.com/rmnvngrdv/XDrop/releases/download/v2.3.0/xdrop-local_2.3.0_all.deb">Download&nbsp;DEB</a></strong> ·
  <strong><a href="https://github.com/rmnvngrdv/XDrop/releases/download/v2.3.0/xdrop-2.3.0.tar.gz">Portable</a></strong> ·
  <a href="https://github.com/rmnvngrdv/XDrop/releases/download/v2.3.0/SHA256SUMS">SHA256</a>
</p>

<p align="center">
  <a href="https://rmnvngrdv.github.io/XDrop/#tour">Tour</a> ·
  <a href="https://rmnvngrdv.github.io/XDrop/ru.html">Русский</a> ·
  <a href="https://rmnvngrdv.github.io/XDrop/zh.html">简体中文</a> ·
  <a href="#user-guides">Guides</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/visit/en1-dark.webp">
  <img src="docs/visit/en1.webp" width="100%" alt="Four public links ready for a batch download of videos, photos and GIFs">
</picture>

<details>
<summary><strong>See the gallery with 100,000 sample files</strong></summary>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/visit/en4-dark.webp">
  <img src="docs/visit/en4.webp" width="100%" alt="Gallery page 2,500 with search, a tagged image, a favorite and a page number field">
</picture>

</details>
<!-- end github-header -->

## Installation on Linux

[**XDrop 2.3.0 · Packages and release notes**](https://github.com/rmnvngrdv/XDrop/releases/tag/v2.3.0) · [Upgrade guide](guides/setup.md#upgrading)

**Debian package** · Open the DEB with your system installer and launch XDrop from the applications menu. Tested on Linux Mint 22.1. On Debian and Ubuntu, check that the package dependencies are available.

**Portable archive** · Extract the archive into a fresh directory, open the `xdrop` folder and run `sh run.sh` as your regular user. You need Python 3.8+ with SQLite, CA certificates and a modern browser. FFmpeg adds GIF conversion, MP3 extraction and video thumbnails.

Both versions share your profile. XDrop opens in your browser on this computer. The first launch is in Russian. Click the gear, select **English** in the first menu and click **Сохранить**.

## Your first download

Check the folder below the editor. Click **Change** to choose another.

- **One post** · Paste a public post link or use **Example link** to fill the field locally. Click **Find media**, choose a quality or format and download.
- **A list** · Paste one link per line or import a TXT file. Leave queue saving enabled if you want to resume later. Click **Download all**. Before quitting, pause and wait for confirmation that the queue was saved.

Open **Gallery** to search by author or tag, jump to a page and mark favorites. To [transfer a collection](guides/gallery.md#transfer-a-collection), export your tags and favorites and copy the media separately.

<details>
<summary><strong>Быстрый старт</strong></summary>

Открой XDrop из меню приложений или запусти `sh run.sh` из распакованной папки. Проверь папку сохранения, вставь ссылку на открытый пост и нажми **Найти медиа**. Для списка вставь по одной ссылке на строку и нажми **Скачать всё**. Кнопка питания завершает работу.

[Загрузки](guides/downloads.md#русский) · [Галерея](guides/gallery.md#русский) · [Прокси](guides/proxies.md#русский)

</details>

<details>
<summary><strong>快速入门</strong></summary>

从应用菜单启动 XDrop，或在解压后的目录中运行 `sh run.sh`。点击齿轮图标，在第一个菜单中选择“简体中文”，然后点击“Сохранить”。确认保存位置，粘贴公开帖子链接并点击“查找媒体”。批量下载时，每行粘贴一条链接，然后点击“全部下载”。

[下载](guides/downloads.md#简体中文) · [媒体库](guides/gallery.md#简体中文) · [代理](guides/proxies.md#简体中文)

</details>

## Privacy and network access

The interface runs on `127.0.0.1`. Gallery playback works offline. Lookups send a post ID to FxTwitter or VxTwitter. Previews and downloads use X media servers. These services see the IP address of the connection. Optional ProxyMania account and Bank of Russia rate requests use a direct connection. Private, deleted or login-only posts may be unavailable.

History is off by default. Unfinished batches are saved locally by default, including the original links. Turn off queue saving before submitting sensitive links. [How XDrop stores your data](guides/setup.md#local-data) · [Security](SECURITY.md)

## User guides

- [Installation, upgrades and troubleshooting](guides/setup.md)
- [Downloads, queues, retries and file names](guides/downloads.md)
- [Gallery, tags, favorites and collection transfer](guides/gallery.md)
- [Optional proxies, ProxyMania and payment safeguards](guides/proxies.md)

[Contributing](CONTRIBUTING.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Third-party notices](THIRD_PARTY.md)

XDrop is an independent project under the [MIT License](LICENSE). Manrope uses the [SIL Open Font License 1.1](web/OFL.txt). Respect creators’ rights and service terms. The project license does not cover downloaded media.
