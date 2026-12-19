"""Local vision on the official photos and clips (#194): cutout, depth, faces and shots, each optional.

Four questions about a media file, each answered by a small open model that runs on this machine:

    faces(image)   [{x, y, w, h, score}] in the image's pixels                 YuNet (MIT), run by OpenCV
    cutout(image)  the subject on a transparent background (PNG next to it)  BEN2 (MIT), ONNX
    depth(image)   a depth map, nearer is brighter (PNG next to it)          Depth Anything V2 Small (Apache-2.0), ONNX
    shots(video)   [{start, end, faces, flat}] the clip's shots              PySceneDetect (BSD-3-Clause)

Each one returns None when its model or runtime is not installed: the scene then keeps today's flat look, and the
edition builds exactly as without this module. No model is imported at module load. Each answer is cached next to the
media file in the episode folder (`<file>.vision.json`, keyed by the file's SHA-1 and the model's id), so a model runs
once per media file before the build, never per frame during the render.

The models, their versions, licences and sizes are in newsreel/catalog/vision.json. A licence outside its
`license_allow` is never downloaded (plan() refuses it): Depth Anything V2 Base, Large and Giant are CC-BY-NC-4.0 and
are not in the catalog. SAM 2 (Apache-2.0) is an optional tier for machines hardware.vision_tier() rates `capable`.

Policy unchanged: only official media, with credit. A cutout or a depth move is still that photo; nothing here
generates imagery. Faces that are not the subject of the story (bystanders) are blurred in the copy the video shows
(private()).
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import struct
import subprocess
import time
import zlib
from importlib import resources
from pathlib import Path

import numpy as np

from .util import MODELS, cfg, tool

TASKS = ('faces', 'cutout', 'depth', 'shots', 'track')
VISION_MIN_FREE_GB = 10   # under this much free disk (the low-disk profile) the visual pack is skipped
CUTOUT_COVER = (.04, .85)  # a cutout is a hero only when the subject covers this share of the photo
SUBJECT_SHARE = .5         # a face at least half the area of the largest is a subject too
CROWD_AREA = .005          # the largest face under 0.5% of the photo: a crowd, everyone is a bystander


# ------------------------------------------------------------------ catalog and licences
def catalog() -> dict:
    return json.loads(resources.files('newsreel').joinpath('catalog', 'vision.json').read_text(encoding='utf-8'))


def bad_licences(cat: dict | None = None) -> list[str]:
    """Catalog entries (models and runtimes) whose licence is outside the allow-list: must be empty."""
    cat = cat or catalog(); allow = set(cat['license_allow'])
    out = [m['id'] for m in cat['models'] if m.get('license') not in allow]
    return out + [k for k, r in cat.get('runtimes', {}).items() if r.get('license') not in allow]


def models_dir() -> Path:
    return MODELS / 'vision'


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def present(entry: dict, cat: dict | None = None) -> bool:
    """The model's file is downloaded (when it has one) and its runtimes import."""
    cat = cat or catalog()
    if entry.get('file') and not (models_dir() / entry['file']).is_file():
        return False
    return all(_has_module(cat['runtimes'][r]['module']) for r in entry.get('runtime') or [])


def ready(task: str) -> dict | None:
    """The catalog entry that answers `task` on this machine, or None (not installed, or video.vision is false)."""
    if cfg('video.vision', True) is False:
        return None
    cat = catalog()
    return next((m for m in cat['models'] if m['task'] == task and present(m, cat)), None)


def status() -> list[dict]:
    """One row per model for `nr doctor` and `nr vision-status`: present or not, its licence and size."""
    cat = catalog()
    return [{'id': m['id'], 'task': m['task'], 'license': m['license'], 'size_mb': m['size_mb'], 'tier': m['tier'],
             'present': present(m, cat)} for m in cat['models']]


# ------------------------------------------------------------------ installer: the visual pack
def plan(hw: dict | None = None, cat: dict | None = None) -> dict:
    """What `setup-install vision` would download on this machine: the basic tier always, the capable tier (SAM 2)
    only where hardware.vision_tier() says `capable`, nothing on the low-disk profile. Refuses a licence outside the
    allow-list."""
    from . import hardware
    cat = cat or catalog(); hw = hw if hw is not None else hardware.detect()
    bad = bad_licences(cat)
    if bad:
        raise SystemExit(f'Not downloaded, licence outside the allow-list: {", ".join(bad)}')
    tier = hardware.vision_tier(hw)
    if tier == 'low-disk':
        return {'tier': tier, 'skip': f'less than {VISION_MIN_FREE_GB} GB free on disk: the visual pack is skipped', 'models': [],
                'pip': [], 'total_mb': 0}
    tiers = {'basic'} | ({'capable'} if tier == 'capable' else set())
    models = [m for m in cat['models'] if m['tier'] in tiers]
    runtimes = list(dict.fromkeys(r for m in models for r in m.get('runtime') or []))
    pip = [cat['runtimes'][r]['pip'] for r in runtimes]
    pip_mb = sum(cat['runtimes'][r]['size_mb'] for r in runtimes)
    return {'tier': tier, 'skip': None, 'models': [{k: m[k] for k in ('id', 'task', 'license', 'size_mb', 'url', 'file')} for m in models],
            'pip': pip, 'runtimes': runtimes, 'pip_mb': pip_mb, 'total_mb': round(sum(m['size_mb'] for m in models) + pip_mb, 1)}


def _head_size(url: str, opener=None) -> int | None:
    import urllib.request
    opener = opener or urllib.request.urlopen
    try:
        with opener(urllib.request.Request(url, method='HEAD'), timeout=20) as r:
            return int(r.headers.get('Content-Length') or 0) or None
    except Exception:  # noqa: BLE001 - the catalog's size is said instead
        return None


def install(hw: dict | None = None, dry_run=False, opener=None, run=None, say=print) -> dict:
    """The visual pack: says each download and its size first, then installs the runtimes (pip) and downloads the
    model files into models/vision/, with the SHA-256 of each recorded in models/vision/installed.json."""
    import sys
    import urllib.request
    p = plan(hw)
    if p['skip']:
        say(p['skip']); return {'ok': True, 'step': 'vision', **p}
    opener = opener or urllib.request.urlopen
    for m in p['models']:
        if m['url']:
            real = _head_size(m['url'], opener)
            m['size_mb'] = round(real / 1e6, 1) if real else m['size_mb']
        say(f"{m['id']} ({m['task']}, {m['license']}): {m['size_mb']} MB")
    p['total_mb'] = round(sum(m['size_mb'] for m in p['models']) + p['pip_mb'], 1)
    say(f"Python packages (about {p['pip_mb']} MB): {', '.join(p['pip'])}")
    say(f"About {p['total_mb']} MB in all")
    if dry_run:
        return {'ok': True, 'step': 'vision', 'dry_run': True, **p}
    from . import onboard
    (run or onboard._run)([sys.executable, '-m', 'pip', 'install', *p['pip']])
    d = models_dir(); d.mkdir(parents=True, exist_ok=True)
    rec_file = d / 'installed.json'
    rec = json.loads(rec_file.read_text(encoding='utf-8')) if rec_file.exists() else {}
    for m in p['models']:
        if not m['url'] or (d / m['file']).is_file():
            continue
        say(f"downloading {m['id']}")
        with opener(m['url'], timeout=600) as r:
            data = r.read()
        (d / m['file']).write_bytes(data)
        rec[m['id']] = {'file': m['file'], 'license': m['license'], 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    rec_file.write_text(json.dumps(rec, indent=2), encoding='utf-8')
    return {'ok': True, 'step': 'vision', **p}


# ------------------------------------------------------------------ images as arrays (no model needed)
def load_rgb(path: Path) -> np.ndarray | None:
    """H x W x 3 uint8 of an image: OpenCV when installed, else ffmpeg (always there)."""
    path = Path(path)
    if _has_module('cv2'):
        import cv2
        im = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if im is not None:
            return im[:, :, ::-1].copy()
    from .photos import size
    wh = size(path.read_bytes()[:65536]) or size(path.read_bytes())
    if not wh:
        return None
    r = subprocess.run([tool('ffmpeg'), '-v', 'error', '-i', str(path), '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                       capture_output=True)
    w, h = wh
    if r.returncode or len(r.stdout) != w * h * 3:
        return None
    return np.frombuffer(r.stdout, np.uint8).reshape(h, w, 3).copy()


def save_png(path: Path, a: np.ndarray) -> Path:
    """An 8-bit gray, RGB or RGBA PNG, written with the standard library."""
    a = np.ascontiguousarray(a.astype(np.uint8))
    if a.ndim == 2:
        a = a[:, :, None]
    h, w, c = a.shape
    kind = {1: 0, 3: 2, 4: 6}[c]
    raw = b''.join(b'\x00' + a[y].tobytes() for y in range(h))

    def chunk(tag, body):
        return struct.pack('>I', len(body)) + tag + body + struct.pack('>I', zlib.crc32(tag + body) & 0xFFFFFFFF)
    data = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, kind, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b'')
    Path(path).write_bytes(data)
    return Path(path)


def blur(a: np.ndarray, r: int) -> np.ndarray:
    """A Gaussian-like blur (three box passes) of radius r, with numpy only."""
    if r < 1:
        return a.copy()
    out = a.astype(np.float32)
    for axis in (0, 1):
        for _ in range(3):
            pad = [(0, 0)] * out.ndim; pad[axis] = (r + 1, r)
            c = np.cumsum(np.pad(out, pad, mode='edge'), axis=axis)
            hi = np.take(c, range(2 * r + 1, c.shape[axis]), axis=axis); lo = np.take(c, range(0, c.shape[axis] - 2 * r - 1), axis=axis)
            out = (hi - lo) / (2 * r + 1)
    return out


# ------------------------------------------------------------------ the cache next to the media file
def _sidecar(media: Path) -> Path:
    return media.with_name(media.name + '.vision.json')


def _sha1(media: Path) -> str:
    return hashlib.sha1(media.read_bytes()).hexdigest()


def _cached(media: Path, task: str, compute):
    """The cached answer of `task` for this file and the installed model, else compute(entry) once and keep it.
    None (and nothing cached) when the model is not installed."""
    entry = ready(task)
    if not entry or not media.is_file():
        return None
    side = _sidecar(media); sha = _sha1(media)
    data = json.loads(side.read_text(encoding='utf-8')) if side.exists() else {}
    if data.get('sha1') != sha:
        data = {'sha1': sha}
    hit = data.get(task)
    if hit and hit.get('model') == entry['id'] and (not hit.get('file') or (media.parent / hit['file']).is_file()):
        return hit
    t0 = time.perf_counter()
    try:
        value = compute(entry)
    except Exception as e:  # noqa: BLE001 - a model that fails leaves the flat look, never stops the edition
        print(f'[vision] {task} failed for {media.name}: {e}', flush=True)
        return None
    if value is None:
        return None
    hit = {'model': entry['id'], 'seconds': round(time.perf_counter() - t0, 3), **value}
    data[task] = hit
    side.write_text(json.dumps(data, indent=1), encoding='utf-8')
    return hit


# ------------------------------------------------------------------ the four questions
def faces(media) -> list[dict] | None:
    """Face boxes of a photo (a path: cached) or of a frame (an H x W x 3 array: not cached)."""
    if isinstance(media, np.ndarray):
        entry = ready('faces')
        return BACKENDS['faces'](media, entry) if entry else None
    media = Path(media)

    def run(entry):
        rgb = load_rgb(media)
        return None if rgb is None else {'faces': BACKENDS['faces'](rgb, entry), 'wh': [rgb.shape[1], rgb.shape[0]]}
    hit = _cached(media, 'faces', run)
    return None if hit is None else hit['faces']


def cutout(media) -> Path | None:
    """The subject of a photo on a transparent background (`<stem>.cutout.png` beside it), or None."""
    media = Path(media)

    def run(entry):
        rgb = load_rgb(media)
        if rgb is None:
            return None
        alpha = np.clip(BACKENDS['cutout'](rgb, entry), 0, 1)
        out = media.with_name(media.stem + '.cutout.png')
        save_png(out, np.dstack([rgb, (alpha * 255).round()]))
        ys, xs = np.nonzero(alpha > .5); h, w = alpha.shape
        bbox = [float(xs.min() / w), float(ys.min() / h), float((xs.max() - xs.min() + 1) / w), float((ys.max() - ys.min() + 1) / h)] if len(xs) else None
        return {'file': out.name, 'cover': round(float((alpha > .5).mean()), 4), 'bbox': bbox}
    hit = _cached(media, 'cutout', run)
    return None if hit is None else media.parent / hit['file']


def _cache(media) -> dict:
    side = _sidecar(Path(media))
    return json.loads(side.read_text(encoding='utf-8')) if side.exists() else {}


def cutout_info(media) -> dict | None:
    return _cache(media).get('cutout')


def depth(media) -> Path | None:
    """The photo's depth map, nearer is brighter (`<stem>.depth.png` beside it), or None."""
    media = Path(media)

    def run(entry):
        rgb = load_rgb(media)
        if rgb is None:
            return None
        d = BACKENDS['depth'](rgb, entry).astype(np.float32)
        d = (d - d.min()) / max(float(d.max() - d.min()), 1e-6)
        out = media.with_name(media.stem + '.depth.png')
        save_png(out, (d * 255).round())
        np.save(media.with_name(media.stem + '.depth.npy'), d.astype(np.float16))
        return {'file': out.name}
    hit = _cached(media, 'depth', run)
    return None if hit is None else media.parent / hit['file']


def shots(video) -> list[dict] | None:
    """The clip's shots [{start, end, faces, flat}] in seconds; flat marks a title card, a fade or a black frame."""
    video = Path(video)
    hit = _cached(video, 'shots', lambda entry: {'shots': BACKENDS['shots'](video, entry)})
    return None if hit is None else hit['shots']


# ------------------------------------------------------------------ what the answers are used for
def subjects(fs: list[dict], wh) -> tuple[list[dict], list[dict]]:
    """(subjects, bystanders): the largest face is the subject, with any face at least half its area; every other
    face is a bystander. When even the largest face is tiny (a crowd behind a product), all are bystanders."""
    if not fs:
        return [], []
    area = float(wh[0] * wh[1]); big = max(f['w'] * f['h'] for f in fs)
    if big < CROWD_AREA * area:
        return [], list(fs)
    subj = [f for f in fs if f['w'] * f['h'] >= SUBJECT_SHARE * big]
    return subj, [f for f in fs if f not in subj]


def focus(fs: list[dict] | None, wh) -> list[float] | None:
    """The box the framing keeps in view, normalized (x, y, w, h): all the subject faces together."""
    subj, _ = subjects(fs or [], wh)
    if not subj:
        return None
    x0 = min(f['x'] for f in subj); y0 = min(f['y'] for f in subj)
    x1 = max(f['x'] + f['w'] for f in subj); y1 = max(f['y'] + f['h'] for f in subj)
    W, H = wh
    return [max(x0, 0) / W, max(y0, 0) / H, (min(x1, W) - max(x0, 0)) / W, (min(y1, H) - max(y0, 0)) / H]


def private(media, fs: list[dict] | None = None) -> Path | None:
    """A copy of the photo with the bystanders' faces blurred (`<stem>.private.png`), or None when there is none."""
    media = Path(media)
    fs = faces(media) if fs is None else fs
    if not fs:
        return None
    rgb = load_rgb(media)
    if rgb is None:
        return None
    _, by = subjects(fs, (rgb.shape[1], rgb.shape[0]))
    if not by:
        return None
    out = rgb.astype(np.float32)
    for f in by:
        pad = int(max(f['w'], f['h']) * .25)
        x0, y0 = max(int(f['x']) - pad, 0), max(int(f['y']) - pad, 0)
        x1, y1 = min(int(f['x'] + f['w']) + pad, rgb.shape[1]), min(int(f['y'] + f['h']) + pad, rgb.shape[0])
        if x1 > x0 and y1 > y0:
            out[y0:y1, x0:x1] = blur(out[y0:y1, x0:x1], max(4, (x1 - x0) // 6))
    return save_png(media.with_name(media.stem + '.private.png'), out.round().clip(0, 255))


def layers(rgb: np.ndarray, d: np.ndarray, cuts=(.45, .75)) -> list[np.ndarray]:
    """Planes for a 2.5D move: the whole photo blurred by depth (far), then the sharp photo where it is nearer than
    each cut, with a soft edge. Stacked unmoved, they give the photo with its background out of focus."""
    h, w = d.shape
    r = max(2, w // 120)
    far = blur(rgb.astype(np.float32), r)
    sharp = rgb.astype(np.float32)
    k = np.clip(d, 0, 1)[:, :, None]
    base = (far * (1 - k) + sharp * k).round().clip(0, 255)
    out = [base.astype(np.uint8)]
    for c in cuts:
        a = np.clip((d - c) / .08 + .5, 0, 1)
        a = blur(a, max(1, w // 400))
        out.append(np.dstack([rgb, (a * 255).round().clip(0, 255)]).astype(np.uint8))
    return out


def depth_layers(media) -> list[Path] | None:
    """The PNG planes of depth parallax for a photo (`<stem>.layer<k>.png`), or None without the depth model."""
    media = Path(media)
    dp = depth(media)
    if dp is None:
        return None
    npy = media.with_name(media.stem + '.depth.npy')
    names = [media.with_name(f'{media.stem}.layer{k}.png') for k in range(3)]
    if all(n.is_file() and n.stat().st_mtime >= dp.stat().st_mtime for n in names):
        return names
    rgb = load_rgb(media)
    if rgb is None or not npy.is_file():
        return None
    d = np.load(npy).astype(np.float32)
    for n, a in zip(names, layers(rgb, d)):
        save_png(n, a)
    return names


def crop(wh, aspect: float, box: list[float] | None, keep_out_bottom: float = 0.) -> tuple[float, float, float, float]:
    """The largest crop of `aspect` (width / height) inside an image of size wh that keeps the normalized `box`
    (a face) fully in frame, centered on it where the edges allow; keep_out_bottom is a share of the crop's height
    (captions) the box should stay above. Returns (x, y, w, h) in pixels."""
    W, H = wh
    cw, ch = (W, W / aspect) if W / H < aspect else (H * aspect, H)
    if not box:
        return ((W - cw) / 2, (H - ch) / 2, cw, ch)
    bx, by, bw, bh = box[0] * W, box[1] * H, box[2] * W, box[3] * H
    x = min(max(bx + bw / 2 - cw / 2, 0), W - cw)
    y = min(max(by + bh / 2 - ch * (1 - keep_out_bottom) / 2, 0), H - ch)
    x = min(max(x, bx + bw - cw), bx) if bw <= cw else x  # fully inside when it fits
    y = min(max(y, by + bh - ch * (1 - keep_out_bottom)), by) if bh <= ch * (1 - keep_out_bottom) else y
    return (min(max(x, 0), W - cw), min(max(y, 0), H - ch), cw, ch)


def object_position(wh, aspect, box, keep_out_bottom=0.) -> str:
    """CSS object-position for `object-fit:cover` that shows crop()."""
    W, H = wh
    x, y, cw, ch = crop(wh, aspect, box, keep_out_bottom)
    px = 50 if W - cw < 1 else x / (W - cw) * 100
    py = 50 if H - ch < 1 else y / (H - ch) * 100
    return f'{px:.1f}% {py:.1f}%'


def placed(box, wh, frame, fit='contain', pos=(50., 50.)) -> tuple[float, float, float, float]:
    """Where a normalized box of an image of size wh lands, in pixels, inside an element of size frame shown with
    object-fit `fit` (contain or cover) and object-position pos (percent)."""
    W, H = wh; fw, fh = frame
    k = (min if fit == 'contain' else max)(fw / W, fh / H)
    ox = (fw - W * k) * pos[0] / 100; oy = (fh - H * k) * pos[1] / 100
    return (ox + box[0] * W * k, oy + box[1] * H * k, box[2] * W * k, box[3] * H * k)


def pick_start(sh: list[dict] | None, turn: float) -> float:
    """Where an official clip starts: on a shot boundary, the first shot with a face (else the first that is not a
    title card, a fade or a flash) from which a whole turn can play; 0 (the first boundary) when nothing fits."""
    if not sh:
        return 0.
    total = max(s['end'] for s in sh)
    ok = [s for s in sh if not s.get('flat') and s['end'] - s['start'] >= .5 and s['start'] + min(turn, total) <= total + .05]
    if not ok:
        return 0.
    best = min(ok, key=lambda s: (not s.get('faces'), s['start']))
    return round(float(best['start']), 3)


# ------------------------------------------------------------------ before the build
def prepare(scenes: list[dict], folder: Path, bring, speech: float | None = None) -> dict:
    """Runs the installed models on the media of the unit's scenes (once per file, cached) and marks each scene with
    what it found: `_look` (depth, cutout or focus), `_layers`, `_cutout`, `_focus`, `_wh`, `_media_start`, and a
    private copy as `src` when a bystander's face is blurred. Without the models, nothing changes."""
    rep = {'photos': 0, 'depth': 0, 'cutout': 0, 'faces': 0, 'blurred': 0, 'clips': 0, 'clip_starts': []}
    if cfg('video.vision', True) is False or not any(ready(t) for t in ('faces', 'cutout', 'depth', 'shots')):
        return rep
    folder = Path(folder)

    def rel(p: Path) -> str:
        return p.resolve().relative_to(folder.resolve()).as_posix()
    hero = False
    for i, s in enumerate(scenes):
        end = scenes[i + 1]['t'] if i + 1 < len(scenes) else (speech or s['t'] + 5)
        if s.get('image') and not s.get('video'):
            img = folder / s['image']; rep['photos'] += 1
            fs = faces(img); priv = None
            if fs is not None:
                rep['faces'] += len(fs)
                wh = _cache(img).get('faces', {}).get('wh')
                priv = private(img, fs)
                if priv:
                    s['src'] = bring(rel(priv)); rep['blurred'] += 1
                f = focus(fs, wh) if wh else None
                if f:
                    s['_focus'], s['_wh'] = f, wh
            # a photo with a blurred bystander keeps its blurred copy whole: its planes would show the face again
            if s['type'] != 'photo' or s.get('look') == 'flat' or priv:
                if s.get('_focus') and s['type'] == 'photo':
                    s['_look'] = 'focus'
                continue
            if s.get('look') in (None, 'cutout') and not hero:
                c = cutout(img); info = cutout_info(img)
                if c and info and CUTOUT_COVER[0] <= info.get('cover', 0) <= CUTOUT_COVER[1]:
                    s['_cutout'], s['_bbox'], s['_look'] = bring(rel(c)), info.get('bbox'), 'cutout'
                    s['_wh'] = s.get('_wh') or _wh(img)
                    hero = True; rep['cutout'] += 1
                    continue
            if s.get('look') in (None, 'depth'):
                ls = depth_layers(img)
                if ls:
                    s['_layers'], s['_look'] = [bring(rel(x)) for x in ls], 'depth'
                    s['_wh'] = s.get('_wh') or _wh(img); rep['depth'] += 1
                    continue
            if s.get('_focus'):
                s['_look'] = 'focus'
        if s.get('images'):
            out = []
            for x in s['images']:
                p = folder / x; priv = private(p) if ready('faces') else None
                rep['blurred'] += bool(priv); out.append(bring(rel(priv)) if priv else bring(x))
            s['srcs'] = out
        if s.get('video'):
            sh = shots(folder / s['video'])
            if sh is not None:
                s['_media_start'] = pick_start(sh, max(end - s['t'], .5)); rep['clips'] += 1; rep['clip_starts'].append(s['_media_start'])
    return rep


def _wh(img: Path):
    from .photos import size
    wh = size(Path(img).read_bytes())
    return list(wh) if wh else None


def analyze(unit: Path) -> dict:
    """`nr vision <unit>`: runs the models on every official photo and clip of the unit and reports what each found
    and how long it took (the per-file cost the docs quote)."""
    from .util import read
    unit = Path(unit).resolve(); d = read(unit); folder = unit.parent
    media = []
    for st in d.get('stories') or []:
        ph = st.get('photo') or {}
        media += [x for x in [ph.get('file'), *(ph.get('images') or []), ph.get('video')] if x]
    for t in d.get('script_turns') or []:
        for s in t.get('scenes') or []:
            media += [x for x in [s.get('image'), *(s.get('images') or []), s.get('video')] if x]
    rows = []
    for m in dict.fromkeys(media):
        p = folder / m
        if not p.is_file():
            continue
        if p.suffix.lower() in ('.mp4', '.webm', '.mov', '.m4v'):
            sh = shots(p); rows.append({'file': m, 'shots': None if sh is None else len(sh), 'start': pick_start(sh, 4.)})
            continue
        fs = faces(p); c = cutout(p); dl = depth_layers(p)
        cache = _cache(p)
        rows.append({'file': m, 'faces': None if fs is None else len(fs), 'cutout': bool(c), 'depth': bool(dl),
                     'blurred': bool(private(p, fs)) if fs else False,
                     'seconds': {k: v.get('seconds') for k, v in cache.items() if isinstance(v, dict)}})
    return {'models': status(), 'media': rows}


# ------------------------------------------------------------------ the model runners (imported only when used)
def _yunet(rgb: np.ndarray, entry: dict) -> list[dict]:
    import cv2
    h, w = rgb.shape[:2]
    det = cv2.FaceDetectorYN.create(str(models_dir() / entry['file']), '', (w, h), 0.7, 0.3, 5000)
    _, found = det.detect(np.ascontiguousarray(rgb[:, :, ::-1]))
    return [{'x': float(f[0]), 'y': float(f[1]), 'w': float(f[2]), 'h': float(f[3]), 'score': round(float(f[14]), 3)}
            for f in (found if found is not None else [])]


def _onnx(rgb: np.ndarray, entry: dict) -> np.ndarray:
    """Runs a single-input image model of the catalog; returns its first output resized to the photo, as float."""
    import cv2
    import onnxruntime as ort
    spec = entry['input']; n = spec['size']; h, w = rgb.shape[:2]
    x = cv2.resize(rgb, (n, n), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    x = ((x - np.array(spec['mean'], np.float32)) / np.array(spec['std'], np.float32)).transpose(2, 0, 1)[None]
    sess = ort.InferenceSession(str(models_dir() / entry['file']), providers=ort.get_available_providers())
    y = np.squeeze(sess.run(None, {sess.get_inputs()[0].name: x})[0]).astype(np.float32)
    return cv2.resize(y, (w, h), interpolation=cv2.INTER_CUBIC)


def _ben2(rgb, entry):
    y = _onnx(rgb, entry)
    return y if 0 <= y.min() and y.max() <= 1 else 1 / (1 + np.exp(-y))


def _depth_anything(rgb, entry):
    return _onnx(rgb, entry)  # relative inverse depth: larger is nearer


def _scenedetect(video: Path, entry: dict) -> list[dict]:
    import cv2
    from scenedetect import ContentDetector, detect
    found = [(a.get_seconds(), b.get_seconds()) for a, b in detect(str(video), ContentDetector())]
    cap = cv2.VideoCapture(str(video))
    if not found:
        n = cap.get(cv2.CAP_PROP_FRAME_COUNT); fps = cap.get(cv2.CAP_PROP_FPS) or 30
        found = [(0., n / fps)]
    out = []
    face_model = ready('faces')
    for a, b in found:
        cap.set(cv2.CAP_PROP_POS_MSEC, (a + b) / 2 * 1000)
        ok, frame = cap.read()
        rgb = frame[:, :, ::-1] if ok else None
        luma = rgb.mean(axis=2) if rgb is not None else None
        flat = bool(luma is None or luma.mean() < 20 or luma.std() < 12)
        n = len(_yunet(rgb, face_model)) if rgb is not None and face_model else 0
        out.append({'start': round(a, 3), 'end': round(b, 3), 'faces': n, 'flat': flat})
    cap.release()
    return out


def _sam2(*_a, **_k):  # the capable tier's tracker: catalogued and installed; the scenes that follow an object come later
    return None


BACKENDS = {'faces': _yunet, 'cutout': _ben2, 'depth': _depth_anything, 'shots': _scenedetect, 'track': _sam2}
