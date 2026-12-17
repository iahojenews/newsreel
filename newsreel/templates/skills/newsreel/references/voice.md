# Voice

Engine: **VoxCPM2** (openbmb, open), in the `.venv-tts` environment. Each turn is synthesized separately, with a cache: changing one turn re-synthesizes only that one. VoxCPM2 is multilingual; record the reference in the delivery language.

## The host's voice from short sentences (closer clone)

On the Voice page (and in the welcome flow, step 6) the owner reads a guided list of about 30 short sentences (`newsreel/voice_samples.py`, `SCRIPTS`), recording each in the page or uploading one file per sentence. Each take is stored in `brand/voice/samples/NN.wav` (mono 24 kHz, trimmed) and measured: 1.5 to 15 s, loud enough, not clipped, and at least 18 dB above the background noise; the page says what to fix.

"Build the voice" (`python -m newsreel.voice_samples build`, at least 5 good takes) transcribes every take with Whisper `small` and drops those that do not say their sentence (match below 0.80). Then it:
- joins the cleanest takes into `brand/voice/reference.wav` (about 18 s), the reference the engine clones from (`voice.reference_wav`);
- keeps the best take and its exact sentence as the continuation prompt (`voice.prompt_wav`, `voice.prompt_text`): synthesis passes both to VoxCPM2 (`prompt_wav_path` + `prompt_text`), which follows the timbre and rhythm more closely than from the reference alone. Both enter the cache key of each turn. In this mode the emotion instruction is left out (the model would read it aloud), so the delivery follows the recorded take;
- writes `brand/voice/samples/manifest.jsonl` (`{"audio", "text"}`), the format of VoxCPM's LoRA fine-tuning. VoxCPM's own guide asks for 5 to 10 minutes of speech and about 20 GB of GPU memory for that training, so it runs on another machine; this repository does not train.

Record only a voice you have the right to use.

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
