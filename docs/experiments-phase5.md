# Phase 5 experiments: framework (#76–#88)

The complete, testable framework for running each Phase 5 test as a
preregistered **7-day batch**, recording the variant in the episode, and
reading it in the fixed measurement windows. Executing the batches against a
real audience is future work: this page defines the tests and the gates, and
records **no results** — a result only exists after a batch ran and its window
closed, and is then written to the [experiment log](experiment-log.md).

## How a batch runs

```bash
newsreel experiment-plan 81                 # show the preregistered plan
newsreel experiment-plan 81 --create        # writes experiments/hook-first-opening/prereg.yaml
newsreel experiment-check hook-first-opening
newsreel experiment-start hook-first-opening        # freezes the preregistration
newsreel experiment-plan 81 --start 2026-01-05      # 7-day schedule, variants alternating
newsreel experiment-assign episodes/2026-01-05/episode.json hook-first-opening control \
    --topic models --batch 2026-01-05
# …one edition per day, following the schedule; metrics are read once per fixed window…
newsreel experiment-analyze --issue 81      # decision rule applied to that window only
newsreel experiment-end hook-first-opening --result "…" --decision "…"
newsreel experiment-log
```

Rules that never change: one variable per experiment, variants alternate per
edition (4 control / 3 treatment in a 7-day batch), minimum 3 samples per
variant, a CTR below 1,000 impressions concludes nothing, comparisons only
inside the same fixed window, and the decision rule is the one written before
the batch started. `experiment-assign` stamps the manifest with
`experiment: {id, variant, window, metric}` plus the labels analysis groups by
(`--archetype`, `--topic`, `--hook`, `--batch`).

## Thumbnail archetypes (#80, tested by #76–#79)

Every thumbnail variant carries an archetype spec (`newsreel/archetypes.py`):
`layout`, `colour` and `composition` are named parameters with a closed
vocabulary, so thumbnails are comparable instead of one-off designs. The
generator (`newsreel thumbs`) renders from the spec, records it in
`video/thumbnail-variants.json`, and `thumb-published` copies it into
`thumbnail_published.archetypes`, so metrics aggregate by archetype.

```json
{"id": "B", "hypothesis": "big number beats generic text", "lines": ["It", "doubled"],
 "archetype": {"archetype": "big_number_hero", "number": "2x"}}
```

| Issue | Archetype | vs | Primary metric / window |
|---|---|---|---|
| #76 | `cited_company_logo` — small official logo of the cited company | `control_generic` | impressions CTR, `youtube_episode_48h` |
| #77 | `face_emotion` — consented face, named emotion | `no_face_control` | impressions CTR, `youtube_episode_48h` |
| #78 | `big_number_hero` — one true number is the hero | `control_generic` | impressions CTR, `youtube_episode_48h` |
| #79 | `brand_name_text` — brand name typeset as plain text | `cited_company_logo` | impressions CTR, `youtube_episode_48h` |

### Trademark risk (#76) and the opt-in gate

A third party's logo is their trademark. Putting the official logo of a cited
company on a thumbnail can imply endorsement, break the owner's brand rules,
and draw a takedown or a misleading-thumbnail strike — editorial use does not
make it automatically safe, and this is not legal advice. Therefore:

- `cited_company_logo` is **off by default**. It only validates and renders
  when the channel owner explicitly sets
  `"experiments": {"third_party_logo_opt_in": true}` in `config/channel.json`,
  and the spec names the cited company and an existing official logo file.
  Without the opt-in or without the logo, generation and plan creation refuse
  to run.
- The logo stays small (a badge), never the hero, with the same title and
  words as control.
- #79 is the lower-risk alternative: the brand name as plain text in the
  channel's own font identifies the subject without using the mark. If #79
  ties #76 on CTR, the decision rule adopts the text version.

## Format experiments (#81–#85)

Each treatment is validated against the unit manifest
(`experiment_plans.validate_unit`) so an edition cannot claim a variant it did
not implement:

| Issue | Treatment | Control | Spec checked | Metric / window |
|---|---|---|---|---|
| #81 | hook-first: impact within 3 s | context-first | `opening.style`, `hook_seconds ≤ 3`, `opening.impact` | `retention_30s`, 48 h |
| #82 | hero story + 2 Shorts | linear 3 stories | `structure.style`, `hero_stories`, `shorts`/`stories` | avg. view %, 7 d |
| #83 | continuous motion | static scenes | `motion.style`, `motion_share ≥ 0.8`, no static hold > 3 s | `retention_30s`, 48 h |
| #84 | recap + next-episode hook | generic closing | `closing.style`, `recap`, `next_episode_hook` | avg. view %, 7 d |
| #85 | Short 25% shorter, same content | standard length | duration = 0.75 × baseline ±5%, same `story_ids` | avg. view % (percent viewed), Short 48 h |

## Editing experiments (milestone #193, registered by #192)

The editing choices of the milestone run as the same preregistered 7-day batches, by id
(`newsreel experiment-plan list`, `newsreel experiment-plan cold-open-vs-logo-open --create`).
The unit's spec field names the variant's style, and `experiment_plans.validate_unit` checks it.

| Plan id | Issue | Control | Treatment | Spec field | Primary metric / window | Secondary (recorded, not deciding) |
|---|---|---|---|---|---|---|
| `cold-open-vs-logo-open` | #180 | `logo_open` | `cold_open` | `opening.style` | `retention_30s`, `youtube_episode_48h` | average view % |
| `short-loop-vs-end-card` | #181 | `end_card` | `loop` | `ending.style` | average view %, `youtube_short_48h` | viewed vs. swiped away (`shorts_viewed_pct`, Studio) |
| `short-progress-cue` | #181 | `off` | `on` | `progress_cue.style` | average view %, `youtube_short_48h` | viewed vs. swiped away |
| `captions-v2-vs-v1` | #187 | `v1` | `v2` | `captions.style` | average view %, `youtube_short_48h` | viewed vs. swiped away |
| `camera-vs-card-swap` | #185 | `card_swap` | `camera` | `camera.style` | `retention_30s`, `youtube_episode_48h` | average view % (7 d) |

Stopping rule: one 7-day batch, variants alternating; a second batch only by a new
preregistration. Decision rule: adopt the treatment if its mean beats control by at least 10%
with 3 samples each in the window; otherwise keep control. Retention by shot
(`newsreel retention`, see `references/metrics.md`) can explain a result; it never replaces the
decision rule. At most one or two of these run at once.

## Reading results: rules, then ranker, then model

The staged plan — no model before the data earns it:

1. **#86 Aggregation with confidence intervals** (`newsreel/analysis.py`,
   `experiment-analyze`): mean/median and a normal-approximation 95% CI per
   archetype/topic/variant, one fixed window at a time, with the sample and
   impressions guardrails. Below the minimum the answer is "inconclusive",
   never a trend.
2. **#87 Lightweight ranker** (`experiment-ranker`): Bayesian-shrinkage scores
   per thumbnail archetype / hook type (small samples are pulled toward the
   global mean). It needs **30 labelled episodes** before suggesting anything,
   it only ever *suggests*, and a decision needs **two completed 7-day
   batches** plus a lead beyond noise.
3. **#88 Offline ranking model** (`experiment-model`): ridge regression over
   episode features (archetype, hook, topic, layout, colour, composition,
   duration, title/thumbnail size, stories, motion) for CTR and retention,
   implemented locally with no heavy dependency. It trains only from **100+
   labelled episodes** in one window, reports a deterministic holdout, and
   refuses — saying how many episodes are missing — below the gate. It is an
   offline ranking aid; it never assigns, publishes or decides by itself.

A labelled episode is one whose metrics reading carries the outcome plus its
archetype/hook/topic labels, which is why the variant stamp and the published
thumbnail record keep them.
