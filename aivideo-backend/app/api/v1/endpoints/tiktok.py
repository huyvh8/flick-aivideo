import os
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.models.project import Script
from app.services.tiktok_service import tiktok_service

router = APIRouter()


class TikTokPublishRequest(BaseModel):
    mode: str = "inbox"  # "inbox" (Drafts, works for sandbox/unaudited) or "publish"
    privacy_level: str = "SELF_ONLY"  # SELF_ONLY, MUTUAL_FOLLOW_FRIENDS, PUBLIC_TO_EVERYONE
    caption: Optional[str] = None


@router.get("/status")
async def get_tiktok_status():
    return tiktok_service.get_status()


@router.get("/auth-url")
async def get_tiktok_auth_url():
    try:
        return {"auth_url": tiktok_service.get_auth_url()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/callback")
async def tiktok_oauth_callback(
    code: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
):
    if error or not code:
        return RedirectResponse(url=f"{settings.FRONTEND_URL}/?tiktok_error={error or 'missing_code'}")
    try:
        await tiktok_service.exchange_code(code)
        return RedirectResponse(url=f"{settings.FRONTEND_URL}/?tiktok=connected")
    except Exception as exc:
        return RedirectResponse(url=f"{settings.FRONTEND_URL}/?tiktok_error={str(exc)}")


@router.post("/disconnect")
async def disconnect_tiktok():
    tiktok_service.disconnect()
    return {"connected": False}


@router.post("/publish/{project_id}")
async def publish_project_to_tiktok(
    project_id: uuid.UUID,
    payload: TikTokPublishRequest,
    db: AsyncSession = Depends(get_db),
):
    video_path = os.path.join("/tmp/aivideo_storage", f"{project_id}_final.mp4")
    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="Video chưa được render hoặc không tìm thấy file MP4.")

    caption = payload.caption
    if not caption:
        script = (
            await db.execute(select(Script).where(Script.project_id == project_id))
        ).scalar_one_or_none()
        if script:
            tags = " ".join(script.hashtags or [])
            caption = f"{script.seo_title or ''} {tags}".strip()
        else:
            caption = "AI Generated Video"

    try:
        return await tiktok_service.upload_video(
            video_path=video_path,
            title=caption,
            mode=payload.mode,
            privacy_level=payload.privacy_level,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
