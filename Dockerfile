# newsreel without installing Python, FFmpeg or Node on your machine.
# Covers: demo, checks, scenes, render (HyperFrames + Chrome), master, thumbnails, validation and API publishing.
# Not included: the voice model (VoxCPM2, ~5 GB + PyTorch) — synthesize on the host (see docs/docker.md).
#
#   docker build -t newsreel .
#   docker run --rm --shm-size=1g -v "$PWD/episodes:/app/episodes" newsreel demo
#
# Optional: --build-arg WITH_WHISPER=1 adds Whisper (voice check and captions, CPU).
FROM node:22-bookworm-slim

ARG WITH_WHISPER=0
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    HYPERFRAMES_NO_TELEMETRY=1 \
    NEWSREEL_ROOT=/app

# Python 3.11, FFmpeg and the libraries headless Chrome needs
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-venv python3-pip ffmpeg ca-certificates curl git \
        fonts-liberation libasound2 libatk-bridge2.0-0 libatk1.0-0 libcups2 libdbus-1-3 libdrm2 libgbm1 \
        libgtk-3-0 libnspr4 libnss3 libpango-1.0-0 libcairo2 libx11-xcb1 libxcomposite1 libxdamage1 \
        libxfixes3 libxkbcommon0 libxrandr2 libxshmfence1 xdg-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Render engine (HyperFrames, GSAP, icons) and its Chrome
COPY engine/package.json engine/package-lock.json engine/
RUN cd engine && npm ci --no-audit --no-fund \
    && node node_modules/hyperframes/bin/hyperframes.mjs browser ensure

# Python package
COPY pyproject.toml README.md ./
COPY newsreel newsreel
COPY install/requirements.txt install/requirements-api.txt install/
RUN python3 -m venv .venv \
    && .venv/bin/pip install --no-cache-dir --upgrade pip \
    && .venv/bin/pip install --no-cache-dir -e ".[api,ui]" \
    && if [ "$WITH_WHISPER" = "1" ]; then .venv/bin/pip install --no-cache-dir -r install/requirements.txt; fi

# Config example, examples and skill (the agent's instructions), then the free fonts
COPY config/channel.example.json config/
COPY examples examples
COPY .claude .claude
RUN .venv/bin/python -c "from newsreel.cli import ensure_fonts; ensure_fonts()"

VOLUME ["/app/episodes", "/app/data"]
ENTRYPOINT ["/app/.venv/bin/python", "-m", "newsreel"]
CMD ["demo"]
