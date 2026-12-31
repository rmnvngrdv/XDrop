# Changelog

## 2.3.0-rc.5 · Unreleased

- Start verifying the newest gallery files without sorting the entire collection first. Keep a consistent order when timestamps match and stop ordering remaining files when the scan is cancelled.

## 2.3.0-rc.4 · Unreleased

- Insert the example link into the editor and ask before replacing text. Only an explicit search requests the post.
- Clear unavailable-post and missing-media messages after seven visible seconds or when the link changes. Keep validation errors and unresolved warnings separate.
- Reveal a card’s star on hover or keyboard focus. Keep favorites marked and the viewer action available on touchscreens.

## 2.3.0-rc.3 · Unreleased

- Show the first page as soon as 24 verified rows are ready. Load thumbnails near the visible grid and stop pending image loads on navigation. Follow a file across pages after its timestamp changes.
- Keep the latest search when changing pages or page size before a response arrives. Explain invalid page numbers in reports and proxy lists without moving to another page.
- Keep the animation label together and update help in all three languages. Document draft lifetime, navigation and collection privacy.

## 2.3.0-rc.2 · Unreleased

- Jump to any verified page and choose 24, 48 or 96 files. Restore filters, scroll position and keyboard focus in the current tab. Browse adjacent files across page boundaries and manage favorites from the local viewer.
- Use the XDrop logo to return home while a download runs. Edit a separate draft without starting it or saving it to disk. Retry failed rows with their original settings and respect a later history opt-out.
- Keep form controls in place during brief notifications. Pause dismissal while a message has focus, is hovered or is hidden. Keep errors near their fields and unresolved warnings visible.

## 2.3.0-rc.1 · Unreleased

- Open the gallery during verification. Show progress and serve search results, media types, favorites and exact tags in groups of 24. Reuse verified checksums while the app stays open.
- Export the entire verified collection as local JSON. Copy the media folder separately, then preview and confirm an import on a new or existing profile. Keep the JSON private.
- Restore verified files without a previous download index. Prioritize relative matches, skip ambiguous copies and merge marks without dropping local tags or stars.
- Keep the existing download index, queue, history and preferences. Add restored gallery entries to the collection database only after confirmation.
- Include Russian, English and Simplified Chinese controls and help for both themes.

## 2.2.4 · 2026-12-22

Public Git history starts with this release. The application and browser interface match 2.2.4-rc.1 apart from the version string.

- Show a fictional link locally without replacing the input or contacting a provider. Use a sample ID in filename previews.
- Build both packages from a file manifest with fixed modes. Verify the archived modes even with a restrictive umask. Check for accidental local files, mismatched notices and payload differences on rebuild.
- Pin checkout to a reviewed commit and bound CI run time. Document publication decisions, Linux upgrade checks, dependencies and local storage.
- Keep the existing profile, saved queue and duplicate index. No migration is required.

## 2.2.3 · 2026-12-21

This stable release uses the application and interface tested in 2.2.3-rc.1. Only version metadata and documentation changed after that candidate.

- Choose Auto, RUB, USD or CNY in Settings or below the ProxyMania balance. An explicit choice survives language changes and restarts. Existing profiles keep the previous language defaults.
- Show a dated conversion panel for USD and CNY. Switch between saved manual and Bank of Russia rates locally. Updating a bank rate requires an explicit request. Estimates leave RUB charges and payment checks unchanged.
- Keep proxy selections and the current page during currency changes. Reject stale currency changes from another tab.
- Document Linux packaging options and distinguish tested installations from expected compatibility.

## 2.2.2 · 2026-12-21

This stable release includes the changes tested in both 2.2.2 candidates. The application code and interface match rc.2 apart from the version string.

### ProxyMania and prices

- Refresh the ProxyMania account balance without resetting proxy selections. Distinguish an API zero, a missing balance and the last successful read time.
- Show optional USD and CNY estimates alongside RUB. Enter a manual rate or explicitly request dated Bank of Russia rates. The new controls make no background requests.
- Show a read-only price and shortfall when the account cannot cover a purchase or renewal. Issue no confirmation token for this preview. Keep all payment checks in RUB.
- Include the updated project introduction and keep the README artwork outside both packages.

### Queue, performance and reliability

- Page through local and provider lists, jump to a page and change its size. Increase the local pool to 5,000 entries and page long queue reports.
- Send just the checked rows back to the UI. Show the configured route and remaining throttling time. Count provider check slots only for dispatched calls.
- Mask revealed credentials when the list changes or the tab becomes hidden. Protect provider actions during shutdown and keep payment confirmation single-use.
- Check the destination before transfers and during queue recovery. Detect damaged checkpoints, interrupt stalled proxy reads on cancellation and preserve completed files.
- Seek directly to older history pages. Limit thumbnail caching to 1,024 entries and 8 MiB. Add a repeatable offline benchmark and regression tests.
- Verify package ordering and byte-identical rebuilds of the Debian package and portable archive.

## 2.2.1

Optionally save the ProxyMania API key in the system keyring. Reconnect on the first panel visit after restart. Separate session disconnect from confirmed key removal. Keep manual session access available when the keyring is unavailable.

## 2.2.0

Add an optional ProxyMania API v2 dialog for balances, expiry filters, remote checks and selected proxy imports. Preview purchases, estimated renewals, IP authorization changes and comments before confirmation. Save a request ID locally before each payment to support lookup after interruptions. Keep API keys in memory and downloads independent of the provider.

## 2.1.0

Add a local proxy manager with masked imports, selected exports, country filters and connectivity checks. Pin each post to one route and share a request budget across jobs. Support IPv4, IPv6, SOCKS5, HTTP CONNECT, HTTPS gateways and an experimental Xray-core adapter for TLS VLESS profiles. Keep secrets in memory unless the user enables the desktop keyring.

## 2.0.0

Separate HTTP transport from application state and split browser code by feature. Reuse validated thumbnails in a bounded memory cache, stream history rows through one database snapshot and improve search, recovery and keyboard access. Prepare the English repository documentation, licenses, CI and release checks.

## 1.9.0

Star files, attach up to 12 Unicode tags and search the local gallery by tag. Collection metadata is independent of history.

## 1.8.0

Browse previously saved XDrop files in a local gallery. Search, filter, open containing folders and play local media with byte-range support.

## 1.7.0

Choose filename templates with a live preview and export all matching history rows to UTF-8 CSV. Automatic naming avoids a redundant author prefix in grouped mode.

## 1.6.0

Pause batches at file boundaries. Resume unfinished work after restarting XDrop. The batch editor saves the queue locally by default. Clear its checkbox before starting to keep the queue in memory only.

## 1.5.0

Retry transient connection failures up to twice. Show retry status and allow cancellation during backoff.

## 1.4.0

Import UTF-8 text lists and combine photo, video and animation filters. Retries preserve the selection.

## 1.3.0

Added three languages, optional local download history and per-author folders.

## 1.2.0

Added folder selection, duplicate detection across sessions, manual retries and the dark theme.

## 1.1.0

Added the batch queue, best-quality selection, progress and reports.

## 1.0.1

Fixed the shutdown acknowledgement race that could produce a browser fetch error.

## 1.0.0

Introduced single-post lookup, previews, downloads, GIF and MP3 conversion and local packages.
