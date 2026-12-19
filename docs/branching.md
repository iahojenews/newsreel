# Branches, reviews and releases

Newsreel keeps what runs the channel apart from what is still being tried, and nothing reaches either without the maintainer's review. Every change is a pull request; [release-please](https://github.com/googleapis/release-please) collects the approved ones into a release PR, and only merging that PR makes a version.

```
feature/<issue>-<slug> ──PR (code owner approves, squash)──► release-beta
                                                                 │  release-please keeps one open
                                                                 ▼  release PR: next version + changelog
                                         release PR merged (code owner approves)
                                                                 │
                                    tag vX.Y.Z + GitHub release with the notes
                                    installers built and attached (.exe, .dmg, files.json)
                                    main fast-forwarded to the tag
```

| Branch | What it holds | Who runs it |
|---|---|---|
| `main` | The latest release, exactly. It only moves to a release tag, by the release workflow. | Production: the daily routine of a real channel. |
| `release-beta` | Every approved change not yet released, plus the open release PR. | Staging: a separate checkout that never publishes ([staging.md](staging.md)). |
| `feature/<issue>-<slug>` | One issue or one change. Branched from `release-beta`. | The developer or agent working on it. |

## Rules

1. **Nothing is pushed straight to `main` or `release-beta`.** Changes arrive by pull request into `release-beta`, with CI green (tests on Ubuntu and Windows, lint, examples, locales, Docker, devcontainer, the PR title and the security checks below).
2. **A code owner approves every PR.** [.github/CODEOWNERS](../.github/CODEOWNERS) lists who: for now the maintainer, later a team of moderators. A new push dismisses an earlier approval. Only a repository admin can bypass the rules.
3. **The PR title is a Conventional Commit**, because PRs are squash-merged and the title becomes the commit release-please reads:

   | Title | Goes into the release notes as | Next version (while 0.x) |
   |---|---|---|
   | `feat: ...` | New features | minor (0.3.6 → 0.4.0) |
   | `fix: ...` | Bug fixes | patch (0.3.6 → 0.3.7) |
   | `perf: ...`, `security: ...`, `deps: ...`, `revert: ...` | Performance, Security, Dependencies, Reverts | patch |
   | `docs:`, `refactor:`, `test:`, `ci:`, `build:`, `chore:` | not listed | none on their own |
   | `feat!: ...` (a `!` after the type) | New features, marked breaking | minor while 0.x, major from 1.0 |

   An optional scope goes in brackets: `fix(shorts): ...`. Write the rest as the line a user reads in the release notes. The **PR title** check fails on any other shape.
4. **A feature branch starts from `release-beta`** and is named after the issue: `feature/25-youtube-analytics`. Write `Closes #25` in the PR body.
5. **Homologate on staging before releasing.** Update the staging checkout to `release-beta`, run the tests and a dry run of the day's routine there (`nr-staging demo`, `nr-staging produce ... --draft`, publishers in dry run). Staging never publishes.
6. **Release by merging the release PR.** release-please opens it (title `chore(release-beta): release X.Y.Z`) and updates it after every merge; it changes `CHANGELOG.md`, `version.txt` and `.release-please-manifest.json`. To change the version it proposes, put `Release-As: X.Y.Z` in the body of a commit. To fix how a merged PR reads in the notes, edit that PR's description and add a block `BEGIN_COMMIT_OVERRIDE` / one Conventional Commit per line / `END_COMMIT_OVERRIDE`; release-please uses it instead of the title the next time it updates the release PR. Merging it (with a code owner's approval) tags `vX.Y.Z`, creates the GitHub release with the notes, builds the Windows setup `.exe`, the Mac `.dmg`, the incremental update list and the demo media, attaches them and only then publishes the release, which stays a draft until every file is there ([release.yml](../.github/workflows/release.yml)), then moves `main` to the tag. Nothing goes to PyPI or GHCR.
7. **Urgent fixes** take the same road: a `fix:` PR into `release-beta`, then merge the release PR right away.
8. **Production updates only from a tag** (or from `main`, which is the same commit), never from `release-beta` or a feature branch.

### CI runs once

Each change is tested once, on its pull request. CI and the security checks do not run again on the push that merges it into `release-beta`, nor when `main` moves to a tag: that code was just tested. A new push to a PR cancels the run of the push before it. On the release PR, which changes only `CHANGELOG.md`, `version.txt` and `.release-please-manifest.json`, the test job only checks that it changes nothing else (and fails if it does), and the other required checks are skipped, which counts as passed. The security checks also run weekly, and any workflow can be run by hand from **Actions**.

release-please runs on every push to `release-beta`; to open or refresh the release PR without a push, run **Actions → release-please → Run workflow** on `release-beta`. To rebuild the installers of a release that exists, run **Actions → Release → Run workflow** with its tag.

## Repository settings (once, by an admin)

- **Secret `RELEASE_PLEASE_TOKEN`**: a fine-grained personal access token of an admin, for this repository only, with *Contents*, *Pull requests* and *Issues* read and write. Pull requests that GitHub's own token opens get no CI, so without it the release PR could not pass its checks; it also moves `main` past its ruleset.
- **Rulesets**, for `main` and `release-beta`: require a pull request with 1 approval and a code owner's review, dismiss stale approvals, require the status checks (`test`, `docker`, `devcontainer`, `title`, `pip-audit`, `zizmor`, `dependency-review`), block force pushes and deletion; bypass: repository admins. For tags `v*`: only admins (and so the token above) may create, move or delete them.
- **General → Pull requests**: allow squash merging with the PR title as the commit message; delete head branches after merge.
- **Actions → General → Fork pull request workflows**: require approval for all outside collaborators, so a first contribution runs no code in CI before a maintainer looks at it.

## Security checks

All free for a public repository:

| What | Where | Catches |
|---|---|---|
| Secret scanning with push protection | repository settings | a token committed by mistake (the push is refused) |
| Dependabot security updates and version updates (monthly, a 7-day cooldown, PRs into `release-beta`) | settings, [dependabot.yml](../.github/dependabot.yml) | vulnerable or outdated actions and Python packages |
| CodeQL | settings (default setup) | vulnerable patterns in the Python and JavaScript |
| Dependency review, pip-audit | [security.yml](../.github/workflows/security.yml) | a PR that adds a dependency with a known vulnerability; advisories published later (weekly run) |
| zizmor | [security.yml](../.github/workflows/security.yml) | unsafe workflows: broad permissions, untrusted text in shell, unpinned actions |
| OpenSSF Scorecard | [scorecard.yml](../.github/workflows/scorecard.yml), badge in the README | a public grade of all of the above |
| Spam guard | [spam-guard.yml](../.github/workflows/spam-guard.yml) | download-and-run lures in issues and comments and posts from accounts younger than 14 days (comments hidden, issues labelled `needs-triage`; nothing deleted) |
| Private vulnerability reports | [SECURITY.md](../SECURITY.md) | vulnerabilities reported without a public issue |

Every action in the workflows is pinned to a commit (a tag can be moved to other code; a commit cannot), and a test fails if one is not.

## Versions

`setuptools-scm` reads the version from the latest tag, so an untagged commit on `release-beta` becomes something like `X.Y.Z.devN+g<sha>`. `pip show newsreel` tells which one a folder runs.
