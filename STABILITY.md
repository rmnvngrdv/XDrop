# XDrop validation notes

## 2.3.0 · Gallery and collection transfer

The gallery and application logic match 2.3.0-rc.5. The stable build updates the account name in the example URL for the same post ID, its test, release metadata and documentation. Inserting the example does not contact a provider.

These figures describe the final candidate on Linux Mint 22.1. Each cell is the median of three trials on synthetic data with a fresh process and Chromium 143 context, rotating the order of the three versions. FFmpeg was disabled. The filesystem cache was left intact. First layout measures the first 24 cards and excludes image decoding. The full count includes verification of the remaining files.

| Files | First layout in 2.2.4, ms | First layout in rc.1, ms | First layout in rc.5, ms | Full count in rc.5, ms |
| --- | ---: | ---: | ---: | ---: |
| 10,000 | 1,498 | 317 | 308 | 904 |
| 50,000 | 7,331 | 1,079 | 936 | 4,078 |
| 100,000 | 14,902 | 2,214 | 1,945 | 8,780 |
| 960 mixed | 3,025 | 221 | 213 | 3,014 |

The first page still requires directory enumeration. At 100,000 files, rc.5 reached the final count 433 ms later than rc.1. Warm completion on the mixed sample took 337 ms versus 143 ms in rc.1. No unchanged file was hashed again. Across 200 direct page jumps the median was 98.5 ms, the 95th percentile was 124 ms and the maximum was 191 ms. The transfer test matched all 100,000 records after export, import and re-export. Results vary with file sizes, storage and system load.

### Verification procedure

Compare builds in separate disposable profiles with the same collection, browser, viewport and FFmpeg setting. Record all trials and any load conflicts. The older measurements below describe a separate rc.1 run.

- Exercise mixed file dates with ties, case variants of supported extensions, dotfiles, symbolic links and same-size replacements. Check the newest verified rows and the order on every page. Cancel during verification and confirm that no further files are opened.
- Measure first layout of 24 verified cards, completion, reopening in the same process, response bytes, peak server RSS, live browser heap and hash counts. A process restart can leave filesystem caches warm. A repeat open of unchanged files should need no extra hashes.
- Measure search after the 120 ms text debounce and page navigation through layout. Track thumbnail decoding separately. On a long page, only cards near the scrolling grid should start loading images. Close during a pending load and check that all server views are released.
- Check sizes 24, 48 and 96 on 10,000 and 100,000 files. At 24 per page, jump to page 2,500 of 4,167. Confirm rows 59,977–60,000, then 16 rows on the last page. Repeat after changing a timestamp, removing a file, changing a favorite in another tab and clearing a search.
- Test the viewer across page boundaries. Verify keyboard focus and player controls, pause after navigation and release on close. Test both with and without FFmpeg.
- Insert the example without issuing a request, including when Enter is held down. Exercise cancel and confirm with a draft. Intercept the lookup locally before submitting and simulate an unavailable post. Verify dismissal after seven visible seconds, pausing, editing, explicit close and independent persistent warnings. Check that a session error survives editing and a repositioned notice expires with a stationary pointer. Never contact the example post in automated tests.
- Check blank and marked thumbnails with a pointer and a keyboard. Tapping the unmarked corner on a touchscreen should open the viewer, where the star remains available.
- Compare form and button positions before, during and after a notification in all three languages and both themes. Try a short viewport and enlarged text. Keep a second draft open during a running job, then test cancellation, retry and recovery in another tab. Use synthetic data for every operation.

Run the offline suite and package checks on the final source and both extracted packages. Exercise the collection round trip below on a disposable profile. A package extraction or APT simulation does not verify a desktop installation.

## 2.3.0-rc.1 · Local gallery candidate

On Linux Mint 22.1, compare the 2.2.4 runtime and the candidate on the same generated tree. The table shows medians of three trials per version, alternating the order. Times in milliseconds include the local API and layout of 24 cards in headless Chromium 143. Each trial starts a fresh process with Python 3.12.3 and a fresh browser context. A warm open closes and reopens Gallery in the same process. Filesystem caches may stay warm.

| Files | First cards, 2.2.4 | First cards, candidate | Full scan, 2.2.4 | Full scan, candidate | Warm first, 2.2.4 | Warm first, candidate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 1,540 | 364 | 1,541 | 1,043 | 984 | 354 |
| 50,000 | 7,884 | 1,418 | 7,884 | 4,825 | 5,313 | 1,261 |
| 100,000 | 14,795 | 2,270 | 14,795 | 8,527 | 9,778 | 2,059 |
| 960 mixed | 3,046 | 232 | 3,046 | 3,140 | 136 | 132 |

Generate tiny unique files in the root and 24 author folders, 10% tagged and 5% starred. The mixed sample includes 40 files of about 8 MiB each and 1 ms extra latency per checksum. Full mixed verification took 94 ms longer. A physical slow or removable disk still needs testing. FFmpeg was off for these measurements.

With 100,000 files, total gallery JSON through the final count fell from 19,175,011 to 11,570 bytes. Peak server RSS fell from 399.8 to 169.2 MiB. Live JavaScript heap after forced garbage collection fell from 16.63 to 1.66 MiB. Each version hashed each file once across the two opens. Directory enumeration and sorting still precede the first page. Server-side filters can take longer than local array filtering. In these trials, candidate search and filter actions took at most 200 ms after excluding the 120 ms text debounce. Timings depend on system load and storage.

Run the offline suite including `tests/test_library.py` against all three runtime trees with `sh packaging/check.sh`. Also test the browser on an empty profile with a separately copied synthetic media tree. Check the preview before confirming, repeat the import, restart and verify the restored count, tags and favorites. Verify cancellation and failed writes with both new and existing databases. Test the old runtime on the same temporary profile and check that original media, the download index, queue, history and preferences remain intact.

## 2.2.4

The runtime and browser assets match 2.2.4-rc.1 apart from the version string. The package check now preserves archived file modes when extracting into a private staging directory. On Linux Mint 22.1 with Python 3.12.3, the candidate passed 157 offline tests in each of the source, portable and extracted Debian trees. The package check rebuilt both files byte for byte with extra local files present in the build directory.

Browser checks covered all three languages in both themes at five widths from 360 to 1280 CSS pixels. Opening and closing the example with the keyboard preserved the text in the editor and made no lookup request. The portable and extracted Debian applications shared a disposable profile.

Run `sh packaging/check.sh` to repeat the offline checks. Before upgrading a desktop installation, compare the package hashes, back up the profile and review the APT simulation.

## 2.2.3

The release preserves the runtime and browser assets tested in 2.2.3-rc.1. Only version metadata and documentation changed after candidate testing.

On Linux Mint 22.1, the host tester ran 154 tests in each of the candidate's three trees using Python 3.12.3, verified byte-identical rebuilds and tested the desktop keyring with a temporary entry. The portable and extracted Debian versions shared a disposable profile. A simulated APT upgrade proposed replacing only XDrop. The installed 2.2.2 was left in place.

Browser checks covered Russian, English and Simplified Chinese in both themes at five widths from 360 to 1280 CSS pixels. They verified an explicit currency across language changes, the Auto defaults, selection across pages, stale preferences in a second tab and keyboard navigation. At 360 pixels, long addresses wrap and the settings dialog can scroll vertically.

The account and exchange rates were simulated. With insufficient funds, a 429 RUB quote displayed approximately 5.36 USD at 80 RUB per USD and 5.16 USD at 83.2114 RUB per USD. Neither estimate offered payment controls. These example rates are test inputs, not provider quotes.

For a stable upgrade, compare both release hashes, back up the existing profile, check the APT plan and verify the installed version and local media after startup. The release checks do not perform live purchases, query bank rates or install the package on a user's desktop.

## 2.2.2 validation notes

## Release scope

The stable release retains the rc.2 application and browser assets. Only version metadata and documentation changed after candidate testing. The sections below distinguish candidate observations from checks made against the final binaries.

Linux Mint 22.1 host testing of rc.2 covered 145 tests in each of the source, extracted Debian and portable trees, a separate system Python 3.12.3 run, reproducibility checks, desktop keyring operations with a temporary secret and a simulated account. The owner separately verified a live balance read, a Bank of Russia rate and a price estimate without a purchase. The host retained 2.2.1 during candidate testing.

The 2.2.2 packages were built from the same application files as rc.2 with stable version strings. The release check compares the Debian payload with the portable application and rebuilds the two packages from that archive. The expected test count is 145 per tree.

## Earlier measurements for 2.2.2-rc.1

The candidate was based on 2.2.1. This report describes offline testing on Debian 13, Python 3.12 and headless Chromium.

## Changes to verify on a desktop

- Open the local manager with up to 5,000 rows. The initial page shows six. Navigate by number, arrows or direct input. Change the size without losing the former first visible item. Check that selections span pages and clear when filters change. Verify the same controls in the provider list. Provider operations have a separate limit of 1,000 selected records and checks accept up to ten of one type.
- Confirm a disappeared destination pauses work. Reconnect the original storage to resume. When restoring a new checkpoint at a changed path identity, verify the new destination before accepting. Checkpoints from older releases have no device and inode pair.
- Confirm the configured route is visible without credentials. Empty fixed or country selections must fail closed. A configured mode alone cannot establish network availability.
- Check a large completed report. Expanding an item, navigating and returning should preserve the open state. The retry action should include valid failures from every page.

## Reproduce the checks

Run from a disposable checkout as a desktop user with Python, Node, Debian packaging tools and desktop-file-utils installed.

```sh
unset SOURCE_DATE_EPOCH
sh packaging/check.sh
python3 -IB tests/bench_stability.py
```

The package check ran 134 tests in each of the source, portable and extracted DEB trees. It verified the desktop entry, JavaScript syntax, package payloads, a 651 KiB installed size, candidate version ordering and byte-identical rebuilds. A separate comparison confirmed that 2.2.1 sorts below 2.2.2~rc.1. For an old baseline copy the same benchmark into the 2.2.1 tests directory and run it from that checkout.

## Local performance

The table shows milliseconds. We alternated three processes per version. Each column is the median of three first calls or three warm medians. Queue and gallery measurements use three additional repetitions per process, all others use five. Each process creates a fresh profile. Filesystem caches may remain warm. The API, gateways and media are simulated.

| Operation | 2.2.1 first | RC first | 2.2.1 warm | RC warm |
| --- | ---: | ---: | ---: | ---: |
| Server construction and config | 2.29 | 2.39 | 0.55 | 0.60 |
| 1,000 posts, metadata only | 4.91 | 5.00 | 5.30 | 4.78 |
| 10,000 posts, metadata only | 53.36 | 55.69 | 52.78 | 52.90 |
| One provider check, 1,000 entries | 2.10 | 0.11 | 1.86 | 0.02 |
| One local check, 1,000 entries | 2.92 | 0.05 | 2.75 | 0.01 |
| Deep history page, 50,000 rows | 2.64 | 0.45 | 2.02 | 0.18 |
| Missing history term, 50,000 rows | 23.78 | 16.40 | 23.70 | 17.17 |
| Scan 10,000 tiny indexed files | 219.93 | 205.75 | 184.59 | 184.73 |

The sixth synthetic single check produced 339,079 → 186 bytes of provider JSON and 220,122 → 294 bytes of local JSON using the benchmark serializer. These sizes describe the local UI response before HTTP framing. Initial list loads still return the complete masked inventory. Provider results include quota timing, so the size varies with the check history. The legacy full response remains available. Network throughput was outside the benchmark.

Median whole-process peak RSS was 64,928 → 64,852 KiB. Median aggregate CPU time for six provider checks was 12.09 → 0.23 ms. For six local checks it was 16.65 → 0.12 ms. Queue and gallery timings varied between runs. Treat them as baselines only.

## Browser and recovery checks

- With 1,000 mock endpoints, open the list, change the protocol filter and close it 100 times. Median time from click to forced layout during the last 50 cycles was 27.0 → 18.9 ms in one comparison. With explicit garbage collection, the candidate reported 2,547 DOM nodes after both 50 and 100 cycles. JavaScript heap remained near 2.5 MB. This short run cannot exclude long-term leaks.
- Exercise 5,000 local and 1,253 provider rows in Russian, English and Simplified Chinese with both themes. Check overflow at 14 widths from 320 to 1,360 CSS pixels and emulate 125%, 150% and 200% scaling with adjusted viewport dimensions. Exercise partial pages, selection, masking, filters, refresh, check deltas and a provider cooldown. Process a 10,000-row synthetic report with an off-page failure and verify the visible DOM stays paged.
- Simulate vault save, reconnect, forget and locked states. Use a fake provider for account workflows including payment races. Exercise a lost response, blocked checks, a stalled proxy reader, missing storage, corrupted queue and history, disk full and converter failure.
- In separate processes, start an offline queue with packaged 2.1.0 or 2.2.1, pause, quit and resume the profile with the candidate from each package. All four combinations preserved the settings file byte for byte and accounted for all six synthetic attachments.

## Deployment checks and limitations

Run the package checks again on the final archives and compare both hashes before installing on Mint. Keep a backup of the existing profile and a verified previous package. Check preferences, indexed media and queue state after the upgrade. Live charges and renewals were outside release testing. Live IPv6 and VLESS routes remain unverified. Reference rates can differ from card and website prices.
