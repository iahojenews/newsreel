# Publishing to YouTube

Choose in `config/channel.json` → `platforms.youtube.publish_via`:

- **`browser`** (default): the agent fills YouTube Studio in your signed-in Chrome. It can do everything, including the A/B test, end screen, pinned comment and the Shorts' "Related video".
- **`api`**: `newsreel publish-youtube` uploads through the YouTube Data API v3, with no browser open. The four items above stay as `distribution_pending` for the browser, because the API does not offer them.

## What gets set, and from where

| Setting | Source | Episode | Short |
|---|---|---|---|
| Title | `youtube.title` (episode) / `title` (Short) | yes | yes |
| Description | `deliverables/...-description.txt` (`nr description`) | yes | yes |
| Category | `platforms.youtube.category` (name or ID: `Science & Technology` = 28, `Education` = 27) | yes | yes |
| Language | the unit's `language` or `channel.language` | yes | yes |
| Synthetic content | `platforms.youtube.altered_content` (default `true`) | yes | yes |
| Made for kids | `platforms.youtube.made_for_kids` (default `false`) | yes | yes |
| Schedule | `schedule.publish_episode_at` / `schedule.publish_shorts_at[i]` on `publication_date`, in `channel.timezone`; if it already passed, public now | yes | yes |
| Notify subscribers | `notify_episode` (default `true`) / `notify_shorts` (default `false`) | yes | yes |
| Thumbnail | `outputs.thumbnail` (variant A) | yes | the Short's frame |
| Captions | `outputs.captions` (.srt) | yes | yes |
| Playlists | `platforms.youtube.playlists.episode` / `.shorts` (+ `.repo_short` for the `github` Short) | yes | yes |

Why only the episode notifies: YouTube sends at most 3 notifications per channel every 24 hours and may suspend them for channels that publish many videos at once.

## API setup (once)

1. In Google Cloud Console, create a project and enable **YouTube Data API v3**.
2. OAuth consent screen: External, add your Google account as a test user. Create an **OAuth client ID → Desktop app** and download the JSON to `~/.newsreel/client_secret.json`. Never put it in the repository.
3. Install the extra: `.venv/bin/pip install -e ".[api]"`.
4. Set `"publish_via": "api"` and choose `api.privacy`: `schedule` (default), `private` (a private draft you publish yourself) or `public` (now).
5. The first run opens the browser to authorize the channel; the token is saved to `~/.newsreel/youtube-token.json`.

**Before relying on it:** a Google Cloud project YouTube has not audited uploads videos that stay **private** (projects created after 2020-07-28). Request the audit (YouTube API Services audit form) or keep `api.privacy: private` and publish from Studio. Thumbnails need a phone-verified channel.

## Upload

```bash
newsreel publish-youtube episodes/2026-12-07/episode.json --dry-run    # shows the request and quota cost
newsreel publish-youtube episodes/2026-12-07/episode.json
newsreel publish-youtube episodes/2026-12-07/shorts/news-1/short.json
```
The command runs `validate --release` first, refuses a unit that already has a `video_id`, uploads with a resumable upload, applies the settings above and writes `youtube.video_id`, `url`, `scheduled_for` and `published_via` to the manifest.

## Metrics (YouTube Analytics API)

`newsreel metrics-collect` reads each published video's numbers in fixed windows (48 h and 7 days for the episode; 24 h, 48 h and 7 days for Shorts) with the YouTube Analytics API v2. Enable **YouTube Analytics API** in the same Google Cloud project; the first run opens the browser to authorize the read-only scope `yt-analytics.readonly`, and the token is saved to `platforms.youtube.api.analytics_token` (default `~/.newsreel/youtube-analytics-token.json`), separate from the upload token. Impressions and impressions CTR are not in the Analytics API: read them in Studio in the same window and record them with `newsreel metrics-manual youtube <video> --set impressions=... impressions_ctr=...`. Details: [metrics guide](../.claude/skills/newsreel/references/metrics.md).

## Quota

The default project quota is **10,000 units per day**. Approximate costs (check Google's current table): upload 1,600, captions 400, thumbnail 50, each playlist insert 50. An episode with everything is ~2,100 units; a Short ~2,050. That is 4 uploads a day at the default quota. `--dry-run` prints `quota_estimate`.

When something fails, the command returns a readable `error`:

| `reason` | Meaning | What to do |
|---|---|---|
| `quotaExceeded` | the project's daily quota is used up | run the same command after midnight Pacific Time, or publish in the browser; nothing was recorded |
| `rateLimitExceeded` | too many requests in a short time | wait a few minutes and run again |
| `uploadLimitExceeded` | the channel's own upload limit | try in 24 h or use the browser |
| `forbidden`, `authError` | wrong channel or expired token | delete `~/.newsreel/youtube-token.json` and authorize again |
| 5xx | temporary YouTube error | run again in a few minutes |

If the video was uploaded but a later step failed (say, the quota ran out at the thumbnail), the video is kept and recorded, and the failed step goes to `distribution_pending` with its reason, so you finish it in the browser or the next day.

## After upload, in the browser

A/B test (Title and thumbnail, 3 pairs), end screen pointing to one related video, pinned comment once public, and each Short's "Related video" the next morning (`newsreel related` lists the pending ones). The agent's procedure is in [publish-youtube.md](../.claude/skills/newsreel/references/publish-youtube.md).
