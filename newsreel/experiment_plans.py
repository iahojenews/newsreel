"""Preregistered 7-day batch plans for the Phase 5 experiments (#76-#85).

Each plan is a complete, ready-to-freeze preregistration for the registry in
`newsreel/experiments.py` (#24): one variable, control vs treatment, a fixed
measurement window, minimum samples, a decision rule and a stop rule, run as
a 7-day batch with variants alternating per edition. This module only defines
and validates the tests; running them against a real audience is future work,
and no result is recorded or implied here.

Flow per plan::

    newsreel experiment-plan 81 --create        # writes experiments/<id>/prereg.yaml
    newsreel experiment-check <id>
    newsreel experiment-start <id>              # freezes it
    newsreel experiment-plan 81 --start 2026-01-05   # the 7-day assignment schedule
    newsreel experiment-assign <unit> <id> <variant>
    # after the window closes for every edition:
    newsreel experiment-analyze --window youtube_episode_48h --metric retention_30s

Thumbnail plans (#76-#79) name the archetype each variant must carry
(`newsreel/archetypes.py`, #80). #76 additionally refuses to be created
without the explicit third-party-logo opt-in and a logo file: without a logo,
it does not run.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from . import archetypes
from .analysis import compare
from .experiments import parse_yaml, problems

BATCH_DAYS = 7


def _plan(issue, slug, title, hypothesis, variable, control, treatment, unit, metric,
          window, guardrails, **extra):
    return {'issue': issue, 'id': slug, 'title': title, 'hypothesis': hypothesis,
            'variable': variable, 'variants': {'control': control, 'treatment': treatment},
            'unit': unit, 'platform': 'youtube', 'metric': metric, 'window': window,
            'min_samples': 3, 'min_impressions': 1000, 'assignment': 'alternate',
            'batch_days': BATCH_DAYS,
            'decision_rule': f'Adopt treatment if its mean {metric} beats control by at least 10% '
                             f'with min_samples each in {window}; otherwise keep control',
            'stop_rule': f'Stop after the {BATCH_DAYS}-day batch (one edition per day, variants '
                         'alternating); a second batch only by a new preregistration',
            'guardrails': guardrails, **extra}


PLANS = {p['issue']: p for p in [
    _plan(76, 'thumb-cited-company-logo',
          'Small official logo of the cited company vs control thumbnail',
          'A small official logo of the company the episode cites raises CTR because viewers '
          'recognize the subject at a glance',
          'thumbnail',
          'control_generic archetype, no third-party logo',
          'cited_company_logo archetype: small official logo of the cited company, same words',
          'episode', 'impressions_ctr', 'youtube_episode_48h',
          ['Trademark risk: a third-party logo can imply endorsement and break brand rules; '
           'requires experiments.third_party_logo_opt_in=true and an official logo file, '
           'otherwise this plan does not run (see archetypes.py)',
           'Logo stays small (badge), never the hero; same title and words as control',
           'Below 1000 impressions per variant the CTR concludes nothing'],
          archetypes={'control': 'control_generic', 'treatment': 'cited_company_logo'}),
    _plan(77, 'thumb-face-emotion',
          'Face with emotion vs no-face control thumbnail',
          'A face showing a readable emotion raises CTR because people look at faces first',
          'thumbnail',
          'no_face_control archetype: words plus one object, no face',
          'face_emotion archetype: consented face close-up with a named emotion, same words',
          'episode', 'impressions_ctr', 'youtube_episode_48h',
          ['Only a face with consent or a licensed/owned asset; emotion is named in the spec',
           'Same title and words as control; one variable at a time'],
          archetypes={'control': 'no_face_control', 'treatment': 'face_emotion'}),
    _plan(78, 'thumb-big-number-hero',
          'Big-number hero vs generic text thumbnail',
          'One big number carrying the promise raises CTR because the payoff is concrete',
          'thumbnail',
          'control_generic archetype: generic text plus one object',
          'big_number_hero archetype: the episode number is the hero element',
          'episode', 'impressions_ctr', 'youtube_episode_48h',
          ['The number must be true and paid off in the episode; no invented figures'],
          archetypes={'control': 'control_generic', 'treatment': 'big_number_hero'}),
    _plan(79, 'thumb-logo-vs-brand-text',
          'Official logo vs brand name as plain text thumbnail',
          'The brand name typeset as plain text keeps most of the logo recognition benefit '
          'at lower trademark risk',
          'thumbnail',
          'cited_company_logo archetype: small official logo (opt-in required)',
          'brand_name_text archetype: company name in the channel font, no logo',
          'episode', 'impressions_ctr', 'youtube_episode_48h',
          ['Control arm needs the same logo opt-in as #76; without it run #79 as '
           'brand_name_text vs control_generic by a new preregistration',
           'Decision weighs CTR against trademark risk: equal CTR adopts brand text'],
          archetypes={'control': 'cited_company_logo', 'treatment': 'brand_name_text'}),
    _plan(80, 'thumb-archetype-taxonomy',
          'Thumbnail archetype taxonomy in the generator',
          'Layout, colour and composition as named parameters make thumbnails comparable '
          'and aggregable by archetype instead of one-off designs',
          'thumbnail',
          'free-form thumbnail variants without an archetype spec',
          'every variant carries a validated archetype spec (layout, colour, composition)',
          'episode', 'impressions_ctr', 'youtube_episode_48h',
          ['Infrastructure issue: the taxonomy ships in archetypes.py and art.py; '
           'it is measured through #76-#79 and aggregated by #86'],
          archetypes={'control': 'control_generic', 'treatment': 'control_generic'}),
    _plan(81, 'hook-first-opening',
          'Hook-first opening (impact in 3 s) vs context-first opening',
          'Stating the impact in the first 3 seconds raises early retention because the '
          'viewer knows the payoff before deciding to leave',
          'opening',
          'context_first: background and context before the impact',
          'hook_first: the impact statement lands within the first 3 seconds',
          'episode', 'retention_30s', 'youtube_episode_48h',
          ['Same stories, title and thumbnail rules; only the opening order changes',
           'The hook must be paid off in the episode, not clickbait'],
          spec_field='opening'),
    _plan(82, 'hero-story-plus-shorts',
          'Hero story plus 2 Shorts vs linear 3-story structure',
          'One hero story told in depth plus 2 Shorts raises average view percentage '
          'because the episode has one clear promise',
          'format',
          'linear: 3 stories of similar weight in sequence',
          'hero_plus_shorts: 1 hero story in the episode, 2 companion Shorts',
          'episode', 'average_view_percentage', 'youtube_episode_7d',
          ['Same total research effort; Shorts are published in both arms on their own '
           'schedule so the episode metric is the comparison'],
          spec_field='structure'),
    _plan(83, 'continuous-motion-scenes',
          'Continuous motion vs static scenes (30 s retention)',
          'Scenes that keep moving raise retention at 30 s because the eye has a reason '
          'to stay',
          'format',
          'static: scenes hold still between cuts',
          'continuous_motion: every scene has motion, no long static hold',
          'episode', 'retention_30s', 'youtube_episode_48h',
          ['Same script structure and voice; only scene motion changes',
           'Motion must not fight readability of captions or numbers'],
          spec_field='motion'),
    _plan(84, 'recap-next-hook-closing',
          'Recap plus next-episode hook closing vs generic closing',
          'Closing with a recap and a next-episode hook raises average view percentage '
          'and return visits because the ending promises a continuation',
          'format',
          'generic: standard sign-off without recap or next-episode hook',
          'recap_next_hook: 20-30 s recap of the episode plus a concrete next-episode hook',
          'episode', 'average_view_percentage', 'youtube_episode_7d',
          ['The next-episode hook must be true for the next scheduled edition'],
          spec_field='closing'),
    _plan(85, 'shorter-shorts',
          'Shorts 25% shorter, same content, in percent viewed',
          'Cutting a Short by 25% without dropping content raises percent viewed because '
          'the same payoff arrives sooner',
          'length',
          'standard length Short covering the story',
          'shorter: 25% shorter duration, same story and same facts',
          'short', 'average_view_percentage', 'youtube_short_48h',
          ['Same content: same story ids and facts, tighter edit and pacing only',
           'Duration target is 0.75x the control baseline, within 5%'],
          spec_field='short_length'),
]}


def plan(issue_or_id) -> dict:
    if isinstance(issue_or_id, str) and not issue_or_id.isdigit():
        found = next((p for p in PLANS.values() if p['id'] == issue_or_id), None)
        if not found:
            raise SystemExit(f'No Phase 5 plan {issue_or_id!r} (issues {sorted(PLANS)})')
        return found
    issue = int(issue_or_id)
    if issue not in PLANS:
        raise SystemExit(f'No Phase 5 plan for issue #{issue} (issues {sorted(PLANS)})')
    return PLANS[issue]


def prereg_text(p: dict, created: str | None = None) -> str:
    """The prereg.yaml for a plan, in the registry's YAML subset (#24)."""
    lines = [f"# Preregistration for issue #{p['issue']}, generated by newsreel experiment-plan.",
             '# Frozen by experiment-start before the first edition of the batch.', '',
             f"id: {p['id']}", f"title: {p['title']}",
             f"created: {created or date.today().isoformat()}", 'status: draft',
             f"hypothesis: {p['hypothesis']}", f"variable: {p['variable']}", 'variants:']
    lines += [f"  - {name}: {desc}" for name, desc in p['variants'].items()]
    lines += [f"unit: {p['unit']}", f"platform: {p['platform']}", f"metric: {p['metric']}",
              f"window: {p['window']}", f"min_samples: {p['min_samples']}",
              f"min_impressions: {p['min_impressions']}", f"assignment: {p['assignment']}",
              f"batch_days: {p['batch_days']}", f"issue: {p['issue']}",
              f"decision_rule: {p['decision_rule']}", f"stop_rule: {p['stop_rule']}",
              'result:', 'decision:', '']
    return '\n'.join(lines)


def create(issue_or_id, created: str | None = None, root: Path | None = None,
           config: dict | None = None, logo_file: str | None = None) -> dict:
    """Write the plan's prereg.yaml (never overwrites). #76/#79 logo gate applies."""
    p = plan(issue_or_id)
    if 'cited_company_logo' in p.get('archetypes', {}).values():
        if config is None:
            from .util import config as live_config
            config = live_config()
        if not archetypes.logo_opted_in(config):
            raise SystemExit(
                f"#{p['issue']} uses a third-party logo and does not run without the explicit "
                'opt-in experiments.third_party_logo_opt_in=true in config/channel.json '
                '(trademark risk, see docs/experiments-phase5.md). '
                'The lower-risk alternative is brand_name_text (#79 treatment).')
        if not logo_file:
            raise SystemExit(f"#{p['issue']} needs an official logo file (--logo-file): "
                             'without a logo, it does not run.')
        from .util import ROOT
        if not Path(logo_file).exists() and not (ROOT / logo_file).exists():
            raise SystemExit(f"#{p['issue']}: logo file {logo_file!r} does not exist: "
                             'without a logo, it does not run.')
    if root is None:
        from .experiments import registry
        root = registry()
    folder = Path(root) / p['id']
    target = folder / 'prereg.yaml'
    if target.exists():
        return {'action': 'exists', 'id': p['id'], 'issue': p['issue'], 'file': str(target)}
    text = prereg_text(p, created)
    bad = [x for x in problems(parse_yaml(text)) if 'frozen' not in x and 'experiment-start' not in x]
    if bad:  # a shipped plan must always pass its own registry check
        raise SystemExit(f"plan #{p['issue']} does not pass experiment-check: {bad}")
    folder.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8')
    return {'action': 'created', 'id': p['id'], 'issue': p['issue'], 'file': str(target),
            'batch_days': p['batch_days'], 'window': p['window'], 'metric': p['metric'],
            'next': f"newsreel experiment-check {p['id']} && newsreel experiment-start {p['id']}"}


def schedule(issue_or_id, start: str, first_variant: str = 'control') -> list[dict]:
    """The 7-day batch: one edition per day, variants alternating (4/3 split)."""
    p = plan(issue_or_id)
    names = list(p['variants'])
    if first_variant not in names:
        raise SystemExit(f'first_variant must be one of {names}')
    order = names if first_variant == names[0] else names[::-1]
    day0 = date.fromisoformat(start)
    rows = []
    for i in range(p['batch_days']):
        variant = order[i % 2]
        row = {'day': i + 1, 'date': (day0 + timedelta(days=i)).isoformat(),
               'experiment': p['id'], 'variant': variant, 'window': p['window'],
               'metric': p['metric'], 'unit': p['unit']}
        if p.get('archetypes'):
            row['archetype'] = p['archetypes'][variant]
        rows.append(row)
    return rows


# ---------------- treatment validation ----------------
def _spec_of(p: dict, unit: dict, variant: str) -> dict:
    field = p.get('spec_field')
    spec = unit.get(field) if field else None
    if isinstance(spec, dict):
        return spec
    return unit.get('experiment_spec') or {}


def validate_unit(issue_or_id, unit: dict, variant: str,
                  config: dict | None = None) -> list[str]:
    """Does this unit actually implement the variant it claims? (empty = yes)

    `unit` is the episode/Short manifest (or a spec dict in tests). Thumbnail
    plans check the archetype spec; format plans check their spec field
    (`opening`, `structure`, `motion`, `closing`, `short_length`).
    """
    p = plan(issue_or_id)
    if variant not in p['variants']:
        return [f"variant must be one of {list(p['variants'])}"]
    out: list[str] = []
    if p.get('archetypes') and p['issue'] != 80:
        spec = unit.get('archetype') or {}
        if isinstance(spec, str):
            spec = {'archetype': spec}
        expected = p['archetypes'][variant]
        if spec.get('archetype', 'control_generic') != expected:
            out.append(f"{variant} must carry archetype {expected!r}, "
                       f"not {spec.get('archetype')!r}")
        out += archetypes.problems(spec, config)
        return out
    spec = _spec_of(p, unit, variant)
    issue = p['issue']
    if issue == 81:
        style = spec.get('style')
        if variant == 'treatment':
            if style != 'hook_first':
                out.append('treatment opening.style must be hook_first')
            if not isinstance(spec.get('hook_seconds'), (int, float)) or spec['hook_seconds'] > 3:
                out.append('hook_first needs hook_seconds <= 3 (impact in the first 3 s)')
            if not str(spec.get('impact') or '').strip():
                out.append('hook_first needs the impact statement (opening.impact)')
        elif style != 'context_first':
            out.append('control opening.style must be context_first')
    elif issue == 82:
        if variant == 'treatment':
            if spec.get('style') != 'hero_plus_shorts' or spec.get('hero_stories') != 1 \
                    or spec.get('shorts') != 2:
                out.append('treatment structure: style hero_plus_shorts, hero_stories 1, shorts 2')
        elif spec.get('style') != 'linear' or spec.get('stories') != 3:
            out.append('control structure: style linear, stories 3')
    elif issue == 83:
        share = spec.get('motion_share')
        if variant == 'treatment':
            if spec.get('style') != 'continuous_motion':
                out.append('treatment motion.style must be continuous_motion')
            if not isinstance(share, (int, float)) or share < 0.8:
                out.append('continuous_motion needs motion_share >= 0.8 of scene time')
            if isinstance(spec.get('max_static_seconds'), (int, float)) \
                    and spec['max_static_seconds'] > 3:
                out.append('continuous_motion: no static hold over 3 s')
        elif spec.get('style') != 'static':
            out.append('control motion.style must be static')
    elif issue == 84:
        if variant == 'treatment':
            if spec.get('style') != 'recap_next_hook':
                out.append('treatment closing.style must be recap_next_hook')
            if not str(spec.get('recap') or '').strip():
                out.append('recap_next_hook needs closing.recap')
            if not str(spec.get('next_episode_hook') or '').strip():
                out.append('recap_next_hook needs closing.next_episode_hook')
        elif spec.get('style') != 'generic':
            out.append('control closing.style must be generic')
    elif issue == 85:
        base, target = spec.get('baseline_seconds'), spec.get('duration_seconds',
                                                             unit.get('duration_seconds'))
        if variant == 'treatment':
            if not isinstance(base, (int, float)) or not isinstance(target, (int, float)):
                out.append('shorter Short needs baseline_seconds and duration_seconds')
            elif abs(target - 0.75 * base) > 0.05 * base:
                out.append(f'treatment duration {target:g}s is not 25% below the '
                           f'{base:g}s baseline (target {0.75 * base:g}s ±5%)')
            if spec.get('story_ids') is not None and spec.get('control_story_ids') is not None \
                    and list(spec['story_ids']) != list(spec['control_story_ids']):
                out.append('same content: story_ids must match the control')
        elif isinstance(base, (int, float)) and isinstance(target, (int, float)) \
                and abs(target - base) > 0.05 * base:
            out.append('control duration must match the baseline within 5%')
    return out


def analyze(issue_or_id, rows) -> dict:
    """Read a finished batch with the plan's fixed window and decision rule."""
    p = plan(issue_or_id)
    result = compare(rows, p['metric'], p['window'], 'control', 'treatment',
                     min_samples=p['min_samples'])
    return {'issue': p['issue'], 'experiment': p['id'], **result}
