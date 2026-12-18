"""Production and the publishing queue on their own, from the schedule in channel.json, without the app open.

The Schedule page saves when an episode is made (`schedule.produce_at`, kept true to the "hours before" rule by
the config model) and `schedule.auto_produce`. With it on, `sync()` writes two tasks of the operating system for
the channel; with it off, it removes them:

- **produce**: every day at `produce_at`, `newsreel autoproduce`. It makes an episode only when one is due (an
  episode day within the next 24 hours, or fewer finished episodes waiting than `batch_ahead` in batch mode) and
  never publishes: what it makes waits in Episodes for the review and the approval, as a production started
  from Home does. It shows up in the app like one, because it runs through the same job files.
- **publish queue**: every 15 minutes, `newsreel queue-run`, so a post the owner scheduled goes out at its time
  with the app closed. Only what the owner queued is sent, and staging still sends nothing.

Windows: Task Scheduler (`schtasks /Create /XML`, with "run as soon as possible after a missed start" and "wake
the computer to run"). macOS: launchd agents in ~/Library/LaunchAgents. Linux: the user's crontab. Each channel has
tasks of its own (`--channel <name>`). `newsreel autorun-status` says what is installed; `autorun-sync` (re)writes it.
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from . import util
from .util import ROOT, cfg

QUEUE_MINUTES = 15
MARK = '# newsreel-autorun'


# ------------------------------------------------------------------ what runs
def enabled() -> bool:
    return bool(cfg('schedule.auto_produce'))


def _slug() -> str:
    return util.CHANNEL or 'default'


def task_name(kind: str) -> str:
    """The name of a task in the operating system: one per kind (produce, queue) and channel."""
    return f'Newsreel {kind} ({_slug()})'


def launcher() -> str:
    """The Python the tasks run: pythonw.exe on Windows (no console window), else the app's own."""
    exe = Path(sys.executable)
    if os.name == 'nt' and exe.name.lower() == 'python.exe' and (exe.parent / 'pythonw.exe').exists():
        return str(exe.parent / 'pythonw.exe')
    return str(exe)


def argv(kind: str) -> list[str]:
    chan = ['--channel', util.CHANNEL] if util.CHANNEL else []
    return [launcher(), '-m', 'newsreel', *chan, 'autoproduce' if kind == 'produce' else 'queue-run']


def _hhmm() -> tuple[int, int]:
    h, m = (int(x) for x in (cfg('schedule.produce_at') or '23:00').split(':')[:2])
    return h, m


# ------------------------------------------------------------------ is an episode due?
def _tz():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(cfg('channel.timezone') or 'UTC')
    except Exception:  # noqa: BLE001 - an unknown zone falls back to the computer's
        return None


def waiting_episodes() -> int:
    """Finished episodes not yet published (what a batch keeps ready)."""
    from . import appcore
    return sum(1 for u in appcore.units() if u.get('kind') == 'episode' and u.get('video') and not u.get('published') and not u.get('example'))


def due(now: datetime | None = None) -> tuple[bool, str]:
    """(make an episode now?, why), by the schedule."""
    from . import appcore
    now = now or datetime.now(_tz())
    if (cfg('schedule.produce_mode') or 'fixed') == 'batch':
        have, want = waiting_episodes(), int(cfg('schedule.batch_ahead') or 3)
        return (have < want, f'{have} of {want} episodes made ahead')
    nxt = appcore.next_publish(now)
    if nxt is None:
        return False, 'no episode day in the schedule'
    if nxt - now <= timedelta(hours=24):
        return True, f'episode due {nxt:%Y-%m-%d %H:%M}'
    return False, f'next episode {nxt:%Y-%m-%d %H:%M}'


def next_run(now: datetime | None = None) -> datetime | None:
    """When the produce task next makes an episode (it runs daily and skips the days nothing is due)."""
    if not enabled():
        return None
    tz = _tz(); now = now or datetime.now(tz)
    h, m = _hhmm()
    for add in range(9):
        at = (now + timedelta(days=add)).replace(hour=h, minute=m, second=0, microsecond=0)
        if at > now and ((cfg('schedule.produce_mode') or 'fixed') == 'batch' or due(at)[0]):
            return at
    return None


def autoproduce(wait: bool = True, poll: float = 15.0) -> dict:
    """What the produce task runs: a production when one is due, through the same job the Start button starts."""
    from . import appcore
    if not enabled():
        return {'ok': True, 'started': False, 'why': 'automatic production is off (Schedule)'}
    go, why = due()
    if not go:
        return {'ok': True, 'started': False, 'why': why}
    prod = appcore.production_state()
    if prod and prod['job']['state'] == 'running':
        return {'ok': True, 'started': False, 'why': 'a production is already running'}
    job, err = appcore.start_production()
    if err:
        try:
            from . import notify
            notify.send('Automatic production did not start', err)
        except Exception:  # noqa: BLE001 - a notice failing changes nothing
            pass
        return {'ok': False, 'started': False, 'why': err}
    while wait and job and job.get('state') == 'running':  # the task stays open while the episode is made
        time.sleep(poll)
        appcore._refresh(job)
    return {'ok': True, 'started': True, 'why': why, 'job': job['id'] if job else None, 'state': (job or {}).get('state')}


# ------------------------------------------------------------------ the operating system's tasks
def windows_xml(kind: str, cmd: list[str], hh: int = 23, mm: int = 0) -> str:
    """A Task Scheduler definition: produce daily at hh:mm, the queue every 15 minutes; both catch up after a missed
    start, the produce one wakes the computer, and neither has a time limit (an episode can take hours)."""
    exe, args = cmd[0], subprocess.list2cmdline(cmd[1:])
    start = f'2026-01-01T{hh:02d}:{mm:02d}:00'
    if kind == 'produce':
        trigger = (f'<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>'
                   '<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>')
    else:
        trigger = (f'<TimeTrigger><Repetition><Interval>PT{QUEUE_MINUTES}M</Interval><StopAtDurationEnd>false</StopAtDurationEnd>'
                   f'</Repetition><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled></TimeTrigger>')
    return ('<?xml version="1.0" encoding="UTF-16"?>\n'
            '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">'
            f'<RegistrationInfo><Description>{escape(task_name(kind))}: newsreel, from the channel schedule</Description></RegistrationInfo>'
            f'<Triggers>{trigger}</Triggers>'
            '<Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>'
            '<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>'
            '<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable>'
            f'<WakeToRun>{"true" if kind == "produce" else "false"}</WakeToRun><ExecutionTimeLimit>PT0S</ExecutionTimeLimit>'
            '<Enabled>true</Enabled></Settings>'
            f'<Actions Context="Author"><Exec><Command>{escape(exe)}</Command><Arguments>{escape(args)}</Arguments>'
            f'<WorkingDirectory>{escape(str(ROOT))}</WorkingDirectory></Exec></Actions></Task>')


def launchd_label(kind: str) -> str:
    return f'news.newsreel.{_slug()}.{kind}'


def launchd_plist(kind: str, cmd: list[str], hh: int = 23, mm: int = 0) -> str:
    args = ''.join(f'<string>{escape(a)}</string>' for a in cmd)
    when = (f'<key>StartCalendarInterval</key><dict><key>Hour</key><integer>{hh}</integer><key>Minute</key><integer>{mm}</integer></dict>'
            if kind == 'produce' else f'<key>StartInterval</key><integer>{QUEUE_MINUTES * 60}</integer>')
    log = util.data_dir() / f'autorun-{kind}.log'
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
            '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict>'
            f'<key>Label</key><string>{launchd_label(kind)}</string><key>ProgramArguments</key><array>{args}</array>'
            f'<key>WorkingDirectory</key><string>{escape(str(ROOT))}</string>{when}'
            f'<key>StandardOutPath</key><string>{escape(str(log))}</string><key>StandardErrorPath</key><string>{escape(str(log))}</string>'
            '</dict></plist>\n')


def cron_lines(hh: int = 23, mm: int = 0) -> list[str]:
    q = ' '.join(subprocess.list2cmdline([a]) for a in argv('queue'))
    p = ' '.join(subprocess.list2cmdline([a]) for a in argv('produce'))
    tag = f'{MARK} {_slug()}'
    return [f'{mm} {hh} * * * cd {subprocess.list2cmdline([str(ROOT)])} && {p} {tag}',
            f'*/{QUEUE_MINUTES} * * * * cd {subprocess.list2cmdline([str(ROOT)])} && {q} {tag}']


def _run(cmd, **kw):
    kw.setdefault('creationflags', getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def _system() -> str:
    return platform.system()


def install(run=_run, kinds=('produce', 'queue')) -> dict:
    hh, mm = _hhmm(); done = []
    sysname = _system()
    if sysname == 'Windows':
        import tempfile
        for kind in kinds:
            with tempfile.NamedTemporaryFile('w', suffix='.xml', delete=False, encoding='utf-16') as f:
                f.write(windows_xml(kind, argv(kind), hh, mm)); path = f.name
            try:
                r = run(['schtasks', '/Create', '/F', '/TN', task_name(kind), '/XML', path])
            finally:
                Path(path).unlink(missing_ok=True)
            if r.returncode:
                return {'ok': False, 'error': (r.stderr or r.stdout or '').strip() or 'schtasks failed', 'installed': done}
            done.append(task_name(kind))
    elif sysname == 'Darwin':
        agents = Path.home() / 'Library' / 'LaunchAgents'; agents.mkdir(parents=True, exist_ok=True)
        for kind in kinds:
            f = agents / f'{launchd_label(kind)}.plist'
            run(['launchctl', 'unload', str(f)])
            f.write_text(launchd_plist(kind, argv(kind), hh, mm), encoding='utf-8')
            r = run(['launchctl', 'load', str(f)])
            if r.returncode:
                return {'ok': False, 'error': (r.stderr or '').strip() or 'launchctl failed', 'installed': done}
            done.append(launchd_label(kind))
    else:
        old = run(['crontab', '-l']).stdout or ''
        mine = [ln for ln in old.splitlines() if ln.endswith(f'{MARK} {_slug()}')]
        keep = [ln for ln in old.splitlines() if ln not in mine]
        want = [ln for ln, kind in zip(cron_lines(hh, mm), ('produce', 'queue')) if kind in kinds or ln in mine]
        r = run(['crontab', '-'], input='\n'.join([*keep, *want]) + '\n')
        if r.returncode:
            return {'ok': False, 'error': (r.stderr or '').strip() or 'crontab failed', 'installed': done}
        done += ['crontab']
    return {'ok': True, 'installed': done, 'at': f'{hh:02d}:{mm:02d}'}


def remove(run=_run, kinds=('produce', 'queue')) -> dict:
    sysname = _system()
    if sysname == 'Windows':
        for kind in kinds:
            run(['schtasks', '/Delete', '/F', '/TN', task_name(kind)])
    elif sysname == 'Darwin':
        for kind in kinds:
            f = Path.home() / 'Library' / 'LaunchAgents' / f'{launchd_label(kind)}.plist'
            if f.exists():
                run(['launchctl', 'unload', str(f)]); f.unlink()
    else:
        old = run(['crontab', '-l']).stdout or ''
        word = {'produce': 'autoproduce', 'queue': 'queue-run'}
        keep = [ln for ln in old.splitlines() if not (ln.endswith(f'{MARK} {_slug()}') and any(word[k] in ln for k in kinds))]
        if keep != old.splitlines():
            run(['crontab', '-'], input='\n'.join(keep) + '\n')
    return {'ok': True, 'removed': list(kinds)}


def installed(run=_run) -> bool:
    sysname = _system()
    if sysname == 'Windows':
        return run(['schtasks', '/Query', '/TN', task_name('produce')]).returncode == 0
    if sysname == 'Darwin':
        return (Path.home() / 'Library' / 'LaunchAgents' / f'{launchd_label("produce")}.plist').exists()
    return any(ln.endswith(f'{MARK} {_slug()}') for ln in (run(['crontab', '-l']).stdout or '').splitlines())


def queue_installed(run=_run) -> bool:
    sysname = _system()
    if sysname == 'Windows':
        return run(['schtasks', '/Query', '/TN', task_name('queue')]).returncode == 0
    if sysname == 'Darwin':
        return (Path.home() / 'Library' / 'LaunchAgents' / f'{launchd_label("queue")}.plist').exists()
    return any(ln.endswith(f'{MARK} {_slug()}') and 'queue-run' in ln for ln in (run(['crontab', '-l']).stdout or '').splitlines())


def ensure_queue(run=_run) -> dict:
    """The publishing-queue task alone, for a post the owner scheduled: it goes out at its time with the app closed."""
    try:
        return {'ok': True, 'installed': []} if queue_installed(run) else install(run, kinds=('queue',))
    except OSError as e:
        return {'ok': False, 'error': str(e)}


def sync(run=_run) -> dict:
    """Makes the operating system match the schedule: both tasks with automatic production on; with it off, the produce
    task goes and the queue task stays (it sends only what the owner scheduled, and nothing when nothing is due)."""
    try:
        return install(run) if enabled() else remove(run, kinds=('produce',))
    except OSError as e:
        return {'ok': False, 'error': str(e)}


def status(run=_run) -> dict:
    nxt = next_run()
    try:
        inst = installed(run)
    except OSError:
        inst = False
    return {'enabled': enabled(), 'installed': inst, 'next': nxt.isoformat(timespec='minutes') if nxt else None,
            'produce_at': cfg('schedule.produce_at')}
