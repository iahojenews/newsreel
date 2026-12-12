"""Reading experiment results: aggregation with confidence intervals (#86), a
lightweight ranker that only suggests (#87) and an offline ranking model (#88).

Rules before models, in that order (the staged plan: rules first, a lightweight
ranker from 30 labelled episodes, a full offline model from 100):

- #86 `aggregate` / `compare`: plain statistics per archetype/topic/variant,
  one fixed measurement window at a time, with 95% confidence intervals and
  the existing guardrails (minimum samples; a CTR below 1,000 impressions
  concludes nothing). No model, no invented trend: below the minimum the
  answer is "inconclusive".
- #87 `ranker`: Bayesian-shrinkage scoring per thumbnail archetype / hook
  type. It needs 30 labelled episodes before it says anything, it only ever
  *suggests*, and a decision needs two completed 7-day batches on top of the
  suggestion. No heavy dependency: the arithmetic is here.
- #88 `train_offline` / `predict_offline`: ridge regression (own solver, no
  dependency) over episode features for CTR and retention, trained offline
  only once 100+ labelled episodes exist in one window. Below the gate it
  refuses and says how many are missing. The model is a plain JSON-able dict;
  nothing here publishes, assigns or decides by itself.

A "labelled" row carries the metric value plus at least one of
archetype/hook/topic. Rows may be metrics readings (`newsreel/metrics.py`:
`{window, metrics: {...}, experiment: {variant, archetype, topic, hook}}`) or
flat dicts (`{window, variant, archetype, topic, hook, <metric>: value}`).
Synthetic rows in tests are labelled as such there; this module never
fabricates a result.
"""
from __future__ import annotations

import math
from statistics import mean, median, stdev

from .windows import WINDOWS, comparable

MIN_IMPRESSIONS_CTR = 1000
RANKER_MIN_LABELLED = 30      # #87 gate
RANKER_MIN_BATCHES = 2        # batches of 7 days before a decision
OFFLINE_MIN_LABELLED = 100    # #88 gate
CTR_METRICS = ('ctr', 'impressions_ctr')
LABEL_FIELDS = ('archetype', 'hook', 'topic', 'variant', 'layout', 'colour', 'composition')


# ---------------- row normalization ----------------
def normalize_row(row: dict, metric: str) -> dict | None:
    """One comparable observation, or None when the metric is absent/non-numeric."""
    metrics = row.get('metrics') or {}
    value = metrics.get(metric, row.get(metric))
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        return None
    exp = row.get('experiment') or {}
    out = {'value': float(value), 'window': row.get('window'), 'platform': row.get('platform'),
           'video': row.get('video'), 'read_at': row.get('read_at', ''),
           'impressions': metrics.get('impressions', row.get('impressions')),
           'batch': row.get('batch', exp.get('batch'))}
    for field in LABEL_FIELDS:
        out[field] = row.get(field, exp.get(field))
    # Thumbnail archetype may be recorded per published variant.
    if not out['archetype'] and isinstance(row.get('archetypes'), dict) and row['archetypes']:
        first = next(iter(row['archetypes'].values()))
        out['archetype'] = first.get('archetype') if isinstance(first, dict) else first
    return out


def labelled(rows, metric: str, window: str) -> list[dict]:
    """Rows of exactly this fixed window, deduplicated by the single-read rule."""
    if window not in WINDOWS:
        raise SystemExit(f'window must be one of {sorted(WINDOWS)}')
    norm = [r for r in (normalize_row(r, metric) for r in rows) if r and r['window'] == window]
    # comparable() keys on (platform, video, window); rows without a video id
    # (e.g. imported aggregates) are kept as distinct observations.
    with_video = [r for r in norm if r['video']]
    kept, _ = comparable(with_video)
    return kept + [r for r in norm if not r['video']]


def _is_labelled(r: dict) -> bool:
    return any(r.get(f) for f in ('archetype', 'hook', 'topic'))


# ---------------- #86 aggregation with confidence intervals ----------------
def _summary(values: list[float]) -> dict:
    n = len(values)
    out = {'n': n, 'mean': mean(values), 'median': median(values),
           'sd': stdev(values) if n > 1 else 0.0, 'ci95': None}
    if n > 1:
        half = 1.96 * out['sd'] / math.sqrt(n)  # normal approximation, stated as such
        out['ci95'] = [out['mean'] - half, out['mean'] + half]
    return out


def aggregate(rows, metric: str, window: str, group_by=('archetype', 'topic'),
              min_samples: int = 3) -> dict:
    """Mean/median/95% CI per group, one window only. Rules, not a model (#86)."""
    obs = labelled(rows, metric, window)
    groups: dict[tuple, list[dict]] = {}
    for r in obs:
        groups.setdefault(tuple(r.get(g) or 'unknown' for g in group_by), []).append(r)
    out = {}
    for key, rs in sorted(groups.items()):
        s = _summary([r['value'] for r in rs])
        impressions = sum(r['impressions'] for r in rs if isinstance(r['impressions'], (int, float)))
        reasons = []
        if s['n'] < min_samples:
            reasons.append(f'n={s["n"]} below min_samples={min_samples}')
        if metric in CTR_METRICS and impressions < MIN_IMPRESSIONS_CTR:
            reasons.append(f'{impressions:g} impressions below {MIN_IMPRESSIONS_CTR}: a CTR concludes nothing')
        s.update({'group': dict(zip(group_by, key)), 'impressions': impressions or None,
                  'conclusive': not reasons, 'inconclusive_reasons': reasons})
        out['|'.join(key)] = s
    return {'metric': metric, 'window': window, 'platform': WINDOWS[window]['platform'],
            'group_by': list(group_by), 'observations': len(obs), 'groups': out,
            'method': 'mean/median with normal-approximation 95% CI; same window only'}


def compare(rows, metric: str, window: str, control: str, treatment: str,
            group_field: str = 'variant', min_samples: int = 3,
            min_relative_lift: float = 0.10) -> dict:
    """Apply a preregistered decision rule to two variants of one batch (#86).

    Adopt only when both sides reach `min_samples`, the CTR impressions
    guardrail passes, and the treatment mean beats control by at least
    `min_relative_lift`. Anything else is keep-control or inconclusive.
    """
    obs = labelled(rows, metric, window)
    sides = {name: [r for r in obs if r.get(group_field) == name] for name in (control, treatment)}
    result = {'metric': metric, 'window': window, 'group_field': group_field,
              'control': control, 'treatment': treatment, 'decision': 'inconclusive', 'reasons': []}
    for name, rs in sides.items():
        result[name] = _summary([r['value'] for r in rs]) if rs else {'n': 0, 'mean': None, 'median': None, 'ci95': None}
        if len(rs) < min_samples:
            result['reasons'].append(f'{name}: n={len(rs)} below min_samples={min_samples}')
        if metric in CTR_METRICS:
            imp = sum(r['impressions'] for r in rs if isinstance(r['impressions'], (int, float)))
            result[name]['impressions'] = imp or None
            if imp < MIN_IMPRESSIONS_CTR:
                result['reasons'].append(f'{name}: {imp:g} impressions below {MIN_IMPRESSIONS_CTR}')
    if result['reasons']:
        return result
    c, t = result[control], result[treatment]
    diff = t['mean'] - c['mean']
    se = math.sqrt((c['sd'] ** 2) / c['n'] + (t['sd'] ** 2) / t['n'])
    result.update({'difference': diff, 'difference_ci95': [diff - 1.96 * se, diff + 1.96 * se],
                   'relative_lift': diff / c['mean'] if c['mean'] else None})
    if result['relative_lift'] is not None and result['relative_lift'] >= min_relative_lift:
        result['decision'] = 'adopt_treatment'
    else:
        result['decision'] = 'keep_control'
        result['reasons'].append(f'relative lift below the preregistered {min_relative_lift:.0%}')
    return result


# ---------------- #87 lightweight ranker (suggests only) ----------------
def ranker(rows, metric: str, window: str, field: str = 'archetype',
           min_labelled: int = RANKER_MIN_LABELLED, prior_strength: float = 5.0) -> dict:
    """Bayesian-shrinkage ranking of archetype/hook types (#87).

    Score = (sum + k * global mean) / (n + k): small samples are pulled toward
    the global mean instead of winning by luck. Below 30 labelled episodes it
    returns `ready: False` and no ranking. Even when ready it only suggests;
    see `ranker_decision` for the two-batch rule.
    """
    if field not in ('archetype', 'hook'):
        raise SystemExit('ranker field must be archetype or hook')
    obs = [r for r in labelled(rows, metric, window) if _is_labelled(r) and r.get(field)]
    base = {'metric': metric, 'window': window, 'field': field, 'labelled': len(obs),
            'min_labelled': min_labelled, 'action': 'suggest_only'}
    if len(obs) < min_labelled:
        return {**base, 'ready': False, 'ranking': [],
                'reason': f'{len(obs)} labelled episodes; the ranker needs {min_labelled} before suggesting'}
    prior = mean(r['value'] for r in obs)
    groups: dict[str, list[float]] = {}
    for r in obs:
        groups.setdefault(r[field], []).append(r['value'])
    ranking = []
    for name, values in groups.items():
        n = len(values)
        score = (sum(values) + prior_strength * prior) / (n + prior_strength)
        sd = stdev(values) if n > 1 else 0.0
        ranking.append({'value': name, 'n': n, 'mean': mean(values), 'score': score,
                        'score_se': sd / math.sqrt(n + prior_strength)})
    ranking.sort(key=lambda r: (-r['score'], r['value']))
    return {**base, 'ready': True, 'prior_mean': prior, 'prior_strength': prior_strength,
            'ranking': ranking, 'suggestion': ranking[0]['value'] if ranking else None,
            'reason': 'suggestion only: a decision needs two completed 7-day batches (ranker_decision)'}


def ranker_decision(ranking_result: dict, batches_completed: int) -> dict:
    """The #87 decision gate: suggestion + two batches, never the ranker alone."""
    if not ranking_result.get('ready'):
        return {'decision': 'none', 'reason': ranking_result.get('reason', 'ranker not ready')}
    if batches_completed < RANKER_MIN_BATCHES:
        return {'decision': 'none', 'suggestion': ranking_result.get('suggestion'),
                'reason': f'{batches_completed} batch(es) completed; decide only after {RANKER_MIN_BATCHES}'}
    top = ranking_result['ranking'][0]
    second = ranking_result['ranking'][1] if len(ranking_result['ranking']) > 1 else None
    if second and top['score'] - second['score'] <= 1.96 * math.hypot(top['score_se'], second['score_se']):
        return {'decision': 'none', 'suggestion': top['value'],
                'reason': 'top two scores are within noise; keep testing instead of deciding'}
    return {'decision': 'adopt_suggestion', 'suggestion': top['value'],
            'reason': f'two batches done and the suggestion leads beyond noise (n={top["n"]})'}


# ---------------- #88 offline ranking model (100+ labelled) ----------------
CATEGORICAL_FEATURES = ('archetype', 'hook', 'topic', 'layout', 'colour', 'composition', 'variant')
NUMERIC_FEATURES = ('duration_seconds', 'title_chars', 'thumbnail_words', 'stories',
                    'motion_share', 'hook_seconds')


def episode_features(row: dict) -> dict:
    """Features of one episode/row for the offline model (no outcome leakage)."""
    exp = row.get('experiment') or {}
    feats = {}
    for field in CATEGORICAL_FEATURES:
        value = row.get(field, exp.get(field))
        if value:
            feats[f'{field}={value}'] = 1.0
    for field in NUMERIC_FEATURES:
        value = row.get(field, exp.get(field))
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            feats[field] = float(value)
    return feats


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting (small, dense, offline)."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-12:
            m[col][col] += 1e-9
            pivot = col
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(n):
            if r != col and m[r][col]:
                factor = m[r][col] / m[col][col]
                m[r] = [x - factor * y for x, y in zip(m[r], m[col])]
    return [m[i][n] / m[i][i] for i in range(n)]


def _fit_ridge(xs: list[list[float]], ys: list[float], lam: float) -> list[float]:
    p = len(xs[0])
    a = [[sum(x[i] * x[j] for x in xs) + (lam if i == j else 0.0) for j in range(p)] for i in range(p)]
    b = [sum(x[i] * y for x, y in zip(xs, ys)) for i in range(p)]
    return _solve(a, b)


def _metrics(ys, preds) -> dict:
    n = len(ys)
    mae = mean(abs(y - p) for y, p in zip(ys, preds))
    ss_tot = sum((y - mean(ys)) ** 2 for y in ys)
    ss_res = sum((y - p) ** 2 for y, p in zip(ys, preds))
    return {'n': n, 'mae': mae, 'r2': 1 - ss_res / ss_tot if ss_tot else None}


def train_offline(rows, target: str, window: str,
                  min_labelled: int = OFFLINE_MIN_LABELLED, lam: float = 1.0) -> dict:
    """Train the #88 offline ridge model for one target (CTR or retention).

    Refuses below 100 labelled episodes in the one fixed window. Features are
    standardized; every fifth row (deterministic order) is held out so the
    reported validation numbers are not the training fit. The returned dict
    is the whole model: store it as JSON next to the data it came from.
    """
    if target not in ('ctr', 'impressions_ctr', 'retention_30s', 'average_view_percentage'):
        raise SystemExit('offline target must be ctr/impressions_ctr or retention_30s/average_view_percentage')
    obs, feats = [], []
    for row in rows:
        norm = normalize_row(row, target)
        if norm and norm['window'] == window and _is_labelled(norm):
            obs.append(norm)
            feats.append(episode_features(row))
    # Single-read dedupe by video when ids exist.
    seen, pairs = set(), []
    for norm, f in zip(obs, feats):
        key = norm['video']
        if key and key in seen:
            continue
        seen.add(key)
        pairs.append((norm, f))
    if len(pairs) < min_labelled:
        return {'ready': False, 'target': target, 'window': window, 'labelled': len(pairs),
                'min_labelled': min_labelled,
                'reason': f'{len(pairs)} labelled episodes; the offline model needs {min_labelled} '
                          f'({min_labelled - len(pairs)} missing). Use aggregate (#86) and the ranker (#87) meanwhile.'}
    names = sorted({k for _, f in pairs for k in f})
    if not names:
        return {'ready': False, 'target': target, 'window': window, 'labelled': len(pairs),
                'reason': 'no episode features recorded; label archetype/hook/topic first'}
    matrix = [[f.get(name, 0.0) for name in names] for _, f in pairs]
    ys = [norm['value'] for norm, _ in pairs]
    means = [mean(col) for col in zip(*matrix)]
    sds = [(stdev(col) if len(col) > 1 and stdev(col) else 1.0) for col in zip(*matrix)]
    z = [[(x - means[j]) / sds[j] for j, x in enumerate(row)] for row in matrix]
    train_idx = [i for i in range(len(ys)) if i % 5 != 4]
    hold_idx = [i for i in range(len(ys)) if i % 5 == 4]
    # Fit on train, validate on holdout, then refit on everything for the model.
    coef_hold = _fit_ridge([[1.0] + z[i] for i in train_idx], [ys[i] for i in train_idx], lam)
    hold_preds = [coef_hold[0] + sum(c * v for c, v in zip(coef_hold[1:], z[i])) for i in hold_idx]
    coef = _fit_ridge([[1.0] + row for row in z], ys, lam)
    train_preds = [coef[0] + sum(c * v for c, v in zip(coef[1:], row)) for row in z]
    return {'ready': True, 'kind': 'ridge', 'target': target, 'window': window,
            'platform': WINDOWS[window]['platform'], 'labelled': len(pairs), 'lambda': lam,
            'features': names, 'means': means, 'sds': sds,
            'intercept': coef[0], 'coefficients': dict(zip(names, coef[1:])),
            'validation_holdout': _metrics([ys[i] for i in hold_idx], hold_preds),
            'in_sample': _metrics(ys, train_preds),
            'note': 'offline ranking aid only; it never assigns or publishes by itself'}


def predict_offline(model: dict, episode: dict) -> float:
    """Predicted target for one episode dict under a trained #88 model."""
    if not model.get('ready'):
        raise SystemExit(model.get('reason', 'offline model is not trained'))
    feats = episode_features(episode)
    total = model['intercept']
    for j, name in enumerate(model['features']):
        total += model['coefficients'][name] * (feats.get(name, 0.0) - model['means'][j]) / model['sds'][j]
    return total
