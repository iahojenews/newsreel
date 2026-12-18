"""Runs Claude Code headless on the editorial part of an edition, then the same production as every other writer.

Usage: python -m newsreel.claude_run [--topic "..."]   (no topic: the next daily edition)

Claude Code researches, packages and writes the script (with its text checks), following the skill, and stops
there. Everything after the script is `newsreel make --resume` on this computer, the same as with a local model:
the fact check, the review stop, voice, captions, scenes, render, titles and thumbnails, Shorts. So the app shows
the same stages and the same review for every writer, and the long steps (voice, render) never run inside one of
Claude Code's commands, whose time limit they would pass.

Claude Code runs with `--output-format stream-json`; each event becomes one short line (what it says, which
command it runs, which page it reads). Only newsreel commands, file edits in this folder and web reading are
allowed; anything that publishes or uploads is denied, and so are the production commands the app runs itself.
A command the permissions refused is printed, so a stuck run says why.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from . import util

ALLOWED = ['Read', 'Write', 'Edit', 'Glob', 'Grep', 'WebSearch', 'WebFetch', 'Skill', 'TodoWrite',
           'Bash(.venv/bin/python -m newsreel *)', 'Bash(.venv/bin/newsreel *)',
           'Bash(.venv/Scripts/python.exe -m newsreel *)', 'Bash(.venv\\Scripts\\python.exe -m newsreel *)',
           'Bash(python -m newsreel *)', 'Bash(ls *)', 'Bash(dir *)', 'Bash(mkdir *)', 'Bash(date *)']
DENIED = ['Bash(*publish*)', 'Bash(*split-upload*)', 'Bash(*queue-run*)', 'Bash(git push*)', 'Bash(curl *)',
          'Bash(*newsreel produce*)', 'Bash(*newsreel tts*)', 'Bash(*newsreel render*)', 'Bash(*newsreel build*)']
# The agent reads web pages, and a page can carry instructions: it never reads the tokens or the owner's other keys,
# and never edits the channel's settings (the STOP text asks the same; these rules make it so).
SECRET_DIRS = ('~/.newsreel', '~/.newsreel-staging', '~/.ssh', '~/.aws', '~/.config/gcloud', '~/.claude', '~/.codex')


def secret_denials(home: Path | None = None) -> list[str]:
    """Read/Edit rules that keep the agent out of token folders and config/channel.json."""
    if home is None:
        from . import env
        home = env.home()
    dirs = list(SECRET_DIRS)
    real = Path(home).expanduser().resolve().as_posix()
    if real.startswith('/'):  # NEWSREEL_HOME elsewhere: Claude Code writes an absolute path as //path
        dirs.append('/' + real)
    rules = [f'{tool}({d}/**)' for d in dirs for tool in ('Read', 'Edit')]
    return rules + ['Read(**/.env)', 'Edit(config/channel.json)']
# Research and text checks are short; the limit is generous so a slow page or check is never cut.
CLAUDE_ENV = {'BASH_DEFAULT_TIMEOUT_MS': '600000', 'BASH_MAX_TIMEOUT_MS': '1800000'}

STOP = ("Stop when the script and its text checks are written (status \"scripted\"): do not synthesize the voice, "
        "make captions, build scenes or render, and do not run `newsreel produce`; this app does those next. "
        "Do not publish, upload or schedule anything on any platform, and do not change config/channel.json. "
        "Before each step, say in one short sentence what you are doing. "
        "At the very end print one line: UNIT: <path of the edition's episode.json>.")
FIRST_EPISODE = (
    "Write today's edition of this channel, following .claude/skills/newsreel/SKILL.md and the guide its table points "
    "to for producing an edition: research, packaging and the script, in the channel's language "
    "(channel.language in config/channel.json). " + STOP)
TOPIC_EPISODE = (
    "Write a special edition of this channel about this topic: {topic}. Follow .claude/skills/newsreel/SKILL.md "
    "(nr init --suffix for a special, research, packaging and the script), in the channel's language. " + STOP)
UNIT_LINE = re.compile(r'UNIT:\s*(\S+episode\.json)')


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
        denied = [f"{d.get('tool_name')}: {str((d.get('tool_input') or {}).get('command') or d.get('tool_input') or '')[:120]}"
                  for d in event.get('permission_denials') or []]
        note = ('\n' + 'Blocked by the permissions: ' + '; '.join(denied[:6])) if denied else ''
        return ('✗ ' if event.get('is_error') else '✓ ') + str(event.get('result') or '').strip()[:2000] + tail + note
    return None


def codex_line(event: dict) -> str | None:
    """One readable line for a `codex exec --json` event, or None to skip it."""
    item = event.get('item') or {}
    if event.get('type') == 'item.completed':
        kind = item.get('type') or item.get('item_type')
        if kind in ('agent_message', 'assistant_message'):
            return (item.get('text') or '').strip() or None
        if kind == 'command_execution':
            return f"→ Bash: {str(item.get('command'))[:160]}"
        if kind in ('web_search', 'file_change', 'mcp_tool_call'):
            return f"→ {kind}: {str(item.get('query') or item.get('changes') or item.get('tool') or '')[:160]}"
    if event.get('type') in ('turn.failed', 'error'):
        return '✗ ' + str((event.get('error') or {}).get('message') or event.get('message') or event)[:600]
    return None


def agent_cmd(agent: str, exe: str, task: str, last: str) -> list[str]:
    if agent == 'codex-cli':  # workspace writes and the network for research; nothing outside this folder
        return [exe, 'exec', '--skip-git-repo-check', '--json', '--sandbox', 'workspace-write',
                '-c', 'sandbox_workspace_write.network_access=true', '-c', 'tools.web_search=true', '-o', last, task]
    return [exe, '-p', task, '--output-format', 'stream-json', '--verbose', '--permission-mode', 'dontAsk',
            '--allowedTools', *ALLOWED, '--disallowedTools', *DENIED, *secret_denials()]


def find_unit(said: str, since: float) -> Path | None:
    """The edition the agent wrote: the UNIT: line it printed, else the newest episode.json with a script."""
    m = UNIT_LINE.search(said or '')
    if m:
        p = Path(m.group(1).strip('`"\''))
        p = p if p.is_absolute() else util.ROOT / p
        if p.exists():
            return p.resolve()
    cands = [f for f in util.episodes_dir().glob('*/episode.json') if f.stat().st_mtime >= since - 5]
    for f in sorted(cands, key=lambda f: f.stat().st_mtime, reverse=True):
        try:
            if util.read(f).get('script_turns'):
                return f.resolve()
        except (OSError, ValueError):
            pass
    return None


def main(argv: list[str]) -> int:
    from . import llm
    from . import make as mk
    topic = argv[1] if len(argv) > 1 and argv[0] == '--topic' else None
    agent = llm.agent_for('script') or 'claude-code'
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
    if (queued or {}).get('files'):
        task += ' Use as the only sources these files of the owner: ' + '; '.join(queued['files']) + '.'
    print(f"{pl['label']}" + (f" · {pl['series']['name']}" if pl.get('series') else '') + (f" · {subject}" if subject else ''), flush=True)
    name = 'Codex' if agent == 'codex-cli' else 'Claude Code'
    exe = llm.codex_exe() if agent == 'codex-cli' else util.claude_exe()
    if not exe:
        print(f'{name} is not installed on this computer.')
        mk.progress('research', 'Stopped', ok=False, detail=f'{name} is not installed on this computer.')
        return 127
    started = time.time()
    if mk.progress_file().exists():
        mk.progress_file().unlink()  # a new run: the old state would read as this one's
    mk.progress('research', f'{name} is researching', topic=subject)
    import tempfile
    last = os.path.join(tempfile.gettempdir(), f'newsreel-agent-{os.getpid()}.txt')
    p = subprocess.Popen(agent_cmd(agent, exe, task, last), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         text=True, encoding='utf-8', errors='replace', cwd=util.ROOT, env={**os.environ, **CLAUDE_ENV},
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    failed, said, stage = False, [], 'research'
    from .appcore import _STAGE_HINTS
    for raw in p.stdout:
        try:
            ev = json.loads(raw)
        except ValueError:
            if raw.strip():
                print(raw.rstrip(), flush=True)
            continue
        failed = failed or (ev.get('type') == 'result' and bool(ev.get('is_error'))) or ev.get('type') == 'turn.failed'
        text = codex_line(ev) if agent == 'codex-cli' else line(ev)
        if text:
            said.append(text)
            print(text, flush=True)
            if stage == 'research' and any(rx.search(text) for k, rx in _STAGE_HINTS if k == 'script'):
                stage = 'script'; mk.progress('script', f'{name} is writing the script')
    code = p.wait()
    if os.path.exists(last):
        said.append(open(last, encoding='utf-8', errors='replace').read()); os.unlink(last)
    if code or failed:
        mk.progress(stage, 'Stopped', ok=False, detail=f'{name} stopped before the script was ready. See the details.')
        return code or 1
    unit = find_unit('\n'.join(said), started)
    if not unit:
        print(f'{name} finished, but no edition with a script was found.', flush=True)
        mk.progress(stage, 'Stopped', ok=False, detail='No edition with a script was found.')
        return 1
    d = util.read(unit)
    if queued and not d.get('topic'):
        d['topic'] = queued; util.write(unit, d)  # the topic is marked done when the video is finished
    print(f'Script ready: {unit}. The rest is made on this computer.', flush=True)
    try:
        r = mk.resume(unit)
    except (SystemExit, llm.LLMError, OSError) as e:
        mk.progress('script', 'Stopped', ok=False, detail=str(e)[:300])
        print(str(e), flush=True); return 1
    return 0 if r.get('ok') else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
