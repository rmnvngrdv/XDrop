# Security policy

## Reporting

Use **Security → Report a vulnerability** in the project's GitHub repository if private reporting is enabled. Otherwise ask the maintainer for a private reporting channel without sharing technical details in a public issue. Include the affected release, Linux distribution, browser, impact and a minimal reproduction using synthetic data. Remove local paths, tokens, private URLs, database contents and media from attachments.

The current 2.x release is the target for fixes. Earlier 1.x packages are archived development milestones. There is no guaranteed response time or automatic updater.

## Trust boundaries

The application expects a trusted single-user desktop and an ordinary user account. The loopback interface is not a multi-user security boundary. A local process running with the user's privileges can access files and the app. Keep the port local and do not forward it. Avoid running the launcher as root.

Opening a post sends requests to external metadata providers and media hosts as described in README. Responses and downloaded media are untrusted. Keep your browser, Python and FFmpeg patched. The program does not request X passwords or session cookies.

Downloads, preferences, optional history, tags and queue checkpoints are not encrypted by XDrop. A saved queue contains the submitted text, including URL parameters. Disable queue persistence before pasting sensitive input. Clearing history does not delete the duplicate index or media. Exported CSV files contain local folder names.

### Collection files

Keep collection JSON out of public reports and source control. Tags and stars are readable. File sizes and SHA-256 values can identify known content, and the included salt allows someone to check guesses about relative paths. Restrict access to the browser's saved copy and any backups.

Import only a trusted export after checking the chosen media directory. An import can expose matching local files in the gallery, including files the current profile has never downloaded. The preview reads local files. Confirmation records verified matches in the collection database. The importer accepts metadata only and never follows a path supplied by the manifest. A transfer does not verify who created the JSON.

## Proxy credentials

Use only trusted gateways. Plain HTTP and SOCKS5 can expose authentication to the network between the desktop and the proxy. The gateway can observe destinations and traffic patterns. DNS lookups for the gateway can use the local resolver. XDrop uses curl and optionally Xray-core from the local executable search path. Maintain those dependencies and the desktop keyring as trusted system components.

The UI masks revealed passwords after ten seconds and when leaving the list, switching pages or hiding the tab. Check the complete selected count before exporting rows from multiple pages.

Treat proxy TXT, CSV, profile links, clipboard contents and keyring backups as sensitive. Never attach them to a bug report. The default in-memory pool is lost at exit. Explicit exports contain plaintext secrets. Check your clipboard history and downloads directory. Deleting a list does not remove independent exports.

## ProxyMania accounts

The optional API key can authorize spending. Enter it only in the local account dialog. XDrop sends it in the local POST body and the provider requires it in the HTTPS request path. Keep browser captures, network diagnostics and service logs private. Disconnect after use and revoke any exposed key at the provider. Imported credentials follow the local proxy pool policy independently.

Remembering a key is optional. Only enable it on a trusted desktop. Applications running as your user may have access to unlocked keyring entries. A saved key authorizes future account access when you open the panel. Disconnecting leaves the saved entry intact. Use **Forget key** before deleting a profile. Clear any remaining **XDrop ProxyMania** entry in the system password manager if removal fails. Forgetting a key locally does not revoke it at ProxyMania or end sessions in other processes.

The local order journal is an unencrypted recovery aid. A different profile or API key has a separate journal. A lost response can mean a charge succeeded. Resolve it with the original profile and key before attempting another order. Check actual provider transactions before acknowledging any partial or missing order. Automatic retries and redirects are disabled for account operations.

## Reference rates

Currency selection, manual entry and switching cached sources are local. Only Get rate and Update rate make a direct TLS request to `www.cbr.ru/scripts/XML_daily.asp`, outside the proxy pool. The bank sees the public IP. No API credentials, balances, proxy data or amounts accompany this request. Invalid responses and redirects fail closed. Only user-entered and public exchange rates, their source and date enter `display-rates.json`. Expired values are ignored and pruned on the next update. Treat converted amounts as estimates. The provider handles payments in RUB.

## Review expectations

Keep exact loopback host checks, origin checks, per-process request tokens, bounded request bodies, fixed static assets, opaque media identifiers and explicit outbound host checks. Validate names and paths on the server. Use exclusive publication for files. Avoid command shells, redirects, arbitrary preview URLs and broad filesystem routes. Run regression tests with isolated profiles.

## Maintainer checks

Review [publication steps](PUBLICATION.md) before changing visibility. Test with invented links and offline fixtures. Inspect the files listed in packaging/files.txt and build from a clean, trusted tree. Local exports and screenshots may contain account details even when passwords appear masked. Never attach them to a public report. If a credential was disclosed, rotate it with the provider and review stored copies.
