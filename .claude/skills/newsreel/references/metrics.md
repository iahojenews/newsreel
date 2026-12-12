# Metrics and daily learning

Each edition starts by looking at results and applies **1 or 2 changes**, never more: with many changes at once, nobody knows what worked.

## What to collect (Studio and TikTok Studio, in the browser)

- **Episodes of the last editions:** impressions, impressions CTR, views, average view duration, retention (where it drops), traffic source. Compare videos **at the same age** (e.g. 17 h after publishing).
- **A/B test:** when it ends, the winning pair and the watch-time share of each.
- **Shorts:** views and % who kept watching, by topic and by opening.
- **TikTok:** views, likes, followers gained, time of each post.
- **Podcast:** `nr podcast-check` result per platform; plays from each app's dashboard when available.
- **Channel:** subscribers and progress toward the partner program requirements (public watch hours, Shorts views, TikTok followers).

## Where to record

- `data/metrics.jsonl`: one line per video and collection (`date`, `video`, `age_h`, numbers). A/B results with `"type": "ab"` and each pair's hypothesis.
- `data/hypotheses.md`: hypothesis, when it started, samples for and against, status (open, confirmed, closed).
- `performance_changes` in the manifest: what changed in this edition and why.

## Reading rules

- Below **1,000 impressions** a CTR concludes nothing.
- A hypothesis needs **at least 3 samples** before becoming a rule; 3 samples against close it.
- Change one variable at a time (title, thumbnail, opening, time, topic). Time and topic get mixed up: rotate times across topics.
- Without enough data, say so. Do not invent a trend.
- What becomes a rule goes into the guide or into a code check, plus a dated line in `data/lessons.md`.

## Cost per episode

What the agent spends to make one edition, measured the same way every day so model or prompt changes can be compared against a baseline.

- The routine marks each step with `nr cost-mark <episode> <step>` ([03-daily-routine.md](03-daily-routine.md)). Marks go to `<edition>/cost/marks.jsonl`.
- `nr cost-import <episode>` reads the agent's session transcripts (Claude Code: `~/.claude/projects/**/*.jsonl`, or `costs.transcripts`), keeps the calls made after the first mark, assigns each to the step whose mark came last and writes `<edition>/cost/usage.json`: calls, input/output/cache tokens, wall time and $ per step and in total.
- `nr cost-report` writes `data/cost-baseline.csv` (one row per edition) and the median, mean, min and max of $, minutes and output tokens per episode.
- $ uses API list prices per million tokens (`costs.prices` overrides the table in `newsreel/cost.py`; check the provider's pricing page). On a subscription plan read it as the equivalent API cost. A model without a price is listed in `unpriced_models`, never guessed.
- A baseline needs at least 5 editions measured this way; compare medians, not one day. Record a cost change you make on purpose in `performance_changes` like any other change.
