"""Optional host avatar on the video (#22 of the 16/12 plan). Off unless the channel turns it on:

    "avatar": {"enabled": true, "image": "brand/avatar.png", "position": "bottom-right", "size": 0.2,
               "engine": "photo", "command": "", "shorts": false}

- engine "photo" (built in, no download): the host's photo in a circle that breathes with the voice: it grows a little and
  a ring lights up while the host speaks, still while silent. Made on this computer from the episode's own voice track.
- engine "command": a lip-sync program installed by the owner (for example SadTalker, MuseTalk or LivePortrait) makes a
  talking-head video from the photo and the voice; `command` is its command line with {image}, {audio} and {out}. The
  result is cut into the same circle. newsreel installs none of them.

`apply(unit)` lays the avatar over the rendered video (the voice is copied as it is) and keeps the video without it as
<name>-no-avatar.mp4, so it can be undone.
"""
from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

from .util import cfg, project_path, read, tool

FPS = 30
POSITIONS = ('bottom-right', 'bottom-left', 'top-right', 'top-left')


def settings() -> dict:
    a = cfg('avatar') or {}
    return {'enabled': bool(a.get('enabled') and a.get('image')), 'image': a.get('image') or '',
            'position': a.get('position') if a.get('position') in POSITIONS else 'bottom-right',
            'size': min(.4, max(.1, float(a.get('size') or .2))), 'engine': a.get('engine') or 'photo',
            'command': a.get('command') or '', 'shorts': bool(a.get('shorts'))}


def envelope(wav: Path, fps: int = FPS):
    """Loudness of the voice per video frame, 0..1 (smoothed so the circle does not shake)."""
    import numpy as np
    sr = 48000
    raw = subprocess.run([tool('ffmpeg'), '-v', 'error', '-i', str(wav), '-f', 's16le', '-ac', '1', '-ar', str(sr), '-'],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype='<i2').astype('float32') / 32768
    hop = sr // fps; n = len(x) // hop
    rms = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1)) if n else np.zeros(0)
    ref = float(np.percentile(rms, 95)) if n else 1.0
    e = np.clip(rms / (ref or 1.0), 0, 1)
    out = np.zeros_like(e); a = 0.0
    for i, v in enumerate(e):  # fast attack, slow release
        a = v if v > a else a * .82 + v * .18
        out[i] = a
    return out


def _photo(image: Path, side: int):
    """The photo cut to a square of `side` pixels, as an RGBA array (decoded by ffmpeg: no image library needed)."""
    import numpy as np
    raw = subprocess.run([tool('ffmpeg'), '-v', 'error', '-i', str(image), '-vf',
                          f'scale={side}:{side}:force_original_aspect_ratio=increase,crop={side}:{side}', '-frames:v', '1',
                          '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(side, side, 4).copy()


def _circle(side: int, inset: float = 0):
    import numpy as np
    yy, xx = np.mgrid[:side, :side]; c = (side - 1) / 2
    d = np.sqrt((xx - c) ** 2 + (yy - c) ** 2)
    return np.clip(c - inset - d + .5, 0, 1)  # soft edge of one pixel


def photo_frames(image: Path, env, box: int, ring=(85, 206, 237)):
    """RGBA frames (bytes) of the breathing photo, `box` pixels square."""
    import numpy as np
    cache = {}
    for v in env:
        k = int(round(float(v) * 12))
        if k not in cache:
            g = k / 12; side = int(box * (.86 + .05 * g)) // 2 * 2; off = (box - side) // 2
            pad = max(2, int(box * .02))
            f = np.zeros((box, box, 4), dtype=np.float32)
            rs = side + 2 * pad; ro = off - pad
            ra = _circle(rs)[..., None] * ((70 + 185 * g) / 255)
            f[ro:ro + rs, ro:ro + rs, :3] = np.array(ring, dtype=np.float32); f[ro:ro + rs, ro:ro + rs, 3:] = ra * 255
            ph = _photo(image, side).astype(np.float32); pa = _circle(side)[..., None]
            region = f[off:off + side, off:off + side]
            region[..., :3] = ph[..., :3] * pa + region[..., :3] * (1 - pa)
            region[..., 3:] = np.maximum(region[..., 3:], pa * 255)
            cache[k] = f.clip(0, 255).astype(np.uint8).tobytes()
        yield cache[k]


def _place(pos: str, margin: int) -> str:
    x = f'main_w-overlay_w-{margin}' if pos.endswith('right') else str(margin)
    y = f'main_h-overlay_h-{margin}' if pos.startswith('bottom') else str(margin)
    return f'{x}:{y}'


def _size(video: Path) -> tuple[int, int]:
    out = subprocess.run([tool('ffprobe'), '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                          '-of', 'csv=p=0', str(video)], capture_output=True, text=True, check=True).stdout.strip()
    w, h = out.split(',')[:2]
    return int(w), int(h)


def apply(unit: Path, run=subprocess.run) -> dict:
    s = settings()
    unit = Path(unit).resolve(); d = read(unit)
    if not s['enabled']:
        return {'ok': True, 'skipped': 'avatar is off'}
    if d.get('format') == 'short' and not s['shorts']:
        return {'ok': True, 'skipped': 'not on Shorts'}
    image = project_path(s['image'])
    if not image.exists():
        return {'ok': False, 'error': f'Avatar photo not found: {image}'}
    video = unit.parent / d['outputs']['video']; wav = unit.parent / 'audio' / 'final.wav'
    if not video.exists() or not wav.exists():
        return {'ok': False, 'error': 'The video or its voice track is missing.'}
    clean = video.with_name(video.stem + '-no-avatar.mp4')
    if not clean.exists():
        video.replace(clean)
    w, h = _size(clean); box = int(min(w, h) * s['size']) // 2 * 2; margin = int(min(w, h) * .04)
    tmp = video.with_name(video.stem + '-avatar-tmp.mp4')
    bitrate = '8M' if d.get('format') == 'short' else '6M'
    from .hardware import h264_args
    enc = h264_args(tool('ffmpeg'), bitrate, cfg('video.gpu_encode'))  # VideoToolbox on Apple silicon, else libx264
    if s['engine'] == 'command' and s['command']:
        talk = unit.parent / 'video' / 'avatar-talk.mp4'; talk.parent.mkdir(parents=True, exist_ok=True)
        cmd = [x.format(image=str(image), audio=str(wav), out=str(talk)) for x in shlex.split(s['command'], posix=True)]
        r = run(cmd, capture_output=True, text=True)
        if r.returncode or not talk.exists():
            video.exists() or clean.replace(video)
            return {'ok': False, 'error': 'The lip-sync program failed: ' + (r.stderr or r.stdout or '')[-400:]}
        mask = unit.parent / 'video' / 'avatar-mask.pgm'
        mask.write_bytes(f'P5 {box} {box} 255\n'.encode() + (_circle(box) * 255).astype('uint8').tobytes())
        graph = (f'[1:v]scale={box}:{box}:force_original_aspect_ratio=increase,crop={box}:{box},format=rgba[t];'
                 f'[2:v]format=gray[m];[t][m]alphamerge[a];[0:v][a]overlay={_place(s["position"], margin)}:shortest=0:eof_action=pass[v]')
        args = [tool('ffmpeg'), '-v', 'error', '-y', '-i', str(clean), '-i', str(talk), '-loop', '1', '-i', str(mask),
                '-filter_complex', graph, '-map', '[v]', '-map', '0:a?', *enc, '-pix_fmt', 'yuv420p',
                '-c:a', 'copy', '-shortest', str(tmp)]
        r = run(args, capture_output=True, text=True)
    else:
        env = envelope(wav)  # the voice track starts with the video
        args = [tool('ffmpeg'), '-v', 'error', '-y', '-i', str(clean), '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{box}x{box}',
                '-r', str(FPS), '-i', '-', '-filter_complex', f'[0:v][1:v]overlay={_place(s["position"], margin)}:eof_action=pass[v]',
                '-map', '[v]', '-map', '0:a?', *enc, '-pix_fmt', 'yuv420p', '-c:a', 'copy', str(tmp)]
        p = subprocess.Popen(args, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for frame in photo_frames(image, env, box):
                p.stdin.write(frame)
            p.stdin.close()
        except BrokenPipeError:
            pass
        err = p.stderr.read().decode('utf-8', 'replace'); p.wait()
        r = subprocess.CompletedProcess(args, p.returncode, '', err)
    if r.returncode or not tmp.exists():
        tmp.unlink(missing_ok=True)
        if not video.exists():
            clean.replace(video)
        return {'ok': False, 'error': 'Could not lay the avatar over the video: ' + (r.stderr or '')[-400:]}
    tmp.replace(video)
    return {'ok': True, 'video': str(video), 'without': str(clean), 'engine': s['engine']}


def undo(unit: Path) -> bool:
    unit = Path(unit).resolve(); d = read(unit); video = unit.parent / d['outputs']['video']
    clean = video.with_name(video.stem + '-no-avatar.mp4')
    if clean.exists():
        clean.replace(video); return True
    return False
