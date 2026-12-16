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
    'explainer': {'label': 'Explainer', 'script': 'explainer', 'minutes': [6, 12], 'chapters': 'required', 'shorts': [1, 2],
                  'video': '16:9', 'audio_feed': True, 'thumbnails': 'long-form', 'sources_required': True, 'topic_source': 'queue',
                  'structure': ['a question the viewer already has, answered in one sentence first', 'what it is, compared to something familiar',
                                'how it works, with one concrete case told step by step', 'what it is good for and what it is not',
                                'common mistakes and myths', 'what to do with it now']},
    'tutorial': {'label': 'Tutorial', 'script': 'tutorial', 'minutes': [5, 15], 'chapters': 'required', 'shorts': [1, 2],
                 'video': '16:9', 'audio_feed': False, 'thumbnails': 'long-form', 'sources_required': True, 'topic_source': 'queue',
                 'structure': ['the result the viewer will get, shown first', 'what is needed before starting (cost, account, device)',
                               'the steps in order, one action per step, with what the viewer should see after each',
                               'the two mistakes that most often stop people', 'how to check it worked', 'the next step']},
    'ranking': {'label': 'List or ranking', 'script': 'ranking', 'minutes': [5, 12], 'chapters': 'required', 'shorts': [1, 3],
                'video': '16:9', 'audio_feed': True, 'thumbnails': 'long-form', 'sources_required': True, 'topic_source': 'queue',
                'structure': ['the criterion of the list, said plainly', 'items from the last to the first, each with one fact and who it is for',
                              'a surprise or honorable mention', 'the winner and why', 'which one to pick for each kind of viewer']},
    'story': {'label': 'Story', 'script': 'story', 'minutes': [6, 15], 'chapters': 'optional', 'shorts': [1, 2],
              'video': '16:9', 'audio_feed': True, 'thumbnails': 'long-form', 'sources_required': True, 'topic_source': 'queue',
              'structure': ['open at the most tense moment', 'who the people are and what they wanted', 'the events in order, with dates',
                            'the turning point', 'how it ended and what it changed', 'the lesson, without moralizing']},
    'review': {'label': 'Review', 'script': 'review', 'minutes': [5, 12], 'chapters': 'required', 'shorts': [1, 2],
               'video': '16:9', 'audio_feed': True, 'thumbnails': 'long-form', 'sources_required': True, 'topic_source': 'queue',
               'structure': ['the verdict in one sentence', 'what it is, the price and where it is available', 'what it does well, with examples from the sources',
                             'what it does badly or is missing', 'how it compares with the main alternative', 'who should get it and who should not']},
    'curiosities': {'label': 'Curiosities', 'script': 'curiosities', 'minutes': [3, 8], 'chapters': 'optional', 'shorts': [2, 4],
                    'video': '16:9', 'audio_feed': True, 'thumbnails': 'long-form', 'sources_required': True, 'topic_source': 'queue',
                    'structure': ['the most surprising fact first', 'each curiosity: the fact, the source, why it is true',
                                  'one link between them', 'the one to tell a friend']},
    'text-post': {'label': 'Text post', 'script': 'article', 'minutes': [0, 0], 'chapters': 'optional', 'shorts': [0, 0],
                  'video': None, 'audio_feed': False, 'thumbnails': 'cover', 'sources_required': True, 'topic_source': 'beats+queue'},
}


TYPES['news-episode'].setdefault('structure', ['a verifiable hook in the first seconds', 'each story as a short story: what happened, '
                                              'how it works, why it matters here, what to do', 'a re-hook every 60 to 90 seconds',
                                              'a bridge to one next video'])
TYPES['long-form'].setdefault('structure', TYPES['long-form']['retention'])


def kind(override: str | None = None):
    k = override or cfg('content.type', 'news-episode')
    return k if k in TYPES else 'news-episode'


def pipeline(override: str | None = None):
    base = TYPES[kind(override)]
    return _merge(base, {} if override else (cfg('content.pipeline') or {}))


WORDS_PER_MINUTE = 140  # measured on the local voice, pauses between turns included


def target_minutes() -> float:
    """The episode length the owner chose (content.pipeline.minutes = [min, max]): the middle of the range."""
    lo, hi = pipeline().get('minutes') or [3, 8]
    return (lo + hi) / 2


def target_words() -> int:
    return int(target_minutes() * WORDS_PER_MINUTE)


def describe():
    return {'type': kind(), 'template': cfg('content.template'), 'pipeline': pipeline(), 'types': sorted(TYPES)}
