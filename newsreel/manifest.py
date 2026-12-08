"""Edição: datas, criação do manifesto, links com UTM, descrição e validação.

Uma "unidade" é o que vira um vídeo: o episódio (`<edição>/episode.json`, format=episode) ou um Short
(`<edição>/shorts/<slug>/short.json`, format=short). Os dois usam o mesmo formato de falas
(`script_turns`), então voz, conferência, legendas, cenas e render são os mesmos comandos.
"""
from __future__ import annotations

import hashlib
import math
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from .util import cfg, episodes_dir, probe, read, write

KINDS_DATED = ('news', 'repo', 'paper', 'tool')
EDITION_KINDS = ('diario', 'semana', 'explica', 'especial')


# ---------------- datas ----------------
def window(today: str, coverage: str | None = None):
    run = date.fromisoformat(today)
    target = date.fromisoformat(coverage) if coverage else run - timedelta(days=1)
    if target >= run:
        raise ValueError('A cobertura deve ser anterior ao dia da execução.')
    zone = ZoneInfo(cfg('channel.timezone'))
    return run, target, datetime.combine(target, time.min, zone), datetime.combine(target + timedelta(days=1), time.min, zone)


def resolve_today(now: datetime | None = None):
    """Rotina noturna: entre 12h e 23h59 a edição é a de amanhã; de madrugada, a de hoje."""
    now = now or datetime.now(ZoneInfo(cfg('channel.timezone')))
    return (now.date() + timedelta(days=1) if now.hour >= 12 else now.date()).isoformat()


def init_edition(today: str, coverage: str | None = None, kind: str = 'diario', suffix: str = ''):
    if kind not in EDITION_KINDS:
        raise ValueError(f'kind deve ser um de {EDITION_KINDS}')
    run, target, start, end = window(today, coverage)
    folder = episodes_dir() / (target.isoformat() + (f'-{suffix}' if suffix else ''))
    manifest = folder / 'episode.json'
    if manifest.exists():
        old = read(manifest)
        if old.get('coverage_date') != target.isoformat():
            raise ValueError('A pasta existente contém outra data de cobertura.')
        return {'action': 'resume', 'episode': str(manifest), 'status': old.get('status')}
    for part in ('research', 'script', 'audio', 'video', 'deliverables', 'shorts'):
        (folder / part).mkdir(parents=True, exist_ok=True)
    stem = f'{slug_channel()}-{target.isoformat()}' + (f'-{suffix}' if suffix else '')
    write(manifest, {
        'schema_version': 1, 'format': 'episode', 'status': 'initialized', 'edition_kind': kind,
        'timezone': cfg('channel.timezone'), 'language': cfg('channel.language'),
        'run_date': run.isoformat(), 'coverage_date': target.isoformat(), 'publication_date': run.isoformat(),
        'historical_reprocess': coverage is not None, 'window_start': start.isoformat(), 'window_end': end.isoformat(),
        'max_duration_seconds': cfg('editorial.max_duration_seconds'),
        'title': '', 'summary': '', 'description_intro': '',
        'sources': [], 'stories': [], 'script_turns': [], 'chapters': [],
        'legal_notice': cfg('editorial.legal_notice'),
        'youtube': {'title': '', 'title_variants': [], 'pinned_comment': '', 'end_screen': {'video_id': ''}, 'tags': []},
        'thumbnail': {'lines': [], 'support': '', 'icon': 'lucide:sparkles'}, 'thumbnail_variants': [],
        'shorts': [], 'performance_changes': [], 'distribution_pending': [],
        'qa': {k: {'status': 'pending', 'method': '', 'notes': ''}
               for k in ('fact_check', 'visual_review', 'audio_review', 'editorial_review')},
        'outputs': {'video': f'deliverables/{stem}.mp4', 'thumbnail': f'deliverables/{stem}-thumb-A.png',
                    'description': f'deliverables/{stem}-descricao.txt', 'captions': f'deliverables/{stem}.srt',
                    'qa': 'deliverables/QA.md', 'sources': 'sources.json'},
    })
    return {'action': 'created', 'episode': str(manifest), 'coverage_date': target.isoformat(),
            'window_start': start.isoformat(), 'window_end': end.isoformat()}


def init_short(episode: Path, slug: str, story_ids: list[str]):
    ep = read(episode)
    folder = episode.parent / 'shorts' / slug
    path = folder / 'short.json'
    if path.exists():
        return {'action': 'resume', 'short': str(path)}
    stem = Path(ep['outputs']['video']).stem + f'-short-{slug}'
    write(path, {
        'schema_version': 1, 'format': 'short', 'slug': slug, 'parent': '../../episode.json',
        'run_date': ep['run_date'], 'coverage_date': ep['coverage_date'], 'language': ep.get('language'),
        'title': '', 'caption': '', 'story_ids': story_ids, 'source_ids': [], 'script_turns': [],
        'legal_notice': '', 'tiktok': {}, 'youtube': {},
        'outputs': {'video': f'{stem}.mp4', 'cover': f'{stem}-capa.png', 'captions': f'{stem}.srt', 'description': f'{stem}-descricao.txt'},
    })
    return {'action': 'created', 'short': str(path)}


def slug_channel():
    from .util import slug
    return slug(cfg('channel.name'))


def load_unit(path: Path):
    """Manifesto da unidade + o do episódio (fontes e pautas vêm dele no caso do Short)."""
    path = Path(path).resolve()
    d = read(path)
    if d.get('format') == 'short':
        parent = (path.parent / d['parent']).resolve()
        return d, read(parent), parent
    return d, d, path


# ---------------- links ----------------
URL_RE = re.compile(r'https?://[^\s)\]>"]+')


def with_utm(url):
    src = cfg('links.utm_source')
    if not src:
        return url
    parts = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != 'utm_source'] + [('utm_source', src)]
    return urlunsplit(parts._replace(query=urlencode(q, safe='/:@')))


def is_short(url):
    dom = cfg('links.short_domain')
    return bool(dom) and urlsplit(url or '').netloc.lower() == dom.lower() and bool(urlsplit(url).path.strip('/'))


def link_problems(text):
    src = cfg('links.utm_source'); bad = []
    for url in URL_RE.findall(text):
        url = url.rstrip('.,;:')
        if is_short(url):
            continue
        if src and f'utm_source={src}' not in url:
            bad.append(f'{url} (sem utm_source={src})')
    return bad


def used_sources(ep):
    return list(dict.fromkeys(sid for s in ep['stories'] if s.get('included') for sid in s.get('source_ids', [])))


def links_pending(ep):
    srcs = {s['id']: s for s in ep['sources']}; out = []
    need_short = cfg('links.shortener', 'none') != 'none'
    for sid in used_sources(ep):
        s = srcs[sid]; target = with_utm(s['url'])
        ok = (not need_short) or (is_short(s.get('short_url')) and s.get('short_target') == target)
        out.append({'id': sid, 'destino': target, 'short_url': s.get('short_url'), 'ok': ok})
    return {'ok': all(o['ok'] for o in out), 'shortener': cfg('links.shortener'), 'links': out}


# ---------------- descrição ----------------
def stamp(seconds):
    total = int(seconds); h, rest = divmod(total, 3600); m, s = divmod(rest, 60)
    return f'{h:02d}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'


def source_link(s):
    return s.get('short_url') or with_utm(s['url'])


def description(path: Path):
    d, ep, _ = load_unit(path)
    srcs = {s['id']: s for s in ep['sources']}
    limit = cfg('links.description_max_chars', 2000)
    if d.get('format') == 'short':
        ids = d.get('source_ids') or list(dict.fromkeys(i for s in ep['stories'] if s['id'] in d['story_ids'] for i in s['source_ids']))
        text = [d.get('caption') or d.get('title', ''), '']
        text += [f'{srcs[i].get("description_label") or srcs[i]["publisher"]}: {source_link(srcs[i])}' for i in ids]
        if (ep.get('youtube') or {}).get('url'):
            text += ['', f'Episódio completo: {with_utm(ep["youtube"]["url"])}']
    else:
        if not ep.get('chapters') or ep['chapters'][0].get('start') != 0:
            raise ValueError('Defina capítulos com os tempos reais do vídeo, começando em zero.')
        text = [(ep.get('description_intro') or ep.get('summary', '')).strip(), '', 'Capítulos']
        text += [f'{stamp(c["start"])} {c["title"]}' for c in ep['chapters']]
        text += ['', 'Fontes'] + [f'{srcs[i].get("description_label") or srcs[i]["publisher"]}: {source_link(srcs[i])}' for i in used_sources(ep)]
        text += ['', ep['legal_notice']]
    body = '\n'.join(text).strip() + '\n'
    if len(body) > limit:
        raise ValueError(f'Descrição com {len(body)} caracteres; limite {limit}. Use rótulos curtos (description_label) e só as fontes que aparecem.')
    if '<' in body or '>' in body:
        raise ValueError('O YouTube não aceita < ou > na descrição.')
    out = path.parent / d['outputs']['description']; out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, encoding='utf-8')
    if d.get('format') != 'short':
        write(path.parent / d['outputs'].get('sources', 'sources.json'), d['sources'])
    return {'description': str(out), 'chars': len(body)}


# ---------------- validação ----------------
def http_url(v):
    p = urlsplit(v) if isinstance(v, str) else None
    return bool(p) and p.scheme in ('http', 'https') and bool(p.netloc) and not p.username


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate(path: Path, release=False):
    path = Path(path).resolve(); d, ep, ep_path = load_unit(path); folder = path.parent
    errors = []

    def err(code, msg):
        errors.append({'code': code, 'message': msg})

    finite = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    sources = {s.get('id'): s for s in ep.get('sources', [])}
    stories = {s.get('id'): s for s in ep.get('stories', [])}
    selected = {k: s for k, s in stories.items() if s.get('included')}
    cov = ep.get('coverage_date'); kind = ep.get('edition_kind', 'diario')

    # datas e apuração (sempre no episódio)
    try:
        run, target, begin, end = window(ep['run_date'], cov)
        if target != run - timedelta(days=1) and not ep.get('historical_reprocess') and kind == 'diario':
            raise ValueError('Cobertura anterior a ontem sem historical_reprocess.')
        if ep.get('window_start') != begin.isoformat() or ep.get('window_end') != end.isoformat():
            raise ValueError('Janela não corresponde ao dia civil de cobertura.')
    except (KeyError, ValueError, TypeError) as exc:
        err('dates', str(exc))
    for sid, s in sources.items():
        if not http_url(s.get('url')): err('source_url', f'URL inválida: {sid}')
        if not s.get('publisher') or not s.get('title') or not s.get('accessed_at'): err('source_metadata', f'Fonte sem título, publicador ou acesso: {sid}')
    if not any(s.get('kind') != 'context' for s in selected.values()):
        err('empty_edition', 'Nenhuma pauta elegível incluída.')
    for sid, s in selected.items():
        if not s.get('title') or not s.get('summary') or not s.get('selection_reason'): err('story_metadata', f'Pauta sem título, resumo ou motivo: {sid}')
        if not s.get('source_ids') or any(x not in sources for x in s['source_ids']): err('story_source', f'Pauta sem fontes válidas: {sid}')
        if not s.get('event_key'): err('event_key', f'Pauta sem event_key (necessário para o histórico): {sid}')
        k = s.get('kind')
        if k == 'context':
            if not s.get('anchor_story_ids') or any(a not in selected for a in s['anchor_story_ids']): err('context_anchor', f'Contexto sem pauta-âncora incluída: {sid}')
            continue
        if k == 'explainer':
            if kind == 'diario': err('story_kind', f'explainer só em edição semana, explica ou especial: {sid}')
            continue
        if k not in KINDS_DATED: err('story_kind', f'Tipo desconhecido: {sid}'); continue
        if s.get('event_date') != cov or s.get('date_status') != 'verified': err('event_date', f'Evento fora da cobertura ou data não verificada: {sid}')
        if s.get('event_at'):
            try:
                inst = datetime.fromisoformat(s['event_at'].replace('Z', '+00:00'))
                if inst.tzinfo is None or inst.astimezone(ZoneInfo(cfg('channel.timezone'))).date().isoformat() != cov: raise ValueError('fora do dia ou sem fuso')
            except (TypeError, ValueError) as exc:
                err('event_date', f'{sid}: event_at {exc}')
        ev = s.get('date_evidence') or {}
        if ev.get('source_id') not in s.get('source_ids', []) or not ev.get('explanation'): err('date_evidence', f'Sem evidência da data: {sid}')

    # falas
    turns = d.get('script_turns', [])
    ids = [t.get('id') for t in turns]
    if len(set(ids)) != len(ids) or not all(ids): err('turn_id', 'IDs de fala ausentes ou repetidos.')
    for t in turns:
        if not str(t.get('text', '')).strip(): err('turn_text', f'Fala vazia: {t.get("id")}')
        if any(x not in selected for x in t.get('story_ids', [])): err('turn_story', f'Fala usa pauta não incluída: {t.get("id")}')
        if any(x not in sources for x in t.get('source_ids', [])): err('turn_source', f'Fala cita fonte inexistente: {t.get("id")}')
        low = str(t.get('text', '')).casefold()
        for x in cfg('editorial.forbidden_closings', []):
            if x in low: err('closing_phrase', f'Frase de despedida proibida ("{x}"): {t.get("id")}')

    if not release:
        return {'ok': not errors, 'errors': errors}

    # ---- entrega ----
    audio = folder / 'audio'
    vc = audio / 'voice-check.json'; final = audio / 'final.wav'
    if not vc.exists(): err('voice_check', 'Falta audio/voice-check.json: rode "newsreel voice-check --fix".')
    else:
        rep = read(vc)
        if not rep.get('pass'): err('voice_check', f'Falas reprovadas na conferência da voz: {rep.get("failed")}')
        elif not final.exists() or rep.get('audio_sha256') != sha(final): err('voice_check', 'voice-check.json é de outro áudio; rode de novo.')
    for name, label in (('natural-speech.json', 'fala natural'),):
        f = folder / 'script' / name
        if not f.exists() or not read(f).get('ok'): err('speech', f'Conferência de {label} ausente ou reprovada (newsreel check-speech).')
    out = d.get('outputs', {})
    video = folder / out.get('video', '_')
    if not video.is_file(): err('output_missing', 'Vídeo ausente.')
    else:
        info = probe(video); dur = float(info['format']['duration'])
        v = next(s for s in info['streams'] if s['codec_type'] == 'video'); a = next((s for s in info['streams'] if s['codec_type'] == 'audio'), {})
        want = (1080, 1920) if d.get('format') == 'short' else (1920, 1080)
        if (v.get('width'), v.get('height')) != want or v.get('codec_name') != 'h264' or a.get('codec_name') != 'aac':
            err('video_format', f'Vídeo precisa ser {want[0]}x{want[1]} H.264/AAC.')
        if d.get('format') == 'short':
            lo, hi = cfg('shorts.min_seconds'), cfg('shorts.max_seconds') + 6
            if not lo <= dur <= hi: err('short_duration', f'Short com {dur:.1f}s; faixa {lo}–{hi}s.')
        elif dur > cfg('editorial.max_duration_seconds') + .5:
            err('video_duration', f'Vídeo com {dur:.0f}s; limite {cfg("editorial.max_duration_seconds")}s.')
        m = folder / 'video' / 'master.json'
        if not m.exists() or abs(read(m).get('output_lufs', 0) - read(m).get('target_lufs', -14)) > .5: err('master', 'Áudio sem master (newsreel render faz isso).')
    if d.get('format') == 'short':
        if not (folder / out.get('cover', '_')).is_file(): err('cover', 'Capa do Short ausente (newsreel cover).')
        desc = folder / out.get('description', '_')
        if desc.is_file():
            for p in link_problems(desc.read_text(encoding='utf-8')): err('description_link', p)
        else: err('output_missing', 'Descrição do Short ausente.')
        return {'ok': not errors, 'errors': errors}

    # só episódio
    if not turns or turns[-1].get('text', '').strip() != str(ep.get('legal_notice', '')).strip():
        err('legal', 'A última fala deve ser o aviso legal.')
    yt = ep.get('youtube') or {}
    lo, hi = cfg('editorial.title_chars')
    for t in [yt.get('title')] + list(yt.get('title_variants') or []):
        if not t or not lo <= len(t) <= hi: err('title_length', f'Título com {len(t or "")} caracteres (faixa {lo}–{hi}): {t!r}')
    if cfg('platforms.youtube.ab_test') == 'title_and_thumbnail':
        tv, th = yt.get('title_variants') or [], ep.get('thumbnail_variants') or []
        if len(tv) != 3 or len(set(tv)) != 3: err('ab_titles', 'Teste A/B: 3 títulos diferentes em youtube.title_variants.')
        hyps = [str(v.get('hypothesis', '')).strip().casefold() for v in th]
        if len(th) != 3 or not all(hyps) or len(set(hyps)) != 3: err('ab_thumbs', 'Teste A/B: 3 thumbnail_variants com hipóteses diferentes.')
        reg = folder / 'video' / 'thumbnail-variants.json'
        if not reg.exists(): err('ab_registry', 'Falta video/thumbnail-variants.json (newsreel thumbs).')
        else:
            for row in read(reg)['variants']:
                f = folder / row['file']
                if not f.is_file() or sha(f) != row['sha256']: err('ab_stale', f'Miniatura {row["id"]} ausente ou alterada; gere de novo.')
                if row['words'] > cfg('editorial.thumbnail_max_words'): err('ab_words', f'Miniatura {row["id"]} com {row["words"]} palavras.')
    for key in ('thumbnail', 'description', 'captions', 'qa', 'sources'):
        if not (folder / out.get(key, '_')).is_file(): err('output_missing', f'Saída ausente: {key}')
    desc = folder / out.get('description', '_')
    if desc.is_file():
        body = desc.read_text(encoding='utf-8')
        for sid in used_sources(ep):
            if source_link(sources[sid]) not in body: err('description_source', f'Descrição sem o link de {sid}')
        for p in link_problems(body): err('description_link', p)
    if kind == 'diario' and cfg('editorial.repo_segment'):
        dossier = folder / 'script' / 'depth.json'
        if not dossier.exists() or not read(dossier).get('ok'): err('depth', 'Conferência de profundidade ausente ou reprovada (newsreel check-depth).')
    ch = ep.get('chapters') or []
    if not ch or ch[0].get('start') != 0 or any(not finite(c.get('start')) for c in ch) or [c['start'] for c in ch] != sorted(c['start'] for c in ch):
        err('chapters', 'Capítulos precisam começar em zero e crescer.')
    for k in ('fact_check', 'visual_review', 'editorial_review'):
        q = ep.get('qa', {}).get(k, {})
        if q.get('status') != 'pass' or not q.get('method') or not q.get('notes'): err('qa_pending', f'Revisão pendente: qa.{k}')
    return {'ok': not errors, 'errors': errors}


def related_pending():
    """Shorts publicados sem 'Vídeo relacionado' apontando para o episódio da mesma edição."""
    pending = []
    for m in sorted(episodes_dir().glob('*/episode.json')):
        ep = read(m); eid = (ep.get('youtube') or {}).get('video_id')
        for s in ep.get('shorts') or []:
            if s.get('video_id') and (not eid or s.get('related_video') != eid):
                pending.append({'edition': m.parent.name, 'short': s['video_id'], 'episode': eid})
    return {'ok': not pending, 'pending': pending}
