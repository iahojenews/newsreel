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

Unrelated metaphors (`weigh`, `stairs`, `funnel`, `puzzle`, `orbit`, `podium`, `conveyor`, `gears`, `route`, `target`, `trophy`, `thermometer`, `battery`, `sliders`) only when the sentence itself compares or speaks in an image (the locale's `director.comparison_cues`: "like", "than", "versus"...); otherwise the director shows the subject with the scene's labels instead.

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
- **Editing.** `video/shots.json` is meant to be read and edited: change a size, a kind, a word. An edited list is kept while the script's words stay the same (`nr direct` plans it again only when it was not edited; delete it to start over); a script changed after the list fails the build with "run newsreel direct again".

## Rules the build checks

- The scene after a `brand` sting or a `teaser` enters when they end (1.2–1.8 s; 0.6–0.9 s a shot), earlier than its `at` word if needed (`scenes.holds`).
- At most 3.6 s without any action (outside `brand` scenes): add a scene or words in `on`. A stretch up to twice that (a pause) gets a camera accent in its middle (`scenes.fill_gaps`); a longer one still fails.
- **Variety is of shots, not of widgets** (`director.variety`, with a shot list): the shot size changes at least every 2 shots (three in a row at one size fail); no more than 2 shots in a row share a composition (the same kind standing the same way); each story with 3 shots or more shows at least 3 visual modes among object, type (full type, the brand card), media or evidence, chart (a number scene) and hero (the subject). Changing the object every turn is not variety; the planner meets these rules itself and a hand-edited list that breaks one fails the build.
- A script without a shot list (an older edition) keeps the old rule: at least `video.min_scene_types_episode` / `..._short` different kinds, and in the episode no two equal kinds in a row (`make.auto_scenes` with `need` and `make.vary` still meet it).
- **Coherence** (`director.coherence`, run by `nr direct` and `nr validate`, code `shots`): in each story at least half of the shots show its subject (the hero, its official media, or on-screen text that names it), and a card's icon matches its label (a brand's logo only on a card that names the brand; a subject icon only on a card about that subject).
- Text that does not fit fails: shorten it (values up to ~12 letters in `price` and `counter`).
- Dates, versions and ranges ("60 to 90 days") go in `terminal`: `counter` and `price` animate numbers and would show intermediate values.

## Inspection

The manifest does not prove the pixels. Before rendering, `nr snapshot <unit> --at <s>` in the middle of each scene of the first 2 minutes and at each story change; after rendering, extract frames from the MP4 (`ffmpeg -ss <s> -i video.mp4 -frames:v 1 frame.png`). Look for cut text, a missing source credit, a wrong number during the animation, an object that contradicts the sentence.

## Creating a new type

When a story needs an object no type shows: write a function `def name(p, s, t, e, js)` in `scenes.py` following the existing ones (the object's HTML + a GSAP animation pinned to `s['marks']`), register it in `SCENES` and `SOUND` (the effect its marks play until it calls `sound.motion()`; see Sound below), and test with `nr build` + `nr snapshot`. Use only palette colors (the reference ones in the code are swapped for the channel's). No `Math.random`, `Date.now` or timers: everything is a function of timeline time.

## Sound

Sound follows what moves, not the scene kind alone (`newsreel/sound.py`, settings in [docs/configuration.md](../../../../docs/configuration.md) §Sound):

- a mark something animates plays its scene's effect, panned where the object sits; a motion primitive or camera move that calls `sound.motion(primitive, at, x=..., size=..., direction=...)` takes that mark's place (`arrive` pops by size, `whip` whooshes its way, a hard cut, `hold` and `leave` are silent);
- a scene change plays its transition (`transition: "cut"` on a scene plays nothing); a story change sweeps with the wipe, gets a sting and lifts the music on a bar line;
- a scene with `reveal: true` (or a `reveal` beat in `video/edit-plan.json`) gets a riser into its first mark, the music ducked to near silence before it, an impact on the word and a tail. The build fails when one of these is missing, or when one effect waveform plays more than `brand.sfx_max_repeat` times.

`video/project/sound-log.json` lists every sound with `at`, `sound`, `kind` (`sfx`, `music`, `duck`) and `cause`; effects add `family`, `variant`, `waveform` (same id = identical samples), `scene`, `pan`, `gain`. `nr mix-check <unit>` confirms the mix keeps every word of the voice.
