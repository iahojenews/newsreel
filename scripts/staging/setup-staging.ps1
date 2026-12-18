# Sets up a staging (homologation) copy of newsreel on this Windows machine, apart from production.
#
# Usage (PowerShell 5.1 or 7):
#   powershell -ExecutionPolicy Bypass -File setup-staging.ps1 [-Dest <folder>] [-Branch release-beta] [-ProductionFolder <folder>] [-WithTts]
#
# What it does:
#   1. clones (or updates) the repository at -Branch (default: release-beta) into -Dest (default: ~\newsreel-beta);
#   2. creates its own .venv and installs newsreel from that checkout;
#   3. writes config\channel.json with "environment": "staging" (from -ProductionFolder's config when given,
#      with paths.episodes and paths.data reset to folders inside the staging copy);
#   4. copies brand\ from production (a copy, never a link) and, unless -WithTts, links production's
#      models\ and .venv-tts\ read-only so the 8 GB voice environment is not installed twice;
#   5. writes nr-staging.cmd, which runs newsreel with NEWSREEL_ENV=staging.
#
# It never reads or writes production's episodes\, data\ or tokens, and staging never publishes:
# newsreel refuses every real send when NEWSREEL_ENV=staging (docs/staging.md).
param(
  [string]$Dest = (Join-Path $HOME 'newsreel-beta'),
  [string]$Branch = 'release-beta',
  [string]$Repo = 'https://github.com/iahojenews/newsreel.git',
  [string]$ProductionFolder = '',
  [switch]$WithTts
)
$ErrorActionPreference = 'Stop'

if ($ProductionFolder -and ((Resolve-Path $ProductionFolder).Path -eq [IO.Path]::GetFullPath($Dest))) {
  throw 'The staging folder cannot be the production folder.'
}

# 1. Checkout
if (Test-Path (Join-Path $Dest '.git')) {
  git -C $Dest fetch origin $Branch
  git -C $Dest checkout $Branch
  git -C $Dest pull --ff-only origin $Branch
} else {
  git clone --branch $Branch $Repo $Dest
}
Set-Location $Dest

# 2. Video environment, engine and fonts (the regular installer, without the voice unless asked)
if ($WithTts) { & powershell -ExecutionPolicy Bypass -File install\install.ps1 -Full -NoOpen }
else { & powershell -ExecutionPolicy Bypass -File install\install.ps1 -SkipTts }

# 3. Staging configuration
$cfgSource = 'config\channel.example.json'
if ($ProductionFolder -and (Test-Path (Join-Path $ProductionFolder 'config\channel.json'))) {
  $cfgSource = Join-Path $ProductionFolder 'config\channel.json'
}
$py = '.\.venv\Scripts\python.exe'
& $py -c @"
import json, sys
src, dst = sys.argv[1], 'config/channel.json'
c = json.load(open(src, encoding='utf-8-sig'))
c['environment'] = 'staging'
c['paths'] = {'episodes': 'episodes', 'data': 'data'}
json.dump(c, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('config/channel.json written from', src, '(environment: staging)')
"@ $cfgSource

# 4. Brand (copied) and voice model (linked, read-only use)
if ($ProductionFolder) {
  $brand = Join-Path $ProductionFolder 'brand'
  if (Test-Path $brand) { Copy-Item $brand -Destination . -Recurse -Force; Write-Host 'brand\ copied from production.' }
  if (-not $WithTts) {
    foreach ($d in 'models', '.venv-tts') {
      $src = Join-Path $ProductionFolder $d
      if ((Test-Path $src) -and -not (Test-Path $d)) { New-Item -ItemType Junction -Path $d -Target $src | Out-Null; Write-Host "$d linked to production (read-only use)." }
    }
  }
}

# 5. Launcher
@"
@echo off
set NEWSREEL_ENV=staging
set NEWSREEL_ROOT=%~dp0
"%~dp0.venv\Scripts\python.exe" -m newsreel %*
"@ | Set-Content -Encoding ascii nr-staging.cmd

& .\nr-staging.cmd env
& .\nr-staging.cmd doctor
Write-Host "`nStaging ready in $Dest. Run commands with .\nr-staging.cmd <command> (e.g. .\nr-staging.cmd demo)."
