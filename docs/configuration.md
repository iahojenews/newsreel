# Configuration

`config/channel.json` holds **only what you changed**; everything else comes from `config/channel.example.json`. newsreel reads the two merged, and re-reads them whenever either file changes.

## Changing it safely

Edit by hand or through `newsreel serve` (the local UI, `pip install "newsreel[ui]"`). Either way, check it:

```
python -m newsreel config-check            # readable errors, e.g. "schedule.produce_at: '25:00' is not a time in HH:MM"
python -m newsreel config-backups          # backups made before each save
python -m newsreel config-restore [name]   # put a backup back (newest by default)
```

Every save from the UI (and `config-restore`):

1. merges the change into your file and validates the whole configuration (`newsreel/config_model.py`);
2. if anything is invalid, **saves nothing** and shows the errors;
3. writes only the delta over the defaults, so a default you never touched can still change in a new version;
4. backs up the previous file to `config/backups/channel-<UTC time>.json` (the last 30 are kept) and replaces the file atomically (temporary file + rename), so a crash never leaves half a file.

## What is validated

| Section | Rules |
|---|---|
| `environment` | `production` or `staging` |
| `channel` | name, `@handle`, language like `pt-BR`, an IANA time zone |
| `schedule` | times in `HH:MM`, no repeated Short times, weekday name |
| `brand` | colors as `#RRGGBB`, display and body fonts |
| `voice` | speed 0.5–2, cfg 0–10, steps 1–200, pause 0–2000 ms |
| `llm` | `provider`: `claude-code` (default: the agent running the routine), `anthropic-api` or `other`; `model` and `effort` optional |
| `sources` | news sources: `name`, `url` (http/https), `kind`, `enabled`, `weight` 0–5, `beats`; no repeated name or URL |
| `paths` | folders for episodes and data (relative to the channel's folder) |
| `content` | `type`: `news-episode`, `long-form`, `podcast` or `text-post`; `pipeline`: overrides of the type's parameters (`minutes` as `[min, max]`, `chapters`, `shorts`...; unknown keys refused). `newsreel content-type` shows the result |
| `distribution` | `ai_generated` (the AI label), `utm_medium`, `public_video_base` (an `https://` address) |
| `platforms` | `slots` in `HH:MM`; the social platforms publish only through their APIs |
| `experiments` | `third_party_logo_opt_in` (default `false`): explicit opt-in for a cited company's logo on a thumbnail (#76, trademark risk — see [experiments-phase5.md](experiments-phase5.md)) |

Sections not in the table are kept as they are.

## News sources

```json
"sources": [
  {"name": "OpenAI blog", "url": "https://openai.com/news/", "kind": "site", "weight": 3, "beats": ["models and products"]},
  {"name": "arXiv cs.CL", "url": "https://arxiv.org/list/cs.CL/recent", "kind": "rss", "enabled": false}
]
```

The research step starts from the enabled sources, higher weight first ([research guide](../.claude/skills/newsreel/references/research.md) §Where to look). With no sources, research works as before.

## Schedule

The Schedule page of `newsreel serve` edits only `schedule.*` (times in `HH:MM` in the channel time zone, Short times comma separated, weekday of the weekly edition). The runner is still the Claude scheduled task (or Task Scheduler / cron): the page never creates, starts or moves it, so after changing `produce_at`, change the task's time in the Claude app too ([scheduling guide](../.claude/skills/newsreel/references/scheduling.md)).

