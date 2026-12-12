# Publishing to TikTok

The day's Shorts also go to TikTok. Turn it on with `platforms.tiktok.enabled: true` and choose `platforms.tiktok.publish_via`:

- **`browser`** (default): the agent uploads and **schedules** in TikTok Studio on your signed-in Chrome, with your cover image.
- **`api`** (experimental): `newsreel publish-tiktok` posts through TikTok's official **Content Posting API**.

## Why the browser is the default

The Content Posting API needs a developer app with the `video.publish` scope, and **until TikTok audits the app, it can only post as private (`SELF_ONLY`) to an account set to private**. It also has no scheduling field: it posts at the moment you run it. The browser has neither limit. Use the API when your app is audited, or to test the flow privately.

## Every post

- Video: the Short's MP4 (61–90 s; TikTok's rewards program pays only videos over 1 minute).
- Caption: 2–4 sentences + the main source link (with `utm_source`) + 3–5 hashtags, at most 2,200 characters. Write it in `short.json → tiktok.caption`, or let newsreel build it from `caption`, the first source and `platforms.tiktok.hashtags` + `tiktok.hashtags`.
- Do not name another platform in the caption.
- The **AI-generated content** label on (the API sends `is_aigc: true`).
- Cover: the `nr cover` image (browser); the API uses a frame of the video (`api.cover_ms`).

## Times

Start with `platforms.tiktok.slots_weekday` / `slots_weekend` — the example config starts at **19:00** — and treat them as a hypothesis. Rotate times across topics, log each post in `data/tiktok-posts.jsonl` and change a slot only after at least 3 posts in it. A new account has a distribution ceiling for its first weeks whatever the time.

## API setup (experimental)

1. On TikTok for Developers, create an app, add **Content Posting API** and the `video.publish` scope.
2. Authorize your account with TikTok's OAuth (Login Kit) and save the **user access token outside the repository**: `export NEWSREEL_TIKTOK_TOKEN=...`, or `~/.newsreel/tiktok-token.json` containing `{"access_token": "...", "refresh_token": "...", "expires_at": "...", "refresh_expires_at": "..."}`. With the refresh token and the app's `client_key`/`client_secret` (`NEWSREEL_TIKTOK_CLIENT_KEY`/`NEWSREEL_TIKTOK_CLIENT_SECRET` or `~/.newsreel/tiktok-app.json`), newsreel renews the 24-hour access token by itself and alerts 7 days before the refresh token (365 days) runs out ([secrets.md](secrets.md)). It never asks for a password.
3. Until the app is audited: set the TikTok account to private and keep `platforms.tiktok.api.privacy: SELF_ONLY`.

```bash
newsreel publish-tiktok episodes/2026-12-07/shorts/news-1/short.json           # dry run: shows the request, sends nothing
newsreel publish-tiktok episodes/2026-12-07/shorts/news-1/short.json --send    # posts now
```
It validates the Short, refuses one already posted, checks the privacy levels your account allows, uploads in chunks and waits for `PUBLISH_COMPLETE`, then writes `tiktok.publish_id` and `status` to `short.json`. To post at 19:00, schedule a task for 19:00 that runs the `--send` command.

| Error | What to do |
|---|---|
| `spam_risk_too_many_posts` | daily post cap reached: post tomorrow or in the browser |
| `rate_limit_exceeded` | wait a minute and run again |
| `unaudited_client_can_only_post_to_private_accounts` | use `SELF_ONLY` on a private account, or the browser |
| `access_token_invalid`, `scope_not_authorized` | authorize again with `video.publish` |
| `scope_not_authorized` on `video/list` (`channel-import`) | authorize again adding the `video.list` scope (Display API) |
| `privacy_level_option_mismatch` | pick a privacy level your account allows |

Tests (`tests/test_tiktok_api.py`) run the whole flow against a fake transport, so the API path is covered without credentials.

## Metrics (Display API)

`newsreel metrics-collect --platform tiktok` reads views, likes, comments and shares of each posted video with the Display API (`POST /v2/video/query/`, up to 20 ids per call). Add the **Display API** product and the `video.list` scope to the app and authorize it (the same token file or `NEWSREEL_TIKTOK_TOKEN`). The video id comes from `tiktok.post_ids` (API posts) or from the `/video/<id>` in `tiktok.url` (browser posts). If the API is not available, the weekly fallback is to read TikTok Studio once a week and record `newsreel metrics-manual tiktok <id> --window tiktok_7d --set views=... likes=...`.
