# Publishing to TikTok

The same Shorts, on the TikTok account. Turn it on with `platforms.tiktok.enabled`. Two ways, chosen in `platforms.tiktok.publish_via`:

| | `browser` (default) | `api` (experimental) |
|---|---|---|
| How | TikTok Studio in the signed-in Chrome | `nr publish-tiktok`, official Content Posting API |
| Needs | only the signed-in browser | a TikTok developer app with `video.publish` and a user token |
| Scheduling | yes, in TikTok Studio (up to 10 days ahead) | no: the API posts now; run it at the slot |
| Public posts | yes | only after TikTok audits the app; before that, `SELF_ONLY` on a private account |
| Cover image | yes ("Edit cover" → upload) | a frame of the video (`api.cover_ms`) |

The user-facing walkthrough is `docs/tiktok.md`.

## Checklist for each post

- [ ] The Short passed `nr validate --release` (61–90 s; TikTok only pays videos over 1 minute).
- [ ] Caption ready: `tiktok.caption` in `short.json`, or generated (caption + first source link with UTM + hashtags). 2–4 sentences, no other platform named, at most 2,200 characters.
- [ ] 3–5 hashtags: `platforms.tiktok.hashtags` + 1–3 of the topic (in `tiktok.hashtags`).
- [ ] Cover: `nr cover` output (browser only).
- [ ] **AI-generated content** label on.
- [ ] Slot chosen (below) and checked against posts already scheduled.
- [ ] After posting: `shorts[].tiktok` / `short.json → tiktok` has `scheduled_for`, `url` or `publish_id`, and `caption`; a line in `data/tiktok-posts.jsonl`.

## Times: hypothesis first, data later

Start with `platforms.tiktok.slots_weekday` / `slots_weekend` (the example starts at **19:00**, an evening slot that suits most audiences; adjust to your country's habits). Check posts already scheduled before choosing. Rotate times across topics (the same topic is not always at the same time), or time and topic get mixed up. Log each post in `data/tiktok-posts.jsonl` and decide only after at least 3 posts per time ([metrics.md](metrics.md)).

A new account has an initial distribution ceiling whatever the time: draw no conclusion from the first weeks.

## Monetization (check in the app; rules change)

TikTok's rewards program pays only videos **over 1 minute**, original, on an eligible personal account, with minimum followers and views in the last 30 days. That is why Shorts are 61–90 s from day one: the back catalog counts when the account qualifies.

## Through the browser

1. Parts of 9 MB reassembled in the page, as on YouTube ([publish-youtube.md](publish-youtube.md) §Uploading a large file), handed to the upload page's `input[accept="video/*"]`. Never open the native picker.
2. Caption in the `[contenteditable=true]` field: type each hashtag and press Esc to close the suggestion (the first hashtag sometimes vanishes: read the field back).
3. "Edit cover" → "Upload cover" with the Short's cover (neutralize the native picker first, as with YouTube captions).
4. "Show more" → turn on **AI-generated content**.
5. **Schedule** at a slot. Time picker: scroll the item into view and click the number. Read date and time on screen before scheduling. Final button: **Schedule**.
6. The Posts list may take ~30 s to show it: reload before deciding it failed. Record it as in the checklist.

## Through the API (experimental)

Set up once:
1. Create an app on TikTok for Developers, add the **Content Posting API** product and the `video.publish` scope.
2. Authorize your account through TikTok's OAuth (Login Kit) and save the user access token **outside the repository**: environment variable `NEWSREEL_TIKTOK_TOKEN`, or `~/.newsreel/tiktok-token.json` as `{"access_token": "..."}` (path in `platforms.tiktok.api.token`). Tokens expire: refresh them through the same OAuth flow.
3. Until TikTok audits the app, set the account to private and keep `api.privacy: SELF_ONLY`.

Send:
```
nr publish-tiktok episodes/<date>/shorts/news-1/short.json            (dry run: shows the request, sends nothing)
nr publish-tiktok episodes/<date>/shorts/news-1/short.json --send     (posts now)
```
It runs `validate --release`, refuses a Short already posted, checks the privacy levels the account allows (`creator_info`), uploads in chunks (`video/init` + PUT) and polls the status until `PUBLISH_COMPLETE`. Errors come back with a `hint`: `spam_risk_too_many_posts` (daily cap), `rate_limit_exceeded` (wait a minute), `unaudited_client_can_only_post_to_private_accounts`, `access_token_invalid`. To post at 19:00, create a scheduled task for 19:00 that runs the `--send` command ([scheduling.md](scheduling.md)).
