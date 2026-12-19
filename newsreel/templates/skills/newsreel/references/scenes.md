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

## Rules the build checks

- The scene after a `brand` sting or a `teaser` enters when they end (1.2–1.8 s; 0.6–0.9 s a shot), earlier than its `at` word if needed (`scenes.holds`).
- At most 3.6 s without any action (outside `brand` scenes): add a scene or words in `on`. A stretch up to twice that (a pause) gets a camera accent in its middle (`scenes.fill_gaps`); a longer one still fails.
- Minimum variety of types (`video.min_scene_types_episode`, `..._short`); in the episode, two equal types in a row fail. The automatic scenes (`make.auto_scenes` with `need`) swap a repeated type for one not used yet until that minimum shows, making the cards from the turn's own short words when its labels are too long for the narrow types; a Short written by an earlier run gets the same pass before its build.
- Text that does not fit fails: shorten it (values up to ~12 letters in `price` and `counter`).
- Dates, versions and ranges ("60 to 90 days") go in `terminal`: `counter` and `price` animate numbers and would show intermediate values.

## Inspection

The manifest does not prove the pixels. Before rendering, `nr snapshot <unit> --at <s>` in the middle of each scene of the first 2 minutes and at each story change; after rendering, extract frames from the MP4 (`ffmpeg -ss <s> -i video.mp4 -frames:v 1 frame.png`). Look for cut text, a missing source credit, a wrong number during the animation, an object that contradicts the sentence.

## Motion language

Every scene moves with the same small vocabulary (`newsreel/motion.py`), not with hand-typed curves:

- **Durations**: `instant` 0.12 s, `quick` 0.24, `base` 0.4, `slow` 0.7, `travel` 1.0 (camera).
- **Eases** (registered once with GSAP's CustomEase): `enter` (long-tailed arrival), `exit` (accelerates away; cut on its fastest frame), `emphasis` (an accent's punch), `settle` (overshoot, then settle), `travel` (slow, fast, slow), `snap` (a switch), `drift` (an object at rest), plus `land` (a drop that bounces), `spring`, `stepped` (12 steps a second) and `linear`. A raw GSAP ease anywhere but `motion.py` fails `tests/test_motion.py`.
- **Entrance families**, chosen by what the object means: `from-source` (it leaves what produced it), `drop`, `slide-from-edge`, `grow`, `unfold`, `type-on`, `assemble`. Each kind declares one (`@enters(...)`); the exit of the scene mirrors it (what dropped falls away, what slid in leaves by the other edge). A kind that declares `None` gets one different from the previous scene's. No family is used by more than 30% of the kinds, and each by at least 3 (checked by the tests).
- **Overlap**: the texts of a card trail the card by 2–4 frames (`cascade`, done by `arrive`).
- **Smear**: a move faster than 80 px a frame gets a blur and a stretch along the move on its 2–3 fastest frames. `video.motion_blur: true` replaces it with HyperFrames' render-time motion blur (`data-motion-blur`), which looks truer on flat movers but costs render time.
- **Living idle**: between actions an object drifts slowly and does a small thing of its own every ~3 s (a light sweeps the card, a needle trembles, a caret blinks, a glow breathes) instead of a sine wobble.
- **Hold**: a deliberate still after a reveal (`js.hold`, at most 2 s) is not filled with camera accents; the holds and each scene's family go to `video/scene-report.json`.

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
