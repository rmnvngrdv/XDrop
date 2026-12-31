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
  <a href="#portable-installation"><img src="docs/readme/python.svg" alt="Python 3.8+"></a>
  <a href="#installation-on-linux"><img src="docs/readme/packages.svg" alt="DEB and portable packages"></a>
  <a href="#privacy-and-network-access"><img src="docs/readme/privacy.svg" alt="No telemetry"></a>
</p>

<p align="center">
  <strong>Download photos, videos and GIFs from public X posts on Linux.</strong><br>
  Paste one link or a whole list. Browse your collection offline.
</p>

<p align="center">
  <strong>Website</strong> &ensp;
  <a href="https://rmnvngrdv.github.io/XDrop/">English</a> &ensp;
  <a href="https://rmnvngrdv.github.io/XDrop/ru.html">Русский</a> &ensp;
  <a href="https://rmnvngrdv.github.io/XDrop/zh.html">简体中文</a>
</p>

<p align="center">
  <a href="#quick-start"><strong>Quick start</strong></a> &ensp;
  <a href="#installation-on-linux">Install</a> &ensp;
  <a href="#preview-the-site-offline">Offline demo</a> &ensp;
  <a href="#быстрый-старт">Русский</a> &ensp;
  <a href="#快速入门">简体中文</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/visit/en1-dark.webp">
  <img src="docs/visit/en1.webp" width="100%" alt="Four sample post links in XDrop with video, photo and GIF downloads selected">
</picture>

<details>
<summary><strong>View the queue and results</strong></summary>

When you pause, XDrop finishes the current file. Once the queue is saved, you can quit and resume after a restart.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/visit/en2-dark.webp">
  <img src="docs/visit/en2.webp" width="100%" alt="A saved queue paused after two of four posts, with six files on disk">
</picture>

Open the folder or expand a post to see its files. If a link fails, retry it without downloading the successful items again.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/visit/en3-dark.webp">
  <img src="docs/visit/en3.webp" width="100%" alt="The completed queue lists twelve files from four posts and offers an Open folder button">
</picture>

</details>
<!-- end github-header -->

## Quick start

This checkout contains **2.3.0-rc.4** for local testing. The installation examples below refer to the public 2.2.4 release. Use the [isolated profile](#portable-installation) to try the candidate. Back up your media and profile before testing with your own files.

With Python 3.8 or later installed, run this command from the project directory.

```sh
sh run.sh
```

XDrop opens in your browser in Russian. To switch languages, click the gear, choose **English** in the first menu and click **Сохранить**.

1. **Pick a folder.** The path below the input shows where files will go. Click **Change** to choose another folder.
2. **Add links.** For one post, click **Find media** and choose a file. For a list, paste one link per line and click **Download all**.
3. **Find your files.** Open the folder or use the [gallery](#gallery-and-history) to search by author, tag a favorite and play it offline.

[Download options](#download-a-post-or-a-list) · [Pause and resume](#pause-and-resume) · [File names](#folders-and-file-names) · [Troubleshooting](#troubleshooting-and-removal)

### How it works

XDrop saves media from public X posts to a folder you control. It runs a small Python server on your Linux computer and opens a browser tab on the same machine. No X account, API key, subscription or hosted XDrop service is required to download media.

## Preview the site offline

To explore XDrop before installing it, choose **Code → Download ZIP** on GitHub and extract the repository. Keep the `docs` folder together and open the page for your language in a browser.

| English | Русский | 简体中文 |
| --- | --- | --- |
| `docs/index.html` | `docs/ru.html` | `docs/zh.html` |

The demo uses sample posts. Switch languages and themes offline, with no JavaScript or web server. Download links require a published release. The demo is included in the repository only.

## Installation on Linux

**XDrop 2.2.4** is the first release in the public Git history. Earlier milestones are documented in the changelog. [Release notes and packages](https://github.com/rmnvngrdv/XDrop/releases/tag/v2.2.4) · [Changelog](CHANGELOG.md)

| System | Package | Tested coverage |
| --- | --- | --- |
| Linux Mint 22.1 | DEB or portable | Tested the portable archive and extracted DEB files for 2.2.4. Earlier in-place DEB upgrades through 2.2.3 preserved the profile. |
| Debian, Ubuntu and compatible systems | DEB if dependencies resolve | Expected to work. A desktop installation on each distribution remains unverified. |
| Other Linux distributions | Portable archive | Requires the runtime below. Package names and desktop integration vary. |

### Debian package

To upgrade from 2.2.3, finish or pause active transfers, save any session-only proxy data you want to keep and quit XDrop. Back up the XDrop folders in your XDG configuration and data directories. Install the new package over the existing one. Keep the same desktop account and keyring.

Download the stable DEB, close any older running instance with the power button and open the package with the system installer. Or run the following from the download directory.

```sh
sudo apt install ./xdrop-local_2.2.4_all.deb
xdrop-local
```

Run XDrop as your regular user. You can also launch it from the applications menu. There is no startup service.

### Portable installation

Extract the source archive and run the launcher. The same command works from a Git checkout.

```sh
tar -xzf xdrop-2.2.4.tar.gz
cd xdrop
sh run.sh
```

For a test run with separate settings, use a temporary profile from the extracted directory. The regular launcher shares your existing profile with the installed application.

```sh
profile=$(mktemp -d) || exit 1
mkdir -p "$profile/downloads"
XDG_CONFIG_HOME="$profile/config" XDG_DATA_HOME="$profile/data" \
  sh run.sh --port 0 --output "$profile/downloads"
```

Use Linux with Python 3.8 or later, the standard library including SQLite, CA certificates and a current browser. No pip or npm install is needed. Install `xdg-utils` for folder actions, `xdg-user-dirs` for the system download location and `ffmpeg` for GIF creation, audio extraction and video thumbnails. Proxy connections use curl 7.68 or newer. Keyring integration requires `secret-tool` and an unlocked Secret Service. VLESS additionally requires Xray-core. Install a CJK font such as `fonts-noto-cjk` if Chinese characters are missing.

XDrop remembers the language you choose in Settings. Russian, English and Simplified Chinese are available in both themes.

### Быстрый старт

Запусти `sh run.sh` из папки проекта или открой установленный XDrop из меню приложений. Вставь ссылку на открытый пост. Можно нажать «Пример ссылки», чтобы подставить адрес настоящего поста. Если ты уже что-то ввёл, XDrop спросит, заменить ли текст. Сама кнопка ничего не отправляет. Для одного поста нажми «Найти медиа», выбери формат и скачай файл. Для списка вставь ссылки по одной на строку или выбери «Импорт TXT». Проверь фильтры и нажми «Скачать всё». Точный путь показан под полем ввода. В настройках можно выбрать язык, имена файлов, папки авторов и историю. Кнопка питания завершает работу.

Для прокси нажми на глобус, импортируй TXT или CSV, выбери режим и нажми «Применить». По умолчанию подключение прямое. В меню «Прокси» можно открыть ProxyMania и вручную добавить выбранные адреса. Вводи ключ API только в локальном окне. Чтобы не вводить его после каждого запуска, отметь «Запомнить API-ключ в системной связке ключей» перед подключением.

«Сверить баланс» обновляет только сумму на счёте ProxyMania. При оплате картой на сайте она может остаться нулевой. Цену можно посмотреть и без пополнения счёта. Выбери «Настройки» → «Валюта ProxyMania» → USD, чтобы видеть оценки в долларах с русским интерфейсом. Под балансом выбери «Свой курс» и введи количество рублей за доллар или запроси курс Банка России. Списание со счёта всегда в рублях.

Во время загрузки нажми на логотип XDrop и подготовь следующий список. Черновик останется в этой вкладке до перезагрузки. Запусти его вручную, когда закончится текущая задача. В галерее выбери по 24, 48 или 96 файлов на странице. Введи номер страницы и нажми Enter. Клавишами ← и → можно листать файлы в просмотрщике.

Для переноса коллекции дождись проверки галереи и выбери «Экспорт коллекции». В экспорт попадут и файлы, скрытые фильтрами. Скопируй медиа отдельно, укажи новую папку загрузок и открой «Импорт коллекции» в галерее. Выбери JSON, проверь совпадения и подтверди импорт. В файле видны теги и контрольные суммы. Храни его в надёжном месте.

### 快速入门

在项目目录中运行 `sh run.sh`，或从应用菜单启动已安装的 XDrop。点击齿轮图标，在第一个下拉框中选择“简体中文”，然后点击“Сохранить”保存。粘贴一条公开帖子链接并点击“查找媒体”。也可以点击“链接示例”填入真实帖子的链接。替换已有内容前会先询问。填入链接时不会发送请求，点击“查找媒体”或按 Enter 后才会查找帖子。批量下载时，每行粘贴一条链接或导入 UTF-8 文本文件，选择媒体类型并点击“全部下载”。输入框下方显示保存位置。可以在设置中启用作者文件夹和下载历史。

使用顶部的地球图标导入 TXT 或 CSV 代理列表。选择连接模式并点击应用。默认直接连接。可在代理窗口打开 ProxyMania，手动添加选中的代理。仅在本地窗口中输入 API 密钥。连接前可勾选“将 API 密钥保存到系统密钥环”，以便下次自动连接。

点击“核对余额”可单独刷新账户余额。余额不足时仍可查看报价。可在设置或账户余额下方选择显示货币。自动模式下，简体中文界面默认显示人民币。选择“手动汇率”并输入每元人民币对应的卢布数，或主动获取俄罗斯央行汇率。换算金额仅供参考，实际扣款以卢布为准。

下载时，点击 XDrop 标志可返回主页并准备下一份列表。草稿只保留在当前标签页中，刷新后会丢失。当前任务完成后，请手动启动下一份列表。媒体库每页可显示 24、48 或 96 个文件。输入页码后按 Enter 键跳转。在查看器中使用 ← 和 → 切换文件。

等媒体库检查完成后，点击“导出媒体库”。导出范围包括被筛选条件隐藏的文件。请另行复制媒体文件，选好新的下载文件夹，再打开媒体库并点击“导入媒体库”。选择 JSON 文件，核对匹配结果后确认导入。文件中包含未加密的标签和校验值，请妥善保管。

## Download a post or a list

Choose **Example link** to fill the field with a real post URL. XDrop asks before replacing existing text. Inserting the link is local. Click **Find media** or press Enter to request the post. Its availability can change.

- Paste a public x.com or twitter.com status URL. Click **Find media**. Preview a thumbnail, choose a quality or format and download. The original post opens separately on X.
- Paste one URL per line or use **Import TXT** to append a UTF-8 list up to 1 MiB. Blank lines are ignored. Select any combination of video, photo and animation. Click **Download all** or press Ctrl + Enter. Use Shift + Enter to insert a line manually.
- A batch chooses the largest available direct MP4 by pixel count, then bitrate. Photos request original size. X normally supplies animations as MP4. Choose looping GIF to convert them. A video with sound can be exported as MP3 in single-post mode.
- Results appear in pages of 50, 100 or 200 rows. Both failure actions use the complete report, including rows on other pages.
- Expand a result for filenames, errors or exclusions. **Retry failed links** retains filters and skips successful attachments. **Edit failed links** lets you fix malformed URLs. Duplicate post IDs in one batch count once.
- Temporary connection failures get up to two retries, normally after 2 and 5 seconds. Rate limits may increase the wait. Retry delays over one minute require a later manual attempt. A failed file restarts from the beginning.

### Prepare another list

Click the **XDrop logo** to return to the editor without interrupting a download. You can paste links, import a TXT file and choose options for your next task. Use the buttons above the editor to revisit the current download, the last results or the batch report. Start the new list manually after the current task finishes.

The draft lives only in this tab. Copy it before reloading or closing the tab. A saved queue contains the submitted list only. Retrying failed rows keeps their original output settings and skips completed attachments. If you have turned off history since submitting the list, the retry respects that choice.

Confirmations disappear after four visible seconds and information after five. If a post is unavailable or has no usable media, its message clears after seven visible seconds or when you edit the link. Session, connection and configuration errors have no timer. Hover or focus to pause them. Check the field for input errors. A connectivity warning clears on reconnection. If a transfer loses its status, check its progress before starting anything else.

## Local proxies

Open the globe button **Прокси** in the top bar. The default **Direct** mode uses no proxy. Import leaves the connection mode unchanged. Choose **Fixed proxy** or **Rotate once per post**, optionally select a country for rotation, and click **Apply**. The list filter only changes the rows you see. Apply connection changes before looking up another post.

A shared budget admits one request start per second across lookups, previews, downloads, retries and checks. Each post keeps its original route. XDrop respects Retry-After across the pool and does not change the route to retry an access denial or a throttle. Connection errors put an address on a 60-second cooldown. Failed rows remain in the report for manual retry. If no eligible route remains, the queue pauses before the next post. Repair the pool and resume, or explicitly select Direct.

The footer shows the configured connection mode and rotation country. Click it to open the manager. Both the local and ProxyMania lists start at six rows per page. Select 10, 25, 50 or 100 for larger screens. Click a page number or type a number and press Enter. First and last pages stay accessible on long lists. The header checkbox selects the visible page. Selections persist across pages within a filter. Changing filters clears the selection.

### Import and export

Use a UTF-8 TXT or CSV up to 1 MiB. The local pool holds up to 5,000 entries. The default TXT layout is `ip:port:login:pass`. A password may contain colons. `ip:port@login:pass`, `login:pass@ip:port`, `ip:port` and a custom layout are available. For example, `{ip}|{port}|{login}|{pass}` uses literal separators. Put IPv6 literals in square brackets in TXT. Use a public gateway hostname or public IP. No automatic location lookups occur.

Full CSV uses this header and preserves country, protocol, network and VLESS profiles. Example hosts below are illustrative.

```csv
address,port,login,password,protocol,country,network,profile
ams.example.org,1080,,,socks5,NL,shared,
hanoi.example.org,8443,,,https,VN,5G,
```

`protocol` accepts `socks5`, `http`, `https` and `vless`. `country` is an optional two-letter country code. `network` accepts an empty value, `shared`, `datacenter`, `4G` or `5G`. Network type and country are labels. A gateway address family does not guarantee an exit address family. CSV can also omit optional columns, using the import form for defaults.

**Check format** shows masked results, duplicate lines and errors without contacting gateways. **Only add new entries** preserves matching records. **Update matches** updates records with the same protocol, gateway, port and username. VLESS matching includes the profile without its display label. **Replace country group** requires a country and confirmation. Re-select a fixed route after replacing the group. Export uses all entries unless you select rows. Use CSV for mixed profiles or ambiguous delimiters. CSV quotes fields and prefixes spreadsheet formula markers with an apostrophe. Import reverses that escaping for XDrop exports.

### Transport and storage

Install curl 7.68+ with HTTPS proxy support. SOCKS5 resolves destination names remotely. HTTP CONNECT is a plain connection to the gateway. HTTPS verifies the gateway TLS certificate too. Only use a trusted network for plain HTTP or SOCKS5 credentials. Destination HTTPS certificates are always checked. A provider advertising HTTPS *destinations* may require HTTP CONNECT.

VLESS support is experimental. Install a recent Xray-core with flat outbound settings as `xray` on PATH. Use a `vless://` URI with a UUID, `security=tls`, `encryption=none` and `type=tcp` or `type=ws`. Optional fields include `sni`, `host` and `path` for WebSocket, and `flow=xtls-rprx-vision` for TCP. Other transports, insecure TLS and arbitrary client configurations are rejected. XDrop starts an isolated process per request with an authenticated localhost SOCKS port. It passes the configuration on standard input and closes the process with the stream. It never sets a system proxy.

Session storage is the default. To persist the pool, install `libsecret-tools`, unlock your desktop keyring, enable the keyring option and click **Apply**. The connection mode persists even without saved credentials. A missing pool blocks proxy mode after restart. Each update uses a separate keyring entry. Remove obsolete entries in your desktop keyring if cleanup fails. Password reveal lasts ten seconds. Copy includes credentials. Clipboard managers and exported files can retain them.

The pulse button sends one HTTPS HEAD request to `api.fxtwitter.com` through the selected proxy. A verified response demonstrates connectivity even if the requested page is unavailable. Rate limits pause requests and are excluded from the sample. Latency includes setup. The counters show successful checks out of completed checks over 24 hours and seven days. They do not measure continuous uptime. Optional sampling checks one entry every 15 minutes while the tab runs. It is off by default.

## ProxyMania (optional)

Open **Proxies → ProxyMania** and enter your [API v2](https://proxymania.world/en/devapi) key locally. The Python service connects directly over HTTPS to `proxymania.dev` only when requested. It bypasses download routes and system proxy variables. The service sees your direct connection IP. XDrop clears the input on submission and keeps the key in process memory until **Disconnect** or application exit. Closing the dialog leaves the session available to tabs of the same running XDrop instance.

To reconnect across launches, install `libsecret-tools` and unlock your desktop keyring. Select **Remember the API key in the system keyring** before connecting. This is off by default. Only a successful connection can save a key. XDrop stores a separate **XDrop ProxyMania** entry and writes a random reference in the profile. A failed save shows a warning and leaves the session usable.

On the first visit to **ProxyMania** after a restart, XDrop looks up the saved key and loads the account. No account requests run at startup. **Disconnect** ends the session and keeps the saved key. Choose **Use saved key** to reconnect. **Forget key** asks for confirmation, deletes the keyring entry and disconnects. Imported proxies and the order journal remain. If the keyring is locked, unlock it and retry. Removing just the local reference can leave a keyring entry behind. Check your password manager before using that fallback.

**Balance and prices.** The [ProxyMania balance API](https://proxymania.su/en/devapi/get_balance) reports the account balance in RUB. A direct card purchase on the website can leave this balance at zero. **Check balance** requests only the latest balance and keeps your page and selections. XDrop shows the last successful read time. A dash means the balance is unavailable.

**Display currency.** Choose **Settings → ProxyMania currency** or change **Currency** below the balance. Both controls save the same preference. **Auto** follows the interface language (Russian → RUB, English → USD, Simplified Chinese → CNY). Choose RUB, USD or CNY to keep that currency when switching languages. Existing profiles start in Auto.

For USD and CNY, **Manual rate** takes rubles per unit. To request [Bank of Russia reference rates](https://www.cbr.ru/development/SXML/), choose **Bank of Russia** and press **Get rate** or **Update rate**. Only those buttons contact `www.cbr.ru`. The response includes both currencies. An active manual rate for the other currency stays selected.

XDrop keeps each source and its original date in `display-rates.json`. Switch between saved sources offline for up to seven days. Clearing a currency removes both of its rates. Nonzero amounts stay in RUB until a rate is available. Zero needs no rate. A manual rate that matches one website quote may differ from a later one.

**Check a price before funding the account.** Use **Buy proxies** to request a [price](https://proxymania.su/en/devapi/get_price). If the balance falls short, XDrop shows a read-only estimate without payment controls. A new calculation is required after funding. Estimates may differ from website and card rates. Confirmation, funds checks and accounting always use the provider's original RUB amounts. XDrop never collects card details.

- A single account operation accepts up to 1,000 selected proxies. When a rate limit applies, wait for the countdown and retry manually.
- Refresh balance, availability and inventory manually. Filter by country or expiration within seven days. Dates use UTC+3. Check up to ten proxies of one type at once. These checks originate at ProxyMania. Use the local pulse button to verify the route from your computer.
- Select active entries, choose SOCKS5 or HTTP CONNECT and confirm adding them to XDrop. Repeat to update linked endpoints. Nothing is pruned automatically. Manually entered duplicates block the import. The existing connection mode and keyring preference stay in effect. Disconnecting leaves imported proxies in the local pool.
- Review affected IDs before changing comments or IP authorization. An empty comment clears the previous one. IP authorization can allow access without a password for the entire order. After changes, refresh the list and import updated entries again.
- The catalog supports IPv4 Shared, IPv4, IPv6, ISP and mobile plans when offered. Select a country, term, protocol and quantity. Select an operator and city if offered. Review the RUB total and remaining balance before confirming. The preview expires after 90 seconds. XDrop checks price and balance again on submission. **Renewal uses the new purchase price as an estimate. The actual charge can differ.** Only proceed if you accept the provider's final rate.
- Each paid action requires a checkbox and a separate confirmation. XDrop never schedules charges or resubmits a payment. Refresh balance and inventory after an order. If a response is lost, reconnect with the same key and profile, then check the last order by request ID. Keep the profile intact until the result is clear. For a partial result or a missing order, check the provider's transaction history before manually unlocking payments. Contact the provider if in doubt.

## Pause and resume

Pausing takes effect between files. Wait for the saved-queue message before quitting. A checkbox in the batch editor saves unfinished work locally by default. Clear it before starting if the list must remain in memory. A saved queue includes the original input, destination, filters, settings and completed rows, even if history is off.

New checkpoints record the destination device and directory identifiers. If a disk goes offline, reconnect it before continuing. A different directory at the same path needs confirmation during recovery. Older checkpoints lack these identifiers. Verify the destination before resuming one.

At the next launch choose **Resume** to continue in the original destination, or discard the queue. XDrop rechecks an interrupted post against the file index. **Stop** cancels remaining work and removes the checkpoint. Completed files stay on disk. Closing a tab does not stop an active batch. Only one saved queue is supported per user profile.

## Folders and file names

Click the path below the input to open the destination. **Change** lets you navigate, create a folder or enter an absolute path or a path beginning with `~/`. The default is the XDrop subfolder of the system Downloads directory. If unavailable, the launcher checks `~/Загрузки` then `~/Downloads`.

**Group by author** uses a subfolder named after the account. Automatic naming omits the author prefix in that mode. Existing files stay in place. Duplicate checks use the actual destination and media variant, so switching folders or author names may save another copy. A changed or missing file can be downloaded again. Conflicting names get a numeric suffix.

| Custom token | Meaning |
| --- | --- |
| `{author}` | Account handle without @ |
| `{id}` | Post ID |
| `{num}` | Attachment number within the post, starting at 01 |
| `{date}` | Local date when the file was saved |
| `{type}` | Source media kind, such as video or gif |
| `{resolution}` | Width and height, or original when unknown |

For example, `{date}_{id}_{num}` produces a name such as `2026-12-20_123456_01.mp4`. XDrop adds the extension. A template change affects new files.

## Gallery and history

**Gallery** works offline with history turned off. It shows verified downloads and files restored from a collection in the selected folder and its immediate author subfolders. Refresh after downloading.

The newest files appear first. The gallery shows verified files while the scan continues. The count and search results grow as more files pass verification. Two tabs can share the same scan. Closing the last gallery stops pending checks. Unchanged files can reuse their checksums until XDrop exits.

- Choose **24, 48 or 96** files per page. Type a page number and press **Enter** or choose **Go to**. Press **Escape** to restore the current number. If the page is still being checked, wait and submit the number again.
- With 100,000 verified files and 24 per page, page 2,500 shows items 59,977–60,000. Page 4,167 holds the final 16. The gallery displays a single page at a time.
- A new filter starts on page one. Clearing the filters returns you to your previous place. Reopening Gallery in the same tab restores your filters and position. Reset the view, change the destination or reload the tab to start over.
- Open a file and use **←** and **→** across page boundaries. With an audio or video player focused, those keys control playback. Neighboring media start paused. Removing a favorite while browsing favorites leaves it open until you move or close the viewer.
- Hover over a card or use Tab to reveal its star. On touchscreens, open the file and tap the star in the viewer. Starred files stay marked. Add up to 12 tags per file, each up to 40 characters.
- Search by filename, author or tag. Click a tag for an exact match.
- Local marks depend on the file path and contents. Export before moving or renaming files.

### Transfer a collection

1. **Export on the source.** Open Gallery and let verification finish. Choose **Export collection → Save JSON**. The browser saves `xdrop-collection.json` with every verified file, including files hidden by a filter and files without marks.
2. **Copy your media separately.** Keep the same relative names and author folders when possible. Keep the originals until you have checked the copy. XDrop never copies, moves or deletes media during transfer.
3. **Choose the destination.** Point XDrop at the copied download folder. An empty profile works. Open Gallery and choose **Import collection → Choose JSON** even if the gallery has no cards.
4. **Review and confirm.** Check matches, missing files, ambiguous copies, changed marks and tag conflicts. Cancel to leave the collection alone. Choose **Import collection** to save all matched files in one transaction. Keep the folder unchanged during the check and save. If the contents or marks change, refresh and try again.

XDrop compares file size and SHA-256. It first reserves matches with the same relative path fingerprint. A renamed file can match when exactly one source and one destination remain for that content. Missing, changed and ambiguous files stay out of the import. Only regular MP4, GIF, JPG, PNG, WebP and MP3 files in the download folder or a single author directory (1–30 ASCII letters, digits or underscores) qualify. Symbolic links are skipped.

Local tags come first. New tags are added once, ignoring case. Either star keeps the file starred. If the merged set exceeds 12 tags, the file joins the gallery with its local tags and star unchanged. Repeating an unchanged transfer does not duplicate marks. The report counts changes to marks separately from newly visible files.

The UTF-8 JSON uses format `xdrop-collection`, version `1`, a random per-scan `salt`, a `total` count and an `items` array. Each entry has `size` in bytes, `sha256`, `pathId`, `favorite` and `tags`. The path fingerprint is SHA-256 of the 16 decoded salt bytes followed by the relative Linux path bytes. A slash separates an optional author directory from the filename. The browser reads up to 256 MiB and submits at most 256 records per local request. The transfer limit is 100,000 records and 100,000 candidate files with matching sizes. One import can be open at a time. An idle preview expires after 15 minutes.

**Keep the JSON private.** Checksums can identify known files. Path fingerprints can be tested against guesses. Tags appear in plain text and may reveal personal details. Files have no explicit name, path or author fields in the export. Import only trusted files. The JSON leaves out media bytes, history, the queue, proxy data, account credentials and download deduplication keys. It cannot replace a full backup. Earlier versions ignore the restored gallery index.

### History

History is off by default. Enable it to record new successful downloads. Turn it off to stop recording.

- Search by author, post ID or filename. Your browser saves the matching rows, including local paths, when you export a CSV.
- XDrop keeps entries for 30 days by default. It checks for expired entries on startup, periodically while running and when you open history. Choose **Until cleared** to keep them indefinitely.
- Clearing history removes all entries, even during a search. Files, tags, favorites and duplicate checks stay intact.

## Privacy and network access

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

XDG_CONFIG_HOME and XDG_DATA_HOME override the corresponding roots. Both packages share the profile. File names may reveal handles and post IDs. The profile uses ordinary local files. Do not expose the server through a proxy or publish your profile. See [Security](SECURITY.md).

## Troubleshooting and removal

- The usual address is `http://127.0.0.1:17843/`. A second normal launch reopens the running instance. Use `sh run.sh --no-browser --port 0` to print a free address and keep the process running. Use Ctrl+C to stop it.
- `xdrop-local --output "$HOME/Videos/XDrop" --port 17844` overrides the starting destination for this process. A saved queue retains its original destination.
- A private, deleted, login-only or HLS-only post may have no direct media. Open shortened URLs first. For quotes use the original post. Individual downloads are limited to 8 GiB. External service changes can interrupt lookups.
- If playback fails, open the saved file with a local player. Browser codec support varies. Install FFmpeg and restart for conversion support.
- Quit from the power button. During ordinary use the server shuts down about five minutes after the last tab closes when idle. Run `sudo apt remove xdrop-local` or remove the portable program directory. Downloads and the user profile remain.

## Development

Start with [Contributing](CONTRIBUTING.md) for a disposable profile and build prerequisites. Run the tests without contacting X, then build both packages.

```sh
python3 -B -m unittest discover -s tests
sh build.sh
```

[Agent instructions](AGENTS.md) · [Roadmap](ROADMAP.md) · [Release notes](CHANGELOG.md) · [Security](SECURITY.md)

## License

See [third-party notices](THIRD_PARTY.md) and the [publication checklist](PUBLICATION.md).

XDrop code is distributed under the [MIT License](LICENSE). The bundled Manrope font retains its [SIL Open Font License 1.1](web/OFL.txt). Downloaded content is outside this project license. Respect the rights of creators and the terms of the services you use. XDrop is an independent project.
