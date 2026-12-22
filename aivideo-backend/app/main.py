import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup actions: verify or create DB schema
    try:
        from app.db.session import init_db
        await init_db()
        logger.info("Database initialized successfully at startup.")
    except Exception as exc:
        logger.warning(f"Database auto-init skipped or deferred: {exc}")
    yield
    # Shutdown actions


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
    lifespan=lifespan,
)

# Configure Cross-Origin Resource Sharing (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["Health"])
async def root():
    """Default Root Endpoint."""
    return {
        "status": "online",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "docs": f"{settings.API_V1_STR}/docs",
    }


@app.get("/health", tags=["Health"])
@app.get(f"{settings.API_V1_STR}/health", tags=["Health"])
async def health_check():
    """Service Health Check Endpoint."""
    from app.db.session import check_db_connection
    is_db_connected = await check_db_connection()
    return {
        "status": "healthy",
        "environment": settings.ENVIRONMENT,
        "database": "connected" if is_db_connected else "offline_or_unreachable",
        "redis": "configured",
    }


import os
from fastapi.staticfiles import StaticFiles

# Ensure local asset storage exists
os.makedirs("/tmp/aivideo_storage", exist_ok=True)
app.mount("/api/v1/assets/audio", StaticFiles(directory="/tmp/aivideo_storage"), name="audio_assets")
app.mount("/api/v1/assets/images", StaticFiles(directory="/tmp/aivideo_storage"), name="image_assets")
app.mount("/api/v1/assets/videos", StaticFiles(directory="/tmp/aivideo_storage"), name="video_assets")

# Include V1 Router
app.include_router(api_router, prefix=settings.API_V1_STR)
