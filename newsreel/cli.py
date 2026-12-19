"""newsreel: a local-first content platform -- posts, videos and podcasts produced on your machine.

Usage: python -m newsreel <command> [...]   (in the .venv environment; see `python -m newsreel -h`)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

from . import util
from .util import ENGINE, FONTS, MODELS, ROOT, cfg, engine_current, engine_versions, episodes_dir, project_path, read, tool, venv_python


def out(x, ok=True):
    print(json.dumps(x, ensure_ascii=False, indent=2))
    return 0 if ok else 1


SOCIAL = ('threads', 'instagram', 'facebook', 'bluesky', 'x', 'linkedin')  # newsreel/social/ (kept here so --help needs no import)
PUB_PLATFORMS = ('youtube', 'tiktok', *SOCIAL)
NODE_MIN = (22, 19)  # hyperframes' engines.node


def node_ok(version):
    """'v22.19.0' -> True; anything unreadable -> False."""
    try: return tuple(int(x) for x in version.lstrip('v').split('.')[:2]) >= NODE_MIN
    except ValueError: return False


def doctor():
    rows = []
    def chk(name, okv, hint=''):
        rows.append(dict(item=name, ok=bool(okv), hint='' if okv else hint))
    chk(str(util.CONFIG.relative_to(ROOT)) if util.CONFIG.is_relative_to(ROOT) else str(util.CONFIG), util.CONFIG.exists(), 'copy config/channel.example.json and edit it')
    for t in ('ffmpeg', 'ffprobe', 'node'):
        try: tool(t); chk(t, True)
        except FileNotFoundError: chk(t, False, 'run install/install.ps1 or install.sh')
    try:
        import subprocess
        v = subprocess.run([tool('node'), '--version'], capture_output=True, text=True).stdout.strip()
        chk(f'node {v} >= {NODE_MIN[0]}.{NODE_MIN[1]}', node_ok(v), 'HyperFrames needs a newer Node.js: install the current LTS')
    except (FileNotFoundError, OSError): pass
    chk('.venv (video, Whisper)', venv_python('.venv'), 'the installer creates it')
    chk('.venv-tts (VoxCPM)', venv_python('.venv-tts'), 'the installer creates it (needs ~8 GB of disk)')
    chk('engine/ HyperFrames', (ENGINE / 'node_modules/hyperframes/bin/hyperframes.mjs').exists(), 'cd engine && npm ci')
    pin, have = engine_versions()
    if have: chk(f'engine/ HyperFrames {have} is the pinned {pin}', engine_current(), 'the app was updated: cd engine && npm ci (or run: newsreel setup-install engine)')
    chk('engine/ icons', (ENGINE / 'node_modules/@iconify-json/lucide/icons.json').exists(), 'cd engine && npm ci')
    for f in ('display', 'body'):
        fam = cfg(f'brand.fonts.{f}'); chk(f'font {fam}', list(FONTS.glob(f'{fam}*.ttf')), f'put {fam}*.ttf in brand/fonts/ (or run newsreel demo)')
    ref = cfg('voice.reference_wav')
    chk('voice reference', not ref or project_path(ref).exists(), f'record {ref} (see references/voice.md) or leave it empty for a voice without cloning')
    logo = project_path(cfg('brand.logo') or 'brand/logo.svg'); chk('logo', logo.exists(), 'without a logo, the channel name is drawn as text')
    chk('local VoxCPM model', (MODELS / 'voxcpm/config.json').exists(), 'optional: downloaded from Hugging Face on first use')
    from . import env
    probs = env.isolation_problems()
    chk(f'environment {env.current()}', not probs, '; '.join(probs))
    try:
        from . import i18n; loc = i18n.L(); chk(f'delivery language {loc["code"]}', True)
    except SystemExit as e:
        chk('delivery language', False, str(e))
    import importlib.util
    ui = [m for m in ('fastapi', 'jinja2', 'pydantic', 'uvicorn', 'multipart') if importlib.util.find_spec(m) is None]
    chk('ui extra (newsreel serve)', not ui, f'optional, for the local web UI: pip install -e ".[ui]" (missing: {", ".join(ui)})')
    from . import vision  # the visual pack (#194): optional, each model listed with its licence
    for m in vision.status():
        chk(f"vision {m['task']}: {m['id']} ({m['license']})", m['present'],
            'optional: newsreel setup-install vision (without it, official photos keep the flat look)')
    optional = ('logo', 'local VoxCPM model', 'ui extra (newsreel serve)', *(r['item'] for r in rows if r['item'].startswith('vision ')))
    return dict(ready=all(r['ok'] for r in rows if r['item'] not in optional), checks=rows)


def split_upload(file: Path, name: str, clean=False):
    """9 MiB parts to send large files through the browser extension (10 MB limit per call)."""
    from . import env
    base = env.home() / 'upload-parts' / name
    if clean: shutil.rmtree(base, ignore_errors=True); return {'removed': str(base)}
    shutil.rmtree(base, ignore_errors=True); base.mkdir(parents=True)
    h = hashlib.sha256(); parts = []
    with file.open('rb') as f:
        while chunk := f.read(9 * 1024 * 1024):
            h.update(chunk); p = base / f'part-{len(parts):03d}.bin'; p.write_bytes(chunk); parts.append(str(p))
    return dict(file=file.name, bytes=file.stat().st_size, sha256=h.hexdigest(), parts=parts)


def produce(unit: Path, draft=False, skip_tts=False):
    """Full chain for one unit (episode or Short) after the script is approved."""
    from . import audio, checks, scenes
    d = read(unit); steps = []
    for k in ('speech', 'voice-text'):
        r = checks.run(k, unit); steps.append({k: r['ok']})
        if not r['ok']: return dict(ok=False, steps=steps, stop=f'check-{k} failed', report=r)
    if d.get('format') != 'short' and d.get('edition_kind', 'daily') == 'daily' and cfg('editorial.repo_segment'):
        r = checks.run('depth', unit); steps.append({'depth': r['ok']})
        if not r['ok']: return dict(ok=False, steps=steps, stop='check-depth failed', report=r['fail'])
    if not skip_tts: audio.run_tts(unit); steps.append({'tts': True})
    v = audio.voice_check(unit, fix=True); steps.append({'voice_check': v['pass_']})
    if not v['pass_']: return dict(ok=False, steps=steps, stop='voice check failed: rewrite the start of the failed turns', voice=v)
    if d.get('format') == 'short':
        secs = read(unit)['duration_seconds']
        from .scenes_short import tail_least
        tail = tail_least(d, scenes.CTA)  # the video runs on after the last word: the loop tail or the end card (#181)
        if not (secs + tail >= cfg('shorts.min_seconds') and secs <= cfg('shorts.max_seconds')):
            return dict(ok=False, steps=steps, stop=f'Short narration is {secs:.0f}s: with the {tail:g}s after the last word the video must '
                                                    f'run {cfg("shorts.min_seconds")}–{cfg("shorts.max_seconds")}s')
    steps.append({'captions': audio.captions(unit)})
    from .make import direct
    steps.append({'direct': len(direct(unit)['shots'])})
    from . import rhythm
    plan = rhythm.write_plan(unit); steps.append({'edit_plan': len(plan['beats'])})  # video/edit-plan.json: the build follows it
    project, rep = scenes.build(unit); steps.append({'build': rep})
    rc = rhythm_gate(unit); steps.append({'check_rhythm': rc['ok']})
    if rc.get('stop'): return dict(ok=False, steps=steps, stop=rc['stop'], rhythm=rc['problems'])
    from . import sound
    m = sound.mix_check(unit); steps.append({'mix_check': m['ok']})
    if not m['ok']: return dict(ok=False, steps=steps, stop='the mix covers the voice or misses its loudness: see video/mix-check.json', mix=m)
    steps.append({'render': scenes.render(unit, draft)})
    return dict(ok=True, steps=steps, note='Check frames of the MP4 and the "heard" field of audio/voice-check.json before publishing.')


def rhythm_gate(unit: Path) -> dict:
    """nr check-rhythm inside produce, before the render: prints the text timeline. `video.rhythm.check` (checks.gate):
    auto (default) lists a problem and goes on when the channel publishes without a person, and stops for a person
    otherwise (who accepts it with `nr make --resume <unit> --accept-checks`); fail stops; warn lists; off skips."""
    from . import rhythm
    from .checks import gate
    mode = gate('video.rhythm.check', rhythm.settings()['check'], ('auto', 'fail', 'warn', 'off'), unit, stop='fail')
    if mode == 'off':
        return {'ok': True, 'problems': []}
    r = rhythm.check(unit)
    print(r.get('timeline', ''), file=sys.stderr)
    for p in r['problems']:
        print(f"[rhythm] {p['message']}", file=sys.stderr)
    stop = ('the edit misses its rhythm: see video/rhythm-report.json (nr check-rhythm); fix it, or accept it and go on '
            '(nr make --resume <episode.json> --accept-checks)') if not r['ok'] and mode == 'fail' else None
    return {'ok': r['ok'], 'problems': r['problems'], 'stop': stop}


FREE_FONTS = {'Sora': 'ofl/sora/Sora%5Bwght%5D.ttf', 'Manrope': 'ofl/manrope/Manrope%5Bwght%5D.ttf'}


def ensure_fonts():
    """Downloads the default free fonts (OFL, Google Fonts) if missing."""
    import urllib.request
    FONTS.mkdir(parents=True, exist_ok=True)
    for fam in {cfg('brand.fonts.display'), cfg('brand.fonts.body')}:
        if fam in FREE_FONTS and not list(FONTS.glob(f'{fam}*.ttf')):
            base = 'https://github.com/google/fonts/raw/main/' + FREE_FONTS[fam]
            urllib.request.urlretrieve(base, FONTS / f'{fam}.ttf')
            urllib.request.urlretrieve(base.rsplit('/', 1)[0] + '/OFL.txt', FONTS / f'{fam}-OFL.txt')


def demo(draft=False):
    """A real Short with its narration ready: tests scenes and render without the voice model."""
    import shutil
    from . import scenes
    ensure_fonts()
    src = ROOT / 'examples' / 'openui'; dst = episodes_dir() / 'demo-openui'
    if not dst.exists() and not (src / 'shorts' / 'github' / 'short.json').exists():
        raise SystemExit(f'demo material not found in {src}: run "newsreel demo-media" first')
    if not dst.exists(): shutil.copytree(src, dst)
    unit = dst / 'shorts' / 'github' / 'short.json'
    from .make import direct
    direct(unit)  # the shot list (video/shots.json): the build follows it
    from . import rhythm
    rhythm.write_plan(unit)  # the edit plan (video/edit-plan.json): the build follows it
    _, rep = scenes.build(unit)
    r = scenes.render(unit, draft)
    return dict(ok=True, video=r['video'], build=rep, master=r,
                next='Open the MP4. To produce with your own voice: docs/quickstart.md.')


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8')
    p = argparse.ArgumentParser(prog='newsreel', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--channel', default=os.environ.get('NEWSREEL_CHANNEL'),
                   help='which channel (channels/<name>/); default: NEWSREEL_CHANNEL, else the default channel (config/channel.json)')
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('doctor', help='checks installation and configuration')
    sub.add_parser('env', help='which environment this folder is (production or staging) and where its data lives')
    a = sub.add_parser('demo', help='renders a real example Short (no voice model needed)'); a.add_argument('--draft', action='store_true')
    a = sub.add_parser('init', help='creates (or resumes) the edition'); a.add_argument('--today', help='YYYY-MM-DD; default: the night-routine rule')
    a.add_argument('--coverage'); a.add_argument('--kind', default='daily', choices=['daily', 'weekly', 'explainer', 'special']); a.add_argument('--suffix', default='')
    a = sub.add_parser('short-init', help='creates the manifest of a Short'); a.add_argument('--episode', type=Path, required=True); a.add_argument('--slug', required=True); a.add_argument('--stories', nargs='+', required=True)
    for name, h in (('history', 'compares stories with previous editions'), ('links', 'UTM targets to shorten'),
                    ('check-speech', 'natural speech'), ('check-voice-text', 'voice text'), ('check-depth', 'depth and dossier'),
                    ('tts', 'synthesizes the voice'), ('captions', 'aligned captions'), ('direct', 'writes the shot list (video/shots.json) the build follows'), ('build', 'builds the scenes'), ('thumbs', 'A/B/C thumbnails'), ('package', '3 title and thumbnail pairs, chapters, tags and description'),
                    ('description', 'video description'), ('article', 'podcast article'), ('cover', 'Short or podcast cover'),
                    ('podcast-check', 'is the episode in the RSS feed and podcast apps?')):
        a = sub.add_parser(name, help=h); a.add_argument('unit', type=Path)
        if name == 'cover': a.add_argument('--podcast', action='store_true')
    a = sub.add_parser('voice-check', help='checks each synthesized turn'); a.add_argument('unit', type=Path); a.add_argument('--fix', action='store_true')
    a = sub.add_parser('mix-check', help='the mixed track keeps every word of the voice (Whisper on a sample of turns) and its loudness'); a.add_argument('unit', type=Path)
    a = sub.add_parser('edit-plan', help='writes the edit plan (video/edit-plan.json): sections, density targets and beats the build follows'); a.add_argument('unit', type=Path)
    a.add_argument('--force', action='store_true', help='plan again even when a person edited the plan')
    a = sub.add_parser('check-rhythm', help='the built edit against its plan: density per section, interrupts, resets, monotony (text timeline)'); a.add_argument('unit', type=Path)
    a = sub.add_parser('render', help='MP4 + -14 LUFS master'); a.add_argument('unit', type=Path); a.add_argument('--draft', action='store_true')
    a = sub.add_parser('snapshot', help='project frame at a moment'); a.add_argument('unit', type=Path); a.add_argument('--at', type=float, required=True)
    a = sub.add_parser('produce', help='checks + voice + voice check + captions + scenes + render'); a.add_argument('unit', type=Path)
    a.add_argument('--draft', action='store_true'); a.add_argument('--skip-tts', action='store_true')
    a = sub.add_parser('check-edit', help='measures the rendered video: motion, sameness, rhythm, text, legibility, audio (video/edit-report.json + .html)')
    a.add_argument('unit', type=Path); a.add_argument('--report', action='store_true', help='only measure and write the report; never fail')
    a.add_argument('--against', metavar='PROFILE', help='a reference profile (name or path): prints the distance per measurement')
    a = sub.add_parser('reference-profile', help='measures a video you admire (a local file) and sets the edit targets from it (data/reference-profiles/)')
    a.add_argument('items', nargs='*', help='the video file; with --apply, the profile name(s)')
    a.add_argument('--name', help='profile name (default: the file name)'); a.add_argument('--format', choices=['episode', 'short'])
    a.add_argument('--max-frames', type=int, default=240, help='frames sampled for the visual modes and the text')
    a.add_argument('--apply', action='store_true', help='write the profiles\' targets into video.check and video.rhythm (asks first)')
    a.add_argument('--yes', action='store_true', help='with --apply: confirm without the prompt')
    a.add_argument('--undo', action='store_true', help='put back the values the last --apply replaced')
    a = sub.add_parser('validate', help='validation (use --release before publishing)'); a.add_argument('unit', type=Path); a.add_argument('--release', action='store_true')
    sub.add_parser('related', help='Shorts without "Related video"')
    a = sub.add_parser('utm', help='adds utm_source to URLs'); a.add_argument('urls', nargs='+')
    a = sub.add_parser('split-upload', help='9 MiB parts for browser upload'); a.add_argument('--file', type=Path); a.add_argument('--name', required=True); a.add_argument('--clean', action='store_true')
    a = sub.add_parser('publish-youtube', help='uploads to YouTube through the API (platforms.youtube.publish_via = api)'); a.add_argument('unit', type=Path)
    a.add_argument('--privacy', choices=['schedule', 'private', 'public'], help='default: platforms.youtube.api.privacy'); a.add_argument('--dry-run', action='store_true')
    a = sub.add_parser('publish-tiktok', help='posts a Short through the TikTok Content Posting API (experimental; dry run unless --send)')
    a.add_argument('unit', type=Path); a.add_argument('--privacy', help='SELF_ONLY (default), FOLLOWER_OF_CREATOR, MUTUAL_FOLLOW_FRIENDS or PUBLIC_TO_EVERYONE')
    a.add_argument('--send', action='store_true', help='really post (without it, only shows the request)')
    loc = sub.add_parser('locales', help='delivery languages available')
    loc.add_argument('--check', action='store_true', help='compare each locale with the base locale and fail on missing or extra keys')
    a = sub.add_parser('podcast-audio', help='write the audio-only podcast file (AAC 128k) from the episode video')
    a.add_argument('episode', type=Path)
    a = sub.add_parser('setup-engine', help='copy the render engine into a folder and run npm ci')
    a.add_argument('folder', nargs='?', type=Path, default=Path('engine'))
    a.add_argument('--no-install', action='store_true', help='copy the engine files without running npm ci')
    a = sub.add_parser('init-project', help='start a new channel project from the bundled template')
    a.add_argument('folder', type=Path)
    a = sub.add_parser('demo-media', help='download the demo material (examples/openui) from the latest GitHub release')
    a.add_argument('--dest', type=Path, default=None, help='default: examples/openui in the project, where newsreel demo reads it')
    a = sub.add_parser('golden-new', help='start a golden-set case from a past episode or as an adversarial case')
    a.add_argument('id'); g = a.add_mutually_exclusive_group(required=True)
    g.add_argument('--from', dest='source', type=Path, help='episode.json of an approved past episode'); g.add_argument('--adversarial')
    sub.add_parser('golden-check', help='is the golden set complete (5-10 past episodes, adversarial cases, expectations)?')
    a = sub.add_parser('golden-eval', help='score candidates/<label>.json of every case: fact, date, checks'); a.add_argument('label')
    a = sub.add_parser('golden-blind', help='blind style pairs: reference vs candidate, shuffled'); a.add_argument('label'); a.add_argument('--seed', type=int)
    a = sub.add_parser('golden-unblind', help='reveal a blind round after votes.json is filled'); a.add_argument('round')
    sub.add_parser('golden-report', help='every evaluated label side by side')
    a = sub.add_parser('golden-locale-report', help='candidate quality per delivery locale (pt-BR, en, es): golden score + speech/voice checks')
    a.add_argument('labels', nargs='+')
    a = sub.add_parser('channel-import', help='import the past posts of an existing channel as the baseline (nothing invented), then relearn')
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument('--platform', choices=['youtube', 'tiktok', 'instagram', 'facebook', 'threads', 'bluesky', 'x'])
    g.add_argument('--all', action='store_true', help='every connected account (X only with learning.include_x)'); a.add_argument('--limit', type=int)
    a.add_argument('--from', dest='source', type=Path, help='JSON list in the API shape, instead of calling the API')
    a = sub.add_parser('learn', help='what the past posts showed works on this channel (data/history/learned.json)')
    a.add_argument('--rebuild', action='store_true', help='read data/history/ again before showing')
    a = sub.add_parser('queue-add', help='queue a unit for publishing on one platform, optionally not before a time')
    a.add_argument('unit', type=Path); a.add_argument('--platform', choices=list(PUB_PLATFORMS), required=True)
    a.add_argument('--at', help='ISO time; the job waits until then (default: now)'); a.add_argument('--privacy')
    a = sub.add_parser('queue-run', help='publish the due jobs; retries only temporary errors, never republishes')
    a.add_argument('--max', type=int, help='at most this many jobs'); a.add_argument('--dry-run', action='store_true')
    sub.add_parser('queue-status', help='counts, jobs that need a person, next jobs')
    a = sub.add_parser('queue-plan', help="queue a Short on every platform this channel publishes to, each at its own slot (platforms.<name>.slots)")
    a.add_argument('unit', type=Path); a.add_argument('--platform', action='append', choices=list(PUB_PLATFORMS), help='only these (repeatable)')
    a = sub.add_parser('publish-social', help='posts a Short on Threads, Instagram, Facebook, Bluesky, X or LinkedIn (dry run unless --send)')
    a.add_argument('platform', choices=list(SOCIAL)); a.add_argument('unit', type=Path)
    a.add_argument('--send', action='store_true', help='really post (without it, only shows the request)')
    a = sub.add_parser('social-check', help='check a connected social account (who the token belongs to); posts nothing')
    a.add_argument('platform', choices=list(SOCIAL))
    a = sub.add_parser('queue-cancel', help='cancel a queued job'); a.add_argument('id')
    a = sub.add_parser('queue-resolve', help='after checking the platform, close a NEEDS_CHECK job'); a.add_argument('id')
    g = a.add_mutually_exclusive_group(required=True); g.add_argument('--published', metavar='VIDEO_ID'); g.add_argument('--not-published', action='store_true')
    sub.add_parser('secrets-status', help='where each token lives and when it expires; fails 7 days before a sign-in is needed')
    a = sub.add_parser('secrets-refresh', help='renew the tokens that can be renewed without a person (TikTok, Google)')
    a.add_argument('name', nargs='?', choices=['tiktok', 'youtube', 'youtube_analytics'])
    sub.add_parser('secrets-scan', help='fail if a token-looking string is in a file tracked by Git')
    a = sub.add_parser('references', help='open every used source and confirm it exists and matches its title (script/references.json)')
    a.add_argument('unit', type=Path)
    a = sub.add_parser('thumb-published', help='record which thumbnail went on air (or all variants of the A/B test, or the winner)')
    a.add_argument('unit', type=Path); a.add_argument('variants', nargs='*', help='A, or A B C for the A/B test')
    a.add_argument('--winner'); a.add_argument('--via', choices=['browser', 'api'], default='browser')
    sub.add_parser('thumbs-pending', help='published episodes without the published-thumbnail record or the A/B winner')
    sub.add_parser('windows', help='the fixed measurement windows (age at which each metric is read, once)')
    a = sub.add_parser('experiment-new', help='create experiments/<id>/prereg.yaml from the template'); a.add_argument('id')
    a = sub.add_parser('experiment-check', help='check one or every preregistration'); a.add_argument('id', nargs='?')
    a = sub.add_parser('experiment-start', help='freeze the preregistration and start the experiment'); a.add_argument('id')
    a = sub.add_parser('experiment-assign', help='stamp a unit with the experiment, its variant, window and metric')
    a.add_argument('unit', type=Path); a.add_argument('id'); a.add_argument('variant')
    a.add_argument('--archetype'); a.add_argument('--topic'); a.add_argument('--hook'); a.add_argument('--batch')
    a = sub.add_parser('experiment-end', help='close a running experiment with its result and decision'); a.add_argument('id')
    a.add_argument('--status', choices=['concluded', 'abandoned'], default='concluded'); a.add_argument('--result', required=True); a.add_argument('--decision', required=True)
    a = sub.add_parser('experiment-log', help='write the log of every experiment (tested, adopted, discarded)'); a.add_argument('--out', type=Path)
    a = sub.add_parser('experiment-plan', help='preregistered 7-day batch plan, Phase 5 (#76-#85) or an editing plan by id (#192; "list" names them): show it, --create its prereg.yaml, or print the schedule with --start')
    a.add_argument('issue'); a.add_argument('--create', action='store_true'); a.add_argument('--start', help='YYYY-MM-DD, first day of the 7-day batch')
    a.add_argument('--logo-file', help='official logo file (#76/#79; without it the logo plan does not run)')
    a = sub.add_parser('experiment-analyze', help='aggregate results by archetype/topic with 95%% CIs, one fixed window (#86); --issue reads a batch by its decision rule')
    a.add_argument('--window'); a.add_argument('--metric'); a.add_argument('--issue')
    a.add_argument('--group-by', default='archetype,topic'); a.add_argument('--from', dest='source', type=Path, help='JSON list of rows instead of data/metrics.jsonl')
    a = sub.add_parser('experiment-ranker', help='lightweight ranker over archetype/hook types: suggests only, from 30 labelled episodes (#87)')
    a.add_argument('--window', required=True); a.add_argument('--metric', required=True)
    a.add_argument('--field', choices=['archetype', 'hook'], default='archetype'); a.add_argument('--batches', type=int, default=0)
    a.add_argument('--from', dest='source', type=Path, help='JSON list of rows instead of data/metrics.jsonl')
    a = sub.add_parser('experiment-model', help='offline CTR/retention ranking model over episode features: trains only from 100 labelled episodes (#88)')
    a.add_argument('--window', required=True); a.add_argument('--target', required=True)
    a.add_argument('--from', dest='source', type=Path, help='JSON list of rows instead of data/metrics.jsonl')
    a.add_argument('--out', type=Path, help='write the trained model JSON here')
    a = sub.add_parser('metrics-due', help='which measurement windows are open, missed or next for each published video'); a.add_argument('--platform', choices=['youtube', 'tiktok'])
    a = sub.add_parser('metrics-collect', help='read the open windows through the platform APIs into data/metrics.jsonl (once per window)')
    a.add_argument('--platform', choices=['youtube', 'tiktok']); a.add_argument('--dry-run', action='store_true')
    a = sub.add_parser('metrics-manual', help='record numbers read by hand in Studio (impressions, CTR, TikTok fallback)')
    a.add_argument('platform', choices=['youtube', 'tiktok']); a.add_argument('video'); a.add_argument('--window')
    a.add_argument('--set', nargs='+', required=True, metavar='METRIC=VALUE')
    sub.add_parser('metrics-export', help='one versioned CSV per platform + DEFINITIONS.md in data/metrics/')
    a = sub.add_parser('retention', help='retention by shot (#192): the stored YouTube curve over the edit (video/retention-report.json + .html); --all: per-feature table across editions')
    a.add_argument('unit', type=Path, nargs='?'); a.add_argument('--all', action='store_true', help='aggregate every published video (data/retention/table.json)')
    a.add_argument('--curve', type=Path, help='JSON [[ratio, audienceWatchRatio], ...] instead of the stored curve')
    a.add_argument('--promote', type=Path, metavar='LOG', help='run the off-policy gate for the retention-informed policy (JSONL {arm, propensity, reward}); apply mode needs it to pass')
    a.add_argument('--policy', help='JSON object of the target policy (with --promote)'); a.add_argument('--incumbent', type=float, help='value of the current policy (with --promote)')
    a.add_argument('--min-records', type=int, default=30)
    a = sub.add_parser('metrics-report', help='median of a metric in one window, per experiment variant'); a.add_argument('--window', required=True); a.add_argument('--metric', required=True)
    a = sub.add_parser('master-check', help='measure the delivered MP4 against the master contract and each platform')
    a.add_argument('unit', type=Path, nargs='?'); a.add_argument('--all', action='store_true', help='every edition, into data/master-measurements.csv')
    a = sub.add_parser('metadata', help="write the unit's metadata per platform and check each platform's limits"); a.add_argument('unit', type=Path)
    a = sub.add_parser('cost-mark', help='record that a step of the routine starts now (for the cost per episode)')
    a.add_argument('unit', type=Path); a.add_argument('step', help='results, research, packaging, script, production, shorts, publishing or report')
    a = sub.add_parser('cost-import', help="read the agent's transcripts and write <edition>/cost/usage.json (tokens, time and $ per step)")
    a.add_argument('unit', type=Path); a.add_argument('--transcripts', type=Path, nargs='*', help='JSONL files; default: ~/.claude/projects (costs.transcripts)')
    sub.add_parser('cost-report', help='cost per episode across editions; writes data/cost-baseline.csv')
    sub.add_parser('config-check', help='validate config/channel.json merged with the defaults (needs the ui extra)')
    sub.add_parser('config-backups', help='backups of config/channel.json made before each save')
    a = sub.add_parser('config-restore', help='put a backup of config/channel.json back (newest by default)'); a.add_argument('name', nargs='?')
    sub.add_parser('desktop', help='the installed app: the local UI in a window of its own (ui + desktop extras)')
    sub.add_parser('app', help='the installed app: native windows (Qt, gui extra); without Qt, the desktop window')
    a = sub.add_parser('serve', help='local web UI (needs the ui extra): 127.0.0.1 and a new token on every start')
    a.add_argument('--host', default='127.0.0.1', help='default 127.0.0.1; another address only on a private network/VPN you trust')
    a.add_argument('--port', type=int, default=8766); a.add_argument('--open', action='store_true', help='open the browser')
    sub.add_parser('preview-brand', help='A/B/C thumbnails of the demo episode with the saved brand (never touches real editions)')
    a = sub.add_parser('preview-voice', help='one sentence with the saved voice settings, only if the model is already downloaded'); a.add_argument('--text')
    def llm_args(a):
        a.add_argument('--provider', choices=('claude-code', 'anthropic-api', 'openai-compatible')); a.add_argument('--model')
        a.add_argument('--base-url', dest='base_url')
    a = sub.add_parser('llm-check', help='is the local model installed and, with llm.local.digest, the pinned weights?')
    a.add_argument('--role', default='local', choices=('main', 'local', 'judge')); llm_args(a)
    a = sub.add_parser('draft', help='script draft from the dossier through the configured LLM (hybrid: the local model), into script_draft')
    a.add_argument('unit', type=Path); a.add_argument('--role', choices=('main', 'local')); llm_args(a)
    a = sub.add_parser('hybrid-review', help='record the review of a draft: rounds and share of turns changed')
    a.add_argument('unit', type=Path); a.add_argument('--iterations', type=int, required=True)
    a = sub.add_parser('judge', help='a model checks each turn against the excerpts it cites (advisory; script/judge.json)')
    a.add_argument('unit', type=Path); llm_args(a)
    a = sub.add_parser('golden-draft', help='draft every golden case with one model into candidates/<label>.json (time, memory)')
    a.add_argument('label'); a.add_argument('--role', default='local', choices=('main', 'local')); llm_args(a)
    a = sub.add_parser('golden-judge', help='judge candidates/<label>.json and compare with the golden harness'); a.add_argument('label'); llm_args(a)
    a = sub.add_parser('llm-poc', help='draft step on every golden case for 2-3 local candidate models: time, tokens, memory, quality')
    a.add_argument('--model', action='append', dest='models', help='candidate model (repeatable); default: the 6 GB VRAM shortlist')
    a.add_argument('--label-prefix', default='poc'); a.add_argument('--base-url', dest='base_url')
    a.add_argument('--plan', action='store_true', help='only show the candidates and their fit on the target machine; call nothing')
    a.add_argument('--allow-too-big', action='store_true', help='run candidates that do not fit the target machine anyway')
    a = sub.add_parser('llm-decision', help='ADR-002: hybrid vs fully local vs stay on Claude, from metric files only (pending stays pending)')
    a.add_argument('--claude-label'); a.add_argument('--hybrid-label'); a.add_argument('--local-label')
    a.add_argument('--out', type=Path, help='default: data/golden/results/decision-adr-002.md')
    a = sub.add_parser('lora-dataset', help='curate approved episodes into a LoRA dataset (preparation only; trains nothing)')
    a.add_argument('--out', type=Path, help='default: data/lora'); a.add_argument('--min-approved', type=int, default=100)
    a = sub.add_parser('lora-config', help='write the LoRA training config and runbook (preparation only; trains nothing)')
    a.add_argument('--base-model', required=True); a.add_argument('--dataset', type=Path); a.add_argument('--out', type=Path)
    a = sub.add_parser('lora-compare', help='before/after golden comparison for a LoRA adapter label')
    a.add_argument('before_label'); a.add_argument('after_label'); a.add_argument('--out', type=Path)
    sub.add_parser('hardware', help='this computer (RAM, GPU/VRAM, disk) and the best local LLM per task')
    a = sub.add_parser('setup-install', help='install a part from the setup wizard: engine, fonts, voice or a local model')
    a.add_argument('part', choices=('engine', 'fonts', 'voice', 'captions', 'ollama', 'ollama-model', 'local', 'vision')); a.add_argument('--cuda', action='store_true'); a.add_argument('--model')
    a.add_argument('--dry-run', action='store_true', help='vision: list the downloads and their sizes only')
    a = sub.add_parser('vision', help='run the local vision models on the official photos and clips of a unit (cached)')
    a.add_argument('unit', type=Path)
    sub.add_parser('vision-status', help='the visual pack: which models are present, their licences and sizes, and what this machine would get')
    sub.add_parser('setup-status', help='which setup wizard steps are done')
    a = sub.add_parser('autoproduce', help='what the scheduled task runs: makes an episode when one is due (never publishes)')
    a.add_argument('--no-wait', action='store_true', help='start the production and return at once')
    sub.add_parser('autorun-sync', help='create or remove the computer tasks for automatic production and the publishing queue')
    sub.add_parser('autorun-status', help='whether automatic production is on, installed, and when it runs next')
    a = sub.add_parser('make', help='makes the next episode on this computer: local research, script, voice, render (never publishes)')
    a.add_argument('--topic'); a.add_argument('--today')
    a.add_argument('--resume', help='episode.json of an edition to go on with from where it stopped')
    a.add_argument('--approve', action='store_true', help='with --resume: the script is reviewed, go on with the voice')
    a.add_argument('--preview', action='store_true', help='with --resume: a quick draft video instead of the final one')
    a.add_argument('--accept-checks', action='store_true', help='with --resume: a person accepts the edit checks\' problems of this edition and it goes on')
    a = sub.add_parser('dub', help='the same episode in another language, with the same voice (never publishes)')
    a.add_argument('unit'); a.add_argument('language')
    sub.add_parser('channels', help='the channels on this machine (default plus channels/<name>/)')
    a = sub.add_parser('channel-new', help='create a channel folder; then `newsreel --channel <name> serve --open` runs the setup wizard for it')
    a.add_argument('name')
    a = sub.add_parser('content-type', help="this channel's content type and its pipeline parameters")
    a = sub.add_parser('topics', help="this channel's topic queue (upcoming topics, in order)"); a.add_argument('--all', action='store_true')
    a = sub.add_parser('topic-add', help='add a topic to the queue'); a.add_argument('subject'); a.add_argument('--notes', default='')
    a.add_argument('--on', help='YYYY-MM-DD: use it on that day'); a.add_argument('--at', type=int, help='position (1 = next)')
    a.add_argument('--series', help='id of the series it belongs to'); a.add_argument('--link', action='append', default=[], help='a link to start from (repeatable)')
    a = sub.add_parser('topic-suggest', help='topics rising in the niche (news, Hacker News, GitHub, Google Trends, Reddit)')
    a.add_argument('--limit', type=int, default=20)
    a = sub.add_parser('topic-accept', help='put the n-th topic of the last suggestion list in the queue'); a.add_argument('n', type=int)
    a.add_argument('--on'); a.add_argument('--series')
    a = sub.add_parser('series', help="this channel's series (formats with their own type, days and length)")
    sub.add_parser('approvals', help='read the approvals sent from the phone and go on with those editions')
    a = sub.add_parser('notify-test', help='send a test notice to the phone')
    a = sub.add_parser('results', help='each edition with its latest numbers, cost and time, and the next test to run')
    a = sub.add_parser('topic-move', help='move a topic to a position (1 = next)'); a.add_argument('id'); a.add_argument('position', type=int)
    a = sub.add_parser('topic-schedule', help='set or clear the day of a topic'); a.add_argument('id'); a.add_argument('day', nargs='?')
    a = sub.add_parser('topic-done', help='mark a topic used (with the edition) or skipped'); a.add_argument('id')
    a.add_argument('--edition'); a.add_argument('--skip', action='store_true')
    a = sub.add_parser('topic-remove', help='delete a topic'); a.add_argument('id')
    a = sub.add_parser('topic-next', help="the topic for today's edition: one scheduled for today or earlier, else the next in order")
    a.add_argument('--today', help='YYYY-MM-DD')
    a = sub.add_parser('bandit-status', help='thumbnail archetype posteriors and the current allocation policy (#90)')
    a.add_argument('--seed', type=int, default=0)
    a = sub.add_parser('bandit-choose', help='choose the next thumbnail archetype (Thompson Sampling + exploration floor); logs the propensity')
    a.add_argument('--seed', type=int); a.add_argument('--floor', type=float)
    a = sub.add_parser('bandit-update', help='weekly posterior update from the metrics log (impressions/CTR per archetype)')
    a.add_argument('--force', action='store_true', help='update again inside the same ISO week')
    a = sub.add_parser('ope-check', help='off-policy evaluation (IPS/DR) of a target policy on a logged assignment file; the promotion gate (#91)')
    a.add_argument('log', type=Path, help='JSONL with {arm, propensity, reward} per line')
    a.add_argument('--policy', required=True, help='JSON object, e.g. \'{"big-number": 0.7, "question": 0.3}\'')
    a.add_argument('--incumbent', type=float, required=True, help='value of the current policy (same reward scale)')
    a.add_argument('--margin', type=float, default=0.0); a.add_argument('--clip', type=float)
    a.add_argument('--min-records', type=int, default=30)
    a = sub.add_parser('scheduler-plan', help='queue a unit through a third-party scheduler (Buffer/Metricool, opt-in; dry run unless --send) (#72)')
    a.add_argument('unit', type=Path); a.add_argument('--platform', required=True)
    a.add_argument('--at', required=True, help='ISO time to schedule for'); a.add_argument('--provider', choices=['buffer', 'metricool'])
    a.add_argument('--send', action='store_true', help='really queue it (needs distribution.scheduler.enabled and the token env var)')
    a = sub.add_parser('scheduler-cost', help='record one month of scheduler cost for one channel (omit --amount while the price is to confirm)')
    a.add_argument('--provider', choices=['buffer', 'metricool'], required=True); a.add_argument('--channel', required=True)
    a.add_argument('--month', required=True, help='YYYY-MM'); a.add_argument('--amount', type=float)
    a.add_argument('--currency', default='USD'); a.add_argument('--posts', type=int, default=0); a.add_argument('--note', default='')
    sub.add_parser('scheduler-cost-report', help='scheduler cost per channel and per post, from data/scheduler-costs.jsonl')
    a = sub.add_parser('longform-init', help='create a long-form video unit (content.type=long-form): chaptered outline skeleton (#96)')
    a.add_argument('slug'); a.add_argument('--topic', required=True)
    a.add_argument('--chapters', nargs='*', default=[], help='chapter titles, first is the hook, last the payoff')
    a.add_argument('--minutes', type=float, default=12); a.add_argument('--force', action='store_true')
    a = sub.add_parser('longform-plan', help='(re)write the chaptered retention outline of a unit')
    a.add_argument('unit', type=Path); a.add_argument('--chapters', nargs='+', required=True); a.add_argument('--minutes', type=float)
    a = sub.add_parser('longform-check', help='validate the long-form structure (chapters, retention, thumbnails) and estimate the runtime; no render')
    a.add_argument('unit', type=Path)
    a = sub.add_parser('longform-chapters', help='write the description chapter stamps from the script so they cannot drift')
    a.add_argument('unit', type=Path)
    sub.add_parser('local-first-check', help='audit the default path for paid AI licences, step by step, with the config patch that closes the closable gaps (#98)')
    x = p.parse_args(argv); c = x.cmd
    if x.channel:
        util.use_channel(x.channel); os.environ['NEWSREEL_CHANNEL'] = util.CHANNEL  # jobs started from here stay on this channel
    if c == 'approvals':
        from . import notify; return out({'approved': notify.poll()})
    if c == 'notify-test':
        from . import notify; return out(notify.send('Newsreel test', 'It works: notices from Newsreel arrive here.'))
    if c == 'results':
        from . import results; r = results.rows(); return out({'editions': r, 'next': results.next_tests(r)})
    if c == 'channels': return out({'current': util.CHANNEL, 'channels': util.list_channels()})
    if c == 'channel-new':
        util.use_channel(x.name); d = util.channel_dir(); d.mkdir(parents=True, exist_ok=True)
        return out({'channel': x.name, 'folder': str(d), 'next': f'newsreel --channel {x.name} serve --open (setup wizard)'})
    if c == 'content-type':
        from . import content; return out(content.describe())
    if c.startswith('topic'):
        from . import topics as tq
        if c == 'topics': return out(tq.listing(x.all))
        if c == 'topic-suggest':
            from . import suggest
            return out({'suggestions': suggest.suggest(x.limit)})
        if c == 'topic-accept':
            from . import suggest
            items = suggest.last()
            if not 1 <= x.n <= len(items):
                raise SystemExit('No such suggestion: run topic-suggest first.')
            return out(suggest.accept(items[x.n - 1], x.on, x.series))
        if c == 'series':
            from . import series
            return out({'series': series.all_series(), 'today': series.plan()})
        if c == 'topic-add': return out(tq.add(x.subject, x.notes, x.on, x.at, x.series, x.link))
        if c == 'topic-move': return out(tq.move(x.id, x.position))
        if c == 'topic-schedule': return out(tq.schedule(x.id, x.day))
        if c == 'topic-done': return out(tq.done(x.id, x.edition, skipped=x.skip))
        if c == 'topic-remove': return out(tq.remove(x.id))
        if c == 'topic-next': r = tq.next_topic(x.today); return out(r, True)

    if c == 'doctor': r = doctor(); return out(r, r['ready'])
    if c == 'env':
        from . import env; r = env.describe(); return out(r, r['isolated'])
    if c == 'demo': return out(demo(x.draft))
    if c == 'locales':
        from . import i18n
        if x.check:
            locs, problems = i18n.check_locales()
            return out({'locales': locs, 'problems': problems}, not problems)
        return out({'available': i18n.available(), 'active': i18n.L()['code']})
    from . import manifest as m
    if c == 'init':
        return out(m.init_edition(x.today or m.resolve_today(), x.coverage, x.kind, x.suffix))
    if c == 'short-init': return out(m.init_short(x.episode.resolve(), x.slug, x.stories))
    if c == 'history':
        from . import history; r = history.check(x.unit); return out(r, r['ok'])
    if c == 'links': r = m.links_pending(read(x.unit)); return out(r, r['ok'])
    if c == 'utm': return out([m.with_utm(u) for u in x.urls])
    if c == 'check-edit':
        from . import check_edit; r = check_edit.run(x.unit, x.report, against=x.against)
        if r.get('against'):
            from .reference_profile import table; print(table(r['against']['rows']), file=sys.stderr)
        return out(r, r['ok'])
    if c == 'reference-profile':
        from . import reference_profile; r, ok = reference_profile.main_cli(x); return out(r, ok)
    if c == 'edit-plan':
        from . import rhythm; r = rhythm.write_plan(x.unit, x.force)
        return out({'file': str(rhythm.path_of(x.unit)), 'sections': [(s['name'], s['start'], s['end']) for s in r['sections']],
                    'beats': [(b['type'], b['t']) for b in r['beats']], 'retention': r.get('retention')})
    if c == 'check-rhythm':
        from . import rhythm; r = rhythm.check(x.unit)
        print(r.pop('timeline', ''), file=sys.stderr); return out(r, r['ok'])
    if c.startswith('check-'):
        from . import checks; r = checks.run(c[6:], x.unit.resolve()); return out(r, r['ok'])
    if c == 'tts':
        from . import audio; audio.run_tts(x.unit.resolve()); return 0
    if c == 'voice-check':
        from . import audio; r = audio.voice_check(x.unit, x.fix); return out(r, r['pass_'])
    if c == 'mix-check':
        from . import sound; r = sound.mix_check(x.unit); return out(r, r['ok'])
    if c == 'captions':
        from . import audio; return out(audio.captions(x.unit))
    if c == 'direct':
        from .make import direct
        r = direct(x.unit)
        return out({'shots': len(r['shots']), 'subjects': {k: v.get('name') for k, v in r['subjects'].items()},
                    'file': str(x.unit.resolve().parent / 'video' / 'shots.json'), 'problems': r['problems']}, not r['problems'])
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
    if c == 'package':
        from . import packaging; r = packaging.make(x.unit.resolve()); return out(r, not r['problems'])  # a failed drawing is not a pass
    if c == 'cover':
        from . import art
        if not x.podcast and not (read(x.unit).get('cover') or {}).get('lines'):
            from . import packaging
            try:  # a Short without cover words: the packaging model writes them (the title is the fallback)
                packaging.cover_plan(x.unit)
            except (Exception, SystemExit) as e:  # noqa: BLE001
                print(f'[cover] no cover words ({e}); the title is used', flush=True)
        return out({'cover': str(art.podcast_cover(x.unit) if x.podcast else art.short_cover(x.unit))})
    if c == 'description': return out(m.description(x.unit.resolve()))
    if c == 'article':
        from . import article; r = article.build(x.unit); return out(r, r['ok'])
    if c == 'validate': r = m.validate(x.unit, x.release); return out(r, r['ok'])
    if c == 'related': r = m.related_pending(); return out(r, r['ok'])
    if c == 'publish-youtube':
        from . import youtube_api; r = youtube_api.publish(x.unit, x.privacy, x.dry_run); return out(r, r['ok'])
    if c == 'publish-social':
        from . import social; r = social.publish(x.platform, x.unit, dry_run=not x.send); return out(r, r['ok'])
    if c == 'social-check':
        from . import social; r = social.connect(x.platform); return out(r, r['ok'])
    if c == 'publish-tiktok':
        from . import tiktok_api; r = tiktok_api.publish(x.unit, x.privacy, dry_run=not x.send); return out(r, r['ok'])
    if c == 'podcast-audio':
        from . import podcast; return out(podcast.podcast_audio(x.episode.resolve()))
    if c == 'setup-engine':
        from . import project; return out(project.setup_engine(x.folder, install=not x.no_install))
    if c == 'init-project':
        from . import project; return out(project.init_project(x.folder))
    if c == 'demo-media':
        from . import project; return out(project.download_demo_media(x.dest))
    if c == 'podcast-check':
        from . import podcast; r = podcast.check(x.unit); return out(r, r['ok'])
    if c in ('llm-check', 'draft', 'hybrid-review', 'judge', 'golden-draft', 'golden-judge'):
        from . import hybrid, llm
        ov = {k: getattr(x, k, None) for k in ('provider', 'model', 'base_url')}
        try:
            if c == 'llm-check': r = llm.check(llm.spec(x.role, **ov)); return out(r, r['ok'])
            if c == 'draft': return out(hybrid.draft(x.unit, x.role, **ov))
            if c == 'hybrid-review': return out(hybrid.review(x.unit, x.iterations))
            if c == 'judge': r = hybrid.judge(x.unit, **ov); return out(r, r['ok'])
            if c == 'golden-draft': return out(hybrid.golden_draft(x.label, x.role, **ov))
            if c == 'golden-judge': return out(hybrid.golden_judge(x.label, **ov))
        except llm.LLMError as e:
            raise SystemExit(str(e)) from None
    if c == 'llm-poc':
        from . import llm_research
        if x.plan: return out(llm_research.candidate_plan(x.models))
        r = llm_research.poc(x.models, label_prefix=x.label_prefix, base_url=x.base_url, allow_too_big=x.allow_too_big)
        return out(r, any(cand['status'] == 'ran' for cand in r['candidates']))
    if c == 'llm-decision':
        from . import llm_research
        return out(llm_research.decision({'claude': x.claude_label, 'hybrid': x.hybrid_label, 'local': x.local_label}, out=x.out))
    if c.startswith('lora-'):
        from . import lora
        if c == 'lora-dataset':
            r = lora.export_dataset(x.out, min_approved=x.min_approved); return out(r, r['ready'])
        if c == 'lora-config': return out(lora.training_config(x.base_model, x.dataset, x.out))
        if c == 'lora-compare':
            r = lora.compare(x.before_label, x.after_label, out_dir=x.out); return out(r, r['status'] == 'eligible')
    if c.startswith('golden-'):
        from . import golden
        if c == 'golden-new': return out(golden.new(x.id, x.source, x.adversarial))
        if c == 'golden-check': r = golden.check(); return out(r, r['ok'])
        if c == 'golden-eval': return out(golden.evaluate(x.label))
        if c == 'golden-blind': return out(golden.blind(x.label, x.seed))
        if c == 'golden-unblind': return out(golden.unblind(x.round))
        if c == 'golden-report': return out(golden.report())
        if c == 'golden-locale-report':
            from . import llm_research; return out(llm_research.locale_report(x.labels))
    if c == 'channel-import':
        from . import channel_import, learn
        if x.all:
            return out(channel_import.run_all(limit=x.limit))
        r = channel_import.run(x.platform, x.limit, source=x.source); r['learned'] = learn.build(); return out(r)
    if c == 'learn':
        from . import learn
        if x.rebuild:
            learn.build()
        d = learn.load()
        return out({'built_at': d.get('built_at'), 'lines': learn.lines(d), 'file': str(learn.learned_file()),
                    'next': 'Nothing learned yet: connect an account or run channel-import.' if not d.get('platforms') else None})
    if c.startswith('queue-'):
        from . import pubqueue as q
        if c == 'queue-add':
            from datetime import datetime
            return out(q.add(x.unit, x.platform, datetime.fromisoformat(x.at).astimezone() if x.at else None, x.privacy))
        if c == 'queue-run': r = q.run(max_jobs=x.max, dry_run=x.dry_run); return out(r, r['ok'])
        if c == 'queue-status': r = q.status(); return out(r, not r['attention'])
        if c == 'queue-plan': return out(q.plan(x.unit, x.platform))
        if c == 'queue-cancel': return out(q.cancel(x.id))
        if c == 'queue-resolve': return out(q.resolve(x.id, x.published))
    if c.startswith('config-'):
        try:
            from . import config_model as cm
        except ImportError:
            raise SystemExit('Needs the ui extra: pip install -e ".[ui]"') from None
        if c == 'config-check': r = cm.check(); return out(r, r['ok'])
        if c == 'config-backups': return out(cm.backups())
        if c == 'config-restore': r = cm.restore(x.name); return out(r, r['ok'])
    if c == 'hardware':
        from . import hardware; return out(hardware.recommend())
    if c == 'vision':
        from . import vision; return out(vision.analyze(x.unit))
    if c == 'vision-status':
        from . import vision; return out({'models': vision.status(), 'plan': vision.plan(), 'excluded': vision.catalog()['excluded']})
    if c == 'make':
        from . import make
        return make.main(([f'--topic={x.topic}'] if x.topic else []) + (['--today', x.today] if x.today else [])
                         + (['--resume', x.resume] if x.resume else []) + (['--approve'] if x.approve else [])
                         + (['--preview'] if x.preview else []) + (['--accept-checks'] if x.accept_checks else []))
    if c == 'dub':
        from . import dub; return dub.main([x.unit, x.language])
    if c.startswith('auto'):
        from . import autorun
        if c == 'autoproduce': r = autorun.autoproduce(wait=not x.no_wait); return out(r, r['ok'])
        if c == 'autorun-sync': r = autorun.sync(); return out(r, r['ok'])
        if c == 'autorun-status': return out(autorun.status())
    if c == 'setup-status':
        from . import onboard; st = onboard.state(); return out({**st, 'complete': onboard.complete(st), 'next': onboard.next_step(st)})
    if c == 'setup-install':
        from . import onboard
        if x.part == 'engine': return out(onboard.install_engine())
        if x.part == 'fonts': return out(onboard.install_fonts())
        if x.part == 'voice': return out(onboard.install_voice(True if x.cuda else None))
        if x.part == 'captions': return out(onboard.install_captions())
        if x.part == 'ollama': return out(onboard.install_ollama())
        if x.part == 'vision':
            from . import vision; return out(vision.install(dry_run=x.dry_run))
        if not x.model: raise SystemExit(f'--model is required for {x.part}')
        return out(onboard.install_local_ai(x.model) if x.part == 'local' else onboard.pull_model(x.model))
    if c == 'app':
        try:
            import PySide6  # noqa: F401
        except ImportError:  # an install without the gui extra keeps opening the previous window
            from . import desktop
            return desktop.main()
        from . import gui
        return gui.main([])
    if c == 'desktop':
        try:
            from . import desktop
        except ImportError:
            raise SystemExit('The app needs the ui and desktop extras: pip install -e ".[ui,desktop]"') from None
        return desktop.main()
    if c == 'serve':
        try:
            from . import serve
        except ImportError:
            raise SystemExit('The UI needs the ui extra: pip install -e ".[ui]"') from None
        serve.serve(x.host, x.port, x.open); return 0
    if c == 'preview-brand':
        from . import previews; return out(previews.brand())
    if c == 'preview-voice':
        from . import previews; r = previews.voice(x.text); return out(r, r['ok'])
    if c == 'split-upload': return out(split_upload(x.file, x.name, x.clean))
    if c.startswith('secrets-'):
        from . import vault
        r = vault.status() if c == 'secrets-status' else vault.refresh(x.name) if c == 'secrets-refresh' else vault.scan()
        return out(r, r['ok'])
    if c.startswith('metrics-'):
        from . import metrics as mt
        if c == 'metrics-due': return out(mt.plan(platform=x.platform))
        if c == 'metrics-collect': r = mt.collect(x.platform, dry_run=x.dry_run); return out(r, r['ok'])
        if c == 'metrics-manual':
            nums = {}
            for kv in x.set:
                k, _, v = kv.partition('=')
                try: nums[k] = float(v) if '.' in v else int(v)
                except ValueError: p.error(f'{kv}: use METRIC=NUMBER')
            return out(mt.manual(x.platform, x.video, nums, x.window))
        if c == 'metrics-export': return out(mt.export())
        if c == 'metrics-report': return out(mt.report(x.window, x.metric))
    if c == 'retention':
        from . import retention as rt
        if x.promote:
            if not (x.policy and x.incumbent is not None): p.error('--promote needs --policy and --incumbent')
            try: r = rt.promote(x.promote, json.loads(x.policy), x.incumbent, min_records=x.min_records)
            except ValueError as e: raise SystemExit(str(e)) from None
            return out(r, r['promote'])
        if x.all: return out(rt.report_all())
        if not x.unit: p.error('retention needs a unit or --all')
        r = rt.report(x.unit, x.curve); return out(r, r['ok'])
    if c == 'references':
        from . import references; r = references.check(x.unit); return out(r, r['ok'])
    if c == 'thumb-published':
        from . import thumbnails; return out(thumbnails.record(x.unit, x.variants, via=x.via, winner=x.winner))
    if c == 'thumbs-pending':
        from . import thumbnails; r = thumbnails.pending(); return out(r, r['ok'])
    if c == 'windows':
        from .windows import WINDOWS; return out(WINDOWS)
    if c.startswith('experiment-'):
        from . import experiments as ex
        if c == 'experiment-new': return out(ex.new(x.id))
        if c == 'experiment-check': r = ex.check(x.id); return out(r, r['ok'])
        if c == 'experiment-start': r = ex.start(x.id); return out(r, r['ok'])
        if c == 'experiment-assign':
            extra = {k: getattr(x, k) for k in ('archetype', 'topic', 'hook', 'batch')}
            return out(ex.assign(x.unit, x.id, x.variant, extra))
        if c == 'experiment-end': return out(ex.finish(x.id, x.status, x.result, x.decision))
        if c == 'experiment-log': return out(ex.log(x.out))
        from . import analysis, experiment_plans as plans
        def rows(source):
            if source:
                return read(source)
            from . import metrics as mt
            return mt.readings()
        if c == 'experiment-plan':
            if x.issue == 'list': return out({'phase5': {k: v['id'] for k, v in plans.PLANS.items()}, 'editing': sorted(plans.EDIT_PLANS)})
            if x.create: return out(plans.create(x.issue, logo_file=x.logo_file))
            if x.start: return out({'plan': plans.plan(x.issue)['id'], 'schedule': plans.schedule(x.issue, x.start)})
            return out(plans.plan(x.issue))
        if c == 'experiment-analyze':
            if x.issue: return out(plans.analyze(x.issue, rows(x.source)))
            if not (x.window and x.metric): p.error('experiment-analyze needs --issue or --window and --metric')
            return out(analysis.aggregate(rows(x.source), x.metric, x.window,
                                          tuple(g.strip() for g in x.group_by.split(',') if g.strip())))
        if c == 'experiment-ranker':
            r = analysis.ranker(rows(x.source), x.metric, x.window, x.field)
            return out({**r, 'decision_gate': analysis.ranker_decision(r, x.batches)})
        if c == 'experiment-model':
            r = analysis.train_offline(rows(x.source), x.target, x.window)
            if x.out and r.get('ready'):
                from .util import write as _write
                _write(x.out, r); r = {**r, 'file': str(x.out)}
            return out(r, bool(r.get('ready')))
    if c == 'master-check':
        from . import master
        if x.all: r = master.measure_all(); return out(r, not r['outside_contract'])
        if not x.unit: p.error('master-check needs a unit or --all')
        r = master.master_check(x.unit); return out(r, r['ok'])
    if c == 'metadata':
        from . import master; r = master.metadata(x.unit); return out(r, r['ok'])
    if c == 'cost-mark':
        from . import cost; return out(cost.mark(x.unit, x.step))
    if c == 'cost-import':
        from . import cost; return out(cost.import_usage(x.unit, x.transcripts))
    if c == 'cost-report':
        from . import cost; return out(cost.report())
    if c.startswith('bandit-'):
        from . import bandit
        if c == 'bandit-status': return out(bandit.status(seed=x.seed))
        if c == 'bandit-choose':
            st = bandit.load(); a = bandit.choose(st, seed=x.seed, floor=x.floor)
            bandit.record_assignment(a); return out(a)
        if c == 'bandit-update': r = bandit.weekly_update(force=x.force); return out(r, r['ok'])
    if c == 'ope-check':
        from . import ope
        rows, pending = ope.load_log(x.log)
        try:
            r = ope.promotion_gate(rows, json.loads(x.policy), x.incumbent, margin=x.margin,
                                   min_records=x.min_records, clip=x.clip)
        except ValueError as e:
            raise SystemExit(str(e)) from None
        return out({**r, 'pending_without_reward': pending}, r['promote'])
    if c.startswith('scheduler-'):
        from . import scheduler
        if c == 'scheduler-plan':
            from datetime import datetime
            r = scheduler.plan(x.unit, x.platform, datetime.fromisoformat(x.at), provider=x.provider,
                               dry_run=not x.send)
            return out(r, r['ok'])
        if c == 'scheduler-cost':
            return out(scheduler.record_cost(x.provider, x.channel, x.month, x.amount, x.currency, x.posts, x.note))
        if c == 'scheduler-cost-report': return out(scheduler.cost_report())
    if c.startswith('longform-'):
        from . import longform
        if c == 'longform-init': return out(longform.init(x.slug, x.topic, x.chapters, x.minutes, force=x.force))
        if c == 'longform-plan': return out(longform.plan(x.unit, x.chapters, x.minutes))
        if c == 'longform-check': r = longform.check(x.unit); return out(r, r['ok'])
        if c == 'longform-chapters': return out(longform.sync_chapters(x.unit))
    if c == 'local-first-check':
        from . import localfirst; r = localfirst.audit(); return out(r, r['ok'])


if __name__ == '__main__':
    raise SystemExit(main())
