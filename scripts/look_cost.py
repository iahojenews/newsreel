"""What the look of the frame (#188) costs: render time and file size, with and without its texture.

    python scripts/look_cost.py                       # 15 s of the reference reel, 30 fps, delivery quality
    python scripts/look_cost.py --seconds 45 --quality draft --fps 10
    python scripts/look_cost.py --bitrate             # the Short's real master settings (8 Mb/s, peaks 12)

It builds the reference reel (examples/reference-reel) twice, with the classic backdrop (`video.look: false`) and
with the look, and renders three cuts of the same seconds: classic, the look without its grain and dither, and the
full look. It prints, per cut, the CPU seconds of the render (the render's own processes, so other work on the
machine does not count), the bytes, flat and banding measures of sampled frames, and `master.texture_cost`: the
size the grain and dither add at the same quality setting (at most master.TEXTURE_MAX_INCREASE) and whether the
master still fits the platform contract.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import resource
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'scripts'))


def build(work: Path, look) -> Path:
    import reference_reel as rr
    os.environ['NEWSREEL_CONFIG_OVERRIDE'] = json.dumps({'brand': {'fonts': rr.FONT_FAMILIES}, 'video': {'look': look}})
    from newsreel import scenes, util
    util.reload_config(); scenes.FONTS = ROOT / 'newsreel' / 'fonts'
    short = rr.prepare(work)
    scenes.build(short)
    return short.parent / 'video' / 'project'


def cut(project: Path, dest: Path, seconds: float, css: str = '') -> Path:
    shutil.copytree(project, dest)
    f = dest / 'index.html'; s = f.read_text(encoding='utf-8')
    s = re.sub(r'data-duration="[0-9.]+"', f'data-duration="{seconds:g}"', s).replace('</style>', css + '</style>', 1)
    f.write_text(s, encoding='utf-8')
    return dest


def render(project: Path, out: Path, a) -> float:
    from newsreel import scenes
    args = ['render', '--quality', a.quality, '--fps', str(a.fps), '--workers', '1', '-o', str(out)]
    if a.bitrate:
        args += ['--video-bitrate', '8M', '--max-bitrate', '12M']
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    scenes.hf(project, args, 'render.log')
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round(after.ru_utime - before.ru_utime + after.ru_stime - before.ru_stime, 1)


def frames(video: Path, seconds: float) -> dict:
    from newsreel import check_edit as ce
    at = [seconds * k / 6 for k in range(1, 6)]
    g = [ce.read_frame(video, t, 540) for t in at]
    return {'flat_max': max(ce.flat_share(x) for x in g), 'banded_max': max(ce.banding_score(x)['banded_share'] for x in g)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--seconds', type=float, default=15.0)
    p.add_argument('--fps', type=int, default=30)
    p.add_argument('--quality', default='delivery')
    p.add_argument('--bitrate', action='store_true', help="the Short's master bitrate instead of a quality target")
    p.add_argument('--keep', type=Path, help='keep the work folder here')
    a = p.parse_args(argv)
    work = a.keep or Path(tempfile.mkdtemp(prefix='look-cost-'))
    work.mkdir(parents=True, exist_ok=True)
    classic = build(work / 'classic', False)
    looked = build(work / 'look', None)
    cuts = {'classic': cut(classic, work / 'cut-classic', a.seconds),
            'look-no-texture': cut(looked, work / 'cut-plain', a.seconds, '#grain,#dither{display:none}'),
            'look': cut(looked, work / 'cut-look', a.seconds)}
    rows = {}
    for name, proj in cuts.items():
        out = work / f'{name}.mp4'
        cpu = render(proj, out, a)
        rows[name] = {'cpu_seconds': cpu, 'bytes': out.stat().st_size, **frames(out, a.seconds)}
        print(name, rows[name], flush=True)
    from newsreel import master
    cost = master.texture_cost(work / 'look-no-texture.mp4', work / 'look.mp4', 'short')
    rep = {'seconds': a.seconds, 'fps': a.fps, 'quality': a.quality, 'bitrate': a.bitrate, 'cuts': rows,
           'render_cost': round(rows['look']['cpu_seconds'] / max(rows['classic']['cpu_seconds'], .1), 2),
           'texture_cost': cost}
    print(json.dumps(rep, indent=2))
    if not a.keep:
        shutil.rmtree(work, ignore_errors=True)
    return 0 if cost['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
