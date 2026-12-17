"""The native newsreel app (ADR-003): Qt widgets, drawn by the operating system's own style (Windows 11 on
Windows, Aqua on macOS), on top of the same logic as the web UI (`newsreel.appcore`). Needs the `gui` extra
(PySide6-Essentials). Run it with `newsreel app`.
"""
from __future__ import annotations


def main(argv=None) -> int:
    from .app import run
    return run(argv)
