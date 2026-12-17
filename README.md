# newsreel

[![CI](https://github.com/iahojenews/newsreel/actions/workflows/ci.yml/badge.svg)](https://github.com/iahojenews/newsreel/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/newsreel.svg)](https://pypi.org/project/newsreel/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.10–3.12](https://img.shields.io/badge/python-3.10%E2%80%933.12-blue.svg)
![Built for Claude Code](https://img.shields.io/badge/agent-Claude%20Code-orange.svg)

**A local-first content platform: define the subject, the theme and the frequency, and produce posts, videos and podcasts on your own machine — with no paid AI licence required.**

**Website, downloads, privacy and terms: [iahojenews.github.io/newsreel](https://iahojenews.github.io/newsreel/)**

<img src="docs/demo.gif" alt="A Short made with newsreel" width="270" align="right">

You describe a channel — what it covers, in which language, with which voice and brand, how often it publishes, and where — and newsreel runs the production line on your computer: research with verified sources, a script, narration in your voice, animated scenes, a 16:9 episode or a chaptered long-form video, vertical Shorts, thumbnails for A/B testing, an article and podcast feed, and publication through the platforms' official APIs (YouTube, TikTok, Threads, Instagram, Facebook, Bluesky, X, LinkedIn, Substack). A daily news channel is one configuration of it, not the product: the setup wizard also starts long-form video and audio-podcast channels, and existing channels can import their history so learning does not start from zero.

The `newsreel` package does the mechanical work and **blocks** what usually goes wrong: a fact outside its date, a word the synthetic voice garbled, a scene that sits still, text outside its frame, a link without a source. An agent does the editorial work today (Claude Code, following the bundled skill); the writing itself can run on a local model instead, and `newsreel local-first-check` audits, step by step, exactly which parts of your configuration still assume a paid licence and which are already free ([docs/local-first.md](docs/local-first.md)).

Everything runs locally, with open tools:

| Part | Tool |
|---|---|
| Voice (cloned from your reference) | [VoxCPM2](https://github.com/OpenBMB/VoxCPM) |
| Voice check and captions | [Whisper](https://github.com/openai/whisper) |
| Scenes and render | [HyperFrames](https://www.npmjs.com/package/hyperframes) + GSAP + Iconify |
| Audio (-14 LUFS master) | FFmpeg |
| Publishing | the official APIs, connected from the app with each platform's own sign-in: YouTube, TikTok, Threads, Instagram, Facebook, Bluesky, X and LinkedIn (or your browser, with Claude in Chrome) |
| Writing | a local model (Ollama, llama.cpp, LM Studio), Claude, or a hybrid of both — your choice, measured on a golden set |
| Daily routine | a scheduled task (Claude Code, cron or Task Scheduler) |
| App | a native desktop app for macOS and Windows (Qt, in each system's own look) |

<br clear="right">

## Install the app

Download the installer for your system from the [website](https://iahojenews.github.io/newsreel/) or the [latest release](https://github.com/iahojenews/newsreel/releases/latest): `newsreel-<version>-mac.dmg` for macOS, `newsreel-<version>-windows-setup.exe` for Windows. It installs in your own user folder, with no administrator rights, and opens the app.

- **Welcome wizard.** The first start asks what the channel makes, its name and language, who writes (a local model, Claude, or both), the look and the schedule, and installs the missing parts (voice, render engine, fonts, a local model that fits your hardware) with a button and a progress bar each.
- **Ready examples.** The Episodes screen opens finished example videos at once, so you see what newsreel makes before producing anything.
- **Production in the app.** Home starts and follows production; the script is reviewed before the voice, turn by turn, with the fact check of each claim against its sources; titles, thumbnails, Shorts, SEO and a podcast feed come out of each episode.
- **Publishing accounts.** Publishing › Accounts › **Connect** signs in on the platform's own page (OAuth): YouTube, TikTok, X and LinkedIn answer straight to the app on 127.0.0.1; Facebook, Instagram and Threads go through the project's https page, and one Meta sign-in fills the Page and its linked Instagram. Bluesky uses an app password. It is one button: the app carries the project's official apps (public IDs only), and your own developer app is an advanced option. Tokens stay on your computer, and nothing is posted without your approval.
- **Updates.** The app checks for a new release once a day and only asks; your channel's data is kept on an update.

More in [docs/desktop-app.md](docs/desktop-app.md). Prefer the terminal or a server? Read on.

## Run the demo in 5 minutes

Needs Python 3.10–3.12, Node.js 22.19+ and FFmpeg. The demo renders a **real, published Short** from its finished narration, so it does not download the voice model.

```bash
git clone https://github.com/iahojenews/newsreel.git && cd newsreel
python -m venv .venv && .venv/bin/pip install -e .          # Windows: .venv\Scripts\pip install -e .
cd engine && npm ci && npx hyperframes browser ensure && cd ..
python -m newsreel demo                                      # writes episodes/demo-openui/.../openui-short.mp4
```

The Python package is also on PyPI (`pip install newsreel`); the clone above is still the way to run the whole project, since it carries the engine, the examples and the agent skill.

Or with Docker, nothing else installed:
```bash
docker compose run --rm newsreel demo
```
Or pull the published image instead of building it: `docker pull ghcr.io/iahojenews/newsreel:latest` (published on every v* tag).

<img src="docs/img/demo-frame.png" alt="A frame of the demo Short: the number 1.306 counting up" width="270">

More in [docs/demo.md](docs/demo.md) and [docs/docker.md](docs/docker.md).

## Your own channel from a clone

```bash
bash install/install.sh                                          # macOS/Linux
powershell -ExecutionPolicy Bypass -File install\install.ps1      # Windows
```
From a clone, the installer puts in the minimum and opens the **setup wizard** in your browser (English or Brazilian Portuguese). The wizard checks this computer, recommends the best local LLM for each task for your hardware, installs what you pick (video engine, fonts, voice, captions, a local model) with live progress, and walks you through the kind of channel, language, brand, accounts and schedule. Agents and servers: `--full` / `-Full` installs everything without the wizard. Details in [docs/setup-wizard.md](docs/setup-wizard.md).

Then open the folder in Claude Code and ask **"set up my channel"**, **"produce today's edition"** or **"schedule the daily routine"**. The skill in [`.claude/skills/newsreel/SKILL.md`](.claude/skills/newsreel/SKILL.md) drives each step. Start with the [quickstart](docs/quickstart.md). To run the writing on a local model with no paid licence, see [docs/local-first.md](docs/local-first.md) and [docs/local-llm.md](docs/local-llm.md) — and measure the model on the golden set before trusting it.

**Delivery language.** The repository, the skill and the code are in English; what the channel delivers (script, captions, on-screen labels, description, article) is in the language set in `config/channel.json → channel.language`. English (`en-US`), Brazilian Portuguese (`pt-BR`), Spanish (`es`), French, German and Italian ship today, and an episode can be dubbed into another of them with the same voice; adding one is a locale file ([languages guide](.claude/skills/newsreel/references/languages.md)).

## Why Substack

The episode is published as a podcast on **Substack**: one post carries the video file and the full article with every source. Substack turns that post into the show's **RSS feed**, and Apple Podcasts, Spotify, Amazon Music and the other apps read the feed and list the episode on their own. Publish once, appear everywhere; `newsreel podcast-check` confirms it the next morning. Details in [docs/substack.md](docs/substack.md).

```
newsreel ──► Substack post ──► RSS feed ──► Apple Podcasts · Spotify · Amazon Music · ...
```

## What it makes

| Format | How |
|---|---|
| Daily news episode + Shorts | `content.type: news-episode` |
| Long-form video | `content.type: long-form` — chaptered script, retention structure, its own thumbnails ([docs/long-form.md](docs/long-form.md)) |
| Explainer, tutorial, list, story, review, curiosities | each kind with its own script structure; series give a channel recurring formats with their own days, length and playlist |
| Audio podcast | `content.type: podcast` — episode, article and RSS feed through Substack, or a ready podcast folder (audio, covers, `feed.xml`) |
| Newsletter and blog post | the article with its sources, from the same script |
| Social posts | each Short on Threads, Instagram, Facebook, Bluesky, X and LinkedIn, per-channel platforms and times ([docs/distribution.md](docs/distribution.md)); an optional third-party scheduler (Buffer/Metricool) can act as MVP/fallback ([docs/scheduler-decision.md](docs/scheduler-decision.md)) |

And it learns from what it publishes: fixed measurement windows, preregistered experiments, a Thompson Sampling bandit over thumbnail archetypes with an exploration floor, and off-policy evaluation (IPS/Doubly Robust) before any new policy is promoted ([docs/bandit.md](docs/bandit.md)).

## Commands

```
newsreel doctor                         check the installation
newsreel env                            production or staging, and where this folder's data lives
newsreel demo                           render the example Short
newsreel init                           create today's edition
newsreel produce <unit>                 checks, voice, voice check, captions, scenes and render
newsreel thumbs <episode>               A/B/C thumbnails
newsreel references <episode>           open every source used and confirm it exists and matches its title
newsreel thumb-published <episode> A    record which thumbnail went on air (or A B C and --winner)
newsreel validate <unit> --release      everything that must pass before publishing
newsreel golden-eval <label>            score a model on the golden set (fact, date, checks); golden-blind for style
newsreel config-check                    validate config/channel.json (also config-backups, config-restore; ui extra)
newsreel app                            the native desktop app (gui extra); the installers open it
newsreel serve                          local web UI on 127.0.0.1 with a token per start (ui extra; also preview-brand, preview-voice)
newsreel hardware                       this computer, and the best local LLM per task that fits it
newsreel master-check <unit>            the MP4 against the master contract and each platform's limits
newsreel metadata <unit>                title, description, tags, cover and AI label per platform
newsreel publish-youtube <unit>         upload through the YouTube API (optional)
newsreel publish-tiktok <short> --send  post through the TikTok API (optional, experimental)
newsreel publish-social bluesky <short>  dry run of a Threads/Instagram/Facebook/Bluesky/X/LinkedIn post (--send posts)
newsreel queue-plan <short>            queue a Short on every platform the channel uses, each at its own time
newsreel queue-add <unit> --platform P  queue a post (optionally --at TIME); queue-run publishes what is due
newsreel queue-status                   jobs that need a person and next jobs (also queue-cancel, queue-resolve)
newsreel channel-import --platform P     past videos of an existing channel as the baseline (nothing invented)
newsreel podcast-check <episode>        is the episode in the RSS feed and on Apple Podcasts?
newsreel podcast-audio <episode>      audio-only file from the episode's MP4
newsreel secrets-status                 where each token lives and when it expires (alerts 7 days before)
newsreel locales                        delivery languages available
newsreel locales --check              fail if a locale is missing or has extra keys
newsreel setup-engine [folder]        install the render engine from the wheel
newsreel init-project <folder>        start a new channel folder
newsreel demo-media                   download the demo media
newsreel cost-report                  tokens, minutes and $ per episode (cost-mark / cost-import)
newsreel draft <episode>              script draft through the configured LLM (Claude, API or local; hybrid/local modes)
newsreel judge <episode>              a model checks each turn against its sources (advisory); llm-check, golden-draft, golden-judge
newsreel llm-poc --plan               local candidate shortlist and fit; llm-poc compares 2-3 models on the golden set
newsreel golden-locale-report <label> quality per locale (pt-BR, en, es); llm-decision builds ADR-002 from metrics
newsreel lora-dataset                 LoRA preparation only (dataset, config, before/after); trains nothing
newsreel longform-init <slug>         a chaptered long-form video unit (longform-plan, longform-check, longform-chapters)
newsreel bandit-choose                next thumbnail archetype (Thompson Sampling + exploration floor); bandit-status, bandit-update
newsreel ope-check <log> --policy P   off-policy evaluation (IPS/DR) and the promotion gate for a new policy
newsreel scheduler-plan <short>       queue through Buffer/Metricool instead (opt-in, dry run unless --send)
newsreel local-first-check            audit the default path for paid AI licences, step by step
```
Experiments and measurement: `newsreel windows`, `experiment-new`, `experiment-start`, `experiment-assign`, `experiment-log` ([metrics guide](.claude/skills/newsreel/references/metrics.md)). Full list: `newsreel -h`.

## Documentation

[Website](https://iahojenews.github.io/newsreel/) · [Desktop app](docs/desktop-app.md) · [Quickstart](docs/quickstart.md) · [Setup wizard](docs/setup-wizard.md) · [Demo](docs/demo.md) · [Architecture](docs/architecture.md) · [Docker](docs/docker.md) · [YouTube](docs/youtube.md) · [TikTok](docs/tiktok.md) · [Other platforms](docs/distribution.md) · [Several channels](docs/channels.md) · [Substack](docs/substack.md) · [Podcast](docs/podcast.md) · [FAQ](docs/faq.md) · [Branches and releases](docs/branching.md) · [Configuration](docs/configuration.md) · [Staging](docs/staging.md) · [Local UI security](docs/ui-security.md) · [Local and hybrid LLM](docs/local-llm.md) · [LLM decision record](docs/llm-decision.md) · [LoRA preparation](docs/lora.md) · [Roadmap](docs/roadmap.md) · [Local-first audit](docs/local-first.md) · [Long-form video](docs/long-form.md) · [Thumbnail bandit and OPE](docs/bandit.md) · [Third-party scheduler decision](docs/scheduler-decision.md)

## Responsibility

- **Voice:** clone only your own voice or that of someone who agreed in writing. Label the content as AI-generated or altered on each platform.
- **Facts:** the agent only uses facts with a verified source and date, but editorial responsibility is the publisher's. Review before publishing.
- **Platforms:** follow each one's terms. Passwords, CAPTCHAs and two-step verification stay with you; nothing publishes without your approval.

## Credits

newsreel was created by **Felipe Venturini** ([@felipe-venturini](https://github.com/felipe-venturini)), with the help and support of **Sioux** ([@sioux1to1](https://github.com/sioux1to1)).

## Contributing, security and license

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md); the [privacy policy](https://iahojenews.github.io/newsreel/privacy.html) and [terms](https://iahojenews.github.io/newsreel/terms.html) cover the app and its publishing accounts; changes are in [CHANGELOG.md](CHANGELOG.md). Code under [MIT](LICENSE). The example media (audio and video in `examples/openui` and `docs/`) belongs to the IA Hoje channel and is under [CC BY-NC 4.0](examples/LICENSE-MEDIA.md): use it to test, not to republish. Models and libraries the installer downloads have their own licenses (VoxCPM2 and HyperFrames: Apache-2.0; Whisper: MIT; fonts: OFL).
