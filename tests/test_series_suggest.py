"""Series (formats per day), the topic queue with series and links, and topic suggestions."""
from datetime import date
from unittest import mock

from newsreel import series, suggest, topics


def _cfg(values):
    return lambda key, default=None: values.get(key, default)


def test_series_of_the_day_and_brief(monkeypatch):
    rows = [{'id': 'diario', 'name': 'Diário', 'type': 'news-episode', 'days': ['monday']},
            {'id': 'explica', 'name': 'Explica', 'type': 'explainer', 'days': ['wednesday'], 'minutes': [8, 12], 'about': 'um tema a fundo'}]
    monkeypatch.setattr(series, 'cfg', _cfg({'series': rows}))
    p = series.plan(day=date(2026, 12, 16))  # a Wednesday
    assert p['series']['id'] == 'explica' and p['type'] == 'explainer' and p['minutes'] == [8, 12]
    b = series.brief({**p, 'topic': {'subject': 'Agentes', 'links': ['https://x']}})
    assert 'Explica' in b and 'Structure' in b and 'Agentes' in b and 'https://x' in b
    # a topic that names a series wins over the day
    assert series.plan({'subject': 's', 'series': 'diario'}, day=date(2026, 12, 16))['type'] == 'news-episode'
    assert series.plan(day=date(2026, 12, 17))['series'] is None  # Thursday: the default kind


def test_topics_keep_series_links_and_calendar(tmp_path, monkeypatch):
    monkeypatch.setattr(topics, 'data_dir', lambda: tmp_path)
    t = topics.add('Agentes de IA', 'notas', '2026-12-20', None, 'explica', ['https://a', ' '])['added']
    assert t['series'] == 'explica' and t['links'] == ['https://a']
    topics.update(t['id'], series='', links=['https://b'])
    got = topics.load()['topics'][0]
    assert 'series' not in got and got['links'] == ['https://b']
    assert list(topics.by_day('2026-12-01')) == ['2026-12-20']


def test_suggestions_score_filter_and_accept(tmp_path, monkeypatch):
    monkeypatch.setattr(suggest, 'data_dir', lambda: tmp_path); monkeypatch.setattr(topics, 'data_dir', lambda: tmp_path)
    monkeypatch.setattr(suggest, 'channel_words', lambda: {'gemini', 'agente', 'inteligência'})
    items = [{'title': 'Gemini ganha agente novo', 'url': 'https://n/1', 'origin': 'News', 'ts': None},
             {'title': 'Receita de bolo', 'url': 'https://n/2', 'origin': 'News', 'ts': None},
             {'title': 'Gemini ganha agente novo', 'url': 'https://n/3', 'origin': 'HN', 'ts': None}]
    out = suggest.suggest(collectors=[lambda: items])
    assert [o['url'] for o in out] == ['https://n/1']  # off-topic and repeated titles left out
    suggest.accept(out[0], series='explica')
    assert topics.load()['topics'][0]['links'] == ['https://n/1']
    assert suggest.suggest(collectors=[lambda: items]) == []  # already in the queue
    with mock.patch.object(suggest, '_get', side_effect=OSError('offline')):
        assert suggest.hacker_news() == [] and suggest.github_trending() == []
