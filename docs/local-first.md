# The local-first promise, measured (#98, Phase 6)

Newsreel's promise is that the default path works with **no paid AI licence**: voice, captions,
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

## Evidence shots (#189)

The document shot (the official page on screen, the quote highlighted) is captured on this machine with the
headless Chrome the renderer already has (`hyperframes browser path`) through the puppeteer-core HyperFrames
installs (`newsreel/templates/evidence/capture.mjs`, `newsreel/evidence.py`): no second browser is downloaded, no
screenshot or scraping service is called and nothing is paid. The page's scripts are off during the capture and the
result is a still of one passage plus the measured boxes of the quoted words, kept in the episode folder.

## Visual pack (#194)

Official photos and clips can be shown with depth, as a cutout hero, framed on the subject's face and cut on
their own shots, by small open models that run on this machine (`newsreel/vision.py`, catalog in
`newsreel/catalog/vision.json`). The pack is optional: without it the edition builds exactly as before.

| Model | Task | Licence | Download | Tier |
|---|---|---|---|---|
| YuNet 2023mar | face boxes (framing, privacy blur) | MIT | 0.23 MB | basic |
| BEN2 Base (ONNX) | subject cutout | MIT | ~220 MB | basic |
| Depth Anything V2 **Small** (ONNX) | depth map for 2.5D parallax | Apache-2.0 | ~99 MB | basic |
| PySceneDetect | shot boundaries of official clips | BSD-3-Clause | (Python package) | basic |
| SAM 2.1 Hiera tiny | following one object through a clip | Apache-2.0 | ~156 MB (+ PyTorch) | capable only |
| Runtimes: OpenCV headless, ONNX Runtime | | Apache-2.0, MIT | ~50 MB, ~15 MB | basic |

- **Never downloaded:** Depth Anything V2 Base, Large and Giant (CC-BY-NC-4.0, non-commercial). The catalog has
  an allow-list of licences (MIT, Apache-2.0, BSD-3-Clause) and `vision.plan` refuses any entry outside it; a
  test checks every entry. MediaPipe is not in the pack (it serves presenter footage); an upscaler is a follow-up.
- **Tiers** (`hardware.vision_tier`): `low-disk` under 10 GB free (the pack is skipped), `basic` everywhere
  else, `capable` (SAM 2 too) with an NVIDIA/AMD card of 6 GB or more, or Apple's GPU where the voice already
  runs on it. The SAM 2 scenes (an outline or a label that follows an object) come with the camera and shot
  list issues; today it is catalogued and installed only.
- **Install:** `newsreel setup-install vision --dry-run` says every download with its licence and its real
  size (read from the server before downloading); without `--dry-run` it installs. The SHA-256 of each file
  is recorded in `models/vision/installed.json`. `newsreel doctor` and `newsreel vision-status` list what is
  present.
- **Cost:** everything runs once per media file before the build and is cached beside it
  (`images/<file>.vision.json` keeps the seconds each model took); nothing runs per frame during the render.
  `newsreel vision <unit>` runs the models on a unit's photos and clips and prints those timings.

| Per official photo (1280–2000 px) | CPU-only Windows PC | M1 Pro (MPS) |
|---|---|---|
| YuNet faces | to be measured with `newsreel vision` | to be measured |
| BEN2 cutout (1024²) | to be measured | to be measured |
| Depth Anything V2 Small (518²) + planes | to be measured | to be measured |
| PySceneDetect, 15 s clip | to be measured | to be measured |

The timings are filled in from the first runs on the reference machines (the cache keeps them); the models
could not be downloaded in the environment where this was written.
