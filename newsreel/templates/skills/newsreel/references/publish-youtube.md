# Publishing to YouTube

Two ways, chosen in `platforms.youtube.publish_via`:

| | `browser` (default) | `api` |
|---|---|---|
| How | the agent uses the signed-in Chrome, through the Claude in Chrome extension | `nr publish-youtube`, through the YouTube Data API v3 |
| Needs | only the signed-in browser | a Google Cloud project + an OAuth client |
| A/B test, end screen, pinned comment, Related video | yes | no (they go to `distribution_pending` and are done in the browser) |
| Runs without an open browser | no | yes |

In both, publish only a unit that passed `nr validate --release` and only with authorization (the owner's request or an authorized routine). The user-facing walkthrough is `docs/youtube.md`.

## Through the API

### Set up once
1. In Google Cloud Console, create a project and enable the **YouTube Data API v3**.
2. Configure the OAuth consent screen (External, with your email as a test user) and create an **OAuth client ID of type "Desktop app"**. Download the JSON to `~/.newsreel/client_secret.json` (outside the repository).
3. `pip install -e ".[api]"` in `.venv` (or `-r install/requirements-api.txt`).
4. In `config/channel.json`: `"publish_via": "api"` and, if you like, `api.privacy` (`schedule` schedules at the time in `schedule`; `private` leaves a private draft for you to publish; `public` publishes now).
5. On the first run the browser opens for you to authorize the channel; the token is stored in `~/.newsreel/youtube-token.json`.

**Limits you need to know (check YouTube's current docs):**
- An **unverified** API project (created after 2020-07-28) uploads videos that stay **locked as private** until the project passes YouTube's audit (API audit and compliance form). Until then, use `browser` or `api.privacy: private` and publish from Studio.
- The API has a daily quota (10,000 units by default). An upload costs 1,600 units, captions 400, thumbnail and each playlist 50: about 2,100 per episode. `--dry-run` shows the estimate. An episode + 3 Shorts fits; more needs a quota increase.
- Changing a thumbnail requires a phone-verified channel.

### Send
```
nr publish-youtube episodes/<date>/episode.json --dry-run      (shows the request and quota cost, sends nothing)
nr publish-youtube episodes/<date>/episode.json
nr publish-youtube episodes/<date>/shorts/news-1/short.json
```
The command runs `validate --release`, refuses a unit already uploaded, uploads the video (resumable) and applies title, description, tags, category, language, synthetic content, "not made for kids", schedule and notification (`notify_episode` / `notify_shorts`), thumbnail (episode only), captions and playlists (`platforms.youtube.playlists` takes the `PL...` ID or the exact title). It records `youtube.video_id`, `url`, `scheduled_for` and `published_via` in the manifest. What the API does not do goes to `distribution_pending`: do it in the browser with the sections below.

### Errors
Every API error comes back as `error` with `reason`, `hint` and `retry_later`:
- `quotaExceeded`: the daily quota is used up; it resets at midnight Pacific Time. Nothing was recorded: run the same command later, or publish this one in the browser.
- `rateLimitExceeded`: wait a few minutes and run again.
- `uploadLimitExceeded`: the channel's own upload limit (not the quota); try in 24 h or use the browser.
- If the video was uploaded but a later step failed (e.g. quota ran out at the thumbnail), the video is recorded and the step goes to `distribution_pending` with the reason.
- A dropped connection, a timeout or a 5xx answer during the upload is retried on the same upload session (up to 5 times per chunk, 1 to 16 s apart). If it still fails early in the upload, nothing was created: `retry_later` is true and the queue tries again later. If it fails while the last part was being sent, the stage is `upload_unknown`: the video may be on the channel, the queue sends the job to a person (`NEEDS_CHECK`), and the manifest keeps `youtube.upload_unknown` so the next attempt looks for a video with the same title on the channel before uploading again.
- The scheduled worker (`nr queue-run`) never opens a browser to sign in. When the saved sign-in cannot be renewed, the job comes back with stage `auth` and `needs: reconnect`, waits (tried once an hour, without using up its attempts) and shows in `nr queue-status` until YouTube is connected again in Publishing > Accounts.

## Through the browser

No API or Google Cloud: the agent uses **the person's Chrome**, signed in to the channel, through the Claude in Chrome extension (`mcp__claude-in-chrome__*` tools).

### Before starting

- Open `platforms.youtube.studio_url` and check it is the right channel (name and picture in the corner). Another channel's video opens as "Oops, something went wrong".
- Extension disconnected, browser closed or a password prompt: do not upload; finish the rest and say what is missing.
- Never click a button that opens the system file picker: files go in through the page's input, as below.
- Do not use "Publish anyway": if the rights check is still running, wait.

### Uploading a large file

The extension sends up to ~10 MB per call, so the file goes in parts and is reassembled in the page:

1. `nr split-upload --file <mp4> --name <date>-episode` → keep `sha256` and the `parts` list.
2. On the Studio page, create a temporary input (`javascript_tool`):
   ```js
   window.__parts=[];const i=document.createElement('input');i.type='file';i.id='nr-part';i.setAttribute('aria-label','newsreel part');i.style.cssText='position:fixed;left:0;top:0;width:20px;height:20px;opacity:.01;z-index:99999';i.addEventListener('change',()=>window.__parts.push(...i.files));document.body.appendChild(i);
   ```
3. Find the input (`find` "newsreel part") and send **one part per call, in order**, with `file_upload` (outside `browser_batch`). Do not reload the tab: that erases the parts.
4. Reassemble and check: `window.__f=new File(window.__parts,'<name>.mp4',{type:'video/mp4'})`, compute SHA-256 with `crypto.subtle.digest` and compare with step 1. Different: stop.
5. **Create → Upload videos**, and hand the file to the dialog's input:
   ```js
   const inp=document.querySelector('input[name=Filedata]');const dt=new DataTransfer();dt.items.add(window.__f);inp.files=dt.files;inp.dispatchEvent(new Event('change',{bubbles:true}));
   ```
6. At the end, `nr split-upload --name <same name> --clean`.

### Fill in

- Title and description (`deliverables/...-description.txt`) in the `#textbox` fields: select the content with a `Range` and type; do not use Ctrl+A in an empty field (it may type "a"). Read the field back.
- Thumbnail: variant A (`outputs.thumbnail`), through the thumbnail file input.
- Playlists from `platforms.youtube.playlists`. Under "Show more": altered/synthetic content = **yes**, language, category (`platforms.youtube.category`), tags, "not made for kids".
- **Visibility:** schedule for `schedule.publish_episode_at` on the edition day (focus the time field by script, `focus()` + `select()`, and type). If the time has passed, Public now. Read date and time on screen before confirming.
- **Notifications:** YouTube sends at most 3 notifications per channel every 24 h and may suspend them if the channel publishes many videos at once. Only the episode notifies. In each Short, untick "Publish to subscriptions feed and notify subscribers" and schedule at the `schedule.publish_shorts_at` times.
- Record `youtube.video_id`, `youtube.url`, `youtube.scheduled_for` (or `shorts[]` with `slug`, `video_id`, `url`).

## After the episode upload

1. **Captions:** Details → Subtitles → Upload file → With timing → the `.srt` from `outputs.captions`. First neutralize the native picker: override `HTMLInputElement.prototype.click` so it does not open for `type=file`, and use `file_upload` on the input. Do not use "Edit subtitles" (it opens the automatic transcript).
2. **A/B test:** Details → A/B test → **Title and thumbnail** → for A, B, C, paste the title and upload the matching thumbnail. Check the pairs did not swap. Record `youtube.ab_test` (`mode`, `pairs`) and `nr thumb-published <episode> A B C` (which images are on air). When YouTube declares the winner, `nr thumb-published <episode> --winner B`. Without an A/B test, `nr thumb-published <episode> A` (the API path records it on upload). Without the combined mode: "Thumbnail only" + a note in `distribution_pending`.
3. **End screen:** a Video element with **one chosen video** (`youtube.end_screen.video_id`, the same one the last turn mentions) + Subscribe, in the last 15–20 s.
4. **Pinned comment:** when the video is public, post `youtube.pinned_comment` as the channel and pin it. Scheduled: record it as pending.

## Shorts linked to the episode

Every Short gets the day's episode as **Related video**. A scheduled episode does not appear in the picker until it is public, so this is done the next morning or in step 0 of the next routine (`nr related` lists the pending ones):
1. Open the Short in Studio → Related video → pick the episode **by script inside the selection dialog** (a click by coordinates has picked the wrong video) → Save.
2. Reload and check the title shown; only then record `shorts[i].related_video` with the episode ID.

## Final check

Reload the edit page and check title, description, playlists, thumbnail, captions and visibility. Only then report the link.
