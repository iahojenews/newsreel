# Scenes

No text slides: each turn shows an object that does what the sentence says, and each action lands on the spoken word. The engine (`newsreel/scenes.py`) builds the 16:9 episode (object on the right, headline on the left) and the 9:16 Short (object in the center, big captions at the bottom) from the same script format.

## Format

```json
{"id": "t07", "text": "The free plan went from one hundred to twenty messages.", "story_ids": ["s-news"], "source_ids": ["s1"],
 "scenes": [{"type": "strike", "title": "Free got *smaller*", "at": "plan", "on": ["hundred", "twenty"],
             "before": {"value": "100", "label": "messages before"}, "after": {"value": "20", "label": "messages now"}}]}
```
- `at`: word where the scene enters (default: start of the turn). `on`: words, in order, that trigger each action. `beats`: up to 2 words with a camera accent.
- A word that is not spoken (according to the transcript) fails the build. Use words the transcript spells the same way as the script.
- A turn without `scenes` keeps the previous scene. The first turn needs a scene.
- `*part*` in the title gets the gradient highlight. Keep titles short (2 lines in a Short, 3 in the episode). A title a little longer gets smaller type, down to 70% of the base size; past that the build fails with "Scene title too long".
- The turn's `source_ids` become the on-screen credit (the locale's "Source: ..." label) until the source changes. Every turn about an important story has a source.
- Numbers in `to`, `value` and `pct` use the delivery language's separators (`1,300` and `$8.90` in English; `1.300` and `R$ 8,90` in pt-BR).

## Types

Full list, with fields, at the top of `newsreel/scenes.py`. Choose by what the sentence means:

| The sentence is about... | Type |
|---|---|
| a number that is a result | `counter` (`reveal: true` shows the number only when said) |
| several things becoming one | `merge` |
| something replacing others | `replace` |
| things going into a computer | `device` |
| turning off, blocking, permissions | `switches` |
| prices, plans, values | `price` |
| reach in people or devices, percentage | `phones` |
| two sides, before and after side by side | `split` |
| commands, addresses, dates, versions | `terminal` |
| comparing sizes | `towers` |
| one coordinating many | `network` |
| step by step, a process | `flow` |
| a value that changed | `strike` |
| pros and cons, weight on each side | `weigh` |
| opening, CTA, legal notice | `brand` |

## Rules the build checks

- At most 3.6 s without any action (outside `brand` scenes): add a scene or words in `on`. A stretch up to twice that (a pause) gets a camera accent in its middle (`scenes.fill_gaps`); a longer one still fails.
- Minimum variety of types (`video.min_scene_types_episode`, `..._short`); in the episode, two equal types in a row fail. The automatic scenes (`make.auto_scenes` with `need`) swap a repeated type for one not used yet until that minimum shows, making the cards from the turn's own short words when its labels are too long for the narrow types; a Short written by an earlier run gets the same pass before its build.
- Text that does not fit fails: shorten it (values up to ~12 letters in `price` and `counter`).
- Dates, versions and ranges ("60 to 90 days") go in `terminal`: `counter` and `price` animate numbers and would show intermediate values.

## Inspection

The manifest does not prove the pixels, so the pixels are measured: `nr check-edit <unit>` runs on the rendered MP4 (and `nr validate --release` runs it). It writes `video/edit-report.json` and `video/edit-report.html`, a one-page timeline with a thumbnail per shot, the motion curve, the cuts, the sounds and each problem at its timecode. `--report` only measures (it never fails). Everything is local, with FFmpeg and numpy:

| # | Measures | Fails when (defaults; `video.check`, then `video.check.episode` / `.short`) |
|---|---|---|
| 1 | Motion energy: frame difference per 0.5 s window | a run of windows under `still_energy` longer than `max_still_seconds` (3 s; 2 s in a Short), outside a declared hold: a mark whose animation is invisible counts here, not in the mark-based gap rule |
| 2 | Time to first motion, motion in the first 3 s | the first move after `first_motion_seconds` (0.3 s), or the opening's mean energy under `opening_energy` |
| 3 | Composition: where the visual mass of a frame sits (a coarse grid of how far each pixel stands out from the background), one frame per shot | more than `same_composition_share` (40%) of the shots share one composition, or `same_composition_run` (3) in a row do |
| 4 | Shot lengths per section (chapters) | the median outside `shot_median_seconds`, or monotony: (p90 − p10) / median under `monotony_band` |
| 5 | Scene kind, transition and entrance of each shot (the scene report's `timeline`) | one of them above `kind_cap` / `transition_cap` / `entrance_cap` |
| 6 | Words on screen per shot | N words on screen for less than N × `seconds_per_word` (0.25 s), or more than `max_words` (12) outside an evidence kind (`evidence_kinds`: quote, photo, browser, code...) |
| 7 | Text found in the pixels (no OCR): letter height on a 6-inch phone, contrast over the pixels around it | letters under `min_text_mm` (0.8 mm), contrast under `min_contrast` (3:1) |
| 8 | Safe areas (Shorts): text under the platforms' title, buttons or status bar (`safe_areas`, fractions of the frame) | a line of text inside one |
| 9 | Audio: loudness, true peak, voice over music and effects per section, effect repetition (`video/project/sound-log.json`), silence | off −14 LUFS ± 1, true peak over −1 dBTP, voice less than 9 dB over the rest, the same effect 4 times in a row or over half of all effects, silence over 1.5 s that is not a declared hold |
| 10 | Hook | a `brand` scene in the first `hook_seconds` (5 s, the logo-first opening), the first on-screen text sharing no word with the title, a Short whose first frame has no text |
| 11 | Banding: coarse staircases in dark gradients, on the sampled frames | more than `banding_share` of the dark area |

A declared hold (a still the edit wants) is a shot with `"hold": true` in the scene report's timeline (a Short's end card is one) or an entry of the unit's `holds` (`[{"start": 12.0, "end": 14.0}]`). `video.check.release`: `warn` (default for now) lists the problems under `warnings` without failing; `block` fails the release on any problem. The default becomes `block` once the new edit (milestone #193) is in the engine, because today's engine fails sameness and variety by design. Thresholds are never loosened to pass: fix the edit. They tighten as the engine improves.

Each problem reads like the other checks, with the timecode and the fix: `14.0–19.5 s: nothing moves for 5.5 s; add a shot or a camera move.`

**What still needs eyes.** The check sees motion, layout, size and contrast, not meaning. Open a few frames of the MP4 (`nr snapshot <unit> --at <s>` before rendering; `ffmpeg -ss <s> -i video.mp4 -frames:v 1 frame.png` after) and look for cut text, a missing source credit, a wrong number during an animation, an object that contradicts the sentence, a photo that is not what the voice says.

**Reference reel.** `python scripts/reference_reel.py` renders a fixed 45 s Short (the first eight turns of `examples/openui`, at 10 fps) with the real engine and compares its edit report and the layout of golden frames at fixed timecodes with `examples/reference-reel/baseline.json`; CI's `reference-reel` job fails a change that lowers motion or variety, raises sameness or moves a golden frame. A change that improves them on purpose runs it with `--update` and commits the new baseline.

## Creating a new type

When a story needs an object no type shows: write a function `def name(p, s, t, e, js)` in `scenes.py` following the existing ones (the object's HTML + a GSAP animation pinned to `s['marks']`), register it in `SCENES` and `SOUND` (the effect its marks play until it calls `sound.motion()`; see Sound below), and test with `nr build` + `nr snapshot`. Use only palette colors (the reference ones in the code are swapped for the channel's). No `Math.random`, `Date.now` or timers: everything is a function of timeline time.

## Sound

Sound follows what moves, not the scene kind alone (`newsreel/sound.py`, settings in [docs/configuration.md](../../../../docs/configuration.md) §Sound):

- a mark something animates plays its scene's effect, panned where the object sits; a motion primitive or camera move that calls `sound.motion(primitive, at, x=..., size=..., direction=...)` takes that mark's place (`arrive` pops by size, `whip` whooshes its way, a hard cut, `hold` and `leave` are silent);
- a scene change plays its transition (`transition: "cut"` on a scene plays nothing); a story change sweeps with the wipe, gets a sting and lifts the music on a bar line;
- a scene with `reveal: true` (or a `reveal` beat in `video/edit-plan.json`) gets a riser into its first mark, the music ducked to near silence before it, an impact on the word and a tail. The build fails when one of these is missing, or when one effect waveform plays more than `brand.sfx_max_repeat` times.

`video/project/sound-log.json` lists every sound with `at`, `sound`, `kind` (`sfx`, `music`, `duck`) and `cause`; effects add `family`, `variant`, `waveform` (same id = identical samples), `scene`, `pan`, `gain`. `nr mix-check <unit>` confirms the mix keeps every word of the voice.
