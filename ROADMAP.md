# Roadmap

XDrop is a local Linux desktop tool for public post links. Its defaults should stay useful without credentials, telemetry, subscriptions or a hosted service. Keep both a portable source archive and a Debian package. The current stable release is 2.3.0.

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
| 2.3.0 | Browse large galleries by page, move tags and favorites with a local JSON file and prepare the next list during a download |

## Possible next steps

These are proposals without a fixed schedule.

- Consider a provider exchange rate only if its source, units and effective date are verifiable through a documented API.
- Expand Linux compatibility coverage beyond the tested Mint baseline. Debian and Ubuntu remain untested until pinned local images are available.
- Verify large-library performance on physical slow or removable drives and track the cost of the initial directory scan.

Prioritize data safety and reproducible bug fixes over new features. Review changes to external requests and retained data before accepting them.
