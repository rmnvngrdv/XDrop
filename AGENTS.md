# Working on XDrop

Follow this guide when changing the repository with a coding assistant. Read the issue, this file and the relevant tests first. Inspect the current diff and preserve unrelated work.

## Product constraints

- XDrop runs on Linux as the signed-in user. Keep the HTTP service local to 127.0.0.1. No login, telemetry, ads or external UI resources.
- Preserve the single-link flow and batch editor. Russian is the default locale. English and Simplified Chinese must work in both themes. Keep documentation in English with localized quick-start notes.
- Keep runtime Python dependencies in the standard library. Support Python 3.8 syntax. FFmpeg and xdg-open are system executables. Preserve the useful portable subset without FFmpeg.
- Keep on-disk formats compatible. Never delete media to fix indexes. Ask before any destructive profile migration, external publication or dependency that changes privacy assumptions.

## Code map

| Area | Entry points and responsibilities |
| --- | --- |
| Launcher and commands | `app.py` owns Server, active jobs, request routing, settings and lifecycle. Use its lock for shared job state. Keep long downloads outside it. |
| HTTP | `transport.py` owns the allowlist, headers, CSRF checks, previews, range responses and graceful shutdown acknowledgement. |
| Providers and transfers | `media.py` parses allowed public status links, validates returned URLs, ranks quality, retries network failures, converts and publishes files. |
| Proxies | `proxy_formats.py` validates interchange files. `routing.py` owns policy, keyring and budget. `proxy_net.py` handles curl streams and the isolated optional Xray process. Test with loopback fixtures, never customer data. |
| ProxyMania | `proxymania.py` handles direct API v2 requests, account state, confirmation and the order journal. `web/proxymania.js` owns the dialog. Use the synthetic provider in `tests/test_proxymania.py`. Keep the API key separate from the proxy pool in Secret Service. Only restore on explicit panel open. Keep secrets out of command arguments, browser responses and profile files. Never use live accounts in automation, log request paths or retry paid operations. |
| Currency display | `rates.py` validates optional dated rates. `web/money.js` formats estimates. Keep the display currency independent of language unless set to auto. Never refresh the bank feed on a preference change. Keep currency conversion outside the payment path. Test with synthetic XML and the offline provider only. |
| Queue | `batch.py` is the sequential worker. `checkpoint.py` stores completed rows and a pending input snapshot. Partial retries must skip completed variants. |
| Data | `storage.py` manages XDG preferences, duplicate verification, history and CSV. `naming.py` only substitutes explicit tokens. |
| Local library | `gallery.py` shares a cancellable scan and serves filtered pages of 24, 48 or 96. A position marker can restore order within the same folder and process. Only active file IDs may serve media. Validate the current file before serving a cached thumbnail. Keep tags independent of history. |
| Collection transfer | `collection.py` and `web/collection.js` transfer metadata in bounded requests. Never accept a path from JSON. Keep preview read-only, require explicit confirmation, revalidate the destination and preserve local marks on overflow. Restored files belong in the collection database, outside duplicate detection. |
| Browser | `web/index.html` loads deferred scripts in order. `app.js` sets up state and translation, feature scripts register handlers, `start.js` starts the session last. CSS is in `style.css`. |
| Navigation | `editor.js` keeps drafts in tab memory. Keep the report snapshot separate from edits. `feedback.js` controls message lifetimes. `pager.js` handles the gallery, proxy lists and batch report. `viewer.js` handles local media navigation. |
| Packaging | `version.py`, `packaging/control`, `build.sh`, `run.sh` and `packaging/` define versions, installation and launches. |

## Change recipes

**A new setting.** Validate its type and range in storage. Supply a default for a 1.x profile. Add the control in HTML, update the settings request and render state in the browser, and decide whether the queue must snapshot it. Test invalid input, restart and concurrent tabs.

**A new message.** The Russian phrase is the key in `web/locales.js`. Add the English and Simplified Chinese values in that order. Use `t()` for dynamic labels and `textContent` for author data, filenames and messages. Keep interpolation separate from translated phrases. Do not translate post contents.

**A new command.** Validate the request on the server, use the protected POST path and return only fields the browser needs. Preserve the exact provider allowlist, redirect blocking and path containment. Add a missing-token test and a successful synthetic case. Do not log raw inputs.

**A performance change.** Reproduce with the same inputs and environment. Measure cold and warm paths separately, count expensive operations and check memory bounds. Document the scope of measurements. Preserve cancellation and duplicate checks.

## Verification

Run these commands from the project root.

```sh
python3 -B -m unittest discover -s tests -v
for script in web/*.js; do node --check "$script"; done
node tests/money.js
sh build.sh
git diff --check
```

For a candidate like `2.2.2-rc.1`, put `2.2.2~rc.1` in Debian control and keep the hyphen in the runtime and portable version. Run `sh packaging/check.sh` to verify a rebuild and test all three trees. Use `python3 -IB tests/bench_stability.py` for offline timings. For large lists exercise first, middle, last and filtered pages, a partial final page, keyboard entry and a selection spanning pages.

Use disposable XDG directories for manual testing as shown in CONTRIBUTING.md. Do not contact live X posts during automated tests. Verify the specific UI state in a browser when it changes. For queue changes, test an interrupted row, completed rows, duplicate inputs, cancellation while waiting and restoration after restart. For storage changes, test non-ASCII paths and read-only or missing data.

Report changed behavior, commands actually run, failures and untested platforms. Do not imply that an extracted Debian payload has been installed on Mint. Leave deployment, GitHub publication and external messages to the maintainer unless explicitly authorized.

Review packaging/files.txt when adding, deleting or moving files. Both builds use only listed inputs. Keep modes explicit and lines sorted by mode and path in the C locale. Follow PUBLICATION.md before proposing any public release. Keep private audit findings out of repository files.
