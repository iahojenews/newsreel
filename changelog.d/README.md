# Changelog fragments

Each pull request adds one small file here instead of editing `CHANGELOG.md`, so PRs merged into `beta` in any order never conflict on the changelog.

- Name: `<issue or PR number>.<section>.md`, where section is `added`, `changed`, `deprecated`, `removed`, `fixed` or `security` (for example `25.added.md`). Without a number, use a short slug: `staging.added.md`.
- Content: one or more Markdown bullet lines (`- ...`), written like the lines in `CHANGELOG.md`. A bullet may wrap onto indented lines; they are joined into one line when collected.

The release PR (`beta` → `main`) runs `python scripts/collect_changelog.py X.Y.Z`, which moves every fragment into `CHANGELOG.md` under the new version and deletes the fragments. The section a fragment names is the group it shows under in the GitHub release notes (`added` → New features, `fixed` → Bug fixes, `changed` → Changes, `security` → Security), so pick it by what the change is for the user. See [docs/branching.md](../docs/branching.md).
