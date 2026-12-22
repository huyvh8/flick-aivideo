FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    FFMPEG_THREADS=1

# System runtime dependencies: FFmpeg + fonts + curl (no build-essential bloat unless needed)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    fonts-liberation \
    fonts-noto-core \
    fontconfig \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install Be Vietnam Pro font family for crisp Vietnamese typography
RUN mkdir -p /usr/share/fonts/truetype/be-vietnam-pro && \
    for w in Regular Medium SemiBold Bold ExtraBold; do \
      curl -fsSL "https://github.com/google/fonts/raw/main/ofl/bevietnampro/BeVietnamPro-${w}.ttf" \
        -o "/usr/share/fonts/truetype/be-vietnam-pro/BeVietnamPro-${w}.ttf"; \
    done && \
    fc-cache -f

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    playwright install --with-deps chromium --only-shell && \
    rm -rf /var/lib/apt/lists/* /root/.cache

COPY app ./app
COPY assets/fonts ./assets/fonts
COPY assets/audio/tsn_channel_voice.json ./assets/audio/tsn_channel_voice.json
COPY tests ./tests

# Non-root user matching platform-gitops security context (uid 10001)
RUN useradd -u 10001 -m -s /bin/sh appuser && \
    mkdir -p /tmp/aivideo_storage && \
    chown -R 10001:10001 /app /tmp/aivideo_storage /ms-playwright

USER 10001
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
