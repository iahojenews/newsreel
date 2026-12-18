# FAQ

**Do I need a GPU?**
No. The voice runs on CPU at about 2 turns per minute, so a 10-minute episode takes ~40 minutes to synthesize. An NVIDIA GPU makes it ~5x faster. Rendering and Whisper run fine on CPU.

**Does it cost anything to run?**
The tools and models are free and open. You pay for your machine and electricity; the writing can run on a local model with no paid AI licence (`llm.mode: local`), while research and unattended scheduling still assume the agent today — `newsreel local-first-check` audits your exact configuration step by step ([local-first.md](local-first.md)). The platform APIs are free within their quotas (X bills per use).

**Which languages can the channel be in?**
English, Brazilian Portuguese and Spanish ship with the project. Set `channel.language`. Another language needs a locale file (word lists and labels, about an hour with a native speaker) and the voice model must speak it (VoxCPM2 is multilingual). See the [languages guide](../.claude/skills/newsreel/references/languages.md).

**Can I clone a celebrity's or a narrator's voice?**
No. Use your own voice or one whose owner agreed in writing. Platforms also require you to label synthetic voices and visuals; newsreel marks the content as AI-generated where the platform allows.

**Does the agent make things up?**
The skill forbids it and the validator blocks the common cases: every story needs a source, a verified date inside the coverage day and date evidence; every turn's sources must exist; a story already covered is blocked unless it brings a new fact. The editorial responsibility is still yours: read before publishing.

**Why does `validate --release` fail on things that look fine?**
Each rule there once caused a real problem (a garbled word, a missing source link, an expired check after the script changed). Fix the cause, never the limit.

**Can it publish without my browser open?**
Yes, with the APIs: `nr publish-youtube` and `nr publish-tiktok --send`. The A/B test, end screen, pinned comment and "Related video" still need the browser, because the YouTube API does not offer them.

**How does the podcast reach Spotify and Apple Podcasts?**
Substack has no publishing API, so the app does not post there. It makes the podcast files (audio, covers, article and `feed.xml`); upload them to the podcast host you use. If you run newsreel with an agent, it can post to Substack in your own signed-in browser, as described in [substack.md](substack.md).

**Why are Shorts 61–90 seconds?**
TikTok's rewards program pays only videos over one minute; the same Short goes to YouTube and TikTok.

**Where is my data?**
On your machine: `config/channel.json`, `episodes/`, `data/` and `brand/voice/`, all outside Git. API tokens live in `~/.newsreel/`.

**How do I report a security problem?**
Privately, as described in [SECURITY.md](../SECURITY.md).
