# Newsreel: open-source AI video generator for YouTube, Shorts, TikTok and podcasts, running on your own computer

[![Latest release](https://img.shields.io/github/v/release/iahojenews/newsreel?label=download)](https://github.com/iahojenews/newsreel/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/iahojenews/newsreel/total.svg)](https://github.com/iahojenews/newsreel/releases)
![macOS and Windows](https://img.shields.io/badge/app-macOS%20%7C%20Windows-lightgrey.svg)
[![CI](https://github.com/iahojenews/newsreel/actions/workflows/ci.yml/badge.svg)](https://github.com/iahojenews/newsreel/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/iahojenews/newsreel/badge)](https://scorecard.dev/viewer/?uri=github.com/iahojenews/newsreel)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

**Newsreel is a free, local-first desktop app that turns a channel idea into finished videos, Shorts and podcasts: it researches with verified sources, writes the script, narrates in your own cloned voice, animates the scenes, renders the video and publishes it through the official APIs of YouTube, TikTok, Instagram, Facebook, Threads, X, LinkedIn and Bluesky (some still waiting on each platform's app review: see [publishing status](#publishing-status)). No subscription, no cloud of ours, no paid AI licence required.**

**[Download for macOS or Windows](https://github.com/iahojenews/newsreel/releases/latest)** · [Website](https://newsreel.iahoje.news/) · [Documentation](docs/README.md) · [FAQ](#faq) · [Em português](#em-português)

<img src="docs/demo.gif" alt="A Short made with newsreel" width="270" align="right">

You describe a channel — what it covers, in which language, with which voice and brand, how often it publishes, and where — and Newsreel runs the production line on your computer: research with verified sources, a script, narration in your voice, animated scenes, a 16:9 episode or a chaptered long-form video, vertical Shorts, thumbnails for A/B testing, an article and podcast feed, and publication through the platforms' official APIs (YouTube, TikTok, Threads, Instagram, Facebook, Bluesky, X, LinkedIn). A daily news channel is one configuration of it, not the product: the setup wizard also starts long-form video and audio-podcast channels, and existing channels can import their history so learning does not start from zero.

The `newsreel` package does the mechanical work and **blocks** what usually goes wrong: a fact outside its date, a word the synthetic voice garbled, a scene that sits still, text outside its frame, a link without a source. An agent does the editorial work today (Claude Code, following the bundled skill); the writing itself can run on a local model instead, and `newsreel local-first-check` audits, step by step, exactly which parts of your configuration still assume a paid licence and which are already free ([docs/local-first.md](docs/local-first.md)).

Everything runs locally, with open tools:

| Part | Tool |
|---|---|
| Voice (cloned from your reference) | [VoxCPM2](https://github.com/OpenBMB/VoxCPM) |
| Voice check and captions | [Whisper](https://github.com/openai/whisper) |
| Scenes and render | [HyperFrames](https://www.npmjs.com/package/hyperframes) + GSAP + Iconify, with 3D scenes in [three.js](https://threejs.org) |
| Audio (-14 LUFS master) | FFmpeg |
| Publishing | the official APIs, connected from the app with each platform's own sign-in: YouTube, TikTok, Threads, Instagram, Facebook, Bluesky, X and LinkedIn (or your browser, with Claude in Chrome) |
| Writing | a local model (Ollama, llama.cpp, LM Studio), Claude, or a hybrid of both — your choice, measured on a golden set |
| Daily routine | a scheduled task (Claude Code, cron or Task Scheduler) |
| App | a native desktop app for macOS and Windows (Qt, in each system's own look) |

<br clear="right">

## Install the app

Download the installer for your system from the [website](https://newsreel.iahoje.news/) or the [latest release](https://github.com/iahojenews/newsreel/releases/latest): `newsreel-<version>-mac.dmg` for macOS, `newsreel-<version>-windows-setup.exe` for Windows. It installs in your own user folder, with no administrator rights, and opens the app.

- **Welcome wizard.** The first start asks what the channel makes, its name and language, who writes (a local model, Claude, or both), the look and the schedule, and installs the missing parts (voice, render engine, fonts, a local model that fits your hardware) with a button and a progress bar each.
- **Ready examples.** The Episodes screen opens finished example videos at once, so you see what Newsreel makes before producing anything.
- **Production in the app.** Home starts and follows production; the script is reviewed before the voice, turn by turn, with the fact check of each claim against its sources; titles, thumbnails, Shorts, SEO and a podcast feed come out of each episode.
- **Publishing accounts.** Publishing › Accounts › **Connect** signs in on the platform's own page (OAuth): YouTube, TikTok, X and LinkedIn answer straight to the app on 127.0.0.1; Facebook, Instagram and Threads go through the project's https page, and one Meta sign-in fills the Page and its linked Instagram. Bluesky uses an app password. It is one button: the app carries the project's official apps (public IDs only), and your own developer app is an advanced option. Not every platform has finished its app review yet: see [publishing status](#publishing-status). Tokens stay on your computer, and nothing is posted without your approval.
- **Updates.** The app checks for a new release once a day and only asks; your channel's data is kept on an update.

More in [docs/desktop-app.md](docs/desktop-app.md).

| Home | Voice |
|---|---|
| <img src="docs/img/app-home.png" alt="Newsreel desktop app: the Home screen with the next episode, what waits for approval and the setup checklist" width="400"> | <img src="docs/img/app-voice.png" alt="Newsreel desktop app: the Voice screen, where you record or choose the reference for voice cloning" width="400"> |
| **Model** | **Publishing** |
| <img src="docs/img/app-model.png" alt="Newsreel desktop app: the Model screen, choosing Claude Code, a local LLM or both to write the scripts" width="400"> | <img src="docs/img/app-publishing.png" alt="Newsreel desktop app: the Publishing screen with one-click Connect for YouTube, TikTok, Instagram, Threads and more" width="400"> |

## Features

- **AI script writing with verified sources.** Every fact needs a source and a date; a fact outside the edition's day, an unsourced claim or a repeated story is blocked before the voice.
- **Voice cloning and text-to-speech on your machine** with VoxCPM2, checked word by word with Whisper, in English, Brazilian Portuguese, Spanish, French, German and Italian, with dubbing between them.
- **Animated scenes and video render** (HyperFrames, GSAP, FFmpeg): a 16:9 episode, a chaptered long-form video, vertical Shorts for YouTube Shorts, TikTok and Reels, captions, A/B thumbnails and a −14 LUFS audio master.
- **Publishing automation through official APIs**, one-click Connect per platform, per-channel times and a publishing queue. Nothing goes out without your approval.
- **Local LLM or Claude, your pick**: Ollama, llama.cpp or LM Studio for a fully local, private and free pipeline, Claude for the best quality, or a hybrid; the app recommends a model for your hardware.
- **Podcast and newsletter** from the same script: an article with every source and a ready podcast folder (audio, covers, `feed.xml`) to upload to the podcast host of your choice.
- **Learns from your own metrics**: experiments, A/B thumbnail tests and a Thompson Sampling bandit, gated by off-policy evaluation.
- **Several channels, any niche**: daily news, explainers, tutorials, lists, reviews, long-form, faceless or with your own voice.

## How it compares

| | Newsreel | Cloud AI video generators | Scheduling tools | Editing by hand |
|---|---|---|---|---|
| Price | free, open source (MIT) | monthly subscription, per-minute credits | monthly subscription | your time |
| Where it runs | your computer | their servers | their servers | your computer |
| Research and fact check | built in, with sources and dates | rarely | no | manual |
| Voice | your own cloned voice, locally | stock or cloud-cloned voices | no | you record |
| Publishing | official APIs, 9 platforms | export, sometimes a few platforms | yes | manual uploads |
| Your files and tokens | stay on your machine | uploaded | uploaded | stay with you |

## For developers

Everything below is for contributors, agents, servers and Linux, where there is no installer: the app above needs none of it.

### Run the demo from a clone

Needs Python 3.10–3.12, Node.js 22.19+ and FFmpeg. The demo renders a **real, published Short** from its finished narration, so it does not download the voice model.

```bash
git clone https://github.com/iahojenews/newsreel.git && cd newsreel
python -m venv .venv && .venv/bin/pip install -e .          # Windows: .venv\Scripts\pip install -e .
cd engine && npm ci && npx hyperframes browser ensure && cd ..
python -m newsreel demo                                      # writes episodes/demo-openui/.../openui-short.mp4
```

Or build the Docker image from the clone and run it there (releases no longer publish an image): `docker compose run --rm newsreel demo`.

<img src="docs/img/demo-frame.png" alt="A frame of the demo Short: the number 1.306 counting up" width="270">

More in [docs/demo.md](docs/demo.md) and [docs/docker.md](docs/docker.md).

### Your own channel from a clone

```bash
bash install/install.sh                                          # macOS/Linux
powershell -ExecutionPolicy Bypass -File install\install.ps1      # Windows
```
From a clone, the installer puts in the minimum and opens the **setup wizard** in your browser (English or Brazilian Portuguese). The wizard checks this computer, recommends the best local LLM for each task for your hardware, installs what you pick (video engine, fonts, voice, captions, a local model) with live progress, and walks you through the kind of channel, language, brand, accounts and schedule. Agents and servers: `--full` / `-Full` installs everything without the wizard. Details in [docs/setup-wizard.md](docs/setup-wizard.md).

Then open the folder in Claude Code and ask **"set up my channel"**, **"produce today's edition"** or **"schedule the daily routine"**. The skill in [`.claude/skills/newsreel/SKILL.md`](.claude/skills/newsreel/SKILL.md) drives each step. Start with the [quickstart](docs/quickstart.md). To run the writing on a local model with no paid licence, see [docs/local-first.md](docs/local-first.md) and [docs/local-llm.md](docs/local-llm.md) — and measure the model on the golden set before trusting it.

**Delivery language.** The repository, the skill and the code are in English; what the channel delivers (script, captions, on-screen labels, description, article) is in the language set in `config/channel.json → channel.language`. English (`en-US`), Brazilian Portuguese (`pt-BR`), Spanish (`es`), French, German and Italian ship today, and an episode can be dubbed into another of them with the same voice; adding one is a locale file ([languages guide](.claude/skills/newsreel/references/languages.md)).

## Publishing status

What works today with the one-button Connect in the app:

| Platform | Status |
|---|---|
| YouTube and YouTube Shorts | works; uploads stay **private** until Google approves the project's app |
| Instagram, Facebook, Threads | works for accounts added as **testers** until Meta's app review |
| TikTok | needs your own TikTok developer app; posts stay **private** until TikTok's audit |
| LinkedIn | needs your own LinkedIn developer app |
| X | needs API credits on your own X developer account (pay per use) |
| Bluesky | works (app password) |

There is no podcast-host API: the app makes the podcast files (audio, covers, article, `feed.xml`) and you upload them to the host you use.

## What it makes

| Format | How |
|---|---|
| Daily news episode + Shorts | `content.type: news-episode` |
| Long-form video | `content.type: long-form` — chaptered script, retention structure, its own thumbnails ([docs/long-form.md](docs/long-form.md)) |
| Explainer, tutorial, list, story, review, curiosities | each kind with its own script structure; series give a channel recurring formats with their own days, length and playlist |
| Audio podcast | `content.type: podcast` — episode, article and a ready podcast folder (audio, covers, `feed.xml`) |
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

[Website](https://newsreel.iahoje.news/) · [Desktop app](docs/desktop-app.md) · [Quickstart](docs/quickstart.md) · [Setup wizard](docs/setup-wizard.md) · [Demo](docs/demo.md) · [Architecture](docs/architecture.md) · [Docker](docs/docker.md) · [YouTube](docs/youtube.md) · [TikTok](docs/tiktok.md) · [Other platforms](docs/distribution.md) · [Several channels](docs/channels.md) · [Podcast](docs/podcast.md) · [FAQ](docs/faq.md) · [Branches and releases](docs/branching.md) · [Configuration](docs/configuration.md) · [Staging](docs/staging.md) · [Local UI security](docs/ui-security.md) · [Local and hybrid LLM](docs/local-llm.md) · [LLM decision record](docs/llm-decision.md) · [LoRA preparation](docs/lora.md) · [Roadmap](docs/roadmap.md) · [Local-first audit](docs/local-first.md) · [Long-form video](docs/long-form.md) · [Thumbnail bandit and OPE](docs/bandit.md) · [Third-party scheduler decision](docs/scheduler-decision.md)

## FAQ

**Is Newsreel free?** Yes. The app and the code are free and open source under the MIT license, and the models it installs are open. You can run the whole pipeline with a local LLM and pay nothing; Claude is optional.

**Does it need a GPU or the cloud?** No. It runs on a regular Mac or Windows PC; an NVIDIA GPU or Apple Silicon only makes the voice faster. Nothing is uploaded except what you choose to publish.

**Can it make faceless YouTube channels and TikTok videos automatically?** It produces the episode, the Shorts, thumbnails, titles, descriptions and tags, and publishes on your schedule after you approve. It is built for consistent, sourced channels, not for spam: platforms require the AI label, and Newsreel sets it.

**Which languages?** The app is in English and Brazilian Portuguese; channels deliver in English, Portuguese, Spanish, French, German or Italian.

**Is it a YouTube automation tool, a text-to-video tool or a podcast tool?** All three, from one script: video, Shorts, article and podcast feed.

More answers in [docs/faq.md](docs/faq.md).

## Em português

O **Newsreel** é um app gratuito e de código aberto para **macOS e Windows** que cria vídeos, Shorts e podcasts com IA no seu próprio computador: pesquisa com fontes verificadas, escreve o roteiro, narra com a sua voz clonada, anima as cenas, renderiza e publica no YouTube, TikTok, Instagram, Facebook, Threads, X, LinkedIn e Bluesky pelas APIs oficiais (algumas ainda aguardam a análise de cada plataforma; veja o [status de publicação](#publishing-status)). Funciona com modelo de IA local (Ollama, llama.cpp, LM Studio) ou com o Claude, sem assinatura. O app e o site estão em português; [baixe o instalador](https://github.com/iahojenews/newsreel/releases/latest) ou veja o [site](https://newsreel.iahoje.news/).

## Responsibility

- **Voice:** clone only your own voice or that of someone who agreed in writing. Label the content as AI-generated or altered on each platform.
- **Facts:** the agent only uses facts with a verified source and date, but editorial responsibility is the publisher's. Review before publishing.
- **Platforms:** follow each one's terms. Passwords, CAPTCHAs and two-step verification stay with you; nothing publishes without your approval.

## Credits

Newsreel was created by **Felipe Venturini** ([@felipe-venturini](https://github.com/felipe-venturini)), with the help and support of **Sioux** ([@sioux1to1](https://github.com/sioux1to1)).


The 3D scenes (`spin`, `columns`, `swarm`) are drawn with [three.js](https://github.com/mrdoob/three.js) by Ricardo Cabello (mrdoob) and the three.js authors, under the MIT License. The render copies its license file next to the library in every video project (`assets/three/LICENSE`).

## Contributing, security and license

See [CONTRIBUTING.md](CONTRIBUTING.md), the [code of conduct](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md); for LLMs and agents, [llms.txt](llms.txt); the [privacy policy](https://newsreel.iahoje.news/privacy.html) and [terms](https://newsreel.iahoje.news/terms.html) cover the app and its publishing accounts; changes are in [CHANGELOG.md](CHANGELOG.md). Code under [MIT](LICENSE). The example media (audio and video in `examples/openui` and `docs/`) belongs to the IA Hoje channel and is under [CC BY-NC 4.0](examples/LICENSE-MEDIA.md): use it to test, not to republish. Models and libraries the installer downloads have their own licenses (VoxCPM2 and HyperFrames: Apache-2.0; Whisper, GSAP and three.js: MIT; fonts: OFL).
