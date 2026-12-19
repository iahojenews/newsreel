# Daily routine: from collection to publishing

The routine runs the night before (`schedule.produce_at`) and leaves the edition scheduled for the next morning (`schedule.publish_episode_at`). Follow the steps in order. If an external step fails (browser closed, expired login, API quota), finish the rest, record it in `distribution_pending` in the manifest and say exactly what is missing.

Everything the audience sees or hears is written in the delivery language (`channel.language`); these instructions are in English.

**Cost marks.** Once the edition exists (`nr init`), run `nr cost-mark <episode.json> <step>` at the start of each step below (`results`, `research`, `packaging`, `script`, `production`, `shorts`, `publishing`, `report`); Step 0 runs before `nr init`, so mark `results` right after it. The final report imports the cost ([metrics.md](metrics.md) §Cost per episode).

## Dates

- Run between 12:00 and 23:59 on day D: coverage = D, edition and publishing = D+1. Between 00:00 and 11:59: coverage = yesterday, edition = today. `nr init` without `--today` applies this rule in the channel's time zone.
- If the edition exists and is `complete` with its videos published, stop and report. If it exists incomplete, resume without overwriting or uploading twice.
- Folders with a suffix (`YYYY-MM-DD-special-topic`) are specials; the daily routine does not resume them.
- **Weekly edition** (`schedule.weekly_edition_day`): `nr init --kind weekly`. It is a study, not a compilation: 4 to 6 stories of the week, one thread that ties them, a new script and new scenes (nothing reused from the week's episodes), at least half analysis. Lead story `kind: explainer` with `event_key: weekly:<YYYY-Www>`; each fact of the week enters as `kind: context` anchored to it, with the sources of the original edition.

## Step 0 — Results and comments (before anything)

1. `nr secrets-status`: report any token that needs the owner to sign in again within 7 days ([docs/secrets.md](../../../../docs/secrets.md)).
2. `nr thumbs-pending`: record the published thumbnail or the A/B winner of earlier editions ([publish-youtube.md](publish-youtube.md) §After the episode upload).
3. `nr related`: for each published Short without "Related video", link it to the episode in Studio ([publish-youtube.md](publish-youtube.md)) and record `shorts[].related_video`.
4. `nr metrics-collect` (open windows, once each), then what only Studio shows with `nr metrics-manual`, and monetization progress, as in [metrics.md](metrics.md). Read each metric only in its window (`nr windows`, single-read rule). Pick **1 or 2 changes** for this edition from the open hypotheses and record them in `performance_changes`; a change tested on purpose is a preregistered experiment, and this edition is stamped with its variant (`nr experiment-assign`, [metrics.md](metrics.md) §Experiments). Without enough data, say so and draw no conclusion.
5. `nr learn`: what the channel's past posts showed (imported when each account was connected, [metrics.md](metrics.md) §Importing an existing channel). Lean on it for the title, the hook and the order of the stories; it never adds a fact, and the channel's own experiments still decide. `nr channel-import --all` refreshes it (weekly is enough).
6. If yesterday's episode went to the podcast, `nr podcast-check episodes/<yesterday>/episode.json` and fix what it reports ([publish-substack.md](publish-substack.md)).
7. Read, log and handle new comments ([comments.md](comments.md)). A reported error has top priority.

## Step 1 — Research

`nr doctor`, `nr content-type` (what this channel makes: script shape, minutes, chapters, Shorts; follow it over the defaults below), `nr topic-next` (a topic the owner queued for today wins over the beats: cover it, and after publishing record it with `nr topic-done <id> --edition episodes/<date>`), `nr init`, then research as in [research.md](research.md): a wide sweep, primary sources, each fact's date verified, exclusions recorded, evidence in `research/`. Run `nr history <episode.json>` so no story repeats a previous edition. Pick **1 or 2 news stories to go deep on** + (with `repo_segment`) **one trending repository**, as in [script.md](script.md) §Depth. The **lead story** is the one with the strongest true promise: it opens the episode and gives the title.

## Step 2 — Packaging before the script

Set the title, 3 title + thumbnail variants and the pinned-comment question as in [packaging.md](packaging.md). The script is written to pay off the title's promise.

## Step 3 — Episode script

Write `script_turns` and `script/dossier.json` as in [script.md](script.md). If `llm.mode` is `hybrid`, first run `nr draft episodes/<date>/episode.json`: a local model writes `script_draft`. Review it against the dossier and these rules, write the final `script_turns` yourself, then record the review with `nr hybrid-review episodes/<date>/episode.json --iterations N` ([docs/local-llm.md](../../../../docs/local-llm.md)). A draft is never published as is. Each turn comes with `voice_text`, `emotion`, `pause_after_ms`, `story_ids`, `source_ids` and `scenes` ([scenes.md](scenes.md)). Before spending synthesis time:

```
nr check-speech episodes/<date>/episode.json
nr check-voice-text episodes/<date>/episode.json
nr check-depth episodes/<date>/episode.json
```
Rewrite until all three pass. Read the script aloud once.

## Step 4 — Episode production

```
nr produce episodes/<date>/episode.json
```
Runs voice, voice check (re-synthesizes with another seed what does not match), aligned captions, scenes and render with a -14 LUFS master. It stops at the first failure and says what to fix. Then:

1. **Read the `heard` field of every turn** in `audio/voice-check.json`. The score passes turns whose meaning changed (a word heard as a similar-sounding one). Rewrite the turn (another first word, spell out an acronym; see [languages.md](languages.md)) and run `nr produce` again: only changed turns are synthesized.
2. `nr check-edit <unit>` and open `video/edit-report.html`: stretches where nothing moves, look-alike shots, a monotonous rhythm, too much text, text too small or faint on a phone, the mix ([scenes.md](scenes.md) §Inspection). Fix the edit and render again; `nr validate --release` runs the same check. Then look at a few frames of the final MP4 for what the check cannot see: cut text, a wrong intermediate number in a counter, a missing source credit.
3. `nr thumbs` (A/B/C thumbnails and mobile previews). Look at the 168x94 previews: the text must be readable.
4. Chapters with the real times (`chapters`), links ([links.md](links.md)), `nr description`.
5. `nr references episodes/<date>/episode.json` (every used source opened and matched, [research.md](research.md) §References).
6. `nr master-check <unit>` (the master contract and which platforms the file fits) and `nr metadata <unit>` (title, description, tags, cover and AI label per platform, with each platform's limits) ([file-formats.md](file-formats.md) §Master).
7. Real QA in `qa.*` (what was checked and how), `deliverables/QA.md`, `nr validate episodes/<date>/episode.json --release`. Only then `status: complete`.

## Step 5 — Shorts

One exclusive Short per news story and one for the repository, as in [shorts.md](shorts.md): `nr short-init`, its own script (not a cut), `nr produce`, `nr cover`, `nr description`, `nr master-check`, `nr metadata`, `nr validate --release`.

## Step 6 — Publishing

Only with everything approved and with permission to publish (the owner's request or an authorized routine):
1. Episode on YouTube, scheduled, with notification; A/B test; end screen; captions ([publish-youtube.md](publish-youtube.md)). With `platforms.youtube.publish_via: api`, upload with `nr publish-youtube` and do in the browser only what stays in `distribution_pending`.
2. Shorts on YouTube (browser or `nr publish-youtube`), without notification, at spaced times; then on TikTok at their own times ([publish-tiktok.md](publish-tiktok.md)); then, if authorized, `nr queue-plan <short.json>` for the other platforms this channel turned on ([publish-social.md](publish-social.md)).
3. Substack, if enabled: `nr cover --podcast`, `nr article`, same MP4 and same time as YouTube ([publish-substack.md](publish-substack.md)). The podcast apps take it from the RSS feed.
4. Record IDs, URLs and times in the manifest; delete the temporary parts (`nr split-upload --name <x> --clean`).

## Final report

Run `nr cost-import <episode.json>` and include its total (calls, tokens, minutes, $) in the report.

Report: date covered, stories and lead story, length, titles and thumbnails tested, result of each check (natural speech, depth, voice), link and time of each video, what changed because of metrics and comments, replies published and suggested, what stayed in `distribution_pending` and the file paths. Add what you learned to `data/lessons.md` (one dated line per lesson).
