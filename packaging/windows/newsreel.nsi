; newsreel for Windows: a per-user setup .exe (no administrator rights), built on any OS with makensis by
; packaging/build_installers.py. It unpacks the app and runs install.ps1, which installs it into
; %LOCALAPPDATA%\Newsreel (keeping the channel's data on an update), adds the shortcuts and opens it.
Unicode true
!ifndef VERSION
  !define VERSION "0.0.0"
!endif
!ifndef SRC
  !define SRC "..\..\dist\windows\newsreel"
!endif
!ifndef OUT
  !define OUT "newsreel-setup.exe"
!endif
Name "newsreel"
OutFile "${OUT}"
Icon "newsreel.ico"
UninstallIcon "newsreel.ico"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Newsreel"
SetCompressor /SOLID lzma
ShowInstDetails show
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles
!define UNINST "Software\Microsoft\Windows\CurrentVersion\Uninstall\newsreel"

Section "newsreel"
  InitPluginsDir
  SetOutPath "$PLUGINSDIR\newsreel"
  File /r "${SRC}\*.*"
  DetailPrint "Instalando o newsreel ${VERSION} (alguns minutos na primeira vez)..."
  ; nsExec: no PowerShell window of its own, its output goes to the details list of this window
  nsExec::ExecToLog 'powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$PLUGINSDIR\newsreel\install.ps1" -NoLaunch'
  Pop $0
  SetOutPath "$TEMP"
  StrCmp $0 0 ok
    MessageBox MB_ICONSTOP "A instalação do newsreel falhou (código $0). Rode o instalador de novo; se repetir, mande um print da lista de detalhes desta janela."
    Abort
  ok:
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "${UNINST}" "DisplayName" "newsreel"
  WriteRegStr HKCU "${UNINST}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST}" "Publisher" "newsreel"
  WriteRegStr HKCU "${UNINST}" "DisplayIcon" "$INSTDIR\packaging\windows\newsreel.ico"
  WriteRegStr HKCU "${UNINST}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegDWORD HKCU "${UNINST}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST}" "NoRepair" 1
  DetailPrint "Pronto. Abrindo o newsreel..."
  SetOutPath "$INSTDIR"
  Exec '"$INSTDIR\.venv\Scripts\pythonw.exe" -m newsreel desktop'
SectionEnd

Section "Uninstall"
  ; the shortcuts and the app's code go; the channel's data (config, brand, episodes, data, models) stays
  Delete "$SMPROGRAMS\newsreel.lnk"
  Delete "$DESKTOP\newsreel.lnk"
  RMDir /r "$INSTDIR\.venv"
  RMDir /r "$INSTDIR\newsreel"
  Delete "$INSTDIR\uninstall.exe"
  DeleteRegKey HKCU "${UNINST}"
  MessageBox MB_ICONINFORMATION "O newsreel foi removido. Os dados do canal ficaram em $INSTDIR."
SectionEnd
