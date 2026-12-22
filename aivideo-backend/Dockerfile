FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FFMPEG_THREADS=1

# Pure lean runtime: FFmpeg + Vietnamese fonts (zero Chromium/Playwright bloat -> ~250MB image!)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    fonts-liberation \
    fonts-noto-core \
    fontconfig \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /usr/share/fonts/truetype/be-vietnam-pro && \
    for w in Regular Medium SemiBold Bold ExtraBold Black; do \
      curl -fsSL "https://github.com/google/fonts/raw/main/ofl/bevietnampro/BeVietnamPro-${w}.ttf" \
        -o "/usr/share/fonts/truetype/be-vietnam-pro/BeVietnamPro-${w}.ttf" || true; \
    done && \
    fc-cache -f

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    rm -rf /root/.cache

COPY app ./app
COPY assets/fonts ./assets/fonts
COPY assets/hosovimo_props ./assets/hosovimo_props
COPY assets/audio/tsn_channel_voice.json ./assets/audio/tsn_channel_voice.json
COPY assets/audio/voices_north_vn.json ./assets/audio/voices_north_vn.json
COPY assets/audio/bgm_intel_doc_pulse.mp3 ./assets/audio/bgm_intel_doc_pulse.mp3
COPY assets/audio/voice_preview_north_male.mp3 ./assets/audio/voice_preview_north_male.mp3
COPY assets/audio/voice_preview_north_female.mp3 ./assets/audio/voice_preview_north_female.mp3
COPY tests ./tests

RUN useradd -u 10001 -m -s /bin/sh appuser && \
    mkdir -p /tmp/aivideo_storage && \
    chown -R 10001:10001 /app /tmp/aivideo_storage

USER 10001
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
