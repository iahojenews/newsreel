# Architecture

Newsreel is a local-first content platform — subject, theme and frequency are configuration, and the same pipeline makes a daily news episode, a chaptered long-form video, an audio podcast and the social posts around them. It splits the work in two:

- **The agent** (Claude Code, following the skill in `.claude/skills/newsreel/`) does what needs judgment: finding facts, choosing stories, writing the script and the scenes, reading the checks' reports, operating the browser to publish.
- **The `newsreel` Python package** does what must be mechanical and repeatable, and **fails loudly** when something is wrong: a fact outside the coverage day, a turn the synthetic voice garbled, an idle scene, text that does not fit, a link without a source.

## The pipeline

```
           research            script               voice                    video                    release
nr init → sources/stories → script_turns + scenes → tts → voice-check → captions → build → render → check-edit → thumbs/cover → validate --release → publish
            nr history       check-speech            (VoxCPM2) (Whisper)  (Whisper)  (HyperFrames + GSAP)  (FFmpeg + numpy)            YouTube · TikTok · Substack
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
  video/                  the HyperFrames project, scene-report.json (with the per-shot timeline), edit-report.json + .html, master.json, thumbnail-variants.json
  deliverables/           the MP4, thumbnails, .srt, description, article, podcast cover
  shorts/<slug>/          the same structure for each Short
```
Nothing about your channel is committed: `config/channel.json`, `episodes/`, `data/`, `brand/voice/` and `models/` are in `.gitignore`.

## Modules

| Module | Role |
|---|---|
| `cli.py` | the `newsreel` command; `produce` chains the steps and stops at the first failure |
| `manifest.py` | coverage window, manifest creation, UTM links, description, `validate` (every release rule) |
| `check_edit.py` | the edit check (`nr check-edit`, part of `validate --release`): motion energy, shots, composition sameness, rhythm, text load, legibility, safe areas, audio, hook and banding measured on the rendered MP4 with FFmpeg and numpy; its functions (`motion_curve`, `detect_shots`, `layout_signature`, `shot_timeline`) are reused by other reports. `scripts/reference_reel.py` guards the engine with a fixed reel |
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
| `experiments.py` + `metrics.py` | preregistered experiments and fixed measurement windows per platform |
| `bandit.py` + `ope.py` | Thompson Sampling over thumbnail archetypes (weekly updates, exploration floor) and off-policy evaluation (IPS/DR) gating any policy promotion |
| `longform.py` | long-form structure: chaptered outline, retention beats, long-form thumbnails |
| `scheduler.py` | optional third-party scheduler adapter (Buffer/Metricool), opt-in and dry-run by default |
| `localfirst.py` | the local-first audit: which steps still assume a paid AI licence |

## Design choices

- **Local first.** Voice, transcription and render run on your machine with open models and tools, and the writing can run on a local model (`llm.mode: local`). `newsreel local-first-check` audits the promise step by step and lists what still assumes a paid licence ([local-first.md](local-first.md)); the publishing APIs are optional and free within quota.
- **Checks over trust.** Every rule that once caused a bad video became a check that fails the build or the release. Limits are not loosened to pass; the script is fixed.
- **The LLM provider only moves text (#64).** Claude, the Anthropic API or a local model may draft, but the checks, dossier, references and `validate --release` are identical on every path; the invariant is pinned in `tests/test_guardrails.py` and [local-llm.md](local-llm.md#guardrails-that-survive-any-provider-swap-64).
- **Words drive time.** Scenes are anchored to words (`at`, `on`, `beats`), resolved against the aligned transcript. A word that is not spoken is an error, not a guess.
- **Deterministic render.** Animations are pure functions of the timeline (no `Math.random`, no timers), so a frame at a time is always the same frame.
- **Language is data.** Rules that depend on the spoken language live in locale files, so adding a language does not touch the checks.

## Decisions

### ADR-001: Local UI stack, FastAPI + Jinja2 + HTMX (2026-12-12, #45)

**Context.** `newsreel serve` (#46) needs a local web UI to configure a channel without editing JSON. The two candidates were FastAPI + Jinja2 templates + HTMX (no JavaScript build) and NiceGUI. The same Channel form, saving through `config_model.save()`, was built in both (`spikes/ui-channel/`) and measured:

| | FastAPI + Jinja2 + HTMX | NiceGUI 4.2 |
|---|---|---|
| Lines (Python + templates, no blank lines) | 25 | 22 |
| Time to build the form | ~10 min | ~5 min |
| Tests | `fastapi.testclient` inside the existing `unittest` suite; test written and passing | needs `pytest` and NiceGUI's testing plugin, which the project does not use |
| First load (headless Chromium, loopback) | 216 ms, 2 requests, ~53 KB (page + vendored htmx 2.0.11) | 350 ms, 14 requests, ~604 KB (Vue, Quasar, socket.io) |
| Import time | 0.26 s | 0.49 s |
| Python | works on 3.10–3.12 | **NiceGUI 4 requires Python ≥ 3.11**: incompatible with `requires-python = ">=3.10,<3.13"` |
| Runtime model | plain HTTP requests; every change is a POST | a websocket per tab; state lives in the server process |

**Decision.** FastAPI + Jinja2 + HTMX for v1, in the optional `newsreel[ui]` extra, served by uvicorn and bound to loopback (#46, security model in `docs/ui-security.md`). htmx is vendored as a static file, so the UI works offline and loads nothing from a CDN.

**Consequences.** The form is a little more code than NiceGUI, but it runs on every supported Python, tests run in the current suite, and each state change is an ordinary POST that the Host/Origin/token checks can guard. A richer client (TanStack/React) stays deferred until the UI needs much more interactivity; if it comes, it talks to the same FastAPI routes.

### ADR-003: A native app in Qt for Windows and macOS (2026-12-16)

**Context.** The installed app (`newsreel desktop`) is the web UI of ADR-001 inside a pywebview window. The owner
asked for a real program on each system, with that system's own look, instead of a page in a window. Three options
were weighed: dressing up the web page (days, still a page), Qt for Python with one code base for both systems
(weeks), and a separate native app per system, WinUI and SwiftUI (months, two code bases to keep in step).

**Decision.** Qt for Python (PySide6-Essentials, LGPL, linked dynamically from the wheel), in the optional `gui`
extra, run with `newsreel app`. Qt draws with the system's own style (`windows11` on Windows, `macos` on macOS),
follows its light or dark mode and puts the menu bar where each system expects it. The screens' logic moves out of
`serve.py` into `newsreel/appcore.py`, which imports no UI toolkit: forms' starting values, the patches they save
through `config_model.save`, the parts to install, jobs and production. The web UI and the native app call the
same functions, so a rule changes in one place and both are tested by the same suite (`tests/test_gui.py` drives
the native forms off screen).

**Consequences.** The native app replaces `newsreel desktop` in the installers once every screen is native; until
then both exist and the installers keep opening the web window. `newsreel serve` stays for a server or a browser.
Packaging adds about 70 MB (Qt). A frozen build (PyInstaller or Briefcase) can later give the process its own name
instead of `pythonw`; the app itself does not depend on it.

### ADR-002: Hybrid vs fully local vs stay on Claude (proposed, pending measurement, #63)

**Context.** Phase 3 can draft the script with a local model (hybrid: Claude reviews; fully local: no
Claude in the step) or stay on Claude. The choice must come from measurements on the target machine
(6 GB VRAM class), not from priors: golden quality (#21), per-locale speech/voice checks (#58), blind
style, wall time and VRAM from the PoC (#57), hybrid review effort (#59), judge false accepts (#60)
and the cost baseline (#20).

**Decision.** No path is adopted yet. `newsreel llm-decision` generates the record
([llm-decision.md](llm-decision.md)) from the metric files that exist and applies the gates: golden
pass rate not lower than Claude's, no forbidden or ungrounded hits, blind style losing in at most 40%
of pairs, speech/voice checks clean in every delivery locale, a judge (if used) with no false
accepts, hybrid review effort recorded, and a cost baseline of at least 5 editions. Anything not
measured is reported as pending measurement; pending or failing gates keep the status quo (Claude).
Passing every gate makes a path eligible for the owner's adoption decision; nothing switches
automatically.

**Consequences.** Until the owner runs the PoC and the rest of the measurements, Claude stays the
writer and hybrid stays opt-in. The committed snapshot is all-pending by design; regenerate it, never
fill numbers in by hand.
