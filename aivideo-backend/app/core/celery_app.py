import logging
from celery import Celery
from app.core.config import settings

logger = logging.getLogger(__name__)

celery_app = Celery(
    "aivideo_worker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    # Serialization
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    
    # Task execution settings
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    
    # Limits & Timeouts (preventing zombie workers / OOM leaks)
    task_time_limit=1800,       # Hard kill after 30 minutes
    task_soft_time_limit=1500,  # Soft signal after 25 minutes
    worker_max_tasks_per_child=50,  # Recycle worker process to prevent memory leaks from FFmpeg/Moviepy
    
    # Task routing & prioritization
    task_routes={
        "app.workers.tasks.generate_project_assets": {"queue": "ai_assets"},
        "app.workers.tasks.render_final_video": {"queue": "media_render"},
        "app.workers.tasks.render_hosovimo_episode_task": {"queue": "media_render"},
    },
)
