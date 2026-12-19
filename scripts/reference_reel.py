"""The reference reel: a fixed 45 s Short rendered by the engine and measured by the edit check (issue #179).

    python scripts/reference_reel.py            # build, render (draft, 10 fps), measure, compare with the baseline
    python scripts/reference_reel.py --update   # same, then store the numbers as the new baseline
    python scripts/reference_reel.py --video x.mp4 --timeline t.json   # only measure and compare an existing render

The reel is the first eight turns (0-44 s) of the example Short in examples/openui (its script, its scenes, its
voice and aligned captions, CC BY-NC 4.0, see examples/LICENSE-MEDIA.md): examples/reference-reel/reel.json says
which turns. Nothing new is committed but that file and the baseline. The render is the real engine (HyperFrames +
GSAP) at 10 frames per second, draft quality, which keeps CI under five minutes.

examples/reference-reel/baseline.json stores what the edit check measured on the reel, and the layout signatures
of golden frames at fixed timecodes. A change to the engine that lowers the motion, the variety of compositions
or the size of the smallest text, raises the sameness, or moves the layout of a golden frame fails here. When a
change improves the numbers on purpose, run with --update and commit the new baseline with the change.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
REEL = ROOT / 'examples' / 'reference-reel'
FONT_FAMILIES = {'display': 'Inter', 'body': 'DM Sans'}  # bundled in newsreel/fonts (OFL), so no download

# How far a number may drift before it counts as a regression (render noise between machines is smaller).
TOLERANCE = {'mean_motion': .15, 'top_composition_share': .08, 'smallest_text_mm': .1, 'golden': .12}


def prepare(work: Path) -> Path:
    """The reel's unit in `work`: the example edition copied, the Short cut to the reel's turns and voice."""
    spec = json.loads((REEL / 'reel.json').read_text(encoding='utf-8'))
    src = ROOT / spec['source']
    shutil.copytree(src, work / 'edition')
    short = work / 'edition' / spec['unit']
    d = json.loads(short.read_text(encoding='utf-8'))
    keep = set(spec['turns'])
    d['script_turns'] = [t for t in d['script_turns'] if t['id'] in keep]
    end = max(t['start'] + t['duration'] for t in d['script_turns'])
    d['outputs'] = {**d['outputs'], 'video': 'reel.mp4'}
    short.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding='utf-8')
    aud = short.parent / 'audio'
    cap = json.loads((aud / 'captions-aligned.json').read_text(encoding='utf-8'))
    (aud / 'captions-aligned.json').write_text(json.dumps([c for c in cap if c.get('turn_id') in keep], ensure_ascii=False), encoding='utf-8')
    from newsreel.util import tool
    subprocess.run([tool('ffmpeg'), '-v', 'error', '-y', '-i', str(aud / 'final.wav'), '-t', f'{end + .05:.3f}', str(aud / 'cut.wav')], check=True)
    (aud / 'cut.wav').replace(aud / 'final.wav')
    return short


def render(short: Path, fps: int) -> tuple[Path, dict]:
    from newsreel import scenes
    scenes.FONTS = ROOT / 'newsreel' / 'fonts'
    from newsreel.make import direct
    direct(short, force=True)  # the shot list (#183), as make.finish and nr produce build it
    _, rep = scenes.build(short)
    out = short.parent / 'reel.mp4'
    scenes.hf(short.parent / 'video' / 'project', ['render', '--quality', 'draft', '--fps', str(fps), '--workers', '1', '-o', str(out)], 'render.log')
    return out, rep


def measure(video: Path, timeline: list, short: Path | None, spec: dict) -> dict:
    from newsreel import check_edit as ce
    s = ce.settings('short', {'sample_fps': spec['fps']})
    unit = json.loads(short.read_text(encoding='utf-8')) if short else {}
    log = short.parent / 'video' / 'project' / 'sound-log.json' if short else None
    voice = short.parent / 'audio' / 'final.wav' if short else None
    rep = ce.measure(video, 'short', s, scenes=timeline, unit=unit, voice=voice,
                     sound_log=json.loads(log.read_text(encoding='utf-8')) if log and log.is_file() else None)
    golden = {}
    for at in spec['golden_at']:
        g = ce.read_frame(video, at, 72)  # small frame: the layout, not the pixels
        golden[f'{at:.1f}'] = ce.signature_list(ce.layout_signature(g))
    return {'summary': ce.summary(rep), 'groups': rep['composition']['groups'],
            'variety': rep.get('variety', {}), 'problems': sorted({p['code'] for p in rep['problems']}), 'golden': golden}


def compare(now: dict, base: dict) -> list[str]:
    from newsreel.check_edit import signature_distance
    bad = []
    n, b = now['summary'], base['summary']
    if n['mean_motion'] < b['mean_motion'] * (1 - TOLERANCE['mean_motion']):
        bad.append(f'motion fell: mean energy {n["mean_motion"]} (baseline {b["mean_motion"]})')
    if n['top_composition_share'] > b['top_composition_share'] + TOLERANCE['top_composition_share']:
        bad.append(f'sameness rose: {n["top_composition_share"]:.0%} of shots in one composition (baseline {b["top_composition_share"]:.0%})')
    if n['longest_same_run'] > b['longest_same_run']:
        bad.append(f'longest run of look-alike shots rose to {n["longest_same_run"]} (baseline {b["longest_same_run"]})')
    if now['groups'] < base['groups']:
        bad.append(f'fewer compositions: {now["groups"]} (baseline {base["groups"]})')
    if b.get('smallest_text_mm') and (n.get('smallest_text_mm') or 0) < b['smallest_text_mm'] - TOLERANCE['smallest_text_mm']:
        bad.append(f'smallest text shrank to {n["smallest_text_mm"]} mm (baseline {b["smallest_text_mm"]})')
    for key in ('type', 'transition', 'entrance'):
        nv, bv = now['variety'].get(key) or {}, base['variety'].get(key) or {}
        if nv and bv and max(nv.values()) > max(bv.values()) + .05:
            bad.append(f'{key} variety fell: top share {max(nv.values()):.0%} (baseline {max(bv.values()):.0%})')
    new = sorted(set(now['problems']) - set(base['problems']))
    if new:
        bad.append(f'new kinds of edit problems: {new}')
    for at, sig in base['golden'].items():
        got = now['golden'].get(at)
        if got is None or signature_distance(got, sig) > TOLERANCE['golden']:
            bad.append(f'golden frame at {at} s changed layout (distance {signature_distance(got, sig) if got else "n/a"})')
    return bad


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--update', action='store_true', help='store the measured numbers as the new baseline')
    p.add_argument('--video', type=Path, help='measure this render instead of rendering')
    p.add_argument('--timeline', type=Path, help='scene-report.json (or its timeline) of --video')
    p.add_argument('--keep', type=Path, help='keep the work folder here (the render and the reports)')
    a = p.parse_args(argv)
    spec = json.loads((REEL / 'reel.json').read_text(encoding='utf-8'))
    os.environ.setdefault('NEWSREEL_CONFIG_OVERRIDE', json.dumps({'brand': {'fonts': FONT_FAMILIES}}))
    from newsreel import util
    util.reload_config()
    work = Path(tempfile.mkdtemp(prefix='reel-')) if not a.keep else a.keep
    work.mkdir(parents=True, exist_ok=True)
    if a.video:
        t = json.loads(a.timeline.read_text(encoding='utf-8')) if a.timeline else {}
        now = measure(a.video, t.get('timeline') if isinstance(t, dict) else t, None, spec)
    else:
        short = prepare(work)
        video, rep = render(short, spec['fps'])
        now = measure(video, rep['timeline'], short, spec)
    print(json.dumps(now['summary'], indent=2))
    base_file = REEL / 'baseline.json'
    if a.update or not base_file.exists():
        base_file.write_text(json.dumps(now, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        print(f'baseline written: {base_file}'); return 0
    bad = compare(now, json.loads(base_file.read_text(encoding='utf-8')))
    for b in bad:
        print('REGRESSION:', b)
    if not a.keep and not a.video:
        shutil.rmtree(work, ignore_errors=True)
    print('reference reel: ' + ('regressions found' if bad else 'no regression'))
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
