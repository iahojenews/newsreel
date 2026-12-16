"""Several channels, channel templates, the podcast feed and the article as a blog post."""
import zipfile
from pathlib import Path

import pytest

from newsreel import channels, config_model as cm, outputs, util
from newsreel.util import read, write


@pytest.fixture
def root(tmp_path, monkeypatch):
    (tmp_path / 'config').mkdir()
    (tmp_path / 'config' / 'channel.example.json').write_bytes(util.EXAMPLE.read_bytes())
    for mod in (util, channels):
        monkeypatch.setattr(mod, 'ROOT', tmp_path)
    monkeypatch.setattr(util, 'EXAMPLE', tmp_path / 'config' / 'channel.example.json')
    monkeypatch.setattr(util, 'CONFIG', tmp_path / 'config' / 'channel.json')
    monkeypatch.setattr(util, 'CHANNEL', None)
    monkeypatch.delenv('NEWSREEL_CHANNEL', raising=False)
    util.reload_config()
    yield tmp_path
    channels.use(None); util.reload_config()  # also drops NEWSREEL_CHANNEL, which later tests would inherit


def test_new_channel_keeps_its_own_brand(root):
    cm.save({'channel': {'name': 'Primeiro'}, 'platforms': {'youtube': {'enabled': True}}})
    name = channels.create('Receitas Rápidas', {'sources': []})
    assert name == 'receitas-rapidas' and channels.label(name) == 'Receitas Rápidas'
    channels.use(name)
    assert util.brand_rel('logo.svg') == 'channels/receitas-rapidas/brand/logo.svg'
    assert [c['label'] for c in channels.all_channels()] == ['Primeiro', 'Receitas Rápidas']


def test_template_round_trip_leaves_accounts_out(root):
    (root / 'brand').mkdir(); (root / 'brand' / 'logo.svg').write_text('<svg/>', encoding='utf-8')
    cm.save({'channel': {'name': 'Canal A'}, 'brand': {'logo': 'brand/logo.svg'}, 'platforms': {'youtube': {'enabled': True}}})
    zf = root / 't.zip'
    channels.export(zf)
    meta = channels.read_template(zf)
    assert 'platforms' not in meta['settings'] and meta['settings']['brand']['logo'] == 'brand/logo.svg'
    name = channels.import_new(zf, 'Canal B')
    saved = read(root / 'channels' / name / 'channel.json')
    assert saved['brand']['logo'] == f'channels/{name}/brand/logo.svg' and saved['channel']['name'] == 'Canal B'
    assert (root / 'channels' / name / 'brand' / 'logo.svg').read_text(encoding='utf-8') == '<svg/>'


def test_template_rejects_paths_outside(root, tmp_path):
    zf = tmp_path / 'bad.zip'
    with zipfile.ZipFile(zf, 'w') as z:
        z.writestr('template.json', '{"newsreel_template": 1, "settings": {}, "files": ["../evil.txt"]}')
        z.writestr('../evil.txt', 'x')
    assert channels.read_template(zf)['blobs'] == {}


def test_feed_lists_rendered_episodes(root, monkeypatch):
    ep = root / 'episodes' / '2026-12-16' / 'episode.json'
    write(ep, {'status': 'rendered', 'title': 'T', 'publication_date': '2026-12-16', 'duration_seconds': 600,
               'outputs': {'video': 'v.mp4', 'podcast_audio': 'v.m4a'}})
    (ep.parent / 'v.m4a').write_bytes(b'0' * 100)
    monkeypatch.setattr(outputs, 'cfg', lambda k, d=None: {'podcast.base_url': 'https://cdn.example/p/', 'channel.name': 'IA'}.get(k, d))
    r = outputs.feed(make_audio=False)
    xml = (Path(r['folder']) / 'feed.xml').read_text(encoding='utf-8')
    assert r['episodes'] == 1 and 'https://cdn.example/p/2026-12-16.m4a' in xml and 'length="100"' in xml


def test_blog_post_markdown(tmp_path):
    unit = tmp_path / 'ep' / 'episode.json'
    write(unit, {'title': 'Título', 'language': 'pt-BR', 'publication_date': '2026-12-16', 'outputs': {'video': 'v.mp4'},
                 'sources': [{'id': 's1', 'publisher': 'Tecnoblog', 'url': 'https://t.example/a'}],
                 'stories': [{'id': 'st1', 'source_ids': ['s1']}], 'legal_notice': 'Aviso.'})
    rel = outputs.blog_post(unit, {'subtitle': 'Sub', 'lead': ['Abre.'], 'closing': ['Fim.'],
                                   'sections': [{'story_id': 'st1', 'heading': 'Parte', 'paragraphs': ['P.'], 'takeaways': ['Leve.']}]})
    md = (unit.parent / rel).read_text(encoding='utf-8')
    assert md.startswith('---\ntitle: "Título"') and '## Parte' in md and '[Tecnoblog](https://t.example/a' in md and '*Aviso.*' in md
