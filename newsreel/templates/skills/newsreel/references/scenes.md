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
| the stories to come, in quick shots (the loop turn) | `teaser` (`shots: [{label, icon \| img}]`, `images`) |
| the identification sting, mid-video CTA, legal notice | `brand` (never the opening) |

## The cold open (the first seconds)

The picture proves the title's promise from frame 0, the same way the script does ([script.md](script.md) §Episode structure). `nr validate` checks it (`checks.hook`, code `hook`):
- **The first scene is content, never `brand`.** Turn 0 gets the scene of the edition's strongest fact (the number, the before and after, the official photo or the product), picked like any other turn. Its on-screen text shares at least one keyword (a number or a word of 4 letters or more) with the title.
- **It moves from frame 0.** The build opens the first scene at `scenes.SETTLE` (1.22×) and settles it to its size in 0.9 s, under a short riser; the first motion must come within 0.3 s (`first_motion` in `video/scene-report.json`). No fade from black, no logo card.
- **The logo card comes back as a sting** of 1.2–1.8 s (`"sting": true`) at the identification turn: the turn marked `"part": "identification"`, else the first turn that says the channel's or the narrator's name. Never before the first content scene, never in the first 30 s (`checks.HOOK_SECONDS`); if the voice brings it earlier, `pace` drops it. Channel identity in the opening is the small persistent logo in the corner.
- **The teaser strip** opens the loop turn (`"part": "loop"`, else the first turn between 10 and 40 s that asks a question or says one of the locale's `hook.loop_cues`): 2–3 shots of the objects of the stories to come (the official photo, else the number or the name), 0.6–0.9 s each, hard cuts. The turn's own scene follows.
- In a Short, the first frame has a headline and an object (a card, a value or a photo).

## Official photos and clips with the visual pack

The official media scenes (`photo`, `clip`, `gallery`, `spotlight`, `compare`, and a photo or video inside a drawn object) get more from the optional visual pack (`nr setup-install vision`, `newsreel/vision.py`). The models run once per media file before the build (`vision.prepare`, called by `nr build`; `nr vision <unit>` runs them ahead and reports what each found and how long it took) and cache their answer next to the file (`images/<file>.vision.json`, plus `<stem>.cutout.png`, `<stem>.depth.png`, `<stem>.layer0..2.png`, `<stem>.private.png`). Without a model the scene keeps the flat look and the edition builds exactly as without the pack.

| Found | Look |
|---|---|
| the subject cut out (BEN2), covering 4% to 85% of the photo | **cutout hero** on the unit's first photo scene: the photo dimmed behind, the scene title's words behind the subject, the subject standing with a contact shadow |
| a depth map (Depth Anything V2 Small) | **depth**: three planes of the photo move apart while the camera pushes and pans; the far plane is out of focus |
| a face (YuNet) | **focus**: the push-in ends on the subject's face; in the Short the card is filled and cropped so the face stays whole (`vision.crop`) |
| the clip's shots (PySceneDetect) | the clip starts on a shot boundary: the first shot with a face, else the first that is not a title card, a fade or a flash, from which the whole turn can play (`vision.pick_start`) |

A photo scene may set `"look": "flat"` (today's look, only the face focus), `"depth"` or `"cutout"` to ask for one; `video.vision: false` in the configuration turns the pack off for the channel. Privacy: the largest face is the subject, with any face at least half its area; every other face (a bystander) is blurred in the copy the video shows, and that photo keeps its blurred copy whole (no planes, no cutout). When even the largest face is under 0.5% of the photo (a crowd behind a product), every face is blurred. The policy is unchanged: only official media, with its credit; a cutout or a depth move is still that photo, and nothing generates imagery of real people or products.

## Rules the build checks

- The scene after a `brand` sting or a `teaser` enters when they end (1.2–1.8 s; 0.6–0.9 s a shot), earlier than its `at` word if needed (`scenes.holds`).
- The longest stretch without a visual change depends on the section of the edit plan (`video.rhythm`): 3 s in the hook, 3.6 s in the setup, 6 s in the body (8 s on a photo, clip or chart that moves by itself); a declared `hold` is exempt; `brand` scenes are exempt. A stretch over the limit gets camera accents across it (`scenes.fill_gaps`; the camera module's move once it exists, `rhythm.camera_fill`); one still over it fails: add a scene or words in `on`. Without `video/edit-plan.json` the same per-section limits apply (no beats).
- Minimum variety of types (`video.min_scene_types_episode`, `..._short`); in the episode, two equal types in a row fail. The automatic scenes (`make.auto_scenes` with `need`) swap a repeated type for one not used yet until that minimum shows, making the cards from the turn's own short words when its labels are too long for the narrow types; a Short written by an earlier run gets the same pass before its build.
- Text that does not fit fails: shorten it (values up to ~12 letters in `price` and `counter`).
- Dates, versions and ranges ("60 to 90 days") go in `terminal`: `counter` and `price` animate numbers and would show intermediate values.

## Pacing arc (the edit plan)

The edit has an arc, not a flat rhythm (`newsreel/rhythm.py`). `nr edit-plan <unit>` (run by `produce` after the captions and before the build) writes `video/edit-plan.json` from the script and the measured voice; the build follows it. A person may edit it: an edited plan is kept while the script's words stay the same.

- **Sections** with a density target (one visual change every N s; `video.rhythm`): `hook` 0–15 s every 1.5–2.5 s, `setup` to 60 s every 2.5–4 s, then `story n`, `payoff` and `close` at body density, every 3–6 s. A reference profile (`nr reference-profile --apply`) replaces a section's range with the references' `shot_seconds`.
- **Beats**: `burst` (4–6 punch-in cuts under 1 s each, on the frame, at the start of each story and at the two-thirds moment), `hold` (1 s of stillness before a reveal; the `reveal` beat after it gets the riser, the ducked music and the impact), `interrupt` (the spoken key word in full-frame type, inverted colours, for 1 s: one between 25 and 40 s, then before 120 s pass without one), `rehook` (1.2 s card with the locale's "Coming up" and the next story's headline, on the re-hook sentence), `progress` (the story index, `2 / 3`, at a story's start).
- **Actions on meaning**: `pace()` and the automatic scenes put the object's actions on the number, the name, the verb of change or the negation (`rhythm.rank`; the locale's `rhythm.change_verbs` and `rhythm.negations`), one per interval of the section; a stretch with only filler words is left to the camera. Every sixth word is the last resort only. `video/scene-report.json` → `rhythm.meaning` gives the share of actions on such words (the automatic scenes of the demo edition: 71%).
- With a shot list (`video/shots.json`), the plan lists each shot's section and the beats inside it, and the bursts start on a story's first shot. The retention prior (`video.learn_from_retention`) is read for the beats: in `apply` mode a beat type the channel's retention table caps loses its optional uses; its suggestions are listed under `retention`.

`nr check-rhythm <unit>` (in `produce`, after the build and before the render) compares the plan with the visual changes the build made (`video/scene-report.json` → `rhythm.events`; changes closer than 0.45 s count as one; bursts and cards are contrast, not density) and fails when:

| Fails when | Default |
|---|---|
| a section's interval between changes misses its range by more than `tolerance` | 30% (sections under 4 s, or under twice the low end, are not measured) |
| no `interrupt` was built in `interrupt_window` (edits of at least 30 s) | 25–40 s |
| more than `reset_seconds` pass without an `interrupt` or a `rehook` | 120 s |
| every gap between changes falls inside `monotony_band` | 1 s |

It prints a text timeline of the edit (one character a second: `.` nothing, `:` one change, `|` more, a beat's letter where it starts) and writes `video/rhythm-report.json`, with `arc.ratio` (changes per second in the hook over the body; the demo's automatic scenes: 3.0). `video.rhythm.check`: `fail` (default) stops `produce`, `warn` lists the problems, `off` skips the check.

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

**Reference profile.** `nr reference-profile <video file>` measures a video the owner admires (a local file; newsreel downloads nothing) with these same functions and writes `data/reference-profiles/<name>.json` and a timeline page in this format, with measurements only. `nr reference-profile --apply <name>` turns the measured ranges into `video.check.<format>` and `video.rhythm.<format>` after the owner confirms (`--undo` puts the previous values back), and `nr check-edit <unit> --against <name>` prints the distance between the render and the reference per measurement ([metrics.md](metrics.md) §Reference profiles).

## Motion language

Every scene moves with the same small vocabulary (`newsreel/motion.py`), not with hand-typed curves:

- **Durations**: `instant` 0.12 s, `quick` 0.24, `base` 0.4, `slow` 0.7, `travel` 1.0 (camera).
- **Eases** (registered once with GSAP's CustomEase): `enter` (long-tailed arrival), `exit` (accelerates away; cut on its fastest frame), `emphasis` (an accent's punch), `settle` (overshoot, then settle), `travel` (slow, fast, slow), `snap` (a switch), `drift` (an object at rest), plus `land` (a drop that bounces), `spring`, `stepped` (12 steps a second) and `linear`. A raw GSAP ease anywhere but `motion.py` fails `tests/test_motion.py`.
- **Entrance families**, chosen by what the object means: `from-source` (it leaves what produced it), `drop`, `slide-from-edge`, `grow`, `unfold`, `type-on`, `assemble`. Each kind declares one (`@enters(...)`); the exit of the scene mirrors it (what dropped falls away, what slid in leaves by the other edge). A kind that declares `None` gets one different from the previous scene's. No family is used by more than 30% of the kinds, and each by at least 3 (checked by the tests).
- **Overlap**: the texts of a card trail the card by 2–4 frames (`cascade`, done by `arrive`).
- **Smear**: a move faster than 80 px a frame gets a blur and a stretch along the move on its 2–3 fastest frames. `video.motion_blur: true` replaces it with HyperFrames' render-time motion blur (`data-motion-blur`), which looks truer on flat movers but costs render time.
- **Living idle**: between actions an object drifts slowly and does a small thing of its own every ~3 s (a light sweeps the card, a needle trembles, a caret blinks, a glow breathes) instead of a sine wobble.
- **Hold**: a deliberate still after a reveal (`js.hold`, at most 2 s) is not filled with camera accents; the holds and each scene's family go to `video/scene-report.json`, and the edit check reads the family as the shot's entrance (`video.check.entrance_cap`).

## Creating a new type

When a story needs an object no type shows: write a function `def name(p, s, t, e, js)` in `scenes.py` following the existing ones (the object's HTML + its animation pinned to `s['marks']`), declare its entrance family with `@motion.enters('drop')` (or another), register it in `SCENES` and `SOUND` (the effect its marks play until it calls `sound.motion()`; `arrive`, `move` and `leave` already do; see Sound below), and test with `nr build` + `nr snapshot`. Animate with the primitives instead of a raw `fromTo`:

| Call | What it does |
|---|---|
| `js.arrive(sel, t, to=..., from_=..., source=(dx, dy), anticipate=sel2)` | the entrance in the scene's family: the source winds up, the object overshoots and settles, its texts trail it |
| `js.leave(sel, t, family)` | the mirror exit, shorter than the entrance |
| `js.move(sel, t, vars, d, ease)` | a move of something on screen, with a small wind-up the other way |
| `js.emphasize(sel, t, k)` | an accent on something on screen |
| `js.reveal(sel, t, mask='left')` | a clip-path wipe (left, right, up, down, circle) instead of a fade |
| `js.cascade(sel, t, lag=3)` | the children trail the parent by `lag` frames |
| `js.hold(t, d)` | a deliberate still |
| `js.idle(sel, t, end, act='sweep', drift={...})` | the living idle (`sweep`, `tremble`, `blink` with `motion.caret(id)`, `breathe`) |
| `js.f(sel, a, b, t, d, ease='settle')` / `js.to(sel, b, t, d, ease)` | a plain tween, with an ease token |

Use only palette colors (the reference ones in the code are swapped for the channel's). No `Math.random`, `Date.now` or timers: everything is a function of timeline time.

## Sound

Sound follows what moves, not the scene kind alone (`newsreel/sound.py`, settings in [docs/configuration.md](../../../../docs/configuration.md) §Sound):

- a mark something animates plays its scene's effect, panned where the object sits; a motion primitive or camera move that calls `sound.motion(primitive, at, x=..., size=..., direction=...)` takes that mark's place (`arrive` pops by size, `whip` whooshes its way, a hard cut, `hold` and `leave` are silent);
- a scene change plays its transition (`transition: "cut"` on a scene plays nothing); a story change sweeps with the wipe, gets a sting and lifts the music on a bar line;
- a scene with `reveal: true` (or a `reveal` beat in `video/edit-plan.json`) gets a riser into its first mark, the music ducked to near silence before it, an impact on the word and a tail. The build fails when one of these is missing, or when one effect waveform plays more than `brand.sfx_max_repeat` times.

`video/project/sound-log.json` lists every sound with `at`, `sound`, `kind` (`sfx`, `music`, `duck`) and `cause`; effects add `family`, `variant`, `waveform` (same id = identical samples), `scene`, `pan`, `gain`. `nr mix-check <unit>` confirms the mix keeps every word of the voice.
