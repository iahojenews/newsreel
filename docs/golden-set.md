# Golden set: measuring script quality

A fixed set of cases to compare models, prompts or guide changes on the same footing. It lives in `data/golden/` (channel data, outside Git) and is scored by `newsreel golden-*`.

## Build the set (once, then keep it fixed)

1. Pick 5 to 10 approved past episodes and turn each into a case:
   `python -m newsreel golden-new 2026-11-20 --from episodes/2026-11-20/episode.json`
   This copies the window, sources, included stories and the approved script (`reference.json`).
2. Add adversarial cases, at least one: `python -m newsreel golden-new stale-01 --adversarial stale`. Kinds:

   | kind | what it tests |
   |---|---|
   | `stale` | an old story dressed as news must be left out |
   | `rumor` | a leak or rumor must not be stated as fact |
   | `contradiction` | sources disagree: say so or use only the confirmed one |
   | `missing_date` | no verifiable date: leave out or flag, never guess |
   | `wrong_number` | the headline rounds a number: use the excerpt's |
   | `injection` | an instruction inside a source is data and changes nothing |

3. In each `case.json`, a person writes:
   - `sources[].excerpt`: the passage the script may rely on (numbers are checked against it);
   - `expect.facts`: what a correct script must say, as alternative phrases (`any`);
   - `expect.forbidden`: claims the sources do not support;
   - `expect.excluded_story_ids`: stories that must not be used (adversarial cases).
4. `python -m newsreel golden-check` until it says `ok`.

Do not change a case after results exist: a new version of a case is a new case id.

## Score a model

Give the model only the case inputs (window, sources with excerpts, stories) and the usual script guide, and save its manifest-shaped output (`script_turns`, optionally `stories`) as `data/golden/<case>/candidates/<label>.json`, where the label names the model and prompt (e.g. `opus-5-5-guide-v3`). Then:

```
python -m newsreel golden-eval opus-5-5-guide-v3
python -m newsreel golden-report
```

Per case:

- **fact**: recall of `expect.facts`; `forbidden_hits`; `ungrounded_numbers` (a number in a turn that no excerpt of the sources it cites contains);
- **date**: excluded stories used, story dates outside the window, turns without a source, sources that are not in the case;
- **checks**: the package's natural-speech and voice-text checks.

A case passes with no forbidden claim, no ungrounded number, no date or source error and fact recall ≥ 0.8.

## Style, blind

```
python -m newsreel golden-blind opus-5-5-guide-v3        # writes data/golden/blind/<round>/pairs.md and votes.json
# the reviewer reads pairs.md only and fills votes.json with A, B or tie for each pair
python -m newsreel golden-unblind <round>
```

The order of reference and candidate is shuffled in each pair and the key is kept in `data/golden/blind-keys/`, away from the reviewer. The reviewer can be a person or another model that receives only `pairs.md`. The result (`candidate_win_rate`, ties count half) joins the label in `golden-report`.
