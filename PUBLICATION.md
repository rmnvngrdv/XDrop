# Before making XDrop public

A release in a private repository and a change of repository visibility are separate decisions. Keep publication under explicit maintainer control.

## Review what people will see

1. List all branches, tags and reachable objects. Review historical file names, deleted files, commit messages, author and committer fields, taggers and signatures. Check email addresses locally. A new Git identity affects future commits only. A mailmap changes presentation, while original objects remain accessible.
2. Review public-facing examples, artwork, screen captures and metadata. Use invented data for demonstrations and captures. The only approved public post address is the built-in example button value. Recheck that choice if it changes. Check notices, source provenance and contributor permissions. Review issue and pull request history, attachments, forks, wikis, Pages, releases, drafts, caches, artifacts and Actions logs separately.
3. Check every release attachment against its reviewed tag. Rebuild packages from a clean checkout and keep checksums with each release. Review older drafts separately. Preserve private backups of historical binaries before removing any draft.
4. If a secret ever appeared in Git or a log, revoke or rotate it first. Coordinate remediation privately. Never paste the value in an issue, report or workflow.

## Choose a history policy

If any historical attribution or log must stay private, retain the private archive. Start a separate private staging repository from an approved stable tree with an agreed public identity and preserved license notices and credits. Verify its first tree against the reviewed source. Check links and badges for the intended destination. Bring across only individually reviewed release assets. Keep old refs and logs in the archive. Coordinate any history rewrite, repository rename or visibility change separately.

## Check the destination

- Confirm ownership, collaborators, branch protections, tag protections and token permissions. Review allowed actions, external contributors, fork approval rules and any deployments or webhooks. Keep CI read-only with no application secrets.
- Verify a working private reporting route in SECURITY.md. Review secret scanning and push protection where available. Confirm that the release process does not turn on Pages automatically.
- Run the offline suite and package checks. Review the rendered README, license files and all three static site pages. Test installation and upgrade on a disposable desktop profile.
- Record the reviewed tree, package digests, remaining exceptions and the maintainer's decision outside the public source tree. Repeat the checks after any change.

GitHub documents [visibility changes](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility) and [commit email settings](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/setting-your-commit-email-address).
