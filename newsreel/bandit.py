"""Thompson Sampling bandit over thumbnail archetypes (#90, Phase 5).

The channel tests thumbnail *archetypes* (a big number, a question, a face, a before/after...), not
one-off images: each archetype is an arm with a Beta posterior over its click-through rate. Once a
week the posteriors are updated from the metrics log (`data/metrics.jsonl`, written by
`newsreel metrics-collect` / `metrics-manual`): a reading whose experiment variant names an archetype
and that carries `impressions` plus `impressions_ctr` (or `clicks`) contributes clicks and
non-clicks to that arm. Readings are applied once, by (platform, video, window), the same
single-read rule the metrics windows already enforce.

Choosing an archetype mixes Thompson Sampling with an exploration floor: every arm keeps at least
`floor` probability, so no archetype ever starves and the log keeps the overlap that off-policy
evaluation needs before any policy is promoted (newsreel/ope.py, #91). The choice is recorded with
its propensity (the probability the policy gave the chosen arm), which is what makes that later
evaluation possible at all.

State is channel data, outside Git: `data/bandit/thumbnail.json` (posteriors, applied readings,
last weekly update) and `data/bandit/assignments.jsonl` (one line per choice). Nothing here
publishes anything; the agent still makes the thumbnails and `thumb-published` still records what
went on air. See docs/bandit.md.
"""
from __future__ import annotations

import json
import random
from datetime import date, datetime, timezone
from pathlib import Path

from .util import cfg, data_dir, read, write

# The archetypes a channel starts with; config `ml.bandit.archetypes` replaces the list.
DEFAULT_ARCHETYPES = ('big-number', 'question', 'face', 'before-after', 'object', 'contrast', 'paradox', 'evidence')
DEFAULT_FLOOR = 0.05
# Weakly informative prior: CTRs live in low single digits, so Beta(1, 19) centres near 5% with
# about 20 impressions of weight -- one real reading outweighs it, an empty arm is not 50%.
PRIOR = (1.0, 19.0)
DRAWS = 1000  # Monte Carlo draws for the Thompson win probabilities (seeded, so reproducible)


def settings():
    c = cfg('ml.bandit') or {}
    return {'archetypes': list(c.get('archetypes') or DEFAULT_ARCHETYPES),
            'floor': float(c.get('exploration_floor', DEFAULT_FLOOR)),
            'prior': tuple(c.get('prior') or PRIOR),
            'min_impressions': int(c.get('min_impressions', 1000))}


def state_file():
    return data_dir() / 'bandit' / 'thumbnail.json'


def assignments_file():
    return data_dir() / 'bandit' / 'assignments.jsonl'


def new_state(archetypes=None, prior=None):
    a, b = prior or settings()['prior']
    return {'schema': 1, 'arms': {name: {'alpha': float(a), 'beta': float(b), 'impressions': 0, 'clicks': 0.0}
                                  for name in (archetypes or settings()['archetypes'])},
            'applied': [], 'last_weekly_update': None, 'policy_version': 1}


def load(path: Path | None = None):
    f = path or state_file()
    if not f.exists():
        return new_state()
    st = read(f)
    for name in settings()['archetypes']:  # a new archetype joins with the prior, never mid-flight data
        st['arms'].setdefault(name, new_state([name])['arms'][name])
    return st


def save(state, path: Path | None = None):
    f = path or state_file()
    write(f, state)
    return f


def summary(state):
    """Per-arm posterior mean and 90% credible interval (normal approximation on the Beta)."""
    import math
    out = {}
    for name, arm in state['arms'].items():
        a, b = arm['alpha'], arm['beta']
        mean = a / (a + b)
        sd = math.sqrt(a * b / ((a + b) ** 2 * (a + b + 1)))
        out[name] = {'mean_ctr': round(mean, 5), 'ci90': [round(max(0.0, mean - 1.645 * sd), 5),
                                                          round(min(1.0, mean + 1.645 * sd), 5)],
                     'impressions': arm['impressions'], 'clicks': round(arm['clicks'], 1),
                     'alpha': round(a, 2), 'beta': round(b, 2)}
    return out


def win_probabilities(state, seed=0, draws=DRAWS):
    """P(each arm's sampled CTR is the best), by seeded Monte Carlo over the Beta posteriors."""
    rng = random.Random(seed)
    arms = sorted(state['arms'])
    wins = dict.fromkeys(arms, 0)
    for _ in range(draws):
        best = max(arms, key=lambda n: rng.betavariate(state['arms'][n]['alpha'], state['arms'][n]['beta']))
        wins[best] += 1
    return {n: wins[n] / draws for n in arms}


def policy(state, floor=None, seed=0, draws=DRAWS):
    """The allocation policy: Thompson win probabilities shrunk by the exploration floor.

    p(arm) = floor + (1 - n_arms * floor) * P(arm wins a Thompson draw), so every arm keeps at
    least `floor` and the probabilities still sum to 1. The floor is also the overlap guarantee
    off-policy evaluation relies on: no propensity in the log is ever below it.
    """
    floor = settings()['floor'] if floor is None else float(floor)
    n = len(state['arms'])
    if n < 2:
        raise ValueError('a bandit needs at least 2 archetypes')
    if not 0 <= floor < 1 / n:
        raise ValueError(f'exploration floor must be in [0, {1 / n:.3f}) for {n} archetypes, got {floor}')
    win = win_probabilities(state, seed, draws)
    return {name: floor + (1 - n * floor) * win[name] for name in win}


def choose(state, seed=None, floor=None, at=None, context=None):
    """Pick the next archetype. Returns the assignment, propensity included, for the OPE log."""
    probs = policy(state, floor=floor, seed=0 if seed is None else seed)
    rng = random.Random(seed)
    arms = sorted(probs)
    pick, acc = arms[-1], 0.0
    r = rng.random()
    for name in arms:
        acc += probs[name]
        if r < acc:
            pick = name
            break
    return {'arm': pick, 'propensity': round(probs[pick], 6), 'policy': {k: round(v, 6) for k, v in probs.items()},
            'policy_version': state.get('policy_version', 1),
            'at': (at or datetime.now(timezone.utc)).isoformat() if not isinstance(at, str) else at,
            **({'context': context} if context else {})}


def record_assignment(assignment, path: Path | None = None):
    f = path or assignments_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open('a', encoding='utf-8') as fh:
        fh.write(json.dumps(assignment, ensure_ascii=False) + '\n')
    return assignment


def assignments(path: Path | None = None):
    f = path or assignments_file()
    if not f.exists():
        return []
    return [json.loads(ln) for ln in f.read_text(encoding='utf-8').splitlines() if ln.strip()]


# ------------------------------------------------------------------ learning from the metrics log
def reading_evidence(row, arms):
    """(archetype, clicks, impressions) from one metrics reading, or None when it says nothing
    about a thumbnail archetype. CTR is in percent (metrics.DEFINITIONS); below the configured
    minimum impressions a reading concludes nothing and is skipped, not half-counted."""
    x = row.get('experiment') or {}
    arm = x.get('variant') or row.get('archetype')
    m = row.get('metrics') or {}
    impressions = m.get('impressions')
    if arm not in arms or not impressions:
        return None
    if 'clicks' in m:
        clicks = float(m['clicks'])
    elif m.get('impressions_ctr') is not None:
        clicks = float(impressions) * float(m['impressions_ctr']) / 100.0
    else:
        return None
    return arm, min(clicks, float(impressions)), int(impressions)


def apply_readings(state, rows, min_impressions=None):
    """Fold every not-yet-applied reading into the posteriors. Idempotent per (platform, video, window)."""
    floor_n = settings()['min_impressions'] if min_impressions is None else min_impressions
    applied, skipped = set(state['applied']), []
    used = 0
    for row in rows:
        key = '|'.join(str(row.get(k)) for k in ('platform', 'video', 'window'))
        if key in applied:
            continue
        ev = reading_evidence(row, state['arms'])
        if ev is None:
            continue
        arm, clicks, impressions = ev
        if impressions < floor_n:
            skipped.append({'key': key, 'arm': arm, 'impressions': impressions,
                            'why': f'below {floor_n} impressions: concludes nothing'})
            continue
        a = state['arms'][arm]
        a['alpha'] += clicks
        a['beta'] += impressions - clicks
        a['impressions'] += impressions
        a['clicks'] += clicks
        state['applied'].append(key)
        applied.add(key)
        used += 1
    return {'applied_readings': used, 'skipped': skipped}


def _week(day: date):
    iso = day.isocalendar()
    return f'{iso[0]}-W{iso[1]:02d}'


def weekly_update(state=None, rows=None, today: date | None = None, force=False, path: Path | None = None):
    """The weekly posterior update (#90): at most once per ISO week unless forced.

    Posteriors move in weekly batches, not per video, so one viral outlier cannot swing the
    allocation before the next editions are even packaged. `rows` defaults to the metrics log.
    """
    state = load(path) if state is None else state
    today = today or date.today()
    week = _week(today)
    if state.get('last_weekly_update') == week and not force:
        return {'ok': True, 'updated': False, 'week': week,
                'why': 'already updated this week (posteriors move weekly; --force overrides)',
                'arms': summary(state)}
    if rows is None:
        from . import metrics
        rows = metrics.readings()
    r = apply_readings(state, rows)
    state['last_weekly_update'] = week
    state['policy_version'] = int(state.get('policy_version', 1)) + (1 if r['applied_readings'] else 0)
    save(state, path)
    return {'ok': True, 'updated': True, 'week': week, **r, 'policy_version': state['policy_version'],
            'arms': summary(state),
            'note': 'Promote a new allocation only after newsreel ope-check passes on the assignment log (#91).'}


def status(state=None, seed=0):
    state = load() if state is None else state
    return {'arms': summary(state), 'policy': {k: round(v, 4) for k, v in policy(state, seed=seed).items()},
            'exploration_floor': settings()['floor'], 'last_weekly_update': state.get('last_weekly_update'),
            'policy_version': state.get('policy_version', 1), 'assignments_logged': len(assignments())}
