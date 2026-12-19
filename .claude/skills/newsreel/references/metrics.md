# Metrics and daily learning

Each edition starts by looking at results and applies **1 or 2 changes**, never more: with many changes at once, nobody knows what worked.

## Collecting (APIs first, Studio for the rest)

- `nr metrics-due` lists, per published video, the windows open now, the ones missed and the next one.
- `nr metrics-collect` reads every open window once and appends one line per video and window to `data/metrics.jsonl` (`newsreel/metrics.py`): **YouTube** through the YouTube Analytics API (views, watch time, average view duration and %, likes, comments, shares, subscribers gained, retention at 30 s and at 25/50/75 %, and the whole retention curve in `data/retention.jsonl`, see §Retention by shot; needs `pip install -e ".[api]"` and the `yt-analytics.readonly` authorization, token in `platforms.youtube.api.analytics_token`); **TikTok** through the Display API `video/query` (views, likes, comments, shares; token with the `video.list` scope).
- What the APIs do not give is read by hand in the same window and recorded with `nr metrics-manual <platform> <video> --set impressions=... impressions_ctr=...` (YouTube impressions and CTR, a Short's viewed vs. swiped away as `shorts_viewed_pct`, TikTok average watch time and % who watched to the end). If the TikTok API fails, the **weekly fallback** is `nr metrics-manual tiktok <video> --window tiktok_7d --set views=... likes=...` from TikTok Studio once a week; missed windows stay missed, never back-filled with a later number.
- `nr metrics-export` writes `data/metrics/youtube-v1.csv`, `tiktok-v1.csv` (versioned by schema) and `DEFINITIONS.md` (what each column means; the definition travels with the number). Views from different platforms are never added up.
- `nr metrics-report --window youtube_episode_48h --metric views` gives the median per experiment variant, only from readings of that window.

## What to look at (Studio and TikTok Studio, in the browser)

- **Episodes of the last editions:** impressions, impressions CTR, views, average view duration, retention (where it drops), traffic source. Compare videos **at the same age** (e.g. 17 h after publishing).
- **A/B test:** when it ends, the winning pair and the watch-time share of each.
- **Shorts:** views and % who kept watching, by topic and by opening.
- **TikTok:** views, likes, followers gained, time of each post.
- **Podcast:** `nr podcast-check` result per platform; plays from each app's dashboard when available.
- **Channel:** subscribers and progress toward the partner program requirements (public watch hours, Shorts views, TikTok followers).

## Measurement windows

Every metric is read at a **fixed age** of the video, **once** (`newsreel/windows.py`, `nr windows`):

| Window | Platform | Unit | Read at | Tolerance |
|---|---|---|---|---|
| `youtube_episode_48h` | YouTube | episode | 48 h | ± 6 h |
| `youtube_episode_7d` | YouTube | episode | 7 days | ± 12 h |
| `youtube_short_24h` / `youtube_short_48h` / `youtube_short_7d` | YouTube | Short | 24 h / 48 h / 7 days | ± 4 / 6 / 12 h |
| `tiktok_24h` / `tiktok_48h` / `tiktok_7d` | TikTok | Short | 24 h / 48 h / 7 days | ± 4 / 6 / 12 h |

- **Single-read rule:** a window is read once and that number is final. Do not read it again later to "update" it; a second reading of the same window is ignored in comparisons, and a reading outside every window's tolerance is recorded as off-window and left out.
- Compare only readings of the **same window** (48 h with 48 h). Never compare a 30 h number with a 48 h one, and never add views across platforms: each platform counts a view differently.
- Old numbers keep their age: a reading without a window says so; do not relabel it.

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

## Reference profiles: targets measured on videos the owner admires (#196)

The edit check's rhythm, sameness and text targets start from generic guidance. When the owner points to videos they want the channel to look like, measure them and let those numbers be the targets; the channel's own retention data corrects them later.

1. The owner provides the file (newsreel never downloads videos from platforms). `nr reference-profile <video file> [--name NAME]` measures it with the edit check's functions and writes `data/reference-profiles/<name>.json` and `<name>.html`, a one-page timeline in the edit report's format with blank shot boxes. **Only measurements are stored**: never frames, thumbnails or audio of the reference.
2. Read the profile: shot length per section (hook: first 15 s, setup: to 60 s, body), cuts per minute, composition sameness, motion energy, the share of time per visual mode, text on screen, the voice over the music bed and effect onsets per minute.
3. `nr reference-profile --apply <name> [<name> ...]` shows the changes (the value in effect, then the new one) and asks before it writes; `--yes` confirms without the prompt (for a routine the owner authorized). It writes, for the profiles' format (`episode` or `short`, from the frame's orientation; `--format` overrides):
   - `video.check.<format>.shot_median_seconds`: the range of the references' section medians, 20% wider on each side;
   - `video.check.<format>.same_composition_share`: the largest share of one composition in the references, rounded up to 5%;
   - `video.rhythm.<format>`: per section (`hook`, `setup`, `body`) `shot_seconds`, the 25th–75th percentile of the references' shot lengths; `mode_share`, the mean share of time per visual mode; `from`, the profiles used.
   The channel file is validated and backed up first (`config/backups/`), and the previous values go to `data/reference-profiles/history.json`. `nr reference-profile --undo` puts back what the last `--apply` replaced (a value changed by hand since is left alone and listed).
4. `nr check-edit <unit> --against <name>` adds the same measures to the render's edit report and prints, per measurement, the render's value, the reference's and the distance (|difference| / reference; for the visual modes, the share of time spent in other modes). It never fails the check: it says how far the edit is from the reference.

How it measures (`newsreel/reference_profile.py`):

| Measure | How |
|---|---|
| Shots | three detectors merged (boundaries within 0.6 s are one): the edit check's pixel cuts (frame against the frame 0.6 s before, over 3× its median; the check itself uses 4×), PySceneDetect when installed (optional, BSD-3-Clause, `pip install -e ".[vision]"`), and a composition-change detector on the edit check's layout signature, because a motion graphic often rebuilds the frame without a hard cut. On two newsreel renders with known scene cuts (21 cuts) the merge found 20 (95%) without PySceneDetect. |
| Visual mode | one frame per shot (one every 4 s of a long shot, at most 240): a face over 1% of the frame (local YuNet model when installed; without it, faces are not measured) → face; little flat area and many colours (more than 20 of 512 colour bins to cover 90% of the frame) → real footage or screen; text and almost nothing else standing out from the background → type only; what stands out besides the text mostly thin strokes → diagram or chart; the rest → object on a background. Time is split by the mode of each sampled frame. |
| Text | words per shot with Tesseract when it is installed (optional); without it, the share of the frame the text lines cover (the edit check's `text_lines`, no OCR) |
| Motion | the edit check's motion energy curve, first motion and opening energy |
| Audio | loudness; speech against the bed without a voice stem (in 2 s windows whose level varies more than 6 dB, the voice is the 90th percentile and the bed under it the 10th); effect density from sharp onsets in the high-passed level (coarse: a dense voice adds some) |

The classifier is simple on purpose: read the shares as a direction (more real material, fewer cards), not as a precise count.

## Experiments

A change tested on purpose is an **experiment**, preregistered before the first edition that uses it, so the result is read against what was decided beforehand and not against what looks good afterwards.

1. `nr experiment-new <id>` creates `experiments/<id>/prereg.yaml` from the template: hypothesis, **one** variable, variants (control + treatment), unit, platform, primary metric, window (above), `min_samples` (at least 3 per variant), assignment, decision rule and stop rule.
2. `nr experiment-check <id>` until it passes; `nr experiment-start <id>` freezes the file (its hash goes to `lock.json`; an edit after that is reported).
3. Each edition that takes part: `nr experiment-assign <unit> <id> <variant>`. The manifest gets `experiment: {id, variant, window, metric}`; `nr validate` fails if the experiment is not running or the variant or window do not match. Record it in `performance_changes` too.
4. Read the result only from readings of the preregistered window, after `min_samples` per variant, and apply the decision rule as written. Then `nr experiment-end <id> --result "..." --decision "..."` (`--status abandoned` when stopped early, with the reason).
5. `nr experiment-log` writes `experiments/LOG.md`: every experiment, editions per variant, result and decision. Nothing is deleted from it. To publish it, `nr experiment-log --out docs/experiment-log.md` (see that file).

Rules: at most 1 or 2 running experiments at once and never two on the same variable; a result below the minimum samples or impressions is "inconclusive", not a trend.

## Retention by shot (#192)

The retention curve says at which second viewers left or rewound; the edit says what was on screen then. `newsreel/retention.py` puts the two together.

- **Stored on every pull.** `nr metrics-collect` keeps the whole curve of each YouTube video (100 points of `audienceWatchRatio` by `elapsedVideoTimeRatio`, the same `yt-analytics.readonly` scope, no new one) as one line per video and pull in `data/retention.jsonl`, next to the metrics rows. Nothing is overwritten: each pull keeps its date; the reports use the latest.
- **Shorts.** Average view percentage comes from the API. **Viewed vs. swiped away is not in the YouTube Analytics API**: read it in Studio in the same window and record it with `nr metrics-manual youtube <video> --set shorts_viewed_pct=...`. No other scope is asked for it.
- **`nr retention <unit>`** aligns the latest curve (or `--curve file.json`) with the per-shot `timeline` of `video/scene-report.json` (the edit check's shots) and writes `video/retention-report.json` and `.html`: the curve over the shot thumbnails, beats and sounds, with the three steepest drops and the three best holds named in plain words ("lost 6.0% of viewers during the 9 s terminal shot at 1:42"). Per shot: retention at start and end, what it lost, `rel_slope` (its slope minus the video's average slope, over the size of that average: 0 is the video's own pace, +1 lost nothing, -1 lost twice as fast) and `rewatch` (the curve rises at least `video.retention.bump`, 0.01, between two points inside it).
- **`nr retention --all`** aggregates every published video with a curve and a timeline, episodes and Shorts apart, into `data/retention/table.json`: relative slope by scene kind, shot size, transition, shot length (<2, 2-4, 4-8, 8 s+), beat type, text load (words on screen), real media/evidence, 3D hero and section (opening, body, closing). Each video counts once per value (the mean of its shots), so the 95 % interval (t distribution) is across videos; each row has its videos and shots. A trait the edit did not record is `unknown`, never guessed.
- **Packaging (#205).** The same table has, per format, `packaging`: each video's shipped packaging (the single variant or the A/B test's winner from `thumbnail_published`; `ab_test` while no winner is recorded) joined with its click-through (the latest `impressions_ctr` from `nr metrics-manual`) and its retention at 30 s (from the stored curve), grouped by `variant`, `concept` (paradox, big-number, evidence, ...) and title `pattern` (question, duel, number), with videos, means and 95 % intervals. The unit report shows its own `packaging` row. The same minimums apply.
- **Minimums.** Under **5 videos** (`video.retention.min_videos`) the whole table says "not enough data" and nothing is ranked; a value needs shots in **3 videos** (`min_value_videos`). A value is "holds better" or "loses viewers faster" only when its interval leaves 0; otherwise "no clear difference". The opening drop (shots starting in the first 3 s) is left out except under `section`, and shots shorter than one curve step (duration / 100) are left out: the curve cannot see them.
- **The planners read it, suggest-only first.** `video.learn_from_retention`: `suggest` (default) lists what the director and rhythm planners would change (`retention.planner_prior`, `retention.suggest`; the unit report shows it under "would change") and changes nothing; `apply` lets them weight choices (`prefer` 1.25, `cap` 0.75) **only after** `nr retention --promote <log> --policy '<json>' --incumbent <value>` ran the off-policy gate (the same `ope.promotion_gate` as `nr ope-check`) and it passed for the current table (`data/retention/gate.json` keeps the table's hash; a new table needs a new gate). Until then `apply` stays `suggest` and says why. `off` turns it off.
- A drop during a shot is a hint about that shot, never proof of its cause; with a 10-minute episode one curve point covers 6 s. Changes still go through experiments (below): the editing variants of milestone #193 are registered as plans (`nr experiment-plan list`).

## Thumbnail bandit and off-policy evaluation (#90, #91)

Once a channel has thumbnail readings, archetypes (big-number, question, face, before-after, object, contrast, paradox, evidence) are allocated by a Thompson Sampling bandit instead of taste:

1. Stamp each edition with the archetype it used (the thumbnail experiment's variant is the archetype name) and record impressions/CTR (`nr metrics-manual`).
2. `nr bandit-choose` picks the next archetype and logs the choice **with its propensity**; every archetype keeps at least the exploration floor (default 5%), so no arm starves.
3. `nr bandit-update` folds the week's readings into the Beta posteriors (weekly batch, each reading once, under 1,000 impressions concludes nothing). `nr bandit-status` shows mean CTR and interval per archetype.
4. Never promote a new allocation on the bandit's say-so: join the assignment log with rewards and run `nr ope-check <log> --policy '<json>' --incumbent <value>`. IPS/Doubly Robust must clear the incumbent on an overlapped log, or the current policy stays. Method and rationale: [docs/bandit.md](../../../../docs/bandit.md).

## Cost per episode

What the agent spends to make one edition, measured the same way every day so model or prompt changes can be compared against a baseline.

- The routine marks each step with `nr cost-mark <episode> <step>` ([03-daily-routine.md](03-daily-routine.md)). Marks go to `<edition>/cost/marks.jsonl`.
- `nr cost-import <episode>` reads the agent's session transcripts (Claude Code: `~/.claude/projects/**/*.jsonl`, or `costs.transcripts`), keeps the calls made after the first mark, assigns each to the step whose mark came last and writes `<edition>/cost/usage.json`: calls, input/output/cache tokens, wall time and $ per step and in total.
- `nr cost-report` writes `data/cost-baseline.csv` (one row per edition) and the median, mean, min and max of $, minutes and output tokens per episode.
- $ uses API list prices per million tokens (`costs.prices` overrides the table in `newsreel/cost.py`; check the provider's pricing page). On a subscription plan read it as the equivalent API cost. A model without a price is listed in `unpriced_models`, never guessed.
- A baseline needs at least 5 editions measured this way; compare medians, not one day. Record a cost change you make on purpose in `performance_changes` like any other change.

## Importing an existing channel

A channel that already has posts should not start learning from zero. **Connecting an account in the app imports its past posts on its own**, in the background (`learning.import_on_connect`, on by default), and relearns. By hand, or to refresh (weekly is enough):

```
python -m newsreel channel-import --all                   # every connected account (X only with learning.include_x)
python -m newsreel channel-import --platform youtube      # one platform: youtube, tiktok, instagram, facebook, threads, bluesky, x
python -m newsreel channel-import --platform youtube --from videos.json   # offline: a JSON list in the API's own shape
python -m newsreel learn                                  # what the past posts showed (data/history/learned.json)
```

It writes `data/history/<platform>.json` and `data/history/<platform>-baseline.csv` (id, publish time, title or first line, duration, thumbnail, lifetime counts, how old the post was), then `data/history/learned.json`. What each platform gives:

| Platform | Per post | Needs | Not available through the API |
|---|---|---|---|
| YouTube | views, likes, comments (Data API); share watched, average watch time, minutes watched, shares, subscribers gained and lost (Analytics, every video); for the 50 newest videos also the retention curve (still watching at 3 s, 30 s, 25/50/75 %) and where the views came from (Shorts feed, search, suggested, subscribers, external...) | the publishing sign-in (`yt-analytics.readonly` is already asked) | impressions and click rate of the thumbnail (Studio only: `nr metrics-manual`) |
| TikTok | views, likes, comments, shares | `video.list` (Display API) | watch time, retention, followers gained, traffic sources (TikTok Studio only) |
| Instagram | likes, comments; views, reach, saves, shares; Reels: average watch time; feed posts: follows and profile visits | `instagram_basic`; the rest with `instagram_manage_insights` | retention curve |
| Facebook | reactions, comments, shares of the Page's posts | `pages_read_engagement` (already asked) | reach, video views and watch time (`read_insights`, not asked yet) |
| Threads | views, likes, replies, reposts, quotes | `threads_manage_insights` (without it the posts come with no counts) | followers gained per post |
| Bluesky | likes, replies, reposts | nothing: the public API | views |
| X | impressions, likes, replies, reposts | billed per post read under pay-per-use: only with `learning.include_x: true` or `--platform x` (100 posts) | — |

LinkedIn does not let an app read a member's posts. The extra read scopes (`oauth.HISTORY_SCOPES`: TikTok `video.list`, Instagram `instagram_manage_insights`, Threads `threads_manage_insights`) are asked when signing in with the project's apps, which have them turned on; with your own developer app only after you turn them on there and set `learning.history_scopes: true` (a platform refuses a sign-in that asks for a scope its app does not have; `false` never asks). An account connected before these scopes existed must be connected again to get them. A missing scope does not stop the import: the file lists it under `notes`. The imported posts and their numbers show in the app under **Results > Your past posts** (with **Import past posts again**); what was learned shows in **Results > What to test next**.

- **Nothing is invented.** A post without a recorded variant goes in as `variant: "unknown"` and `experiment: "unknown"`; only a local manifest with that post id gives them. Do not label past posts by eye afterwards. So the thumbnail bandit and the experiment ranker do not use imported posts: they need labels.
- **References** come from the published description: a "Fontes"/"Sources" section if there is one, otherwise every external link (links to YouTube and the channel's own `utm_source` links are left out). Their type and date are unknown. A description without links is `references.status: "unknown"`.
- **Counts are lifetime totals on the import day**, not readings at a measurement window: compare imported posts with each other by age, never with a 48 h or 7 d reading.

### What the past posts teach (`nr learn`, newsreel/learn.py)

Per platform, each post's reach number (views, else reach, else interactions) is compared with the channel's other posts **of the same age**: log(1 + views) is fitted against log(1 + age in days) and each post's gap to that line is what counts. A trait (Short or long video, duration, weekday, time of day in the channel's time zone, a number or a question in the title, title length, kind of post) speaks only with at least 5 posts with it and 5 without, a median gap of at least 1.25x, and most posts with it on the same side of the median; words of the titles need 3 posts and 1.5x. Below 8 measured posts a platform says nothing. Besides reach, each post's **outcomes** are compared the same way across format, duration, title shape, time of day and kind of post, without the age fit (they are rates that settle in the first days): share watched and still watching at 30 s (8 points or more), average watch time, net new subscribers and new followers per 1,000 views, and shares, saves and comments per 1,000 views (1.25x or more; rates only on posts with 100 views or more). `typical` keeps the channel's median of each, and `traffic` the median share of a YouTube video's views from each source. Each finding says how many posts it used.

It is a hint, never a cause and never a fact for the script: the script and title prompts get it inside `<channel_history>` (option A of the titles leans on it, B and C still test new ideas), topic suggestions get a lift for words of titles that did better, and the Results screen shows it first while the channel's own readings are fewer than 3. The channel's own experiments still decide.

## Phase 5 batches, ranker and offline model (#76–#88)

`nr experiment-plan <issue>` shows a preregistered 7-day batch plan (#76–#85);
`--create` writes its `prereg.yaml`, `--start YYYY-MM-DD` prints the alternating
schedule. Stamp each edition with `nr experiment-assign … --archetype … --topic …
--hook … --batch …` so results group by label. Read a finished batch with
`nr experiment-analyze --issue <n>` (its fixed window and decision rule) or
aggregate by archetype/topic with 95% CIs via `--window … --metric …` (#86).
From 30 labelled episodes `nr experiment-ranker` suggests an archetype/hook
type (suggestion only; a decision needs two completed batches, #87); from 100
labelled episodes `nr experiment-model` trains the offline CTR/retention model
(#88) and refuses below that. A third-party logo thumbnail (#76) never runs
without `experiments.third_party_logo_opt_in: true` and an official logo file.
The editing variants of milestone #193 are plans too, by id (`nr experiment-plan list`):
`cold-open-vs-logo-open`, `short-loop-vs-end-card`, `short-progress-cue`,
`captions-v2-vs-v1`, `camera-vs-card-swap`.
Full definitions: [docs/experiments-phase5.md](../../../docs/experiments-phase5.md).
