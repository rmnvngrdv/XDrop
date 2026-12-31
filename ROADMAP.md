# Roadmap

XDrop is a local Linux desktop tool for public post links. Its defaults should stay useful without credentials, telemetry, subscriptions or a hosted service. Keep both a portable source archive and a Debian package.

## Shipped milestones

| Version | Outcome |
| --- | --- |
| 1.4 | Combine media filters and import UTF-8 lists |
| 1.5 | Retry temporary failures with cancellation |
| 1.6 | Pause and resume unfinished queues across restarts |
| 1.7 | Preview file naming rules and export history |
| 1.8 | Browse verified local downloads |
| 1.9 | Add favorites, tags and search |
| 2.0 | Review architecture, reduce repeated thumbnail work, refine the UI and prepare a public repository |
| 2.1 | Manage local proxy profiles, share a request budget and keep each post on one route |
| 2.2 | Connect a ProxyMania account, preview orders and optionally save the API key in the desktop keyring |
| 2.2.2 | Page large lists, improve recovery and show dated price estimates, including when funds are insufficient |
| 2.2.3 | Choose a display currency independently of language and switch between saved exchange rates offline |
| 2.2.4 | Show a local example link, build from a reviewed file list and verify the contents of both packages |

## Under test in 2.3.0-rc.4

- Fill in a sample post on request, dismiss transient lookup errors and keep unmarked gallery thumbnails unobstructed.
- Open large galleries progressively. Page through verified files in groups of 24, 48 or 96 and jump directly to a page number.
- Keep your place and filters in the current tab. Navigate between local files across page boundaries.
- Return home during a download, prepare the next list and start it manually. Keep temporary feedback separate from actionable warnings.
- Transfer an offline collection to a fresh profile with a separately copied media folder and a reviewed JSON import.

## Candidate follow-ups

These are proposals without a fixed schedule.

- Consider a provider exchange rate only if its source, units and effective date are verifiable through a documented API.
- Test upgrades across Linux Mint editions and maintain an explicit compatibility matrix.
- Verify large-library performance on physical slow or removable drives and track the cost of the initial directory scan.

Prioritize data safety and reproducible bug fixes over new features. Review changes to external requests and retained data before accepting them.
