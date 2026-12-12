# Long-form video (#96, Phase 6)

One longer video on a topic — chaptered, built to hold retention — instead of a daily news
episode. Pick it in the setup wizard (the **Long-form video** template sets
`content.type: long-form`) or set `content.type` yourself; the unit is still an episode manifest,
so voice, scenes, render, thumbnails and `validate --release` are the same commands. What changes
is the structure the script must have, checked by `newsreel/longform.py` before any voice or
render time is spent.

## Commands

```
newsreel longform-init <slug> --topic "..." --chapters "The promise" "How we got here" "The mechanism" "The payoff" --minutes 12
newsreel longform-plan <episode.json> --chapters ... --minutes 12   # (re)write the outline skeleton
newsreel longform-check <episode.json>                              # structure + runtime estimate, no render
newsreel longform-chapters <episode.json>                           # description chapter stamps from the script
```

`longform-init` refuses when `content.type` is not `long-form` (`--force` for a one-off long
video on a news channel), so the wizard's choice and the pipeline cannot quietly disagree.

## The structure

The manifest gains a `longform` block:

- **`promise`** — the one sentence the hook makes and the payoff delivers. Empty fails the check.
- **`chapters`** — each with a title (it becomes the YouTube chapter), a retention **beat**
  (`hook`, `context`, `deep-dive`, `example`, `counterpoint`, `payoff`, `recap`), a
  `target_seconds`, and an **`open_loop`**: the question that chapter raises and the next one
  carries. The first chapter is the hook, the last pays off (`payoff_of` names whose promise it
  resolves). At least 3 chapters — YouTube's own minimum, first stamp at 0:00.
- **`retention_beats`** — `{at_seconds, what}` marks inside a long chapter: the turn, reveal or
  question that re-hooks the viewer.

`longform-check` enforces the retention shape, not taste:

- the hook chapter lands the promise inside `content.longform.hook_seconds` (60 s by default,
  with slack for the first turn of the story);
- no stretch runs longer than `rehook_seconds` (180 s) without a chapter turn or a retention
  beat — a longer stretch is where viewers leave, so the check names the gap and its start;
- the outline and the script both estimate inside the long-form range
  (`min_minutes`–`max_minutes`, 8–30 by default; the estimate is words at narration pace until
  real durations exist);
- every script turn carries a known `chapter_id`, so chapter stamps are computed from the
  script and cannot drift (`longform-chapters` writes them into the manifest for the
  description).

`newsreel validate` runs the same check for a long-form unit, so a broken structure fails before
publishing, not after.

## Thumbnails

Long-form thumbnails are their own variants, written for a browse surface rather than a news
feed: three variants with three different **archetypes** (the bandit's arms — see
[bandit.md](bandit.md)), each with a hypothesis, at most
`content.longform.thumbnail_max_words` words (4 by default), and never the title repeated — the
thumbnail must add what the title does not say. `newsreel thumbs` renders them as usual, and the
archetype is what the bandit learns from.
