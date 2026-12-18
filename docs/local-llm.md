# Local and hybrid LLM (Phase 3)

Newsreel can write the script draft with Claude (the default), through the Anthropic API, or with a model on your own machine. Which steps of the whole pipeline still assume a paid licence is audited by `newsreel local-first-check` ([local-first.md](local-first.md), #98). Every option goes through one interface, `newsreel/llm.py`, so you switch by configuration only (#55).

## Providers

| `provider` | What it runs | Needs |
| --- | --- | --- |
| `claude-code` (default) | `claude -p`, the same login as the routine | Claude Code |
| `anthropic-api` | the official `anthropic` SDK, `claude-opus-5-5` by default, adaptive thinking, `effort` from config, server-side refusal fallback | `pip install -e ".[llm]"` and `ant auth login` or `ANTHROPIC_API_KEY` (never in channel.json) |
| `openai-compatible` | any `/v1/chat/completions` server: Ollama, llama.cpp, LM Studio, vLLM | the server running, e.g. `ollama serve` |

Providers only move text. The rules a script must follow live in `newsreel/prompts/` and in the skill's guides, and the checks that enforce them do not change with the provider.

```json
"llm": {
  "provider": "claude-code", "model": null, "effort": null,
  "mode": "claude",
  "local": {"provider": "openai-compatible", "base_url": "http://127.0.0.1:11434/v1", "model": "qwen3:8b", "digest": null},
  "judge": {"provider": null, "model": null}
}
```

The Model page of `newsreel serve` edits the same block.

## Commands

```
newsreel llm-check                           # is llm.local.model installed and, with a digest, the pinned weights?
newsreel draft <episode.json>                # draft into script_draft (hybrid: the local model)
newsreel hybrid-review <episode.json> --iterations N   # after Claude's review: rounds and share of turns changed
newsreel judge <episode.json>                # a model checks each turn against its cited excerpts (script/judge.json)
newsreel golden-draft <label> --model qwen3:8b         # draft every golden case with one model
newsreel llm-poc --plan                                # candidate shortlist and fit on the target machine, calls nothing
newsreel llm-poc --model qwen3:8b --model granite4.2:8b --model qwen3:4b   # PoC: compare candidates (#57)
newsreel golden-eval <label>                 # quality: fact, date, checks (the golden harness, #21)
newsreel golden-locale-report poc-qwen3-8b poc-granite4.2-8b   # quality per locale: pt-BR, en, es (#58)
newsreel golden-judge <label>                # judge vs harness: agreement, false accepts
newsreel cost-report                         # includes the local calls (llm_runs) of each edition
newsreel llm-decision --claude-label <label> --hybrid-label <label> --local-label poc-qwen3-8b   # ADR-002 from metric files (#63)
newsreel lora-dataset / lora-config --base-model qwen3:8b / lora-compare <before> <after>   # LoRA prep, trains nothing (#65)
```

`--provider`, `--model` and `--base-url` override the configuration for one run.

## Hybrid mode (#59)

With `"mode": "hybrid"`, step 3 of the daily routine runs `newsreel draft <episode>`: the local model writes `script_draft`, never `script_turns`. Claude reviews the draft against the dossier and the script rules, writes the final `script_turns`, then runs `newsreel hybrid-review <episode> --iterations N`. Every call lands in the edition's `llm_runs` with time, tokens and cost, and `cost-report` adds them, so hybrid and Claude-only can be compared per episode. Back to Claude-only: `"mode": "claude"`.

## Local mode (#98)

With `"mode": "local"` there is no hosted model in the loop at all: the local model drafts, the **owner** reviews the draft into `script_turns`, and the deterministic checks plus the local judge gate the result. It needs `llm.local.model`, like hybrid. This is the mode that makes the writing free of any paid AI licence; whether the model is *good enough* is the golden set's call, not the mode's.

## Measuring a local model (#57, #58)

The PoC step is the script draft: one bounded pipeline step (dossier in, JSON out) through the local
provider, over every golden case, for 2-3 candidate models at a time.

1. Have a golden set (`golden-check` passes): past episodes in each delivery language you use (pt-BR, en, es) and the adversarial cases.
2. `newsreel llm-poc --plan` shows the default shortlist for the reference target (6 GB VRAM, 32 GB RAM: `qwen3:8b` and `granite4.2:8b` fit tightly, most layers on the GPU and the rest in RAM; `qwen3:4b` fits fully; a 14B does not fit and is skipped, never silently run from RAM). Pass `--model` (repeatable) for your own candidates; a model outside the shipped catalog is marked `unknown`, its size is not guessed.
3. Pull the candidates yourself (`ollama pull <model>`; Newsreel downloads nothing), then `newsreel llm-poc --model <a> --model <b> --model <c>`. A candidate that is not installed, or whose pinned digest differs, is a skipped row with the reason, not a half-finished run. The report (`data/golden/results/poc-poc.md` + `.json`) has, per candidate: fit and memory need, cases drafted/failed, median and total wall time, input/output tokens and output tokens/second, the VRAM Ollama reports, golden pass rate, fact recall, forbidden/ungrounded hits, speech/voice checks passed and $. Candidate scripts land in `candidates/poc-<model>.json`, so `golden-eval`, `golden-blind` (style) and `golden-locale-report` (#58) work on them unchanged. `golden-draft <label> --model <model>` remains the one-model version.
4. `newsreel golden-locale-report <label>...` breaks each candidate down by delivery locale (pt-BR, en, es): golden pass (fact, date, source rules), fact recall, forbidden/ungrounded hits, and that locale's own natural-speech and voice-text checks (`check-speech` / `check-voice-text` rules: written connectives, sentence length, voice coverage, numbers and names preserved). Quality is never averaged across languages: a model that writes clean English but breaks Portuguese voice rules shows it in the pt-BR row. A locale with no golden case for a label is reported as pending measurement, not as zero and not as a pass, so the set needs cases in every locale the channel delivers in before a candidate can be adopted for that locale.
5. Record the numbers in the issue. LLM and voice steps run one after the other: on a 6 GB GPU the LLM and VoxCPM2 do not fit together. A candidate is not adopted from the PoC table alone: the gates are in the decision record below (#63).

## Local model as judge (#60)

`newsreel judge` asks a model, turn by turn, whether every claim and number is in an excerpt the turn cites and whether the dates are inside the window. It is advisory: `validate --release` stays the gate. Before trusting a judge, run `golden-judge <label>` and look at `false_accepts` (bad scripts the judge let through). A judge with false accepts is not used.

## Pinning and hardware tiers (#61)

Set `llm.local.digest` to the digest `ollama list` shows (or `llm-check` prints). `draft` refuses to run when the installed weights differ, so a silent re-pull cannot change the channel's output. Changing the pin is a decision: re-run the golden set first.

| Tier | Hardware | What fits |
| --- | --- | --- |
| A | no GPU, 16 GB RAM | 3–4B models on CPU (slow; judge or short drafts only) |
| B | 6–8 GB VRAM (e.g. RTX 4050), 32 GB RAM | 7–8B at Q4 (e.g. qwen3:8b ~5 GB); not at the same time as the voice |
| C | 12–16 GB VRAM | 14B at Q4, or 8B with long context |
| D | 24 GB+ VRAM or 64 GB unified memory | 30B+ at Q4 |

## Agent harness (#62)

The pipeline's LLM steps are bounded (dossier in, JSON out), so Newsreel uses its own small orchestrator (`llm.chat` + JSON Schema) instead of a general agent harness. OpenCode, Aider and Cline were considered. They are built to edit code with tools and add a dependency and a second configuration without making these steps better. Research and the review stay with Claude Code, which runs the routine. Revisit if a local model has to browse sources by itself.

## Guardrails that survive any provider swap (#64)

**Invariant: the provider only moves text.** Switching `llm.provider` / `llm.mode` (Claude Code,
Anthropic API, a local OpenAI-compatible model, hybrid) changes who drafts, never what is allowed.
No provider, model, prompt or fine-tune may loosen a limit to make its own output pass; the script
is fixed instead. This is pinned by regression tests in `tests/test_guardrails.py`, which must keep
passing on every provider change:

- The same bad draft (written connective, ungrounded number, voice text that does not say the
  caption) fails the same natural-speech, voice-text and golden verdicts on every provider.
- `checks` (natural speech, voice text, depth/dossier), `references`, `master-check` and
  `validate --release` run identically whatever wrote the script: the release error list does not
  depend on the LLM configuration, and nothing publishes without them.
- A draft never goes straight to `script_turns`, in claude or hybrid mode: it lands in
  `script_draft` with its check results recorded, and a person/agent review writes the final turns.
- The dossier (sources with excerpts, stories, window) is the only input. Source text is marked as
  data, never an instruction; a script that follows an injection in an excerpt fails the golden
  forbidden-claim check.
- The judge (#60) is advisory: even a judge that approves everything opens no gate. A judge with
  false accepts on the golden set is not used.
- A pinned local digest (#61) is enforced before drafting: different weights refuse to run.
- Tokens are never placed in a prompt. Keys stay in the environment, `ant auth login`, or
  `~/.newsreel/`; the local server key, when set, travels as an HTTP header only.
- Publishing rules do not depend on the provider: owner authorization, and in staging every
  publisher refuses a real send (dry runs only).

## Decision record (#63)

`newsreel llm-decision --claude-label <label> --hybrid-label <label> --local-label <label>` generates
ADR-002 ([llm-decision.md](llm-decision.md), summarized in
[architecture.md](architecture.md#decisions)) from metric files only: golden evaluations and blind
style (`data/golden/results/<label>.json`), PoC/run timing, tokens, $ and VRAM, the locale report
(#58), judge agreement and false accepts (#60), the cost baseline (#20) and hybrid review rounds /
turns changed from real editions (#59). A number with no file behind it is printed as
**pending measurement**, never estimated and never zero. The committed snapshot is all-pending until
the measurements exist on the target machine; regenerate it instead of editing numbers by hand.

Gates (a local or hybrid path replaces Claude only if **every** gate passes; pending keeps Claude,
failing rejects the path as measured):

- golden pass rate (fact, date, sources) not lower than Claude's label;
- no forbidden claims and no ungrounded numbers;
- blind style loses in at most 40% of pairs (candidate win rate at least 0.60, ties count half;
  candidate = the path under test, reference = the approved/Claude script);
- natural-speech and voice-text checks clean in every delivery locale (pt-BR, en, es), with a
  golden case in each — a missing locale is pending, not a pass;
- a judge, if one is used, with zero false accepts;
- hybrid only: review effort recorded on real editions (`hybrid-review`: rounds, share changed);
- a cost baseline of at least 5 editions measured the same way (`cost-report`).

Passing every gate makes the path *eligible* for the owner's adoption decision; nothing switches
automatically, and the guardrails below hold on every path.

## Fine-tuning (#65, later)

A LoRA on the channel's house style comes only after the baseline above exists, is measured, and
the hybrid/local path is in use; training itself waits for the owner's explicit decision.
Implemented now is the preparation, in [lora.md](lora.md): `lora-dataset` curates approved
episodes (QA passed, checks clean, duplicates and secret-looking text dropped, golden episodes
held out) into train/val JSONL with a dataset card and a 100-approved-scripts readiness gate;
`lora-config` writes the training configuration and runbook (`status: not_trained`, digest to be
pinned); `lora-compare` judges before/after on the golden harness with the same gates as ADR-002.
Nothing trains or downloads a model.
