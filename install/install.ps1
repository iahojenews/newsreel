# Instalador do newsreel no Windows (PowerShell 5.1 ou 7).
# Uso, na raiz do repositório:   powershell -ExecutionPolicy Bypass -File install\install.ps1
# Opções: -SkipTts (não instala a voz), -Cuda (instala o PyTorch com CUDA 12.x no ambiente da voz)
param([switch]$SkipTts, [switch]$Cuda)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Need($cmd, $winget) {
  if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
    Write-Host "Instalando $cmd ($winget) pelo winget..."
    winget install -e --id $winget --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
  }
}

# 1. Ferramentas do sistema
Need python 'Python.Python.3.12'
Need node 'OpenJS.NodeJS.LTS'
Need ffmpeg 'Gyan.FFmpeg'
Need git 'Git.Git'

# 2. Ambiente de vídeo (.venv): Whisper, montagem, validação
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r install\requirements.txt

# 3. Ambiente de voz (.venv-tts): VoxCPM2 (~5 GB com o modelo)
if (-not $SkipTts) {
  if (-not (Test-Path .venv-tts)) { python -m venv .venv-tts }
  .\.venv-tts\Scripts\python.exe -m pip install --upgrade pip
  if ($Cuda) { .\.venv-tts\Scripts\python.exe -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128 }
  .\.venv-tts\Scripts\python.exe -m pip install -r install\requirements-tts.txt
  .\.venv-tts\Scripts\python.exe -c "import os; os.environ.setdefault('HF_HOME', r'$Root\models\hf'); from huggingface_hub import snapshot_download; snapshot_download('openbmb/VoxCPM2', local_dir=r'$Root\models\voxcpm')"
}

# 4. Motor de vídeo (HyperFrames + GSAP + ícones) e o Chrome que ele usa para renderizar
Push-Location engine
npm ci --no-audit --no-fund
$env:HYPERFRAMES_NO_TELEMETRY = '1'
node node_modules\hyperframes\bin\hyperframes.mjs browser ensure
Pop-Location

# 5. Fontes livres (OFL) e configuração inicial
New-Item -ItemType Directory -Force brand\fonts | Out-Null
$fonts = @{ 'Sora.ttf' = 'ofl/sora/Sora%5Bwght%5D.ttf'; 'Manrope.ttf' = 'ofl/manrope/Manrope%5Bwght%5D.ttf'; 'Sora-OFL.txt' = 'ofl/sora/OFL.txt'; 'Manrope-OFL.txt' = 'ofl/manrope/OFL.txt' }
foreach ($f in $fonts.Keys) {
  if (-not (Test-Path "brand\fonts\$f")) { Invoke-WebRequest "https://github.com/google/fonts/raw/main/$($fonts[$f])" -OutFile "brand\fonts\$f" }
}
if (-not (Test-Path config\channel.json)) { Copy-Item config\channel.example.json config\channel.json; Write-Host 'Criado config\channel.json: edite com os dados do seu canal.' }

# 6. Conferência
.\.venv\Scripts\python.exe -m newsreel doctor
Write-Host "`nPronto. Próximo passo: edite config\channel.json e grave brand\voice\reference.wav (ver .claude\skills\newsreel\references\01-instalacao.md)."
