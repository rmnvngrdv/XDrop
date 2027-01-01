# Browse and transfer your collection

Open **Gallery** to see verified files in the [selected download folder](downloads.md#folders-and-file-names). [Back to XDrop](../README.md)

[Browse the gallery](#browse-the-gallery) · [Transfer a collection](#transfer-a-collection) · [History](#history) · [Русский](#русский) · [简体中文](#简体中文)

## Browse the gallery

**Gallery** works offline with history turned off. It shows verified downloads and files restored from a collection in the selected folder and its immediate author subfolders. Refresh after downloading.

The newest files appear first. The gallery shows verified files while the scan continues. The count and search results grow as more files pass verification. Two tabs can share the same scan. Closing the last gallery stops pending checks. Unchanged files can reuse their checksums until XDrop exits.

- Choose **24, 48 or 96** files per page. Type a page number and press **Enter** or choose **Go to**. Press **Escape** to restore the current number. If the page is still being checked, wait and submit the number again.
- With 100,000 verified files and 24 per page, page 2,500 shows items 59,977–60,000. Page 4,167 holds the final 16. The gallery displays a single page at a time.
- A new filter starts on page one. Clearing the filters returns you to your previous place. Reopening Gallery in the same tab restores your filters and position. Reset the view, change the destination or reload the tab to start over.
- Open a file and use **←** and **→** across page boundaries. With an audio or video player focused, those keys control playback. Neighboring media start paused. Removing a favorite while browsing favorites leaves it open until you move or close the viewer.
- Hover over a card or use Tab to reveal its star. On touchscreens, open the file and tap the star in the viewer. Starred files stay marked. Add up to 12 tags per file, each up to 40 characters.
- Search by filename, author or tag. Click a tag for an exact match.
- Local marks depend on the file path and contents. Export before moving or renaming files.

## Transfer a collection

1. **Export on the source.** Open Gallery and let verification finish. Choose **Export collection → Save JSON**. The browser saves `xdrop-collection.json` with every verified file, including files hidden by a filter and files without marks.
2. **Copy your media separately.** Keep the same relative names and author folders when possible. Keep the originals until you have checked the copy. XDrop never copies, moves or deletes media during transfer.
3. **Choose the destination.** Point XDrop at the copied download folder. An empty profile works. Open Gallery and choose **Import collection → Choose JSON** even if the gallery has no cards.
4. **Review and confirm.** Check matches, missing files, ambiguous copies, changed marks and tag conflicts. Cancel to leave the collection alone. Choose **Import collection** to save all matched files in one transaction. Keep the folder unchanged during the check and save. If the contents or marks change, refresh and try again.

XDrop compares file size and SHA-256. It first reserves matches with the same relative path fingerprint. A renamed file can match when exactly one source and one destination remain for that content. Missing, changed and ambiguous files stay out of the import. Only regular MP4, GIF, JPG, PNG, WebP and MP3 files in the download folder or a single author directory (1–30 ASCII letters, digits or underscores) qualify. Symbolic links are skipped.

Local tags come first. New tags are added once, ignoring case. Either star keeps the file starred. If the merged set exceeds 12 tags, the file joins the gallery with its local tags and star unchanged. Repeating an unchanged transfer does not duplicate marks. The report counts changes to marks separately from newly visible files.

The UTF-8 JSON uses format `xdrop-collection`, version `1`, a random per-scan `salt`, a `total` count and an `items` array. Each entry has `size` in bytes, `sha256`, `pathId`, `favorite` and `tags`. The path fingerprint is SHA-256 of the 16 decoded salt bytes followed by the relative Linux path bytes. A slash separates an optional author directory from the filename. The browser reads up to 256 MiB and submits at most 256 records per local request. The transfer limit is 100,000 records and 100,000 candidate files with matching sizes. One import can be open at a time. An idle preview expires after 15 minutes.

**Keep the JSON private.** Checksums can identify known files. Path fingerprints can be tested against guesses. Tags appear in plain text and may reveal personal details. Files have no explicit name, path or author fields in the export. Import only trusted files. The JSON leaves out media bytes, history, the queue, proxy data, account credentials and download deduplication keys. It cannot replace a full backup. Earlier versions ignore the restored gallery index.

## History

History is off by default. Enable it to record new successful downloads. Turn it off to stop recording.

- Search by author, post ID or filename. Your browser saves the matching rows, including local paths, when you export a CSV.
- XDrop keeps entries for 30 days by default. It checks for expired entries on startup, periodically while running and when you open history. Choose **Until cleared** to keep them indefinitely.
- Clearing history removes all entries, even during a search. Files, tags, favorites and duplicate checks stay intact.

See [local data](setup.md#local-data) for the locations of the history and collection databases.

## Русский

В галерее выбери по 24, 48 или 96 файлов на странице. Введи номер страницы и нажми Enter. Клавишами ← и → можно листать файлы в просмотрщике.

Для переноса коллекции дождись проверки галереи и выбери «Экспорт коллекции». В экспорт попадут и файлы, скрытые фильтрами. Скопируй медиа отдельно, укажи новую папку загрузок и открой «Импорт коллекции» в галерее. Выбери JSON, проверь совпадения и подтверди импорт. В файле видны теги и контрольные суммы. Храни его в надёжном месте.

## 简体中文

媒体库每页可显示 24、48 或 96 个文件。输入页码后按 Enter 键跳转。在查看器中使用 ← 和 → 切换文件。

等媒体库检查完成后，点击“导出媒体库”。导出范围包括被筛选条件隐藏的文件。请另行复制媒体文件，选好新的下载文件夹，再打开媒体库并点击“导入媒体库”。选择 JSON 文件，核对匹配结果后确认导入。文件中包含未加密的标签和校验值，请妥善保管。

---

[XDrop](../README.md) · [Setup](setup.md) · [Downloads](downloads.md) · [Proxies](proxies.md)
