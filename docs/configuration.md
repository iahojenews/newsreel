# Configuration

`config/channel.json` holds **only what you changed**; everything else comes from `config/channel.example.json`. Newsreel reads the two merged, and re-reads them whenever either file changes.

## Changing it safely

Edit by hand or through `newsreel serve` (the local UI, `pip install "newsreel[ui]"`). Either way, check it:

```
python -m newsreel config-check            # readable errors, e.g. "schedule.produce_at: '25:00' is not a time in HH:MM"
python -m newsreel config-backups          # backups made before each save
python -m newsreel config-restore [name]   # put a backup back (newest by default)
```

Every save from the UI (and `config-restore`):

1. merges the change into your file and validates the whole configuration (`newsreel/config_model.py`);
2. if anything is invalid, **saves nothing** and shows the errors;
3. writes only the delta over the defaults, so a default you never touched can still change in a new version;
4. backs up the previous file to `config/backups/channel-<UTC time>.json` (the last 30 are kept) and replaces the file atomically (temporary file + rename), so a crash never leaves half a file.

## What is validated

| Section | Rules |
|---|---|
| `environment` | `production` or `staging` |
| `channel` | name, `@handle`, language like `pt-BR`, an IANA time zone |
| `schedule` | times in `HH:MM`, no repeated Short times, weekday name; `auto_produce` (default `false`): the computer makes the episode at `produce_at` on its own (see Schedule below) |
| `brand` | colors as `#RRGGBB`, display and body fonts |
| `voice` | speed 0.5–2, cfg 0–10, steps 1–200, pause 0–2000 ms; `consent` (`by`, `at`, `text`): who confirmed the consent for `reference_wav`, written by the app when a reference is chosen |
| `llm` | `provider`: `claude-code` (default: the agent running the routine), `codex-cli`, `anthropic-api` or `openai-compatible`; `model` and `effort` optional; `stages`: who does each production stage (`research`, `script`, `factcheck`, `packaging`, `shorts`), each `{"provider": ..., "model": ...}` or `{"cloud": "openai" \| "gemini" \| "openrouter" \| "groq" \| "deepseek" \| "mistral", "model": ...}`. A stage left out uses the writer. Cloud keys live in the vault (`llm_keys`) or `NEWSREEL_<NAME>_API_KEY`, never here |
| `sources` | news sources: `name`, `url` (http/https), `kind`, `enabled`, `weight` 0–5, `beats`; no repeated name or URL |
| `paths` | folders for episodes and data (relative to the channel's folder) |
| `content` | `type`: `news-episode`, `long-form`, `podcast` or `text-post`; `pipeline`: overrides of the type's parameters (`minutes` as `[min, max]`, `chapters`, `shorts`...; unknown keys refused). `newsreel content-type` shows the result |
| `distribution` | `ai_generated` (the AI label), `utm_medium`, `public_video_base` (an `https://` address) |
| `platforms` | `slots` in `HH:MM`; the social platforms publish only through their APIs |
| `experiments` | `third_party_logo_opt_in` (default `false`): explicit opt-in for a cited company's logo on a thumbnail (#76, trademark risk — see [experiments-phase5.md](experiments-phase5.md)) |

Sections not in the table are kept as they are. One of them: `video.render_workers` (1–8) sets how many processes render the video. Left out, the app uses 4 when the disk has 15 GB free and 1 otherwise (4 processes keep the frames on disk, about 8.5 GB for an 8-minute episode), and renders again with 1 if 4 run out of disk. Another: `video.gpu_encode` (true or false) encodes the H.264 on the graphics chip (VideoToolbox on a Mac) for the final render (not the draft) and the avatar; left out, it is on with Apple silicon only, and the encode falls back to libx264 when the chip's encoder does not start. VideoToolbox spends far less than the bitrate it is asked for on motion graphics (a final render asked for 6 Mb/s came out at 39 MB, where libx264 gave 91 MB), and it is a less efficient encoder than libx264, so it is asked for twice libx264's rate (12 Mb/s for an episode, 16 Mb/s for a Short, peaks 1.5x that) instead of a quality target (HyperFrames only gives VideoToolbox a bitrate). After the render the app measures the video's real bitrate: below 90% of libx264's (5.4 Mb/s for an episode), it renders again with libx264, so the delivered file never has less bitrate than before the graphics chip was used. `[render] The graphics chip encoded at ...` in the log says when that happened. `NEWSREEL_WHISPER=openai` keeps Whisper off MLX on a Mac.

`video.look` sets the look of the frame (background sets, card material, grain; see the skill's references/scenes.md §The look). Choosing a style writes the style's look there; `{"sets": ["paper", "plain"], "material": "glass", "grain": 0.05, "dither": 0.035, "vignette": 0.5}` changes part of it, and `false` keeps the classic backdrop without texture.

`video.check` holds the edit check's thresholds and `video.rhythm` the pacing arc's targets (newsreel/rhythm.py, the skill's references/scenes.md §Pacing arc): `hook_seconds` (15) and `setup_seconds` (60) end the hook and the setup; `hook`, `setup`, `body` each have `change_seconds` (one visual change every lo–hi s: 1.5–2.5, 2.5–4, 3–6) and `max_gap` (the longest stretch without a change: 3, 3.6, 6 s; `body.moving_hold` 8 s on a photo, clip or chart that moves); `burst_cuts` (4) of `burst_cut_seconds` (0.55); `hold_seconds` (1) and `max_holds` (3); `interrupt_window` ([25, 40]) and `interrupt_seconds` (1); `reset_seconds` (120: never longer without an interrupt or a re-hook); `rehook_seconds` (1.2), `progress_seconds` (1.6); the check's `tolerance` (0.3), `monotony_band` (1 s), `merge_seconds` (0.45) and `check` (`fail` stops `produce`, `warn`, `off`). `video.rhythm.episode` / `.short` override them per format; there a reference profile's `hook`, `setup`, `body` `shot_seconds` become that section's `change_seconds` (with `mode_share` alongside). `nr reference-profile --apply` writes both from videos the owner admires, after a confirmation, and `--undo` puts the previous values back (see the skill's references/metrics.md §Reference profiles).

## Sound

Music and effects are made on the machine (`newsreel/sound.py`), so they are royalty-free. Keys under `brand`:

| Key | Default | What it does |
|---|---|---|
| `music` | the style's bed | `brand/music/<mood>.wav` (newsreel's own) or your licensed file; empty: no music |
| `music_gain` | 0.18 (episode), ×2.5 for a Short | level of the music; under the voice it is also ducked |
| `music_sections` | `true` | newsreel's beds follow the edit: an intro, the hook drives, a story change lifts on the nearest bar line with a sting on the word, explanation sits calm 6 dB lower, the music drops to near silence for 0.4–1.0 s before a reveal, and the last bar is a real ending. `false` loops the bed as before |
| `sfx_gain` | 0.17 | level of the effects; 0 turns them off |
| `sfx_width` | 0.7 | how far an effect pans with the object on screen (0: centre) |
| `sfx_reverb` | 0.16 | the effects' short room send |
| `sfx_max_repeat` | 3 | how many times one effect waveform may play in an edition (the build fails above it) |

Each mood's beat grid is written next to its bed (`brand/music/<mood>.json`). Story-change cuts and burst accents move to the nearest beat when that shifts them by less than 80 ms. For your own music, put `{"bpm": 100, "offset": 0.0}` in a `.json` with the same name next to it to get the same grid and sections (no sting: its key is unknown). Your own effects go in `brand/sfx/<family>/*.wav` (16-bit WAV; families: `whoosh`, `impact`, `riser`, `tick`, `pop`, `type`, `paper`, `glitch`, `shimmer`, `sub-drop`); each use is pitched a little differently.

The mix keeps the voice clearest (light compression on the voice, the music high-passed and ducked, the effects limited) and is normalised to -14 LUFS; the master holds true peak at or under -1.5 dBTP. `nr mix-check <unit>` (also run by `nr produce` and the app before the final render) transcribes a sample of turns from the voice alone and from the mix with Whisper and fails if the mix loses words; it writes `video/mix-check.json`. Every sound and its cause is in `video/project/sound-log.json`.

## News sources

```json
"sources": [
  {"name": "OpenAI blog", "url": "https://openai.com/news/", "kind": "site", "weight": 3, "beats": ["models and products"]},
  {"name": "arXiv cs.CL", "url": "https://arxiv.org/list/cs.CL/recent", "kind": "rss", "enabled": false}
]
```

The research step starts from the enabled sources, higher weight first ([research guide](../.claude/skills/newsreel/references/research.md) §Where to look). With no sources, research works as before.

## Schedule

The Schedule page (app and `newsreel serve`) edits `schedule.*` (times in `HH:MM` in the channel time zone, Short times, weekday of the weekly edition). With **Make it on its own at this time** (`schedule.auto_produce`), saving also writes two tasks of the computer for the channel (`newsreel/autorun.py`): one at `produce_at` that runs `newsreel autoproduce` (an episode only when one is due; never publishes) and one every 15 minutes that runs `newsreel queue-run` (only what the owner scheduled). Windows uses Task Scheduler, macOS launchd, Linux cron. `newsreel autorun-status` says what is installed. Turned off, the produce task is removed and production starts from Home or from a task you set up by hand ([scheduling guide](../.claude/skills/newsreel/references/scheduling.md)).

