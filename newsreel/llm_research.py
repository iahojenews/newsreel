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
