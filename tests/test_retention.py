"""Retention by shot (#192): the stored curve, its alignment with the edit, the per-feature table, the planner prior
and the editing experiments. All data is synthetic; nothing calls the network."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from newsreel import check_edit, metrics as mt, retention as rt
from newsreel import experiment_plans as plans
from newsreel import experiments as ex

PUB = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


def curve_with_drop(duration, drop_at=(40, 50), bump_at=None):
    """Loses 0.2 % per second, plus 10 points inside drop_at, plus a rise at bump_at."""
    pts = []
    for i in range(1, 101):
        t = i / 100 * duration
        w = 1 - 0.002 * t - (0.1 * min(1, max(0, (t - drop_at[0]) / (drop_at[1] - drop_at[0]))))
        if bump_at and bump_at[0] <= t:
            w += 0.03 if t <= bump_at[1] else 0.0
        pts.append([i / 100, round(w, 5)])
    return pts


TIMELINE = [
    {'t': 0.0, 'end': 10, 'type': 'teaser', 'title': 'Hook', 'words': 3, 'entrance': 'first', 'transition': None, 'marks': 2},
    {'t': 10.0, 'end': 40, 'type': 'chart', 'title': 'Prices', 'words': 8, 'entrance': 'push-in', 'transition': 'push', 'marks': 1},
    {'t': 40.0, 'end': 50, 'type': 'terminal', 'title': 'Log', 'words': 20, 'entrance': 'push-in', 'transition': 'cut', 'marks': 0},
    {'t': 50.0, 'end': 100, 'type': 'photo', 'title': 'Launch', 'words': 2, 'entrance': 'push-in', 'transition': 'push', 'marks': 0},
]


def shots(duration=100):
    return check_edit.shot_timeline([], duration, TIMELINE)


def test_align_names_the_drop_and_the_rewatch():
    al = rt.align(curve_with_drop(100, bump_at=(70, 72)), shots(), 100)
    by = {x['type']: x for x in al['shots']}
    assert by['terminal']['lost'] == pytest.approx(0.12, abs=0.01)
    assert by['terminal']['rel_slope'] < -1  # loses much faster than the video's average
    assert by['chart']['rel_slope'] > 0
    assert by['photo']['rewatch'] is True and by['chart']['rewatch'] is False
    assert by['terminal']['features']['text_load'] == '13+' and by['terminal']['features']['transition'] == 'cut'
    assert by['photo']['features']['evidence'] == 'yes' and by['teaser']['features']['section'] == 'opening'
    h = rt.highlights(al)
    assert h['drops'][0]['text'].startswith('lost 12.0% of viewers during the 10 s terminal shot "Log" at 0:40')
    assert len(h['holds']) == 3 and all(x['index'] != 0 for x in h['holds'])  # the opening is not a "hold"


def test_curve_helpers():
    assert rt.normalize([[0.5, 0.8], ['x', 1], [0.1, 0.9], [2, 1]]) == [[0.1, 0.9], [0.5, 0.8]]
    c = [[0.0, 1.0], [1.0, 0.0]]
    assert rt.at(c, 0.25) == pytest.approx(0.75)
    assert rt.clock(102) == '1:42' and rt.length_bucket(9) == '8 s+' and rt.words_bucket(None) == 'unknown'


def _videos(n, terminal_extra=0.1):
    out = []
    for k in range(n):
        al = rt.align(curve_with_drop(100, drop_at=(40, 50)), shots(), 100)
        out.append({'video': f'V{k}', 'shots': al['shots']})
    return out


def test_aggregate_says_not_enough_data_under_the_minimum():
    t = rt.aggregate(_videos(2))
    assert t['status'].startswith('not enough data')
    assert all(r['reading'] == 'not enough data' for rows in t['features'].values() for r in rows)
    assert {r['value'] for r in t['features']['kind']} == {'chart', 'terminal', 'photo'}  # opening left out


def test_aggregate_ranks_with_intervals_from_five_videos():
    vids = _videos(5)
    for k, v in enumerate(vids):  # a little noise so the intervals have width
        for x in v['shots']:
            x['rel_slope'] += 0.01 * k
    t = rt.aggregate(vids)
    assert t['status'] == 'ok'
    kinds = {r['value']: r for r in t['features']['kind']}
    assert kinds['terminal']['reading'] == 'loses viewers faster than average'
    assert kinds['terminal']['videos'] == 5 and kinds['terminal']['ci95'][1] < 0
    assert kinds['chart']['reading'] == 'holds better than average'
    assert t['features']['kind'][0]['value'] == 'chart'  # ranked best first
    sect = {r['value'] for r in t['features']['section']}
    assert 'opening' in sect


@pytest.fixture
def channel(tmp_path, monkeypatch):
    ed = tmp_path / 'episodes' / '2026-11-30'; (ed / 'video').mkdir(parents=True)
    (ed / 'episode.json').write_text(json.dumps({'format': 'episode', 'title': 'T', 'duration_seconds': 100, 'outputs': {'video': 'video/final.mp4'},
                                                 'youtube': {'video_id': 'EP1', 'scheduled_for': PUB.isoformat()}}))
    (ed / 'video' / 'scene-report.json').write_text(json.dumps({'duration': 100, 'timeline': TIMELINE}))
    for mod in (mt, rt):
        monkeypatch.setattr(mod, 'episodes_dir', lambda: tmp_path / 'episodes')
        monkeypatch.setattr(mod, 'data_dir', lambda: tmp_path / 'data')
    conf = {}
    monkeypatch.setattr(rt, 'cfg', lambda k, d=None: conf.get(k, d))
    return {'root': tmp_path, 'unit': ed / 'episode.json', 'conf': conf}


class FakeReports:
    def query(self, **kw):
        rows = curve_with_drop(100) if kw.get('dimensions') == 'elapsedVideoTimeRatio' else [[1000, 3000, 180, 45.5, 50, 7, 3, 12, 1]]
        return type('Q', (), {'execute': lambda self: {'rows': rows}})()


class FakeYT:
    def reports(self):
        return FakeReports()


def test_collect_stores_the_whole_curve_on_every_pull(channel):
    r = mt.collect(now=PUB + timedelta(hours=48), yt_client=FakeYT())
    assert r['ok'], r
    rows = rt.pulls('EP1')
    assert len(rows) == 1 and rows[0]['points'] == 100 and rows[0]['windows'] == ['youtube_episode_48h']
    mt.collect(now=PUB + timedelta(days=7), yt_client=FakeYT())
    assert len(rt.pulls('EP1')) == 2  # one line per pull, nothing overwritten
    assert 'retention_30s' in mt.readings()[0]['metrics']


def test_unit_report_writes_json_and_html_and_lists_planner_changes(channel):
    rt.store({'video': 'EP1', 'format': 'episode', 'published_at': PUB}, PUB + timedelta(hours=48), curve_with_drop(100))
    rt.write(rt.table_file(), {'formats': {'episode': {'status': 'ok', 'features': {'kind': [
        {'value': 'chart', 'videos': 6, 'shots': 9, 'n': 6, 'mean': 0.4, 'ci95': [0.1, 0.7], 'reading': 'holds better than average'},
        {'value': 'terminal', 'videos': 6, 'shots': 7, 'n': 6, 'mean': -0.8, 'ci95': [-1.2, -0.4], 'reading': 'loses viewers faster than average'}]}}}})
    r = rt.report(channel['unit'])
    assert r['ok'] and Path(r['report']).is_file() and Path(r['html']).is_file()
    assert 'terminal' in r['drops'][0]['text']
    assert r['planner']['mode'] == 'suggest' and r['planner']['effective'] == 'suggest'
    w = r['planner']['would_change']
    assert len(w) == 1 and w[0]['value'] == 'terminal' and w[0]['prefer'] == 'chart' and w[0]['applied'] is False
    html = Path(r['html']).read_text()
    assert '<polyline' in html and 'Steepest drops' in html and 'lost 12.0% of viewers' in html


def test_unit_report_without_a_curve_says_what_to_do(channel):
    r = rt.report(channel['unit'])
    assert not r['ok'] and 'metrics-collect' in r['error']


def test_report_all_and_apply_needs_the_gate(channel, tmp_path):
    rt.store({'video': 'EP1', 'format': 'episode', 'published_at': PUB}, PUB, curve_with_drop(100))
    t = rt.report_all()
    assert t['formats']['episode']['videos'] == 1 and t['formats']['episode']['status'].startswith('not enough data')
    channel['conf']['video.learn_from_retention'] = 'apply'
    pr = rt.planner_prior('episode')
    assert pr['mode'] == 'apply' and pr['effective'] == 'suggest' and 'gate' in pr['note']
    assert rt.weight({**pr, 'cap': [{'feature': 'kind', 'value': 'terminal'}]}, 'kind', 'terminal') == 1.0
    log = tmp_path / 'log.jsonl'
    log.write_text('\n'.join(json.dumps({'arm': a, 'propensity': .5, 'reward': r}) for a, r in [('a', .9), ('b', .1)] * 20))
    g = rt.promote(log, {'a': 1.0}, incumbent=0.2)
    assert g['promote'] is True
    pr = rt.planner_prior('episode')
    assert pr['effective'] == 'apply'
    assert rt.weight({**pr, 'cap': [{'feature': 'kind', 'value': 'terminal'}]}, 'kind', 'terminal') == 0.75
    rt.report_all()  # a new table (new date only): the hash ignores the date, so the gate still holds
    assert rt.planner_prior('episode')['effective'] == 'apply'
    channel['conf']['video.learn_from_retention'] = 'off'
    assert rt.planner_prior('episode')['effective'] == 'off'
    channel['conf']['video.learn_from_retention'] = 'always'
    with pytest.raises(SystemExit):
        rt.mode()


def test_failed_gate_keeps_suggest(channel, tmp_path):
    rt.store({'video': 'EP1', 'format': 'episode', 'published_at': PUB}, PUB, curve_with_drop(100))
    rt.report_all()
    channel['conf']['video.learn_from_retention'] = 'apply'
    log = tmp_path / 'log.jsonl'
    log.write_text('\n'.join(json.dumps({'arm': 'a', 'propensity': .5, 'reward': .1}) for _ in range(5)))
    assert rt.promote(log, {'a': 1.0}, incumbent=0.5)['promote'] is False
    assert rt.planner_prior('episode')['effective'] == 'suggest'


def test_shorts_viewed_vs_swiped_is_a_manual_metric():
    assert 'shorts_viewed_pct' in mt.DEFINITIONS['youtube']
    assert 'manual' in mt.DEFINITIONS['youtube']['shorts_viewed_pct']


def test_the_five_editing_experiments_are_registered():
    assert sorted(plans.EDIT_PLANS) == ['camera-vs-card-swap', 'captions-v2-vs-v1', 'cold-open-vs-logo-open',
                                        'short-loop-vs-end-card', 'short-progress-cue']
    for pid, p in plans.EDIT_PLANS.items():
        assert p['batch_days'] == 7 and p['stop_rule'] and p['decision_rule'] and p['secondary']
        assert p['metric'] == ('retention_30s' if p['unit'] == 'episode' else 'average_view_percentage')
        bad = [x for x in ex.problems(ex.parse_yaml(plans.prereg_text(p, '2026-01-01'))) if 'frozen' not in x and 'experiment-start' not in x]
        assert bad == [], (pid, bad)
        assert plans.plan(pid) is p
    assert plans.validate_unit('short-loop-vs-end-card', {'ending': {'style': 'loop'}}, 'treatment') == []
    assert plans.validate_unit('short-loop-vs-end-card', {'ending': {'style': 'end_card'}}, 'treatment')
    assert plans.schedule('captions-v2-vs-v1', '2026-01-05')[1]['variant'] == 'treatment'


def test_create_edit_plan(tmp_path):
    r = plans.create('cold-open-vs-logo-open', '2026-01-01', root=tmp_path)
    assert r['action'] == 'created' and r['metric'] == 'retention_30s'
