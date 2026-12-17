# The desktop app

newsreel ships as an app for macOS and Windows. It is the same project as the clone, with a native interface (Qt, in each system's own look, light and dark) instead of the terminal: `newsreel app`. The architecture decision is ADR-003 in [architecture.md](architecture.md).

## Install

Download the installer from the [website](https://iahojenews.github.io/newsreel/) or the [latest release](https://github.com/iahojenews/newsreel/releases/latest):

| System | File | Where it installs |
|---|---|---|
| macOS | `newsreel-<version>-mac.dmg`: drag newsreel to Applications | `~/Library/Application Support/Newsreel` |
| Windows | `newsreel-<version>-windows-setup.exe` | `%LOCALAPPDATA%\Newsreel`, with shortcuts in the Start menu and on the desktop |

Both install in your own user folder, with no administrator rights. The first start (and the first start after an update) copies the app there, keeps the channel's data, and builds its Python environment with [uv](https://docs.astral.sh/uv/); it takes a few minutes once. The macOS log is `~/Library/Application Support/Newsreel/launcher.log`; on Windows, `data/desktop.log` in the app folder.

The installers are built with `python packaging/build_installers.py [mac|windows]` (the `.dmg` needs macOS; the Windows setup `.exe` needs NSIS's `makensis`). They carry a snapshot of the repository, never a channel's data (`.gitignore` and `packaging/keep.txt`).

## First start

A **welcome wizard** opens the first time (and from Help › Welcome wizard): what the channel makes, the channel and its language, who writes (a local model, Claude, or both), the look and the schedule. Each step is saved as you go. The parts that are missing (the voice, the render engine with a portable Node.js, fonts, ffmpeg, a local model that fits your hardware) install from a button, with progress, and nothing opens a terminal window.

A short tour then points out the sidebar, the Home cards, Start production, search (Ctrl+K) and Feedback.

## What is in it

| Screen | What it does |
|---|---|
| Home | next episode, what waits for you, the last episode and the topic queue; starts and follows production with Pause and Continue |
| Episodes | finished videos with thumbnails, a player inside the app, the script with its sources, files, Shorts, Schedule publishing and dubbing into another language; the **ready examples** open at once |
| Review the script | from Episodes, before the voice: every turn editable, with the fact check of each claim against its sources; approve to make the video |
| Topics, Calendar, Results | the topic queue, what went out and what is planned, numbers per episode with cost and production time |
| Channel, Brand, Voice, Schedule, Sources, Series, Shorts | the channel's settings, validated before saving (the same rules as `config/channel.json`) |
| Model, Publishing, Learning, Tools, Backups | who writes, accounts and the publishing queue, experiments, installs and checks, configuration backups |

Several channels live in one app: File › Channel switches, creates and exports them.

## Publishing accounts

Publishing › Accounts lists each platform with **Connect**. Connect opens the platform's own sign-in page (OAuth); newsreel never sees a password.

- **YouTube, TikTok, X, LinkedIn:** the answer comes back to the app at `http://127.0.0.1:8765/callback`.
- **Facebook, Instagram, Threads:** Meta only answers to https addresses, so the answer goes to the project's page [`oauth/callback.html`](oauth/callback.html) on GitHub Pages, which hands it to the same local address. One Meta sign-in fills the Facebook Page and the Instagram professional account linked to it.
- **Bluesky:** an app password, typed in the app.

Connect is one button: the app carries the project's official apps (public IDs only, in `newsreel/official_apps.json`), and Meta and Threads trade the sign-in code through a small Cloudflare Worker (`broker/`) that keeps the app secret, so no secret ships in the app or the installer. Your own developer app, or a pasted token, are advanced options in the same dialog. Tokens go to the vault on this computer ([secrets.md](secrets.md)). What each permission is for is in the [privacy policy](https://iahojenews.github.io/newsreel/privacy.html). Details per platform: [distribution.md](distribution.md), [youtube.md](youtube.md), [tiktok.md](tiktok.md).

Episodes › Schedule publishing queues a finished video on the connected accounts; the app sends it at its time while it is open. Nothing is posted without your approval, and in staging nothing is posted at all ([staging.md](staging.md)).

## Updates

Each `vX.Y.Z` tag on `main` builds the Windows setup `.exe` and the Mac `.dmg` in CI and attaches them to its GitHub release; that is where the app looks. Once a day the app looks for a newer release on GitHub and only asks. Help › Check for updates downloads and runs the new installer; a beta build also follows the pre-releases. Your channel's configuration, episodes and data are kept.

## The web interface

`newsreel serve` (the `ui` extra) is the same configuration in the browser, on 127.0.0.1 with a token per start ([ui-security.md](ui-security.md)), for servers and for anyone who prefers it. `newsreel desktop` opens that web interface in a window of its own. The native app and the web interface share their logic (`newsreel/appcore.py`).
