# Docker

The image runs newsreel without Python, FFmpeg or Node on your machine. CI builds it and renders the demo inside it on every push.

## Published image

Every `v*` tag publishes the image to the GitHub Container Registry as `ghcr.io/iahojenews/newsreel` (`.github/workflows/docker.yml`), tagged with the version, `major.minor` and `latest`, with a provenance attestation. Use the published image instead of building it yourself:

```bash
docker pull ghcr.io/iahojenews/newsreel:latest
docker run --rm --shm-size=1g -v "$PWD/episodes:/app/episodes" ghcr.io/iahojenews/newsreel:latest demo
```

The package is public once its visibility is set to public in the package settings; until then, `docker login ghcr.io` with a token that can read it.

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
docker compose run --rm newsreel produce episodes/2026-01-02/episode.json --release
docker compose run --rm newsreel validate episodes/2026-01-02/episode.json --release
docker compose run --rm newsreel publish-youtube episodes/2026-01-02/episode.json --dry-run
```

`docker-compose.yml` mounts `episodes/`, `data/`, `config/` (your `channel.json`), `brand/` and `~/.newsreel` (API tokens, never inside the repository).

## Limits

- Rendering inside Docker on macOS and Windows is slower than natively (a virtual machine runs the container).
- The image is about 2 GB (Chrome and FFmpeg). Whisper adds ~1 GB plus its model on first use.

## Local web UI

```
docker compose up ui
```

It prints a URL with a token; open it on the same computer. The port is published only on the host's `127.0.0.1` (`127.0.0.1:8765:8765`), and the server inside the container answers only to `127.0.0.1`/`localhost`. Never change it to `8765:8765`. Details in [ui-security.md](ui-security.md).

