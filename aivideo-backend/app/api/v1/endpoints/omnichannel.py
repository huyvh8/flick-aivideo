import os
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.models.project import Project, Script
from app.services.affiliate_service import affiliate_service
from app.services.autopilot_service import autopilot_service
from app.services.image_provider_router import image_provider_router
from app.services.omnichannel_service import omnichannel_service
from app.services.telegram_approval_service import telegram_approval_service
from app.services.viral_story_service import viral_story_service

router = APIRouter()


class SaveAffiliateRequest(BaseModel):
    affiliate_url: str = ""
    storefront_url: str = ""
    cta_keyword: str = "IN4"
    product_name: str = ""


class ExtractProductRequest(BaseModel):
    url: str


class SaveInstagramConfigRequest(BaseModel):
    ig_user_id: str
    access_token: str


class SaveFacebookConfigRequest(BaseModel):
    page_id: str
    access_token: str


class SaveWebhookConfigRequest(BaseModel):
    webhook_url: str
    secret_token: str = ""


class SuggestTopicsRequest(BaseModel):
    video_style: str = "real_cinema"
    count: int = Field(default=4, ge=1, le=8)


class CreateAutoPilotCampaignRequest(BaseModel):
    topics: List[str]
    video_style: str = "real_cinema"
    depth_mode: str = "quick"
    brand_name: str = "TKH STUDIO"
    platforms: List[str] = Field(
        default_factory=lambda: ["tiktok", "youtube", "instagram", "facebook", "webhook"]
    )
    affiliate_url: str = ""
    storefront_url: str = ""
    cta_keyword: str = "IN4"
    schedule_slots: Optional[List[str]] = None
    auto_start: bool = True


class OmnichannelPublishRequest(BaseModel):
    platforms: List[str] = Field(
        default_factory=lambda: ["tiktok", "youtube", "instagram", "facebook", "webhook"]
    )
    tiktok_mode: str = "inbox"
    youtube_privacy: str = "private"
    affiliate_url: Optional[str] = None
    storefront_url: Optional[str] = None
    cta_keyword: Optional[str] = None


@router.get("/status")
async def get_omnichannel_status():
    return omnichannel_service.get_all_channels_status()


@router.get("/youtube/auth-url")
async def get_youtube_auth_url():
    try:
        return {"auth_url": omnichannel_service.get_youtube_auth_url()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/youtube/callback")
async def youtube_oauth_callback(
    code: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
):
    if error or not code:
        return RedirectResponse(url=f"{settings.FRONTEND_URL}/?youtube_error={error or 'missing_code'}")
    try:
        await omnichannel_service.exchange_youtube_code(code)
        return RedirectResponse(url=f"{settings.FRONTEND_URL}/?youtube=connected")
    except Exception as exc:
        return RedirectResponse(url=f"{settings.FRONTEND_URL}/?youtube_error={str(exc)}")


@router.post("/instagram/connect")
async def save_instagram_credentials(payload: SaveInstagramConfigRequest):
    return omnichannel_service.save_instagram_credentials(payload.ig_user_id, payload.access_token)


@router.post("/facebook/connect")
async def save_facebook_credentials(payload: SaveFacebookConfigRequest):
    return omnichannel_service.save_facebook_credentials(payload.page_id, payload.access_token)


@router.post("/webhook/connect")
async def save_webhook_config(payload: SaveWebhookConfigRequest):
    return omnichannel_service.save_webhook_config(payload.webhook_url, payload.secret_token)


@router.post("/webhook-sink")
async def receive_local_webhook_sink(payload: Dict[str, Any]):
    """Built-in loopback webhook receiver so users can verify end-to-end auto-posting immediately."""
    return omnichannel_service.record_webhook_sink(payload)


@router.get("/webhook-inbox")
async def get_webhook_inbox():
    return {"deliveries": omnichannel_service._read_json(omnichannel_service.WEBHOOK_INBOX_FILE, [])[::-1]}


@router.post("/composio/connect/{toolkit}")
async def create_composio_link(toolkit: str):
    try:
        return await omnichannel_service.create_composio_connect_link(toolkit)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/extract-product")
async def extract_product_from_url(payload: ExtractProductRequest):
    return await affiliate_service.extract_product_url(payload.url)


@router.post("/monetization/{project_id}")
async def save_project_monetization(project_id: uuid.UUID, payload: SaveAffiliateRequest):
    return affiliate_service.save_project_affiliate(
        project_id=str(project_id),
        affiliate_url=payload.affiliate_url,
        storefront_url=payload.storefront_url,
        cta_keyword=payload.cta_keyword,
        product_name=payload.product_name,
    )


@router.get("/monetization/{project_id}")
async def get_project_monetization_kit(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    proj = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if not proj:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")
    script = (await db.execute(select(Script).where(Script.project_id == project_id))).scalar_one_or_none()
    return affiliate_service.generate_monetization_pack(
        project_id=str(project_id),
        title=(script.seo_title if script and script.seo_title else proj.title),
        description=(script.seo_description if script and script.seo_description else ""),
        hashtags=(script.hashtags if script and script.hashtags else []),
        video_style=proj.video_style or "affiliate_haul",
    )


@router.post("/publish/{project_id}")
async def publish_project_omnichannel(
    project_id: uuid.UUID,
    payload: OmnichannelPublishRequest,
    db: AsyncSession = Depends(get_db),
):
    proj = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if not proj:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    video_path = os.path.join("/tmp/aivideo_storage", f"{project_id}_final.mp4")
    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="Video chưa được xuất MP4. Hãy xuất video trước khi đăng.")

    if payload.affiliate_url is not None or payload.storefront_url is not None:
        existing = affiliate_service.get_project_affiliate(str(project_id))
        affiliate_service.save_project_affiliate(
            project_id=str(project_id),
            affiliate_url=payload.affiliate_url if payload.affiliate_url is not None else existing.get("affiliate_url", ""),
            storefront_url=payload.storefront_url if payload.storefront_url is not None else existing.get("storefront_url", ""),
            cta_keyword=payload.cta_keyword or existing.get("cta_keyword", "IN4"),
        )

    script = (await db.execute(select(Script).where(Script.project_id == project_id))).scalar_one_or_none()
    return await omnichannel_service.publish_omnichannel(
        project_id=str(project_id),
        video_path=video_path,
        title=(script.seo_title if script and script.seo_title else proj.title),
        description=(script.seo_description if script and script.seo_description else ""),
        hashtags=(script.hashtags if script and script.hashtags else []),
        video_style=proj.video_style or "real_cinema",
        platforms=payload.platforms,
        tiktok_mode=payload.tiktok_mode,
        youtube_privacy=payload.youtube_privacy,
    )


# --- AutoPilot Autonomous Queue & Batch Factory Endpoints ---
@router.post("/autopilot/suggest-topics")
async def suggest_autopilot_topics(payload: SuggestTopicsRequest):
    topics = await autopilot_service.suggest_viral_topics(payload.video_style, payload.count)
    return {"video_style": payload.video_style, "topics": topics}


@router.get("/autopilot/campaigns")
async def list_autopilot_campaigns():
    return {"campaigns": autopilot_service.list_campaigns()}


@router.post("/autopilot/campaigns")
async def create_autopilot_campaign(
    payload: CreateAutoPilotCampaignRequest,
    background_tasks: BackgroundTasks,
):
    try:
        camp = autopilot_service.create_campaign(
            topics=payload.topics,
            video_style=payload.video_style,
            depth_mode=payload.depth_mode,
            brand_name=payload.brand_name,
            platforms=payload.platforms,
            affiliate_url=payload.affiliate_url,
            storefront_url=payload.storefront_url,
            cta_keyword=payload.cta_keyword,
            schedule_slots=payload.schedule_slots,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if payload.auto_start:
        background_tasks.add_task(autopilot_service.execute_campaign_async, camp["campaign_id"])
    return camp


@router.post("/autopilot/campaigns/{campaign_id}/run")
async def run_autopilot_campaign(campaign_id: str, background_tasks: BackgroundTasks):
    background_tasks.add_task(autopilot_service.execute_campaign_async, campaign_id)
    return {"campaign_id": campaign_id, "status": "RUNNING"}


# --- Chinese Million-View Viral Content Harvester (Douyin / Zhihu / Bilibili / Xiaohongshu) ---
class AdaptExternalStoryRequest(BaseModel):
    source_input: str = Field(min_length=5, max_length=12000)


@router.get("/viral-sources/cn")
async def get_chinese_viral_sources(
    refresh: bool = Query(default=False),
    blueprint: Optional[str] = Query(default=None),
    style: Optional[str] = Query(default=None),
):
    """Returns LIVE Zhihu/Douyin/Bilibili Chinese viral trends adapted to VN + 10 proven twist blueprints."""
    data = await viral_story_service.fetch_live_chinese_trends(force_refresh=refresh)
    vault = viral_story_service.get_vault_stories(blueprint=blueprint, style=style, limit=15)
    return {
        "fetched_at": data.get("fetched_at"),
        "live_count": len(data.get("live_trends") or []),
        "live_trends": data.get("live_trends") or [],
        "vault_stories": vault,
        "blueprints": data.get("blueprints") or viral_story_service.get_blueprints(),
    }


@router.post("/viral-sources/adapt")
async def adapt_chinese_or_external_story(payload: AdaptExternalStoryRequest):
    """Scrapes/reads a Chinese or Vietnamese link/story and transcreates it into a twist-rich film premise."""
    try:
        return await viral_story_service.adapt_external_story_or_url(payload.source_input)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Chuyển thể nội dung thất bại: {exc}")


# --- Pha 1: Multi-Provider Image Router Status ---
@router.get("/image-router/status")
async def get_image_router_status():
    return image_provider_router.get_status()


# --- Pha 3: Telegram 10-Second Human-in-the-Loop Approval Gate ---
class SaveTelegramConfigRequest(BaseModel):
    bot_token: str = Field(min_length=5)
    chat_id: str = Field(min_length=2)


class ApprovalActionRequest(BaseModel):
    action: str = Field(pattern="^(approve|rerender|reject)$")
    platforms: Optional[List[str]] = None


async def _publish_approved_record(rec: Dict[str, Any], override_platforms: Optional[List[str]] = None) -> Dict[str, Any]:
    plats = override_platforms or rec.get("platforms") or ["tiktok", "youtube", "instagram"]
    return await omnichannel_service.publish_omnichannel(
        project_id=rec["project_id"],
        video_path=rec["video_path"],
        title=rec.get("title", "Short Film"),
        description=rec.get("golden_quote_text") or rec.get("twist_text") or "",
        hashtags=[],
        video_style=rec.get("video_style", "real_cinema"),
        platforms=plats,
    )


async def _trigger_rerender_record(rec: Dict[str, Any]) -> None:
    from app.workers.tasks import generate_project_assets

    try:
        generate_project_assets.delay(rec["project_id"])
    except Exception:
        pass


@router.get("/approvals")
async def list_approval_queue():
    return {
        "telegram": telegram_approval_service.get_telegram_config(),
        "image_router": image_provider_router.get_status(),
        "approvals": telegram_approval_service.list_approvals(),
    }


@router.post("/telegram/config")
async def save_telegram_bot_config(payload: SaveTelegramConfigRequest):
    return telegram_approval_service.save_telegram_config(payload.bot_token, payload.chat_id)


@router.post("/approvals/{project_id}/action")
async def execute_approval_action(project_id: str, payload: ApprovalActionRequest):
    try:
        return await telegram_approval_service.process_action(
            project_id=project_id,
            action=payload.action,
            actor="web_studio",
            publish_callback=lambda r: _publish_approved_record(r, payload.platforms),
            rerender_callback=_trigger_rerender_record,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/telegram/webhook")
async def telegram_bot_webhook(update_payload: Dict[str, Any]):
    """Receives Telegram Bot inline keyboard callback_query updates (`approve:<pid>`, `rerender:<pid>`, `reject:<pid>`)."""
    return await telegram_approval_service.handle_telegram_webhook(
        update_payload=update_payload,
        publish_callback=_publish_approved_record,
        rerender_callback=_trigger_rerender_record,
    )
