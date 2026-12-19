"""Local vision on official media (#194): catalog licences, the visual pack plan, the cache, framing, privacy, depth
planes, shot picking and the scene looks. The models are never downloaded here: fakes stand in for them."""
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from newsreel import hardware, scenes, scenes_media, vision

GB = 1024 ** 3


# ------------------------------------------------------------------ catalog and installer
def test_every_catalog_entry_has_an_allowed_licence():
    cat = vision.catalog()
    assert vision.bad_licences(cat) == []
    for m in cat['models']:
        assert m['license'] in cat['license_allow'] and 'NC' not in m['license'].upper()
        assert {'id', 'task', 'version', 'size_mb', 'tier', 'source'} <= set(m)
    assert {m['task'] for m in cat['models']} >= {'faces', 'cutout', 'depth', 'shots'}
    # only the Small depth model; the CC-BY-NC sizes are recorded as excluded, never as a download
    assert [m['id'] for m in cat['models'] if m['task'] == 'depth'] == ['depth-anything-v2-small']
    assert any('CC-BY-NC' in x['license'] for x in cat['excluded'])


def test_plan_refuses_a_non_commercial_model():
    cat = vision.catalog()
    cat['models'].append({'id': 'depth-anything-v2-large', 'task': 'depth', 'license': 'CC-BY-NC-4.0', 'size_mb': 1300,
                          'tier': 'basic', 'url': 'https://x', 'file': 'x.onnx', 'runtime': []})
    with pytest.raises(SystemExit, match='depth-anything-v2-large'):
        vision.plan({'disk_free_bytes': 500 * GB, 'accelerator': 'cpu'}, cat)


def test_plan_follows_the_machine():
    low = vision.plan({'disk_free_bytes': 3 * GB, 'accelerator': 'cuda', 'vram_bytes': 24 * GB})
    assert low['tier'] == 'low-disk' and low['models'] == [] and low['skip']
    basic = vision.plan({'disk_free_bytes': 200 * GB, 'accelerator': 'cpu'})
    assert basic['tier'] == 'basic' and 'track' not in {m['task'] for m in basic['models']}
    assert any('onnxruntime' in p for p in basic['pip']) and not any('sam2' in p for p in basic['pip'])
    cap = vision.plan({'disk_free_bytes': 200 * GB, 'accelerator': 'cuda', 'vram_bytes': 8 * GB})
    assert 'track' in {m['task'] for m in cap['models']} and cap['total_mb'] > basic['total_mb']


def test_vision_tier():
    assert hardware.vision_tier({'disk_free_bytes': 2 * GB}) == 'low-disk'
    assert hardware.vision_tier({'disk_free_bytes': 90 * GB, 'accelerator': 'cpu'}) == 'basic'
    assert hardware.vision_tier({'disk_free_bytes': 90 * GB, 'accelerator': 'cuda', 'vram_bytes': 4 * GB}) == 'basic'
    assert hardware.vision_tier({'disk_free_bytes': 90 * GB, 'accelerator': 'mps'}) == 'capable'


def test_install_says_the_sizes_before_downloading(monkeypatch, tmp_path):
    monkeypatch.setattr(vision, 'models_dir', lambda: tmp_path)

    class R:
        headers = {'Content-Length': '2500000'}
        def __enter__(self): return self
        def __exit__(self, *a): return False
    asked = []
    lines = []
    r = vision.install({'disk_free_bytes': 200 * GB, 'accelerator': 'cpu'}, dry_run=True,
                       opener=lambda req, timeout=0: asked.append(getattr(req, 'method', 'GET')) or R(), say=lines.append)
    assert r['dry_run'] and set(asked) == {'HEAD'} and not list(tmp_path.iterdir())
    assert any('yunet' in x and '2.5 MB' in x for x in lines) and any('in all' in x for x in lines)


def test_doctor_lists_the_models_as_optional(monkeypatch, tmp_path):
    from newsreel import cli
    monkeypatch.setattr(vision, 'models_dir', lambda: tmp_path)
    r = cli.doctor()
    rows = [x for x in r['checks'] if x['item'].startswith('vision ')]
    assert len(rows) == len(vision.catalog()['models']) and all('MIT' in x['item'] or 'Apache' in x['item'] or 'BSD' in x['item'] for x in rows)


# ------------------------------------------------------------------ without the pack nothing changes
def test_without_the_pack_the_scenes_are_untouched(monkeypatch, tmp_path):
    monkeypatch.setattr(vision, 'models_dir', lambda: tmp_path / 'none')
    monkeypatch.setattr(vision, '_has_module', lambda name: False)
    sc = [{'type': 'photo', 'image': 'images/s1.jpg', 'src': 'assets/photos/s1.jpg', 'credit': 'X', 't': 0, 'marks': [1.0]},
          {'type': 'clip', 'video': 'images/s1-clip.mp4', 'src': 'assets/photos/s1-clip.mp4', 'credit': 'X', 't': 4, 'marks': [5.0]}]
    before = json.loads(json.dumps(sc))
    rep = vision.prepare(sc, tmp_path, lambda r: 'assets/photos/' + Path(r).name, 8)
    assert sc == before and rep['photos'] == 0
    js = scenes.Js()
    assert 'data-media-start="0"' in scenes_media.clip('s1', dict(sc[1], _frame=(1920, 1080)), 4, 8, js)
    assert 'id="s0im"' in scenes.photo('s0', sc[0], 0, 4, scenes.Js()) and 'pimb' in scenes.photo('s0', sc[0], 0, 4, scenes.Js())


# ------------------------------------------------------------------ fakes for the models
def _img(w=320, h=200):
    y, x = np.mgrid[0:h, 0:w]
    rgb = np.dstack([(x * 255 // w), (y * 255 // h), np.full_like(x, 90)]).astype(np.uint8)
    return rgb


@pytest.fixture
def fake_pack(monkeypatch, tmp_path):
    calls = {'faces': 0, 'cutout': 0, 'depth': 0, 'shots': 0}
    imgs = {}

    def faces(rgb, entry):
        calls['faces'] += 1
        h, w = rgb.shape[:2]
        return [{'x': w * .55, 'y': h * .2, 'w': w * .2, 'h': h * .3, 'score': .9},   # the subject
                {'x': w * .05, 'y': h * .6, 'w': w * .06, 'h': h * .08, 'score': .8}]  # a bystander

    def cut(rgb, entry):
        calls['cutout'] += 1
        h, w = rgb.shape[:2]; a = np.zeros((h, w), np.float32); a[h // 4:, w // 3:2 * w // 3] = 1
        return a

    def dep(rgb, entry):
        calls['depth'] += 1
        h, w = rgb.shape[:2]
        return np.tile(np.linspace(0, 1, w, dtype=np.float32), (h, 1))

    def shots(video, entry):
        calls['shots'] += 1
        return [{'start': 0, 'end': 1.2, 'faces': 0, 'flat': True}, {'start': 1.2, 'end': 1.4, 'faces': 1, 'flat': False},
                {'start': 1.4, 'end': 6.0, 'faces': 0, 'flat': False}, {'start': 6.0, 'end': 11.5, 'faces': 2, 'flat': False},
                {'start': 11.5, 'end': 15.0, 'faces': 1, 'flat': False}]
    monkeypatch.setattr(vision, 'BACKENDS', {'faces': faces, 'cutout': cut, 'depth': dep, 'shots': shots, 'track': lambda *a: None})
    monkeypatch.setattr(vision, 'ready', lambda task: {'id': f'fake-{task}', 'task': task})
    monkeypatch.setattr(vision, 'load_rgb', lambda p: imgs.get(Path(p).name, _img()))
    (tmp_path / 'images').mkdir()
    for name in ('s1.png', 's2.png', 's1-clip.mp4'):
        (tmp_path / 'images' / name).write_bytes(name.encode() * 50)
    return {'calls': calls, 'folder': tmp_path, 'imgs': imgs}


def test_each_answer_is_cached_next_to_the_file(fake_pack):
    f = fake_pack['folder'] / 'images' / 's1.png'
    assert len(vision.faces(f)) == 2 and len(vision.faces(f)) == 2
    assert fake_pack['calls']['faces'] == 1
    side = f.with_name('s1.png.vision.json')
    assert json.loads(side.read_text())['faces']['model'] == 'fake-faces'
    assert vision.cutout(f).name == 's1.cutout.png' and vision.cutout(f) and fake_pack['calls']['cutout'] == 1
    assert vision.depth(f).name == 's1.depth.png'
    f.write_bytes(b'another photo' * 40)  # a new file: answered again
    vision.faces(f)
    assert fake_pack['calls']['faces'] == 2


def test_a_failing_model_leaves_the_flat_look(fake_pack, monkeypatch):
    def boom(rgb, entry): raise RuntimeError('no')
    monkeypatch.setitem(vision.BACKENDS, 'faces', boom)
    assert vision.faces(fake_pack['folder'] / 'images' / 's1.png') is None


# ------------------------------------------------------------------ framing, privacy, depth, shots
FIXTURES = [((1920, 1080), [.82, .30, .10, .22]), ((1600, 900), [.02, .10, .12, .25]), ((1200, 1200), [.40, .05, .2, .2]),
            ((4000, 3000), [.70, .55, .08, .12]), ((900, 600), [.45, .4, .2, .3])]


@pytest.mark.parametrize('wh,face', FIXTURES)
@pytest.mark.parametrize('aspect', [9 / 16, 880 / 660, 1])
def test_vertical_crops_keep_the_face_whole(wh, face, aspect):
    x, y, w, h = vision.crop(wh, aspect, face)
    W, H = wh
    assert abs(w / h - aspect) < 1e-6 and 0 <= x and x + w <= W + 1e-6 and 0 <= y and y + h <= H + 1e-6
    fx, fy, fw, fh = face[0] * W, face[1] * H, face[2] * W, face[3] * H
    assert x <= fx and fx + fw <= x + w + 1e-6 and y <= fy and fy + fh <= y + h + 1e-6
    # the same crop as CSS: the face lands inside the shown frame
    pos = tuple(float(v[:-1]) for v in vision.object_position(wh, aspect, face).split())
    px, py, pw, ph = vision.placed(face, wh, (aspect * 1000, 1000), 'cover', pos)
    assert px >= -1e-6 and py >= -1e-6 and px + pw <= aspect * 1000 + 1e-3 and py + ph <= 1000 + 1e-3


def test_subjects_and_bystanders():
    big = {'x': 100, 'y': 50, 'w': 200, 'h': 200}; peer = {'x': 400, 'y': 60, 'w': 160, 'h': 170}; small = {'x': 10, 'y': 500, 'w': 30, 'h': 30}
    subj, by = vision.subjects([big, peer, small], (1000, 700))
    assert subj == [big, peer] and by == [small]
    subj, by = vision.subjects([small], (4000, 3000))  # a crowd behind a product: nobody is the subject
    assert subj == [] and by == [small]
    assert vision.focus([big, small], (1000, 700)) == [.1, 50 / 700, .2, 200 / 700]


def test_bystanders_are_blurred_in_the_copy_the_video_shows(fake_pack):
    f = fake_pack['folder'] / 'images' / 's1.png'
    noisy = (np.random.default_rng(1).random((200, 320, 3)) * 255).astype(np.uint8)
    fake_pack['imgs']['s1.png'] = noisy
    saved = {}
    orig = vision.save_png
    vision.save_png = lambda p, a: saved.setdefault(Path(p).name, np.asarray(a)) is not None and orig(p, a)
    try:
        out = vision.private(f)
    finally:
        vision.save_png = orig
    assert out.name == 's1.private.png'
    a = saved['s1.private.png']
    by = a[125:135, 18:30].astype(float); src = noisy[125:135, 18:30].astype(float)
    assert by.std() < src.std() * .6  # the bystander is blurred
    assert np.array_equal(a[50:100, 190:240], noisy[50:100, 190:240])  # the subject is untouched


def test_depth_planes():
    rgb = (np.random.default_rng(2).random((60, 120, 3)) * 255).astype(np.uint8)
    d = np.tile(np.linspace(0, 1, 120, dtype=np.float32), (60, 1))
    far, mid, near = vision.layers(rgb, d)
    assert far.shape == (60, 120, 3) and mid.shape == near.shape == (60, 120, 4)
    assert far[:, :20].std() < rgb[:, :20].std()          # the far side is out of focus
    assert near[:, -5:, 3].min() > 200 and near[:, :40, 3].max() == 0  # the near plane holds only what is near
    assert mid[:, :, 3].mean() > near[:, :, 3].mean()


def test_png_writer_reads_back(tmp_path):
    if not shutil.which('ffmpeg'):
        pytest.skip('ffmpeg not installed')
    a = _img(64, 40)
    p = vision.save_png(tmp_path / 'x.png', a)
    from newsreel import photos
    assert photos.size(p.read_bytes()) == (64, 40)
    assert np.array_equal(vision.load_rgb(p), a)  # OpenCV when installed, else ffmpeg


def test_a_clip_starts_on_a_shot_boundary():
    sh = [{'start': 0, 'end': 1.2, 'faces': 0, 'flat': True}, {'start': 1.2, 'end': 1.4, 'faces': 1},
          {'start': 1.4, 'end': 6.0, 'faces': 0}, {'start': 6.0, 'end': 11.5, 'faces': 2}, {'start': 11.5, 'end': 15.0, 'faces': 1}]
    assert vision.pick_start(sh, 4) == 6.0           # the title card and the flash are skipped, a face wins
    assert vision.pick_start(sh, 10) == 1.4          # a whole turn must fit before the clip ends
    assert vision.pick_start(sh, 20) == 0            # nothing fits: the first boundary
    assert vision.pick_start(None, 4) == 0
    assert vision.pick_start(sh, 4) in {s['start'] for s in sh}


# ------------------------------------------------------------------ the looks, through prepare
def test_prepare_gives_a_cutout_hero_then_depth(fake_pack, monkeypatch):
    monkeypatch.setattr(vision, 'private', lambda media, fs=None: None)  # no bystander in these photos
    folder = fake_pack['folder']
    brought = []
    sc = [{'type': 'photo', 'image': 'images/s1.png', 'src': 'assets/photos/s1.png', 'credit': 'Acme', 'title': 'The *new* phone', 't': 0, 'marks': [1.0]},
          {'type': 'counter', 't': 4, 'marks': [5.0]},
          {'type': 'photo', 'image': 'images/s2.png', 'src': 'assets/photos/s2.png', 'credit': 'Acme', 'title': 'Inside', 't': 8, 'marks': [9.0]},
          {'type': 'clip', 'video': 'images/s1-clip.mp4', 'src': 'assets/photos/s1-clip.mp4', 'credit': 'Acme', 't': 12, 'marks': [13.0]}]
    rep = vision.prepare(sc, folder, lambda r: brought.append(r) or 'assets/photos/' + Path(r).name, 16)
    assert sc[0]['_look'] == 'cutout' and sc[2]['_look'] == 'depth' and rep['cutout'] == 1 and rep['depth'] == 1
    assert sc[3]['_media_start'] == 6.0 and rep['clip_starts'] == [6.0]
    assert 'images/s1.cutout.png' in brought and 'images/s2.layer2.png' in brought
    html = scenes.photo('s0', dict(sc[0], _frame=(1920, 1080)), 0, 4, js := scenes.Js())
    assert 's1.cutout.png' in html and 'class="csh"' in html and 'cbk' in html and 'Acme' in html
    assert any('#s0co' in x for x in js)
    html = scenes.photo('s2', sc[2], 8, 12, js := scenes.Js())
    assert all(f's2.layer{k}.png' in html for k in range(3)) and sum('#s2l' in x for x in js) == 3
    clip = scenes_media.clip('s3', dict(sc[3], _frame=(1920, 1080)), 12, 16, scenes.Js())
    assert 'data-media-start="6"' in clip


def test_a_photo_with_a_bystander_keeps_its_blurred_copy_whole(fake_pack):
    sc = [{'type': 'photo', 'image': 'images/s1.png', 'src': 'assets/photos/s1.png', 'credit': 'Acme', 'title': 'X', 't': 0, 'marks': [1.0]}]
    vision.prepare(sc, fake_pack['folder'], lambda r: 'assets/photos/' + Path(r).name, 4)
    assert sc[0]['src'] == 'assets/photos/s1.private.png' and sc[0]['_look'] == 'focus' and '_cutout' not in sc[0]


def test_flat_look_can_be_asked_for(fake_pack, monkeypatch):
    monkeypatch.setattr(vision, 'private', lambda media, fs=None: None)
    sc = [{'type': 'photo', 'image': 'images/s1.png', 'src': 'x', 'credit': 'A', 'look': 'flat', 't': 0, 'marks': [1.0]}]
    vision.prepare(sc, fake_pack['folder'], lambda r: r, 4)
    assert sc[0].get('_look') == 'focus' and '_cutout' not in sc[0] and '_layers' not in sc[0]


def test_the_push_in_ends_on_the_face_in_the_short():
    s = {'type': 'photo', 'src': 'a.png', 'credit': 'A', 'marks': [1.0], '_look': 'focus', '_focus': [.8, .1, .1, .2], '_wh': [1920, 1080]}
    html = scenes.photo('s0', s, 0, 4, js := scenes.Js())
    assert 'object-fit:cover' in html and 'transform-origin' in html
    assert any('"scale": 1.14' in x for x in js)
    # the face stays clear of the credit line under the card and of the Short's captions (below the card)
    pos = tuple(float(v[:-1]) for v in vision.object_position((1920, 1080), 840 / 660, s['_focus']).split())
    fx, fy, fw, fh = vision.placed(s['_focus'], (1920, 1080), (840, 660), 'cover', pos)
    assert 0 <= fx and fx + fw <= 840 and 0 <= fy and fy + fh <= 660
