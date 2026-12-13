# The local-first promise, measured (#98, Phase 6)

newsreel's promise is that the default path works with **no paid AI licence**: voice, captions,
render and thumbnails run on your machine with open models, and the writing can too. This page
audits that promise step by step instead of repeating it, and
`newsreel local-first-check` runs the same audit against your channel's actual configuration.

```
newsreel local-first-check
```

Each step is `free` (this machine, or a free official API), `paid` (the configured path needs a
licence or per-use credit) or `pending` (no local path exists yet, whatever the configuration
says). The report includes the exact config patch that closes the closable gaps with the existing
local provider; it applies nothing — switching the writer is the owner's decision, after the
golden set says the local model is good enough ([local-llm.md](local-llm.md)).

## What the audit finds today

| Step | Shipped default | Local path | State |
|---|---|---|---|
| Research (sources → dossier) | the agent (Claude Code) browses and writes the dossier | none yet: the bounded LLM steps are local-capable, browsing research is not | **pending** — a local agent harness, or the owner researching by hand |
| Script draft | Claude (`llm.provider: claude-code`, `llm.mode: claude`) | local model through `llm.chat` (`openai-compatible`: Ollama, llama.cpp, LM Studio) | **closable now** — `llm.mode: local` with `llm.local.model` |
| Script review | the hosted agent, or Claude reviewing a hybrid draft | the owner reviews; deterministic checks and the local judge gate | **closable now** — `llm.mode: local` (#98) |
| Judge | local model by default | already local | free |
| Voice | VoxCPM2 on this machine | — | free |
| Captions + voice check | Whisper on this machine | — | free |
| Scenes + render | HyperFrames + GSAP + FFmpeg locally | — | free |
| Thumbnails / covers | drawn and captured locally | — | free |
| Publishing | browser for YouTube/TikTok by default (`publish_via: browser`) | official APIs, free within quota (X bills per use; a third-party scheduler is a subscription, [scheduler-decision.md](scheduler-decision.md)) | **closable now** — `publish_via: api`, or publish by hand |
| Scheduling the routine | a Claude Code scheduled task | cron / Task Scheduler can start commands; no bundled local runner yet | **pending** |
| Metrics | YouTube Analytics / TikTok Display APIs, or manual | — | free |
| Cost accounting | `cost-import` reads Claude Code transcripts | local calls already land in `llm_runs`; other agents' transcripts are not read | **pending** for other agents |

So the honest statement is: **production is already free; writing is free once a local model is
configured and measured; research and unattended scheduling still assume the agent licence.**
The audit exists so that sentence stays true as the code changes — if a step regresses to a paid
default, `local-first-check` says so, with the patch that closes it when one exists.

## Closing the closable gaps

1. Pick a model for the machine (`newsreel hardware`), pull it in the setup wizard, and measure
   it on the golden set (`golden-draft`, `golden-eval`, `golden-blind`) against the current
   writer. Free is not the same as good enough.
2. Apply the patch `local-first-check` prints (`llm.mode: local`, provider
   `openai-compatible`, `publish_via: api`), or pick **Local only** in the setup wizard / Model
   page.
3. Re-run `local-first-check`: `ok: true` means no step needs a paid licence under this
   configuration. The `pending` steps remain listed — they are the roadmap, not a footnote.
