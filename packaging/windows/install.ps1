# newsreel for Windows: copies the app into %LOCALAPPDATA%\Newsreel (keeping the channel's data on an update),
# installs its Python environment with uv and adds newsreel to the Start menu and the desktop. No administrator rights.
$ErrorActionPreference = 'Stop'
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
Write-Host "Instalando o newsreel $version em $app"
New-Item -ItemType Directory -Force -Path $app | Out-Null
# keep.txt: a line ending in / is a folder, any other line a file (both stay untouched on an update)
$xd = @(); $xf = @()
foreach ($line in Get-Content $keepFile) {
  $k = $line.Trim(); if (-not $k) { continue }
  $path = Join-Path $app ($k.Trim('/').Replace('/', '\'))
  if ($k.EndsWith('/')) { $xd += $path } else { $xf += $path }
}
# /E copies and never deletes: the channel's data in the app folder is never at risk
robocopy $src $app /E /NFL /NDL /NJH /NJS /NP /XD $xd /XF $xf | Out-Null
if ($LASTEXITCODE -ge 8) { throw "A copia falhou (robocopy $LASTEXITCODE)." }
$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) {
  Write-Host 'Instalando o uv (gerenciador de Python)...'
  $env:UV_NO_MODIFY_PATH = '1'
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
  $uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
}
Set-Location $app
$py = Join-Path $app '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { & $uv venv --seed --python 3.12 .venv; if ($LASTEXITCODE) { throw 'Nao foi possivel criar o ambiente Python.' } }
$env:SETUPTOOLS_SCM_PRETEND_VERSION = $version
& $uv pip install --python $py -e '.[ui,research,desktop]'
if ($LASTEXITCODE) { throw 'A instalacao das dependencias falhou.' }
$pyw = Join-Path $app '.venv\Scripts\pythonw.exe'
$shell = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
  $lnk = $shell.CreateShortcut((Join-Path $dir 'newsreel.lnk'))
  $lnk.TargetPath = $pyw; $lnk.Arguments = '-m newsreel desktop'; $lnk.WorkingDirectory = $app
  $ico = Join-Path $app 'packaging\windows\newsreel.ico'; if (Test-Path $ico) { $lnk.IconLocation = $ico }
  $lnk.Save()
}
Write-Host 'Pronto. Abrindo o newsreel...'
Start-Process $pyw -ArgumentList '-m newsreel desktop' -WorkingDirectory $app
