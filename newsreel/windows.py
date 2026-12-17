"""Fixed measurement windows and the single-read rule.

A number means something only next to the age of the video when it was read. Every metric is read
at a fixed age (a window), once, and that reading is final:

- YouTube episode: 48 h and 7 days after publishing.
- YouTube Short: 24 h and 48 h (and 7 days for the weekly view).
- TikTok: 24 h and 48 h (and 7 days).

A reading counts for a window only if it was taken within the window's tolerance; otherwise it is
recorded as `off_window` and left out of comparisons. A window already read is never read again
(no overwriting with a "better" later number). Comparisons only put side by side readings of the
same window. See references/metrics.md §Measurement windows.
"""
from __future__ import annotations

from datetime import datetime, timedelta

WINDOWS = {
    'youtube_episode_48h': {'platform': 'youtube', 'format': 'episode', 'age_h': 48, 'tolerance_h': 6},
    'youtube_episode_7d': {'platform': 'youtube', 'format': 'episode', 'age_h': 168, 'tolerance_h': 12},
    'youtube_short_24h': {'platform': 'youtube', 'format': 'short', 'age_h': 24, 'tolerance_h': 4},
    'youtube_short_48h': {'platform': 'youtube', 'format': 'short', 'age_h': 48, 'tolerance_h': 6},
    'youtube_short_7d': {'platform': 'youtube', 'format': 'short', 'age_h': 168, 'tolerance_h': 12},
    'tiktok_24h': {'platform': 'tiktok', 'format': 'short', 'age_h': 24, 'tolerance_h': 4},
    'tiktok_48h': {'platform': 'tiktok', 'format': 'short', 'age_h': 48, 'tolerance_h': 6},
    'tiktok_7d': {'platform': 'tiktok', 'format': 'short', 'age_h': 168, 'tolerance_h': 12},
}


def windows_for(platform: str, fmt: str):
    return [k for k, w in WINDOWS.items() if w['platform'] == platform and w['format'] == fmt]


def age_hours(published_at: datetime, read_at: datetime):
    return (read_at - published_at).total_seconds() / 3600


def classify(platform: str, fmt: str, published_at: datetime, read_at: datetime):
    """The window this reading belongs to, or None (off window)."""
    age = age_hours(published_at, read_at)
    for k in windows_for(platform, fmt):
        w = WINDOWS[k]
        if abs(age - w['age_h']) <= w['tolerance_h']:
            return k
    return None


def due(platform: str, fmt: str, published_at: datetime, now: datetime, already_read=()):
    """Windows open now and not yet read (single-read rule), plus the next one to come."""
    open_now, upcoming = [], []
    for k in windows_for(platform, fmt):
        if k in already_read:
            continue
        w = WINDOWS[k]
        start = published_at + timedelta(hours=w['age_h'] - w['tolerance_h'])
        end = published_at + timedelta(hours=w['age_h'] + w['tolerance_h'])
        if start <= now <= end:
            open_now.append(k)
        elif now < start:
            upcoming.append((start, k))
    nxt = min(upcoming)[1] if upcoming else None
    return {'open': open_now, 'next': nxt, 'next_at': min(upcoming)[0].isoformat() if upcoming else None}


def comparable(readings):
    """Keeps one reading per (video, window): the first in-window one. Later duplicates are reported, not used."""
    kept, dropped = {}, []
    for r in sorted(readings, key=lambda r: r.get('read_at', '')):
        w = r.get('window')
        if not w or w not in WINDOWS:
            dropped.append({**r, 'why': 'off_window'}); continue
        key = (r.get('platform'), r.get('video'), w)
        if key in kept:
            dropped.append({**r, 'why': 'second_read'}); continue
        kept[key] = r
    return list(kept.values()), dropped
