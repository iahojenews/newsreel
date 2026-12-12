# Runbook: when a platform's API fails

The daily routine never blocks on one platform. If a post fails, the queue says why (`newsreel queue-status`): temporary errors (rate limit, 5xx) are retried by itself; permanent ones (token, permission, rejected file) and NEEDS_CHECK jobs need a person. Each manual procedure below takes under 15 minutes.

## First, for every platform

1. `newsreel queue-status`: read `last_error` of the job.
2. Is it already posted? Open the profile. If the post is there: `newsreel queue-resolve <id> --published <post id>`. Never post twice.
3. Token expired or revoked (`190`, `401`, `AuthenticationRequired`): reconnect the account in the setup wizard, then `newsreel queue-resolve <id> --not-published` and `newsreel queue-run`.
4. The platform is down (status page, 5xx for more than an hour): post by hand as below and record the post id with `queue-resolve --published`.

The video and the text are in the Short's folder: `<slug>.mp4` and the dry run's text (`newsreel publish-social <platform> <short.json>`).

## Manual post, per platform

| Platform | By hand (phone or browser) | Status page |
|---|---|---|
| Threads | Threads app → New thread → attach the video → paste the dry-run text → Post. Turn on the AI label (… → AI info). | metastatus.com |
| Instagram | Instagram app → + → Reel → pick the video → paste the caption → Advanced settings → **AI label** on → Share. | metastatus.com |
| Facebook | Page → Reel → upload the video → paste the text → AI label on → Publish. | metastatus.com |
| Bluesky | bsky.app → New post → video → paste the text (300 graphemes) → Post. | status.bsky.app |
| X | x.com → Post → video → paste the text **without the link** → Post → reply to it with the link line from the dry run. | api.x.com status / developer console |
| LinkedIn | linkedin.com → Start a post → Video → paste the text → Post. | linkedin-status.com |
| TikTok | references/publish-tiktok.md (browser flow) | — |
| YouTube | references/publish-youtube.md (Studio) | — |

After a manual post, record it: `newsreel queue-resolve <id> --published <post id or URL>` so the queue and the metrics know about it.

## When to stop trying

- Same permanent error two days in a row: turn the platform off (`platforms.<name>.enabled: false`) and open an issue with the error; the rest of the channel keeps publishing.
- X spends more than its monthly budget: turn it off and record the cost (#70).
