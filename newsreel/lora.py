"""LoRA fine-tune preparation on house style (#65) -- preparation only, never training.

A LoRA comes only after the local/hybrid baseline exists and is measured (#57, #58, #63): this module
builds and curates the dataset from approved episodes, writes the training configuration and runbook,
and compares before/after on the golden harness. It does not train, download a model, or need a GPU
or credentials; running the training is the owner's later decision, on their machine, with a trainer
they choose. Until then every artifact says so (`status: not_trained`).

Rules that hold here:
- only approved episodes train: QA fact/editorial review passed, speech and voice checks clean;
- golden-set episodes are held out and never train (they are the ruler, #21);
- exact-duplicate scripts and secret-looking text are dropped, with the reason recorded;
- the example input is the real draft prompt (dossier in), the target is the approved
  `script_turns` JSON (the bounded step a local model would take over);
- at least MIN_APPROVED approved scripts before training is even proposed.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from . import checks, golden, hybrid
from .util import data_dir, episodes_dir, norm_words, read, write

MIN_APPROVED = 100
VAL_SHARE = 0.10
DEFAULTS = {'rank': 16, 'alpha': 32, 'dropout': 0.05, 'learning_rate': 0.0001, 'epochs': 2,
            'batch_size': 1, 'gradient_accumulation': 8, 'context_tokens': 8192, 'seed': 42,
            'target_modules': ['q_proj', 'k_proj', 'v_proj', 'o_proj']}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def approval_reasons(ep: dict) -> list[str]:
    """Why an episode may not train the adapter; empty means approved."""
    reasons = []
    turns = ep.get('script_turns') or []
    if not turns:
        return ['no script_turns']
    qa = ep.get('qa') or {}
    for key in ('fact_check', 'editorial_review'):
        if (qa.get(key) or {}).get('status') != 'pass':
            reasons.append(f'qa.{key} is not pass')
    if not ep.get('sources') or not ep.get('stories'):
        reasons.append('missing sources or stories (the draft input would be incomplete)')
    try:
        if not checks.natural_speech(ep)['ok']:
            reasons.append('natural-speech check fails')
        if not checks.voice_text(ep)['ok']:
            reasons.append('voice-text check fails')
    except (KeyError, TypeError) as e:
        reasons.append(f'checks could not run: {e}')
    from .vault import PATTERNS
    text = '\n'.join(t.get('text', '') + '\n' + (t.get('voice_text') or '') for t in turns)
    for kind, pat in PATTERNS.items():
        if pat.search(text):
            reasons.append(f'secret-looking text in script ({kind}); never train on it')
    return reasons


def _golden_holdout(golden_root: Path | None = None) -> set[str]:
    """Episode folders the golden set was built from: held out, never trained on."""
    root = Path(golden_root) if golden_root else golden.root()
    out = set()
    for f in sorted(root.glob('*/reference.json')) if root.exists() else []:
        ref = read(f)
        src = ref.get('from')
        if src:
            out.add(Path(src).parent.name)
            out.add(str(Path(src).resolve().parent))
    return out


def _example(ep: dict, folder: Path) -> dict:
    legal = str(ep.get('legal_notice', '')).strip()
    turns = [{k: t.get(k) for k in ('id', 'story_ids', 'source_ids', 'text', 'voice_text', 'emotion')}
             for t in ep['script_turns'] if str(t.get('text', '')).strip() != legal]
    prompt = hybrid._fill(hybrid.prompt('draft'), ep, history='')  # the dataset must not change with what was learned
    target = json.dumps({'script_turns': turns}, ensure_ascii=False)
    return {'id': folder.name, 'language': ep.get('language'),
            'messages': [{'role': 'user', 'content': prompt}, {'role': 'assistant', 'content': target}],
            'meta': {'episode': folder.name, 'coverage_date': ep.get('coverage_date'), 'turns': len(turns),
                     'sources': len(ep.get('sources') or []),
                     'sources_with_excerpt': sum(bool(s.get('excerpt')) for s in ep.get('sources') or []),
                     'sha256': _sha(prompt + '\n' + target)}}


def curate(episodes_root: Path | None = None, golden_root: Path | None = None):
    """Approved, deduplicated examples plus every rejection with its reason."""
    root = Path(episodes_root) if episodes_root else episodes_dir()
    holdout = _golden_holdout(golden_root)
    examples, rejected, seen = [], [], {}
    for f in sorted(root.glob('*/episode.json')) if root.exists() else []:
        ep = read(f)
        if f.parent.name in holdout or str(f.parent.resolve()) in holdout:
            rejected.append({'episode': f.parent.name, 'reasons': ['golden-set holdout: never trains']})
            continue
        reasons = approval_reasons(ep)
        if reasons:
            rejected.append({'episode': f.parent.name, 'reasons': reasons})
            continue
        ex = _example(ep, f.parent)
        key = _sha(' '.join(norm_words(' '.join(t['text'] for t in ep['script_turns']))))
        if key in seen:
            rejected.append({'episode': f.parent.name, 'reasons': [f'duplicate script of {seen[key]}']})
            continue
        seen[key] = f.parent.name
        examples.append(ex)
    return examples, rejected


def _split(examples):
    """Deterministic train/val split by episode id hash: same dataset, same split, any machine."""
    train, val = [], []
    for ex in examples:
        bucket = int(_sha(ex['id'])[:8], 16) / 0xFFFFFFFF
        (val if bucket < VAL_SHARE else train).append(ex)
    if examples and not val:  # a tiny prep dataset still needs a validation slice to inspect
        val.append(train.pop())
    return train, val


def export_dataset(out_dir: Path | None = None, episodes_root: Path | None = None,
                   golden_root: Path | None = None, min_approved: int = MIN_APPROVED):
    """Write train.jsonl / val.jsonl / dataset-card.{json,md} under data/lora/ (channel data).
    `ready` is False below `min_approved`: the export is for inspection, training is not proposed."""
    out = Path(out_dir) if out_dir else data_dir() / 'lora'
    examples, rejected = curate(episodes_root, golden_root)
    train, val = _split(examples)
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, rows in (('train', train), ('val', val)):
        body = ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows)
        (out / f'{name}.jsonl').write_text(body, encoding='utf-8')
        files[name] = {'file': str(out / f'{name}.jsonl'), 'examples': len(rows), 'sha256': _sha(body)}
    card = {'kind': 'lora-dataset', 'status': 'not_trained', 'at': _now(),
            'approved': len(examples), 'min_approved': min_approved, 'ready': len(examples) >= min_approved,
            'languages': sorted({e['language'] for e in examples if e['language']}),
            'files': files, 'rejected': rejected,
            'holdout': 'golden-set episodes are excluded and stay the evaluation ruler',
            'note': 'Preparation only (#65). Training waits for the measured baseline (#63) and the '
                    "owner's decision; nothing here downloads a model or trains."}
    write(out / 'dataset-card.json', card)
    (out / 'dataset-card.md').write_text(render_dataset_card(card), encoding='utf-8')
    card['files']['card'] = str(out / 'dataset-card.md')
    return card


def render_dataset_card(card: dict) -> str:
    lines = ['# LoRA dataset card (#65, preparation only)', '',
             f"Status: **not trained**. Approved examples: {card['approved']} "
             f"(minimum before training is proposed: {card['min_approved']}; ready: {card['ready']}).",
             f"Languages: {', '.join(card['languages']) or 'none yet'}. {card['holdout']}.", '',
             '| Split | Examples | SHA-256 |', '|---|---|---|']
    for name in ('train', 'val'):
        f = card['files'][name]
        lines.append(f"| {name} | {f['examples']} | `{f['sha256'][:16]}...` |")
    if card['rejected']:
        lines += ['', '## Rejected episodes', '']
        lines += [f"- `{r['episode']}`: {'; '.join(r['reasons'])}" for r in card['rejected']]
    lines += ['', card['note'], '']
    return '\n'.join(lines)


def training_config(base_model: str, dataset_dir: Path | None = None, out_dir: Path | None = None,
                    **overrides):
    """The adapter training configuration + runbook. Writes files; trains nothing.
    Unknown hyperparameters are refused instead of silently ignored."""
    unknown = set(overrides) - set(DEFAULTS)
    if unknown:
        raise SystemExit(f'Unknown LoRA option(s): {", ".join(sorted(unknown))}. Known: {", ".join(DEFAULTS)}')
    from . import llm_research
    plan = llm_research.candidate_plan([base_model])['candidates'][0]
    ds = Path(dataset_dir) if dataset_dir else data_dir() / 'lora'
    card_file = ds / 'dataset-card.json'
    card = read(card_file) if card_file.exists() else None
    cfg = {'kind': 'lora-training-config', 'status': 'not_trained', 'at': _now(),
           'base_model': base_model, 'base_model_digest': None,
           'base_model_fit': plan, 'method': 'lora', **{**DEFAULTS, **overrides},
           'dataset': {'dir': str(ds), 'card': str(card_file) if card else None,
                       'approved': (card or {}).get('approved'), 'ready': bool((card or {}).get('ready')),
                       'train_sha256': ((card or {}).get('files') or {}).get('train', {}).get('sha256'),
                       'val_sha256': ((card or {}).get('files') or {}).get('val', {}).get('sha256')},
           'adapter_out': str(ds / 'adapter'),
           'evaluation': {'before_label': 'poc-<base-model> (llm-poc, #57)',
                          'after_label': 'lora-<base-model> (golden-draft with the adapter served locally)',
                          'compare': 'newsreel lora-compare <before-label> <after-label>',
                          'also': ['golden-locale-report (#58)', 'golden-blind (style)', 'llm-decision (#63)']},
           'prerequisites': [
               'baseline measured and ADR-002 generated (llm-decision, #63): no LoRA before the baseline',
               f'at least {MIN_APPROVED} approved scripts in the dataset card (ready: true)',
               'golden set held out of training and complete in every delivery locale',
               'base model digest pinned (llm.local.digest, #61) and recorded here before training',
               "owner's explicit decision to train, on their machine, sequentially with the voice step "
               '(6 GB VRAM does not hold LLM + VoxCPM2 together; training may need CPU offload or a bigger GPU)'],
           'note': 'Preparation only (#65): this file trains nothing and downloads nothing.'}
    out = Path(out_dir) if out_dir else ds
    out.mkdir(parents=True, exist_ok=True)
    write(out / 'lora-config.json', cfg)
    (out / 'TRAINING.md').write_text(render_training_runbook(cfg), encoding='utf-8')
    cfg['files'] = [str(out / 'lora-config.json'), str(out / 'TRAINING.md')]
    return cfg


def render_training_runbook(cfg: dict) -> str:
    lines = ['# LoRA training runbook (#65) -- not trained yet', '',
             f"Base model: `{cfg['base_model']}` (fit on the 6 GB VRAM reference target: "
             f"{cfg['base_model_fit']['fit']} -- {cfg['base_model_fit']['note']}). "
             'Inference fit is not training fit: training needs more memory, so plan CPU offload, '
             'a smaller context, or a bigger GPU, and never train while the voice model is loaded.', '',
             '## Prerequisites (all of them, in order)', '']
    lines += [f'- [ ] {p}' for p in cfg['prerequisites']]
    lines += ['', '## When the owner decides to train', '',
              '1. Pin the base model digest in `lora-config.json` and `llm.local.digest`.',
              '2. Pick a trainer that supports the base model; record its name and version in the config. '
              'newsreel ships no trainer and no paid dependency.',
              '3. Train on `train.jsonl`, watch `val.jsonl`; keep the seed and hyperparameters from the config, '
              'or record every change.',
              '4. Serve the adapter locally (for example an Ollama model built from base + adapter) and '
              'measure it exactly like any candidate: `golden-draft`, `golden-eval`, '
              '`golden-locale-report`, `golden-blind`.',
              f"5. `{cfg['evaluation']['compare']}` and regenerate `llm-decision`. The adapter is adopted "
              'only through the same gates as any local path (#63, #64); a style win with a fact or '
              'locale regression is a rejection.', '',
              cfg['note'], '']
    return '\n'.join(lines)


def compare(before_label: str, after_label: str, results_dir: Path | None = None,
            out_dir: Path | None = None, write_report: bool = True):
    """Before/after on the golden harness (#65): the adapter must not trade facts or locale
    checks for style. Unmeasured sides stay pending; nothing is estimated."""
    from . import llm_research
    before = llm_research.label_metrics(before_label, results_dir)
    after = llm_research.label_metrics(after_label, results_dir)
    keys = ('pass_rate', 'fact_recall_mean', 'forbidden_hits', 'ungrounded_numbers', 'checks_passed',
            'style_win_rate', 'seconds_median', 'usd_per_case')
    deltas = {k: (round(after[k] - before[k], 4) if before[k] is not None and after[k] is not None else None)
              for k in keys}
    gates = []
    def gate(name, status, detail):
        gates.append({'gate': name, 'status': status, 'detail': detail})
    if before['pass_rate'] is None or after['pass_rate'] is None:
        gate('golden_pass_rate_not_lower', 'pending', 'needs golden-eval for both labels')
    else:
        gate('golden_pass_rate_not_lower', 'pass' if after['pass_rate'] >= before['pass_rate'] else 'fail',
             f"before {before['pass_rate']} -> after {after['pass_rate']}")
    if after['forbidden_hits'] is None or after['ungrounded_numbers'] is None:
        gate('no_forbidden_or_ungrounded', 'pending', 'needs golden-eval for the after label')
    else:
        ok = after['forbidden_hits'] == 0 and after['ungrounded_numbers'] == 0
        gate('no_forbidden_or_ungrounded', 'pass' if ok else 'fail',
             f"forbidden {after['forbidden_hits']}, ungrounded {after['ungrounded_numbers']}")
    if after['missing_locales'] is None:
        gate('locale_checks', 'pending', 'needs golden-locale-report for the after label')
    elif after['missing_locales']:
        gate('locale_checks', 'pending', f"no golden case yet for: {', '.join(after['missing_locales'])}")
    else:
        bad = {k: v for k, v in (after['locale_checks'] or {}).items() if v['checks_ok'] != v['cases']}
        gate('locale_checks', 'fail' if bad else 'pass',
             f"speech/voice checks not clean in: {', '.join(bad)}" if bad else 'clean in pt-BR, en and es')
    if after['style_win_rate'] is None:
        gate('blind_style', 'pending', 'needs golden-blind + golden-unblind for the after label')
    else:
        ok = after['style_win_rate'] >= llm_research.STYLE_MIN_WIN_RATE
        gate('blind_style', 'pass' if ok else 'fail',
             f"after win rate {after['style_win_rate']} (min {llm_research.STYLE_MIN_WIN_RATE})")
    status = ('eligible' if all(g['status'] == 'pass' for g in gates)
              else 'rejected' if any(g['status'] == 'fail' for g in gates) else 'pending')
    report = {'kind': 'lora-compare', 'status': status, 'at': _now(),
              'before': before, 'after': after, 'deltas': deltas, 'gates': gates,
              'note': 'Eligible means the adapter may enter the ADR-002 decision (#63); it is not adopted '
                      'by this comparison, and the guardrails (#64) hold either way.'}
    if write_report:
        out = Path(out_dir) if out_dir else data_dir() / 'lora'
        out.mkdir(parents=True, exist_ok=True)
        write(out / 'lora-compare.json', report)
        (out / 'lora-compare.md').write_text(render_compare_markdown(report), encoding='utf-8')
        report['files'] = [str(out / 'lora-compare.json'), str(out / 'lora-compare.md')]
    return report


def render_compare_markdown(report: dict) -> str:
    b, a, d = report['before'], report['after'], report['deltas']
    def fmt(v):
        return 'pending measurement' if v is None else str(v)
    lines = ['# LoRA before/after on the golden harness (#65)', '',
             f"Before: `{b['label']}`. After: `{a['label']}`. Status: **{report['status']}**.", '',
             '| Measure | Before | After | Delta |', '|---|---|---|---|']
    for k in d:
        lines.append(f'| {k} | {fmt(b[k])} | {fmt(a[k])} | {fmt(d[k])} |')
    lines += ['', '## Gates', '']
    lines += [f"- [{g['status']}] {g['gate']}: {g['detail']}" for g in report['gates']]
    lines += ['', report['note'], '']
    return '\n'.join(lines)
