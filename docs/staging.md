# Staging (homologation) on your own machine

Staging is a second copy of newsreel, on the same computer as production, that runs the `release-beta` branch. Use it to try what is about to be released with your real channel settings, without touching the channel.

| | Production | Staging |
|---|---|---|
| Code | `main` or a release tag | `release-beta` (or a feature branch under test) |
| Folder | your channel folder | its own clone, by default `~/newsreel-beta` |
| `config/channel.json` | `"environment": "production"` (or absent) | `"environment": "staging"` |
| `episodes/`, `data/` | the channel's | the staging copy's own, empty at the start |
| Tokens and state | `~/.newsreel/` | `~/.newsreel-staging/` |
| Publishing | when the owner authorizes it | **never**: every publisher only runs a dry run |
| Scheduled routine | the daily task | none; run it by hand |

## What the code guarantees

The environment comes from `NEWSREEL_ENV` or `environment` in `config/channel.json` (`newsreel/env.py`). In staging:

- `publish-youtube` and `publish-tiktok` refuse any real send and return `"stage": "environment"`; `--dry-run` (YouTube) and the default dry run (TikTok) still work, so you can see the exact request;
- `paths.episodes` and `paths.data` must be inside the staging folder; `newsreel env` and `newsreel doctor` fail if they point elsewhere (for example at production's episodes);
- token files configured as `~/.newsreel/...` are read from `~/.newsreel-staging/...` instead (override with `NEWSREEL_HOME`).

Publishing to Substack is done by the agent in the browser, not by a command: the skill's rule 6 forbids publishing in staging ([SKILL.md](../.claude/skills/newsreel/SKILL.md)).

## Set it up

Windows (PowerShell):

```powershell
# from any folder; downloads the script from the release-beta branch
iwr https://raw.githubusercontent.com/iahojenews/newsreel/release-beta/scripts/staging/setup-staging.ps1 -OutFile setup-staging.ps1
powershell -ExecutionPolicy Bypass -File setup-staging.ps1 -ProductionFolder "C:\path\to\your\channel"
```

macOS/Linux:

```bash
curl -fsSLO https://raw.githubusercontent.com/iahojenews/newsreel/release-beta/scripts/staging/setup-staging.sh
bash setup-staging.sh --production ~/my-channel
```

`-ProductionFolder` / `--production` is optional. With it, the script copies production's `config/channel.json` (switching it to staging and resetting `paths`) and `brand/`, and links `models/` and `.venv-tts/` so the voice model is not installed twice. It never reads production's `episodes/`, `data/` or tokens. Without it, staging starts from `config/channel.example.json`. Add `-WithTts` / `--with-tts` to install a separate voice environment instead of linking it.

## Use it

```powershell
cd ~\newsreel-beta
.\nr-staging.cmd env            # environment, folders, publishing blocked
.\nr-staging.cmd demo           # scenes and render end to end
.\nr-staging.cmd init --today 2026-12-12
.\nr-staging.cmd produce episodes\2026-12-11\episode.json --draft
.\nr-staging.cmd publish-youtube episodes\2026-12-11\episode.json --dry-run
```

To update staging to the latest `release-beta`: `git pull` in the folder (or run the setup script again). To test a feature branch before it reaches `release-beta`: `git checkout feature/<issue>-<slug>` there, then back to `release-beta`.

When homologation passes, merge the open release PR ([branching.md](branching.md)) and update production from the tag.
