"""Runs Claude Code headless on one task and prints its progress as plain lines a person can follow.

Usage: python -m newsreel.claude_run [--topic "..."]   (no topic: the next daily edition)

Claude Code runs with `--output-format stream-json`; each event becomes one short line (what it says, which
command it runs, which page it reads). Only newsreel commands, file edits in this folder and web reading are
allowed, and anything that publishes or uploads is denied: the first episode stays on this computer.
"""
from __future__ import annotations

import json
import subprocess
import sys

from . import util

ALLOWED = ['Read', 'Write', 'Edit', 'Glob', 'Grep', 'WebSearch', 'WebFetch', 'Skill', 'TodoWrite',
           'Bash(.venv/bin/python -m newsreel *)', 'Bash(.venv/bin/newsreel *)',
           'Bash(.venv/Scripts/python.exe -m newsreel *)', 'Bash(python -m newsreel *)',
           'Bash(ls *)', 'Bash(mkdir *)', 'Bash(date *)']
DENIED = ['Bash(*publish*)', 'Bash(*split-upload*)', 'Bash(*queue-run*)', 'Bash(git push*)', 'Bash(curl *)']

FIRST_EPISODE = (
    "Produce today's edition of this channel end to end, following .claude/skills/newsreel/SKILL.md and the guide "
    "its table points to for producing an edition: research, script, voice, captions, scenes and render. "
    "Write in the channel's language (channel.language in config/channel.json). "
    "Do not publish, upload or schedule anything on any platform, and do not change config/channel.json. "
    "Before each step, say in one short sentence what you are doing. When done, print the path of the rendered video.")


def line(event: dict) -> str | None:
    """One readable line for a stream-json event, or None to skip it."""
    kind = event.get('type')
    if kind == 'assistant':
        out = []
        for c in (event.get('message') or {}).get('content') or []:
            if c.get('type') == 'text' and c.get('text', '').strip():
                out.append(c['text'].strip())
            elif c.get('type') == 'tool_use':
                i = c.get('input') or {}
                what = i.get('description') or i.get('command') or i.get('query') or i.get('url') or i.get('file_path') or ''
                out.append(f"→ {c.get('name')}: {str(what)[:160]}")
        return '\n'.join(out) or None
    if kind == 'result':
        cost = event.get('total_cost_usd')
        tail = f" (US$ {cost:.2f})" if isinstance(cost, (int, float)) else ''
        return ('✗ ' if event.get('is_error') else '✓ ') + str(event.get('result') or '').strip()[:2000] + tail
    return None


TOPIC_EPISODE = (
    "Produce a special edition of this channel about this topic: {topic}. Follow .claude/skills/newsreel/SKILL.md "
    "(nr init --suffix for a special, research, script, voice, captions, scenes and render), in the channel's language. "
    "Do not publish, upload or schedule anything on any platform, and do not change config/channel.json. "
    "Before each step, say in one short sentence what you are doing. When done, print the path of the rendered video.")


def main(argv: list[str]) -> int:
    topic = argv[1] if len(argv) > 1 and argv[0] == '--topic' else None
    queued = None
    if not topic:  # the topic queue first: a topic due today (or the next undated one) becomes the edition
        from . import topics as tq
        try:
            queued = (tq.next_topic() or {}).get('topic')
        except (SystemExit, OSError, ValueError):
            queued = None
    from . import series
    pl = series.plan(queued or ({'subject': topic} if topic else None))
    subject = topic or (queued or {}).get('subject')
    task = (TOPIC_EPISODE.replace('{topic}', subject) if subject else FIRST_EPISODE) + ' ' + series.brief(pl)
    from .util import cfg
    if cfg('review.before_voice'):
        task += (' The owner reviews every script before the voice: stop once the script and its checks are written '
                 '(status "scripted"), do not synthesize the voice nor render; the app goes on after the approval.')
    if (queued or {}).get('files'):
        task += ' Use as the only sources these files of the owner: ' + '; '.join(queued['files']) + '.'
    print(f"{pl['label']}" + (f" · {pl['series']['name']}" if pl.get('series') else '') + (f" · {subject}" if subject else ''), flush=True)
    exe = util.claude_exe()
    if not exe:
        print('Claude Code (the `claude` command) is not installed on this computer.')
        return 127
    cmd = [exe, '-p', task, '--output-format', 'stream-json', '--verbose', '--permission-mode', 'dontAsk',
           '--allowedTools', *ALLOWED, '--disallowedTools', *DENIED]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         text=True, encoding='utf-8', errors='replace')
    failed = False
    for raw in p.stdout:
        try:
            ev = json.loads(raw)
        except ValueError:
            if raw.strip():
                print(raw.rstrip(), flush=True)
            continue
        failed = failed or (ev.get('type') == 'result' and bool(ev.get('is_error')))
        text = line(ev)
        if text:
            print(text, flush=True)
    code = p.wait()
    if queued and not code and not failed:
        from . import topics as tq
        try:
            tq.done(queued['id'])
        except (SystemExit, OSError):
            pass
    return code or (1 if failed else 0)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
