"""Packs the examples made on this machine (episodes/demo-*) into examples/ready and dist/newsreel-examples.zip.

The app lists examples/ready as examples: the person opens a finished video at once instead of generating it.
Only what the Episodes screen shows goes in: the manifests, the final video, thumbnails, covers and captions.

    python -m newsreel demo                 # makes episodes/demo-openui (video included)
    python scripts/pack_examples.py         # examples/ready + dist/newsreel-examples.zip
Then publish the zip on the "examples" release; scripts/../packaging/build_installers.py puts it in the installers.
"""
from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
KEEP = ('.json', '.mp4', '.png', '.jpg', '.vtt', '.srt', '.md')
SKIP = ('video/project/', 'audio/turns/', 'cache/')


def main() -> int:
    from newsreel.util import episodes_dir
    src = sorted(p for p in episodes_dir().glob('demo-*') if p.is_dir())
    made = [p for p in src if any(p.rglob('*.mp4'))]
    if not made:
        print('no finished example: run "python -m newsreel demo" first'); return 1
    ready = ROOT / 'examples' / 'ready'; shutil.rmtree(ready, ignore_errors=True)
    for ep in made:
        for f in ep.rglob('*'):
            r = f.relative_to(ep).as_posix()
            if f.is_file() and f.suffix.lower() in KEEP and not any(s in r for s in SKIP):
                (ready / ep.name / r).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(f, ready / ep.name / r)
    import subprocess
    from newsreel.util import tool
    for mp4 in ready.rglob('*.mp4'):  # a still for the list and the player, when the example has no thumbnail of its own
        still = mp4.with_name(mp4.stem + '-thumb-A.png')
        if not any(mp4.parent.glob('*-thumb-A.png')):
            subprocess.run([tool('ffmpeg'), '-y', '-v', 'error', '-ss', '4', '-i', str(mp4), '-frames:v', '1', '-vf', 'scale=-2:960', str(still)], check=True)
    lic = ROOT / 'examples' / 'LICENSE-MEDIA.md'
    if lic.exists():
        shutil.copy2(lic, ready / 'LICENSE-MEDIA.md')
    out = ROOT / 'dist' / 'newsreel-examples.zip'; out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:  # videos do not compress further
        for f in sorted(ready.rglob('*')):
            if f.is_file():
                z.write(f, f.relative_to(ready).as_posix())
    print(json.dumps({'examples': [p.name for p in made], 'zip': str(out), 'mb': round(out.stat().st_size / 1e6, 1)}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
