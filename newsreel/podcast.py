"""Podcast distribution check: did the episode reach the RSS feed and the podcast apps?

The episode is published on Substack (or another host that generates a podcast RSS feed). Apple
Podcasts, Spotify, Amazon Music and other apps read that feed on their own schedule, usually within
minutes to a few hours. `newsreel podcast-check <episode.json>`:
1. reads the feed (`platforms.substack.rss_url`) and finds the item by title,
2. checks the item has an audio/video enclosure, a date and the season/episode numbers,
3. asks Apple's public lookup API whether the episode is listed (`platforms.directories.apple_podcasts.id`),
4. asks the Podcast Index API whether the episode is listed ('platforms.directories.podcast_index.feed_id'; the API key comes from the PODCAST_INDEX_API_KEY environment variable, never from the repo),
5. lists the apps without a public API (Spotify, Amazon Music) as manual checks, with the show URL.
Writes the result to `podcast.check` in the manifest. No login, no token.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from .util import cfg, project_path, read, tool, write

ITUNES = '{http://www.itunes.com/dtds/podcast-1.0.dtd}'
UA = {'User-Agent': 'newsreel-podcast-check/0.2 (+https://github.com/iahojenews/newsreel)'}


def norm_title(t):
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', str(t or '').casefold())).strip()


def _get(get, url, headers=None):
    """Call an injected getter, with headers when it accepts them."""
    try:
        return get(url, headers)
    except TypeError:
        return get(url)


def podcast_index_auth():
    """Auth headers for the Podcast Index API, or None without credentials.

    The API refuses every request without both the key and the secret
    (the Authorization header is sha1(key + secret + date)). Both come from
    the environment, never from the repo: PODCAST_INDEX_API_KEY and
    PODCAST_INDEX_API_SECRET.
    """
    key = os.environ.get('PODCAST_INDEX_API_KEY')
    secret = os.environ.get('PODCAST_INDEX_API_SECRET')
    if not key or not secret:
        return None
    date = str(int(time.time()))
    # SHA-1 is not our choice: it is the request signature the Podcast Index API defines
    # (https://podcastindex-org.github.io/docs-api/#auth). It signs one request that
    # expires with X-Auth-Date; nothing is stored, so it is not password hashing. Any
    # other algorithm is refused by the API. (CodeQL py/weak-sensitive-data-hashing:
    # dismissed as a false positive for this reason.)
    signature = hashlib.sha1(f'{key}{secret}{date}'.encode(), usedforsecurity=False).hexdigest()
    return {'X-Auth-Date': date, 'X-Auth-Key': key, 'Authorization': signature}


def parse_podcast_index(data, title):
    """Was this episode title listed in a Podcast Index episodes reply?"""
    want = norm_title(title)
    items = data.get('items') or []
    hit = next((it for it in items if norm_title(it.get('title')) == want or (want and want in norm_title(it.get('title')))), None)
    return {'listed': bool(hit), 'url': (hit or {}).get('link') or (hit or {}).get('url'), 'checked_episodes': len(items)}


def parse_feed(xml_text: str):
    root = ET.fromstring(xml_text)
    items = []
    for it in root.iter('item'):
        enc = it.find('enclosure')
        date = it.findtext('pubDate')
        try:
            when = parsedate_to_datetime(date).astimezone(timezone.utc).isoformat() if date else None
        except (TypeError, ValueError):
            when = None
        items.append({'title': (it.findtext('title') or '').strip(), 'guid': it.findtext('guid'), 'link': it.findtext('link'),
                      'published': when,
                      'enclosure': dict(enc.attrib) if enc is not None else None,
                      'season': it.findtext(f'{ITUNES}season'), 'episode': it.findtext(f'{ITUNES}episode'),
                      'episode_type': it.findtext(f'{ITUNES}episodeType')})
    show = root.find('channel')
    return {'show': (show.findtext('title') if show is not None else '') or '', 'items': items}


def find_item(feed, title):
    want = norm_title(title)
    for it in feed['items']:
        if norm_title(it['title']) == want:
            return it
    for it in feed['items']:  # titles can get a prefix/suffix on the host
        if want and want in norm_title(it['title']):
            return it
    return None


def check_item(item, season=None, episode=None):
    problems = []
    if not item:
        return ['episode not in the feed yet (hosts can take a few minutes; scheduled posts appear only after publishing)']
    enc = item.get('enclosure') or {}
    if not enc.get('url'): problems.append('item has no enclosure (no audio/video file): apps will not list it')
    elif not str(enc.get('type', '')).startswith(('audio/', 'video/')): problems.append(f'enclosure type {enc.get("type")!r} is not audio or video')
    if not item.get('published'): problems.append('item has no pubDate')
    if season is not None and item.get('season') not in (None, str(season)): problems.append(f'season {item.get("season")} != {season}')
    if episode is not None and item.get('episode') not in (None, str(episode)): problems.append(f'episode {item.get("episode")} != {episode}')
    return problems


def parse_apple(data, title):
    want = norm_title(title)
    eps = [r for r in data.get('results', []) if r.get('wrapperType') == 'podcastEpisode' or r.get('kind') == 'podcast-episode']
    hit = next((r for r in eps if norm_title(r.get('trackName')) == want or (want and want in norm_title(r.get('trackName')))), None)
    return {'listed': bool(hit), 'url': (hit or {}).get('trackViewUrl'), 'checked_episodes': len(eps)}


def fetch(url, headers=None):
    h = dict(UA)
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
        return r.read().decode('utf-8', 'replace')


def check(manifest: Path, get=fetch):
    manifest = Path(manifest).resolve(); d = read(manifest)
    title = (d.get('youtube') or {}).get('title') or d.get('title')
    art = manifest.parent / 'deliverables' / (Path(d['outputs']['video']).stem + '-article.json')
    meta = read(art) if art.exists() else {}
    out = {'title': title, 'checked_at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'platforms': {}}
    rss = cfg('platforms.substack.rss_url')
    if rss:
        try:
            feed = parse_feed(get(rss)); item = find_item(feed, title)
            probs = check_item(item, meta.get('season'), meta.get('episode'))
            out['platforms']['rss'] = {'ok': not probs, 'feed': rss, 'item': item, 'problems': probs}
        except Exception as e:  # noqa: BLE001 - report, never crash the routine
            out['platforms']['rss'] = {'ok': False, 'feed': rss, 'problems': [f'could not read the feed: {e}']}
    else:
        out['platforms']['rss'] = {'ok': False, 'problems': ['set platforms.substack.rss_url (see docs/podcast.md)']}
    dirs = cfg('platforms.directories') or {}
    apple = dirs.get('apple_podcasts') or {}
    if apple.get('id'):
        try:
            data = json.loads(get(f'https://itunes.apple.com/lookup?id={apple["id"]}&media=podcast&entity=podcastEpisode&limit=50'))
            r = parse_apple(data, title); out['platforms']['apple_podcasts'] = {'ok': r['listed'], **r}
        except Exception as e:  # noqa: BLE001
            out['platforms']['apple_podcasts'] = {'ok': False, 'problems': [f'lookup failed: {e}']}
    pi = dirs.get('podcast_index') or {}
    if pi.get('feed_id'):
        auth = podcast_index_auth()
        if auth is None:
            out['platforms']['podcast_index'] = {'ok': False, 'problems': ['PODCAST_INDEX_API_KEY and PODCAST_INDEX_API_SECRET must both be set (see docs/podcast.md)']}
        else:
            try:
                data = json.loads(_get(get, f'https://api.podcastindex.org/api/1.0/episodes/byfeedid?id={pi["feed_id"]}&max=100', auth))
                r = parse_podcast_index(data, title)
                out['platforms']['podcast_index'] = {'ok': r['listed'], **r}
            except Exception as e:  # noqa: BLE001
                out['platforms']['podcast_index'] = {'ok': False, 'problems': [f'lookup failed: {e}']}
    for name in ('apple_podcasts', 'spotify', 'amazon_music'):
        if name not in out['platforms'] and (dirs.get(name) or {}).get('url'):
            out['platforms'][name] = {'ok': None, 'manual': True, 'url': dirs[name]['url'],
                                      'how': 'open the show page and look for the episode title (no public API)'}
    out['ok'] = all(p.get('ok') is not False for p in out['platforms'].values())
    d.setdefault('podcast', {})['check'] = out
    write(manifest, d)
    return out


def podcast_audio(episode, run=subprocess.run):
    """Write the audio-only podcast file from the episode video.

    episode is the episode manifest (episode.json). The source is the
    episode video in 'outputs.video'. Its audio is already mastered to
    -14 LUFS; it is only re-encoded to AAC 128k, with no filter, so the
    loudness stays the same. The result is recorded in 'outputs.podcast_audio'.
    """
    manifest = Path(episode).resolve()
    d = read(manifest)
    video = (d.get('outputs') or {}).get('video')
    if not video:
        raise SystemExit(f'no video in {episode}: run "newsreel render" first')
    src = manifest.parent / video
    if not src.exists():
        src = project_path(video)
    if not src.exists():
        raise SystemExit(f'episode video not found: {src}')
    dst = src.with_suffix('.m4a')
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        run([tool('ffmpeg'), '-y', '-i', str(src), '-vn', '-c:a', 'aac', '-b:a', '128k', str(dst)], check=True)
    except subprocess.CalledProcessError as e:
        raise SystemExit(f'ffmpeg failed for {src}: {e}')
    audio = f'deliverables/{dst.name}' if dst.parent.name == 'deliverables' else str(dst)
    d.setdefault('outputs', {})['podcast_audio'] = audio
    write(manifest, d)
    return {'episode': str(episode), 'audio': audio}
