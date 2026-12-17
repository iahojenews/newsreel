"""Measuring local LLM candidates before one touches a real edition (Phase 3 research: #57, #58, #63).

- `poc(...)` (#57): run one bounded pipeline step -- the script draft, dossier in / JSON out -- through
  the existing local provider (`newsreel/llm.py`) for 2-3 configurable candidate models, over every
  golden-set case, and report wall time, tokens, tokens/second, memory and golden quality per candidate.
  Candidates that cannot fit the target machine are reported as skipped, never silently run; the
  reference target is a 6 GB VRAM card (RTX 4050) with 32 GB RAM, where an 8B model at Q4 fits
  tightly and a 14B does not. Nothing is downloaded here: pulling a model stays a person's step
  (`ollama pull <model>`), and a candidate that is not installed is an error row, not a crash.
- `locale_report(...)` (#58): the same candidates broken down by delivery locale (pt-BR, en, es),
  using the package's own speech/voice checks plus the golden score, so a model that is fine in
  English but breaks Portuguese voice rules is visible instead of averaged away.
- `decision(...)` (#63): the hybrid vs fully local vs stay-on-Claude record, filled only from metric
  files that exist (golden results, cost baseline, episode `llm_runs`); anything not measured yet is
  reported as pending measurement. No number is invented.

Reports land in `data/golden/results/` (channel data, outside Git). Tests inject fake transports:
no network, no model download, no credentials.
"""
from __future__ import annotations

import re
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from . import golden, hardware, hybrid, llm
from .util import read, write

# Reference target for the PoC (#57): 6 GB VRAM, 32 GB RAM. A Qwen3-8B at Q4 fits tightly
# (mostly on the GPU, the rest in RAM); 14B-class weights do not fit and are skipped.
TARGET = {'name': 'RTX 4050 class (6 GB VRAM, 32 GB RAM)', 'vram_bytes': 6 * hardware.GB,
          'ram_bytes': 32 * hardware.GB, 'disk_free_bytes': None}
DEFAULT_CANDIDATES = ('qwen3:8b', 'granite4.2:8b', 'qwen3:4b')
LOCALES = ('pt-BR', 'en', 'es')
PENDING = 'pending measurement'


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _slug(model: str) -> str:
    return re.sub(r'[^A-Za-z0-9_.-]+', '-', str(model)).strip('-') or 'model'


def _median(vals):
    vals = [v for v in vals if v is not None]
    return round(statistics.median(vals), 3) if vals else None


# ------------------------------------------------------------------ candidates and fit (#57)
def candidate_plan(models=None, hw: dict | None = None, catalog: dict | None = None):
    """Each candidate with its fit on the target machine, from the shipped catalog (#61 tiers).

    A model missing from the catalog is `unknown`: it may still run (the person chose it), but its
    size is not guessed. `cpu`/`too_big`/`no_disk` candidates are skipped by `poc` (the draft step is measured on the
    GPU; a 14B that only fits in RAM is not a fit for it) unless explicitly allowed.
    """
    hw = {**TARGET, **(hw or {})}
    cat = {m['tag']: m for m in (catalog or hardware.catalog())['models']}
    seen, rows = set(), []
    for model in models or DEFAULT_CANDIDATES:
        model = str(model).strip()
        if not model or model in seen:
            continue
        seen.add(model)
        m = cat.get(model)
        if m is None:
            rows.append({'model': model, 'fit': 'unknown', 'need_gb': None, 'size_gb': None,
                         'note': 'not in the shipped catalog; size not guessed, check `ollama show`'})
        else:
            fit = hardware.fit(m, hw)
            note = {'gpu': 'fits fully on the GPU', 'partial': 'fits tightly: most layers on the GPU, the rest in RAM',
                    'cpu': 'runs from RAM (slow); not a GPU fit on this machine',
                    'too_big': 'does not fit this machine', 'no_disk': 'not enough free disk'}[fit]
            rows.append({'model': model, 'fit': fit, 'need_gb': hardware.need_gb(m),
                         'size_gb': m['size_gb'], 'params_b': m.get('params_b'), 'note': note})
    return {'target': hw.get('name') or 'this machine', 'vram_gb': round((hw.get('vram_bytes') or 0) / hardware.GB, 1) or None,
            'ram_gb': round((hw.get('ram_bytes') or 0) / hardware.GB, 1) or None, 'candidates': rows}


def _transport_for(transport, spec):
    """A {model: fake} map ('*' = every candidate); a callable transport is a factory(spec), see poc()."""
    if isinstance(transport, dict):
        return transport.get(spec.model, transport.get('*'))
    return None


def _summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if not r.get('error')]
    secs = [r['seconds'] for r in ok]
    out_tokens = sum(r['output_tokens'] for r in ok)
    return {
        'cases': len(rows), 'drafted': len(ok), 'failed': len(rows) - len(ok),
        'seconds_total': round(sum(secs), 2) if secs else None,
        'seconds_median': _median(secs), 'seconds_max': max(secs) if secs else None,
        'input_tokens': sum(r['input_tokens'] for r in ok), 'output_tokens': out_tokens,
        'output_tokens_per_second': round(out_tokens / sum(secs), 2) if secs and sum(secs) > 0 else None,
        'usd': round(sum(r['usd'] or 0 for r in ok), 4) if ok else None,
        'vram_max_bytes': max((r['memory']['vram_bytes'] for r in ok
                               if r.get('memory') and r['memory'].get('vram_bytes') is not None), default=None),
        'golden_passed': sum(bool(r['golden']['pass']) for r in ok),
        'golden_pass_rate': round(sum(bool(r['golden']['pass']) for r in ok) / len(ok), 3) if ok else None,
        'fact_recall_mean': _median([r['golden']['fact']['recall'] for r in ok]),
        'forbidden_hits': sum(len(r['golden']['fact']['forbidden_hits']) for r in ok),
        'ungrounded_numbers': sum(len(r['golden']['fact']['ungrounded_numbers']) for r in ok),
        'checks_passed': sum(r['golden']['checks']['natural_speech'] and r['golden']['checks']['voice_text'] for r in ok),
    }


def poc(models=None, label_prefix: str = 'poc', provider: str = 'openai-compatible', base_url: str | None = None,
        hw: dict | None = None, allow_too_big: bool = False, transport=None, check_fn=None, memory_fn=None,
        write_report: bool = True):
    """Draft every golden case with each candidate model and compare them (#57).

    `transport` is for tests: a {model: fake} map ('*' for all candidates) or a factory(spec) -> fake.
    With no transport the real local server is used and each candidate is preflighted with
    `llm.check` (installed? pinned digest?), so a missing model is a skipped row with the
    `ollama pull` hint instead of a half-finished run. Candidate scripts are written as
    `candidates/<label>.json`, so `golden-eval`, `golden-blind` and `golden-locale-report` work on them.
    """
    plan = candidate_plan(models, hw)
    if not plan['candidates']:
        raise SystemExit('No candidate models: pass --model at least once.')
    cases = golden.cases()
    if not cases:
        raise SystemExit('The golden set is empty: create cases first (golden-new), then golden-check.')
    factory = transport if callable(transport) else None
    results = []
    for cand in plan['candidates']:
        model, label = cand['model'], f"{label_prefix}-{_slug(cand['model'])}"
        row = {**cand, 'label': label, 'provider': provider, 'status': 'ran', 'cases': {}}
        if cand['fit'] in ('cpu', 'too_big', 'no_disk') and not allow_too_big:
            row.update(status='skipped', reason=f"{cand['note']} on {plan['target']}; pass --allow-too-big to run it anyway")
            results.append(row); continue
        spec = llm.spec('local', provider=provider, model=model, base_url=base_url)
        fake = factory(spec) if factory else _transport_for(transport, spec)
        if fake is None:  # real run: preflight, never download
            chk = (check_fn or llm.check)(spec)
            if not chk.get('ok'):
                row.update(status='skipped', reason=chk.get('error') or 'local model check failed')
                results.append(row); continue
            row['digest'] = chk.get('digest')
        for c in cases:
            case = read(c / 'case.json')
            t0 = time.monotonic()
            try:
                turns, r = hybrid.draft_turns(case, spec, fake)
            except llm.LLMError as e:
                row['cases'][c.name] = {'error': str(e)}; continue
            cand_doc = {'label': label, 'language': case.get('language'), 'script_turns': turns,
                        'run': {'provider': r['provider'], 'model': r.get('model'), 'seconds': r['seconds'],
                                'usage': r['usage'], 'usd': r.get('usd'), 'at': _now()}}
            write(c / 'candidates' / f'{label}.json', cand_doc)
            mem = None
            if provider == 'openai-compatible':
                mem = (memory_fn(spec) if memory_fn else (llm.memory(spec) if fake is None else None))
            row['cases'][c.name] = {
                'language': case.get('language'), 'turns': len(turns), 'seconds': round(time.monotonic() - t0, 3),
                'input_tokens': r['usage'].get('input_tokens', 0), 'output_tokens': r['usage'].get('output_tokens', 0),
                'usd': r.get('usd'), 'memory': mem, 'golden': golden.score(case, cand_doc)}
        row['summary'] = _summarize(list(row['cases'].values()))
        if row['summary']['drafted'] == 0:
            row['status'] = 'failed'
        results.append(row)
    report = {'kind': 'llm-poc', 'step': 'draft', 'at': _now(), 'plan': plan, 'candidates': results,
              'note': 'One pipeline step (script draft) per candidate over the golden set. '
                      'LLM and voice run sequentially: on 6 GB VRAM they do not fit together.'}
    if write_report:
        out_dir = golden.root() / 'results'
        write(out_dir / f'{label_prefix}-poc.json', report)
        (out_dir / f'{label_prefix}-poc.md').parent.mkdir(parents=True, exist_ok=True)
        (out_dir / f'{label_prefix}-poc.md').write_text(render_poc_markdown(report), encoding='utf-8')
        report['files'] = [str(out_dir / f'{label_prefix}-poc.json'), str(out_dir / f'{label_prefix}-poc.md')]
    return report


def _fmt(v, suffix=''):
    return PENDING if v is None else f'{v}{suffix}'


def render_poc_markdown(report: dict) -> str:
    plan = report['plan']
    lines = ['# Local LLM PoC: script draft step (#57)', '',
             f"Target: {plan['target']} (VRAM {_fmt(plan['vram_gb'], ' GB')}, RAM {_fmt(plan['ram_gb'], ' GB')}). "
             f"Run at {report['at']}. Quality is the golden harness (#21); style is `golden-blind`, separately.", '',
             '| Candidate | Fit | Need | Status | Cases drafted | Median s/case | Output tok/s | VRAM max | '
             'Golden pass | Fact recall (median) | Forbidden | Ungrounded | Checks pass | $ |',
             '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for c in report['candidates']:
        s = c.get('summary') or {}
        vram = round(s['vram_max_bytes'] / hardware.GB, 2) if s.get('vram_max_bytes') else None
        lines.append('| ' + ' | '.join([
            f"`{c['model']}`", c['fit'], _fmt(c.get('need_gb'), ' GB'), c['status'],
            f"{s.get('drafted', 0)}/{s.get('cases', 0)}" if s else '-',
            _fmt(s.get('seconds_median')), _fmt(s.get('output_tokens_per_second')), _fmt(vram, ' GB'),
            _fmt(s.get('golden_pass_rate')), _fmt(s.get('fact_recall_mean')),
            _fmt(s.get('forbidden_hits')), _fmt(s.get('ungrounded_numbers')),
            f"{s.get('checks_passed', '-')}/{s.get('drafted', '-')}" if s else '-', _fmt(s.get('usd'))]) + ' |')
        if c.get('reason'):
            lines.append(f"\n- `{c['model']}` skipped: {c['reason']}")
        for name, r in (c.get('cases') or {}).items():
            if r.get('error'):
                lines.append(f"- `{c['model']}` on case `{name}`: {r['error']}")
    lines += ['', 'Next: `golden-blind <label>` for style, `golden-locale-report <label>...` for the '
              'per-locale breakdown (#58), then `llm-decision` for the record (#63). '
              'A candidate is not adopted from this table alone: see the gates in docs/local-llm.md.', '']
    return '\n'.join(lines)


# ------------------------------------------------------------------ per-locale quality (#58)
def normalize_locale(code) -> str:
    """Delivery language -> the shipped locale it is scored under (en-US -> en, pt -> pt-BR)."""
    c = str(code or '').strip()
    low = c.lower()
    if low.startswith('pt'):
        return 'pt-BR'
    if low.startswith('en'):
        return 'en'
    if low.startswith('es'):
        return 'es'
    return c or 'unknown'


def _locale_row(case_name, case, cand):
    from . import checks
    turns = cand.get('script_turns') or []
    doc = {**cand, 'language': cand.get('language') or case.get('language'), 'script_turns': turns}
    score = golden.score(case, cand)
    speech, voice = checks.natural_speech(doc), checks.voice_text(doc)
    return {'case': case_name, 'locale': normalize_locale(doc['language']), 'language': doc['language'],
            'turns': len(turns), 'pass': score['pass'],
            'fact_recall': score['fact']['recall'], 'forbidden_hits': len(score['fact']['forbidden_hits']),
            'ungrounded_numbers': len(score['fact']['ungrounded_numbers']),
            'date_errors': len(score['date']['excluded_used']) + len(score['date']['out_of_window']),
            'source_errors': len(score['date']['turns_without_source']) + len(score['date']['unknown_sources']),
            'speech_ok': speech['ok'], 'speech_fail': speech['fail'], 'speech_review': speech['review'],
            'speech_items': speech['items'], 'voice_ok': voice['ok'],
            'voice_error_turns': [r['id'] for r in voice['turns']], 'voice_errors': voice['turns'],
            'checks_ok': speech['ok'] and voice['ok']}


def _aggregate_locale(rows):
    def agg(rs):
        return {'cases': len(rs), 'passed': sum(r['pass'] for r in rs),
                'pass_rate': round(sum(r['pass'] for r in rs) / len(rs), 3) if rs else None,
                'fact_recall_mean': _median([r['fact_recall'] for r in rs]),
                'forbidden_hits': sum(r['forbidden_hits'] for r in rs),
                'ungrounded_numbers': sum(r['ungrounded_numbers'] for r in rs),
                'date_errors': sum(r['date_errors'] for r in rs), 'source_errors': sum(r['source_errors'] for r in rs),
                'speech_ok': sum(r['speech_ok'] for r in rs), 'speech_fail': sum(r['speech_fail'] for r in rs),
                'speech_review': sum(r['speech_review'] for r in rs),
                'voice_ok': sum(r['voice_ok'] for r in rs),
                'voice_error_turns': sum(len(r['voice_error_turns']) for r in rs),
                'checks_ok': sum(r['checks_ok'] for r in rs)}
    by_locale = {loc: agg([r for r in rows if r['locale'] == loc]) for loc in sorted({r['locale'] for r in rows})}
    return {'overall': agg(rows), 'by_locale': by_locale,
            'missing_locales': [loc for loc in LOCALES if loc not in by_locale]}


def locale_report(labels, write_report: bool = True):
    """Compare candidate labels per delivery locale (#58): golden score plus the speech/voice checks
    of that locale (`check-speech` / `check-voice-text` rules), never averaged across languages.
    A locale with no case for a label is reported missing, not as zero or as a pass."""
    if isinstance(labels, str):
        labels = [labels]
    cases = golden.cases()
    out = []
    for label in labels:
        rows = []
        for c in cases:
            f = c / 'candidates' / f'{label}.json'
            if f.exists():
                rows.append(_locale_row(c.name, read(c / 'case.json'), read(f)))
        out.append({'label': label, 'rows': rows, **_aggregate_locale(rows),
                    **({'error': f'no case has candidates/{label}.json'} if not rows else {})})
    if not any(r['rows'] for r in out):
        raise SystemExit('No candidate found for any label: run llm-poc or golden-draft first.')
    report = {'kind': 'golden-locale-report', 'at': _now(), 'locales': list(LOCALES), 'labels': out,
              'note': 'Golden pass covers fact/date/source rules; checks_ok adds the locale speech and '
                      'voice-text rules. Both must hold per locale: a model is not adopted on an average.'}
    if write_report:
        out_dir = golden.root() / 'results'
        write(out_dir / 'locale-report.json', report)
        (out_dir / 'locale-report.md').write_text(render_locale_markdown(report), encoding='utf-8')
        report['files'] = [str(out_dir / 'locale-report.json'), str(out_dir / 'locale-report.md')]
    return report


def render_locale_markdown(report: dict) -> str:
    lines = ['# Script quality by locale (#58)', '',
             'Golden pass = fact, date and source rules. Checks = the locale\'s natural-speech and '
             'voice-text rules (`check-speech`, `check-voice-text`). A missing locale is unmeasured, not a pass.', '',
             '| Label | Locale | Cases | Golden pass | Fact recall (median) | Forbidden | Ungrounded | '
             'Speech ok | Speech fail/review | Voice ok | Voice error turns | Checks ok |',
             '|---|---|---|---|---|---|---|---|---|---|---|---|']
    for lab in report['labels']:
        if lab.get('error'):
            lines.append(f"| `{lab['label']}` | - | 0 | {lab['error']} | | | | | | | | |")
            continue
        for loc in list(LOCALES) + [x for x in lab['by_locale'] if x not in LOCALES]:
            a = lab['by_locale'].get(loc)
            if a is None:
                lines.append(f"| `{lab['label']}` | {loc} | 0 | {PENDING} (no case) | | | | | | | | |")
                continue
            lines.append('| ' + ' | '.join([
                f"`{lab['label']}`", loc, str(a['cases']), f"{a['passed']}/{a['cases']} ({a['pass_rate']})",
                _fmt(a['fact_recall_mean']), str(a['forbidden_hits']), str(a['ungrounded_numbers']),
                f"{a['speech_ok']}/{a['cases']}", f"{a['speech_fail']}/{a['speech_review']}",
                f"{a['voice_ok']}/{a['cases']}", str(a['voice_error_turns']),
                f"{a['checks_ok']}/{a['cases']}"]) + ' |')
    lines.append('')
    return '\n'.join(lines)


# ------------------------------------------------------------------ decision record (#63)
PATHS = ('claude', 'hybrid', 'local')
STYLE_MIN_WIN_RATE = 0.60  # style may lose in at most 40% of blind pairs (weighted, ties count half)
COST_MIN_EDITIONS = 5       # cost.report(): a baseline needs at least 5 editions measured the same way


def _read_json(path):
    try:
        return read(path)
    except (OSError, ValueError):
        return None


def label_metrics(label, results_dir: Path | None = None):
    """Everything measured about one golden label, from the files the harness already writes.
    Fields without a file behind them stay None (pending measurement); nothing is estimated."""
    d = Path(results_dir) if results_dir else golden.root() / 'results'
    m = {'label': label, 'sources': [], 'cases': None, 'passed': None, 'pass_rate': None,
         'fact_recall_mean': None, 'forbidden_hits': None, 'ungrounded_numbers': None,
         'date_errors': None, 'source_errors': None, 'checks_passed': None,
         'style_win_rate': None, 'style_pairs': None, 'seconds_median': None, 'seconds_total': None,
         'usd_total': None, 'usd_per_case': None, 'vram_max_bytes': None,
         'judge_agreement': None, 'judge_false_accepts': None, 'missing_locales': None, 'locale_checks': None}
    if not label:
        return m
    ev = _read_json(d / f'{label}.json')
    if ev and isinstance(ev.get('summary'), dict):
        s = ev['summary']; m['sources'].append(f'{label}.json')
        m.update(cases=s.get('cases'), passed=s.get('passed'), fact_recall_mean=s.get('fact_recall_mean'),
                 forbidden_hits=s.get('forbidden_hits'), ungrounded_numbers=s.get('ungrounded_numbers'),
                 date_errors=s.get('date_errors'), source_errors=s.get('source_errors'),
                 checks_passed=s.get('checks_passed'))
        if s.get('cases'):
            m['pass_rate'] = round((s.get('passed') or 0) / s['cases'], 3)
        style = (ev.get('style') or [{}])[-1]
        m['style_win_rate'], m['style_pairs'] = style.get('candidate_win_rate'), style.get('pairs')
    run = _read_json(d / f'{label}-run.json')
    if run:
        m['sources'].append(f'{label}-run.json')
        m['seconds_total'], m['usd_total'] = run.get('seconds_total'), run.get('usd')
        m['vram_max_bytes'] = run.get('vram_max_bytes')
        secs = [r['seconds'] for r in (run.get('cases') or {}).values() if isinstance(r, dict) and r.get('seconds') is not None]
        m['seconds_median'] = _median(secs)
    for f in sorted(d.glob('*-poc.json')) if d.exists() else []:
        poc_doc = _read_json(f) or {}
        for cand in poc_doc.get('candidates') or []:
            if cand.get('label') == label and cand.get('summary'):
                s = cand['summary']; m['sources'].append(f.name)
                m['seconds_median'] = s.get('seconds_median'); m['seconds_total'] = s.get('seconds_total')
                m['usd_total'] = s.get('usd'); m['vram_max_bytes'] = s.get('vram_max_bytes')
                if m['cases'] is None:
                    m.update(cases=s.get('drafted'), passed=s.get('golden_passed'), pass_rate=s.get('golden_pass_rate'),
                             fact_recall_mean=s.get('fact_recall_mean'), forbidden_hits=s.get('forbidden_hits'),
                             ungrounded_numbers=s.get('ungrounded_numbers'), checks_passed=s.get('checks_passed'))
    if m['usd_total'] is not None and m['cases']:
        m['usd_per_case'] = round(m['usd_total'] / m['cases'], 4)
    for f in sorted(d.glob(f'{label}-judge-*.json')) if d.exists() else []:
        j = _read_json(f) or {}
        m['sources'].append(f.name)
        m['judge_agreement'] = j.get('agreement')
        m['judge_false_accepts'] = len(j.get('false_accepts') or [])
    loc = _read_json(d / 'locale-report.json')
    for lab in (loc or {}).get('labels') or []:
        if lab.get('label') == label:
            m['sources'].append('locale-report.json')
            m['missing_locales'] = lab.get('missing_locales')
            m['locale_checks'] = {k: {'cases': v['cases'], 'checks_ok': v['checks_ok']}
                                  for k, v in (lab.get('by_locale') or {}).items()}
    return m


def episode_metrics(episodes_root: Path | None = None):
    """Cost (#20) and hybrid review effort (#59) from real editions: cost/usage.json totals and the
    `llm_runs` recorded in each episode.json. Editions without those files simply do not count."""
    from .util import episodes_dir
    root = Path(episodes_root) if episodes_root else episodes_dir()
    editions, reviews, runs, errors = [], [], {}, []
    for f in sorted(root.glob('*/episode.json')) if root.exists() else []:
        ep = _read_json(f)
        if ep is None:
            errors.append(str(f)); continue
        for r in ep.get('llm_runs') or []:
            if r.get('step') == 'review':
                reviews.append(r)
            else:
                key = f"{r.get('mode') or 'unknown'}:{r.get('provider')}:{r.get('model')}"
                agg = runs.setdefault(key, {'calls': 0, 'seconds': 0.0, 'usd': 0.0})
                agg['calls'] += 1; agg['seconds'] = round(agg['seconds'] + (r.get('seconds') or 0), 2)
                agg['usd'] = round(agg['usd'] + (r.get('usd') or 0), 4)
        usage = _read_json(f.parent / 'cost' / 'usage.json')
        if usage and isinstance(usage.get('total'), dict):
            editions.append({'edition': usage.get('edition') or f.parent.name,
                             'usd': usage['total'].get('usd'), 'wall_seconds': usage['total'].get('wall_seconds')})
    return {'cost_editions': len(editions), 'cost_usd_median': _median([e['usd'] for e in editions]),
            'cost_wall_minutes_median': _median([e['wall_seconds'] / 60 for e in editions if e['wall_seconds'] is not None]),
            'cost_baseline_ready': len(editions) >= COST_MIN_EDITIONS,
            'hybrid_reviews': len(reviews),
            'review_iterations_median': _median([r.get('iterations') for r in reviews]),
            'review_changed_share_median': _median([r.get('changed_share') for r in reviews]),
            'llm_runs': runs, 'unreadable': errors}


def _gate(name, status, detail):
    return {'gate': name, 'status': status, 'detail': detail}  # status: pass | fail | pending


def _path_gates(path, m, claude, episodes):
    gates = []
    if claude['pass_rate'] is None or m['pass_rate'] is None:
        gates.append(_gate('golden_pass_rate_not_lower', 'pending',
                           f"needs a golden evaluation for both labels (claude={claude['label']}, {path}={m['label']})"))
    else:
        ok = m['pass_rate'] >= claude['pass_rate']
        gates.append(_gate('golden_pass_rate_not_lower', 'pass' if ok else 'fail',
                           f"{path} {m['pass_rate']} vs claude {claude['pass_rate']}"))
    if m['forbidden_hits'] is None or m['ungrounded_numbers'] is None:
        gates.append(_gate('no_forbidden_or_ungrounded', 'pending', 'needs a golden evaluation'))
    else:
        ok = m['forbidden_hits'] == 0 and m['ungrounded_numbers'] == 0
        gates.append(_gate('no_forbidden_or_ungrounded', 'pass' if ok else 'fail',
                           f"forbidden {m['forbidden_hits']}, ungrounded {m['ungrounded_numbers']}"))
    if m['style_win_rate'] is None:
        gates.append(_gate('blind_style', 'pending', 'needs golden-blind + golden-unblind for this label '
                           '(candidate = this path, reference = the approved/Claude script)'))
    else:
        ok = m['style_win_rate'] >= STYLE_MIN_WIN_RATE
        gates.append(_gate('blind_style', 'pass' if ok else 'fail',
                           f"candidate win rate {m['style_win_rate']} over {m['style_pairs']} pairs (min {STYLE_MIN_WIN_RATE})"))
    if m['missing_locales'] is None:
        gates.append(_gate('locale_checks', 'pending', 'needs golden-locale-report for this label'))
    elif m['missing_locales']:
        gates.append(_gate('locale_checks', 'pending', f"no golden case yet for: {', '.join(m['missing_locales'])}"))
    else:
        bad = {k: v for k, v in (m['locale_checks'] or {}).items() if v['checks_ok'] != v['cases']}
        gates.append(_gate('locale_checks', 'fail' if bad else 'pass',
                           f"speech/voice checks not clean in: {', '.join(bad)}" if bad else 'speech/voice checks clean in pt-BR, en and es'))
    if m['judge_false_accepts'] is not None:
        gates.append(_gate('judge_false_accepts', 'pass' if m['judge_false_accepts'] == 0 else 'fail',
                           f"{m['judge_false_accepts']} bad scripts the judge let through; such a judge is not used"))
    if path == 'hybrid':
        if not episodes['hybrid_reviews']:
            gates.append(_gate('hybrid_review_effort', 'pending',
                               'needs real hybrid editions with hybrid-review recorded (rounds, turns changed)'))
        else:
            gates.append(_gate('hybrid_review_effort', 'pass',
                               f"{episodes['hybrid_reviews']} reviews, median {episodes['review_iterations_median']} rounds, "
                               f"median changed share {episodes['review_changed_share_median']}"))
    if not episodes['cost_baseline_ready']:
        gates.append(_gate('cost_baseline', 'pending',
                           f"cost baseline has {episodes['cost_editions']} editions; needs at least {COST_MIN_EDITIONS} "
                           'measured the same way (cost-mark/cost-import/cost-report)'))
    else:
        gates.append(_gate('cost_baseline', 'pass', f"{episodes['cost_editions']} editions, "
                           f"median ${episodes['cost_usd_median']} and {episodes['cost_wall_minutes_median']} wall minutes per edition"))
    return gates


def decision(labels: dict | None = None, results_dir: Path | None = None, episodes_root: Path | None = None,
             out: Path | None = None, write_report: bool = True):
    """ADR-002 data (#63): hybrid vs fully local vs stay on Claude, from metric files only.
    `labels` maps each path to its golden label, e.g. {'claude': 'claude-opus', 'local': 'poc-qwen3-8b'}.
    A path is eligible only when every gate passes; pending gates keep the status quo (Claude)."""
    labels = labels or {}
    metrics = {p: label_metrics(labels.get(p), results_dir) for p in PATHS}
    episodes = episode_metrics(episodes_root)
    paths = {}
    for path in ('hybrid', 'local'):
        gates = _path_gates(path, metrics[path], metrics['claude'], episodes)
        status = ('eligible' if all(g['status'] == 'pass' for g in gates)
                  else 'rejected' if any(g['status'] == 'fail' for g in gates) else 'pending')
        paths[path] = {'label': labels.get(path), 'status': status, 'gates': gates}
    eligible = [p for p, v in paths.items() if v['status'] == 'eligible']
    report = {'kind': 'llm-decision', 'adr': 'ADR-002', 'at': _now(), 'labels': {p: labels.get(p) for p in PATHS},
              'metrics': metrics, 'episodes': episodes, 'paths': paths,
              'recommendation': (f"{' and '.join(eligible)} passed every gate: eligible for the owner's adoption "
                                 'decision (nothing switches automatically)' if eligible else
                                 'stay on Claude for now: no local/hybrid path has passed every gate yet'),
              'pending': [f"{p}: {g['gate']} -- {g['detail']}" for p, v in paths.items()
                          for g in v['gates'] if g['status'] == 'pending']}
    if write_report:
        out = Path(out) if out else golden.root() / 'results' / 'decision-adr-002.md'
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_decision_markdown(report), encoding='utf-8')
        write(out.with_suffix('.json'), report)
        report['files'] = [str(out), str(out.with_suffix('.json'))]
    return report


def render_decision_markdown(report: dict) -> str:
    m, ep = report['metrics'], report['episodes']
    def cell(path, key, suffix=''):
        return _fmt(m[path].get(key), suffix)
    lines = ['# ADR-002: hybrid vs fully local vs stay on Claude (#63)', '',
             f"Status: {'proposed (eligible path found)' if 'eligible' in report['recommendation'] else 'proposed, pending measurement'}. "
             f"Generated {report['at']} by `newsreel llm-decision` from metric files only; "
             f"'{PENDING}' means nobody has measured it yet, not zero.", '',
             'Labels: ' + ', '.join(f"{p} = `{report['labels'].get(p) or PENDING}`" for p in PATHS) + '.', '',
             '| Measure | Claude only | Hybrid | Fully local |', '|---|---|---|---|',
             f"| Golden cases / passed | {cell('claude', 'cases')} / {cell('claude', 'passed')} | {cell('hybrid', 'cases')} / {cell('hybrid', 'passed')} | {cell('local', 'cases')} / {cell('local', 'passed')} |",
             f"| Golden pass rate (fact, date, sources) | {cell('claude', 'pass_rate')} | {cell('hybrid', 'pass_rate')} | {cell('local', 'pass_rate')} |",
             f"| Fact recall (median) | {cell('claude', 'fact_recall_mean')} | {cell('hybrid', 'fact_recall_mean')} | {cell('local', 'fact_recall_mean')} |",
             f"| Forbidden / ungrounded hits | {cell('claude', 'forbidden_hits')} / {cell('claude', 'ungrounded_numbers')} | {cell('hybrid', 'forbidden_hits')} / {cell('hybrid', 'ungrounded_numbers')} | {cell('local', 'forbidden_hits')} / {cell('local', 'ungrounded_numbers')} |",
             f"| Speech+voice checks passed (cases) | {cell('claude', 'checks_passed')} | {cell('hybrid', 'checks_passed')} | {cell('local', 'checks_passed')} |",
             f"| Blind style win rate (pairs) | {cell('claude', 'style_win_rate')} ({cell('claude', 'style_pairs')}) | {cell('hybrid', 'style_win_rate')} ({cell('hybrid', 'style_pairs')}) | {cell('local', 'style_win_rate')} ({cell('local', 'style_pairs')}) |",
             f"| Draft wall time, median s/case | {cell('claude', 'seconds_median')} | {cell('hybrid', 'seconds_median')} | {cell('local', 'seconds_median')} |",
             f"| Draft $ per case | {cell('claude', 'usd_per_case')} | {cell('hybrid', 'usd_per_case')} | {cell('local', 'usd_per_case')} |",
             f"| VRAM max (bytes, local runs) | {cell('claude', 'vram_max_bytes')} | {cell('hybrid', 'vram_max_bytes')} | {cell('local', 'vram_max_bytes')} |",
             f"| Judge agreement / false accepts | {cell('claude', 'judge_agreement')} / {cell('claude', 'judge_false_accepts')} | {cell('hybrid', 'judge_agreement')} / {cell('hybrid', 'judge_false_accepts')} | {cell('local', 'judge_agreement')} / {cell('local', 'judge_false_accepts')} |",
             f"| Cost baseline (#20): editions, median $/edition, median wall min | {ep['cost_editions']}, {_fmt(ep['cost_usd_median'])}, {_fmt(ep['cost_wall_minutes_median'])} (all paths combined until editions record their mode) | | |",
             f"| Hybrid review (#59): reviews, median rounds, median turns changed | - | {ep['hybrid_reviews']}, {_fmt(ep['review_iterations_median'])}, {_fmt(ep['review_changed_share_median'])} | - |",
             '', '## Gates', '',
             'A local or hybrid path replaces Claude only if every gate passes: golden pass rate not lower '
             'than Claude, no forbidden or ungrounded hits, blind style loses in at most 40% of pairs, '
             'speech/voice checks clean in every delivery locale, a judge (if used) with no false accepts, '
             'hybrid review effort recorded, and a cost baseline of at least '
             f"{COST_MIN_EDITIONS} editions. Pending keeps the status quo; failing rejects the path as measured.", '']
    for path, v in report['paths'].items():
        lines.append(f"### {path}: {v['status']}")
        lines += [f"- [{g['status']}] {g['gate']}: {g['detail']}" for g in v['gates']] + ['']
    lines += ['## Recommendation', '', report['recommendation'] + '.', '']
    if report['pending']:
        lines += ['## Pending measurement (owner, on the target machine)', '']
        lines += [f'- {p}' for p in report['pending']]
        lines += ['', 'How to fill them: `llm-poc` (candidates, #57), `golden-locale-report` (#58), '
                  '`golden-blind` + `golden-unblind` (style), hybrid editions + `hybrid-review` (#59), '
                  '`cost-mark`/`cost-import`/`cost-report` (#20). Then re-run `llm-decision` with the labels.', '']
    src = sorted({s for v in m.values() for s in v['sources']})
    lines += ['## Provenance', '', 'Metric files read: ' + (', '.join(f'`{s}`' for s in src) if src else 'none yet') + '.', '']
    return '\n'.join(lines)
