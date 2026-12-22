import logging
from typing import AsyncGenerator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings
from app.db.base import Base

logger = logging.getLogger(__name__)

# Configure SQLAlchemy Async Engine with connection pooling
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.ENVIRONMENT == "development",
    future=True,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    pool_recycle=1800,
)

# Async Session Factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency that provides an async database session per request."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception as e:
            await session.rollback()
            logger.error(f"Database session rollback due to error: {e}")
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """Creates database tables based on SQLAlchemy metadata and applies safe column migrations."""
    async with engine.begin() as conn:
        logger.info("Initializing database schema...")
        await conn.run_sync(Base.metadata.create_all)
        migration_statements = [
            "ALTER TABLE projects ALTER COLUMN topic_keyword TYPE TEXT",
            "ALTER TABLE projects ADD COLUMN IF NOT EXISTS video_style VARCHAR(32) NOT NULL DEFAULT 'fintech'",
            "ALTER TABLE projects ADD COLUMN IF NOT EXISTS depth_mode VARCHAR(16) NOT NULL DEFAULT 'deep'",
            "ALTER TABLE projects ADD COLUMN IF NOT EXISTS brand_name VARCHAR(64) NOT NULL DEFAULT 'TKH CAPITAL'",
            "ALTER TABLE projects ADD COLUMN IF NOT EXISTS auto_render BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE scenes ADD COLUMN IF NOT EXISTS slide_data JSONB",
        ]
        for stmt in migration_statements:
            await conn.execute(text(stmt))
        logger.info("Database schema initialized successfully.")


async def check_db_connection() -> bool:
    """Pings the database to verify connectivity."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.warning(f"Database connection check failed: {exc}")
        return False
