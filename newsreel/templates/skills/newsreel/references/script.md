# Script

The script is heard, not read. Each story is a story and each turn sounds like conversation. The episode adds its own value: explaining, comparing and saying what to do — never just reading the news (platforms do not monetize "reused" or "inauthentic" content). Write it in the delivery language (`channel.language`).

## Episode structure

| Part | What it delivers |
|---|---|
| 0–5 s | proves the title's promise with the same keywords (the strongest fact, with a number if there is one) |
| 5–15 s | what is at stake for the viewer |
| 15–30 s | the loop: what the episode will answer |
| 45–90 s | identification in one sentence: channel, narrator and the day covered (weekday and date, no time zone) — only after the first payoff |
| body | 1 or 2 deep news stories + the repository; a re-hook every 60–90 s; the best moment around 2/3 |
| middle | a short subscribe request right after the first big payoff |
| end | close the idea in 1–2 sentences, ask the question for the comments (the same as `youtube.pinned_comment`) and point to **one** related video of the channel (`youtube.end_screen.video_id`); the last turn is the `legal_notice` |

The picture follows the same parts: the first turn opens on its content scene (never the logo card), the loop turn opens on a teaser strip of the stories to come and the identification turn on a 1.2–1.8 s logo sting ([scenes.md](scenes.md) §The cold open). Mark those turns with `"part": "hook"`, `"loop"` or `"identification"` when the words alone do not show it (the identification is otherwise found by the channel's or the narrator's name; the loop by a question or the locale's `hook.loop_cues`, between 10 and 40 s). The first on-screen text shares a keyword with the title.

**Re-hooks become visual beats** (`newsreel/rhythm.py`, [scenes.md](scenes.md) §Pacing arc). Mark the re-hook sentence with `"part": "rehook"` (or say one of the locale's `rhythm.rehook_cues`: "but there is more", "still to come"...): the edit plan puts a 1–1.5 s `rehook` card on it with the next story's headline. A turn with `"emotion": "surprised"` or `"suspense"` (or a scene with `"reveal": true`) gets a 1 s `hold` of stillness before its number or name, with the music ducked. The best moment around 2/3 gets a `burst` of quick cuts, and the turn marked `"part": "payoff"` (else the last turn before the sign-off) opens the `payoff` section. Long-form `retention_beats` become `interrupt` beats at their `at_seconds`. Numbers, names, verbs of change ("dropped", "launched") and negations are where the object's actions land, so write them into the sentence that carries the fact.

No sign-off ("to recap", "to sum up", "that's it for today": the validator fails them; the list per language is in the locale). No padding: length comes from the questions answered, up to `editorial.max_duration_seconds`.

## Each story is a story

Surprising fact (with the result number) → proof → before and after → how it works, with one case told from start to finish → the 2 caveats that change the decision → what to do today. At least 40% own analysis: what changes, for whom, risk or cost, a concrete recommendation. For a tool, always say whether it is free, whether it works on a phone and whether it is available in the audience's country. Open with the everyday pain and use a metaphor before the acronym.

Final test: can someone who listened explain the news to another person, say whether it is worth using and what the first step is?

## Depth (`script/dossier.json`, checked by `nr check-depth`)

Each included news story answers 9 questions; the repository, 8. For each one, the turns that answer it and the sources:

```json
{"stories": {
  "s-news": {
    "what_it_is": {"turns": ["t04"], "source_ids": ["s1"]},
    "context": {"turns": ["t06", "t07"], "source_ids": ["s2"]},
    "cost": {"not_found": "searched the pricing page and the announcement; the company did not publish prices"},
    "...": {}
  }}}
```
News: `what_it_is`, `context` (history of who is behind it), `how_it_works` (a told case), `edge`, `cost`, `availability`, `risks` (with a real case), `open_questions`, `what_to_do`. Repository: `problem`, `what_it_is` (compared to something known), `usage_example`, `who_for`, `getting_started`, `requirements_cost`, `caveats`, `address`. Some do not accept `not_found` (the command says which).

Word floors per story in `editorial.min_words` (they count the story's turns and those of contexts anchored to it). The repository shows `github.com/<owner>/<name>` in a `terminal` scene and an adjacent turn says the link is in the description. Sentences repeated from the 7 previous episodes fail: the analysis has to be new.

## Natural speech (`nr check-speech`)

- One idea per sentence, up to ~18 words (24 fails). Who did what first; active voice.
- At most 2 numbers per sentence; round them.
- No written-style connectives (the locale lists them: "furthermore", "it is worth noting", "in terms of"...), parentheses, semicolons, slashes, "etc.".
- Do not start 3 turns in a row with the same word.

## Voice text (`nr check-voice-text`)

Each turn has two texts: `text` (caption and screen, correct spelling) and `voice_text` (what goes to synthesis, written as it is said: contractions, commas to breathe, up to ~3 light fillers per minute such as "look", "so"). The voice text says the same as the caption, with every number and name. Plus:
- `emotion`: `neutral`, `curious`, `confident`, `surprised`, `suspense`, `calm` or `light` (it becomes a style instruction for the voice).
- `pause_after_ms`: 0 to 700, by intent (questions and turns of the story ask for a longer pause).

## Synthetic voice pitfalls

Synthesis fails most on the first word of a turn and on words that sound like others. The pitfalls of each language are in [languages.md](languages.md). In any language: if the number in the first word disappears, start with a short word before it ("Only thirty-six percent..."); two numbers in a row blend, so separate them; put acronyms and foreign names in `voice.pronunciations`.

## Comparing models or prompts

Before switching the model or changing this guide for good, run the golden set (`docs/golden-set.md`): `golden-eval <label>` for fact, date and checks, `golden-blind` / `golden-unblind` for style. Change only when the new label is no worse on fact and date.
