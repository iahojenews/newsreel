"""The local-first promise, measured (#98, Phase 6): can the default path run with no paid AI licence?

newsreel says "no paid API is required". This module audits that claim step by step against the
channel's actual configuration instead of repeating it: research, script draft, review, judge,
voice, captions, render, thumbnails, publishing, scheduling, metrics and cost. Each step is
`free` (runs on this machine or a free official API), `paid` (the configured path needs a paid
licence or per-use credit), or `pending` (no local path exists yet, whatever the config says).

`newsreel local-first-check` prints the audit and, for the gaps that the existing local provider
can already close, the exact config patch that closes them. It changes nothing: switching the
writer to a local model is the owner's decision, taken after the golden set says the model is good
enough (docs/local-llm.md). What cannot be closed yet is listed as pending, in the open.
See docs/local-first.md.
"""
from __future__ import annotations

from .util import cfg

FREE, PAID, PENDING = 'free', 'paid', 'pending'


def _step(name, status, path, evidence, action=''):
    return {'step': name, 'status': status, 'path': path, 'evidence': evidence, 'action': action}


def audit(config=None):
    """Audit one configuration (default: the channel's merged config). Pure: reads, never writes."""
    get = (lambda p, d=None: _dig(config, p, d)) if config is not None else cfg
    provider = get('llm.provider', 'claude-code')
    mode = get('llm.mode', 'claude')
    local_model = get('llm.local.model')
    judge_provider = get('llm.judge.provider')
    platforms = get('platforms') or {}
    scheduler = (get('distribution.scheduler') or {})
    steps = []

    steps.append(_step(
        'research', PENDING,
        'the agent following the skill (Claude Code) reads the sources and writes the dossier',
        'docs/local-llm.md §Agent harness: bounded LLM steps are local-capable, browsing research is not',
        'pending: a local agent harness that can browse sources itself; until then research needs '
        'the agent licence or the owner doing it by hand'))

    if mode == 'local' or provider == 'openai-compatible':
        steps.append(_step('script draft', FREE if local_model or get('llm.model') else PENDING,
                           f'local model ({local_model or get("llm.model") or "none configured"}) via llm.chat',
                           'newsreel/llm.py openai-compatible provider (Ollama/llama.cpp/LM Studio)',
                           '' if local_model or get('llm.model') else
                           'pick and pull a local model (setup wizard / newsreel hardware), set llm.local.model'))
    elif mode == 'hybrid':
        steps.append(_step('script draft', FREE, f'local draft ({local_model or "no model set"})',
                           'llm.mode=hybrid drafts locally (#59)'))
    else:
        steps.append(_step('script draft', PAID, f'{provider} writes the script',
                           f'llm.provider={provider}, llm.mode={mode} (the shipped default)',
                           'closable now: llm.mode=local with llm.local.model set (see suggested_patch)'))

    if mode == 'hybrid':
        steps.append(_step('script review', PAID, 'Claude reviews the local draft into script_turns',
                           'llm.mode=hybrid is defined as local draft + Claude review (#59)',
                           'closable now: llm.mode=local -- the owner reviews, the deterministic checks '
                           'and the local judge gate the result'))
    elif mode == 'local':
        steps.append(_step('script review', FREE, 'the owner reviews; checks + local judge gate',
                           'llm.mode=local (#98): no hosted reviewer in the loop'))
    else:
        steps.append(_step('script review', PAID, 'the same hosted agent reviews its own draft',
                           f'llm.mode={mode}',
                           'closable now: llm.mode=local (owner + checks + local judge)'))

    steps.append(_step('judge', FREE if judge_provider in (None, 'openai-compatible') else PAID,
                       'local model by default' if judge_provider in (None, 'openai-compatible')
                       else f'hosted judge ({judge_provider})',
                       'llm.judge.provider unset means the local model (#60)'))

    steps.append(_step('voice', FREE, 'VoxCPM2 on this machine', 'voice.engine=voxcpm, models/voxcpm'))
    steps.append(_step('captions and voice check', FREE, 'Whisper on this machine', 'newsreel/audio.py'))
    steps.append(_step('scenes and render', FREE, 'HyperFrames + GSAP + FFmpeg on this machine',
                       'engine/, newsreel/scenes.py'))
    steps.append(_step('thumbnails and covers', FREE, 'drawn and captured locally', 'newsreel/art.py'))

    browser = [p for p, c in platforms.items() if isinstance(c, dict) and c.get('enabled')
               and c.get('publish_via') == 'browser']
    paid_platforms = [p for p in ('x',) if (platforms.get(p) or {}).get('enabled')]
    if scheduler.get('enabled'):
        steps.append(_step('publishing', PAID, f'third-party scheduler ({scheduler.get("provider")})',
                           'distribution.scheduler.enabled (#72): a per-channel subscription',
                           'the own-API publishers are free; the scheduler is a fallback, not the default'))
    elif paid_platforms:
        steps.append(_step('publishing', PAID, 'official APIs, but X bills per use',
                           'platforms.x.enabled: pay-per-use API credit (docs/distribution.md)',
                           'disable X, or accept its per-post cost as a distribution expense'))
    elif browser:
        steps.append(_step('publishing', PAID, f'browser publishing for {", ".join(sorted(browser))}',
                           'publish_via=browser runs through the agent in the browser',
                           'closable now: publish_via=api on the official APIs (free within quota), '
                           'or publish by hand'))
    else:
        steps.append(_step('publishing', FREE, 'official platform APIs (free within quota) or by hand',
                           'newsreel/social/, youtube_api.py, tiktok_api.py'))

    steps.append(_step('scheduling', PENDING,
                       'a Claude Code scheduled task by default; cron / Task Scheduler also work',
                       '.claude/skills/newsreel/references/scheduling.md',
                       'pending: a bundled local runner, so the routine needs no agent licence to '
                       'start on time; cron + `newsreel queue-run` covers publishing today'))
    steps.append(_step('metrics', FREE, 'YouTube Analytics / TikTok Display APIs, or manual readings',
                       'newsreel/metrics.py'))
    steps.append(_step('cost accounting', FREE if mode == 'local' else PENDING,
                       'llm_runs recorded per call' if mode == 'local'
                       else 'cost-import reads Claude Code transcripts; local calls land in llm_runs',
                       'newsreel/cost.py',
                       '' if mode == 'local' else
                       'pending: transcript import for other agents; local/hybrid calls are already counted'))

    counts = {s: sum(1 for x in steps if x['status'] == s) for s in (FREE, PAID, PENDING)}
    return {'ok': counts[PAID] == 0, 'steps': steps, 'counts': counts,
            'free_share': round(counts[FREE] / len(steps), 3),
            'gaps': [x for x in steps if x['status'] != FREE],
            'suggested_patch': suggested_patch(config),
            'note': 'ok means no step needs a paid licence under this configuration. Pending steps are '
                    'the honest remainder: no local path exists yet, at any price.'}


def _dig(config, path, default=None):
    cur = config
    for part in path.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def suggested_patch(config=None):
    """The config change that closes every closable gap with the existing local provider, or the
    reason it cannot be closed yet. Returned, never applied."""
    get = (lambda p, d=None: _dig(config, p, d)) if config is not None else cfg
    local_model = get('llm.local.model')
    if not local_model:
        return {'patch': None,
                'blocked_by': 'llm.local.model is not set: pick a model for this machine '
                              '(newsreel hardware), pull it (setup wizard), then re-run local-first-check'}
    patch = {'llm': {'provider': 'openai-compatible', 'model': local_model,
                     'base_url': get('llm.local.base_url', 'http://127.0.0.1:11434/v1'),
                     'mode': 'local'}}
    platforms = get('platforms') or {}
    for name, c in platforms.items():
        if isinstance(c, dict) and c.get('enabled') and c.get('publish_via') == 'browser' \
                and name in ('youtube', 'tiktok'):
            patch.setdefault('platforms', {})[name] = {'publish_via': 'api'}
    return {'patch': patch,
            'why': 'writer and reviewer move to the local model (mode=local, #98); browser publishing '
                   'moves to the free official APIs. Measure the model on the golden set first '
                   '(docs/local-llm.md) -- free is not the same as good enough.'}
