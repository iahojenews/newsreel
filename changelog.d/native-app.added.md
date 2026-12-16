- `newsreel app`: the start of the native app (ADR-003), in Qt for Windows and macOS with each system's own look,
  light and dark mode, menu bar, About dialog and update check. Home, Channel, Brand, Schedule and Tools are native
  so far; the installers keep the web window until every screen is. Needs the new `gui` extra.
- The logic behind the screens moved from `serve.py` to `newsreel/appcore.py`, shared by the web UI and the app.
