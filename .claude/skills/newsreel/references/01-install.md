# Installation

## Requirements

| Item | Minimum | Note |
|---|---|---|
| System | Windows 10/11, macOS 13+ or Linux | tested on Windows 11 and Ubuntu (CI) |
| Python | 3.10 to 3.12 | two environments: `.venv` (video and Whisper) and `.venv-tts` (voice) |
| Node.js | 22.19+ | for HyperFrames |
| FFmpeg | 6+ | `ffmpeg` and `ffprobe` on PATH |
| Disk | ~15 GB | voice models (~5 GB), PyTorch, the render's Chrome |
| Memory | 16 GB | the voice loads the whole model; with 8 GB, close the browser before synthesis |
| GPU | optional | NVIDIA with CUDA speeds the voice ~5x; on CPU one turn takes 10 to 40 s |
| Browser | Chrome with the Claude in Chrome extension | only to publish and collect metrics |
| Agent | Claude Code (app or CLI) | runs the skill and the scheduled routine |

Docker is an alternative for the render part (no voice model): see `docs/docker.md`.

## Step by step

1. Clone the repository and enter the folder.
2. Run the installer:
   - Windows: `powershell -ExecutionPolicy Bypass -File install\install.ps1 -Full -NoOpen` (add `-Cuda` with an NVIDIA GPU)
   - macOS/Linux: `bash install/install.sh --full`

   As an agent, always pass `-Full`/`--full`: without it the installer installs the minimum and opens the browser setup wizard for a person ([docs/setup-wizard.md](../../../../docs/setup-wizard.md)). If the owner prefers the wizard, run the installer without it and tell them to finish in the browser.

   It installs what is missing (on Windows, through winget), creates `.venv` and `.venv-tts`, downloads the VoxCPM2 model to `models/voxcpm`, installs HyperFrames in `engine/` (with the Chrome it uses to render), downloads the free Sora and Manrope fonts and creates `config/channel.json` from the example.
3. `nr doctor` must end with `"ready": true`. Each failed item comes with a hint.
   Optional, the **visual pack** for official photos and clips (cutout, depth parallax, face-aware framing, shot picking): `nr setup-install vision --dry-run` lists each download with its licence and size, then `nr setup-install vision` installs it (about 390 MB on most machines: OpenCV, ONNX Runtime, PySceneDetect, YuNet 0.2 MB, BEN2 ~220 MB, Depth Anything V2 Small ~99 MB; SAM 2 only on a machine with a capable graphics card or Apple's GPU). It is skipped with less than 10 GB free. `nr doctor` lists each model as present or not; none is required. Details, licences and timings: [docs/local-first.md](../../../../docs/local-first.md) §Visual pack.
4. Configure the channel, including the delivery language: [02-configure.md](02-configure.md).

## Reference voice (cloning)

VoxCPM2 imitates the voice in a reference recording. Without one (`voice.reference_wav` empty) it generates some synthetic voice that changes from turn to turn: fine for testing, not for a channel.

- Use **your own voice** or that of someone who authorized, in writing, its use in AI-generated videos. Never clone a public figure, a voice actor or a character.
- Record 10 to 20 s, alone, in a room without echo, about 20 cm from the microphone, reading running text in the tone you want on the channel (lively conversation, not reading aloud), **in the delivery language**. Mono WAV, 44.1 or 48 kHz.
- Save it as `brand/voice/reference.wav` (the folder is not committed).
- Test with the demo below and listen. If it drags, record again livelier; if it hisses, record somewhere quieter. `voice.speed` speeds everything up or down (1.0 = as recorded).

## Quick test (no voice model)

`nr demo` renders a real, already narrated Short (`examples/openui`, delivered in pt-BR) and writes the MP4 to `episodes/demo-openui/`. It checks fonts, HyperFrames, FFmpeg and the audio master in 2 to 4 minutes. If it passes, a problem in a real edition is in the voice or the script, not in the render.

## Full test (demo, English)

```
cp -r examples/demo episodes/demo          (Windows: Copy-Item -Recurse examples\demo episodes\demo)
nr check-speech episodes/demo/shorts/demo/short.json
nr tts episodes/demo/shorts/demo/short.json
nr voice-check episodes/demo/shorts/demo/short.json --fix
nr captions episodes/demo/shorts/demo/short.json
nr build episodes/demo/shorts/demo/short.json
nr snapshot episodes/demo/shorts/demo/short.json --at 6
nr render episodes/demo/shorts/demo/short.json
nr thumbs episodes/demo/episode.json
```
Expected: `episodes/demo/shorts/demo/demo-short.mp4` (1080x1920, ~18 s, -14 LUFS) and the thumbnails in `episodes/demo/deliverables/`. The demo's `nr validate ... --release` fails on purpose because of its length (a real Short is 61 to 90 s).

## Known problems

- **The voice crashes while loading the model** (`0xC0000005`, error 1455 or "paging file too small" on Windows): out of memory. Close the browser and other heavy programs and never run synthesis while rendering. On Windows, enlarge the paging file.
- **`npm ci` warns it blocked install scripts** (esbuild): it does not affect the render; ignore it.
- **HyperFrames without Chrome**: run `node engine/node_modules/hyperframes/bin/hyperframes.mjs browser ensure`.
- **Slow Whisper**: on CPU, checking 80 turns takes ~10 min. Expected.
- **Unknown icon** in the build: look the name up at https://icon-sets.iconify.design (lucide, tabler and simple-icons sets).
