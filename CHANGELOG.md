# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/). While in 0.x, a minor version may change file formats or commands; the notes say how to migrate.

Sections used in each version: **Added**, **Changed**, **Deprecated**, **Removed**, **Fixed**, **Security**.

## [Unreleased]

### Added
- Credits in the README and CONTRIBUTING: Felipe Venturini and Sioux (@sioux1to1), who helped make IA Hoje happen.

### Changed
- README shows the PyPI badge and `pip install newsreel`; `docs/pypi.md` records the first upload (0.2.1) (#8).
- `docs/going-public.md`: the social preview is uploaded, so the checklist is complete (#11).

## [0.2.1] — 2026-12-08

First release published to PyPI (`pip install newsreel`).

### Added
- `.devcontainer/devcontainer.json` for GitHub Codespaces and VS Code (Python 3.12, Node.js 22, FFmpeg, dependencies); CI builds it and runs the tests inside it (#13).
- `docs/img/social-preview.png` (1280x640) for the repository's social preview.

### Changed
- Every GitHub Action moved to its Node.js 24 major (checkout v7, setup-python v7, Docker actions v4/v6/v7, action-gh-release v3); a test blocks going back (#14).
- `docs/going-public.md` records the commit-email decision (kept) and the checklist status (#10, #11).
- `docs/pypi.md`: the `pypi` environment must allow the `v*` **tag** pattern (#8).

### Security
- The SHA-1 in the Podcast Index request signature is required by that API; the code says so and the CodeQL alert was dismissed as a false positive.
- The CI workflow limits its `GITHUB_TOKEN` to `contents: read` (CodeQL `actions/missing-workflow-permissions`), and a test fails if any workflow has no `permissions` block.

## [0.2.0] — 2026-12-08

The repository moves to English, the delivery language becomes a setting, and the six roadmap issues (#1–#6) are done.

### Added
- **Delivery language from configuration.** `channel.language` (or an episode's `language`) picks a locale file in `newsreel/locales/` with the word lists the checks use, number formatting, the Whisper language, on-screen labels and default texts. English (`en`), Brazilian Portuguese (`pt-BR`) and **Spanish (`es`, #1)** ship. `newsreel locales` lists them.
- **`newsreel locales --check` (#2):** fails when a locale is missing a key that `en.json` has (or has one it doesn't); runs in CI and before every release. Word lists such as `voice.contractions` differ per language by design: only the section must exist.
- **Audio-only podcast file (#3):** `newsreel podcast-audio <episode>` writes `deliverables/<stem>.m4a` (AAC 128k from the mastered MP4 audio, no loudness filter) and records it in `outputs.podcast_audio`.
- **`newsreel podcast-check`**: confirms the episode is in the RSS feed (enclosure, date, season, episode) and listed on Apple Podcasts, and, **with Podcast Index (#4)**, on the apps that read it when `platforms.directories.podcast_index.feed_id` and the `PODCAST_INDEX_API_KEY` / `PODCAST_INDEX_API_SECRET` environment variables are set. Spotify and Amazon Music are listed as manual checks.
- **Docker image on GHCR (#5):** every `v*` tag publishes `ghcr.io/iahojenews/newsreel` (version, `major.minor`, `latest`) with a provenance attestation.
- **Ready for PyPI (#6):** `newsreel setup-engine` and `newsreel init-project` ship the render engine and the project template as package data; `newsreel demo-media` downloads the demo Short from the GitHub release; the version comes from the Git tag (`setuptools-scm`); `release.yml` builds the wheel on each tag and publishes it with PyPI's trusted publisher once `PYPI_PUBLISH` is set (see `docs/pypi.md`).
- **TikTok Content Posting API** publisher (`newsreel publish-tiktok`, experimental): dry run by default, `--send` to post, chunked upload, status polling, `is_aigc` label, token read from `NEWSREEL_TIKTOK_TOKEN` or `~/.newsreel/`. Tests with a fake transport.
- **YouTube quota handling**: readable errors for `quotaExceeded`, `rateLimitExceeded`, `uploadLimitExceeded`, auth and 5xx, a `quota_estimate` in the dry run, and steps that failed after the upload kept in `distribution_pending`.
- **Docker**: `Dockerfile` and `docker-compose.yml`; CI builds the image and renders the demo inside it.
- User documentation in `docs/`: quickstart, demo, architecture, Docker, YouTube, TikTok, Substack, podcast, FAQ, PyPI, roadmap, going-public checklist.
- `SECURITY.md`; frame of the demo in `docs/img/`.

### Changed
- **Everything in the repository is now in English**: code, messages, the Claude Code skill (references renamed, e.g. `roteiro.md` → `script.md`), docs, examples' metadata and the config example. The example config now uses `en-US` and `America/New_York`.
- Manifest values renamed: `edition_kind` is `daily`, `weekly`, `explainer` or `special`; emotions are `neutral`, `curious`, `confident`, `surprised`, `suspense`, `calm`, `light`; dossier dimensions and report keys are in English; output files are `-description.txt`, `-cover.png`, `-mobile.png`, `-podcast-cover.png`.
- `platforms.substack.rss_url` and `platforms.directories` (Apple Podcasts, Spotify, Amazon Music, Podcast Index) added to the config; TikTok slots in the example start at 19:00.
- `.gitignore` now ignores the whole `brand/` folder.

### Fixed
- The documented Node.js requirement was 20+, but HyperFrames 0.10.23 needs **22.19+**; the docs, installer notes and Docker image now say so, and `newsreel doctor` checks the version.

**Migrating from 0.1.0:** a channel in Portuguese sets `"language": "pt-BR"` and renames the manifest values above (`check-voice-text` names any old emotion it finds); `forbidden_closings` and `legal_notice` can be left empty to use the locale's defaults.

## [0.1.0] — 2026-12-08

First public version of the package and the skill.

### Added
- Guided research with coverage window, date evidence and history of previous editions.
- Script checks: natural speech, voice text (spoken form, emotion, pause) and depth (dossier per story and per repository).
- Local voice with VoxCPM2 and a per-turn voice check with Whisper (`voice-check --fix` re-synthesizes with another seed).
- Scene engine on HyperFrames: 3D objects, every action on its spoken word, a gate on still stretches, layout audit.
- Audio master at -14 LUFS, true peak ≤ -1 dBTP.
- A/B/C thumbnails, Short and podcast covers, description with UTM links, podcast article with sources.
- `validate --release` gate before publishing.
- YouTube publishing by browser or by the YouTube Data API (`publish-youtube`).
- `newsreel demo`: renders a real published Short from its finished narration, without the voice model.
- Installers for Windows and macOS/Linux; CI on Ubuntu and Windows.

[Unreleased]: https://github.com/iahojenews/newsreel/compare/v0.2.1...HEAD
[0.2.1]: https://github.com/iahojenews/newsreel/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/iahojenews/newsreel/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/iahojenews/newsreel/releases/tag/v0.1.0
