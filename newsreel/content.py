"""Content types and their pipeline parameters (#92).

A channel declares what it makes in `content.type`; each type comes with the parameters the routine
and the checks follow (script shape, chapters, length, Shorts, video or audio). A channel can override
any of them in `content.pipeline`, for example a news channel with 10-minute episodes:

    "content": {"type": "news-episode", "pipeline": {"minutes": [6, 10]}}

`newsreel content-type` shows the resolved parameters; the routine reads them in step 1.
"""
from __future__ import annotations

from .util import _merge, cfg

TYPES = {
    'news-episode': {'label': 'Daily news episode', 'script': 'news', 'minutes': [3, 8], 'chapters': 'optional', 'shorts': [1, 3],
                     'video': '16:9', 'audio_feed': True, 'thumbnails': 'episode', 'sources_required': True, 'topic_source': 'beats+queue'},
    'long-form': {'label': 'Long-form video', 'script': 'long-form', 'minutes': [8, 25], 'chapters': 'required', 'shorts': [0, 2],
                  'video': '16:9', 'audio_feed': False, 'thumbnails': 'long-form', 'sources_required': True, 'topic_source': 'queue',
                  'retention': ['hook in 15 s', 'promise of the payoff', 'chapter every 2-4 min', 'pattern break each chapter', 'payoff and next video']},
    'podcast': {'label': 'Audio podcast', 'script': 'conversation', 'minutes': [10, 40], 'chapters': 'required', 'shorts': [0, 1],
                'video': 'cover', 'audio_feed': True, 'thumbnails': 'cover', 'sources_required': True, 'topic_source': 'queue'},
    'text-post': {'label': 'Text post', 'script': 'article', 'minutes': [0, 0], 'chapters': 'optional', 'shorts': [0, 0],
                  'video': None, 'audio_feed': False, 'thumbnails': 'cover', 'sources_required': True, 'topic_source': 'beats+queue'},
}


def kind():
    k = cfg('content.type', 'news-episode')
    return k if k in TYPES else 'news-episode'


def pipeline():
    return _merge(TYPES[kind()], cfg('content.pipeline') or {})


WORDS_PER_MINUTE = 140  # measured on the local voice, pauses between turns included


def target_minutes() -> float:
    """The episode length the owner chose (content.pipeline.minutes = [min, max]): the middle of the range."""
    lo, hi = pipeline().get('minutes') or [3, 8]
    return (lo + hi) / 2


def target_words() -> int:
    return int(target_minutes() * WORDS_PER_MINUTE)


def describe():
    return {'type': kind(), 'template': cfg('content.template'), 'pipeline': pipeline(), 'types': sorted(TYPES)}
