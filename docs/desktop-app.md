# The desktop app

Newsreel ships as an app for macOS and Windows. It is the same project as the clone, with a native interface (Qt, in each system's own look, light and dark) instead of the terminal: `newsreel app`. The architecture decision is ADR-003 in [architecture.md](architecture.md).

## Install

Download the installer from the [website](https://newsreel.iahoje.news/) or the [latest release](https://github.com/iahojenews/newsreel/releases/latest):

| System | File | Where it installs |
|---|---|---|
| macOS | `newsreel-<version>-mac.dmg`: drag Newsreel to Applications | `~/Library/Application Support/Newsreel` |
| Windows | `newsreel-<version>-windows-setup.exe` | `%LOCALAPPDATA%\Newsreel`, with shortcuts in the Start menu and on the desktop |

Both install in your own user folder, with no administrator rights. The first start (and the first start after an update) copies the app there, keeps the channel's data, and builds its Python environment with [uv](https://docs.astral.sh/uv/); it takes a few minutes once. When uv is missing, the installer downloads one fixed version of it from uv's GitHub release (`UV_VERSION` in `packaging/mac/launcher.sh`, `$UvVersion` in `packaging/windows/install.ps1`; keep both equal). The macOS log is `~/Library/Application Support/Newsreel/launcher.log`; on Windows, `data/desktop.log` in the app folder.

The installers are built with `python packaging/build_installers.py [mac|windows]` (the `.dmg` needs macOS; the Windows setup `.exe` needs NSIS's `makensis`). They carry a snapshot of the repository, never a channel's data (`.gitignore` and `packaging/keep.txt`).

## First start

A **welcome wizard** opens the first time, for each new channel (File › Channel › New) and from Help › Welcome wizard: what the channel makes, the channel and its language, who writes (Claude Code, Codex, a local model, both, or a cloud model with your own key; the wizard checks that the choice works on this computer and shows which local model fits it), the host's voice (the voice model's own, or yours from a file or recorded right there, with your consent), where the news comes from (each source checked for news of the last two days, or suggested) or the first topics for other kinds of channel, the look, the schedule (with automatic production) and the parts to install, ending with a test of the voice and the look. Each step is saved as you go. The parts that are missing (the voice, the render engine with a portable Node.js, fonts, ffmpeg, a local model that fits your hardware) install from a button, with progress, and nothing opens a terminal window.

A short tour then points out the sidebar, the Home cards, Start production, search (Ctrl+K) and Feedback.

## What is in it

| Screen | What it does |
|---|---|
| Home | next episode, what waits for you, the last episode and the topic queue; starts and follows production with Pause and Continue |
| Episodes | finished videos with thumbnails, a player inside the app, the script with its sources, files, Shorts, Schedule publishing and dubbing into another language; the **ready examples** open at once |
| Review the script | from Episodes, before the voice: every turn editable, with the fact check of each claim against its sources; approve to make the video. It stops for this only when both "I review and approve every script before the voice" and "I approve each episode before it is published" are on: with the second off, the edition runs on its own to the end, and the AI fixes the facts and the sentences the voice would not say well |
| Topics, Calendar, Results | the topic queue, what went out and what is planned, numbers per episode with cost and production time |
| Channel, Brand, Voice, Schedule, Sources, Series, Shorts | the channel's settings, validated before saving (the same rules as `config/channel.json`) |
| Model, Publishing, Learning, Tools, Backups | who writes, accounts and the publishing queue, experiments, installs and checks, configuration backups |

Several channels live in one app: File › Channel switches, creates and exports them.

## Production

Start production on Home, or let the computer do it: Schedule › *Make it on its own at this time* creates a task of the computer that makes the episode when one is due, even with the app closed, and never publishes ([configuration.md](configuration.md) §Schedule).

Every writer goes through the same steps. Claude Code or Codex research and write the script, following the skill; a local or cloud model does it through `newsreel make`. From there it is the same for everyone: the fact check (a claim without a source is rewritten by the AI, and a rewrite that does not read as a clear sentence is sent back once and then refused, so the sentence is taken out instead), the review (when it is on), voice, captions, scenes, render, titles and thumbnails, Shorts. Model › *Who does each stage* picks the AI of each step: Claude Code, Codex, the model on this computer, the Claude API or a cloud model (OpenAI, Gemini, OpenRouter, Groq, DeepSeek, Mistral) with your own key, which stays on this computer.

When something stops, Home says why in plain words, with *Open the script to fix it* (a sentence the voice would read badly, or a turn that did not sound right) and *Try again from where it stopped*. A production that finishes with something missing (a thumbnail, a Short, few news found) says *finished, with pending items* and lists them. In Episodes, an episode or Short that was never published can be deleted; it moves to `data/deleted/`.

## Publishing accounts

Publishing › Accounts lists each platform with **Connect**. Connect opens the platform's own sign-in page (OAuth); Newsreel never sees a password. The @ of each network comes from the account connected (YouTube, TikTok, Instagram, Threads, X, Bluesky) and is not typed by hand; disconnecting removes it.

- **YouTube:** the answer comes back to the app on a free local port picked for each sign-in (`http://127.0.0.1:<port>/callback`).
- **TikTok, X, LinkedIn:** the answer comes back to the app at `http://127.0.0.1:8765/callback`.
- **Facebook, Instagram, Threads:** Meta only answers to https addresses, so the answer goes to the project's page [`oauth/callback.html`](oauth/callback.html) on GitHub Pages, which hands it to the same local address. One Meta sign-in fills the Facebook Page and the Instagram professional account linked to it.
- **Bluesky:** an app password, typed in the app.

Threads refuses some computers or networks outright: every page of www.threads.com answers error 429 there, in any browser. Before opening the sign-in, the app asks www.threads.com once; on a 429 it says so in plain words and suggests connecting Threads on another computer, or on this one over another network (a phone hotspot, for example). Newsreel cannot lift that block. Substack is not in Social networks: it has no API to publish, so the podcast post is made by hand ([podcast.md](podcast.md)).

Connect is one button: the app carries the project's official apps (public IDs only, in `newsreel/official_apps.json`), and Meta and Threads trade the sign-in code through a small Cloudflare Worker (`broker/`) that keeps the app secret, so no secret ships in the app or the installer. Your own developer app, or a pasted token, are advanced options in the same dialog. Tokens go to the vault on this computer ([secrets.md](secrets.md)). What each permission is for is in the [privacy policy](https://newsreel.iahoje.news/privacy.html). Details per platform: [distribution.md](distribution.md), [youtube.md](youtube.md), [tiktok.md](tiktok.md).

Episodes › Schedule publishing queues a finished video on the connected accounts; a task of the computer sends it at its time, even with the app closed (it checks the queue every 15 minutes). Nothing is posted without your approval, and in staging nothing is posted at all ([staging.md](staging.md)).

## Updates

Each `vX.Y.Z` tag on `main` builds the Windows setup `.exe` and the Mac `.dmg` in CI and attaches them to its GitHub release, with `newsreel-<version>-files.json` (every file of the app with its size and SHA-256, and the commit it came from); that is where the app looks. Once a day the app looks for a newer release on GitHub and only asks. Your channel's configuration, episodes and data are kept.

When you say yes, the app downloads **only the files that changed** (`newsreel/delta.py`): it hashes its own files, fetches the ones that differ from that commit on `raw.githubusercontent.com`, checks each against the list, removes the files the new version no longer has, reinstalls the Python packages only when `pyproject.toml` changed, and opens again. A typical update is a few hundred kilobytes. Nothing in the app folder changes until every file has arrived and passed its check, and the update goes in whole or not at all: the files it replaces are kept aside, the packages are reinstalled before `VERSION` names the new version, and if that step fails (no network, a pip or uv error, a full disk) the old files and packages are put back, so the next check offers the same update again; if the app stops in the middle, the next update runs the package step again (`.update-pending.json`). This applies to updates made by a version that has it (an update is run by the version before it). On a Mac it also updates the copy inside `Newsreel.app`, so the launcher does not copy the old version back, and the rest of the bundle (`delta.mac_refresh`): its icon, its launcher and its `Info.plist`; an app installed before 0.4 is renamed from `newsreel.app` to `Newsreel.app`. When any of that changed, it registers the bundle again with Launch Services and restarts the Dock, so Finder and the Dock show the new icon. Each start of the app runs the same check (`desktop.mac_bundle_refresh`), because an update is run by the version before it: the first update to 0.4 replaces the app folder, and the next start finishes the bundle. On Windows, each start names the shortcuts `Newsreel.lnk` and points them at the current icon (`packaging/windows/set-appid.ps1`), and an update writes the name and version shown in Installed apps. When this cannot be done safely (a release without the file list, a clone of the repository, a changed file that is not in Git, a hash that does not match, no `uv` or `pip` for new packages, an app bundle it cannot write), the app downloads and runs the full installer as before.

## The web interface

`newsreel serve` (the `ui` extra) is the same configuration in the browser, on 127.0.0.1 with a token per start ([ui-security.md](ui-security.md)), for servers and for anyone who prefers it. `newsreel desktop` opens that web interface in a window of its own. The native app and the web interface share their logic (`newsreel/appcore.py`).
