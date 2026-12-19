# Run the demo

The demo renders a **real, published Short** (the OpenUI story) from its finished narration. It skips the voice model, so it is the fastest way to see whether your machine can render.

![A frame of the demo Short](img/demo-frame.png)

## Locally

Needs Python 3.10–3.12, Node.js 22.19+ and FFmpeg.

```bash
python -m venv .venv
.venv/bin/pip install -e .                          # Windows: .venv\Scripts\pip install -e .
cd engine && npm ci && npx hyperframes browser ensure && cd ..
.venv/bin/python -m newsreel demo
```

## In Docker

```bash
docker build -t newsreel .
docker run --rm --shm-size=1g -v "$PWD/episodes:/app/episodes" newsreel demo
```

## What happens

1. The free fonts Sora and Manrope (OFL) are downloaded to `brand/fonts/` if missing.
2. `examples/openui` is copied to `episodes/demo-openui/`.
3. The scene engine reads the script and the aligned words (`audio/captions-aligned.json`), places every action on its spoken word, follows the edit plan (`video/edit-plan.json`: sections, bursts, an interrupt, holds) and fails if a stretch has no action for longer than its section allows (3 s in the first 15 s, 3.6 s to 60 s, 6 s after; a longer stretch gets camera accents across it first).
4. HyperFrames renders 1080x1920 at 30 fps with Chrome; FFmpeg masters the audio to -14 LUFS.

Output: `episodes/demo-openui/shorts/github/openui-short.mp4` (~76 s). It takes about 2 minutes on a recent laptop.

## Notes

- The demo Short is delivered in **Brazilian Portuguese** (it is the real published one), so its labels read "Fonte:" and its numbers use `1.306`. `examples/demo` is the same pipeline in English, without audio: use it to test the full chain with your own voice ([install guide](../.claude/skills/newsreel/references/01-install.md) §Full test).
- The audio and video are CC BY-NC 4.0 ([examples/LICENSE-MEDIA.md](../examples/LICENSE-MEDIA.md)): for testing, not for republishing or voice cloning.
