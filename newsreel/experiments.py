"""Experiment registry: preregistered experiments, the variant each edition used and the log.

An experiment lives in `<paths.experiments>/<id>/prereg.yaml` (default `experiments/`, channel data,
outside Git). It is written before the first edition that uses it and frozen when it starts running:
`experiment-start` stores the file's hash and any later edit is reported. Each unit that takes part is
stamped in its manifest (`experiment: {id, variant, window, metric}`), so every edition says which
variant went out and in which window it will be read. `experiment-log` writes the log of everything
tested, adopted and discarded (references/metrics.md §Experiments).
"""
from __future__ import annotations

import hashlib
import re
from datetime import date
from pathlib import Path

from .util import PKG, ROOT, cfg, episodes_dir, project_path, read, write
from .windows import WINDOWS

STATUSES = ('draft', 'running', 'concluded', 'abandoned')
VARIABLES = ('title', 'thumbnail', 'opening', 'time', 'topic', 'length', 'voice', 'format', 'other')
REQUIRED = ('id', 'title', 'created', 'status', 'hypothesis', 'variable', 'variants', 'unit', 'platform', 'metric', 'window',
            'min_samples', 'assignment', 'decision_rule', 'stop_rule')
ID_RE = re.compile(r'^[a-z0-9][a-z0-9-]{2,60}$')


# ---------------- the YAML subset ----------------
def _scalar(v: str):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
        return v[1:-1]
    if v == '':
        return None
    if re.fullmatch(r'-?\d+', v):
        return int(v)
    if re.fullmatch(r'-?\d+\.\d+', v):
        return float(v)
    if v in ('true', 'false'):
        return v == 'true'
    return v


def _strip_comment(line: str):
    out, quote = [], None
    for i, ch in enumerate(line):
        if ch in '"\'' and quote in (None, ch):
            quote = None if quote else ch
        if ch == '#' and quote is None and (i == 0 or line[i - 1] in ' \t'):
            break
        out.append(ch)
    return ''.join(out).rstrip()


def parse_yaml(text: str):
    """key: value, `- item` / `- key: value` lists and one level of nested mapping. Anything else is an error."""
    data, key = {}, None
    for n, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw)
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(' '))
        s = line.strip()
        if indent == 0:
            m = re.fullmatch(r'([A-Za-z_][\w-]*):(?:\s+(.*))?', s)
            if not m:
                raise ValueError(f'line {n}: expected "key: value"')
            key = m[1]; data[key] = _scalar(m[2] or '')
            continue
        if key is None:
            raise ValueError(f'line {n}: indented line without a parent key')
        if s.startswith('- '):
            item = s[2:].strip()
            m = re.fullmatch(r'([A-Za-z_][\w-]*):\s+(.*)', item)
            if data[key] is None:
                data[key] = []
            if not isinstance(data[key], list):
                raise ValueError(f'line {n}: "{key}" mixes a list with other values')
            data[key].append({m[1]: _scalar(m[2])} if m else _scalar(item))
            continue
        m = re.fullmatch(r'([A-Za-z_][\w-]*):(?:\s+(.*))?', s)
        if not m:
            raise ValueError(f'line {n}: expected "key: value" or "- item"')
        if data[key] is None:
            data[key] = {}
        if not isinstance(data[key], dict):
            raise ValueError(f'line {n}: "{key}" mixes a mapping with other values')
        data[key][m[1]] = _scalar(m[2] or '')
    return data


# ---------------- registry ----------------
def registry():
    return project_path(cfg('paths.experiments', 'experiments'))


def template_text():
    for p in (ROOT / '.claude/skills/newsreel/templates/prereg.yaml', PKG / 'templates/skills/newsreel/templates/prereg.yaml'):
        if p.exists():
            return p.read_text(encoding='utf-8')
    raise SystemExit('prereg.yaml template not found.')


def folder(eid):
    return registry() / eid


def load(eid):
    f = folder(eid) / 'prereg.yaml'
    if not f.exists():
        raise SystemExit(f'No experiment {eid!r} in {registry()}.')
    return parse_yaml(f.read_text(encoding='utf-8')), f


def variant_ids(e):
    out = []
    for v in e.get('variants') or []:
        out.append(next(iter(v)) if isinstance(v, dict) else str(v))
    return out


def new(eid: str, today: str | None = None):
    if not ID_RE.match(eid):
        raise SystemExit('Experiment id: lowercase letters, digits and dashes, 3–61 characters (e.g. title-question-vs-number).')
    f = folder(eid) / 'prereg.yaml'
    if f.exists():
        return {'action': 'exists', 'file': str(f)}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(template_text().replace('EXP_ID', eid).replace('CREATED', today or date.today().isoformat()), encoding='utf-8')
    return {'action': 'created', 'file': str(f), 'next': 'Fill every field, then newsreel experiment-check and experiment-start.'}


def sha(path: Path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def problems(e: dict, f: Path | None = None):
    out = [f'missing {k}' for k in REQUIRED if e.get(k) in (None, '', [])]
    if e.get('id') and f is not None and e['id'] != f.parent.name: out.append(f'id {e["id"]!r} differs from the folder {f.parent.name!r}')
    if e.get('status') not in STATUSES: out.append(f'status must be one of {STATUSES}')
    if e.get('variable') not in VARIABLES: out.append(f'variable must be one of {VARIABLES} (one variable per experiment)')
    vs = variant_ids(e)
    if len(vs) < 2 or len(set(vs)) != len(vs): out.append('at least 2 variants with different ids')
    if e.get('window') not in WINDOWS: out.append(f'window must be one of {sorted(WINDOWS)}')
    elif e.get('platform') and WINDOWS[e['window']]['platform'] != e['platform']: out.append('window belongs to another platform')
    elif e.get('unit') and WINDOWS[e['window']]['format'] != e['unit']: out.append('window belongs to another format')
    if not isinstance(e.get('min_samples'), int) or e.get('min_samples', 0) < 3: out.append('min_samples must be an integer of at least 3')
    tmpl = parse_yaml(template_text())
    for k in ('hypothesis', 'title', 'decision_rule', 'stop_rule'):
        if e.get(k) and e.get(k) == tmpl.get(k): out.append(f'{k} still has the template text')
    if e.get('status') == 'concluded' and not (e.get('result') and e.get('decision')): out.append('a concluded experiment needs result and decision')
    lock = f.parent / 'lock.json' if f else None
    if e.get('status') in ('running', 'concluded'):
        if not lock or not lock.exists(): out.append('running without being frozen: run newsreel experiment-start')
        elif read(lock)['sha256'] != sha(f) and e.get('status') == 'running': out.append('prereg.yaml changed after the start (preregistration must stay frozen)')
    return out


def check(eid: str | None = None):
    ids = [eid] if eid else sorted(p.name for p in registry().glob('*') if (p / 'prereg.yaml').exists())
    rows = []
    for i in ids:
        try:
            e, f = load(i); pr = problems(e, f)
        except ValueError as exc:
            e, pr = {}, [str(exc)]
        rows.append({'id': i, 'status': e.get('status'), 'ok': not pr, 'problems': pr})
    return {'ok': all(r['ok'] for r in rows), 'experiments': rows}


def start(eid: str, today: str | None = None):
    e, f = load(eid)
    if e.get('status') != 'draft':
        raise SystemExit(f'{eid} is {e.get("status")}; only a draft starts.')
    text = f.read_text(encoding='utf-8')
    text = re.sub(r'^status:.*$', 'status: running', text, count=1, flags=re.M)
    f.write_text(text, encoding='utf-8')
    pr = problems(parse_yaml(text), None)
    pr = [p for p in pr if 'experiment-start' not in p and 'frozen' not in p]
    if pr:
        f.write_text(text.replace('status: running', 'status: draft', 1), encoding='utf-8')
        return {'ok': False, 'problems': pr}
    write(f.parent / 'lock.json', {'sha256': sha(f), 'started': today or date.today().isoformat()})
    return {'ok': True, 'id': eid, 'status': 'running', 'frozen_sha256': sha(f)}


def finish(eid: str, status: str, result: str, decision: str):
    if status not in ('concluded', 'abandoned'):
        raise SystemExit('status: concluded or abandoned')
    e, f = load(eid)
    if e.get('status') != 'running':
        raise SystemExit(f'{eid} is {e.get("status")}; only a running experiment ends.')
    text = f.read_text(encoding='utf-8')
    text = re.sub(r'^status:.*$', f'status: {status}', text, count=1, flags=re.M)
    one = lambda s: ' '.join(str(s).split())
    text = re.sub(r'^result:.*$', f'result: {one(result)}', text, count=1, flags=re.M)
    text = re.sub(r'^decision:.*$', f'decision: {one(decision)}', text, count=1, flags=re.M)
    f.write_text(text, encoding='utf-8')
    lock = read(f.parent / 'lock.json'); lock['ended'] = date.today().isoformat(); write(f.parent / 'lock.json', lock)
    return {'id': eid, 'status': status}


def assign(unit: Path, eid: str, variant: str, extra: dict | None = None):
    """Stamps the unit's manifest with the experiment, variant, window and metric.

    `extra` records what analysis groups by later (archetype, topic, hook,
    batch day; #86) without changing the preregistered fields.
    """
    e, _ = load(eid)
    if e.get('status') != 'running':
        raise SystemExit(f'{eid} is {e.get("status")}: only a running experiment takes editions (newsreel experiment-start).')
    if variant not in variant_ids(e):
        raise SystemExit(f'variant must be one of {variant_ids(e)}')
    unit = Path(unit).resolve(); d = read(unit)
    fmt = 'short' if d.get('format') == 'short' else 'episode'
    if fmt != e['unit']:
        raise SystemExit(f'{eid} is about {e["unit"]}s; this unit is a {fmt}.')
    stamp = {'id': eid, 'variant': variant, 'window': e['window'], 'metric': e['metric']}
    for k, v in (extra or {}).items():
        if k not in stamp and v not in (None, ''):
            stamp[k] = v
    d['experiment'] = stamp
    write(unit, d)
    return {'unit': str(unit), **d['experiment']}


def stamp_problems(d: dict):
    """For validate: a unit that says it is in an experiment must match a running experiment."""
    x = d.get('experiment')
    if not x:
        return []
    try:
        e, _ = load(x.get('id', ''))
    except SystemExit as exc:
        return [str(exc)]
    out = []
    if e.get('status') != 'running': out.append(f'experiment {x["id"]} is {e.get("status")}, not running')
    if x.get('variant') not in variant_ids(e): out.append(f'variant {x.get("variant")!r} is not in {x["id"]}')
    if x.get('window') != e.get('window') or x.get('metric') != e.get('metric'): out.append(f'stamp of {x["id"]} differs from its preregistration (window/metric)')
    return out


def editions(eid: str):
    rows = []
    for m in sorted(episodes_dir().glob('*/episode.json')):
        for unit in [m, *sorted(m.parent.glob('shorts/*/short.json'))]:
            x = read(unit).get('experiment') or {}
            if x.get('id') == eid:
                rows.append({'edition': m.parent.name, 'unit': unit.parent.name if unit.name == 'short.json' else 'episode', 'variant': x.get('variant')})
    return rows


def log(out: Path | None = None):
    """The experiment log: every experiment, its variants per edition, result and decision. Never deletes an entry."""
    lines = ['# Experiment log', '', 'What was tested, what was adopted and what was discarded, and why. Generated by `newsreel experiment-log` from the preregistrations; it never closes.', '']
    rows = []
    for p in sorted(registry().glob('*/prereg.yaml')):
        try:
            e = parse_yaml(p.read_text(encoding='utf-8'))
        except ValueError:
            continue
        eds = editions(p.parent.name)
        count = {v: sum(1 for r in eds if r['variant'] == v) for v in variant_ids(e)}
        rows.append((e.get('created') or '', p.parent.name, e, count))
    for created, eid, e, count in sorted(rows, reverse=True):
        lines += [f'## {eid} — {e.get("title", "")}', '',
                  f'- **Status:** {e.get("status")} · created {created}' + (f' · window `{e.get("window")}` · metric `{e.get("metric")}`'),
                  f'- **Hypothesis:** {e.get("hypothesis")}',
                  f'- **Variable:** {e.get("variable")} · variants: ' + ', '.join(f'{v} ({n} editions)' for v, n in count.items()),
                  f'- **Decision rule:** {e.get("decision_rule")}',
                  f'- **Result:** {e.get("result") or "—"}',
                  f'- **Decision:** {e.get("decision") or "—"}', '']
    if not rows:
        lines += ['No experiments yet.', '']
    out = out or registry() / 'LOG.md'
    out.parent.mkdir(parents=True, exist_ok=True); out.write_text('\n'.join(lines), encoding='utf-8')
    return {'file': str(out), 'experiments': len(rows)}
