# Channel configuration

Everything about your channel lives in `config/channel.json` (not committed). Anything you leave out comes from `config/channel.example.json`. Changing something here needs no code change.

## Fields

| Block | Field | What it does |
|---|---|---|
| `channel` | `name`, `handle` | channel name on screen, at the end of Shorts and in the history; `handle` is the one drawn on screen |
| | `handles` | optional, one `@name` per network when they differ (`{"youtube": "@iahoje", "tiktok": "@ia.hoje"}`); the welcome screen fills it and uses the YouTube one (else the first) as `handle` |
| | `promise` | the channel's promise, one or two sentences; guides story choice, title and script (the voice sample reads only its first sentence) |
| | **`language`** | **delivery language** (`en-US`, `pt-BR`, ...): script, captions, transcription, on-screen labels, description and article. Needs a file in `newsreel/locales/` ([languages.md](languages.md)) |
| | `timezone` | time zone of the coverage day and of the schedule |
| | `audience` | who the script talks to (a short paragraph is fine) |
| `host` | `name`, `role`, `tone` | the narrator. It narrates and explains; it is not an expert and does not test products |
| `voice` | `reference_wav`, `speed`, `cfg`, `steps`, `pause_ms` | voice ([voice.md](voice.md)) |
| | `pronunciations` | `{"spelling": "how to say it"}`; replaced only in the synthesis input, the caption keeps the right spelling |
| `brand` | `logo` | logo SVG (transparent background, light color). Empty = channel name as text |
| | `colors` | 9 colors: background, surface, primary, accent, highlight, good, bad, text, soft text |
| | `fonts.display`, `fonts.body` | families with a `.ttf` file in `brand/fonts/` (file name starts with the family) |
| | `look` | `standard` (default) or `minimal`: near-black field, hairlines instead of cards, a small label at the top, no disc (set by the built-in style "Minimal"; [scenes.md](scenes.md) §Diagrams) |
| | `follow_line` | closing line of the Shorts, shown over their last sentence (on the end card with `shorts.end_card`). Empty = the locale's default. Never name a platform: the same Short goes to several |
| | `music` | optional track (a file you are licensed to use); plays low and ducks under speech |
| `editorial` | `max_duration_seconds` | episode cap |
| | `min_words` | word floor per story (`lead`, `news`, `repo`, `special`) |
| | `title_chars`, `thumbnail_max_words` | limits for the title and the thumbnail text |
| | `thumbnail_set` | `hook` (default): the 3 thumbnails come from the cold open (paradox words, a big number, the evidence frame); `classic`: subject, then number, versus or question |
| | `title_proof` | the title and cover proofs of the first 5 seconds (references/packaging.md): `auto` (default) warns when the channel publishes without a person and otherwise waits for one, who fixes or accepts the edition; `warn`: listed under `warnings`; `block`: they fail `nr validate` and `nr package` |
| | `forbidden_closings` | sign-off phrases the validator fails. Empty = the locale's list |
| | `legal_notice` | AI-use notice: the episode's last turn and the end of the description. Empty = the locale's text |
| | `repo_segment` | turns on the daily trending-repository segment |
| `shorts` | `min_seconds`, `max_seconds` | Short length (TikTok only pays videos over 1 min), narration plus the tail after the last word |
| | `end_card` | `true` ends the Shorts on the logo card; `false` (default) loops back to the opening |
| | `progress_cue` | `true` shows a progress bar (or step segments) in the Shorts; default `false` (an experiment) |
| `links` | `shortener`, `short_domain` | `none` or the name of the shortener you use in the browser, and its domain |
| | `utm_source` | added to every link that leaves the channel |
| `schedule` | times | production (night before), episode and Shorts publishing |
| | `days` | weekdays that get an episode (default: every day) |
| | `produce_mode` | `fixed` (produce at `produce_at`), `before` (`hours_before` the episode's publishing time; `produce_at` is derived) or `batch` (`batch_ahead` episodes made ahead, each waiting for approval) |
| | `approve_before_publishing` | when true (default), a finished episode waits in the approval queue until the owner approves it; when false, it is queued at the channel's times only if the fact check of its final script passed (a check that could not run, or a script changed after it, waits for the owner). It also sets what the new edit checks do with `auto` (`video.check.release`, `video.rhythm.check`, `editorial.title_proof`): warn and go on when false, wait for the owner when true |
| `platforms` | `youtube`, `tiktok`, `substack`, `directories` | turns each platform on, how it publishes (`publish_via`), category, playlists, times, RSS feed and podcast directory pages |
| `video` | `min_scene_types_*`, `burn_captions_episode`, `check`, `vision`, `learn_from_retention`, `retention`, `motion_blur`, `camera`, `camera_quality`, `evidence_per_story`, `evidence_blur` | minimum scene kinds of a script without a shot list (a directed edit varies sizes, compositions and modes instead: [scenes.md](scenes.md) §Rules the build checks); burned-in captions in the episode; the edit check's thresholds and whether it blocks the release (`check.release`: auto, the default, warns when publishing needs no person and otherwise waits for one; block, warn or off; [scenes.md](scenes.md) §Inspection); `vision: false` turns the local vision models off (official photos keep the flat look); `learn_from_retention` (`suggest`, default / `apply` / `off`) and `retention` (minimums of the retention-by-shot table) in [metrics.md](metrics.md) §Retention by shot; `motion_blur`: HyperFrames' render-time motion blur instead of the scenes' own smear (off: it costs render time); `camera` (default true) and `camera_quality` (`full` / `lite`: no blur, for slow machines): the camera over the stage ([scenes.md](scenes.md) §Stage and camera); `evidence_per_story`: how many evidence shots (the official page with the quote highlighted) a story may get, 1 by default, 0 turns them off; `evidence_blur`: names of private people (or any text) blurred in every captured page ([scenes.md](scenes.md) §Evidence shots) |

## Accounts and logins

Browser publishing happens in **the person's Chrome**, with the Claude in Chrome extension, on accounts already signed in. The agent never types a password or solves a CAPTCHA.

1. Install the Claude in Chrome extension and connect it to Claude Code.
2. Sign in to YouTube Studio (on the right channel), TikTok Studio and your Substack, if you use them.
3. For Shorts to link to the episode, the channel needs YouTube's intermediate features (phone verification).
4. Create the playlists on YouTube and put their exact names in `platforms.youtube.playlists`.

API publishing (optional) needs credentials you create yourself and keep outside the repository: [publish-youtube.md](publish-youtube.md) §API, [publish-tiktok.md](publish-tiktok.md) §API.

## Identity

- Palette: pick a dark background and two vivid colors (primary and accent) with good contrast against the text. The scene engine derives the in-between tones.
- Fonts: any free `.ttf` (Google Fonts, OFL license) that covers the delivery language's characters. One for headlines (heavy; condensed helps) and one for text.
- Thumbnail: no logo; leave the bottom-right corner free (YouTube puts the duration there).
