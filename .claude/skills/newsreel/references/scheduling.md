# Scheduling the routine

The daily routine runs on its own as a **Claude Code scheduled task** (desktop app: Scheduled → New task; or `/schedule`). Alternative: Windows Task Scheduler / cron calling `claude -p "<prompt>"` at the repository root.

## Times (from `config/channel.json` → `schedule`)

- `produce_at`: the routine starts (e.g. 23:00, covering the day that is ending).
- `publish_episode_at`: the episode is **scheduled** for this time on the platform.
- `publish_shorts_at`: spaced Shorts times, without notification.
- `weekly_edition_day`: on this day the edition is the weekly study (`--kind weekly`).
- These times can also be edited on the Schedule page of `newsreel serve` (validated, with a backup). That page only changes `schedule.*`: it does not create, start or move the scheduled task. If `produce_at` changes, update the task's own time in the Claude app (or Task Scheduler / cron) to match.
- TikTok through the API publishes immediately: to post at a slot, create a second scheduled task at that time that runs `nr publish-tiktok <short.json> --send` ([publish-tiktok.md](publish-tiktok.md)).

## Task prompt

Use [templates/scheduled-task.md](../templates/scheduled-task.md): it says to read `SKILL.md`, follow [03-daily-routine.md](03-daily-routine.md) from step 0 to publishing and record what stayed pending.

## Several channels

Each channel other than the default lives in `channels/<name>/` (its `channel.json`, episodes, data and its own tokens) and has **its own scheduled task**, whose commands all take `--channel <name>` (or set `NEWSREEL_CHANNEL=<name>` in the task). Two channels never share a queue, a lock or a schedule ([docs/channels.md](../../../../docs/channels.md)).

## Authorization

Publishing, scheduling and replying to comments are external actions. The task does them only if the owner wrote the authorization in the task's own prompt (the template has the sentence). Without it, the routine stops at `validate --release` and leaves everything ready to publish.

Permissions: the task runs with nobody to approve commands. Allow only what is needed in `.claude/settings.local.json` (the `.venv` Python, `node`, `ffmpeg`, the Chrome tools); do not turn off the package's checks. Passwords, CAPTCHAs and two-step verification stop the routine: it records the pending item and moves on.

## Check

After the first run, read the task's report, `episodes/<date>/episode.json` (`distribution_pending`) and Studio.

## Publishing queue

For a post at a set time (or one that hit a quota), queue it instead of calling the publisher in a loop:

```
python -m newsreel queue-add episodes/<date>/shorts/<slug>/short.json --platform youtube [--at 2026-12-13T09:00-03:00]
python -m newsreel queue-run          # publishes what is due; run it at the start of each routine
python -m newsreel queue-status       # counts, jobs that need a person, next jobs
```

- Queueing a unit is the owner's authorization for that unit and platform; the rule above still applies.
- A temporary refusal (quota, rate limit, 5xx) goes back to the queue with backoff (5, 15, 45, 135, 360 min), at most 5 attempts. Anything else fails at once with the reason: fix it and `queue-add` again.
- A unit is never published twice: the job id comes from unit and platform, and the worker reads the manifest before each call (`youtube.video_id`, `tiktok.publish_id`).
- When the outcome is unknown (the worker stopped mid-call, a network exception, TikTok took the post but did not confirm it), the job becomes `NEEDS_CHECK` and is never retried by itself. Look in Studio / TikTok, then `queue-resolve <id> --published <id>` or `--not-published`. Report it in the routine's final message.
- The queue lives in `data/publish-queue.json`; `data/publish-queue.lock` keeps two workers from running at once (delete it only if no worker is running).
