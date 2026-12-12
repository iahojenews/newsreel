# newsreel installer for Windows (PowerShell 5.1 or 7).
# Usage, from the repository root:   powershell -ExecutionPolicy Bypass -File install\install.ps1
# By default it installs the minimum (system tools, .venv with the local UI) and opens the setup wizard in
# the browser, which installs the rest (video engine, fonts, voice, captions, a local LLM) step by step.
# Options: -Full (everything here, no wizard: for agents and servers), -SkipTts (with -Full: no voice),
#          -Cuda (PyTorch with CUDA 12.x in the voice environment), -NoOpen (do not start the UI)
param([switch]$Full, [switch]$SkipTts, [switch]$Cuda, [switch]$NoOpen)
if ($SkipTts) { $Full = $true }  # older calls (install.ps1 -SkipTts) meant a full install without the voice
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Need($cmd, $winget) {
  if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
    Write-Host "Installing $cmd ($winget) with winget..."
    winget install -e --id $winget --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
  }
}

# 1. System tools
Need python 'Python.Python.3.12'
Need node 'OpenJS.NodeJS.LTS'
Need ffmpeg 'Gyan.FFmpeg'
Need git 'Git.Git'

# 2. Main environment (.venv) with the local UI
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[ui]"

if (-not $Full) {
  if ($NoOpen) { Write-Host "`nDone. Start the setup wizard with: .venv\Scripts\python.exe -m newsreel serve --open"; exit 0 }
  Write-Host "`nOpening the setup wizard in your browser (Ctrl+C here stops it)..."
  .\.venv\Scripts\python.exe -m newsreel serve --open
  exit $LASTEXITCODE
}
.\.venv\Scripts\python.exe -m pip install -r install\requirements.txt   # Whisper: captions and voice check

# 3. Voice environment (.venv-tts): VoxCPM2 (~5 GB with the model)
if (-not $SkipTts) {
  if (-not (Test-Path .venv-tts)) { python -m venv .venv-tts }
  .\.venv-tts\Scripts\python.exe -m pip install --upgrade pip
  if ($Cuda) { .\.venv-tts\Scripts\python.exe -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128 }
  .\.venv-tts\Scripts\python.exe -m pip install -r install\requirements-tts.txt
  .\.venv-tts\Scripts\python.exe -c "import os; os.environ.setdefault('HF_HOME', r'$Root\models\hf'); from huggingface_hub import snapshot_download; snapshot_download('openbmb/VoxCPM2', local_dir=r'$Root\models\voxcpm')"
}

# 4. Video engine (HyperFrames + GSAP + icons) and the Chrome it renders with
Push-Location engine
npm ci --no-audit --no-fund
$env:HYPERFRAMES_NO_TELEMETRY = '1'
node node_modules\hyperframes\bin\hyperframes.mjs browser ensure
Pop-Location

# 5. Free fonts (OFL) and initial configuration
New-Item -ItemType Directory -Force brand\fonts | Out-Null
$fonts = @{ 'Sora.ttf' = 'ofl/sora/Sora%5Bwght%5D.ttf'; 'Manrope.ttf' = 'ofl/manrope/Manrope%5Bwght%5D.ttf'; 'Sora-OFL.txt' = 'ofl/sora/OFL.txt'; 'Manrope-OFL.txt' = 'ofl/manrope/OFL.txt' }
foreach ($f in $fonts.Keys) {
  if (-not (Test-Path "brand\fonts\$f")) { Invoke-WebRequest "https://github.com/google/fonts/raw/main/$($fonts[$f])" -OutFile "brand\fonts\$f" }
}
if (-not (Test-Path config\channel.json)) { Copy-Item config\channel.example.json config\channel.json; Write-Host 'Created config\channel.json: edit it with your channel data, including channel.language.' }

# 6. Check
.\.venv\Scripts\python.exe -m newsreel doctor
Write-Host "`nDone. Next: edit config\channel.json (or run: .venv\Scripts\python.exe -m newsreel serve --open) and record brand\voice\reference.wav (see docs\quickstart.md)."
