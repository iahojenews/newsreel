# Thumbnail bandit and off-policy evaluation (Phase 5, #90 #91)

A channel learns which **thumbnail archetypes** work for it — a big number, a question, a face, a
before/after, an object, a contrast — instead of guessing one image at a time. This page is the
method; the code is `newsreel/bandit.py` and `newsreel/ope.py`, and nothing here publishes
anything by itself.

## The bandit (#90)

Each archetype is an arm with a Beta posterior over its click-through rate, starting from a weak
prior (Beta(1, 19), centred near 5% CTR). Configuration (`config/channel.json`):

```json
"ml": {"bandit": {"archetypes": ["big-number", "question", "face", "before-after", "object", "contrast", "paradox", "evidence"],
                  "exploration_floor": 0.05, "min_impressions": 1000}}
```

Commands:

```
newsreel bandit-status     posteriors (mean CTR, 90% interval, impressions) and the current policy
newsreel bandit-choose     pick the next archetype; logs the choice with its propensity
newsreel bandit-update     weekly posterior update from the metrics log
```

- **Choosing** is Thompson Sampling shrunk by an **exploration floor**: every archetype keeps at
  least `exploration_floor` probability (5% by default), so no arm starves and the log always has
  overlap. The chosen archetype is a brief for the thumbnail variants, not a replacement for the
  A/B/C test: the variants still carry hypotheses, and `thumb-published` still records what went
  on air.
- **Learning** happens once a week, in a batch (`bandit-update`, at most once per ISO week unless
  `--force`): readings from `data/metrics.jsonl` whose experiment variant names an archetype and
  that carry impressions plus CTR (or clicks) fold into the posteriors. Each reading applies once,
  by (platform, video, window) — the single-read rule — and a reading under `min_impressions`
  concludes nothing and is skipped, not half-counted. Weekly batches keep one outlier video from
  swinging the allocation before the next editions are packaged.
- State is channel data outside Git: `data/bandit/thumbnail.json` (posteriors, applied readings)
  and `data/bandit/assignments.jsonl` (every choice with its propensity and policy version).

To feed it, stamp editions with the archetype they used, the same way experiments are stamped:
the variant of the thumbnail experiment is the archetype name, and impressions/CTR are recorded
with `metrics-manual` (they are not in the YouTube Analytics API; see the metrics guide).

## Off-policy evaluation before promoting a policy (#91)

A new allocation is never promoted on the bandit's own say-so. The assignment log (joined with the
reward each choice earned — CTR in [0, 1]) is evaluated off-policy:

```
newsreel ope-check data/bandit/assignments-with-rewards.jsonl \
  --policy '{"big-number": 0.7, "question": 0.15, "face": 0.15}' --incumbent 0.052
```

- **IPS** weights each logged reward by `policy(arm) / propensity_logged`; **SNIPS** is its
  self-normalized variant; **Doubly Robust** adds a reward model (by default the logged per-arm
  mean) and lets IPS correct only the residual. All three report a value, IPS and DR a 95%
  interval, plus the effective sample size (ESS) and the largest importance weight.
- **The promotion gate** passes only when the DR interval's lower bound beats the incumbent
  policy's value (plus `--margin`), the log has at least `--min-records` rewarded records, ESS is
  a real fraction of the log, no single weight dominates, and every arm the new policy wants was
  actually logged. Otherwise it says which condition failed and the current policy stays.
- `--clip` caps importance weights when one rare arm would otherwise decide the estimate; the cap
  and how many records hit it are reported, because clipping trades bias for variance openly.

The exploration floor is what makes this evaluation possible at all: with a floor of 5%, no
propensity in the log is below 0.05, so weights stay bounded and every archetype keeps being
measured. Lowering the floor to chase the current winner destroys the evidence needed to know it
still is one.
