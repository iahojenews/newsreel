"""newsreel: produção diária de episódio + Shorts de notícias com voz e vídeo gerados na máquina.

Uso: python -m newsreel <comando> [...]   (no ambiente .venv; veja `python -m newsreel -h`)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

from .util import CONFIG, ENGINE, FONTS, MODELS, ROOT, cfg, episodes_dir, project_path, read, tool, venv_python


def out(x, ok=True):
    print(json.dumps(x, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def doctor():
    rows = []
    def chk(name, okv, hint=''):
        rows.append(dict(item=name, ok=bool(okv), hint='' if okv else hint))
    chk('config/channel.json', CONFIG.exists(), 'copie config/channel.example.json e edite')
    for t in ('ffmpeg', 'ffprobe', 'node'):
        try: tool(t); chk(t, True)
        except FileNotFoundError: chk(t, False, 'rode install/install.ps1 ou install.sh')
    chk('.venv (vídeo, Whisper)', venv_python('.venv'), 'instalador cria')
    chk('.venv-tts (VoxCPM)', venv_python('.venv-tts'), 'instalador cria (precisa de ~8 GB de disco)')
    chk('engine/ HyperFrames', (ENGINE / 'node_modules/hyperframes/bin/hyperframes.mjs').exists(), 'cd engine && npm ci')
    chk('engine/ ícones', (ENGINE / 'node_modules/@iconify-json/lucide/icons.json').exists(), 'cd engine && npm ci')
    for f in ('display', 'body'):
        fam = cfg(f'brand.fonts.{f}'); chk(f'fonte {fam}', list(FONTS.glob(f'{fam}*.ttf')), f'coloque {fam}*.ttf em brand/fonts/')
    ref = cfg('voice.reference_wav')
    chk('referência de voz', not ref or project_path(ref).exists(), f'grave {ref} (ver references/voz.md) ou deixe vazio para voz sem clonagem')
    logo = project_path(cfg('brand.logo') or 'brand/logo.svg'); chk('logo', logo.exists(), 'sem logo, o nome do canal vira texto')
    chk('modelo VoxCPM local', (MODELS / 'voxcpm/config.json').exists(), 'opcional: baixado do Hugging Face no primeiro uso')
    return dict(ready=all(r['ok'] for r in rows if r['item'] not in ('logo', 'modelo VoxCPM local')), checks=rows)


def split_upload(file: Path, name: str, clean=False):
    """Partes de 9 MiB para enviar arquivos grandes pela extensão do navegador (limite de 10 MB por chamada)."""
    base = Path.home() / '.newsreel' / 'upload-parts' / name
    if clean: shutil.rmtree(base, ignore_errors=True); return {'removed': str(base)}
    shutil.rmtree(base, ignore_errors=True); base.mkdir(parents=True)
    h = hashlib.sha256(); parts = []
    with file.open('rb') as f:
        while chunk := f.read(9 * 1024 * 1024):
            h.update(chunk); p = base / f'part-{len(parts):03d}.bin'; p.write_bytes(chunk); parts.append(str(p))
    return dict(file=file.name, bytes=file.stat().st_size, sha256=h.hexdigest(), parts=parts)


def produce(unit: Path, draft=False, skip_tts=False):
    """Cadeia completa de uma unidade (episódio ou Short) depois do roteiro aprovado."""
    from . import audio, checks, scenes
    d = read(unit); steps = []
    for k in ('speech', 'voice-text'):
        r = checks.run(k, unit); steps.append({k: r['ok']})
        if not r['ok']: return dict(ok=False, steps=steps, stop=f'check-{k} reprovado', report=r)
    if d.get('format') != 'short' and d.get('edition_kind', 'diario') == 'diario' and cfg('editorial.repo_segment'):
        r = checks.run('depth', unit); steps.append({'depth': r['ok']})
        if not r['ok']: return dict(ok=False, steps=steps, stop='check-depth reprovado', report=r['reprova'])
    if not skip_tts: audio.run_tts(unit); steps.append({'tts': True})
    v = audio.voice_check(unit, fix=True); steps.append({'voice_check': v['pass_']})
    if not v['pass_']: return dict(ok=False, steps=steps, stop='voz reprovada: reescreva o começo das falas', voice=v)
    if d.get('format') == 'short':
        secs = read(unit)['duration_seconds']
        if not cfg('shorts.min_seconds') - 1 <= secs <= cfg('shorts.max_seconds'):
            return dict(ok=False, steps=steps, stop=f'narração do Short com {secs:.0f}s (faixa {cfg("shorts.min_seconds")}–{cfg("shorts.max_seconds")}s)')
    steps.append({'captions': audio.captions(unit)})
    project, rep = scenes.build(unit); steps.append({'build': rep})
    steps.append({'render': scenes.render(unit, draft)})
    return dict(ok=True, steps=steps, note='Confira quadros do MP4 e o campo "heard" de audio/voice-check.json antes de publicar.')


FREE_FONTS = {'Sora': 'ofl/sora/Sora%5Bwght%5D.ttf', 'Manrope': 'ofl/manrope/Manrope%5Bwght%5D.ttf'}


def ensure_fonts():
    """Baixa as fontes livres padrão (OFL, Google Fonts) se faltarem."""
    import urllib.request
    FONTS.mkdir(parents=True, exist_ok=True)
    for fam in {cfg('brand.fonts.display'), cfg('brand.fonts.body')}:
        if fam in FREE_FONTS and not list(FONTS.glob(f'{fam}*.ttf')):
            base = 'https://github.com/google/fonts/raw/main/' + FREE_FONTS[fam]
            urllib.request.urlretrieve(base, FONTS / f'{fam}.ttf')
            urllib.request.urlretrieve(base.rsplit('/', 1)[0] + '/OFL.txt', FONTS / f'{fam}-OFL.txt')


def demo(draft=False):
    """Short real com a narração pronta: testa cenas e render sem baixar o modelo de voz."""
    import shutil
    from . import scenes
    ensure_fonts()
    src = ROOT / 'examples' / 'openui'; dst = episodes_dir() / 'demo-openui'
    if not dst.exists(): shutil.copytree(src, dst)
    unit = dst / 'shorts' / 'github' / 'short.json'
    _, rep = scenes.build(unit)
    r = scenes.render(unit, draft)
    return dict(ok=True, video=r['video'], build=rep, master=r,
                next='Abra o MP4. Para produzir com a sua voz: references/01-instalacao.md §Teste.')


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8')
    p = argparse.ArgumentParser(prog='newsreel', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('doctor', help='confere instalação e configuração')
    a = sub.add_parser('demo', help='renderiza um Short real de exemplo (sem modelo de voz)'); a.add_argument('--draft', action='store_true')
    a = sub.add_parser('init', help='cria (ou retoma) a edição'); a.add_argument('--today', help='AAAA-MM-DD; padrão: regra da rotina noturna')
    a.add_argument('--coverage'); a.add_argument('--kind', default='diario'); a.add_argument('--suffix', default='')
    a = sub.add_parser('short-init', help='cria o manifesto de um Short'); a.add_argument('--episode', type=Path, required=True); a.add_argument('--slug', required=True); a.add_argument('--stories', nargs='+', required=True)
    for name, h in (('history', 'compara as pautas com as edições anteriores'), ('links', 'destinos com UTM para encurtar'),
                    ('check-speech', 'fala natural'), ('check-voice-text', 'texto da voz'), ('check-depth', 'profundidade e dossiê'),
                    ('tts', 'sintetiza a voz'), ('captions', 'legendas alinhadas'), ('build', 'monta as cenas'), ('thumbs', 'miniaturas A/B/C'),
                    ('description', 'descrição do vídeo'), ('article', 'artigo do podcast'), ('cover', 'capa do Short ou do podcast')):
        a = sub.add_parser(name, help=h); a.add_argument('unit', type=Path)
        if name == 'cover': a.add_argument('--podcast', action='store_true')
    a = sub.add_parser('voice-check', help='confere cada fala sintetizada'); a.add_argument('unit', type=Path); a.add_argument('--fix', action='store_true')
    a = sub.add_parser('render', help='MP4 + master -14 LUFS'); a.add_argument('unit', type=Path); a.add_argument('--draft', action='store_true')
    a = sub.add_parser('snapshot', help='quadro do projeto em um instante'); a.add_argument('unit', type=Path); a.add_argument('--at', type=float, required=True)
    a = sub.add_parser('produce', help='checagens + voz + conferência + legendas + cenas + render'); a.add_argument('unit', type=Path)
    a.add_argument('--draft', action='store_true'); a.add_argument('--skip-tts', action='store_true')
    a = sub.add_parser('validate', help='validação (use --release antes de publicar)'); a.add_argument('unit', type=Path); a.add_argument('--release', action='store_true')
    sub.add_parser('related', help='Shorts sem "Vídeo relacionado"')
    a = sub.add_parser('utm', help='acrescenta utm_source a URLs'); a.add_argument('urls', nargs='+')
    a = sub.add_parser('split-upload', help='partes de 9 MiB para envio pelo navegador'); a.add_argument('--file', type=Path); a.add_argument('--name', required=True); a.add_argument('--clean', action='store_true')
    a = sub.add_parser('publish-youtube', help='envia ao YouTube pela API (platforms.youtube.publish_via = api)'); a.add_argument('unit', type=Path)
    a.add_argument('--privacy', choices=['schedule', 'private', 'public'], help='padrão: platforms.youtube.api.privacy'); a.add_argument('--dry-run', action='store_true')
    x = p.parse_args(argv); c = x.cmd

    if c == 'doctor': r = doctor(); return out(r, r['ready'])
    if c == 'demo': return out(demo(x.draft))
    from . import manifest as m
    if c == 'init':
        return out(m.init_edition(x.today or m.resolve_today(), x.coverage, x.kind, x.suffix))
    if c == 'short-init': return out(m.init_short(x.episode.resolve(), x.slug, x.stories))
    if c == 'history':
        from . import history; r = history.check(x.unit); return out(r, r['ok'])
    if c == 'links': r = m.links_pending(read(x.unit)); return out(r, r['ok'])
    if c == 'utm': return out([m.with_utm(u) for u in x.urls])
    if c.startswith('check-'):
        from . import checks; r = checks.run(c[6:], x.unit.resolve()); return out(r, r['ok'])
    if c == 'tts':
        from . import audio; audio.run_tts(x.unit.resolve()); return 0
    if c == 'voice-check':
        from . import audio; r = audio.voice_check(x.unit, x.fix); return out(r, r['pass_'])
    if c == 'captions':
        from . import audio; return out(audio.captions(x.unit))
    if c == 'build':
        from . import scenes; _, r = scenes.build(x.unit); return out(r)
    if c == 'snapshot':
        from . import scenes; u = x.unit.resolve(); f = u.parent / 'video' / f'frame-{x.at:07.2f}.png'
        return out({'frame': str(scenes.snapshot(u.parent / 'video' / 'project', x.at, f))})
    if c == 'render':
        from . import scenes; return out(scenes.render(x.unit, x.draft))
    if c == 'produce': r = produce(x.unit.resolve(), x.draft, x.skip_tts); return out(r, r['ok'])
    if c == 'thumbs':
        from . import art; return out(art.thumbs(x.unit))
    if c == 'cover':
        from . import art; return out({'cover': str(art.podcast_cover(x.unit) if x.podcast else art.short_cover(x.unit))})
    if c == 'description': return out(m.description(x.unit.resolve()))
    if c == 'article':
        from . import article; r = article.build(x.unit); return out(r, r['ok'])
    if c == 'validate': r = m.validate(x.unit, x.release); return out(r, r['ok'])
    if c == 'related': r = m.related_pending(); return out(r, r['ok'])
    if c == 'publish-youtube':
        from . import youtube_api; r = youtube_api.publish(x.unit, x.privacy, x.dry_run); return out(r, r['ok'])
    if c == 'split-upload': return out(split_upload(x.file, x.name, x.clean))


if __name__ == '__main__':
    raise SystemExit(main())
