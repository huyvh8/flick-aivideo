# AIVideo-Auto Backend

Core asynchronous API and background rendering engine for **AIVideo-Auto (AI Video Generation & Automation Platform)**.

## Architecture Highlights
- **FastAPI**: Asynchronous REST API Gateway with SSE (Server-Sent Events) for real-time render tracking.
- **PostgreSQL 15+ & SQLAlchemy 2.0 (Async)**: Multi-tenant ready schema with JSONB word-level timestamp storage.
- **Celery 5 & Redis 7**: Distributed task queue for AI asset generation and media rendering.
- **FFmpeg 6.0+ & MoviePy Engine**: Ken Burns zoompan filters, `.ass` karaoke subtitle generation, and audio auto-ducking (-20dB).
- **Cloudflare R2 / AWS S3**: Object storage integration for zero-egress fee assets.

## Directory Structure
```
aivideo-backend/
├── app/
│   ├── api/
│   │   └── v1/
│   │       ├── endpoints/
│   │       │   ├── auth.py
│   │       │   ├── projects.py
│   │       │   ├── scenes.py
│   │       │   └── render.py
│   │       └── router.py
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   └── celery_app.py
│   ├── db/
│   │   ├── base.py
│   │   └── session.py
│   ├── models/            # SQLAlchemy Models (User, Project, Scene, etc.)
│   │   ├── user.py
│   │   ├── project.py
│   │   └── scene.py
│   ├── services/          # External AI Integrations
│   │   ├── llm_service.py
│   │   ├── tts_service.py
│   │   ├── image_service.py
│   │   └── storage_service.py
│   ├── workers/           # Celery Task Engine
│   │   ├── tasks.py
│   │   └── ffmpeg_engine/
│   │       ├── ken_burns.py
│   │       ├── subtitle_builder.py
│   │       ├── audio_mixer.py
│   │       └── video_renderer.py
│   └── main.py
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── README.md
```

## Quick Start (Docker)
```bash
docker compose up -d --build
```
API docs will be accessible at:
- Swagger UI: `http://localhost:8000/api/v1/docs`
- ReDoc: `http://localhost:8000/api/v1/redoc`
- Flower (Celery Dashboard): `http://localhost:5555`

## Local Development
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```
