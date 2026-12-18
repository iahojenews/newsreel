# Contributing

Thanks for your interest. newsreel is a local video pipeline driven by an agent; good contributions are usually a new check that prevents a real mistake, a scene type, a publisher, or a new delivery language. Issues labeled **good first issue** are a good start ([roadmap](docs/roadmap.md)).

Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).

## Setup
```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev,ui]"
cd engine && npm ci && npx hyperframes browser ensure && cd ..
python -m pytest tests
ruff check newsreel tests
python -m newsreel demo        # scenes and render end to end
```
No local setup? Open the repository in **GitHub Codespaces** or in VS Code with the Dev Containers extension: `.devcontainer/devcontainer.json` brings Python 3.12, Node.js 22, FFmpeg and the dependencies, and CI builds it and runs the tests inside it on every PR. It covers tests and lint; to render the demo use Docker: `docker compose run --rm newsreel demo` ([docs/docker.md](docs/docker.md)).

## Branches

`main` is the latest release that channels run; `release-beta` holds the approved changes not yet released. Branch from `release-beta` (`feature/<issue>-<slug>`) and open the PR against it. A code owner reviews every PR, and the PR title must be a Conventional Commit (`feat: ...`, `fix: ...`): PRs are squash-merged and release-please builds the changelog and the next version from those titles. A release happens only when the maintainer merges release-please's release PR. Details: [docs/branching.md](docs/branching.md). To try `release-beta` with your channel's settings without publishing anything, use a staging copy: [docs/staging.md](docs/staging.md).

Pull requests to `beta`, `release-beta` and `main` get an automatic review from Greptile. What it checks, the files it reads for context and what it skips live in [.greptile/](.greptile/) (`config.json`, `rules.md`, `files.json`); when a rule below changes, update `.greptile/rules.md` in the same PR.

## Rules

- **English everywhere in the repository**: code, messages, docs, the skill, commits. What a channel delivers comes from its locale (`newsreel/locales/<lang>.json`); never hard-code delivery text in Python or the scene engine. Use `i18n.label(...)` for labels and `i18n.setting(...)` for configurable texts.
- **A new language** is a locale file plus a test in `tests/test_checks.py` that runs the speech and voice checks on a sample in that language. Keys and pitfalls are in the [languages guide](.claude/skills/newsreel/references/languages.md).
- **A new editorial rule changes three places in the same PR**: the code that checks it, the guide in `.claude/skills/newsreel/references/` that explains it, and a test.
- Don't loosen a limit (voice, still scene, title, link) to make a case pass; fix the cause.
- **Publishers** (YouTube, TikTok, anything new): official APIs only, tokens read from `~/.newsreel/` or environment variables, never from the repository; dry run by default; tests with a fake transport, no network and no credentials (see `tests/test_youtube_api.py` and `tests/test_tiktok_api.py`). Never automate logins, passwords or CAPTCHAs.
- No real channel data in examples beyond `examples/openui` (see `examples/LICENSE-MEDIA.md`).
- Python 3.10–3.12; no paid dependency by default. An external service integration goes in as an optional extra (`[project.optional-dependencies]`).
- Do not edit `CHANGELOG.md`: release-please writes it from the PR titles. Write the title as the line a user reads in the release notes (`fix(shorts): a long title no longer stops the render`).

## Credits

newsreel was created by **Felipe Venturini** ([@felipe-venturini](https://github.com/felipe-venturini)), with the help and support of **Sioux** ([@sioux1to1](https://github.com/sioux1to1)). Contributors are listed in the [GitHub contributors graph](https://github.com/iahojenews/newsreel/graphs/contributors).

## Reporting problems

Open an issue with the command, the output of `newsreel doctor` and the error. Don't paste tokens, `client_secret.json` or a `config/channel.json` with personal data. Security problems go through [SECURITY.md](SECURITY.md), not issues.
