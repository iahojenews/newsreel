- Job output in the local UI is cleaned for reading: ANSI escapes removed,
  carriage-return progress redraws collapsed to the latest line, and only the
  last 40 lines shown, so an `ollama pull` reads as progress instead of a wall
  of escape codes. Child processes also run with NO_COLOR/TERM=dumb.
- Setup language-model step is now one clear choice — the local model already
  downloaded (picked automatically, preselected, nothing else to select),
  Claude, or hybrid — instead of provider/mode/model selects that could
  contradict each other. Installed models show a check instead of a Download
  button, and the Model page preselects the installed model too.
