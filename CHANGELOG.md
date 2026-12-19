# Changelog

All notable changes to this project are documented here, and the project uses [Semantic Versioning](https://semver.org/). While in 0.x, a minor version may change file formats or commands; the notes say how to migrate.

From 0.3.7 on, [release-please](https://github.com/googleapis/release-please) writes each version from the titles of the pull requests it contains (New features, Bug fixes, Performance, Security, Dependencies); see [docs/branching.md](docs/branching.md). Earlier versions follow [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) (Added, Changed, Deprecated, Removed, Fixed, Security).

## [0.5.1](https://github.com/iahojenews/newsreel/compare/v0.5.0...v0.5.1) (2026-12-19)


### Dependencies

* update google-auth-httplib2 requirement from &gt;=0.2 to &gt;=0.4.4 ([#228](https://github.com/iahojenews/newsreel/issues/228)) ([1a40e96](https://github.com/iahojenews/newsreel/commit/1a40e96601e118553fac0cb9a5ebf3082ff67346))
* update httpx requirement from &gt;=0.27 to &gt;=0.29.0 ([#227](https://github.com/iahojenews/newsreel/issues/227)) ([f5a02ee](https://github.com/iahojenews/newsreel/commit/f5a02ee310dd6aa87976e826304cd6e217c2d520))
* update pytest requirement from &gt;=8 to &gt;=9.2.0 ([#226](https://github.com/iahojenews/newsreel/issues/226)) ([cadb400](https://github.com/iahojenews/newsreel/commit/cadb400c391bb058ac6e66415bf58dcd6c491193))

## [0.5.0](https://github.com/iahojenews/newsreel/compare/v0.4.0...v0.5.0) (2026-12-19)


### New features

* 3D scenes drawn with three.js (spin, columns, swarm) in the edit's look ([#225](https://github.com/iahojenews/newsreel/issues/225)) ([cb19f3a](https://github.com/iahojenews/newsreel/commit/cb19f3ab89750bfe2db5d8b014e4ba4bf76587eb))
* **check:** edit check measures the rendered video for motion, sameness and legibility before release ([#212](https://github.com/iahojenews/newsreel/issues/212)) ([e953702](https://github.com/iahojenews/newsreel/commit/e953702d02246cfc3a89b79ed7fb643141129b31))
* **check:** new checks warn when publishing is automatic and wait for a person otherwise ([#223](https://github.com/iahojenews/newsreel/issues/223)) ([d24b9cf](https://github.com/iahojenews/newsreel/commit/d24b9cfceb41abc567d675ae7c619d4ede326890))
* **check:** reference profile measures videos you admire and sets the edit targets from them ([#220](https://github.com/iahojenews/newsreel/issues/220)) ([c98601b](https://github.com/iahojenews/newsreel/commit/c98601b4cb7cc017c85e6de1e7bfacec16a95086))
* **director:** a shot list per story: the subject stays on screen, shot sizes change and long turns get 2-3 shots ([#218](https://github.com/iahojenews/newsreel/issues/218)) ([c787879](https://github.com/iahojenews/newsreel/commit/c7878793415e647fdc1c406bbe94b9338fafa7e5))
* **edit:** meaningful cuts, depth and texture, evidence shots, diagrams and thumbnail variants (batch 4 of [#193](https://github.com/iahojenews/newsreel/issues/193)) ([#222](https://github.com/iahojenews/newsreel/issues/222)) ([5498987](https://github.com/iahojenews/newsreel/commit/54989873a9c0632c223f5e2e81adcdd916cdc1a9))
* **edit:** Shorts for the feed, kinetic type, pacing arc and one camera (batch 3 of [#193](https://github.com/iahojenews/newsreel/issues/193)) ([#221](https://github.com/iahojenews/newsreel/issues/221)) ([07c82ce](https://github.com/iahojenews/newsreel/commit/07c82ce620620265e337f336ee3595d79835c7c7))
* **hook:** the first seconds show the strongest fact; the logo becomes a short sting ([#208](https://github.com/iahojenews/newsreel/issues/208)) ([15da534](https://github.com/iahojenews/newsreel/commit/15da53451313866b7d35bd86b700315c3bcf9a61))
* **media:** local vision models give official photos depth, a cutout hero and face-aware framing ([#213](https://github.com/iahojenews/newsreel/issues/213)) ([b0a7cf9](https://github.com/iahojenews/newsreel/commit/b0a7cf9ae735543db335bf7401c8d226f422e4b5))
* **metrics:** retention by shot shows where viewers left and which shot was on screen ([#219](https://github.com/iahojenews/newsreel/issues/219)) ([1ce48b8](https://github.com/iahojenews/newsreel/commit/1ce48b8e79b5ee88fee9eafdae550d7d6b17daf1))
* **motion:** scenes move with a motion language (eases, anticipation, overlap, follow-through) ([#214](https://github.com/iahojenews/newsreel/issues/214)) ([5f9c3b0](https://github.com/iahojenews/newsreel/commit/5f9c3b0395cf2824ee8d0c37dc245e2a431ef76f))
* **sound:** layered stereo effects, risers before reveals and music that follows the edit ([#207](https://github.com/iahojenews/newsreel/issues/207)) ([6b4ffbe](https://github.com/iahojenews/newsreel/commit/6b4ffbef33af22f4dc10bfc0262520942bbf7b8f))


### Bug fixes

* **photos:** download official photos and videos whole, never cut at 3 MB ([#211](https://github.com/iahojenews/newsreel/issues/211)) ([c92c039](https://github.com/iahojenews/newsreel/commit/c92c039d87d12568954779b625de72b4ed93d8c3))
* **queue:** a lock left by a dead queue worker no longer stops scheduled publishing ([#224](https://github.com/iahojenews/newsreel/issues/224)) ([2063d42](https://github.com/iahojenews/newsreel/commit/2063d42757ec37a8a1cf2d12cfea02f7a90b561a))
* **queue:** keep jobs queued or cancelled while the worker publishes ([#204](https://github.com/iahojenews/newsreel/issues/204)) ([e8e7e64](https://github.com/iahojenews/newsreel/commit/e8e7e648d5f56ee5b8722ee8a73a6c32cb1232cd))
* **scheduler:** keep the video when a Buffer post also has a link ([#217](https://github.com/iahojenews/newsreel/issues/217)) ([30375f3](https://github.com/iahojenews/newsreel/commit/30375f38735868c34c9e1d4345d461fa1f86a5c0))
* tighten official sources, research fetching, updates, sign-in, token files and installs ([#215](https://github.com/iahojenews/newsreel/issues/215)) ([0aefafd](https://github.com/iahojenews/newsreel/commit/0aefafd1428d0a0a5444e9b9d47744bd1d90b70e))
* tighten the writing agent, channel templates and the fact-check gate ([#210](https://github.com/iahojenews/newsreel/issues/210)) ([6579a29](https://github.com/iahojenews/newsreel/commit/6579a2922b9e1afd0279418c95fc9db6d7cd0d31))
* **update:** undo an in-place update when its package step fails ([#216](https://github.com/iahojenews/newsreel/issues/216)) ([6ebefc8](https://github.com/iahojenews/newsreel/commit/6ebefc83b49a536d53ada062d238b13302d1eccd))
* upgrade HyperFrames to 0.10.49 and flag a stale engine after an app update ([#206](https://github.com/iahojenews/newsreel/issues/206)) ([b9d98f0](https://github.com/iahojenews/newsreel/commit/b9d98f03155525b6d574344e42bc762f4d859da8))
* **youtube:** retry network errors during upload and never open a browser sign-in from the queue ([#209](https://github.com/iahojenews/newsreel/issues/209)) ([776f8df](https://github.com/iahojenews/newsreel/commit/776f8dfdb0b83ecf3e6e15abb0b7129e8a8613d8))


### Dependencies

* update fastapi requirement from &gt;=0.115 to &gt;=0.162.5 ([#176](https://github.com/iahojenews/newsreel/issues/176)) ([992d4f3](https://github.com/iahojenews/newsreel/commit/992d4f3f4034e8a605deeaa63b970ca26bf29fa5))
* update pywebview requirement from &gt;=5.0 to &gt;=6.2.1 ([#174](https://github.com/iahojenews/newsreel/issues/174)) ([c8363f1](https://github.com/iahojenews/newsreel/commit/c8363f1ffc57146c8042df8a686b4366b52598d5))
* update trafilatura requirement from &gt;=2.0 to &gt;=2.4.0 ([#175](https://github.com/iahojenews/newsreel/issues/175)) ([9bdd7d3](https://github.com/iahojenews/newsreel/commit/9bdd7d3e03f963ea0ca98df186f1bf57c47a30ba))

## [0.4.0](https://github.com/iahojenews/newsreel/compare/v0.3.6...v0.4.0) (2026-12-19)


### New features

* each release is prepared in a release pull request that lists the approved changes by type, and the installers are published only when it is merged ([35069f6](https://github.com/iahojenews/newsreel/commit/35069f660b9badf117452fe03d114ca37bd21932))
* on a Mac with Apple silicon, the captions and voice check run Whisper on the GPU through MLX, the video is encoded with VideoToolbox (`video.gpu_encode` turns it on or off), and the voice uses the GPU from 16 GB of memory instead of 32, going on with the processor if the GPU runs out of memory ([35069f6](https://github.com/iahojenews/newsreel/commit/35069f660b9badf117452fe03d114ca37bd21932))
* **scenes:** 68 scene kinds, picked by what each turn is about ([a150b1f](https://github.com/iahojenews/newsreel/commit/a150b1feb1c77bcfa672c00c4b6d1d1c0ea5f05c))
* **scenes:** official photos and silent official video inside the scenes ([#172](https://github.com/iahojenews/newsreel/issues/172)) ([1ba7445](https://github.com/iahojenews/newsreel/commit/1ba74455f557a99b1f21b476f425b3ed40546e41))


### Bug fixes

* Apple silicon voice back to 32 GB and GPU encode only on the final render ([#161](https://github.com/iahojenews/newsreel/issues/161)) ([31f395d](https://github.com/iahojenews/newsreel/commit/31f395db10635e994f468360846f70e9db669f9c))
* **history:** read YouTube watch time for every video, not only the top 200 ([#162](https://github.com/iahojenews/newsreel/issues/162)) ([292ab9b](https://github.com/iahojenews/newsreel/commit/292ab9b804b855cde71463ab335872f9d78b9566))
* **production:** local editions finish, publish and keep one voice ([#170](https://github.com/iahojenews/newsreel/issues/170)) ([349d8b1](https://github.com/iahojenews/newsreel/commit/349d8b1e43469411fa2b518f20ad84f6e3b2baed))
* **production:** run on its own to the end, no review or speech-check stops when the owner does not approve ([#166](https://github.com/iahojenews/newsreel/issues/166)) ([6fed2fa](https://github.com/iahojenews/newsreel/commit/6fed2faf97060304b57bab306bdef834f1574c87))
* **review:** withdraw the approval when the speech repair changes an approved script ([#167](https://github.com/iahojenews/newsreel/issues/167)) ([3161034](https://github.com/iahojenews/newsreel/commit/3161034cfda331390ffcac6850ab80de7c55a6be))
* sensible fact-check rewrites, full-quality Mac render, Ollama out before the voice, clear Threads 429 ([#168](https://github.com/iahojenews/newsreel/issues/168)) ([a6b7961](https://github.com/iahojenews/newsreel/commit/a6b79614bb48b83985c545873a52be4793227fb6))
* write the product name as Newsreel and refresh the Mac icon on update ([#165](https://github.com/iahojenews/newsreel/issues/165)) ([0f8fcf2](https://github.com/iahojenews/newsreel/commit/0f8fcf23e85771f1519fca0a1d9532821e8c4b7a))


### Performance

* **script:** the local model writes only what changes ([#169](https://github.com/iahojenews/newsreel/issues/169)) ([ac7ee66](https://github.com/iahojenews/newsreel/commit/ac7ee6687a0731582c484b1b431bf22474e08122))

## [0.3.6] — 2026-12-18

### Changed
- The fact check no longer stops production: the AI rewrites the sentences without a source from the sources, checks again, and takes out what still has no source; the review screen lists each change.
- GitHub release notes come from CHANGELOG.md, grouped into New features, Changes, Bug fixes and Security (`scripts/release_notes.py`); a tag whose version has no section in CHANGELOG.md fails instead of publishing empty notes, and the "Release notes" workflow rewrites the notes of releases already published.

## [0.3.5] — 2026-12-18

### Added
- App updates download only the files that changed: each release carries `newsreel-<version>-files.json`, the app fetches the changed files from the release's commit, checks their hashes, reinstalls the Python packages only when `pyproject.toml` changed and opens again; anything unsafe falls back to the full installer.
- Past posts bring richer numbers and the channel learns from them: on YouTube subscribers gained and lost, retention (3 s, 30 s, 25/50/75 %) and traffic sources; on Instagram average watch time of Reels and follows of feed posts. Learning compares share watched, watch time, new subscribers and followers, shares, saves and comments per 1,000 views across formats, durations and times, and Results > Your past posts shows them.
- Connecting an account imports its past posts (YouTube, TikTok, Instagram, Facebook, Threads, Bluesky; X when allowed) and the channel learns from them from the first edition: what went with more reach against posts of the same age feeds the script and title prompts, the topic suggestions and the Results screen (`nr learn`, `nr channel-import --all`).
- Website analytics with Google Tag Manager and Google Analytics 4, loaded only after the visitor accepts the cookie banner (Consent Mode v2; Global Privacy Control and Do Not Track count as a refusal). Events use GA4's standard names and parameters (`file_download`, `click`, `select_content`, `scroll`). The privacy policy and terms explain it under the LGPD, the GDPR and US state privacy laws.
- Project website redesigned with a new visual identity (logo, colours, self-hosted fonts) and published in English, Brazilian Portuguese and European Portuguese, with hreflang, structured data per language, a donation section (Pix, GitHub Sponsors once enabled) and pages generated by `scripts/build_site.py`.
- Website on its own domain, newsreel.iahoje.news, with About pages (creator and supporter), the privacy policy and terms in the new layout in English and Brazilian Portuguese, a screenshot gallery that opens larger (arrows, swipe, Esc) and an invitation to open an issue under the FAQ.

### Changed
- Episodes, redone: each episode is one entry with its long video and its Shorts, chosen in a row above the player; the video shows whole in its own shape (16:9 or 9:16), with a full-screen button; the main actions sit in one row and the rest in "More".
- "Channel settings" in the File and Go menus and an "Edit the channel" button on Home take you to My channel.
- In Social networks, a network can only be turned on after its account is connected.
- The window opens on most of the screen; the sidebar shows newsreel's mark and name, with the open channel under it.
- Feedback opens the newsreel issue forms on GitHub; the app no longer sends or lists feedback itself.
- Each episode says which day's news it covers, when it was made and when it is planned to go out.
- "Publish..." replaces "Schedule publishing...": publish now (asked once more) or at a time, on the accounts connected now, and the episode's Shorts can go with it.
- Results: "Read again" shows that it is reading and says what it found, with the time.
- Results: "Read again" reads every connected network again (past posts and numbers) and says, per network, how many posts it read or why it could not.
- Social networks no longer lists Substack.
- The installers add the Google API libraries, so YouTube's past videos and numbers can be read.
- "Start production" says which day the episode covers and lets you pick today's news (so far) or yesterday's; a day already made cannot be started twice.
- Newsletter and blog post: while the article is written, a bar and the time so far stay on screen (the notice used to vanish after 6 seconds), and a failure says why.
- The app now wears the "Estúdio" identity of the website: the new "n" icon on Windows and macOS (every size, so the taskbar and Dock show it), Klein blue and peach on cream paper in light mode and on deep ink in dark mode, Bricolage Grotesque in the titles and a new opening screen.
- When production stops at the fact check, Home and Episodes say how many sentences have no source and offer "Check the sentences without a source", apart from the approval to publish.
- Website: every page now uses the new layout and exists in English, Brazilian Portuguese and European Portuguese, including the privacy policy, the terms, the About page and the data deletion page (the English addresses the platforms know are kept); the sign-in relay page has the new look and speaks the visitor's language. The menu no longer wraps and becomes a menu button on narrow screens, the cookie banner shows to every visitor who has not chosen yet (a browser privacy signal keeps analytics off unless the visitor accepts), and the old page styles are gone.
- Website, README and llms.txt no longer list Substack as an official-API destination (Substack has no publishing API), say what each platform needs today (app reviews, testers, own developer app, X API credits), and the privacy policy now describes the sign-in broker that trades sign-in codes for tokens for YouTube, Facebook, Instagram and Threads.
- Thumbnails, redone for click-through: one recognizable subject, big (the official photo the script already uses, with its credit, otherwise the object as a large icon); 1 to 3 huge words with an outline and one word in a coloured box; all in the channel's own colours and fonts (brand in config/channel.json): A on the channel's dark background, B on its main colour, C on its accent.
- A, B and C now differ in visual concept and colour, not only in words: A is always the subject; B and C are a true number, a "versus" between two sides or the viewer's question. The writer is told to use concrete words (a name, a number, a change), never abstract ones.
- Each thumbnail is checked for a phone before it is drawn (words at least about 10 px tall on the 168×94 preview, at most 2 lines, contrast of at least 4.5); a thumbnail that fails says why.
- The Short/Reels/TikTok cover follows the same style and keeps the words and the object inside the profile grid's 3:4 crop and away from the platforms' buttons.
- The three title and thumbnail pairs all sell the episode's main story; a number or the two sides of a "versus" are not repeated in the words, and long sides are cut to one word.
- Words that would overflow their box are shrunk by measuring them in the browser; a Short's cover gets 2 to 4 words written by the packaging model (no longer the title cut at 24 characters) and the icon of its own scenes.
- `newsreel package` and `newsreel cover` use the model chosen for "Titles, thumbnails and description" in the app.
- Thumbnail and cover words must come from the story's own text, and a made-up icon is replaced by one from the scenes.
- Thumbnail A and the Short covers always carry the subject's name (PHOTOSHOP, INSTAGRAM), and the cover lines have more room for accents.
- TikTok can use the project's app: PKCE sign-in on the loopback, the token trade and the daily renewal through the auth broker, which keeps the client secret.
- Every link the app writes carries utm_source=newsreel.iahoje.news by default (a channel can set its own); on social posts the network goes in utm_medium instead of replacing the source.

### Fixed
- On macOS the app opens in the system's language (it opened in English on a Mac set to Portuguese).
- The new icon shows everywhere: Windows shortcuts point at a copy named after the icon's content, so the taskbar and Start menu stop showing the cached old icon; on macOS the app bundle is registered again after an update, so Finder and the Dock read the new icon.
- Choosing the voice model's own voice now counts as done: a new channel no longer points at a voice recording it never chose, so Home stops asking for "Voice of the presenter".
- A production stopped at the voice and then finished by "Try again" shows as finished, the stop no longer sticks to later steps, and the message no longer shows empty "()" (the first turn of the script counted as no turn).

### Security
- Claude Code check no longer sends the text of an exception to the browser (code scanning alert 24, CWE-209).
- The writing agent (Claude Code) can no longer read the token folder, `~/.ssh`, `~/.aws` or `.env` files, nor edit `config/channel.json`, even if a web page it reads tells it to.
- In-place updates only download from this repository at the commit hash of the release's file list.
- A topic that starts with "-" is passed to `newsreel make` as the topic, never as another option.
- The auth broker answers "not configured" instead of calling Meta, Threads, Google or TikTok with an empty app id.
- Workflows: third-party actions pinned to a commit, checkouts without a persisted token, and no OIDC permission in the Docker workflow.
- The installers download a fixed uv version (0.14.0) from its GitHub release instead of the "latest" install script.

## [0.3.4] — 2026-12-18

### Changed
- Threads sign-in opens www.threads.com directly (the address in Meta's docs), without the threads.net redirect.
- YouTube can use the project's app too: sign-in with PKCE on the app's loopback, the token trade and every renewal through the auth broker, which keeps the Google client secret. Also asks for YouTube Analytics (read only).

### Fixed
- Shorts: a repeated scene type is swapped for one not used yet until the Short has the minimum of different types, so it no longer stops at *Use at least 5 different scene types*.
- Shorts: the script drops lines cut in the middle or off the story and stops at 1.25 times the words that fit the duration, keeping the closing line.
- Shorts: a long title on the opening scene gets smaller letters (down to 70%) before it fails with *Scene title too long*.

## [0.3.3] — 2026-12-18

### Fixed
- Shorts: when the writer leaves the lines of a Short without ids (or repeats them), each line gets its own (t1, t2...) and the voice is made again, so the voice check listens to every line instead of the first one for all of them; this stopped a Short in 0.3.2.

## [0.3.2] — 2026-12-18

The first stable release after 0.3.0 (0.3.1 was never tagged; its changes are here). Updates now come only from stable releases on main.

### Added
- Automatic production: Schedule › *Make it on its own at this time* writes a task of the computer (Task Scheduler, launchd or cron) that makes the episode when one is due and sends the publishing queue every 15 minutes, with the app closed; it never publishes (`newsreel autoproduce`, `autorun-sync`, `autorun-status`).
- Model › *Who does each stage*: research, script, fact check, packaging and Shorts can each run on Claude Code, Codex, the local model, the Claude API or a cloud model (OpenAI, Gemini, OpenRouter, Groq, DeepSeek, Mistral) with the owner's own key, kept in the vault (`llm.stages`).
- Welcome wizard: Codex and cloud models as writers, checked on this computer (Claude Code installed and signed in, the local model that fits the hardware); the host's voice from a file or recorded with the microphone, with the consent recorded (`voice.consent`); the sources checked for recent news or suggested, or the first topics for channels that are not news; a final test of the voice and the look. A new channel opens its own wizard.
- Episodes: delete an episode or Short that was never published (it moves to `data/deleted/`).

### Changed
- Check for updates finds only stable releases (the vX.Y.Z tags cut from main), a beta build included; the desktop-beta pre-release no longer comes as an update.
- Claude Code (and Codex) research and write the script only; fact check, review, voice, render, packaging and Shorts run through `make --resume` for every writer, so the review, the stages and the pending items show the same way and long steps never hit the agent's command time limit. Commands the agent's permissions refused are printed.
- Home: a production that stops says why with *Open the script to fix it* and *Try again from where it stopped*; one that ends with something missing says *finished, with pending items* and lists them.
- Research warns when it finds few news or reads fewer stories than planned, and falls back to Google News when Bing's news search returns nothing.
- A post scheduled in Episodes goes out at its time even with the app closed.
- The app opens in a simple mode made for people who are not technical: a short menu (Home, Episodes, Topics, My channel, Social networks, Results), the channel set up as numbered steps in My channel, a Home that shows one next step at a time, plain progress sentences instead of raw logs (with *Copy the technical report* when something stops), and no tool names, file paths or tuning knobs on the way. Preferences › *Advanced mode* (or Go › Advanced mode) brings back every screen and setting.

### Fixed
- Shorts: a pause a little over 3.6 s without action gets a camera accent instead of stopping the render, a Short stopped by a check no longer stops the other Shorts, a scene card never repeats the headline, and the official-photo card fills its edges.
- Fact check with a local model: a source id written as "[s1]" counts as s1 (every claim was marked unsupported), and "Check again" without a writer chosen uses the main writer instead of failing.
- Windows: the newsreel icon shows on the taskbar and title bar (the .ico now carries every size from 16 to 256 px; scripts/make_ico.py).
- The app picks up runs started outside it (the scheduled task, the command line) within a few seconds, so Home no longer keeps showing an old failed run after a newer one finished; messages for a person never show folder paths.
- Windows: the taskbar shows newsreel's icon instead of a generic one. The shortcuts now carry the app's ID (packaging/windows/set-appid.ps1, also run by the app at start, so an existing install is fixed without reinstalling).

## [0.3.0] — 2026-12-17

newsreel becomes an app. Installers for macOS and Windows open a native app (Qt) with a welcome wizard, ready examples, production, script review with a fact check per claim, and publishing accounts connected with each platform's own sign-in (OAuth). Behind it: a local web UI, local and hybrid language models, social publishers through official APIs, a publishing queue, metrics, experiments and a thumbnail bandit, several channels per machine, long-form video, and a project website on GitHub Pages.

### Added
- The README opens with what newsreel is, badges, screenshots of the app, features, a comparison and a FAQ, with a section in Portuguese. The website gains search and social metadata, JSON-LD (SoftwareApplication and FAQ), a visible FAQ, `sitemap.xml`, `robots.txt` and `llms.txt` (also at the repository root). CODE_OF_CONDUCT.md, CITATION.cff and issue-template links were added.
- Credits in the README and CONTRIBUTING: Felipe Venturini and Sioux (@sioux1to1).
- Installable app for macOS and Windows (`newsreel desktop`, built by `packaging/build_installers.py`): the local UI in a window of its own, installed in the user's folder without administrator rights, with its own Node.js and ffmpeg when the machine has none, and a daily check for a new release that only asks. Also: episode length chosen by the owner, accents and on-screen text checked before the voice and the render, the voice built and heard on the recordings screen.
- Cost per episode (#20): `newsreel cost-mark` marks each step of the routine, `cost-import` reads the agent transcripts and writes `<edition>/cost/usage.json` (calls, tokens, wall time and $ per step), `cost-report` writes the baseline to `data/cost-baseline.csv`. Prices in `costs.prices`; guide in metrics.md.
- Golden set for script quality (`golden-new`, `golden-check`, `golden-eval`, `golden-blind`, `golden-unblind`, `golden-report`): past episodes and adversarial cases scored on fact, date and checks, with a blind style review; see docs/golden-set.md (#21).
- Master contract and metadata per platform (#22): `newsreel master-check <unit>` measures the delivered MP4 (duration, size, bitrate, codecs, moov before mdat) against the contract (Short 1080x1920 H.264/AAC ≤ 300 MB, fast start, burned captions; episode 1920x1080) and lists the platforms it fits; `--all` writes `data/master-measurements.csv`. `newsreel metadata <unit>` writes `<stem>-metadata.json` with the normalized metadata per platform and checks each platform's limits. `validate --release` now fails without fast start or on a Short over 300 MB.
- Fixed measurement windows and the single-read rule (#23): `newsreel windows`, `newsreel/windows.py` (YouTube episode 48 h / 7 d; Shorts and TikTok 24 h / 48 h / 7 d, each with a tolerance); metrics.md §Measurement windows.
- Experiment registry (#24): `experiment-new` creates `experiments/<id>/prereg.yaml` from the template, `experiment-check`, `experiment-start` freezes it, `experiment-assign` stamps a unit with `experiment: {id, variant, window, metric}` (checked by `validate`), `experiment-end` records result and decision.
- YouTube metrics per episode (#25): `newsreel metrics-collect` reads views, watch time, average view duration/percentage, likes, comments, shares, subscribers gained and retention (30 s, 25/50/75 %) through the YouTube Analytics API in fixed windows; impressions and CTR are recorded with `metrics-manual`; `metrics-export` writes `data/metrics/youtube-v1.csv`.
- TikTok metrics (#26) through the Display API `video/query` (views, likes, comments, shares), with the weekly manual fallback `metrics-manual tiktok <id> --window tiktok_7d`.
- Published thumbnail per video (#27): `thumbnail_published` in the episode manifest (single or A/B test, files, hashes, hypotheses, winner), written by `newsreel thumb-published` or by the YouTube API upload; `newsreel thumbs-pending` lists published episodes without it or without the A/B winner.
- References as first-class data (#28): sources carry `type` and a date (`published_at` or `undated_reason`); `newsreel references <episode>` opens every used source and checks it answers and matches its title (`script/references.json`; paywalled pages need a recorded manual check); `validate --release` fails on a missing or failed check, a source without type or date, or a story turn without `source_ids`. `newsreel description` exports `deliverables/<stem>-references.json`; the podcast article lists each source with its date.
- `channel-import`: references of past videos recovered from their descriptions; videos without links are marked `unknown`, never invented (#29).
- `channel-import --platform youtube|tiktok`: past videos of an existing channel (title, time, duration, thumbnail, lifetime counts) as the learning baseline in `data/history/`; variants not recorded go in as `unknown` (#30).
- Unified metrics collection (#31): one collector per platform, windows from `newsreel/windows.py` read once each (`metrics-due`, `metrics-collect`), definitions exported with the numbers (`data/metrics/DEFINITIONS.md`), never adding views across platforms; `metrics-report` gives the median per experiment variant in one window.
- Secrets vault and token rotation (#32): `newsreel/vault.py` reads tokens from environment variables, the OS credential store (`secrets.backend: keyring`, extra `[vault]`) or owner-only files outside the repository; refuses to write a token inside the project; renews the TikTok access token with its refresh token automatically; `secrets-status` alerts 7 days before a sign-in is needed; `secrets-refresh`; `secrets-scan` (run in CI) fails on a token-looking string in a tracked file. docs/secrets.md.
- Publishing queue (`queue-add`, `queue-run`, `queue-status`, `queue-cancel`, `queue-resolve`): scheduled posts, retry with backoff only for temporary refusals, and a unit is never published twice; unknown outcomes wait for a person (#33).
- Experiment log (#34): `experiment-log` writes every experiment with editions per variant, result and decision; `docs/experiment-log.md` is the public log.
- ADR-001 in docs/architecture.md: the local UI uses FastAPI + Jinja2 + HTMX (measured against NiceGUI in `spikes/ui-channel/`) (#45).
- `newsreel serve` (`ui` extra): local web UI with FastAPI + Jinja2 + HTMX on 127.0.0.1, a new token per start (HttpOnly, SameSite=Strict cookie), Host and Origin checks, a strict CSP, read-only GETs, an allowlist of local commands and pages for overview, editions, channel, brand, voice, schedule, sources, model, publishing (read only), learning, tools and backups. `--host` accepts only private/VPN addresses, with a warning (#46).
- Validated configuration (`newsreel/config_model.py`, `ui` extra): invalid config is never saved, only the delta over the defaults is written, atomically, after a backup; `config-check`, `config-backups`, `config-restore`; `llm` block for the script model; the configuration is re-read when the file changes (#47).
- `sources[]` in the channel config (name, URL, kind, enabled, weight, beats), validated and read first by the research step; nothing changes when it is empty (#48).
- Brand preview (`newsreel preview-brand`, and the Brand page of the UI): the demo episode's A/B/C thumbnails drawn with the saved palette and fonts, in data/ui-preview, never on a real edition (#49).
- Voice preview (`newsreel preview-voice`, and the Voice page of the UI): one sentence with the saved settings, only when the model is already on disk (offline, no download; otherwise it says the size and how to install), cached by the TTS module, under a voice lock shared with the routine's voice step (#50).
- Schedule page in the UI: edits only `schedule.*`, rejects invalid times, and says that the Claude scheduled task stays the runner (#51).
- docs/ui-security.md: threats and defenses of the local UI, VPN use with `--host`, Docker on 127.0.0.1 only (new `ui` service in docker-compose.yml) and a review checklist (#52).
- `doctor` reports whether the `ui` extra is installed (optional item); tests/test_serve.py covers token, Host, Origin, validation, backups, restore, the media route and the command allowlist, and runs in CI with the `ui` extra (#53).
- LLM providers behind one interface (`newsreel/llm.py`): `claude-code`, `anthropic-api` (official SDK, `llm` extra) and any OpenAI-compatible server such as Ollama, chosen by `llm.provider` only; `newsreel draft` writes the script draft through it (#55).
- Local LLM PoC harness (#57): `newsreel llm-poc` drafts every golden case with 2-3 configurable candidate models through the existing local provider and reports fit on the target machine (6 GB VRAM reference: 8B fits tightly, 14B is skipped), wall time, tokens, tokens/second, VRAM and golden quality per candidate; `--plan` shows the shortlist without calling anything, and nothing is downloaded.
- Per-locale script quality report (#58): `newsreel golden-locale-report <label>...` breaks each candidate down by delivery locale (pt-BR, en, es) with the golden score plus that locale's natural-speech and voice-text checks; a locale with no case is reported as pending measurement, never averaged away or counted as a pass.
- Hybrid mode (`llm.mode: "hybrid"`): a local draft in `script_draft` that Claude reviews; `hybrid-review` records rounds and turns changed; every call lands in `llm_runs` and in `cost-report` (#59).
- `newsreel judge` (a model checks each turn against its cited excerpts, advisory) and `golden-judge` (agreement and false accepts against the golden harness); `golden-draft` drafts the golden set with any model, with time and VRAM (#60, #57, #58).
- `llm.local.digest` pins a local model; `llm-check` and `draft` refuse other weights; hardware tiers in docs/local-llm.md (#61).
- docs/local-llm.md: providers, hybrid mode, measuring local models, the judge, hardware tiers, why a small orchestrator instead of an agent harness (#62), the guardrails that survive any provider swap (#64), the ADR-002 template (#63) and when a LoRA makes sense (#65).
- Decision record generator (#63): `newsreel llm-decision` builds ADR-002 (hybrid vs fully local vs stay on Claude) only from metric files that exist (golden results, locale report, blind style, judge, cost baseline, episode `llm_runs`), applies the adoption gates, and marks everything unmeasured as pending measurement instead of inventing numbers; the committed snapshot in `docs/llm-decision.md` is all-pending until the owner measures on the target machine.
- Provider-swap guardrails pinned as an invariant (#64): regression tests (`tests/test_guardrails.py`) prove the same bad draft fails the same speech/voice/golden checks on every provider, `validate --release` errors do not depend on the LLM configuration, a draft never lands in `script_turns`, the judge stays advisory, source injection is data, tokens never enter a prompt, and staging never publishes.
- LoRA preparation (#65, later): `lora-dataset` curates approved episodes into a deduplicated train/val dataset with a dataset card (golden episodes held out, rejections recorded, 100-script readiness gate), `lora-config` writes the training config and runbook, and `lora-compare` judges before/after on the golden harness. Preparation only: nothing trains or downloads a model, and training waits for the measured baseline (#63) and the owner's decision.
- Social publishers through official APIs (#66 #67 #68 #69 #70 #71): `newsreel publish-social <threads|instagram|facebook|bluesky|x|linkedin> <short>` (dry run unless `--send`) posts the Short on Threads, as an Instagram Reel (resumable upload), as a 3–90 s Facebook Page Reel, on Bluesky (video.bsky.app, link facet, app password only), on X (chunked upload, link in a reply, write calls recorded for cost) and on the LinkedIn personal profile (Videos + Posts API). Same guarantees as the other publishers: staging refuses, `validate --release` first, never twice. `newsreel social-check` checks a token. Guide in docs/distribution.md.
- Optional third-party scheduler adapter (#72, D-11): Buffer/Metricool as MVP/fallback behind `distribution.scheduler.enabled` (off by default, dry run unless `--send`, staging never sends, token from the environment, fake-transport tests), with cost recorded per channel and per post (`newsreel scheduler-plan`, `scheduler-cost`, `scheduler-cost-report`). Decision record with prices left to confirm at contracting: docs/scheduler-decision.md.
- AI label from metadata (#73): `ai_generated` on the Short, the episode or `distribution.ai_generated` (default true) sets each platform's own field (TikTok `is_aigc`, Instagram and Facebook `is_ai_generated`, Threads `is_made_with_ai`).
- UTM per platform (#74): every social post's link carries `utm_source=<platform>`, `utm_medium=social` and `utm_campaign=<coverage date>`; docs/distribution.md has the 30-day keep/kill table.
- docs/distribution-runbook.md (#75): what to do when a platform's API fails, with a manual post under 15 minutes per platform and how to record it in the queue.
- Thumbnail archetype experiment (#76): small official logo of the cited company vs control as a preregistered 7-day batch; off by default behind the explicit `experiments.third_party_logo_opt_in` config opt-in with a required official logo file (trademark risk documented in `docs/experiments-phase5.md`), otherwise it refuses to run.
- Thumbnail archetype experiment (#77): face with a named emotion vs no-face control as a preregistered 7-day batch (`face_emotion` / `no_face_control` archetypes, consented or licensed face file required).
- Thumbnail archetype experiment (#78): big-number hero vs generic text as a preregistered 7-day batch (`big_number_hero` archetype; the number must contain a digit and be paid off in the episode).
- Thumbnail archetype experiment (#79): official logo vs brand name as plain text (`brand_name_text`), the lower-trademark-risk alternative, as a preregistered 7-day batch whose decision rule adopts the text version on a CTR tie.
- Thumbnail archetype taxonomy (#80): layout, colour and composition as named parameters with a closed vocabulary (`newsreel/archetypes.py`), rendered by `newsreel thumbs` and recorded in `thumbnail-variants.json` / `thumbnail_published` so metrics aggregate by archetype.
- Hook-first opening experiment (#81): impact within 3 s vs context-first as a preregistered 7-day batch read on `retention_30s` in the 48 h window, with treatment validation (`opening.hook_seconds`, `opening.impact`).
- Hero-story structure experiment (#82): 1 hero story plus 2 Shorts vs linear 3-story structure as a preregistered 7-day batch read on average view percentage in the 7 d window, with structure validation.
- Continuous-motion experiment (#83): continuous scene motion vs static scenes as a preregistered 7-day batch read on `retention_30s` in the 48 h window, with motion-share validation.
- Closing experiment (#84): recap plus next-episode hook vs generic closing as a preregistered 7-day batch read on average view percentage in the 7 d window, with closing validation.
- Shorter Shorts experiment (#85): Shorts 25% shorter with the same content vs standard length as a preregistered 7-day batch read on percent viewed in the Short 48 h window, with duration and same-story validation.
- Result aggregation (#86): `experiment-analyze` groups results by archetype/topic/variant with mean, median and 95% confidence intervals in one fixed window, applying the minimum-sample and 1,000-impression guardrails (rules, not a model); `--issue` reads a batch by its preregistered decision rule.
- Lightweight ranker (#87): `experiment-ranker` scores thumbnail archetype / hook types with Bayesian shrinkage from 30 labelled episodes, suggests only, and requires two completed 7-day batches plus a lead beyond noise before any decision.
- Offline ranking model (#88): `experiment-model` trains a dependency-free ridge model over episode features for CTR/retention only from 100+ labelled episodes in one window (deterministic holdout reported), refusing below the gate.
- Thumbnail archetype bandit (#90): Thompson Sampling over Beta posteriors per archetype (big-number, question, face, before-after, object, contrast) with an exploration floor so no arm starves, a weekly posterior update from the metrics log (impressions/CTR, each reading applied once, small readings skipped), and every choice logged with its propensity (`newsreel bandit-status`, `bandit-choose`, `bandit-update`; docs/bandit.md).
- Off-policy evaluation before promoting any bandit policy (#91): IPS, SNIPS and Doubly Robust estimates with 95% intervals, effective sample size and weight diagnostics on the logged assignments, and a promotion gate that requires the DR lower bound to beat the incumbent on an overlapped log (`newsreel ope-check`; docs/bandit.md).
- Content types with pipeline parameters (#92): each `content.type` carries its script shape, length, chapters, Shorts and output; `content.pipeline` overrides them (validated) and `newsreel content-type` shows the result, which the routine follows.
- Topic queue per channel (#93): `topic-add`, `topics`, `topic-move`, `topic-schedule`, `topic-done`, `topic-remove`, `topic-next`, and a Topics page in the interface (add, reorder, schedule, mark done). The daily routine takes today's topic before the beats.
- Setup wizard in the local UI: the installer now installs the minimum and opens the browser on Setup (`--full`/`-Full` keeps the old terminal install). Steps: this computer, kind of channel (daily news, long-form, podcast, blank; `content.type`), channel and language, language model, voice and captions, brand and video engine, accounts, schedule, test video. Installs run as live jobs (#94, #92).
- Several channels on one machine (#95): `newsreel --channel <name>` (or `NEWSREEL_CHANNEL`) uses `channels/<name>/` for configuration, episodes, data and queues, and `~/.newsreel/channels/<name>/` for tokens; `channels` and `channel-new` commands; the interface shows the channel. The default channel is unchanged. Guide in docs/channels.md.
- Long-form video pipeline (#96): for `content.type: long-form`, a chaptered outline with retention beats and open loops, a hook/re-hook/payoff structure check with runtime estimate (no render), description chapter stamps computed from the script, and long-form thumbnails with distinct archetypes (`newsreel longform-init`, `longform-plan`, `longform-check`, `longform-chapters`; docs/long-form.md). `validate` runs the same structure check.
- Repositioned README and docs (#97): from "AI news engine" to a local-first content platform — define subject, theme and frequency, produce posts, videos and podcasts on your own machine, with no promise the code does not keep.
- Local-first audit (#98): `newsreel local-first-check` measures, step by step, which parts of the configured path still assume a paid AI licence and prints the config patch that closes the closable gaps; new `llm.mode: local` (local draft, owner + checks + local judge review) closes the writing gap. Research and unattended scheduling remain listed as pending (docs/local-first.md).
- Per-channel platforms and times (#99): `platforms.<name>.enabled` and `platforms.<name>.slots` in each channel's configuration; `newsreel queue-plan <short>` queues the Short on every enabled platform at its own slot. The setup wizard's accounts step connects each platform (token to the vault, account check, platform turned on).
- Brand: the logo can be chosen and previewed on the background color, a separate Brand color joins the palette, and a ready palette shows as picked only when the colors are exactly it.
- The ten catalog fonts ship with the app (with their OFL licences): the Fonts install copies them instead of downloading, and the Brand screen shows each pair, each choice and a preview written in the font itself.
- Several channels in one app: File > Channel to switch, create (empty or from this one) and keep each channel's logo, voice and music apart.
- Channel templates: export a channel as a .zip (without its accounts; the voice only if you say so) and make a new channel from one, or replace this one.
- Podcast feed (audio only): the audio of every finished episode, covers and feed.xml in one folder, ready to upload.
- Newsletter and blog post from the same script: the article with its sources, to copy into the newsletter, and a Markdown post.
- Publishing > Accounts: Connect signs in to YouTube, TikTok, X and LinkedIn with OAuth (the platform's own page, answer on 127.0.0.1), and to Facebook, Instagram and Threads through an https page of the project (docs/oauth/callback.html) that hands the answer back to the app; one Meta sign-in fills the Page and the linked Instagram. Bluesky keeps its app password. Tokens stay on the computer; X tokens renew themselves.
- Episodes: Schedule publishing queues a finished video on the connected accounts; the app sends it at its time while open, and the queue in Publishing lists and cancels what is waiting.
- The @ of the channel moved from Channel to Publishing > Accounts, one per network.
- docs/privacy.html, docs/terms.html and docs/oauth/ for GitHub Pages (needed by Meta's app settings).
- Six more kinds of video (explainer, tutorial, list or ranking, story, review, curiosities), each with its script structure.
- Series: formats per channel with their own kind, days, length and playlist; both writers get the series brief.
- Topics: series and links per topic, a calendar, Produce now, and suggestions of what is rising in the niche (news, Hacker News, GitHub, Google Trends, Reddit).
- `newsreel hardware`: OS, RAM, GPU/VRAM and disk, and the best local LLM per task (script, verification, summary) that fits the machine, from `newsreel/catalog/llm.json`; the wizard downloads the chosen model with `ollama pull` and pins its digest.
- Videos in French, German and Italian, besides English, Spanish and Portuguese.
- More hosts: episodes can be a conversation; each host has their own reference voice and speed, and the script says who speaks each turn.
- Dubbing: an episode in another language with the same voice, new captions and new screens (Episodes > Dub into another language).
- Optional avatar: the host's photo in a circle that reacts to the voice, or lip sync from a program installed on the computer.
- `newsreel app`: the start of the native app (ADR-003), in Qt for Windows and macOS with each system's own look, light and dark mode, menu bar, About dialog and update check. Home, Channel, Brand, Schedule and Tools are native so far; the installers keep the web window until every screen is. Needs the new `gui` extra.
- The logic behind the screens moved from `serve.py` to `newsreel/appcore.py`, shared by the web UI and the app.
- Native Voice, Sources, Topics, Model, Publishing, Learning and Backups screens: nothing in the app opens the browser.
- A native welcome wizard opens the first time the app starts (and from Help > Welcome wizard): what the channel makes, the channel, who writes, the look, the schedule and the parts to install, each step saved as you go.
- Titles and thumbnails: 3 pairs (A/B/C) with a hypothesis each, made after the render; pick the main one and edit the titles.
- SEO of the upload: description intro, chapters from the real times, tags and hashtags, with Copy.
- Music beds made on this computer (free of rights) or your own file, with music and effects levels.
- Style library: a whole look (colors, fonts, music) in one choice; save your own.
- Shorts after each episode: how many, length and closing line, each with its own script, voice and cover.
- Examples come ready with the app (examples/ready, from scripts/pack_examples.py or the "examples" release): the Episodes screen opens a finished video instead of making one.
- A source can carry keywords: a busy general feed only brings the items that mention them.
- Feeds that refuse non-browsers (403) are read again as a browser; feeds sent gzipped (g1) are opened.
- A local model that runs long while choosing stories is asked again with more room instead of stopping the edition.
- Fixed: the mix with a music bed failed on recent FFmpeg (the voice label was read twice), stopping every video with music.
- Results screen: each episode with its latest numbers, cost and production time, and what to test next; numbers from YouTube Studio can be typed in.
- Calendar screen: what went out, what is scheduled and what is planned, day by day.
- Cost and time of every episode: model calls and the time of each stage, with the wait for review kept apart.
- Notices on the phone through ntfy (off until turned on): a script waiting for review and an episode ready; the script can be approved from the phone.
- Review before the voice: every turn editable (on screen and spoken), with the fact check of each claim against the sources; approve to make the video.
- Fact check per claim: a claim no source says stops the episode for your review.
- Your own material (PDF, Word, text, subtitles, links) as the sources of an episode.
- Quick preview: a draft video before the final render.
- Go on from where it stopped: a stopped edition resumes at the first step not done.
- `beta` branch and release flow: features merge into `beta` by PR, `beta` reaches `main` through a release PR and a tag; `vX.Y.Z-beta.N` tags make pre-releases (GitHub pre-release, `beta` Docker tag, never `latest`) (docs/branching.md).
- Staging environment: `NEWSREEL_ENV=staging` (or `"environment": "staging"` in config/channel.json) blocks every real publish, keeps tokens in `~/.newsreel-staging/` and requires episodes/data inside the staging folder; `newsreel env` shows it and `doctor` checks it. `scripts/staging/setup-staging.ps1` and `.sh` set up a staging copy of `beta` next to production (docs/staging.md).
- `changelog.d/` fragments and `scripts/collect_changelog.py`, so PRs into `beta` never conflict on CHANGELOG.md.
- After some real use, a gentle invitation to star newsreel on GitHub (given right in the app with the Feedback token), and later one to support it through GitHub Sponsors; both have Not now and Don't show again, and stay in Help.
- The local UI is bilingual: English and Brazilian Portuguese, picked from the browser language or the selector; `scripts/ui_strings.py` and a test keep every text translated.
- Forms: a "?" next to each field explains it; the handle, links and addresses are checked as you type; leaving a screen with edits not saved asks to Save, Discard or stay; saved notices fade by themselves in the corner; errors say what happened and what to do next, with the technical message one hover away.
- Home is a dashboard: next episode, what waits for you, the last episode and the topics in the queue, each with its action; the "Getting the channel ready" list has a progress bar and steps aside once everything is set.
- Production shows its stages as one bar, about how long is left (from the last productions), Pause and Continue, and keeps the technical log behind "Show details"; a stop says what happened and what to do.
- Script review: the script on the left, the fact check of the selected turn and its sources (with the saved excerpt) on the right.
- Videos play inside the app, with sound, a bar to jump and the thumbnail as poster, with no extra download (ffmpeg draws the frames).
- Episodes: search by title or date and filters (waiting for you, published, drafts, episodes or Shorts).
- Empty lists say what is missing and offer the one thing to do (episodes, topics, learning, backups).
- Brand: a live thumbnail preview, full size and at the 168x94 of the YouTube list, follows colors, fonts and logo as they change.
- Script links no longer open the browser.
- Ctrl+K searches every screen, setting, episode and topic, without minding accents, and goes straight to the field.
- The sidebar puts day-to-day screens first, shows counters for what waits for you and folds into icons only (Ctrl+B); Ctrl+1 to Ctrl+5, Ctrl+S and Ctrl+N; Help › Keyboard shortcuts. The window remembers its size and the last screen of each channel.
- Feedback: the open issues of newsreel are read inside the app, and a new one can be sent from it (with a GitHub token kept in the system keychain).
- A quick tour on the first open lights up the sidebar, the Home cards, Start production, the search and Feedback, one at a time; Help › Quick tour shows it again.
- Clearer look: icons in the sidebar and on the usual buttons, the main action of each form highlighted, group titles in bold and secondary text that keeps AA contrast.
- Preferences: accent color (neutral or the channel's own colors), text size (90 to 140%) and animations (as the system, always on or off); a soft fade when changing screens unless the system asks for reduced motion.
- Project website on GitHub Pages (`docs/` on `main`, served at iahojenews.github.io/newsreel): home page with features and download buttons for the newest desktop pre-release, in English and Brazilian Portuguese; full privacy policy (every permission the app requests, Google Limited Use statement, retention, deletion, rights, contact), terms of use and data deletion page. `tests/test_site.py` fails when the app asks for a permission the privacy policy does not list.

### Changed
- A `v*` tag now publishes only the app's installers: the release workflow builds the Windows setup `.exe` (NSIS on Ubuntu) and the Mac `.dmg` (macOS runner) and attaches them to the GitHub release, where the updater finds them. PyPI and the GHCR image are no longer published on tags (the Docker workflow runs by hand only); what is already there stays.
- The README and the website lead with the installers of the latest release; cloning, the demo and Docker moved to a "For developers" section. The site's download buttons point at the newest stable release.
- README shows the PyPI badge and `pip install newsreel`; `docs/pypi.md` records the first upload (0.2.1) (#8).
- `docs/going-public.md`: the social preview is uploaded, so the checklist is complete (#11).
- Desktop app: its own icon on the window and taskbar, a menu with About, Check for updates and Quit, and an About page (version, folders, creator, credits) with a "Check for updates" button and the version in the sidebar.
- No console windows flash on Windows: every program the app starts runs hidden. ffmpeg is fetched in the background, so the window opens at once. The language picked in the app is kept between starts; no white flash.
- The Windows setup .exe runs its install step inside its own window (no PowerShell window), closes an open newsreel before updating and opens the app when done.
- Channel, Brand and Schedule pages and the Setup wizard now offer the same choices as Quick start: readable languages and time zones, episode length, ready palettes and font pairs (plus every color one by one), episode days, when to produce, approval and Shorts times. Labels no longer show config keys; page titles, job names, palettes and font pairs are translated.
- Setup "This computer" installs each missing part with a button, with the technical checklist folded away. Account guides are links.
- Claude Code is also found where the Claude desktop app keeps it.
- Job output in the local UI is cleaned for reading: ANSI escapes removed, carriage-return progress redraws collapsed to the latest line, and only the last 40 lines shown, so an `ollama pull` reads as progress instead of a wall of escape codes. Child processes also run with NO_COLOR/TERM=dumb.
- Setup language-model step is now one clear choice — the local model already downloaded (picked automatically, preselected, nothing else to select), Claude, or hybrid — instead of provider/mode/model selects that could contradict each other. Installed models show a check instead of a Download button, and the Model page preselects the installed model too.
- The screens fit the window: groups as cards with their title above, colors, palettes and fonts in as many columns as fit, long sentences that wrap, nothing cut at the right edge, and a compact sidebar that no longer scrolls.
- Listen plays inside the app, with Pause, Continue and the time (music bed, reference voice, voice sample and episode audio).
- Opening the app shows something at once: the window opens with a loading screen while the local server starts behind it, and the native app (`newsreel app`) shows a splash screen before its screens are built.
- Native app: Home now starts and follows production and installs the missing parts with progress bars; new Episodes gallery (thumbnails, Watch and Listen in the system's player, script with sources, files).
- The installers open the native app (`newsreel app`, with the gui extra); screens not yet rebuilt in Qt open in the previous interface from a button. New Preferences (app language, light or dark look, daily update check).
- Check for updates follows the pre-releases on a beta build and downloads and runs the new installer itself.
- New look: calm neutral colors of its own in dark and light, rounded fields, buttons, lists, tabs and menus drawn the same on Windows and Mac, and bigger page titles.
- The sidebar shows the channel and a greeting, a search row (Ctrl K), larger items, and at the bottom Feedback, Preferences, About and a light / system / dark switch.
- Long options and rows of buttons wrap instead of widening the screen; pages sit in the middle of a wide window.
- Local model on Ollama: requests go to Ollama's own endpoint with a context window sized to the prompt (the default 4,096 tokens cut long replies mid-JSON, which looked like max_tokens) and thinking off.
- Meta sign-in accepts a Facebook Login for Business configuration ID.
- README and docs describe the desktop app (new docs/desktop-app.md: installers, welcome wizard, screens, Connect with OAuth, updates), the ready examples and the project website on GitHub Pages; the README no longer presents IA Hoje as the product's channel.
- Setup wizard and settings are smarter: the time zone is a select of IANA zones, schedule times use time inputs, the local model is chosen from the catalog, and every catalog model can be downloaded from the language-model step and the Model page, with its fit on this computer and installed state shown.
- Downloading a local model now starts the Ollama server automatically when it is installed but stopped, instead of failing with a refused connection.
- Local UI static assets (CSS/JS) are versioned by content hash in the page, so the browser picks up a new design immediately after updating instead of rendering the new layout with yesterday's cached stylesheet. The voice preview's install hint is now translated too.
- Local UI redesigned around a small design system: grouped sidebar navigation (Configuration / Channel / Production) with the channel and environment in the top bar, numbered wizard steps with done/current states, two-column settings forms on wide screens, and consistent cards, tables, banners and buttons across every page. Same FastAPI + Jinja2 + HTMX stack, no build step and no external assets.
- Meta and Threads sign-in trade the code through a small Cloudflare Worker (broker/) that keeps the app secret; no secret ships in the app or the installer. X keeps PKCE with no secret.
- Connect is one button: the app carries the project's official apps (public IDs only, in newsreel/official_apps.json). Your own developer app and the pasted token are advanced options.
- newsreel stands apart from the IA Hoje channel: README, docs, the About screen, examples in docstrings and tests no longer present IA Hoje as the product's example channel. The example media keeps its attribution and license.

### Fixed
- Windows: the voice preview's lock check probed a process with `os.kill(pid, 0)`, which on Windows sends Ctrl+C to the whole console group; it asks `tasklist` instead (this also stopped the Windows CI run).
- CI and the release workflow run the tests with pytest (`python -m pytest tests`; `pytest` joins the `dev` extra): four pytest-style test files failed to import under `unittest discover`, which kept CI red and would have stopped the release.
- Windows app: the shortcut (pythonw.exe, no console) closed before any window opened, because uvicorn's log setup called isatty() on a missing stdout. Output now goes to data/desktop.log when there is no console.
- Going on with an edition from the app (after the review, a stop or for a preview) failed: the make command did not accept --resume, --approve and --preview.
- Installs and checks started from the installed app no longer open a terminal window (npm, git, pip ran in a console of their own under pythonw). Tools: buttons in two columns with the whole name, each run on two lines.
- Characters broken in the Publishing screen are fixed.
- Schedule: unticking "I approve each episode before it is published" is saved (it was dropped before), and the summary of the "some hours before" mode says how many hours instead of a fixed time.
- "Show details" during production shows the log again on Windows (its line ends were read as progress redraws, which blanked every line).

### Security
- The local UI's file and script routes check paths with `appcore.inside` (real path inside an allowed folder, links followed), and the font route answers only catalog names, so CodeQL can follow the checks; two tests no longer use `tempfile.mktemp` or a URL substring check.
- The local UI answers a failed upload or action only with messages it knows, never an exception's own text; `secrets-status` and `secrets-refresh` name each entry under `name` (was `secret`).

## [0.2.1] — 2026-12-08

First release published to PyPI (`pip install newsreel`).

### Added
- `.devcontainer/devcontainer.json` for GitHub Codespaces and VS Code (Python 3.12, Node.js 22, FFmpeg, dependencies); CI builds it and runs the tests inside it (#13).
- `docs/img/social-preview.png` (1280x640) for the repository's social preview.

### Changed
- Every GitHub Action moved to its Node.js 24 major (checkout v7, setup-python v7, Docker actions v4/v6/v7, action-gh-release v3); a test blocks going back (#14).
- `docs/going-public.md` records the commit-email decision (kept) and the checklist status (#10, #11).
- `docs/pypi.md`: the `pypi` environment must allow the `v*` **tag** pattern (#8).

### Security
- The SHA-1 in the Podcast Index request signature is required by that API; the code says so and the CodeQL alert was dismissed as a false positive.
- The CI workflow limits its `GITHUB_TOKEN` to `contents: read` (CodeQL `actions/missing-workflow-permissions`), and a test fails if any workflow has no `permissions` block.

## [0.2.0] — 2026-12-08

The repository moves to English, the delivery language becomes a setting, and the six roadmap issues (#1–#6) are done.

### Added
- **Delivery language from configuration.** `channel.language` (or an episode's `language`) picks a locale file in `newsreel/locales/` with the word lists the checks use, number formatting, the Whisper language, on-screen labels and default texts. English (`en`), Brazilian Portuguese (`pt-BR`) and **Spanish (`es`, #1)** ship. `newsreel locales` lists them.
- **`newsreel locales --check` (#2):** fails when a locale is missing a key that `en.json` has (or has one it doesn't); runs in CI and before every release. Word lists such as `voice.contractions` differ per language by design: only the section must exist.
- **Audio-only podcast file (#3):** `newsreel podcast-audio <episode>` writes `deliverables/<stem>.m4a` (AAC 128k from the mastered MP4 audio, no loudness filter) and records it in `outputs.podcast_audio`.
- **`newsreel podcast-check`**: confirms the episode is in the RSS feed (enclosure, date, season, episode) and listed on Apple Podcasts, and, **with Podcast Index (#4)**, on the apps that read it when `platforms.directories.podcast_index.feed_id` and the `PODCAST_INDEX_API_KEY` / `PODCAST_INDEX_API_SECRET` environment variables are set. Spotify and Amazon Music are listed as manual checks.
- **Docker image on GHCR (#5):** every `v*` tag publishes `ghcr.io/iahojenews/newsreel` (version, `major.minor`, `latest`) with a provenance attestation.
- **Ready for PyPI (#6):** `newsreel setup-engine` and `newsreel init-project` ship the render engine and the project template as package data; `newsreel demo-media` downloads the demo Short from the GitHub release; the version comes from the Git tag (`setuptools-scm`); `release.yml` builds the wheel on each tag and publishes it with PyPI's trusted publisher once `PYPI_PUBLISH` is set (see `docs/pypi.md`).
- **TikTok Content Posting API** publisher (`newsreel publish-tiktok`, experimental): dry run by default, `--send` to post, chunked upload, status polling, `is_aigc` label, token read from `NEWSREEL_TIKTOK_TOKEN` or `~/.newsreel/`. Tests with a fake transport.
- **YouTube quota handling**: readable errors for `quotaExceeded`, `rateLimitExceeded`, `uploadLimitExceeded`, auth and 5xx, a `quota_estimate` in the dry run, and steps that failed after the upload kept in `distribution_pending`.
- **Docker**: `Dockerfile` and `docker-compose.yml`; CI builds the image and renders the demo inside it.
- User documentation in `docs/`: quickstart, demo, architecture, Docker, YouTube, TikTok, Substack, podcast, FAQ, PyPI, roadmap, going-public checklist.
- `SECURITY.md`; frame of the demo in `docs/img/`.

### Changed
- **Everything in the repository is now in English**: code, messages, the Claude Code skill (references renamed, e.g. `roteiro.md` → `script.md`), docs, examples' metadata and the config example. The example config now uses `en-US` and `America/New_York`.
- Manifest values renamed: `edition_kind` is `daily`, `weekly`, `explainer` or `special`; emotions are `neutral`, `curious`, `confident`, `surprised`, `suspense`, `calm`, `light`; dossier dimensions and report keys are in English; output files are `-description.txt`, `-cover.png`, `-mobile.png`, `-podcast-cover.png`.
- `platforms.substack.rss_url` and `platforms.directories` (Apple Podcasts, Spotify, Amazon Music, Podcast Index) added to the config; TikTok slots in the example start at 19:00.
- `.gitignore` now ignores the whole `brand/` folder.

### Fixed
- The documented Node.js requirement was 20+, but HyperFrames 0.10.23 needs **22.19+**; the docs, installer notes and Docker image now say so, and `newsreel doctor` checks the version.

**Migrating from 0.1.0:** a channel in Portuguese sets `"language": "pt-BR"` and renames the manifest values above (`check-voice-text` names any old emotion it finds); `forbidden_closings` and `legal_notice` can be left empty to use the locale's defaults.

## [0.1.0] — 2026-12-08

First public version of the package and the skill.

### Added
- Guided research with coverage window, date evidence and history of previous editions.
- Script checks: natural speech, voice text (spoken form, emotion, pause) and depth (dossier per story and per repository).
- Local voice with VoxCPM2 and a per-turn voice check with Whisper (`voice-check --fix` re-synthesizes with another seed).
- Scene engine on HyperFrames: 3D objects, every action on its spoken word, a gate on still stretches, layout audit.
- Audio master at -14 LUFS, true peak ≤ -1 dBTP.
- A/B/C thumbnails, Short and podcast covers, description with UTM links, podcast article with sources.
- `validate --release` gate before publishing.
- YouTube publishing by browser or by the YouTube Data API (`publish-youtube`).
- `newsreel demo`: renders a real published Short from its finished narration, without the voice model.
- Installers for Windows and macOS/Linux; CI on Ubuntu and Windows.

[Unreleased]: https://github.com/iahojenews/newsreel/compare/v0.2.1...HEAD
[0.2.1]: https://github.com/iahojenews/newsreel/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/iahojenews/newsreel/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/iahojenews/newsreel/releases/tag/v0.1.0
