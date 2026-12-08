# Voice

Engine: **VoxCPM2** (openbmb, open), in the `.venv-tts` environment. Each turn is synthesized separately, with a cache: changing one turn re-synthesizes only that one. VoxCPM2 is multilingual; record the reference in the delivery language.

## How synthesis uses the script

- Text: `voice_text` (if present) with the `voice.pronunciations` replacements; the emotion becomes a style instruction in parentheses at the start (the model does not say it).
- Seed: the turn's `seed` or 1000 + position; `audio/seed-overrides.json` changes a turn's seed.
- After each turn: silence trim, low cut, speed (`voice.speed`) and per-turn loudness. Between turns, `pause_after_ms` (or `voice.pause_ms`).
- Output: `audio/final.wav`, `audio/report.json` and the `start`/`duration` times written into each turn of the manifest. Do not edit the manifest while synthesis runs.

## Mandatory check (`nr voice-check --fix`)

Synthesis sometimes garbles a word, usually the first of the turn, and the error is already in the raw audio. The command transcribes each turn alone with Whisper `small` in the delivery language, compares the onset (first 3 words) and the whole turn with the script (minimum 0.80 on both) and, with `--fix`, re-synthesizes failed turns with another seed, for up to 4 rounds. The report stores the hash of `final.wav`; `validate --release` fails without it or with another audio file.

Passing the score is not enough. **Read the `heard` field of every turn**: a meaning change with almost the same letters passes (see the examples in [languages.md](languages.md)). Fix it by rewriting the turn, never by lowering the limit.

If a turn fails all 4 rounds: change the first word, shorten the sentence or spell the number out, and run again.

## Performance and memory

- Do not run synthesis at the same time as a render or with a browser full of tabs: the model may crash while loading.
- On CPU, count ~2 turns per minute; with a GPU, much more. A 10-minute episode has ~80 turns.
- The first use downloads the model if `models/voxcpm` does not exist.

## Another voice or another engine

To swap the engine, replace `newsreel/tts.py` with a module that produces the same output (`audio/final.wav`, `audio/report.json` with `turns[].mix`, and the `start`/`duration` times written into the turns). The rest of the pipeline does not change.
