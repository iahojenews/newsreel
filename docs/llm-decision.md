<!-- Generated snapshot: no candidate has been measured on the target machine yet, so every number is pending measurement. Regenerate with `newsreel llm-decision --claude-label <label> --hybrid-label <label> --local-label <label>` after the PoC (#57), locale report (#58), blind style round, hybrid editions (#59) and cost baseline (#20); do not fill numbers in by hand. -->

# ADR-002: hybrid vs fully local vs stay on Claude (#63)

Status: proposed, pending measurement. Generated 2026-12-12T15:18:47+00:00 by `newsreel llm-decision` from metric files only; 'pending measurement' means nobody has measured it yet, not zero.

Labels: claude = `pending measurement`, hybrid = `pending measurement`, local = `pending measurement`.

| Measure | Claude only | Hybrid | Fully local |
|---|---|---|---|
| Golden cases / passed | pending measurement / pending measurement | pending measurement / pending measurement | pending measurement / pending measurement |
| Golden pass rate (fact, date, sources) | pending measurement | pending measurement | pending measurement |
| Fact recall (median) | pending measurement | pending measurement | pending measurement |
| Forbidden / ungrounded hits | pending measurement / pending measurement | pending measurement / pending measurement | pending measurement / pending measurement |
| Speech+voice checks passed (cases) | pending measurement | pending measurement | pending measurement |
| Blind style win rate (pairs) | pending measurement (pending measurement) | pending measurement (pending measurement) | pending measurement (pending measurement) |
| Draft wall time, median s/case | pending measurement | pending measurement | pending measurement |
| Draft $ per case | pending measurement | pending measurement | pending measurement |
| VRAM max (bytes, local runs) | pending measurement | pending measurement | pending measurement |
| Judge agreement / false accepts | pending measurement / pending measurement | pending measurement / pending measurement | pending measurement / pending measurement |
| Cost baseline (#20): editions, median $/edition, median wall min | 0, pending measurement, pending measurement (all paths combined until editions record their mode) | | |
| Hybrid review (#59): reviews, median rounds, median turns changed | - | 0, pending measurement, pending measurement | - |

## Gates

A local or hybrid path replaces Claude only if every gate passes: golden pass rate not lower than Claude, no forbidden or ungrounded hits, blind style loses in at most 40% of pairs, speech/voice checks clean in every delivery locale, a judge (if used) with no false accepts, hybrid review effort recorded, and a cost baseline of at least 5 editions. Pending keeps the status quo; failing rejects the path as measured.

### hybrid: pending
- [pending] golden_pass_rate_not_lower: needs a golden evaluation for both labels (claude=None, hybrid=None)
- [pending] no_forbidden_or_ungrounded: needs a golden evaluation
- [pending] blind_style: needs golden-blind + golden-unblind for this label (candidate = this path, reference = the approved/Claude script)
- [pending] locale_checks: needs golden-locale-report for this label
- [pending] hybrid_review_effort: needs real hybrid editions with hybrid-review recorded (rounds, turns changed)
- [pending] cost_baseline: cost baseline has 0 editions; needs at least 5 measured the same way (cost-mark/cost-import/cost-report)

### local: pending
- [pending] golden_pass_rate_not_lower: needs a golden evaluation for both labels (claude=None, local=None)
- [pending] no_forbidden_or_ungrounded: needs a golden evaluation
- [pending] blind_style: needs golden-blind + golden-unblind for this label (candidate = this path, reference = the approved/Claude script)
- [pending] locale_checks: needs golden-locale-report for this label
- [pending] cost_baseline: cost baseline has 0 editions; needs at least 5 measured the same way (cost-mark/cost-import/cost-report)

## Recommendation

stay on Claude for now: no local/hybrid path has passed every gate yet.

## Pending measurement (owner, on the target machine)

- hybrid: golden_pass_rate_not_lower -- needs a golden evaluation for both labels (claude=None, hybrid=None)
- hybrid: no_forbidden_or_ungrounded -- needs a golden evaluation
- hybrid: blind_style -- needs golden-blind + golden-unblind for this label (candidate = this path, reference = the approved/Claude script)
- hybrid: locale_checks -- needs golden-locale-report for this label
- hybrid: hybrid_review_effort -- needs real hybrid editions with hybrid-review recorded (rounds, turns changed)
- hybrid: cost_baseline -- cost baseline has 0 editions; needs at least 5 measured the same way (cost-mark/cost-import/cost-report)
- local: golden_pass_rate_not_lower -- needs a golden evaluation for both labels (claude=None, local=None)
- local: no_forbidden_or_ungrounded -- needs a golden evaluation
- local: blind_style -- needs golden-blind + golden-unblind for this label (candidate = this path, reference = the approved/Claude script)
- local: locale_checks -- needs golden-locale-report for this label
- local: cost_baseline -- cost baseline has 0 editions; needs at least 5 measured the same way (cost-mark/cost-import/cost-report)

How to fill them: `llm-poc` (candidates, #57), `golden-locale-report` (#58), `golden-blind` + `golden-unblind` (style), hybrid editions + `hybrid-review` (#59), `cost-mark`/`cost-import`/`cost-report` (#20). Then re-run `llm-decision` with the labels.

## Provenance

Metric files read: none yet.
