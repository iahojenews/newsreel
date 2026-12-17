"""Cost and time per episode, results and next test, calendar, phone notices and approvals."""
import io
import json
from datetime import date

import pytest

from newsreel import ledger, notify, results, util
from newsreel.util import read, write


@pytest.fixture
def eps(tmp_path, monkeypatch):
    monkeypatch.setattr(util, 'ROOT', tmp_path); monkeypatch.setattr(results, 'ROOT', tmp_path); monkeypatch.setattr(notify, 'ROOT', tmp_path)
    monkeypatch.setattr(results, 'episodes_dir', lambda: tmp_path / 'episodes')
    monkeypatch.setattr(notify, 'data_dir', lambda: tmp_path / 'data')
    monkeypatch.setattr(ledger, 'ACTIVE', None); monkeypatch.setattr(ledger, '_pending', {}); monkeypatch.setattr(ledger, '_stage', [None, None])
    return tmp_path


def test_ledger_counts_calls_before_the_folder_and_review_apart(eps, monkeypatch):
    unit = eps / 'episodes' / '2026-12-16' / 'episode.json'; write(unit, {})
    ledger.charge(0.25, 'm1')
    clock = iter([0.0, 100.0, 160.0, 200.0])
    monkeypatch.setattr(ledger.time, 'monotonic', lambda: next(clock))
    ledger.stage('research'); ledger.start(unit); ledger.charge(0.5, 'm1')
    ledger.stage('script'); ledger.stage('review')
    s = ledger.summary(unit)
    assert s['usd'] == 0.75 and s['calls'] == 2 and s['stages'] == {'research': 100.0, 'script': 60.0}
    assert 'waiting_since' in read(unit.parent / 'cost' / 'ledger.json') and s['work_seconds'] == 160


def _ep(eps, day, **yt):
    write(eps / 'episodes' / day / 'episode.json', {'title': f'T {day}', 'publication_date': day, 'youtube': yt})


def test_rows_and_next_test(eps):
    for i, ctr in enumerate((1.2, 0.8, 1.5)):
        _ep(eps, f'2026-12-1{i}', video_id=f'v{i}', title=f'Ep {i}')
    readings = [{'platform': 'youtube', 'video': f'v{i}', 'window': 'yt_48h', 'read_at': '2026-12-15T10:00:00+00:00',
                 'metrics': {'views': 100, 'impressions': 2000, 'impressions_ctr': c, 'average_view_percentage': 30}}
                for i, c in enumerate((1.2, 0.8, 1.5))]
    rs = results.rows(readings)
    assert [r['edition'] for r in rs] == ['2026-12-12', '2026-12-11', '2026-12-10'] and rs[0]['youtube']['views'] == 100
    titles = [x['title'] for x in results.next_tests(rs)]
    assert titles[:2] == ['Test a new idea in the title and thumbnail', 'Test a shorter opening']
    assert results.next_tests([])[0]['title'] == 'Record the first numbers'


def test_calendar_marks_published_and_scheduled(eps, monkeypatch):
    _ep(eps, '2026-12-10', published_at='2026-12-10T09:00:00+00:00')
    _ep(eps, '2026-12-20', scheduled_for='2026-12-20T09:00:00+00:00')
    from newsreel import series, topics
    monkeypatch.setattr(topics, 'by_day', lambda start: {'2026-12-22': [{'subject': 'Agentes', 'id': 't1'}]})
    monkeypatch.setattr(series, 'of_day', lambda d: None)
    c = results.calendar(date(2026, 12, 1), 31)
    assert c['2026-12-10'][0]['kind'] == 'published' and c['2026-12-20'][0]['kind'] == 'scheduled'
    assert c['2026-12-22'][0] == {'kind': 'planned', 'title': 'Agentes', 'id': 't1'}


class _Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_phone_approval_round_trip(eps, monkeypatch):
    monkeypatch.setattr(notify, 'cfg', lambda k, d=None: {'notify': {'enabled': True, 'topic': 'nr-abc'}}.get(k, d))
    unit = eps / 'episodes' / '2026-12-16' / 'episode.json'; write(unit, {})
    sent = []
    r = notify.send('Waiting for your review of the script', '2026-12-16', unit=unit,
                    opener=lambda req, timeout: (sent.append(req), _Resp())[1])
    assert r['ok'] and sent[0].full_url == 'https://ntfy.sh/nr-abc'
    action = sent[0].headers['Actions']
    code = action.split('body=approve 2026-12-16 ')[1].split(',')[0]
    started = []
    lines = [{'event': 'message', 'id': 'x1', 'message': 'approve 2026-12-16 wrong'},
             {'event': 'message', 'id': 'x2', 'message': f'approve 2026-12-16 {code}'}]
    body = '\n'.join(json.dumps(x) for x in lines).encode()
    got = notify.poll(opener=lambda req, timeout: _Resp(body), start=started.append)
    assert [g['edition'] for g in got] == ['2026-12-16'] and started == [unit]
    assert read(eps / 'data' / 'approvals.json') == {'pending': {}, 'since': 'x2'}
    assert notify.poll(opener=lambda req, timeout: _Resp(body), start=started.append) == []


def test_notices_off_send_nothing(monkeypatch):
    monkeypatch.setattr(notify, 'cfg', lambda k, d=None: d)
    assert notify.send('x', opener=lambda *a, **k: pytest.fail('sent')) == {'ok': False, 'skipped': 'notices are off'}
