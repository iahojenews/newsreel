"""Runs one command of the local UI as its own process, so it outlives the page and the server.

    python -m newsreel.jobrun <status.json> -- <command...>

The UI starts this detached (its own session, output to a log file next to the status file). It runs the
command, then writes the exit code into the status file. The server only reads the log and the status, so
a reload, a closed tab or a restart of `newsreel serve` never stops an install halfway.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def main(argv=None) -> int:
    from . import winproc
    winproc.hide_consoles()  # nothing it starts opens a window on Windows
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 3 or argv[1] != '--':
        print('usage: python -m newsreel.jobrun <status.json> -- <command...>', file=sys.stderr)
        return 2
    status, cmd = Path(argv[0]), argv[2:]
    meta = json.loads(status.read_text(encoding='utf-8')) if status.exists() else {}
    meta.update(runner_pid=os.getpid(), state='running')
    _write(status, meta)
    cancelled = []
    if hasattr(signal, 'SIGTERM'):  # "Cancel" in the UI signals the whole group: the command stops, this records it
        signal.signal(signal.SIGTERM, lambda *_: cancelled.append(True))
    try:
        code = subprocess.call(cmd)  # inherits this process's stdout/stderr: the job's log file
    except OSError as e:
        print(f'could not start: {e}', flush=True)
        code = 127
    if cancelled:
        print('Cancelled.', flush=True)
    meta.update(state='cancelled' if cancelled else 'done' if code == 0 else 'failed', code=code, ended=time.time())
    _write(status, meta)
    return code


def _write(path: Path, data: dict):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data), encoding='utf-8')
    os.replace(tmp, path)


if __name__ == '__main__':
    raise SystemExit(main())
