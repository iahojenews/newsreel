"""Off-policy evaluation before promoting any bandit policy (#91, Phase 5).

The bandit (newsreel/bandit.py) logs every choice with its propensity. Before a new allocation
policy replaces the current one, this module estimates what the new policy *would have earned* on
that log, two ways:

- **IPS** (inverse propensity scoring): each logged reward is weighted by
  pi_new(arm) / propensity_logged. Unbiased when the propensities are right and every arm the new
  policy wants was sometimes chosen (overlap -- the exploration floor guarantees it), but noisy
  when a weight is large. The self-normalized variant (SNIPS) is reported beside it.
- **Doubly Robust (DR)**: a reward model q(arm) (by default the logged per-arm mean reward, or a
  `q_hat` per record) predicts every arm, and IPS only corrects the residual. DR stays consistent
  if either the propensities or the reward model is right, and is usually far less noisy.

Both come with a normal-approximation interval from the per-record pseudo-outcomes, the effective
sample size (ESS) of the weights, and the largest weight. `promotion_gate` turns that into a
decision: promote only when the DR interval's lower bound beats the incumbent policy's value by a
margin, the log is big enough, ESS is a real fraction of it, and no single record dominates.
Anything else keeps the current policy and says why. See docs/bandit.md.
"""
from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

Z95 = 1.959964


def _check_policy(policy):
    if not policy:
        raise ValueError('empty target policy')
    total = sum(policy.values())
    if any(p < 0 for p in policy.values()) or not 0.999 <= total <= 1.001:
        raise ValueError(f'target policy probabilities must be >= 0 and sum to 1 (sum={total:.4f})')
    return {k: float(v) / total for k, v in policy.items()}


def _records(log):
    """Normalize logged records: {arm, reward, propensity, q_hat?}. Reward must be in [0, 1]
    (a CTR, a click, a normalized retention); anything else is a data bug, not an estimate."""
    out = []
    for i, r in enumerate(log):
        arm, reward, p = r.get('arm'), r.get('reward'), r.get('propensity')
        if arm is None or reward is None or p is None:
            raise ValueError(f'record {i}: needs arm, reward and propensity (got {sorted(r)})')
        if not 0 < float(p) <= 1:
            raise ValueError(f'record {i}: propensity {p} is not in (0, 1]; the log cannot be evaluated')
        if not 0 <= float(reward) <= 1:
            raise ValueError(f'record {i}: reward {reward} is not in [0, 1]; normalize it first')
        out.append({'arm': arm, 'reward': float(reward), 'propensity': float(p), 'q_hat': r.get('q_hat')})
    if not out:
        raise ValueError('empty log: nothing to evaluate')
    return out


def reward_model(records, arms):
    """Default q(arm): the logged mean reward of that arm (0 for an arm never logged)."""
    sums, counts = {}, {}
    for r in records:
        sums[r['arm']] = sums.get(r['arm'], 0.0) + r['reward']
        counts[r['arm']] = counts.get(r['arm'], 0) + 1
    return {a: (sums[a] / counts[a] if counts.get(a) else 0.0) for a in arms}


def _interval(values, z=Z95):
    n = len(values)
    mean = statistics.fmean(values)
    if n < 2:
        return mean, mean, mean, 0.0
    se = statistics.stdev(values) / math.sqrt(n)
    return mean, mean - z * se, mean + z * se, se


def evaluate(log, policy, clip=None, q_hat=None):
    """IPS, SNIPS and DR estimates of `policy`'s value on the logged data, with intervals.

    `clip` caps the importance weight (trades a little bias for much less variance; the cap and
    how many records hit it are reported). `q_hat` overrides the reward model: one dict for all
    records, or per record in the log.
    """
    pi = _check_policy(policy)
    records = _records(log)
    arms = sorted(set(pi) | {r['arm'] for r in records})
    model = dict(q_hat) if q_hat else reward_model(records, arms)
    ips_terms, dr_terms, weights, clipped = [], [], [], 0
    for r in records:
        w = pi.get(r['arm'], 0.0) / r['propensity']
        if clip is not None and w > clip:
            w, clipped = float(clip), clipped + 1
        weights.append(w)
        ips_terms.append(w * r['reward'])
        q = r['q_hat'] or model
        direct = sum(pi.get(a, 0.0) * float(q.get(a, 0.0)) for a in arms)
        dr_terms.append(direct + w * (r['reward'] - float(q.get(r['arm'], 0.0))))
    ips, ips_lo, ips_hi, ips_se = _interval(ips_terms)
    dr, dr_lo, dr_hi, dr_se = _interval(dr_terms)
    wsum = sum(weights)
    ess = (wsum ** 2 / sum(w * w for w in weights)) if any(weights) else 0.0
    return {'n': len(records), 'policy': pi,
            'ips': {'value': round(ips, 6), 'ci95': [round(ips_lo, 6), round(ips_hi, 6)], 'se': round(ips_se, 6)},
            'snips': {'value': round(sum(ips_terms) / wsum, 6) if wsum else None},
            'dr': {'value': round(dr, 6), 'ci95': [round(dr_lo, 6), round(dr_hi, 6)], 'se': round(dr_se, 6)},
            'reward_model': {a: round(float(model.get(a, 0.0)), 6) for a in arms},
            'ess': round(ess, 1), 'ess_fraction': round(ess / len(records), 3),
            'max_weight': round(max(weights), 2), 'clip': clip, 'clipped_records': clipped,
            'arms_logged': {a: sum(1 for r in records if r['arm'] == a) for a in arms}}


def promotion_gate(log, policy, incumbent_value, margin=0.0, min_records=30, min_ess_fraction=0.1,
                   max_weight=50.0, clip=None, q_hat=None):
    """May `policy` replace the incumbent? Only on evidence: the DR lower bound must clear the
    incumbent by `margin`, on a log big and overlapped enough that the estimate means something."""
    ev = evaluate(log, policy, clip=clip, q_hat=q_hat)
    reasons = []
    if ev['n'] < min_records:
        reasons.append(f'only {ev["n"]} logged records (need {min_records}): keep exploring')
    if ev['ess_fraction'] < min_ess_fraction:
        reasons.append(f'effective sample size is {ev["ess"]} of {ev["n"]} records '
                       f'({ev["ess_fraction"]:.0%}, need {min_ess_fraction:.0%}): the target policy is too far from the logged one')
    if ev['max_weight'] > max_weight:
        reasons.append(f'largest importance weight is {ev["max_weight"]} (cap {max_weight}): '
                       'one record would decide; raise the exploration floor or clip and re-check')
    missing = [a for a, p in ev['policy'].items() if p > 0 and not ev['arms_logged'].get(a)]
    if missing:
        reasons.append(f'arms {missing} were never logged: no overlap, nothing to evaluate')
    if ev['dr']['ci95'][0] <= incumbent_value + margin:
        reasons.append(f'DR 95% lower bound {ev["dr"]["ci95"][0]} does not beat the incumbent '
                       f'{incumbent_value} + margin {margin}')
    return {'promote': not reasons, 'reasons': reasons or ['DR lower bound clears the incumbent on an overlapped log'],
            'incumbent_value': incumbent_value, 'margin': margin, 'evaluation': ev}


def load_log(path: Path):
    """A JSONL assignment log with rewards joined in: {arm, propensity, reward} per line.

    Lines without a reward yet (the video is still inside its measurement window) are skipped and
    counted, never treated as zero.
    """
    rows, pending = [], 0
    for ln in Path(path).read_text(encoding='utf-8').splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        if r.get('reward') is None:
            pending += 1
            continue
        rows.append(r)
    return rows, pending
