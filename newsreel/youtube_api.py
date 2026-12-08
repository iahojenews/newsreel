"""Publicação no YouTube pela YouTube Data API v3 (alternativa ao navegador).

Liga com `platforms.youtube.publish_via: "api"`. Precisa de um projeto no Google Cloud com a
YouTube Data API v3 ativada e um cliente OAuth do tipo "App para computador" (client_secret.json).
O token fica fora do repositório (`platforms.youtube.api.token`, padrão ~/.newsreel/).

O que a API faz: envio do vídeo, título, descrição, tags, categoria, idioma, "não é para crianças",
conteúdo sintético, agendamento (publishAt), notificação aos inscritos, miniatura (episódio),
legendas e playlists. O que a API não faz e fica em `distribution_pending` para o navegador:
teste A/B, tela final, fixar comentário e "Vídeo relacionado" dos Shorts.

Atenção: vídeos enviados por um projeto de API não verificado pelo YouTube (criado depois de
28/07/2020) ficam presos como privados até o projeto passar pela auditoria do YouTube.
"""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .manifest import load_unit, validate
from .util import cfg, read, write

SCOPES = ['https://www.googleapis.com/auth/youtube.upload', 'https://www.googleapis.com/auth/youtube.force-ssl']
CATEGORIES = {  # nome (como no Studio em pt-BR ou em inglês) -> ID da API
    'ciência e tecnologia': '28', 'science & technology': '28', 'educação': '27', 'education': '27',
    'notícias e política': '25', 'news & politics': '25', 'pessoas e blogs': '22', 'people & blogs': '22',
    'entretenimento': '24', 'entertainment': '24', 'instruções e estilo': '26', 'howto & style': '26'}
API_LIMITS = ('ab_test', 'end_screen', 'pinned_comment')


def category_id(name):
    name = str(name or '').strip()
    return name if name.isdigit() else CATEGORIES.get(name.casefold(), '28')


def publish_at(unit, ep, now=None):
    """Horário de publicação no fuso do canal; None se já passou (publica na hora)."""
    zone = ZoneInfo(cfg('channel.timezone'))
    day = date.fromisoformat(ep.get('publication_date') or ep['run_date'])
    if unit.get('format') == 'short':
        slots = cfg('schedule.publish_shorts_at') or ['12:00']
        slugs = [s.get('slug') for s in ep.get('shorts') or []]
        i = slugs.index(unit['slug']) if unit.get('slug') in slugs else 0
        hhmm = slots[min(i, len(slots) - 1)]
    else:
        hhmm = cfg('schedule.publish_episode_at')
    when = datetime.combine(day, time.fromisoformat(hhmm), zone)
    now = now or datetime.now(zone)
    return None if when <= now + timedelta(minutes=15) else when


def build_request(path: Path, privacy: str = 'schedule', now=None):
    """Monta o pedido sem tocar na rede (testável). privacy: schedule | private | public."""
    path = Path(path).resolve()
    unit, ep, _ = load_unit(path)
    short = unit.get('format') == 'short'
    folder = path.parent
    out = unit.get('outputs', {})
    yt = unit.get('youtube') or {}
    title = (unit.get('title') if short else yt.get('title')) or yt.get('title') or ''
    desc_file = folder / out.get('description', '_')
    description = desc_file.read_text(encoding='utf-8') if desc_file.is_file() else ''
    status = {'selfDeclaredMadeForKids': bool(cfg('platforms.youtube.made_for_kids', False)),
              'containsSyntheticMedia': bool(cfg('platforms.youtube.altered_content', True)),
              'embeddable': True}
    when = None
    if privacy == 'schedule':
        when = publish_at(unit, ep, now)
        if when:
            status.update(privacyStatus='private', publishAt=when.isoformat())
        else:
            status['privacyStatus'] = 'public'
    else:
        status['privacyStatus'] = privacy
    notify = bool(cfg('platforms.youtube.notify_shorts' if short else 'platforms.youtube.notify_episode'))
    pl = cfg('platforms.youtube.playlists') or {}
    playlists = list(pl.get('shorts') or []) + (list(pl.get('repo_short') or []) if short and unit.get('slug') == 'github' else []) \
        if short else list(pl.get('episode') or [])
    lang = (ep.get('language') or cfg('channel.language') or 'pt-BR')
    return {
        'unit': str(path), 'short': short,
        'body': {'snippet': {'title': title, 'description': description, 'tags': list(yt.get('tags') or []),
                             'categoryId': category_id(cfg('platforms.youtube.category')),
                             'defaultLanguage': lang, 'defaultAudioLanguage': lang},
                 'status': status},
        'notify': notify,
        'video': str(folder / out['video']),
        'thumbnail': None if short else str(folder / out['thumbnail']) if out.get('thumbnail') else None,
        'captions': str(folder / out['captions']) if out.get('captions') else None,
        'caption_language': lang, 'playlists': playlists,
        'scheduled_for': when.isoformat() if when else None,
    }


def _expand(p):
    return Path(str(p)).expanduser()


def credentials():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as e:
        raise SystemExit('Instale as bibliotecas da API: .venv/Scripts/pip install -r install/requirements-api.txt') from e
    secrets = _expand(cfg('platforms.youtube.api.client_secrets', '~/.newsreel/client_secret.json'))
    token = _expand(cfg('platforms.youtube.api.token', '~/.newsreel/youtube-token.json'))
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    elif not creds or not creds.valid:
        if not secrets.exists():
            raise SystemExit(f'Falta o cliente OAuth em {secrets} (ver references/publicacao-youtube.md §API).')
        creds = InstalledAppFlow.from_client_secrets_file(str(secrets), SCOPES).run_local_server(port=0)
    token.parent.mkdir(parents=True, exist_ok=True)
    token.write_text(creds.to_json(), encoding='utf-8')
    return creds


def client():
    from googleapiclient.discovery import build
    return build('youtube', 'v3', credentials=credentials(), cache_discovery=False)


def playlist_ids(yt, names):
    """Aceita ID (PL...) ou o título exato da playlist do canal."""
    want = [n for n in names if not str(n).startswith('PL')]
    ids = [n for n in names if str(n).startswith('PL')]
    if want:
        found, token = {}, None
        while True:
            r = yt.playlists().list(part='snippet', mine=True, maxResults=50, pageToken=token).execute()
            found.update({i['snippet']['title']: i['id'] for i in r.get('items', [])})
            token = r.get('nextPageToken')
            if not token: break
        missing = [n for n in want if n not in found]
        if missing: raise SystemExit(f'Playlist não encontrada no canal: {missing}')
        ids += [found[n] for n in want]
    return ids


def publish(path: Path, privacy: str | None = None, dry_run: bool = False):
    privacy = privacy or cfg('platforms.youtube.api.privacy', 'schedule')
    v = validate(path, release=True)
    if not v['ok']:
        return {'ok': False, 'stage': 'validate --release', 'errors': v['errors']}
    req = build_request(path, privacy)
    unit = read(Path(req['unit']))
    if (unit.get('youtube') or {}).get('video_id'):
        return {'ok': False, 'stage': 'duplicado', 'errors': [f'Já enviado: {unit["youtube"]["video_id"]}']}
    if dry_run:
        return {'ok': True, 'dry_run': True, 'request': req}
    from googleapiclient.http import MediaFileUpload
    yt = client()
    ins = yt.videos().insert(part='snippet,status', body=req['body'], notifySubscribers=req['notify'],
                             media_body=MediaFileUpload(req['video'], chunksize=8 * 1024 * 1024, resumable=True,
                                                        mimetype='video/mp4'))
    resp = None
    while resp is None:
        _, resp = ins.next_chunk()
    vid = resp['id']; done, pending = ['video'], []
    if req['thumbnail'] and Path(req['thumbnail']).is_file():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(req['thumbnail'], mimetype='image/png')).execute(); done.append('thumbnail')
        except Exception as e:  # canal sem verificação de telefone não pode trocar miniatura
            pending.append(f'thumbnail: {e}')
    if req['captions'] and Path(req['captions']).is_file():
        try:
            yt.captions().insert(part='snippet', body={'snippet': {'videoId': vid, 'language': req['caption_language'], 'name': '', 'isDraft': False}},
                                 media_body=MediaFileUpload(req['captions'], mimetype='application/octet-stream')).execute(); done.append('captions')
        except Exception as e:
            pending.append(f'captions: {e}')
    try:
        for pid in playlist_ids(yt, req['playlists']):
            yt.playlistItems().insert(part='snippet', body={'snippet': {'playlistId': pid, 'resourceId': {'kind': 'youtube#video', 'videoId': vid}}}).execute()
        if req['playlists']: done.append('playlists')
    except (Exception, SystemExit) as e:
        pending.append(f'playlists: {e}')
    pending += ['related_video'] if req['short'] else [p for p in API_LIMITS]
    url = f'https://www.youtube.com/{"shorts/" if req["short"] else "watch?v="}{vid}'
    ytm = unit.setdefault('youtube', {})
    ytm.update(video_id=vid, url=url, scheduled_for=req['scheduled_for'], published_via='api', privacy=req['body']['status']['privacyStatus'])
    dp = unit.setdefault('distribution_pending', [])
    dp += [f'youtube:{p}' for p in pending if f'youtube:{p}' not in dp]
    write(Path(req['unit']), unit)
    if req['short']:
        _, ep, ep_path = load_unit(Path(req['unit']))
        ep = read(ep_path)
        for s in ep.get('shorts') or []:
            if s.get('slug') == unit.get('slug'): s.update(video_id=vid, url=url)
        if not any(s.get('slug') == unit.get('slug') for s in ep.get('shorts') or []):
            ep.setdefault('shorts', []).append({'slug': unit.get('slug'), 'video_id': vid, 'url': url})
        write(ep_path, ep)
    return {'ok': True, 'video_id': vid, 'url': url, 'scheduled_for': req['scheduled_for'], 'done': done,
            'pending_in_browser': pending}


if __name__ == '__main__':
    import sys
    print(json.dumps(build_request(Path(sys.argv[1])), ensure_ascii=False, indent=2))
