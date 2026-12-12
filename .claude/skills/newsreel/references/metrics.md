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

## Importing an existing channel

When the channel already has videos, import them once (and again whenever a new baseline is wanted) so learning does not start from zero:

```
python -m newsreel channel-import --platform youtube      # Data API; the same OAuth token used to publish
python -m newsreel channel-import --platform tiktok       # Display API; the token needs the video.list scope
python -m newsreel channel-import --platform youtube --from videos.json   # offline: a JSON list in the API's own shape
```

It writes `data/history/<platform>.json` and `data/history/<platform>-baseline.csv`: id, publish time, title, duration, thumbnail, lifetime counts, and how old the video was.

- **Nothing is invented.** A video without a recorded variant goes in as `variant: "unknown"` and `experiment: "unknown"`; only a local manifest with that video id gives them. Do not label past videos by eye afterwards.
- **References** come from the published description: a "Fontes"/"Sources" section if there is one, otherwise every external link (links to YouTube and the channel's own `utm_source` links are left out). Their type and date are unknown. A description without links is `references.status: "unknown"`.
- **Counts are lifetime totals on the import day**, not readings at a measurement window: compare imported videos with each other by age, never with a 48 h or 7 d reading.
