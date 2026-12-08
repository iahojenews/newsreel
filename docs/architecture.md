# Architecture

newsreel splits the work in two:

- **The agent** (Claude Code, following the skill in `.claude/skills/newsreel/`) does what needs judgment: finding facts, choosing stories, writing the script and the scenes, reading the checks' reports, operating the browser to publish.
- **The `newsreel` Python package** does what must be mechanical and repeatable, and **fails loudly** when something is wrong: a fact outside the coverage day, a turn the synthetic voice garbled, an idle scene, text that does not fit, a link without a source.

## The pipeline

```
           research            script               voice                    video                    release
nr init → sources/stories → script_turns + scenes → tts → voice-check → captions → build → render → thumbs/cover → validate --release → publish
            nr history       check-speech            (VoxCPM2) (Whisper)  (Whisper)  (HyperFrames + GSAP)  (FFmpeg)          YouTube · TikTok · Substack
                             check-voice-text                                                                               nr podcast-check
                             check-depth
```

A **unit** is one video: the 16:9 episode (`episode.json`) or a 9:16 Short (`shorts/<slug>/short.json`). Both use the same turn format, so every command works on both.

## Files of an edition

```
episodes/2026-12-07/
  episode.json            the manifest: dates, sources, stories, script_turns, packaging, outputs, publishing records
  research/               evidence collected by the agent
  script/                 dossier.json, article.json and the check reports
  audio/                  one cached WAV per turn, final.wav, report.json, voice-check.json, captions-aligned.json
  video/                  the HyperFrames project, scene-report.json, master.json, thumbnail-variants.json
  deliverables/           the MP4, thumbnails, .srt, description, article, podcast cover
  shorts/<slug>/          the same structure for each Short
```
Nothing about your channel is committed: `config/channel.json`, `episodes/`, `data/`, `brand/voice/` and `models/` are in `.gitignore`.

## Modules

| Module | Role |
|---|---|
| `cli.py` | the `newsreel` command; `produce` chains the steps and stops at the first failure |
| `manifest.py` | coverage window, manifest creation, UTM links, description, `validate` (every release rule) |
| `i18n.py` + `locales/*.json` | the delivery language: word lists for the checks, number format, on-screen labels, defaults |
| `checks.py` | natural speech, voice text, depth (dossier, word floors, repeats of the last 7 episodes) |
| `history.py` | editorial history; blocks a story already covered unless it is a documented follow-up |
| `tts.py` | VoxCPM2 synthesis per turn with cache and seeds (runs in `.venv-tts`) |
| `audio.py` | Whisper voice check with automatic re-synthesis, aligned captions, -14 LUFS master |
| `scenes.py` | the scene engine: 15 object types whose actions land on spoken words; builds and renders the HyperFrames project |
| `art.py` | A/B/C thumbnails, Short cover, square podcast cover |
| `article.py` | the podcast/newsletter article with every source |
| `youtube_api.py` | optional YouTube Data API publisher with quota-aware errors |
| `tiktok_api.py` | optional TikTok Content Posting API publisher (experimental) |
| `podcast.py` | checks the RSS feed and Apple Podcasts for the episode |

## Design choices

- **Local first.** Voice, transcription and render run on your machine with open models and tools. No paid API is needed; the publishing APIs are optional.
- **Checks over trust.** Every rule that once caused a bad video became a check that fails the build or the release. Limits are not loosened to pass; the script is fixed.
- **Words drive time.** Scenes are anchored to words (`at`, `on`, `beats`), resolved against the aligned transcript. A word that is not spoken is an error, not a guess.
- **Deterministic render.** Animations are pure functions of the timeline (no `Math.random`, no timers), so a frame at a time is always the same frame.
- **Language is data.** Rules that depend on the spoken language live in locale files, so adding a language does not touch the checks.
