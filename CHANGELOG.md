# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/). While in 0.x, a minor version may change file formats or commands; the notes say how to migrate.

Sections used in each version: **Added**, **Changed**, **Deprecated**, **Removed**, **Fixed**, **Security**.

## [Unreleased]

### Added
- **Delivery language from configuration.** `channel.language` (or an episode's `language`) picks a locale file in `newsreel/locales/` with the word lists the checks use, number formatting, the Whisper language, on-screen labels and default texts. English (`en`), Brazilian Portuguese (`pt-BR`) and Spanish (`es`) ship. New commands `newsreel locales` and `newsreel locales --check` (fails when a locale is missing a key).
- **TikTok Content Posting API** publisher (`newsreel publish-tiktok`, experimental): dry run by default, `--send` to post, chunked upload, status polling, `is_aigc` label, token read from `NEWSREEL_TIKTOK_TOKEN` or `~/.newsreel/`. Tests with a fake transport.
- **`newsreel podcast-check`**: confirms the episode is in the RSS feed (enclosure, date, season, episode) and listed on Apple Podcasts; lists Spotify and Amazon Music as manual checks.
- - **Audio-only podcast file.** `newsreel podcast-audio <episode>` writes `deliverables/<stem>.m4a` (AAC 128k, copied from the mastered MP4 audio, not renormalized) and records it in `outputs.podcast_audio`.
  - - **Podcast Index in `podcast-check`.** When `platforms.directories.podcast_index.feed_id` is set, the public Podcast Index API is checked too; the key comes from `PODCAST_INDEX_API_KEY` (and `PODCAST_INDEX_API_SECRET` for the request hash), never from the repo.
    - - **Docker image on GHCR.** Every `v*` tag publishes `ghcr.io/iahojenews/newsreel` (version, `major.minor`, `latest`) with a provenance attestation.
      - - **PyPI publishing.** `newsreel setup-engine` and `newsreel init-project` ship the engine and the project template as package data; `newsreel demo-media` downloads the demo media from the GitHub release; `release.yml` publishes the sdist and wheel with PyPI's trusted publisher (OIDC) on each `v*` tag, and the version comes from the tag via `setuptools-scm`.
- **YouTube quota handling**: readable errors for `quotaExceeded`, `rateLimitExceeded`, `uploadLimitExceeded`, auth and 5xx, a `quota_estimate` in the dry run, and steps that failed after the upload kept in `distribution_pending`.
- **Docker**: `Dockerfile` and `docker-compose.yml`; CI builds the image and renders the demo inside it.
- User documentation in `docs/`: quickstart, demo, architecture, Docker, YouTube, TikTok, Substack, podcast, FAQ, PyPI evaluation, roadmap, going-public checklist.
- `SECURITY.md`; frame of the demo in `docs/img/`.

### Changed
- **Everything in the repository is now in English**: code, messages, the Claude Code skill (references renamed, e.g. `roteiro.md` → `script.md`), docs, examples' metadata and the config example. The example config now uses `en-US` and `America/New_York`.
- Manifest values renamed: `edition_kind` is `daily`, `weekly`, `explainer` or `special`; emotions are `neutral`, `curious`, `confident`, `surprised`, `suspense`, `calm`, `light`; dossier dimensions and report keys are in English; output files are `-description.txt`, `-cover.png`, `-mobile.png`, `-podcast-cover.png`.
- `platforms.substack.rss_url` and `platforms.directories` added to the config; TikTok slots in the example start at 19:00.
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

[Unreleased]: https://github.com/iahojenews/newsreel/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/iahojenews/newsreel/releases/tag/v0.1.0
