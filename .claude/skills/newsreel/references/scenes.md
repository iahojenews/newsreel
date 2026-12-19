# Scenes

No text slides: each shot shows an object that does what the sentence says, and each action lands on the spoken word. The edit is a shot list, not one widget per turn: each story has a subject (its hero) and the shots are views of it ([§The shot list](#the-shot-list)). The engine (`newsreel/scenes.py`) builds the 16:9 episode (object on the right, headline on the left) and the 9:16 Short (object in the center, big captions at the bottom) from the same script format.

## Format

```json
{"id": "t07", "text": "The free plan went from one hundred to twenty messages.", "story_ids": ["s-news"], "source_ids": ["s1"],
 "scenes": [{"type": "strike", "title": "Free got *smaller*", "at": "plan", "on": ["hundred", "twenty"],
             "before": {"value": "100", "label": "messages before"}, "after": {"value": "20", "label": "messages now"}}]}
```
- `at`: word where the scene enters (default: start of the turn). `on`: words, in order, that trigger each action. `beats`: up to 2 words with a camera accent.
- **Direct, do not pick a widget.** For each sentence decide what we see and how close: give a scene `size` (`wide`, `medium`, `close`, `insert`, `full-type`, `evidence`, `media`) and, when the sentence is about the story's subject, show the subject itself with `{"type": "hero", "size": "close"}` (its name, mark, number and official media come from the story; add `items` for labels that point at it). Two or three scenes in one turn, each with its `at`, are two or three shots. A scene you gave a `size` is kept as one shot; the rest are directed by `make.direct()`.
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
| the story's subject itself: the product, the device, the company mark, the repository, the key number | `hero` (`size`; fields from the story's subject) |
| a series over time, a curve that grows, a peak | `plot` (full-frame diagram) |
| parts and links, who talks to whom, what fails | `graph` (full-frame diagram) |
| a share of a whole ("37 of 100") | `cells` (full-frame diagram) |
| a process with a token going through, a step that fails | `pipeline` (full-frame diagram) |
| a quantity next to known ones, orders of magnitude | `scale` (full-frame diagram) |
| a ranking, rows to compare | `table` (full-frame diagram) |
| the punchline in two or three words, nothing else | `stamp` (full-type shot) |
| one number alone, with its unit and source | `figure` (full-type shot) |

Unrelated metaphors (`weigh`, `stairs`, `funnel`, `puzzle`, `orbit`, `podium`, `conveyor`, `gears`, `route`, `target`, `trophy`, `thermometer`, `battery`, `sliders`) only when the sentence itself compares or speaks in an image (the locale's `director.comparison_cues`: "like", "than", "versus"...); otherwise the director shows the subject with the scene's labels instead.

## Diagrams that build across shots, type and number shots

`newsreel/scenes_diagram.py` (fields and state at its top). A diagram fills the frame on a plain set (`#plate`): thin lines, two accents, a small label at the top (the scene's `title`), no card and no disc. Its lines draw themselves (GSAP DrawSVGPlugin), a curve whose axis rescales morphs (MorphSVGPlugin), a token travels along the rail (MotionPathPlugin), and type arrives word by word or letter by letter (SplitText). The plugins come with the pinned gsap 3.15 and are copied into the project and registered once by the build; a frame rendered twice is the same frame (`tests/test_diagrams.py`, with `NEWSREEL_RENDER_TESTS=1`). In the Short the plate takes the frame between the label and the captions.

**Steps instead of scenes.** Declare a diagram once, with an `id` and its `steps`; later turns advance it with the same `type` and `id` and a `step` number, so the same diagram carries 20–40 seconds:

```json
{"type": "plot", "id": "growth", "title": "Stars by year", "unit": "stars",
 "series": [{"label": "Stars", "points": [["2022", "120"], ["2023", "480"], ["2024", "1,300"]]},
            {"label": "Forks", "points": [["2022", "40"], ["2023", "900"], ["2024", "2,600"]]}],
 "steps": [{"series": [0]}, {"mark": [[0, 2]]}, {"series": [0, 1]}], "on": ["grew"]}
{"type": "plot", "id": "growth", "step": 2, "title": "The peak", "on": ["peak"]}
{"type": "plot", "id": "growth", "step": 3, "title": "Forks passed them", "on": ["Forks"]}
```
- A step sets keys of the diagram's state (`plot`: `series`, `mark`, `range`; `graph`: `nodes`, `edges`, `lit`, `cut`; `cells`: `fill`; `pipeline`: `upto`, `token`, `lit`, `fail`; `scale`: `upto`; `table`: `rows`, `sort`, `asc`, `highlight`); what it does not name stays. Without `steps` a diagram gets three.
- A step that comes right after its diagram continues it: no exit, no entrance, the transition is `step`; only what the step changes moves, one change per word of `on` (more changes share the last word). A plot pushes the camera to the point it marks, a pipeline to the stage that fails, a table to the row it highlights.
- A diagram in a single turn (no `step`, an `id` no other turn uses) plays its steps there, one section per step, the `on` words shared out in order.
- Two steps of one diagram in a row are not "two equal types in a row".

**Real data only.** Every number a diagram, a `stamp` or a `figure` shows (values, x labels, counts, cells) must be in the dossier entry of its story (`script/dossier.json`: its answers and its `data` series) or in what the narration of that story says; the build stops on any other ("Numbers outside the dossier"). A plot shows no axis ticks, only the values of its data. A diagram with no numbers in the dossier is a qualitative one (`graph`, `pipeline`) and shows no values.

**Type and number shots.** `stamp` shows two or three words full frame, each arriving on its spoken word (`split: "chars"`: letter by letter); `figure` shows one number alone, counting up (`mode: "count"`) or locking in digit by digit (`mode: "lock"`), its `unit` under it and its `source`. They are the `full-type` size of the shot list.

**The planner.** `make.auto_scenes` (with the dossier) gives a story whose dossier has a numeric series (`data`), several numbers in one answer, a share of a whole or a process told in steps a diagram (`plot`, `table` or `scale`, `cells`, `pipeline`) on the turns that talk about it, one step each (`scenes_diagram.place`), and every story a `stamp` (its closing words) and, when it says a number, a `figure` (`scenes_diagram.type_shots`).

**The minimal look.** The built-in style `minimal` (`nr` style picker, `styles.py`) sets `brand.look: "minimal"`: a near-black field, hairline outlines instead of cards, two accents, the headline as a small label at the top, no glow, stars or disc. It suits faceless explainers and makes the diagrams the subject.

## The cold open (the first seconds)

The picture proves the title's promise from frame 0, the same way the script does ([script.md](script.md) §Episode structure). `nr validate` checks it (`checks.hook`, code `hook`):
- **The first scene is content, never `brand`.** Turn 0 gets the scene of the edition's strongest fact (the number, the before and after, the official photo or the product), picked like any other turn. Its on-screen text shares at least one keyword (a number or a word of 4 letters or more) with the title.
- **It moves from frame 0.** The build opens the first scene at `scenes.SETTLE` (1.22×) and settles it to its size in 0.9 s, under a short riser; the first motion must come within 0.3 s (`first_motion` in `video/scene-report.json`). No fade from black, no logo card.
- **The logo card comes back as a sting** of 1.2–1.8 s (`"sting": true`) at the identification turn: the turn marked `"part": "identification"`, else the first turn that says the channel's or the narrator's name. Never before the first content scene, never in the first 30 s (`checks.HOOK_SECONDS`); if the voice brings it earlier, `pace` drops it. Channel identity in the opening is the small persistent logo in the corner.
- **The teaser strip** opens the loop turn (`"part": "loop"`, else the first turn between 10 and 40 s that asks a question or says one of the locale's `hook.loop_cues`): 2–3 shots of the objects of the stories to come (the official photo, else the number or the name), 0.6–0.9 s each, hard cuts. The turn's own scene follows.
- In a Short, the first frame has a headline and an object (a card, a value or a photo).

## The shot list

`make.direct()` (`nr direct <unit>`; `make.finish` and `nr produce` run it after the pacing and before the build) writes `video/shots.json` from the script, the stories and the measured voice ([file-formats.md](file-formats.md) §shots.json). The build follows it; a script without one builds as before, one scene per turn.

- **The subject.** Each story gets one subject, chosen once from the story and kept across its shots (`director.subject`): its official media when it has them (the product UI, the device), else the repository for a repository story, else the name said most (a brand's own logo when the icon set has it), and its key number (the number said most). It is drawn by the `hero` kind, the same card, mark and colours in every shot (`data-subject` carries it for transitions).
- **Shots per turn.** A turn longer than a shot gets 2 or 3 (about 2.2 s in the first 15 s, 3.2 s after): the subject leads in (wide the first time in a story, then close, full type or an inset), the turn's own scene shows what the sentence says, and the subject comes back after the last action (or the scene is cut closer). Never at frame 0 (the cold open stays the strongest fact), never a lead-in right after the subject, never over the story's own media; every shot starts on a spoken word and every action stays inside its scene's shot.
- **Sizes.** A kind draws itself at the medium size; `wide`, `close` and `insert` frame it (`director.FRAMING`), and a reframe (`"reframe": true`) cuts the scene on screen to another size on its word. An `insert` is a small card over the previous shot, which stays dimmed behind it. `full-type` is the subject's name or number as giant type; `evidence` and `media` are real material (a terminal, a quote, an official photo).
- **Measured.** The scene report's `timeline` (read by `nr check-edit` and the retention report) gets each shot's `size`, `mode`, `beat`, `story`, `subject` and `shot`, and a reframe is a shot of its own (transition `reframe`, no new words to read). A shot is never cut shorter than its words need (0.26 s a word). The reference reel builds its Short with the shot list.
- **Editing.** `video/shots.json` is meant to be read and edited: change a size, a kind, a word. An edited list is kept while the script's words stay the same (`nr direct` plans it again only when it was not edited; delete it to start over); a script changed after the list fails the build with "run newsreel direct again".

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
- At most 3.6 s without any action (outside `brand` scenes): add a scene or words in `on`. A stretch up to twice that (a pause) gets a camera accent in its middle (`scenes.fill_gaps`); a longer one still fails.
- **Variety is of shots, not of widgets** (`director.variety`, with a shot list): the shot size changes at least every 2 shots (three in a row at one size fail); no more than 2 shots in a row share a composition (the same kind standing the same way); each story with 3 shots or more shows at least 3 visual modes among object, type (full type, the brand card), media or evidence, chart (a number scene) and hero (the subject). Changing the object every turn is not variety; the planner meets these rules itself and a hand-edited list that breaks one fails the build.
- A script without a shot list (an older edition) keeps the old rule: at least `video.min_scene_types_episode` / `..._short` different kinds, and in the episode no two equal kinds in a row (`make.auto_scenes` with `need` and `make.vary` still meet it); two steps of one diagram in a row are not two equal kinds, and do not count as three shots of one composition.
- **Coherence** (`director.coherence`, run by `nr direct` and `nr validate`, code `shots`): in each story at least half of the shots show its subject (the hero, its official media, or on-screen text that names it), and a card's icon matches its label (a brand's logo only on a card that names the brand; a subject icon only on a card about that subject).
- A diagram, `stamp` or `figure` that shows a number neither the dossier of its story nor its narration holds fails ("Numbers outside the dossier").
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
