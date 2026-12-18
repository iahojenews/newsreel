"""Shorts made on this computer after the episode (#9 of the 16/12 plan), as the owner set them up in `shorts`:

    shorts.per_episode   how many Shorts each episode gets (0 = none); one story each, most important first
    shorts.min_seconds / max_seconds   length of each one
    shorts.mode          "exclusive": a script of its own for each story (the story told whole, standing alone)
    shorts.cta           the closing line (empty = the channel's default)

Each Short is its own unit (episodes/<edition>/shorts/<slug>/short.json) and goes through the same voice, captions,
scenes and render as the episode, vertical. A Short that fails is reported and the next one still runs.
"""
from __future__ import annotations

from pathlib import Path

from .util import cfg, read, write

BRIEF = ('A Short of {lo} to {hi} seconds (about {words} words), vertical, that tells this story whole and on its own: '
         'open with the most surprising fact or a number that is a result, say what happened, how it works, why it matters to the '
         'viewer, one caveat that changes the decision, and one thing to do. Each turn one or two short sentences. {cta}')


def settings() -> dict:
    s = cfg('shorts') or {}
    return {'per_episode': int(s.get('per_episode', 0) or 0), 'min_seconds': int(s.get('min_seconds', 60) or 60),
            'max_seconds': int(s.get('max_seconds', 90) or 90), 'mode': s.get('mode') or 'exclusive', 'cta': s.get('cta') or ''}


def plan(episode: Path) -> list[dict]:
    """The stories that get a Short: included ones, the important first, up to per_episode."""
    d = read(episode); n = settings()['per_episode']
    rows = [s for s in d.get('stories') or [] if s.get('included', True)]
    rows.sort(key=lambda s: not s.get('important'))
    return rows[:n]


def _draft_input(ep: dict, short: dict, story: dict) -> dict:
    """What the writer reads for one Short: the episode's sources of that story only."""
    ids = set(story.get('source_ids') or [])
    s = settings(); words = round((s['min_seconds'] + s['max_seconds']) / 2 * 2.3)
    return {**short, 'format': 'short', 'language': ep.get('language'), 'window_start': ep.get('window_start'),
            'window_end': ep.get('window_end'), 'sources': [x for x in ep.get('sources') or [] if x['id'] in ids], 'stories': [story],
            'brief': BRIEF.format(lo=s['min_seconds'], hi=s['max_seconds'], words=words,
                                  cta=f'End with: "{s["cta"]}".' if s['cta'] else '')}


def write_script(short_path: Path, story: dict, spec, transport=None) -> int:
    from . import hybrid
    from .make import auto_scenes
    short = read(short_path); ep = read((short_path.parent / short['parent']).resolve())
    d = _draft_input(ep, short, story)
    turns, _r = hybrid.draft_turns(d, spec, transport)
    turns = [{**t, 'voice_text': t.get('voice_text') or t['text'], 'text': t.get('voice_text') or t['text']} for t in turns]
    turns = _short_sentences(turns, ep.get('language'))
    from .make import unique_ids
    unique_ids(turns)
    short.update(title=(story.get('headline') or story.get('title') or '')[:90], caption=story.get('summary', '')[:300],
                 source_ids=list(story.get('source_ids') or []), legal_notice=ep.get('legal_notice', ''),
                 script_turns=auto_scenes(turns, story.get('title') or ''), status='scripted')
    write(short_path, short)
    return len(turns)


def _short_sentences(turns: list[dict], lang) -> list[dict]:
    """Long sentences cut in two before the speech check (a local model often writes 30 words in one breath)."""
    from .checks import split_long
    out = []
    for t in turns:
        said = split_long(t.get('voice_text') or t['text'], lang or 'pt')
        out.append({**t, 'text': said, 'voice_text': said} if said != (t.get('voice_text') or t['text']) else t)
    return out


def make_all(episode: Path, spec, progress=print) -> list[dict]:
    from . import manifest
    from .make import finish
    out = []
    for k, story in enumerate(plan(episode)):
        slug = f"{k + 1}-{(story.get('id') or 'story')}"
        try:
            r = manifest.init_short(episode, slug, [story['id']])
            path = Path(r['short'])
            if not read(path).get('script_turns'):
                progress(f'Short {k + 1}: writing the script')
                write_script(path, story, spec)
            else:  # written by an earlier run: its long sentences are cut too
                sh = read(path); fixed = _short_sentences(sh['script_turns'], sh.get('language'))
                if fixed != sh['script_turns']:
                    sh['script_turns'] = fixed; write(path, sh)
            progress(f'Short {k + 1}: voice and video')
            res = finish(path)
            if res.get('ok'):
                from . import art
                try:
                    art.short_cover(path)
                except (SystemExit, OSError, ValueError):
                    pass
            out.append({'short': str(path), **res})
        except (Exception, SystemExit) as e:  # noqa: BLE001 - one Short failing (a gate's SystemExit too) never stops the others nor the episode
            out.append({'story': story.get('id'), 'ok': False, 'error': str(e)[:300]})
    return out
