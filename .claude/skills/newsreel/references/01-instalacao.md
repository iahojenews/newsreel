# Instalação

## Requisitos

| Item | Mínimo | Observação |
|---|---|---|
| Sistema | Windows 10/11, macOS 13+ ou Linux | testado no Windows 11 |
| Python | 3.10 a 3.12 | dois ambientes: `.venv` (vídeo e Whisper) e `.venv-tts` (voz) |
| Node.js | 20+ | para o HyperFrames |
| FFmpeg | 6+ | `ffmpeg` e `ffprobe` no PATH |
| Disco | ~15 GB | modelos de voz (~5 GB), PyTorch, Chrome do render |
| Memória | 16 GB | a voz carrega o modelo inteiro; com 8 GB, feche o navegador antes da síntese |
| GPU | opcional | NVIDIA com CUDA acelera a voz ~5x; na CPU uma fala leva de 10 a 40 s |
| Navegador | Chrome com a extensão Claude in Chrome | só para publicar e coletar métricas |
| Agente | Claude Code (app ou CLI) | executa a skill e a rotina agendada |

## Passo a passo

1. Clone o repositório e entre na pasta.
2. Rode o instalador:
   - Windows: `powershell -ExecutionPolicy Bypass -File install\install.ps1` (acrescente `-Cuda` se tiver GPU NVIDIA)
   - macOS/Linux: `bash install/install.sh`

   Ele instala o que falta (no Windows, pelo winget), cria `.venv` e `.venv-tts`, baixa o modelo VoxCPM2 para `models/voxcpm`, instala o HyperFrames em `engine/` (com o Chrome que ele usa para renderizar), baixa as fontes livres Sora e Manrope e cria `config/channel.json` a partir do exemplo.
3. `nr doctor` tem de terminar com `"ready": true`. Cada item reprovado traz a dica do que fazer.
4. Configure o canal: [02-configuracao.md](02-configuracao.md).

## Voz de referência (clonagem)

O VoxCPM2 imita a voz de um áudio de referência. Sem referência (`voice.reference_wav` vazio), ele gera uma voz sintética qualquer, que muda de fala para fala: serve para testar, não para um canal.

- Use **a sua voz** ou a de alguém que autorizou por escrito o uso em vídeos gerados por IA. Nunca clone voz de pessoa pública, locutor ou personagem.
- Grave de 10 a 20 s, sozinho, num cômodo sem eco, a uns 20 cm do microfone, lendo um texto corrido no tom que quer no canal (conversa animada, não leitura). WAV mono, 44,1 ou 48 kHz.
- Salve em `brand/voice/reference.wav` (a pasta não vai para o Git).
- Teste com a demonstração abaixo e ouça. Se sair arrastado, regrave mais animado; se sair com chiado, regrave em lugar mais silencioso. `voice.speed` acelera ou desacelera tudo (1.0 = como gravado).

## Teste rápido (sem o modelo de voz)

`nr demo` renderiza um Short real já narrado (`examples/openui`) e grava o MP4 em `episodes/demo-openui/`. Confere fontes, HyperFrames, FFmpeg e o master de áudio em 2 a 4 minutos. Se passar, o problema de uma edição real estará na voz ou no roteiro, não no render.

## Teste (demonstração)

```
cp -r examples/demo episodes/demo          (no Windows: Copy-Item -Recurse examples\demo episodes\demo)
nr check-speech episodes/demo/shorts/demo/short.json
nr tts episodes/demo/shorts/demo/short.json
nr voice-check episodes/demo/shorts/demo/short.json --fix
nr captions episodes/demo/shorts/demo/short.json
nr build episodes/demo/shorts/demo/short.json
nr snapshot episodes/demo/shorts/demo/short.json --at 6
nr render episodes/demo/shorts/demo/short.json
nr thumbs episodes/demo/episode.json
```
Resultado esperado: `episodes/demo/shorts/demo/demo-short.mp4` (1080x1920, ~18 s, -14 LUFS) e as miniaturas em `episodes/demo/deliverables/`. O `nr validate ... --release` da demonstração reprova de propósito pela duração (um Short de verdade tem de 61 a 90 s).

## Problemas conhecidos

- **A voz cai ao carregar o modelo** (`0xC0000005`, erro 1455 ou "paging file too small" no Windows): falta memória. Feche o navegador e outros programas pesados e não rode a síntese ao mesmo tempo que um render. No Windows, aumente o arquivo de paginação.
- **`npm ci` avisa que bloqueou scripts de instalação** (esbuild): não impede o render; ignore.
- **HyperFrames sem Chrome**: rode `node engine/node_modules/hyperframes/bin/hyperframes.mjs browser ensure`.
- **Whisper lento**: na CPU, conferir 80 falas leva ~10 min. É esperado.
- **Ícone inexistente** no build: procure o nome em https://icon-sets.iconify.design (conjuntos lucide, tabler e simple-icons).
