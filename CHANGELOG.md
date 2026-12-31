# Changelog

## 2.3.0 · 2026-12-31

### Gallery and collections

- Open the gallery as soon as the first verified files are ready. Browse pages of 24, 48 or 96 files, jump to a page number and return to your position and filters in the same tab.
- Move between files across pages with the arrow keys. Unmarked stars appear on hover or keyboard focus. Favorites stay marked. On a touchscreen, open a file to change its star.
- Export the entire verified collection, including items hidden by filters. Copy media separately. Preview matches and confirm the import to merge tags and favorites. Ambiguous matches are skipped.
- Keep the JSON private. It contains readable tags, checksums and path fingerprints. It excludes media, history, credentials and the download queue. Importing does not replace the duplicate index.

### Links, drafts and feedback

- Use the XDrop logo to return home during a download. Prepare a separate draft and start it manually. Reloading the tab discards that draft.
- Insert a real example link without contacting a provider. Confirm before replacing text. A separate search action starts the lookup.
- Keep controls in place while notifications appear. Unavailable-post and missing-media messages clear after seven visible seconds or when the link changes. Unresolved warnings stay visible.
- Keep the current queue, preferences, history and download index when upgrading from 2.2.4. No profile migration is required.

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
