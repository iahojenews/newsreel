# Setup wizard

> The installers for macOS and Windows open the native app, whose own **welcome wizard** covers the same ground ([desktop-app.md](desktop-app.md)). This page is the browser wizard that `install/install.sh` and `install\install.ps1` open from a clone.

The installer puts in only Python, the `.venv` environment and the local UI, then runs `newsreel serve --open`. Your browser opens on **Setup**, and everything else happens there. Each step can be repeated or skipped and finished later (`newsreel setup-status` shows where you are). The interface is in English and Brazilian Portuguese: use the selector at the top right. It starts in your browser's language.

| Step | What it does |
| --- | --- |
| This computer | OS, CPU cores, RAM, graphics card and video memory, free disk, and the `doctor` checklist. Changes nothing. |
| Kind of channel | Daily news, long-form video, audio podcast or blank. Sets `content.type` and `content.template`. |
| Channel and language | Name, @handle, promise, audience, the language of the videos and the time zone, validated before saving. |
| Language model | Claude (Claude Code or the API, nothing to download) or a local model through Ollama. It reads the hardware and recommends the best model that fits **for each task** (script, verification, summary and translation), with alternatives. Every model in the catalog can be downloaded from this page, recommended or not, with its fit on this computer shown. When Ollama is installed but its server is stopped, pressing Download starts the server first; no terminal step is needed. Saving checks that the model is installed and pins its digest. |
| Voice | Installs VoxCPM2 (~8 GB; with CUDA on an NVIDIA card) and Whisper for captions and the voice check. |
| Brand and video engine | Installs HyperFrames and its Chrome, downloads the free fonts, and links to colors, fonts and the thumbnail preview. |
| Publishing accounts | Connect Threads, Instagram, Facebook, Bluesky, X and LinkedIn: paste the token from your own developer app, press Connect (the desktop app signs in with OAuth instead, [desktop-app.md](desktop-app.md)); newsreel saves it in the vault, checks who it belongs to and turns the platform on for the channel ([distribution.md](distribution.md)). YouTube and TikTok keep their own guides. Account passwords are never typed in the UI. |
| Schedule | Times of the daily routine and of publishing. The scheduled task in the Claude app runs the routine. |
| Test video | Renders the demo Short. It publishes nothing. |

The same steps work from the terminal:

```
newsreel hardware                         # machine + recommended local LLM per task
newsreel setup-install engine|fonts|voice|captions [--cuda]
newsreel setup-install ollama-model --model qwen3.5:9b
newsreel setup-status
```

The voice step runs where the machine runs it best (`newsreel hardware` shows it as `accelerator`): an NVIDIA card gets the CUDA build of PyTorch (PyPI's build for Windows runs on the processor only, about 13 times slower: around 5 minutes a turn instead of 20 seconds), an AMD card under Linux gets ROCm, a Mac with Apple silicon and at least 16 GB uses Apple's GPU in float32 (the language model leaves memory first; the GPU is capped at the memory macOS gives it, so it errors instead of swapping, and the voice then goes on with the processor), and anything else the processor. On Apple silicon the captions and voice check use Whisper through MLX (`mlx-whisper`, installed on first use by an older install), and the video is encoded with VideoToolbox. `--cuda` forces CUDA; `NEWSREEL_TTS_DEVICE` forces the device when the voice runs.

## How the recommendation works

`newsreel/catalog/llm.json` lists Ollama models with their download size and a rough score per task. A model **fits** when:

- `gpu`: about size × 1.15 + 1 GB is no more than the video memory;
- `partial`: the weights are at most 1.25 × the video memory and the rest fits in RAM (works, slower);
- `cpu`: no usable GPU, but it fits in 60% of RAM (slow, fine for a nightly batch).

Inside what fits, quality comes first and speed breaks ties. The catalog is a starting point (sizes and scores dated in the file). The [golden set](local-llm.md#measuring-a-local-model-57-58) measures which model really works for your channel and language. Update the catalog as new models come out.

## Security

The wizard is the same local UI as the rest (docs/ui-security.md): 127.0.0.1, a token per start, POST with an Origin check for every change. Installs run only from an allowlist, and `ollama pull` only takes models from the catalog.

## Translations

The UI's source text is English. `newsreel/ui/i18n/pt-BR.json` maps each English text to Portuguese, and a missing entry shows the English text. `python scripts/ui_strings.py --missing pt-BR` lists what is untranslated, and a test fails if anything is. To add a language, create `newsreel/ui/i18n/<code>.json` and add it to `LANGS` in `newsreel/serve.py`.
