"""Evidence shots (#189): the official page captured with the renderer's own browser, the quoted words highlighted
exactly, the policy (official only, robots.txt, no login or paywall, personal data blurred) and the planner."""
import json
import shutil
import subprocess
import urllib.error
from pathlib import Path

import numpy as np
import pytest

from newsreel import check_edit, evidence, i18n, make, scenes, scenes_evidence, vision
from newsreel.util import ENGINE

FIX = Path(__file__).parent / 'fixtures' / 'evidence'
QUOTE = 'The A1 runs a model of eight billion parameters at forty tokens per second'
STORY = {'id': 'st1', 'title': 'Acme announces the A1 chip', 'summary': 'Acme introduced A1.', 'credit': 'Acme'}


@pytest.fixture(autouse=True)
def _english():
    i18n.use('en-US')
    yield
    scenes.USED.clear()


def _browser():
    if not (ENGINE / 'node_modules' / 'puppeteer-core').exists():
        return None
    exe = evidence.browser()
    try:  # a browser that cannot start here (the devcontainer lacks Chrome's system libraries) skips the real capture
        ok = exe and subprocess.run([exe, '--version'], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    return exe if ok else None


real = pytest.mark.skipif(_browser() is None or not shutil.which('node'), reason='needs the engine (puppeteer-core) and its Chrome')


def _url(name):
    return (FIX / name).resolve().as_uri()


# ------------------------------------------------------------------ the real capture (fixture pages, renderer's Chrome)
@real
def test_capture_highlights_exactly_the_quoted_words(tmp_path):
    sc, why = evidence.evidence_scene(_url('page.html'), tmp_path, 'st1', STORY, quote=QUOTE, local=True)
    assert sc, why
    assert sc['type'] == 'evidence' and sc['quote'] == QUOTE and sc['beat'] == 'interrupt' and sc['credit'] == 'Acme'
    assert len(sc['boxes']) == len(QUOTE.split())  # one box list per quoted word
    png = tmp_path / sc['image']
    a = vision.load_rgb(png); assert a is not None and list(a.shape[1::-1]) == sc['page_size']
    # the ink of the quoted line: from the first quoted word to the last, all inside the highlight's strokes
    strokes = scenes_evidence.lines(sc['boxes'])
    assert len(strokes) == 1  # one line in the fixture
    x, y, w, h = (int(v) for v in strokes[0])
    band = a[y:y + h].min(axis=2) < 110  # dark text pixels in the line's band
    cols = np.nonzero(band.any(axis=0))[0]
    inside = cols[(cols >= x - 3) & (cols <= x + w + 3)]
    assert inside.size and inside.min() <= x + 3 and inside.max() >= x + w - 4  # the strokes reach the first and last letters
    after = cols[cols > x + w + 3]
    assert after.size and after.min() > x + w + 4  # "while drawing" after the quote is not highlighted
    assert 'SCRIPT RAN' not in json.dumps(sc)  # the page's own script never ran


@real
def test_capture_blurs_personal_data(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, 'blur_list', lambda: ['Jane Doe'])
    raw = {}
    real_node = evidence._node

    def spy(job):
        got = real_node(job); raw.update(got); shutil.copy(job['out'], tmp_path / 'raw.png'); return got
    sc, why = evidence.evidence_scene(_url('page.html'), tmp_path, 'st1', STORY, quote=QUOTE, local=True, run=spy)
    assert sc, why
    assert len(raw['blur']) >= 2  # the e-mail address and the name on the blur list
    before, after = vision.load_rgb(tmp_path / 'raw.png'), vision.load_rgb(tmp_path / sc['image'])
    x, y, w, h = raw['blur'][0]
    assert np.abs(before[y:y + h, x:x + w].astype(int) - after[y:y + h, x:x + w].astype(int)).mean() > 5  # blurred
    qx, qy, qw, qh = sc['boxes'][0][0]
    assert (before[qy:qy + qh, qx:qx + qw] == after[qy:qy + qh, qx:qx + qw]).all()  # the quote is untouched


@real
@pytest.mark.parametrize('page,quote,reason', [
    ('page.html', 'A sentence that is not on this page at all', 'not on the page'),
    ('login.html', 'Sign in to read the announcement', 'login'),
    ('paywall.html', 'Subscribers read the whole announcement', 'paywall'),
])
def test_no_shot_without_the_text_or_behind_a_login(tmp_path, page, quote, reason):
    sc, why = evidence.evidence_scene(_url(page), tmp_path, 'st1', STORY, quote=quote, local=True)
    assert sc is None and reason in why
    assert not list((tmp_path / 'evidence').glob('*.png'))  # nothing kept


@real
def test_repository_page_element_by_selector(tmp_path):
    sc, why = evidence.evidence_scene(_url('repo.html'), tmp_path, 'st2', STORY, selectors=evidence.REPO_SELECTORS, local=True)
    assert sc, why
    assert sc['quote'].startswith('acme/a1-runtime') and len(sc['boxes']) == 1


# ------------------------------------------------------------------ the policy, without a browser
def _fake_run(words=((100, 300, 40, 20), (146, 300, 60, 20)), blur=()):
    def run(job):
        Path(job['out']).write_bytes(b'png')
        return {'ok': True, 'status': 200, 'final_url': job['url'], 'wh': [1280, 900], 'text': job['quote'],
                'words': [[list(w)] for w in words], 'blur': [list(b) for b in blur]}
    return run


def _no_robots(url):
    raise urllib.error.HTTPError(url, 404, 'not found', {}, None)


@pytest.fixture
def acme(monkeypatch):
    monkeypatch.setattr('newsreel.photos.official_domains', lambda: {'acme': {'acme.com'}})
    monkeypatch.setattr('newsreel.make._public_host', lambda url: None)
    monkeypatch.setattr(evidence, 'blur_list', lambda: [])


def test_an_outlets_page_is_never_captured(tmp_path, acme, capsys):
    calls = []
    sc, why = evidence.evidence_scene('https://technews.example/acme-a1', tmp_path, 'st1', STORY, quote='Acme A1 runs fast now here',
                                      get=_no_robots, run=lambda job: calls.append(job))
    assert sc is None and 'not the official site' in why and not calls


def test_robots_txt_is_respected(tmp_path, acme):
    calls = []
    get = lambda url: b'User-agent: *\nDisallow: /news/\n'  # noqa: E731
    sc, why = evidence.evidence_scene('https://www.acme.com/news/a1', tmp_path, 'st1', STORY, quote='Acme A1 runs fast now here',
                                      get=get, run=lambda job: calls.append(job))
    assert sc is None and 'robots.txt' in why and not calls
    ok, _ = evidence.robots_allowed('https://www.acme.com/about', get)
    assert ok


def test_an_official_page_gives_a_scene(tmp_path, acme):
    sc, why = evidence.evidence_scene('https://www.acme.com/news/a1', tmp_path, 'st1', STORY, quote='Acme A1 runs', get=_no_robots,
                                      run=_fake_run(words=((1, 1, 5, 5), (7, 1, 5, 5), (13, 1, 5, 5))))
    assert sc and not why and sc['credit'] == 'Acme' and sc['image'] == 'evidence/st1.png' and sc['material'] == 'browser'


def test_a_redirect_off_the_official_site_is_refused(tmp_path, acme):
    def run(job):
        Path(job['out']).write_bytes(b'png')
        return {'ok': True, 'final_url': 'https://technews.example/x', 'wh': [1280, 900], 'words': [[[1, 1, 2, 2]]], 'blur': []}
    sc, why = evidence.evidence_scene('https://www.acme.com/news/a1', tmp_path, 'st1', STORY, quote='Acme A1 runs', get=_no_robots, run=run)
    assert sc is None and 'not official' in why and not (tmp_path / 'evidence' / 'st1.png').exists()


@pytest.mark.parametrize('quote,blur,boxes', [
    ('Write to press@acme.com for the details today', [], ()),
    ('Jane Doe said the chip is ready now', ['Jane Doe'], ()),
    ('The chip is ready for everyone now', [], ((100, 300, 30, 20),)),  # a blurred box over the quoted words
])
def test_personal_data_is_never_highlighted(tmp_path, acme, monkeypatch, quote, blur, boxes):
    monkeypatch.setattr(evidence, 'blur_list', lambda: blur)
    sc, why = evidence.evidence_scene('https://www.acme.com/news/a1', tmp_path, 'st1', STORY, quote=quote, get=_no_robots,
                                      run=_fake_run(blur=boxes))
    assert sc is None and 'personal data' in why


def test_a_whole_article_is_not_a_quote(tmp_path, acme):
    sc, why = evidence.evidence_scene('https://www.acme.com/news/a1', tmp_path, 'st1', STORY, quote=' '.join(['word'] * 30),
                                      get=_no_robots, run=_fake_run())
    assert sc is None and 'passage' in why


def test_repository_page_is_official_for_its_own_story():
    repo = {'kind': 'repo', 'event_key': 'github:acme/a1-runtime:2026-12-18', 'title': 'a1-runtime'}
    assert evidence.official('https://github.com/acme/a1-runtime', repo) == 'GitHub'
    assert evidence.official('https://github.com/someone/else', repo) is None


# ------------------------------------------------------------------ which passage, which turn, where in the script
TURNS = [{'id': 't1', 'text': 'Acme made a chip.', 'story_ids': ['st1']},
         {'id': 't2', 'text': 'The A1 runs a model of eight billion parameters at forty tokens per second, Acme says.', 'story_ids': ['st1']},
         {'id': 't3', 'text': 'That is it for today.', 'story_ids': ['st1']}]
PAGE = ('Acme today introduced A1, its first chip designed for local models. Lorem ipsum dolor sit amet consectetur. '
        'The A1 runs a model of eight billion parameters at forty tokens per second while drawing under five watts.')


def test_the_key_fact_turn_gets_the_passage():
    quote, turn, score = evidence.key_sentence(PAGE, TURNS)
    assert turn == 't2' and quote.startswith('The A1 runs a model') and len(quote.split()) <= evidence.MAX_QUOTE_WORDS
    assert evidence.key_sentence('Nothing in common here at all, really nothing.', TURNS) is None


def _unit(tmp_path, stories, sources, turns=TURNS):
    unit = tmp_path / 'episode.json'
    unit.write_text(json.dumps({'stories': stories, 'sources': sources, 'script_turns': turns}), encoding='utf-8')
    return unit


def test_plan_places_one_shot_per_story_and_says_why_not(tmp_path, acme, capsys):
    (tmp_path / 'research').mkdir()
    (tmp_path / 'research' / 's1.txt').write_text('https://www.acme.com/news/a1\n\n' + PAGE, encoding='utf-8')
    stories = [{**STORY, 'source_ids': ['s1'], 'included': True},
               {'id': 'st2', 'title': 'Other news', 'source_ids': ['s2'], 'included': True}]
    sources = [{'id': 's1', 'url': 'https://www.acme.com/news/a1'}, {'id': 's2', 'url': 'https://technews.example/other'}]
    turns = TURNS + [{'id': 't4', 'text': 'Other news happened.', 'story_ids': ['st2']}]
    unit = _unit(tmp_path, stories, sources, turns)
    assert evidence.plan(unit, get=_no_robots, run=_fake_run(words=[(10 * k, 300, 8, 20) for k in range(20)])) == 1
    d = json.loads(unit.read_text(encoding='utf-8'))
    ev = d['stories'][0]['evidence']
    assert ev['turn'] == 't2' and ev['material'] == 'paper'
    out = capsys.readouterr().out
    assert 'evidence shot for Acme announces the A1 chip' in out
    assert 'no evidence shot for Other news: no official page' in out  # a plain line says why
    assert evidence.plan(unit, get=_no_robots, run=lambda job: 1 / 0) == 1  # checked once: not captured again


def test_plan_off_with_zero_per_story(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence, 'cfg', lambda k, d=None: 0 if k == 'video.evidence_per_story' else d)
    assert evidence.plan(_unit(tmp_path, [STORY], []), get=_no_robots, run=lambda job: 1 / 0) == 0


def _turns():
    return [{'id': 't1', 'text': 'Acme made a chip for local models today.', 'story_ids': ['st1']},
            {'id': 't2', 'text': 'The A1 runs a model of eight billion parameters at forty tokens per second, Acme says.', 'story_ids': ['st1']},
            {'id': 't3', 'text': 'It ships in March to developers around the world.', 'story_ids': ['st1']},
            {'id': 't4', 'text': 'That is all for today, see you tomorrow.', 'story_ids': ['st1']}]


EV = {'image': 'evidence/st1.png', 'page_size': [1280, 900], 'boxes': [[[1, 1, 2, 2]]], 'quote': 'x', 'credit': 'Acme',
      'page': 'https://www.acme.com/news/a1', 'material': 'paper', 'beat': 'interrupt'}


def test_auto_scenes_puts_the_evidence_on_the_key_fact_turn():
    out = make.auto_scenes(_turns(), 'Acme', evidence={'st1': {**EV, 'turn': 't2'}})
    kinds = [t['scenes'][-1]['type'] for t in out]
    assert kinds.count('evidence') == 1 and out[1]['scenes'][-1]['type'] == 'evidence'
    sc = out[1]['scenes'][-1]
    assert sc['beat'] == 'interrupt' and len(sc['on']) == 2 and sc['credit'] == 'Acme'
    assert make.auto_scenes(_turns(), 'Acme', evidence={'st1': {**EV, 'turn': 't4'}})[3]['scenes'][-1]['type'] == 'brand'  # never the sign-off


def test_the_repository_page_follows_the_terminal_shot():
    turns = [{'id': 't1', 'text': 'A new repository is trending today on the site.', 'story_ids': ['st2']},
             {'id': 't2', 'text': 'The address is on screen and the link is in the description.', 'story_ids': ['st2'],
              'scenes': [{'type': 'terminal', 'title': 'Repo', 'lines': [{'text': 'github.com/acme/a1-runtime'}], 'at': 'The', 'on': ['address']}]},
             {'id': 't3', 'text': 'It already has twelve thousand stars from developers everywhere.', 'story_ids': ['st2'],
              'scenes': [{'type': 'counter', 'title': 'Stars', 'to': '12 thousand', 'icon': 'lucide:star', 'name': 'x', 'label': 'y',
                          'at': 'It', 'on': ['twelve', 'stars']}]},
             {'id': 't4', 'text': 'That is all.', 'story_ids': ['st2']}]
    out = evidence.place(json.loads(json.dumps(turns)), {'st2': {**EV, 'after_address': 'github.com/acme/a1-runtime'}})
    assert out[1]['scenes'][-1]['type'] == 'terminal' and out[2]['scenes'][-1]['type'] == 'evidence'
    assert out[2]['scenes'][-1]['on'] == ['twelve', 'stars']


# ------------------------------------------------------------------ the scene itself, in the episode and the Short
@pytest.mark.parametrize('frame', [(1920, 1080), None])
def test_the_scene_scrolls_pushes_in_and_highlights_on_the_words(frame):
    s = {'type': 'evidence', 'src': 'assets/photos/st1.png', 'page_size': [1280, 900], 'quote': 'a b c d',
         'boxes': [[[100, 500, 40, 20]], [[146, 500, 40, 20]], [[192, 500, 40, 20]], [[100, 530, 60, 20]]],
         'credit': 'Acme', 'page': 'https://www.acme.com/news/a1', 'material': 'browser', 'marks': [2.0, 3.5]}
    if frame:
        s['_frame'] = frame
    js = scenes.Js(); js.family = 'grow'
    html = scenes_evidence.evidence('s1', s, .5, 6.0, js)
    assert html.count('class="evh"') == 2  # two lines -> two strokes
    assert 'acme.com' in html and 'Source: Acme' in html
    code = ''.join(js)
    first = code.index('#s1m0'); assert '2.000)' in code[first:first + 200]  # the highlight starts on the first action word
    (x0, y0, s0), (x1, y1, s1) = scenes_evidence.camera([1280, 900], [100, 500, 132, 50], (1320 if frame else 840, 606))
    assert s1 > s0 and y1 < 0  # pushed in and scrolled down to the passage
    assert scenes.USED >= {2.0, 3.5}


def test_the_episode_gives_the_page_the_whole_frame():
    sc = [{'type': 'evidence'}, {'type': 'counter'}]
    assert scenes.layouts(sc)[0]['layout'] == 'full'


def test_evidence_shots_may_hold_more_words_and_are_interrupt_beats():
    assert 'evidence' in check_edit.DEFAULTS['evidence_kinds']
    tl = check_edit.scene_timeline([{'type': 'evidence', 't': 0, 'title': 'A', 'beat': 'interrupt', 'quote': 'x y', 'material': 'paper',
                                     'page': 'https://a.b', 'page_size': [1, 2], 'boxes': [], 'marks': [1, 2]}], 5, 5)
    assert tl[0]['beat'] == 'interrupt' and tl[0]['words'] == 3  # title + the quote; not 'paper' nor 'interrupt'


# ------------------------------------------------------------------ charts and quotes from the dossier only
NUMS = [{'label': 'Tokens per second in 2024', 'value': '12', 'source_id': 's1', 'source': 'Acme'},
        {'label': 'Tokens per second in 2025', 'value': '25', 'source_id': 's1', 'source': 'Acme'},
        {'label': 'Tokens per second in 2026', 'value': '40', 'source_id': 's1', 'source': 'Acme'}]
CHART_TURNS = [{'id': 't1', 'text': 'Acme made a chip for local models today.', 'story_ids': ['st1']},
               {'id': 't2', 'text': 'Speed went from 12 to 25 and now 40 tokens per second, three years in a row.', 'story_ids': ['st1']},
               {'id': 't3', 'text': 'The price is 300 dollars against 500 dollars last year, says the company.', 'story_ids': ['st1']},
               {'id': 't4', 'text': 'That is all for today, see you tomorrow.', 'story_ids': ['st1']}]
TEXTS = {'t2': {'kind': 'linechart', 'labels': ['12', '25', '40']}, 't3': {'kind': 'bars', 'labels': ['300 dollars', '500 dollars']}}


def test_without_numbers_in_the_dossier_no_numeric_chart():
    out = make.auto_scenes(json.loads(json.dumps(CHART_TURNS)), 'Acme', TEXTS, facts={})
    assert not {x['type'] for t in out for x in t['scenes']} & set(make.CHARTS)


def test_charts_are_fed_the_dossier_numbers_with_their_source():
    out = make.auto_scenes(json.loads(json.dumps(CHART_TURNS)), 'Acme', TEXTS, facts={'st1': {'numbers': NUMS, 'quotes': []}})
    charts = [x for t in out for x in t['scenes'] if x['type'] in make.CHARTS]
    assert len(charts) == 1  # one chart per story's series
    c = charts[0]
    assert c['source'] == 'Acme' and [i['value'] for i in c['items']] == ['12', '25', '40']
    assert all(i['label'] for i in c['items'])
    js = scenes.Js(); js.family = 'unfold'
    assert 'Source: Acme' in scenes.SCENES[c['type']]('s1', {**c, 'marks': [1, 2, 3, 4]}, .5, 6, js)


def test_only_what_the_excerpts_hold_reaches_the_dossier():
    ex = {'s1': 'Acme said: "We built the fastest local chip." Speed rose from 1,300 to 2.600 tokens.'}
    got = make.verified_facts({'quotes': [{'text': 'We built the fastest local chip.', 'speaker': 'Acme CEO', 'source_id': 's1'},
                                          {'text': 'We are number one in the world', 'speaker': 'Acme', 'source_id': 's1'}],
                               'numbers': [{'label': 'before', 'value': '1300', 'source_id': 's1'},
                                           {'label': 'after', 'value': '2,600', 'source_id': 's1'},
                                           {'label': 'invented', 'value': '9,999', 'source_id': 's1'},
                                           {'label': 'other source', 'value': '1300', 'source_id': 's9'}]}, ex)
    assert [q['speaker'] for q in got['quotes']] == ['Acme CEO']
    assert [n['label'] for n in got['numbers']] == ['before', 'after']


def test_the_quote_card_takes_the_real_quote_and_speaker(monkeypatch):
    q = {'text': 'We built the fastest local chip', 'speaker': 'Jo Smith, Acme CEO', 'source': 'Acme', 'photo': 'images/jo.jpg'}
    sc = make.quote_scene(q, ['x'])
    assert sc['text'] == q['text'] and sc['name'].startswith('Jo Smith') and sc['image'] == 'images/jo.jpg'
    monkeypatch.setattr(scenes.ml, 'icon', lambda name, size=64, color='currentColor': '<svg></svg>')
    js = scenes.Js(); js.family = 'unfold'
    html = scenes.SCENES['quote']('s1', {**sc, 'src': 'assets/photos/jo.jpg', 'marks': [1.0]}, .5, 5, js)
    assert 'class="qph"' in html and 'Source: Acme' in html


def test_dossier_facts_none_without_a_dossier(tmp_path):
    unit = _unit(tmp_path, [STORY], [{'id': 's1', 'screen_label': 'Acme'}])
    assert make.dossier_facts(unit) is None
    (tmp_path / 'script').mkdir()
    (tmp_path / 'script' / 'dossier.json').write_text(json.dumps({'stories': {}, 'facts': {'st1': {'numbers': NUMS[:1], 'quotes': []}}}))
    assert make.dossier_facts(unit)['st1']['numbers'][0]['source'] == 'Acme'
