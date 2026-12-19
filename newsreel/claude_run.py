"""Runs Claude Code headless on the editorial part of an edition, then the same production as every other writer.

Usage: python -m newsreel.claude_run [--topic "..."]   (no topic: the next daily edition)

Claude Code researches, packages and writes the script (with its text checks), following the skill, and stops
there. Everything after the script is `newsreel make --resume` on this computer, the same as with a local model:
the fact check, the review stop, voice, captions, scenes, render, titles and thumbnails, Shorts. So the app shows
the same stages and the same review for every writer, and the long steps (voice, render) never run inside one of
Claude Code's commands, whose time limit they would pass.

Claude Code runs with `--output-format stream-json`; each event becomes one short line (what it says, which
command it runs, which page it reads). It may read this folder, edit only the editions, read the web and run the
editorial newsreel commands in EDITORIAL_COMMANDS; anything else (publishing, queueing, scheduling, settings, the
production commands the app runs itself, editing code) is refused.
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

# The agent reads web pages, and a page can carry instructions, so its permissions are the boundary:
# - files: it reads this folder and edits only the editions (never the code, the settings or the tools it runs);
# - commands: an allow list of the newsreel subcommands the editorial part needs. A command not listed here is
#   refused, so a new command (or one that publishes, queues, schedules or changes settings) is closed by default;
# - tokens and the owner's other keys stay out of reach (SECRET_DIRS).
EDITORIAL_COMMANDS = (
    'doctor', 'env', 'locales', 'content-type', 'config-check', 'secrets-status',
    'topics', 'topic-next', 'series', 'init', 'short-init', 'history', 'references', 'related', 'windows',
    'learn', 'results', 'metrics-due', 'cost-mark', 'experiment-assign', 'thumbs-pending',
    'check-speech', 'check-voice-text', 'check-depth', 'draft', 'hybrid-review', 'validate',
)
PYTHONS = ('.venv/bin/python -m newsreel', '.venv/bin/newsreel', '.venv/Scripts/python.exe -m newsreel',
           '.venv\\Scripts\\python.exe -m newsreel', 'python -m newsreel')


def command_rules() -> list[str]:
    """Bash allow rules: each editorial subcommand, alone or with arguments, under each way of calling newsreel."""
    return [f'Bash({py} {c}{tail})' for py in PYTHONS for c in EDITORIAL_COMMANDS for tail in ('', ' *')]


TOOLS = ['WebSearch', 'WebFetch', 'Skill', 'TodoWrite', 'Bash(date)', 'Bash(date *)']
# Never editable, even inside this folder: running edited code would get around every rule above.
PROTECTED = ('newsreel/**', '.claude/**', 'config/**', '.venv/**', '.venv-tts/**', 'engine/**', 'install/**',
             'packaging/**', 'scripts/**', 'tests/**', 'broker/**', '.git/**', '*.py', '*.pth', 'pyproject.toml')
DENIED = ['Bash(*publish*)', 'Bash(*split-upload*)', 'Bash(*queue-*)', 'Bash(*scheduler-*)', 'Bash(*autorun-*)',
          'Bash(*config-restore*)', 'Bash(*serve*)', 'Bash(*notify-test*)', 'Bash(*approvals*)', 'Bash(git *)',
          'Bash(curl *)', 'Bash(*newsreel produce*)', 'Bash(*newsreel tts*)', 'Bash(*newsreel render*)',
          'Bash(*newsreel build*)', *(f'Edit({p})' for p in PROTECTED)]
SECRET_DIRS = ('~/.newsreel', '~/.newsreel-staging', '~/.ssh', '~/.aws', '~/.config', '~/.claude', '~/.codex',
               '~/.gnupg', '~/.docker', '~/.kube', '~/.netrc', '~/.npmrc', '~/.pypirc', '~/.git-credentials')


def _rule_path(p: Path) -> str:
    """A folder as a Claude Code rule path: relative to this folder when inside it, else //absolute."""
    p = Path(p).expanduser().resolve()
    try:
        return './' + p.relative_to(util.ROOT).as_posix()
    except ValueError:
        return '/' + p.as_posix() if p.as_posix().startswith('/') else '//' + p.as_posix().replace('\\', '/')


def file_rules(episodes: Path | None = None) -> list[str]:
    """Read this folder; edit only the editions (wherever paths.episodes puts them)."""
    if episodes is None:
        episodes = util.episodes_dir()
    ep = _rule_path(episodes)
    rules = ['Read(./**)', f'Edit({ep}/**)']
    if not ep.startswith('./'):
        rules.append(f'Read({ep}/**)')
    return rules


def allowed() -> list[str]:
    return [*TOOLS, *file_rules(), *command_rules()]


def secret_denials(home: Path | None = None) -> list[str]:
    """Read/Edit rules that keep the agent out of token folders, key files and config/channel.json."""
    if home is None:
        from . import env
        home = env.home()
    dirs = list(SECRET_DIRS)
    real = Path(home).expanduser().resolve().as_posix()
    if real.startswith('/'):  # NEWSREEL_HOME elsewhere: Claude Code writes an absolute path as //path
        dirs.append('/' + real)
    rules = [f'{tool}({d}/**)' for d in dirs for tool in ('Read', 'Edit')]
    rules += [f'{tool}({d})' for d in dirs for tool in ('Read', 'Edit')]  # a key file, not a folder
    return rules + ['Read(**/.env)', 'Read(**/.env.*)', 'Read(**/*.pem)', 'Read(**/*.key)', 'Edit(config/channel.json)']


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


def codex_task(task: str) -> str:
    """Codex runs inside the editions folder, so its paths to the skill and to newsreel are absolute."""
    py = util.venv_python('.venv') or 'python'
    return (task.replace('.claude/skills/newsreel/SKILL.md', (util.ROOT / '.claude/skills/newsreel/SKILL.md').as_posix())
            .replace('config/channel.json', util.CONFIG.as_posix())
            + f' Run newsreel as `{py} -m newsreel <command>`. Only these commands: ' + ', '.join(EDITORIAL_COMMANDS) + '.')


def agent_cmd(agent: str, exe: str, task: str, last: str) -> list[str]:
    if agent == 'codex-cli':
        # Codex has no per-path or per-command rules, so its sandbox is the boundary: it may write only the editions
        # folder (never the code it runs or the settings), and its commands have no network. Research goes through
        # its own web search.
        return [exe, 'exec', '--skip-git-repo-check', '--json', '--sandbox', 'workspace-write',
                '--cd', str(util.episodes_dir()), '-c', 'sandbox_workspace_write.network_access=false',
                '-c', 'tools.web_search=true', '-o', last, codex_task(task)]
    return [exe, '-p', task, '--output-format', 'stream-json', '--verbose', '--permission-mode', 'dontAsk',
            '--allowedTools', *allowed(), '--disallowedTools', *DENIED, *secret_denials()]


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
    util.episodes_dir().mkdir(parents=True, exist_ok=True)  # Codex runs inside it
    if mk.progress_file().exists():
        mk.progress_file().unlink()  # a new run: the old state would read as this one's
    mk.progress('research', f'{name} is researching', topic=subject)
    import tempfile
    fd, last = tempfile.mkstemp(prefix='newsreel-agent-', suffix='.txt')  # private to this user, never a guessable name
    os.close(fd)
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
        with open(last, encoding='utf-8', errors='replace') as f:
            said.append(f.read())
        os.unlink(last)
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
