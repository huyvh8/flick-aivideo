from typing import List, Union
from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    PROJECT_NAME: str = "AIVideo-Auto API"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"

    # Security
    SECRET_KEY: str = "default_secret_key_change_me_in_production_1234567890"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 1 day

    # Public Asset URL prefix (empty = clean same-origin /api/v1/assets/... behind reverse proxy)
    PUBLIC_API_BASE: str = ""

    def asset_url(self, path: str) -> str:
        base = (self.PUBLIC_API_BASE or "").rstrip("/")
        return f"{base}{path}" if path.startswith("/") else f"{base}/{path}"

    # CORS
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:8000",
        "*",
    ]

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/aivideo_db"

    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    # TTS Configuration (VoiceStudio / ElevenLabs)
    TTS_PROVIDER: str = "voicestudio"  # "voicestudio" (free local) or "elevenlabs"
    VOICESTUDIO_BASE_URL: str = "http://host.docker.internal:3900"
    VOICESTUDIO_API_KEY: str = ""
    VOICESTUDIO_VOICE: str = "default"
    VOICESTUDIO_MODEL: str = "tts-1"

    # LLM Configuration (Gemini 3.1 Flash Lite / Cloudflare fallback)
    LLM_PROVIDER: str = "gemini"  # "gemini" or "openai"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.1-flash-lite"

    # External AI Services API Keys
    OPENAI_API_KEY: str = ""
    ELEVENLABS_API_KEY: str = ""
    FLUX_API_KEY: str = ""
    LEONARDO_API_KEY: str = ""
    PIXABAY_API_KEY: str = ""
    CLOUDFLARE_ACCOUNT_ID: str = ""
    CLOUDFLARE_API_TOKEN: str = ""
    FAL_KEY: str = ""
    SILICONFLOW_API_KEY: str = ""
    TOGETHER_API_KEY: str = ""
    IMAGE_PROVIDER_PRIORITY: str = "gemini_image,cloudflare_workers_ai,siliconflow,together,fal,pollinations"
    HF_TOKEN: str = ""
    FIRECRAWL_API_KEY: str = ""
    COMPOSIO_API_KEY: str = ""

    # Telegram 10-Second Human-in-the-Loop Approval Gate
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    AUTO_PUBLISH_WITHOUT_APPROVAL: bool = False

    # YouTube Data API v3 (OAuth2 Shorts Upload)
    YOUTUBE_CLIENT_ID: str = ""
    YOUTUBE_CLIENT_SECRET: str = ""
    YOUTUBE_REDIRECT_URI: str = "http://localhost:8000/api/v1/omnichannel/youtube/callback"

    # Instagram Graph API v21.0 (Reels + First Comment Affiliate)
    INSTAGRAM_ACCESS_TOKEN: str = ""
    INSTAGRAM_BUSINESS_ACCOUNT_ID: str = ""
    PUBLIC_MEDIA_BASE_URL: str = ""

    # Facebook Graph API v21.0 (Page Reels Direct Upload + First Comment Affiliate)
    FACEBOOK_PAGE_ID: str = ""
    FACEBOOK_PAGE_ACCESS_TOKEN: str = ""

    # Universal Auto-Post Webhook Bridge (n8n / Make / Zapier / Telegram Bot)
    WEBHOOK_PUBLISH_URL: str = ""

    # TikTok Content Posting API (OAuth2)
    TIKTOK_CLIENT_KEY: str = ""
    TIKTOK_CLIENT_SECRET: str = ""
    TIKTOK_REDIRECT_URI: str = "http://localhost:8000/api/v1/tiktok/callback"
    FRONTEND_URL: str = "http://localhost:3001"

    # Cloudflare R2 / S3 Storage
    R2_ACCOUNT_ID: str = ""
    R2_ACCESS_KEY_ID: str = ""
    R2_SECRET_ACCESS_KEY: str = ""
    R2_BUCKET_NAME: str = "aivideo-assets"
    R2_PUBLIC_URL: str = ""


settings = Settings()
