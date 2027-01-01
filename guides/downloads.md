# Download media and manage a queue

Choose a [download folder](#folders-and-file-names) first. XDrop saves each completed file there, even if you stop a batch. [Back to XDrop](../README.md)

[Download a post or a list](#download-a-post-or-a-list) · [Prepare another list](#prepare-another-list) · [Messages](#messages) · [Pause and resume](#pause-and-resume) · [Folders and file names](#folders-and-file-names) · [Русский](#русский) · [简体中文](#简体中文)

## Download a post or a list

Choose **Example link** to fill the field with a real post URL. XDrop asks before replacing existing text. Inserting the link is local. Click **Find media** or press Enter to request the post. Its availability can change.

- Paste a public x.com or twitter.com status URL. Click **Find media**. Preview a thumbnail, choose a quality or format and download. The original post opens separately on X.
- Paste one URL per line or use **Import TXT** to append a UTF-8 list up to 1 MiB. Blank lines are ignored. Select any combination of video, photo and animation. Click **Download all** or press Ctrl + Enter. Use Shift + Enter to insert a line manually.
- A batch chooses the largest available direct MP4 by pixel count, then bitrate. Photos request original size. X normally supplies animations as MP4. Choose looping GIF to convert them. A video with sound can be exported as MP3 in single-post mode.
- Results appear in pages of 50, 100 or 200 rows. Both failure actions use the complete report, including rows on other pages.
- Expand a result for filenames, errors or exclusions. **Retry failed links** retains filters and skips successful attachments. **Edit failed links** lets you fix malformed URLs. Duplicate post IDs in one batch count once.
- Temporary connection failures get up to two retries, normally after 2 and 5 seconds. Rate limits may increase the wait. Retry delays over one minute require a later manual attempt. A failed file restarts from the beginning.

## Prepare another list

Click the **XDrop logo** to return to the editor without interrupting a download. You can paste links, import a TXT file and choose options for your next task. Use the buttons above the editor to revisit the current download, the last results or the batch report. Start the new list manually after the current task finishes.

The draft lives only in this tab. Copy it before reloading or closing the tab. A saved queue contains the submitted list only. Retrying failed rows keeps their original output settings and skips completed attachments. If you have turned off history since submitting the list, the retry respects that choice.

## Messages

Confirmations disappear after four visible seconds and information after five. If a post is unavailable or has no usable media, its message clears after seven visible seconds or when you edit the link. Hover over a timed message or focus its close button to pause the timer. Session, connection and configuration errors have no timer. Check the field for input errors. A connectivity warning clears on reconnection. If a transfer loses its status, check its progress before starting anything else.

## Pause and resume

Pausing takes effect between files. Wait for the saved-queue message before quitting. A checkbox in the batch editor saves unfinished work locally by default. Clear it before starting if the list must remain in memory. A saved queue includes the original input, destination, filters, settings and completed rows, even if history is off.

New checkpoints record the destination device and directory identifiers. If a disk goes offline, reconnect it before continuing. A different directory at the same path needs confirmation during recovery. Older checkpoints lack these identifiers. Verify the destination before resuming one.

At the next launch choose **Resume** to continue in the original destination, or discard the queue. XDrop rechecks an interrupted post against the file index. **Stop** cancels remaining work and removes the checkpoint. Completed files stay on disk. Closing a tab does not stop an active batch. Only one saved queue is supported per user profile.

A saved queue can contain sensitive URL parameters. Review [local data](setup.md#local-data) before sharing any files from your profile.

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

Before moving existing files, [export the collection](gallery.md#transfer-a-collection) to keep tags and favorites.

## Русский

Запусти `sh run.sh` из папки проекта или открой установленный XDrop из меню приложений. Вставь ссылку на открытый пост. Можно нажать «Пример ссылки», чтобы подставить адрес настоящего поста. Если ты уже что-то ввёл, XDrop спросит, заменить ли текст. Сама кнопка ничего не отправляет. Для одного поста нажми «Найти медиа», выбери формат и скачай файл. Для списка вставь ссылки по одной на строку или выбери «Импорт TXT». Проверь фильтры и нажми «Скачать всё». Точный путь показан под полем ввода. В настройках можно выбрать язык, имена файлов, папки авторов и историю. Кнопка питания завершает работу.

Во время загрузки нажми на логотип XDrop и подготовь следующий список. Черновик останется в этой вкладке до перезагрузки. Запусти его вручную, когда закончится текущая задача.

## 简体中文

在项目目录中运行 `sh run.sh`，或从应用菜单启动已安装的 XDrop。点击齿轮图标，在第一个下拉框中选择“简体中文”，然后点击“Сохранить”保存。粘贴一条公开帖子链接并点击“查找媒体”。也可以点击“链接示例”填入真实帖子的链接。替换已有内容前会先询问。填入链接时不会发送请求，点击“查找媒体”或按 Enter 后才会查找帖子。批量下载时，每行粘贴一条链接或导入 UTF-8 文本文件，选择媒体类型并点击“全部下载”。输入框下方显示保存位置。可以在设置中启用作者文件夹和下载历史。

下载时，点击 XDrop 标志可返回主页并准备下一份列表。草稿只保留在当前标签页中，刷新后会丢失。当前任务完成后，请手动启动下一份列表。

---

[XDrop](../README.md) · [Setup](setup.md) · [Gallery](gallery.md) · [Proxies](proxies.md)
