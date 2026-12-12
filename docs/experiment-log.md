# Experiment log

What was tested in the channel, what was adopted and what was discarded, and why. It starts here and never closes: an entry is added when an experiment starts and completed when it ends; nothing is deleted, including experiments that failed or were abandoned.

**How it is written.** Each experiment is preregistered in `experiments/<id>/prereg.yaml` (hypothesis, one variable, variants, metric, measurement window, minimum samples, decision rule) and frozen when it starts. Each edition that takes part carries its variant in the manifest. When it ends, `newsreel experiment-end` records the result and the decision, and `newsreel experiment-log --out docs/experiment-log.md` regenerates this page. The method is in the [metrics guide](../.claude/skills/newsreel/references/metrics.md) (§Measurement windows, §Experiments).

**How to read it.** A result is only compared within the same measurement window (for example YouTube 48 h with YouTube 48 h), each window is read once, and a result below the minimum samples or impressions is reported as inconclusive.

## Entries

No experiments yet. The first ones come from the open hypotheses in `data/hypotheses.md`.
