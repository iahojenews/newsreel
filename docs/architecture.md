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
| `check_edit.py` | the edit check (`nr check-edit`, part of `validate --release`): motion energy, shots, composition sameness, rhythm, text load, legibility, safe areas, audio, hook, banding and flat (untextured) frames measured on the rendered MP4 with FFmpeg and numpy; its functions (`motion_curve`, `detect_shots`, `layout_signature`, `shot_timeline`) are reused by other reports. `scripts/reference_reel.py` guards the engine with a fixed reel |
| `reference_profile.py` | the reference profile (`nr reference-profile`): measures a local video the owner admires with the edit check's functions plus shots from three detectors (PySceneDetect optional), visual modes, text and audio; stores measurements only in `data/reference-profiles/`; `--apply` / `--undo` set and restore `video.check` and `video.rhythm`; `check-edit --against` compares a render with a profile |
| `i18n.py` + `locales/*.json` | the delivery language: word lists for the checks, number format, on-screen labels, defaults |
| `checks.py` | natural speech, voice text, depth (dossier, word floors, repeats of the last 7 episodes) |
| `history.py` | editorial history; blocks a story already covered unless it is a documented follow-up |
| `tts.py` | VoxCPM2 synthesis per turn with cache and seeds (runs in `.venv-tts`) |
| `audio.py` | Whisper voice check with automatic re-synthesis, aligned captions, -14 LUFS master |
| `scenes.py` | the scene engine: 15 object types whose actions land on spoken words; builds and renders the HyperFrames project |
| `look.py` | the look of the frame: background sets with depth layers and parallax, a colour per story, card materials, light (sweep, shadow with height, rim), depth of field and the texture pass (grain, dither, vignette); each style in `styles.py` picks its sets, material and grain |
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

### ADR-004: HyperFrames pinned at 0.10.49 (2026-12-19, #197)

**Context.** `engine/package.json` pinned 0.10.23. The release notes of 0.10.24 to 0.10.49 (26 releases, 2026-12-08 to 2026-12-18) were read for what touches the scene engine. Only 0.10.31 lists a breaking change, and it is in the Studio/parsers packages (`@hyperframes/parsers/timeline-lanes-html` moved), which newsreel does not use. The commands newsreel calls (`init`, `render`, `snapshot`, `browser ensure`) keep the same flags; `render --help` differs only in one sentence about `--refuse-outside-files`.

**What the renderer gained that matters here**

| Area | Releases | Relevant to us |
|---|---|---|
| Speed | .35, .38–.42, .46 | faster standard x264 preset, direct yuv420 compositing, faster WAV slicing, parallel capture workers started together, large CSS blurs pre-baked in software capture, fewer repeated browser checks |
| Disk and memory | .26, .31, .41, .46 | one copy of each remote download while planning (about half the disk), captured frames removed before the mux, no memory leak between renders in a long-lived process, capped concurrent ffprobe checks |
| Fewer silent failures | .29, .34, .41, .47 | one worker when Chrome has no WebGL instead of refusing, clear failure when Linux has no fonts (instead of blank text), a Chrome that dies opening the render page says why, a watchdog that counts redraws as progress |
| GPU encoding | .24, .31, .40 | a GPU render over 4096 px falls back to libx264; the hardware encoder is tried at the render's own size first; deferred GPU seeks |
| Motion blur | .28, .37, .38, .42 | opt-in (`data-motion-blur="on"` on the root), fewer redraws of WebGL canvases, faster with large blurs |
| Audio | .27, .33, .37 | audio reads wait for a fresh upload, parallel mixing, capped FX chains |
| Chrome | .34 | renders on Chrome 160+ stay fast and correct; the repo pins chrome-headless-shell 158 |

**Measured** (the demo Short `examples/openui`, 1080x1920, 76 s, 30 fps, 2,289 frames; Linux cloud container, 4 workers, `nr demo`, same machine and project for both versions, one run each):

| | 0.10.23 | 0.10.49 |
|---|---|---|
| Draft render | 90.8 s | 91.0 s |
| Delivery render | 128.0 s | 131.6 s |
| Peak memory of the largest process | 416 MB / 419 MB | 416 MB / 419 MB |
| Delivery MP4 | 76,135,307 B | 76,129,327 B |
| `engine/node_modules` | 139 MB | 140 MB |
| Draft frames bit-identical | 1,661 of 2,289 | |
| Draft, lowest PSNR of any frame | 46.6 dB | |
| Delivery, lowest PSNR of any frame | 52.2 dB (libx264 at 6 Mb/s, so the bytes differ; 6 of 2,289 frames identical) | |

Same frame count, duration and audio. No visual regression: every frame is above 46 dB (differences below what an eye sees). Render time did not improve on this demo, which has no heavy blur or remote media, so the gains in the table are not claimed for it. The reference machines were not available to the session; render time and disk on the reference machines (issue acceptance, point 2) are still to be recorded there with `nr demo` on each version.

**Decision per feature**

- **Keep the pin exact** (`0.10.49`, no range). Upgrade by editing both `engine/package.json` and the lockfile in one PR (`scripts/sync_package_data.py` copies them into the package).
- **Motion blur**: nothing of ours does it today (the only `blur()` in the scenes is a static CSS blur behind photos), so there is nothing to delete. It stays off by default; the camera/look milestone can switch it on per composition and measure it.
- **Sub-compositions per story, renderer clips and transitions, audio mixing**: not evaluated in this change. Our scenes, transitions (`#cut`) and FFmpeg mix still do these, and nothing was removed. They are open for the milestone that needs them.

**Upgrade of an existing install.** An in-place app update replaces `engine/package.json` and the lockfile (they are in the release's `files.json`) but leaves `engine/node_modules/` alone (`packaging/keep.txt`), so the old HyperFrames kept running and nothing said so. `util.engine_current()` now compares the pinned version with the installed one: `newsreel doctor` fails the check with the fix (`newsreel setup-install engine`, which runs `npm ci`), and the app's welcome screen lists the engine as not installed again until it is. `tests/test_engine_pin.py` covers it.
