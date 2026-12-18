# Branches, beta and releases

newsreel keeps what runs the channel apart from what is still being tried. Two long-lived branches, short-lived branches for the work, and a pull request at every step.

```
feature/<issue>-<slug> ──PR──► beta ──PR (release)──► main ──tag vX.Y.Z──► GitHub release with the installers
                                 │
                                 └── tag vX.Y.Z-beta.N (optional pre-release)
hotfix/<slug> ──PR──► main, then main is merged back into beta
```

| Branch | What it holds | Who runs it |
|---|---|---|
| `main` | The released, stable code. Every commit on it has passed beta. | Production: the daily routine of a real channel. |
| `beta` | The next release: features merged and waiting for homologation. | Staging: a separate checkout that never publishes ([staging.md](staging.md)). |
| `feature/<issue>-<slug>` | One issue or one change. Branched from `beta`. | The developer or agent working on it. |
| `hotfix/<slug>` | An urgent fix for production. Branched from `main`. | Merged to `main`, then `main` is merged into `beta`. |

## Rules

1. **Nothing is pushed straight to `main` or `beta`.** Changes arrive by pull request, with CI green (tests on Ubuntu and Windows, lint, examples, locales, Docker, devcontainer).
2. **A feature branch starts from `beta` and its PR targets `beta`.** Name it after the issue: `feature/25-youtube-analytics`. Write `Closes #25` in the PR body.
3. **Homologate on staging before promoting.** Update the staging checkout to `beta`, run the tests and a dry run of the day's routine there (`nr-staging demo`, `nr-staging produce ... --draft`, publishers in dry run). Staging never publishes.
4. **Promote with a release PR from `beta` to `main`.** Title: `Release vX.Y.Z`. The body lists what changes for the channel and the homologation done. In that PR run `python scripts/collect_changelog.py X.Y.Z`, which moves the `changelog.d/` fragments into `CHANGELOG.md` under the new version.
5. **Tag on `main` after the merge**: `vX.Y.Z`. The release workflow runs the checks, builds the Windows setup `.exe` and the Mac `.dmg`, and attaches them to the GitHub release, where the app's updater finds them. The release notes are the version's section of `CHANGELOG.md`, grouped into New features (Added), Changes (Changed), Bug fixes (Fixed), Security, Deprecated and Removed by `scripts/release_notes.py`; a tag whose version has no section fails before anything is published. To rewrite the notes of releases already out (after fixing `CHANGELOG.md`, for example), run the **Release notes** workflow (Actions → Release notes → Run workflow, `all` or a list of tags). Nothing goes to PyPI or GHCR.
6. **Pre-releases are optional** and tagged on `beta` as `vX.Y.Z-beta.N`. The workflow marks the GitHub release as a pre-release, which the updater offers only to beta builds of the app; its notes are what waits under `[Unreleased]` and in `changelog.d/`.
7. **Hotfixes** go `hotfix/<slug>` → PR to `main` → patch tag `vX.Y.Z+1` → merge `main` back into `beta` so the fix is not lost in the next release.
8. **Production updates only from a tag** (or from `main`), never from `beta` or a feature branch.

## Branch protection (GitHub settings)

Set once by a repository admin under Settings → Branches (or Rulesets), for `main` and `beta`:

- require a pull request before merging;
- require status checks to pass (the CI jobs `test`, `docker`, `devcontainer`);
- block force pushes and deletion;
- for `main`, optionally allow only merges whose head is `beta` or `hotfix/*` (a ruleset with a required branch name pattern on the PR, or a review rule).

## Versions

`setuptools-scm` reads the version from the latest tag, so `vX.Y.Z-beta.N` becomes `X.Y.ZbN` and an untagged commit on `beta` becomes something like `X.Y.Z.devN+g<sha>`. `pip show newsreel` tells which one a folder runs.
