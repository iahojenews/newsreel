# Docker

The image runs newsreel without Python, FFmpeg or Node on your machine. CI builds it and renders the demo inside it on every push.

## What the image covers

| Included | Not included |
|---|---|
| demo, checks, history, scenes, render (HyperFrames + Chrome), -14 LUFS master | the voice model (VoxCPM2 + PyTorch, ~8 GB) |
| thumbnails, covers, description, article, `validate --release` | the browser publishing (it uses your own Chrome) |
| YouTube API publisher, TikTok API publisher, `podcast-check` | |
| Whisper (voice check, captions) with `--build-arg WITH_WHISPER=1` | |

Voice synthesis stays on the host (it needs your reference voice and, ideally, a GPU): run `nr tts` there, then everything else in the container.

## Build and run

```bash
docker build -t newsreel .
docker run --rm --shm-size=1g -v "$PWD/episodes:/app/episodes" newsreel demo
```
`--shm-size=1g` gives Chrome the shared memory it needs to render. Chrome's sandbox is turned off by HyperFrames when it runs as root in a container; only your own HTML is rendered.

## With docker compose

```bash
docker compose run --rm newsreel demo
docker compose run --rm newsreel validate episodes/2026-01-02/episode.json --release
docker compose run --rm newsreel publish-youtube episodes/2026-01-02/episode.json --dry-run
```
`docker-compose.yml` mounts `episodes/`, `data/`, `config/` (your `channel.json`), `brand/` and `~/.newsreel` (API tokens, never inside the repository).

## Limits

- Rendering inside Docker on macOS and Windows is slower than natively (a virtual machine runs the container).
- The image is about 2 GB (Chrome and FFmpeg). Whisper adds ~1 GB plus its model on first use.
