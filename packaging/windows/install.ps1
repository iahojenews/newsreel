# Newsreel for Windows: copies the app into %LOCALAPPDATA%\Newsreel (keeping the channel's data on an update),
# installs its Python environment with uv and adds Newsreel to the Start menu and the desktop. No administrator rights.
param([switch]$NoLaunch)  # -NoLaunch: the setup .exe opens the app itself, from its own window
$ErrorActionPreference = 'Stop'
$UvVersion = '0.14.0'  # the uv installer comes from that GitHub release, never from a "latest" script (same in launcher.sh)
$UvInstallerSha256 = 'e4ab7a4097f3b735d0b4bf472ef1887a25a383c5b244d966f090ac35530b1535'  # of uv-installer.ps1 $UvVersion: run only if it matches
# Run from the built installer (an app\ folder beside this script) or from the repository itself
# (GitHub's "Download ZIP" of a branch: packaging\windows\ inside it).
$src = Join-Path $PSScriptRoot 'app'
$keepFile = Join-Path $PSScriptRoot 'keep.txt'
if (-not (Test-Path $src)) {
  $src = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
  $keepFile = Join-Path $src 'packaging\keep.txt'
}
$app = Join-Path $env:LOCALAPPDATA 'Newsreel'
$vf = Join-Path $src 'VERSION'
$version = if (Test-Path $vf) { (Get-Content $vf).Trim() } else { '0.2.1.dev0' }
Write-Host "Instalando o Newsreel $version em $app"
New-Item -ItemType Directory -Force -Path $app | Out-Null
# An open Newsreel holds files of its environment: close it before updating (its data is saved as it goes)
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -like '*-m newsreel*' } |
  ForEach-Object { Write-Host 'Fechando o Newsreel aberto para atualizar...'; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
# keep.txt: a line ending in / is a folder, any other line a file (both stay untouched on an update)
$xd = @(); $xf = @()
foreach ($line in Get-Content $keepFile) {
  $k = $line.Trim(); if (-not $k) { continue }
  $path = Join-Path $app ($k.Trim('/').Replace('/', '\'))
  if ($k.EndsWith('/')) { $xd += $path } else { $xf += $path }
}
# /E copies and never deletes: the channel's data in the app folder is never at risk
robocopy $src $app /E /NFL /NDL /NJH /NJS /NP /XD $xd /XF $xf | Out-Null
if ($LASTEXITCODE -ge 8) { throw "A cópia falhou (robocopy $LASTEXITCODE)." }
$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) {
  Write-Host 'Baixando o instalador de componentes (uv)...'
  $env:UV_NO_MODIFY_PATH = '1'
  $uvi = Join-Path ([IO.Path]::GetTempPath()) ("uv-installer-" + [guid]::NewGuid() + '.ps1')
  Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-installer.ps1" -OutFile $uvi
  if ((Get-FileHash -Algorithm SHA256 $uvi).Hash.ToLower() -ne $UvInstallerSha256) { Remove-Item $uvi -Force; throw 'O instalador do uv não confere com o esperado.' }
  powershell -NoProfile -ExecutionPolicy Bypass -File $uvi
  Remove-Item $uvi -Force
  $uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
}
Set-Location $app
$py = Join-Path $app '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { & $uv venv --seed --python 3.12 .venv; if ($LASTEXITCODE) { throw 'Não foi possível preparar o ambiente do Newsreel.' } }
$env:SETUPTOOLS_SCM_PRETEND_VERSION = $version
# the exact versions this release was tested with, each checked against its hash (scripts/lock_requirements.py)
& $uv pip install --python $py --require-hashes -r packaging\requirements.lock
if ($LASTEXITCODE) { throw 'A instalação dos componentes falhou.' }
& $uv pip install --python $py --no-deps -e .
if ($LASTEXITCODE) { throw 'A instalação dos componentes falhou.' }
$pyw = Join-Path $app '.venv\Scripts\pythonw.exe'
$shell = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
  $old = Join-Path $dir 'newsreel.lnk'  # the name before 0.4: the Start menu shows the file name
  if ((Get-ChildItem $dir -Filter 'newsreel.lnk').Name -ceq 'newsreel.lnk') { Remove-Item $old -Force }
  $lnk = $shell.CreateShortcut((Join-Path $dir 'Newsreel.lnk'))
  $lnk.TargetPath = $pyw; $lnk.Arguments = '-m newsreel app'; $lnk.WorkingDirectory = $app
  $ico = Join-Path $app 'packaging\windows\newsreel.ico'; if (Test-Path $ico) { $lnk.IconLocation = $ico }
  $lnk.Save()
}
# the shortcuts carry the app's own ID, so the taskbar shows Newsreel's icon and pins Newsreel, not pythonw.exe
try { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $app 'packaging\windows\set-appid.ps1') } catch { Write-Host 'Atalhos sem o ID do app (o ícone da barra de tarefas pode sair genérico).' }
if (-not $NoLaunch) {
  Write-Host 'Pronto. Abrindo o Newsreel...'
  Start-Process $pyw -ArgumentList '-m newsreel app' -WorkingDirectory $app
} else { Write-Host 'Pronto.' }
