# Scheduling the routine

The daily routine runs on its own as a **Claude Code scheduled task** (desktop app: Scheduled → New task; or `/schedule`). Alternative: Windows Task Scheduler / cron calling `claude -p "<prompt>"` at the repository root.

## Times (from `config/channel.json` → `schedule`)

- `produce_at`: the routine starts (e.g. 23:00, covering the day that is ending).
- `publish_episode_at`: the episode is **scheduled** for this time on the platform.
- `publish_shorts_at`: spaced Shorts times, without notification.
- `weekly_edition_day`: on this day the edition is the weekly study (`--kind weekly`).
- TikTok through the API publishes immediately: to post at a slot, create a second scheduled task at that time that runs `nr publish-tiktok <short.json> --send` ([publish-tiktok.md](publish-tiktok.md)).

## Task prompt

Use [templates/scheduled-task.md](../templates/scheduled-task.md): it says to read `SKILL.md`, follow [03-daily-routine.md](03-daily-routine.md) from step 0 to publishing and record what stayed pending.

## Authorization

Publishing, scheduling and replying to comments are external actions. The task does them only if the owner wrote the authorization in the task's own prompt (the template has the sentence). Without it, the routine stops at `validate --release` and leaves everything ready to publish.

Permissions: the task runs with nobody to approve commands. Allow only what is needed in `.claude/settings.local.json` (the `.venv` Python, `node`, `ffmpeg`, the Chrome tools); do not turn off the package's checks. Passwords, CAPTCHAs and two-step verification stop the routine: it records the pending item and moves on.

## Check

After the first run, read the task's report, `episodes/<date>/episode.json` (`distribution_pending`) and Studio.
