# Quickstart

From clone to your first episode. Budget an afternoon: most of it is downloads and recording your voice.

The easiest start is the **desktop app** for macOS or Windows: download the installer from the [website](https://iahojenews.github.io/newsreel/) or the [latest release](https://github.com/iahojenews/newsreel/releases/latest), and its welcome wizard does the steps below for you ([desktop-app.md](desktop-app.md)). This page is the path from a clone, for agents, servers and anyone who prefers the terminal.

## 1. Install

You need Python 3.10–3.12, Node.js 22.19+, FFmpeg and ~15 GB of disk (details in the [install guide](../.claude/skills/newsreel/references/01-install.md)).

```bash
git clone https://github.com/iahojenews/newsreel.git
cd newsreel
bash install/install.sh                                         # macOS/Linux
powershell -ExecutionPolicy Bypass -File install\install.ps1     # Windows
```
By default the installer sets up the minimum and opens the [setup wizard](setup-wizard.md) in your browser, which does the rest step by step. To install everything from the terminal instead, add `--full` (macOS/Linux) or `-Full` (Windows; `-Cuda` with an NVIDIA GPU).

The full install creates two Python environments (`.venv` for video and checks, `.venv-tts` for the voice), downloads the VoxCPM2 voice model, installs the HyperFrames render engine with its Chrome, downloads free fonts and creates `config/channel.json`.

Check it:
```bash
.venv/bin/python -m newsreel doctor        # Windows: .venv\Scripts\python.exe -m newsreel doctor
.venv/bin/python -m newsreel demo          # renders a real Short (see demo.md)
```

## 2. Configure your channel

Edit `config/channel.json`. The fields that matter first:

| Field | Example | Why |
|---|---|---|
| `channel.name`, `handle` | `"My AI Channel"` | shown on screen and at the end of Shorts |
| `channel.language` | `"en-US"` or `"pt-BR"` | **the delivery language**: script, captions, labels, description, article |
| `channel.timezone` | `"America/New_York"` | defines the "day" each edition covers |
| `channel.promise`, `audience` | | guide what stories get picked and how they are told |
| `brand.colors`, `brand.fonts`, `brand.logo` | | your look |
| `schedule.*` | `"06:00"` | when the episode and Shorts go live |
| `platforms.*` | | which platforms are on and how they publish |

Everything else has sensible defaults. The full table is in the [configuration guide](../.claude/skills/newsreel/references/02-configure.md).

## 3. Record your reference voice

10 to 20 seconds of **your own voice** (or someone who agreed in writing), in the delivery language, mono WAV, in a quiet room, saved as `brand/voice/reference.wav`. Never clone someone who did not consent.

## 4. Produce an edition

Open the folder in Claude Code and ask: **"produce today's edition"**. The agent follows the skill:

1. collects yesterday's facts with sources and verified dates,
2. writes the title, three thumbnails and the script (each turn with its scenes),
3. runs the checks (natural speech, voice text, depth), synthesizes the voice, checks each turn with Whisper, aligns captions, builds the scenes and renders with a -14 LUFS master,
4. writes the Shorts, the description, the podcast article,
5. runs `validate --release`, and only then publishes, if you authorized it.

Prefer to drive it yourself? The commands are in the [daily routine](../.claude/skills/newsreel/references/03-daily-routine.md).

## 5. Publish

- **YouTube:** by browser (default) or by API: [youtube.md](youtube.md).
- **TikTok:** by browser (default) or by the official API (experimental): [tiktok.md](tiktok.md).
- **Threads, Instagram, Facebook, Bluesky, X, LinkedIn:** through their official APIs, connected once (in the app: Publishing › Accounts › Connect): [distribution.md](distribution.md).
- **Podcast:** through Substack, whose RSS feed reaches Apple Podcasts, Spotify and Amazon Music: [substack.md](substack.md).

## 6. Schedule it

Ask Claude Code to **"schedule the daily routine"**. It creates a scheduled task from [the template](../.claude/skills/newsreel/templates/scheduled-task.md). Publishing happens only if you leave the authorization line in that prompt.
