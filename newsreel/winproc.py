"""No console windows popping up on Windows.

The installed app runs without a console (pythonw). Every console program it starts from there (ffmpeg, node,
npm, git, tasklist, ollama, pip...) would get a new black window of its own that flashes on the owner's screen.
`hide_consoles()` makes every subprocess this process starts use CREATE_NO_WINDOW unless the call asked for a
console itself, so all output still goes where the call sends it (a job log, a pipe) and nothing shows.
"""
from __future__ import annotations

import os
import subprocess

_PATCHED = '_newsreel_no_window'


def hide_consoles(os_name=os.name, popen=None) -> bool:
    """Patches subprocess.Popen (once) on Windows. Returns True when the patch is in place."""
    cls = popen or subprocess.Popen
    if os_name != 'nt':
        return False
    if getattr(cls, _PATCHED, False):
        return True
    flag = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
    new_console = getattr(subprocess, 'CREATE_NEW_CONSOLE', 0x10)
    detached = getattr(subprocess, 'DETACHED_PROCESS', 0x08)
    init = cls.__init__

    def __init__(self, *args, **kwargs):
        cf = kwargs.get('creationflags', 0) or 0
        if not cf & (new_console | detached):  # CREATE_NO_WINDOW cannot be combined with these two
            kwargs['creationflags'] = cf | flag
        init(self, *args, **kwargs)

    cls.__init__ = __init__
    setattr(cls, _PATCHED, True)
    return True
