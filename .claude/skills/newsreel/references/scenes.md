# Scenes

No text slides: each shot shows an object that does what the sentence says, and each action lands on the spoken word. The edit is a shot list, not one widget per turn: each story has a subject (its hero) and the shots are views of it ([§The shot list](#the-shot-list)). The engine (`newsreel/scenes.py`) builds the 16:9 episode (object on the right, headline on the left) and the 9:16 Short (laid out for the feed: see §The Short in the feed) from the same script format.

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
- Title markup: `*part*` gets the gradient highlight; `**part**` gets the stamp treatment (2–3 huge words that hit on their spoken word); numbers and names (`make.entities`) are emphasized on their own. A title is a 3–6 word phrase: more than 6 words prints a warning, more than 9 fails the build and `nr validate` (code `title_words`). A title too wide for its box may shrink to 75% of its size; past that the build fails ("Scene title too long"): use fewer words, never smaller type.
- `title_style` (optional): how the title behaves, see §Kinetic titles.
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
| the key fact, as the official page says it | `evidence` (planned by the build's research, see §Evidence shots) |
| a direct quote of a named person or organization | `quote` (the dossier's real quote and speaker, with the speaker's official photo when it has one) |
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
| a product or chip as the hero, the places it runs | `spin` (3D) |
| a few real numbers compared with depth | `columns` (3D) |
| many things coming together into one | `swarm` (3D) |

Unrelated metaphors (`weigh`, `stairs`, `funnel`, `puzzle`, `orbit`, `podium`, `conveyor`, `gears`, `route`, `target`, `trophy`, `thermometer`, `battery`, `sliders`) only when the sentence itself compares or speaks in an image (the locale's `director.comparison_cues`: "like", "than", "versus"...); otherwise the director shows the subject with the scene's labels instead.

## 3D scenes

`spin`, `columns` and `swarm` are drawn with [three.js](https://threejs.org) (MIT License; credits in the README and in About). Fields are at the top of `newsreel/scenes3d.py`:

```json
{"type": "spin", "title": "Where it *runs*", "shape": "phone", "icon": "lucide:layout-dashboard", "name": "OpenUI",
 "items": [{"icon": "simple-icons:whatsapp", "label": "WhatsApp"}, {"icon": "simple-icons:slack", "label": "Slack"}], "on": ["WhatsApp", "Slack"]}
{"type": "columns", "title": "Stars *in a day*", "items": [{"label": "OpenUI", "value": "1,300"}], "source": "GitHub Trending", "on": ["1,300"]}
{"type": "swarm", "title": "AI *builds the screen*", "icon": "lucide:layout-dashboard", "label": "chart · table · button", "on": ["builds", "chart"]}
```
- `spin` (family `from-source`): `shape` is `phone` or `chip`; it rises with a turn, and up to 4 items come out of it to their place beside it, each on its word (no items: 1 word, it lights up).
- `columns` (family `grow`): 1 to 5 real values from the sources; each column grows on its word and counts up to its value, never past it. Never a made-up comparison: like the diagrams, every value must be in the story's dossier or its narration, or the build stops. Give `source` (the publisher) and it shows under the chart.
- `swarm` (family `assemble`): particles assemble into the icon on the 1st word while the camera dives in; each further word is an accent.
- They wear the look of the edit (`look.py`): the story's accent pair lights the rim, the hot edge of a card on its word and the column in focus, and the particles take the headline's gradient; the cards are the stage's cards in the scene's material (glass, solid, paper; `spin` is glass by default); light sweeps over them on arrival and on each accent, and the shadow lengthens with height. `columns` is drawn like a diagram: hairlines that draw themselves, one accent column, the others quiet, small body-font labels, and no studio disc under it.
- They use the motion language inside the canvas: the same CustomEase curves and durations as `motion.py`, read from GSAP at render time, and their action sounds play on the words (`js.cue`).
- They frame their own shot size: `wide`, `medium`, `close` and each reframe move the 3D camera instead of scaling the canvas (`director.frame` leaves them alone); `insert` stays the stage's small card.
- Labels on the 3D canvas are short (16 to 24 characters); a longer one fails the build.
- The drawing is a pure function of timeline time (HyperFrames `hf-seek`), with no clock, timer or `Math.random`: frames render out of order and in parallel. One WebGL renderer serves every 3D scene. Render uses the GPU when there is one and falls back to software WebGL, slower but identical.

## Kinetic titles

The title acts with the voice instead of sitting still beside the object (`newsreel/kinetic.py`). Each scene gets one of these, chosen by the build or set with `title_style`:

| `title_style` | What it does |
|---|---|
| `half` | the fixed title beside the object (the classic headline). In the episode **at most once per story**, on its first scene; a second one in the same story becomes a `lower-third`. In a Short, the first scene's title above the object (the feed preview) |
| `lower-third` | small, with a bar, on the side away from the object (episode) or small above it (Short): anchors the topic while the object has the frame. Full-frame photos and clips always use it |
| `stamp` | 2–3 huge words (the `**part**`, else the highlighted part) that hit on their spoken word with an impact sound (`sound.motion`), then get out of the way: the title stays as a lower third. A `**part**` in the title picks it |
| `build` | the words arrive on the words being spoken (`audio/captions-aligned.json`); a word said more than 1.5 s after the scene starts lands in sequence. In the episode the phrase then steps down to the lower third |
| `label` | a tag attached to the object, inside its scene, so it moves with it (never on full-frame media) |

After the story's first scene the build alternates `build`, `label` and `lower-third` (never the same twice in a row). The first scene's title is whole at frame 0, whatever its style. `video/scene-report.json` lists the style of each scene (`titles`) and the text on screen in the first seconds (`screen_text`, read by the mute test in [shorts.md](shorts.md)).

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

**The planner.** `make.auto_scenes` (with the dossier) gives a story whose dossier has a numeric series (`data`), several numbers in one answer, a share of a whole or a process told in steps a diagram (`plot`, `table` or `scale`, `cells`, `pipeline`) on the turns that talk about it, one step each (`scenes_diagram.place`), and every story a `stamp` (2–3 words of a late turn that carry it: a number, a name, a verb of change or a negation first, inside one clause) and, when it says a number, a `figure` (`scenes_diagram.type_shots`).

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

## Evidence shots (the receipts)

The signature move of a news explainer: the real page on screen, the camera scrolls to the paragraph and pushes in, and a highlighter draws over the sentence as the narrator says it (`evidence`, `newsreel/scenes_evidence.py`). It proves the claim and it is motion with meaning, so use it for the fact the story stands on, not for colour.

- **Planned, not drawn.** After the official photos, `evidence.plan` (in `nr make`'s script step) takes each story's official page (a source that is the company's own page, or the official page the outlet pointed to: the photo's page), finds the passage that states what one of the story's turns says (at least 3 shared words, numbers count twice, at most 20 words: a passage, not the article) and captures it with the renderer's own headless Chrome. The story keeps it as `evidence` and `make.auto_scenes` puts it on that turn: at most `video.evidence_per_story` (default 1; 0 turns it off), never on the cold open, the sign-off, a sting or the teaser, never next to another evidence shot. A repository story shows its real GitHub page (the README heading) on the turn after the terminal that shows its address.
- **Exact highlight.** The quote is found by text in the captured page's DOM and each word's boxes are measured there (`boxes`), so the strokes cover exactly the quoted words; the highlight starts on the first word of `on` and has covered the quote by the second. A quote that is not on the page gives no shot (never a stand-in) and one plain line in the log says why, as does a page that is not official, is disallowed by `robots.txt`, answers an error, asks for a login or sits behind a paywall.
- **Material.** `paper` (a news page) or `browser` (a product or repository page: the address bar shows the site). In the episode the page takes the whole frame, like a photo. "Source: <publisher>" stays under it for the whole shot.
- **Privacy.** E-mail addresses and the names in `video.evidence_blur` (private people) are blurred in the still; a quote that holds any of them is never highlighted (no shot). Faces on the page go through the visual pack like an official photo's bystanders.
- **The edit check.** `evidence` is an evidence kind (it may show more than `max_words`), and its timeline entry carries `beat: interrupt` for the rhythm plan and the retention report.
- **The director** builds one from any source with `evidence.evidence_scene(url, folder, name, story, quote=...)` (or `selectors=` for a page element), which returns the scene or the reason there is none; it still needs `title`, `at` and two `on` words.

Charts and quotes from the dossier: when `script/dossier.json` has `facts` (written by the research), `linechart`, `bars` and `towers` show only the story's verified numbers, each with its label and "Source: <publisher>" under the chart, on the turn that states one of them; without numbers there, no numeric chart is built (a turn's words never become chart values). A `quote` card takes the dossier's real quote and who said it.

## Rules the build checks

- The scene after a `brand` sting or a `teaser` enters when they end (1.2–1.8 s; 0.6–0.9 s a shot), earlier than its `at` word if needed (`scenes.holds`).
- The longest stretch without a visual change depends on the section of the edit plan (`video.rhythm`): 3 s in the hook, 3.6 s in the setup, 6 s in the body (8 s on a photo, clip or chart that moves by itself); a declared `hold` is exempt; `brand` scenes are exempt. A stretch over the limit gets camera accents across it (`scenes.fill_gaps`; a lens punch of the camera, `camera.accent`, when the lens is free, else the scene's accent: `rhythm.camera_fill`); one still over it fails: add a scene or words in `on`. Without `video/edit-plan.json` the same per-section limits apply (no beats).
- **Variety is of shots, not of widgets** (`director.variety`, with a shot list): the shot size changes at least every 2 shots (three in a row at one size fail); no more than 2 shots in a row share a composition (the same kind standing the same way); each story with 3 shots or more shows at least 3 visual modes among object, type (full type, the brand card), media or evidence, chart (a number scene) and hero (the subject). Changing the object every turn is not variety; the planner meets these rules itself and a hand-edited list that breaks one fails the build.
- A script without a shot list (an older edition) keeps the old rule: at least `video.min_scene_types_episode` / `..._short` different kinds, and in the episode no two equal kinds in a row (`make.auto_scenes` with `need` and `make.vary` still meet it: a repeated type is swapped for one not used yet until that minimum shows, making the cards from the turn's own short words when its labels are too long for the narrow types; a Short written by an earlier run gets the same pass before its build); two steps of one diagram in a row are not two equal kinds, and do not count as three shots of one composition.
- **Coherence** (`director.coherence`, run by `nr direct` and `nr validate`, code `shots`): in each story at least half of the shots show its subject (the hero, its official media, or on-screen text that names it), and a card's icon matches its label (a brand's logo only on a card that names the brand; a subject icon only on a card about that subject).
- A diagram, `stamp` or `figure` that shows a number neither the dossier of its story nor its narration holds fails ("Numbers outside the dossier").
- Text that does not fit fails: shorten it (values up to ~12 letters in `price` and `counter`).
- Dates, versions and ranges ("60 to 90 days") go in `terminal`: `counter` and `price` animate numbers and would show intermediate values.

## Pacing arc (the edit plan)

The edit has an arc, not a flat rhythm (`newsreel/rhythm.py`). `nr edit-plan <unit>` (run by `produce` after the captions and before the build) writes `video/edit-plan.json` from the script and the measured voice; the build follows it. A person may edit it: an edited plan is kept while the script's words stay the same.

- **Sections** with a density target (one visual change every N s; `video.rhythm`): `hook` 0–15 s every 1.5–2.5 s, `setup` to 60 s every 2.5–4 s, then `story n`, `payoff` and `close` at body density, every 3–6 s. A reference profile (`nr reference-profile --apply`) replaces a section's range with the references' `shot_seconds`.
- **Beats**: `burst` (4–6 punch-in cuts under 1 s each, on the frame, at the start of each story and at the two-thirds moment), `hold` (1 s of stillness before a reveal; the `reveal` beat after it gets the riser, the ducked music and the impact), `interrupt` (the spoken key word in full-frame type, inverted colours, for 1 s: one between 25 and 40 s, then before 120 s pass without one), `rehook` (1.2 s card with the locale's "Coming up" and the next story's headline, on the re-hook sentence), `progress` (the story index, `2 / 3`, at a story's start).
- **Actions on meaning**: `pace()` and the automatic scenes put the object's actions on the number, the name, the verb of change or the negation (`rhythm.rank`; the locale's `rhythm.change_verbs` and `rhythm.negations`), one per interval of the section; a stretch with only filler words is left to the camera. Every sixth word is the last resort only. `video/scene-report.json` → `rhythm.meaning` gives the share of actions on such words (the automatic scenes of the demo edition: 79%; a stamp's or a figure's words arrive as they are said and are left out). In a turn that ends on a stamp or a figure, `pace()` re-picks the scene before it, on the words said before the type shot starts.
- With a shot list (`video/shots.json`), the plan lists each shot's section and the beats inside it, and the bursts start on a story's first shot. The retention prior (`video.learn_from_retention`) is read for the beats: in `apply` mode a beat type the channel's retention table caps loses its optional uses; its suggestions are listed under `retention`.

`nr check-rhythm <unit>` (in `produce`, after the build and before the render) compares the plan with the visual changes the build made (`video/scene-report.json` → `rhythm.events`; changes closer than 0.45 s count as one; bursts and cards are contrast, not density) and fails when:

| Fails when | Default |
|---|---|
| a section's interval between changes misses its range by more than `tolerance` | 30% (sections under 4 s, or under twice the low end, are not measured) |
| no `interrupt` was built in `interrupt_window` (edits of at least 30 s) | 25–40 s |
| more than `reset_seconds` pass without an `interrupt` or a `rehook` | 120 s |
| every gap between changes falls inside `monotony_band` | 1 s |

It prints a text timeline of the edit (one character a second: `.` nothing, `:` one change, `|` more, a beat's letter where it starts) and writes `video/rhythm-report.json`, with `arc.ratio` (changes per second in the hook over the body; the demo's automatic scenes: 3.0). `video.rhythm.check`: `auto` (default) follows who approves (`checks.gate`): when the channel publishes without a person (`schedule.approve_before_publishing: false`) a problem is listed and the edition goes on; otherwise it stops and waits for a person, who fixes the edition or accepts it for this edition ("Accept and go on" in the app, or `nr make --resume <episode.json> --accept-checks`, which records `review.accepted_checks`; the edition's Shorts inherit it); `fail` always stops `produce`, `warn` lists the problems, `off` skips the check.

## Inspection

The manifest does not prove the pixels, so the pixels are measured: `nr check-edit <unit>` runs on the rendered MP4 (and `nr validate --release` runs it). It writes `video/edit-report.json` and `video/edit-report.html`, a one-page timeline with a thumbnail per shot, the motion curve, the cuts, the sounds and each problem at its timecode. `--report` only measures (it never fails). Everything is local, with FFmpeg and numpy:

| # | Measures | Fails when (defaults; `video.check`, then `video.check.episode` / `.short`) |
|---|---|---|
| 1 | Motion energy: frame difference per 0.5 s window | a run of windows under `still_energy` longer than `max_still_seconds` (3 s; 2 s in a Short), outside a declared hold: a mark whose animation is invisible counts here, not in the mark-based gap rule |
| 2 | Time to first motion, motion in the first 3 s | the first move after `first_motion_seconds` (0.3 s), or the opening's mean energy under `opening_energy` |
| 3 | Composition: where the visual mass of a frame sits (a coarse grid of how far each pixel stands out from the background), one frame per shot | more than `same_composition_share` (40%) of the shots share one composition, or `same_composition_run` (3) in a row do |
| 4 | Shot lengths per section (chapters) | the median outside `shot_median_seconds`, or monotony: (p90 − p10) / median under `monotony_band` |
| 5 | Scene kind, transition and entrance of each shot (the scene report's `timeline`) | one of them above `kind_cap` / `transition_cap` (40%) / `entrance_cap`, or one transition kind `transition_run` (3) times in a row |
| 6 | Words on screen per shot | N words on screen for less than N × `seconds_per_word` (0.25 s), or more than `max_words` (12) outside an evidence kind (`evidence_kinds`: evidence, quote, photo, browser, code...) |
| 7 | Text found in the pixels (no OCR): letter height on a 6-inch phone, contrast over the pixels around it | letters under `min_text_mm` (0.8 mm), contrast under `min_contrast` (3:1) |
| 8 | Safe areas (Shorts): text under the platforms' title, buttons or status bar (`safe_areas`, fractions of the frame: the union of `master.SAFE_AREAS`); how much of the safe height the content spans; a loop ending's last frame against frame 0 | a line of text inside one; content spanning under `min_content_height` (80%) of the safe height in a typical frame; a last frame more than `loop_tolerance` (3%) from frame 0 |
| 9 | Audio: loudness, true peak, voice over music and effects per section, effect repetition (`video/project/sound-log.json`), silence | off −14 LUFS ± 1, true peak over −1 dBTP, voice less than 9 dB over the rest, the same effect 4 times in a row or over half of all effects, silence over 1.5 s that is not a declared hold |
| 10 | Hook | a `brand` scene in the first `hook_seconds` (5 s, the logo-first opening), the first on-screen text sharing no word with the title, a Short whose first frame has no text |
| 11 | Banding: coarse staircases in dark gradients, on the sampled frames | more than `banding_share` of the dark area |
| 12 | Flat frame: share of a sampled frame in 16 px blocks whose pixels barely vary (standard deviation under 0.8 levels), dead untextured colour | more than `flat_share` (40%) of the frame |
| 13 | The look's contrast (the scene report's `look.contrast`): text on each background set and card material the style uses, with the channel's colours | under WCAG AA (4.5:1 for text, 3:1 for the story's highlight colour); reported as `legibility` |

Motion energy ignores changes of at most 2 levels per pixel between frames (`check_edit.NOISE_LEVELS`): film grain, dither and encoder noise are not motion.

A declared hold (a still the edit wants) is a shot with `"hold": true` in the scene report's timeline (a Short's end card is one; its loop tail is a shot with entrance `loop`) or an entry of the unit's `holds` (`[{"start": 12.0, "end": 14.0}]`). `video.check.release`: `auto` (default) follows who approves (`checks.gate`): when the channel publishes without a person (`schedule.approve_before_publishing: false`) a problem is listed and the edition goes on; otherwise it stops and waits for a person, who fixes the edition or accepts it for this edition ("Accept and go on" in the app, or `nr make --resume <episode.json> --accept-checks`, which records `review.accepted_checks`; the edition's Shorts inherit it); `block` always fails the release on any problem; `warn` lists the problems under `warnings` without failing; `off` skips it. Thresholds are never loosened to pass: fix the edit. They tighten as the engine improves.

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

## Stage and camera

The scenes of a unit are not cards swapped in a fixed box: they stand on one stage, larger than the frame, and one camera films it (`newsreel/camera.py`). Each scene has a slot on the stage; the camera is `#cam` (the frame: `FRAMES` and `layouts()` are framing presets, where the subject sits once the camera lands), `#lens` (shot sizes inside a scene) and `#world` (the dolly that frames one slot).

- **Moves between scenes of a story.** The move is the transition, and the previous object stays in view while it happens (dimmed, out of focus at full quality, gone 0.45 s after the camera lands): `pan` (to the slot beside it; a Short's stage is vertical, so it pans down and up), `push` (dolly in to a detail standing inside the previous object), `pull` (reveal context: the previous object becomes a corner of the next), `whip` (0.3–0.4 s, a smear at the cut point), `orbit` (a small arc: the world turns on Y while it travels), `rack` (focus shifts from the previous layer to the next). Each has a duration range and the `travel` ease (`camera.TIMING`); scenes too close for a slow move get a quick one (whip, rack).
- **The choice.** A scene may name its move (`"camera": "orbit"`, or `"camera": "cut"`). With a shot list (`video/shots.json`), `camera: push-in` or `size: close` asks for a push, `size: wide` for a pull, an official media shot for a rack. Otherwise the camera takes the moves in turn. Two scene changes in a row never use the same move, and pushes and pulls do not nest more than two deep. A story change (the chapter card), the brand sting, the teaser, an inset (`size: insert`) and every change the transition plan gives another kind (match, morph, wipe-by-object, a burst's hard cut: §Transitions) cut: the world does not move.
- **Targets.** A scene with 2 or more `on` marks gets a push of the lens to the element that acts on one of them (the last one that leaves room), and a pull back after it when the scene goes on. A scene kind declares its targets with `data-shot="<mark index>"` on its key elements (`box(..., shot=k)`: the price tags, the switch rows, the counter's second value); without one, the target is the box the timeline animates on that word, and without that, the whole object.
- **Depth.** The background (`#far`: glows and stars) moves with the camera at 6% of its travel and the near layer (`#near`: a few soft out-of-focus motes) at 32%, scaled by the zoom: parallax from the camera's position, not a linear drift over the whole video.
- **The loop.** A Short that loops (`ending: loop`) brings the camera home after the last word (`camera.home`): the world, the lens and the depth layers travel back to the opening's slot, where the copy of the first scene stands, and land before the last frame, so the last frame matches frame 0 (the edit check's `loop` code).
- **Settings.** `video.camera` (default `true`; `false` keeps the card swap: every scene change a cut, the background drifting) and `video.camera_quality` (`full`, default: the previous object blurs; `lite`: it only dims, no `filter: blur`, for slow machines). Blur is only ever applied to one scene's layer at frame size or smaller (a pushed-past object only dims), which caps the blurred area. On the reference reel (`scripts/reference_reel.py`, 10 fps draft, one worker) two back-to-back renders took 48.6 and 45.2 s before the camera and 46.9 and 58.1 s with it at `full` (about +12%, within the 25% budget; the 34 linear star tweens are gone). Measure your own machine with the reel when in doubt, and set `lite` if the render grows by more than a quarter.
- **The report.** `video/scene-report.json` has `camera`: the moves with their times, the pushes and their targets, `move_share` (scene changes inside a story that are camera moves, at least 60%; matches, insets and hard cuts are left out) and `problems` (the camera rules above, when one fails). Each scene's `transition` is its move, which the edit check reads (`variety.transition`) and the sound plays (`sound.TRANSITION`: whooshes for pan, pull, orbit and whip, silence for a rack).
- Everything is a function of timeline time: `nr snapshot <unit> --at <s>` shows any frame. Other code can use the camera: `camera.move(js, rig, kind, t, from_slot, to_slot, prev_sel, next_sel)` (transitions) and `camera.accent(js, js.rig, t)` (a lens punch on a word when no push holds the lens; returns False otherwise).

## Transitions

A scene change says something (`newsreel/transitions.py`; `scenes.plan_transitions` plans the whole edition before the beat snap). Kinds:

| Kind | What the viewer sees | Sound |
|---|---|---|
| `cut` | a hard cut, no animation; hard cuts come in bursts where the shots are short (≤ 2.2 s), on the music's beat when there is one | none |
| `move` | the camera travels from one scene to the next: with `video.camera` on, the camera picks pan, push, pull, whip, orbit or rack and the scene's `transition` becomes that move (§Stage and camera); with it off, both scenes pan (`js.move`) | the move's own (whooshes; a rack is silent) |
| `match` | a shared element (the same number, icon, official media or subject) stays on screen and travels into its place in the next scene | shimmer |
| `morph` | the outgoing scene closes into a rounded shape the next one opens from | paper |
| `wipe-by-object` | the outgoing object flies at the camera and its motion uncovers the next scene from the side it left | fast whoosh |
| `chapter` | every story change, episode and Short: a 1.06 s full-frame card with "2 of 3" and the story's 2–4 word label (its `label`, else the first words of its `title`) in the story's accent colour (`--story` on the page) | sub drop, plus the music's sting |
| `inset` | a shot list's `insert` shot over the one before it | small pop |

Rules (the build writes them to `video/scene-report.json` under `transitions`, with each change's kind, direction and shared element; `nr check-edit` measures them again with `transition_cap` 40% and `transition_run` 3):
- two adjacent scenes that share a tagged element get `match`: `scenes.ico` tags icons (`data-el="icon:lucide:phone"`), `transitions.tag_html` tags numbers (`number:1306`, the same value across separators and words like "thousand") and official media (`media:photo.jpg`), and a hero card's `data-subject` counts as `subject:<id>`. A single digit and the neutral icons (sparkles, star, check...) are not shared facts;
- no kind three times in a row and none on more than 40% of the edition's transitions (a story change is always a chapter). With the camera on, `move` is exempt (its six moves never repeat back to back and each is capped on its own) and counts a third in the rotation, so most free changes are camera moves and the rest morph or wipe-by-object; a scene whose `camera` names a move (or the shot list's `push-in`) gets one;
- the next scene enters moving the way the outgoing one leaves (`_dir`: where the layout moves, else the way a slide exits, else the direction before);
- a scene may ask for a kind with `"transition": "match"` (or another); the rules above still win. `sound-log.json` has one `kind: "transition"` entry per scene change naming its kind.

## The look: sets, story colour, materials, light and texture

The frame is drawn like a set that was shot, not a slide (`newsreel/look.py`):

- **Background sets** (`grid-floor`, `soft-studio`, `data-field`, `paper`, `night-city`, `plain`), each three depth layers that drift slowly and follow the camera by their depth (parallax: when the episode's object changes side, the far layer barely moves, the near one more). Each story gets one set: the style's list in order, two stories in a row never on the same set, and a story whose scenes are mostly of one topic (data, documents, technology, the world) takes that topic's set when the style has it (`paper` always for documents). A story in the edition's `stories` may set `"backdrop": "<set>"`, and a scene may set `"backdrop"` too (`plain` for a full-frame type scene). The glowing disc under the object is a prop of `soft-studio` only.
- **Story colour**: each story gets an accent pair derived from the channel palette, stable for that story (its place in the edition's `stories`, so its Short has the same colour). The first story keeps the brand's primary and accent; the next ones turn the hue (lightness kept) and are adjusted to read on the background. Highlights in titles, the cards' rim light, the hot border and the chapter turn (which sweeps in the colours of the story it opens) use it. The nine brand colours never change.
- **Materials**: `glass`, `solid` and `paper` cards. A kind declares one (`look.KIND_MATERIAL`: documents on paper, screens on glass); the others take the style's; a scene may set `"material"`.
- **Light and depth**: a light sweeps across the cards when a scene arrives and when something is emphasized; a card's shadow is long while it comes in from height and shortens as it lands; on a camera accent (`beats`) the background goes soft (depth of field) and the scene's shadow shortens a little.
- **Texture**: a film grain (a fixed noise tile, drawn soft and large, moved to a new place five times a second from timeline time, never `Math.random`), a static dither against banding in dark gradients, and a soft vignette.
- **Styles** choose all of this: each built-in style (`styles.LOOKS`) names its sets, material and grain, so switching style changes the world and not only the colours and fonts. `video.look` overrides it (`{"sets": [...], "material": "glass", "grain": 0.05, "dither": 0.035, "vignette": 0.5}`); `video.look: false` keeps the classic backdrop (one gradient, two glows, the dots, the disc, no texture).
- **Legibility**: the build prints, and `nr check-edit` reports, any set or material whose text falls under WCAG AA with the channel's colours.

With the camera on (§Stage and camera) the whole backdrop is the camera's far layer (`#far`: parallax from the rig) and the sets' own layers only drift (out and back in a looping Short); with `video.camera: false`, `look.camera(js, t, x, y, zoom)` moves the layers by their depth when the object changes side. `look.focus(js, t)` blurs them on an accent. The minimal look (`brand.look: minimal`, §Diagrams) draws its own near-black field: no sets, no texture. In a style, the sets go under `video_look` (`brand.look` stays `standard` or `minimal`).

## Creating a new type

When a story needs an object no type shows: write a function `def name(p, s, t, e, js)` in `scenes.py` following the existing ones (the object's HTML + its animation pinned to `s['marks']`; it stands in its own slot of the stage and may share the frame with its neighbour while the camera moves, so draw it inside its box and mark the element that acts on each word with `box(..., shot=k)`), declare its entrance family with `@motion.enters('drop')` (or another), register it in `SCENES` and `SOUND` (the effect its marks play until it calls `sound.motion()`; `arrive`, `move` and `leave` already do; see Sound below), and test with `nr build` + `nr snapshot`. Animate with the primitives instead of a raw `fromTo`:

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
- a scene change plays its transition's own sound (§Transitions; a hard cut plays nothing); a story change's chapter card gets a sub drop, a sting and lifts the music on a bar line;
- a scene with `reveal: true` (or a `reveal` beat in `video/edit-plan.json`) gets a riser into its first mark, the music ducked to near silence before it, an impact on the word and a tail. The build fails when one of these is missing, or when one effect waveform plays more than `brand.sfx_max_repeat` times.

`video/project/sound-log.json` lists every sound with `at`, `sound`, `kind` (`sfx`, `music`, `duck`) and `cause`; effects add `family`, `variant`, `waveform` (same id = identical samples), `scene`, `pan`, `gain`. `nr mix-check <unit>` confirms the mix keeps every word of the voice.

## The Short in the feed

`newsreel/scenes_short.py` lays out the Short for the phone (issue #181):

- **Safe areas, one table.** `master.SAFE_AREAS` holds what YouTube Shorts, TikTok and Reels draw over a vertical video (header, bottom title and caption, the button column on the right). Their union is the edit check's `safe_areas` and the Short's layout (`scenes_short.BOX`) stays out of it: progress cue, logo and source at the top safe edge, a headline of two lines at 80 px, the object area (880x800 plus the band above it where a label title stands, left of the button column, about 60% of the safe height), the follow line and the captions (`kinetic.CAPTION_SHORT`) under it. `check_edit.draw_masks` paints the masks on a frame for a snapshot.
- **Vertical arrangements.** In a Short, kinds that stand in a row in the episode stack instead: `towers` become bars, `phones` stack in depth, `split` and `versus` stand one above the other, `timeline` runs down the left edge, `price` tags take the full width. Same objects, same actions on the same words, same entrance family.
- **Official media full-bleed.** `photo` and `clip` fill the frame, cropped around the face the visual pack found (`vision.object_position`, kept above the captions) or the centre, with a scrim under the text. A photo with a `depth` or `cutout` look keeps its staged card.
- **Loop ending.** No end card by default: the follow line (`brand.follow_line`) shows as an overlay during the last spoken sentence, and after the last word the opening shot comes back to its frame-0 state, the last frame matching frame 0 (the edit check measures it). The video ends on a strong beat of the music, whose last chord is the intro's, so the replay starts the intro on the grid. `shorts.end_card: true` (or `"ending": {"style": "end_card"}` in `short.json`) restores the 2.6 s card.
- **Progress cue.** Off by default (`shorts.progress_cue`, or `"progress_cue": {"style": "on"}` in `short.json`): a thin bar at the top safe edge that fills with the speech, or one segment per step when `progress_cue.steps` lists the turn ids that open the steps of a numbered structure ("3 steps").
- `ending.style` and `progress_cue.style` are the variables of the experiments `short-loop-vs-end-card` and `short-progress-cue` (`nr experiment-plan`); the scene report records the style the build used.
