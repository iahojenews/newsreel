- Windows app: the shortcut (pythonw.exe, no console) closed before any window
  opened, because uvicorn's log setup called isatty() on a missing stdout.
  Output now goes to data/desktop.log when there is no console.
