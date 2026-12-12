**What changes**

**How I tested** (`python -m unittest discover -s tests -t .`, `ruff check newsreel tests`, `newsreel demo`, an episode render...)

- [ ] New rule: code + guide + test in the same PR
- [ ] New delivery language: locale file + tests (see `.claude/skills/newsreel/references/languages.md`)
- [ ] No personal data, token or third-party media
- [ ] Changelog fragment in `changelog.d/` (see changelog.d/README.md)
- [ ] PR targets `beta` (or `main` only for a release PR or a hotfix; see docs/branching.md)
