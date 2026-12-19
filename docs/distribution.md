# Distribution: Threads, Instagram, Facebook, Bluesky, X and LinkedIn

Besides YouTube and TikTok, Newsreel posts each Short on six more platforms, always through the platform's **official API** with a developer app that belongs to the channel (`newsreel/social/`). No browser automation and no account passwords.

| Platform | What goes out | Text | Link | AI label | Needs |
|---|---|---|---|---|---|
| Threads | the Short (up to 5 min) | 500 characters | in the text | `is_made_with_ai` | the video at a public URL (`distribution.public_video_base`) |
| Instagram | the Short as a Reel, shared to the feed | 2,200 characters | none (captions are not clickable; `platforms.instagram.link_note` adds a line such as "link in bio") | `is_ai_generated` | a professional (Business or Creator) account linked to a Facebook Page |
| Facebook | a 3–90 s teaser as a Page Reel | free | in the text | `is_ai_generated` | a Facebook Page |
| Bluesky | the Short (up to 3 min, 100 MB) | 300 graphemes | in the text, as a link facet | none in the API | an app password and a verified email |
| X | the Short (`platforms.x.max_seconds`, 140 s by default) | 280 weighted characters | **in a reply**, not in the post | none in the API | pay-per-use API credit |
| LinkedIn | the Short on the personal profile | 3,000 characters | in the text | none in the API | a member token with `w_member_social` |

TikTok's `is_aigc` and YouTube's altered-content flag come from the same metadata.

## The AI label (#73)

`ai_generated` in the Short's manifest wins, then the episode's, then `distribution.ai_generated` (default `true`). Every publisher sets the platform's own field from it where the API has one (table above). Turning it off for a channel is a decision for the channel owner: platforms require the label for realistic synthetic media.

## Links and UTM (#74)

The link is the full episode on YouTube once it is published, else the Short's first source. Each platform gets `utm_source=<platform>`, `utm_medium=social` (`distribution.utm_medium`) and `utm_campaign=<coverage date>`, so traffic per platform can be compared. A link that is already short (`links.short_domain`) is kept as it is.

To write a platform's text yourself, put it in the Short's manifest: `"bluesky": {"text": "..."}`. It is checked against the platform's limit and never cut.

## Choosing platforms and times per channel (#99)

Each channel (each `config/channel.json`) chooses its own platforms and times:

```json
"platforms": {
  "bluesky":  {"enabled": true, "slots": ["19:30"]},
  "linkedin": {"enabled": true, "slots": ["08:30"]},
  "x":        {"enabled": false}
}
```

`slots` are HH:MM in the channel's time zone; a platform without slots uses `schedule.publish_shorts_at`. The n-th Short of the day takes the n-th slot. `newsreel queue-plan <short.json>` queues the Short on every enabled platform (and TikTok when `platforms.tiktok.publish_via` is `api`) at its slot; `newsreel queue-run` publishes what is due, with the queue's retry and never-twice rules (`newsreel/pubqueue.py`). Queueing is the owner's authorization for that unit and platform.

## Connecting an account

In the app, **Social networks › Accounts › Connect** signs in on the platform's own page with OAuth: X and LinkedIn (like TikTok) answer straight to the app on `http://127.0.0.1:8765/callback`, and YouTube on a free local port picked for each sign-in; Threads, Instagram and Facebook answer to the project's https page (`docs/oauth/callback.html` on GitHub Pages), which hands the answer to the same local address, and one Meta sign-in fills the Facebook Page and the Instagram account linked to it. Bluesky takes an app password. Connect uses the project's official apps (public IDs in `newsreel/official_apps.json`; Meta and Threads trade the code through the `broker/` Cloudflare Worker, so no secret ships in the app); your own developer app or a pasted token are advanced options. The token lands in the vault. The permissions each sign-in asks for are explained in the [privacy policy](https://newsreel.iahoje.news/privacy.html); the app's guide is [desktop-app.md](desktop-app.md).

The manual path still works, for servers and the web wizard: in the setup wizard, step **Publishing accounts**, paste the token and press **Connect**. Newsreel saves it in the vault (environment variable, system keyring or `~/.newsreel/<platform>-token.json`, never in the repository), asks the platform who it belongs to and turns the platform on for the channel. Nothing is posted. From the command line: `newsreel social-check <platform>`.

Tokens can also come from `NEWSREEL_<PLATFORM>_TOKEN` (the JSON below, or just the access token).

### threads

1. In Meta for Developers, create an app with the **Threads** use case; add yourself as a Threads tester.
2. Permissions: `threads_basic`, `threads_content_publish`. Generate a long-lived token (60 days).
3. Secret: `{"access_token": "...", "user_id": "..."}`.
4. Threads downloads the video from a public address: sync the Shorts to a public bucket or site and set `distribution.public_video_base` (the path under `episodes/` is kept).

### instagram

1. The Instagram account must be professional and linked to a Facebook Page. Create a Meta app with **Facebook Login for Business**; an app used only by the account's own admins needs no App Review.
2. Permissions: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`.
3. Secret: `{"access_token": "...", "ig_user_id": "..."}`. The video is uploaded from this computer (resumable upload), no public URL needed. Limit: 100 API posts per 24 hours.

### facebook

1. Same Meta app; get a **Page** access token with `pages_manage_posts`, `pages_read_engagement`, `pages_show_list`.
2. Secret: `{"page_token": "...", "page_id": "..."}`. Reels must be 3–90 s; the Short is the teaser and the text links to the full episode. Limit: 30 Reels per 24 hours.
3. No Page? Leave it off and note why in the issue.

### bluesky

1. In Bluesky: Settings → Privacy and security → **App passwords** → add one. Never use the account password (Newsreel refuses anything that is not `xxxx-xxxx-xxxx-xxxx`).
2. Secret: `{"handle": "channel.bsky.social", "app_password": "xxxx-xxxx-xxxx-xxxx"}` (`"pds"` only for a self-hosted server).
3. Video needs a verified email on the account.

### x

1. In the X developer console, create a project and app with **Read and write** permission and add API credit (pay-per-use).
2. Authorize with OAuth 2.0 (PKCE) for scopes `tweet.read tweet.write users.read media.write offline.access`.
3. Secret: `{"access_token": "...", "refresh_token": "..."}`.
4. Cost: every call is billed. The manifest records `x.write_calls` per post; compare the month's total with the console's usage page and record it in the issue (#70).

### linkedin

1. Create a LinkedIn app with the products **Share on LinkedIn** and **Sign In with LinkedIn using OpenID Connect**.
2. Authorize scopes `openid profile w_member_social`. Tokens last 60 days.
3. Secret: `{"access_token": "..."}`; the wizard fills `person_urn` from the token. `platforms.linkedin.api.version` is the `LinkedIn-Version` header (YYYYMM); LinkedIn retires versions after about a year.

## Commands

| Command | What it does |
|---|---|
| `newsreel publish-social <platform> <short.json>` | dry run: shows the exact text, link, AI label and video |
| `newsreel publish-social <platform> <short.json> --send` | posts (refused in staging, without `validate --release`, or if already posted) |
| `newsreel social-check <platform>` | who the saved token belongs to |
| `newsreel queue-plan <short.json>` | queues the Short on every enabled platform at its slot |
| `newsreel secrets-status` | expiry of every token, alert 7 days before |

The result goes into the Short's manifest under the platform's name: `post_id`, `url`, `text`, `ai_generated`, `published_at`. When a platform is down, see [distribution-runbook.md](distribution-runbook.md).

## Measuring and deciding (#74)

Each new platform runs for 30 days and is then kept or dropped with numbers, using the experiment registry ([experiment-log.md](experiment-log.md)). Suggested table:

| Platform | Posts | Median views at 7 days | Clicks to the episode (UTM) | Minutes per day to run | Cost per month | Decision |
|---|---|---|---|---|---|---|

Drop a platform that, after 30 days, brings fewer clicks to the episode than the time and money it costs. Keep the decision and its numbers in the issue.

## Third-party scheduler fallback (#72)

When a platform app is not approved yet, or a network is not worth a publisher of its own, an opt-in adapter can hand posts to Buffer or Metricool instead (`newsreel scheduler-plan`, dry run unless `--send`). It is off by default and priced per channel, so its cost is recorded per channel (`scheduler-cost`, `scheduler-cost-report`). The decision record — cost shape vs engineering, AI-label verification, when to use it — is in [scheduler-decision.md](scheduler-decision.md).
