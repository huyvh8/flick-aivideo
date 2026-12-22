import asyncio
import json
import logging
import os
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.db.session import AsyncSessionLocal, get_db
from app.models.project import AspectRatio, Project, ProjectStatus, Script
from app.models.scene import RenderJob, Scene
from app.models.user import User, Workspace
from app.workers.tasks import (
    _execute_asset_generation,
    _execute_render_pipeline,
    generate_project_assets,
    render_final_video,
)

logger = logging.getLogger(__name__)
router = APIRouter()


class GenerateProjectRequest(BaseModel):
    workspace_id: Optional[uuid.UUID] = None
    topic: str = Field(min_length=2, max_length=15000)
    ratio: str = Field(default="9:16", pattern="^(9:16|16:9|1:1)$")
    video_style: str = Field(
        default="fintech",
        pattern="^(fintech|real_cinema|dark_authority|book_insight|stick_explainer|ghibli_2d|pixar_3d|anime_cinematic|doodle_2d|docu_cinema|affiliate_haul|broll)$",
    )
    depth_mode: str = Field(default="deep", pattern="^(quick|deep)$")
    brand_name: str = Field(default="TKH CAPITAL", max_length=64)
    auto_render: bool = Field(default=False)
    story_blueprint: Optional[str] = Field(default="auto", max_length=40)
    affiliate_url: Optional[str] = Field(default=None, max_length=1024)
    storefront_url: Optional[str] = Field(default=None, max_length=1024)
    cta_keyword: Optional[str] = Field(default="IN4", max_length=32)
    auto_publish_platforms: Optional[List[str]] = Field(default=None)


class GenerateProjectResponse(BaseModel):
    project_id: uuid.UUID
    status: str


class ScenePreview(BaseModel):
    id: uuid.UUID
    scene_order: int
    narrative_text: str
    visual_prompt: str
    sfx_tag: Optional[str] = None
    audio_url: Optional[str] = None
    image_url: Optional[str] = None
    slide_data: Optional[Dict[str, Any]] = None
    word_timestamps: Optional[List[Dict[str, Any]]] = None
    duration_seconds: float = 6.5


class ProjectPreviewResponse(BaseModel):
    project_id: uuid.UUID
    title: str
    topic_keyword: str
    target_ratio: str
    video_style: str = "fintech"
    depth_mode: str = "deep"
    brand_name: str = "TKH CAPITAL"
    auto_render: bool = False
    status: str
    latest_video_url: Optional[str] = None
    render_progress: int = 0
    render_error: Optional[str] = None
    full_text: str
    seo_title: Optional[str] = None
    seo_description: Optional[str] = None
    hashtags: Optional[List[str]] = None
    scenes: List[ScenePreview]


class RenderTriggerResponse(BaseModel):
    task_id: str
    render_job_id: uuid.UUID
    status: str


async def _get_or_create_default_workspace(session: AsyncSession, requested_ws_id: Optional[uuid.UUID]) -> Workspace:
    if requested_ws_id:
        ws_res = await session.execute(select(Workspace).where(Workspace.id == requested_ws_id))
        ws = ws_res.scalar_one_or_none()
        if ws:
            return ws

    ws_res = await session.execute(select(Workspace).limit(1))
    ws = ws_res.scalar_one_or_none()
    if ws:
        return ws

    user_res = await session.execute(select(User).limit(1))
    user = user_res.scalar_one_or_none()
    if not user:
        user = User(
            email="creator@tkhcapital.vn",
            hashed_password="mock_hashed_password",
            full_name="TKH Capital Studio",
        )
        session.add(user)
        await session.flush()

    new_ws = Workspace(name="TKH Capital Workspace", owner_id=user.id)
    session.add(new_ws)
    await session.commit()
    await session.refresh(new_ws)
    return new_ws


@router.post("/generate", response_model=GenerateProjectResponse, status_code=status.HTTP_202_ACCEPTED)
async def generate_project(
    payload: GenerateProjectRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Initiates asynchronous generation of Research, Script, Slides, Voiceover, and optional 1-Click Render."""
    workspace = await _get_or_create_default_workspace(db, payload.workspace_id)

    target_enum = AspectRatio.RATIO_9_16
    if payload.ratio == "16:9":
        target_enum = AspectRatio.RATIO_16_9
    elif payload.ratio == "1:1":
        target_enum = AspectRatio.RATIO_1_1

    clean_topic = payload.topic.strip()
    clean_brand = (payload.brand_name or "TKH CAPITAL").strip().upper()[:64]
    first_line = clean_topic.splitlines()[0].strip() if clean_topic.splitlines() else clean_topic

    project = Project(
        workspace_id=workspace.id,
        user_id=workspace.owner_id,
        title=f"{clean_brand}: {first_line}"[:255],
        topic_keyword=clean_topic,
        video_style=payload.video_style,
        depth_mode=payload.depth_mode,
        brand_name=clean_brand,
        auto_render=payload.auto_render,
        target_ratio=target_enum,
        status=ProjectStatus.GENERATING_ASSETS,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)

    project_id_str = str(project.id)
    if payload.story_blueprint and payload.story_blueprint != "auto":
        os.makedirs("/tmp/aivideo_storage", exist_ok=True)
        with open(f"/tmp/aivideo_storage/meta_{project_id_str}.json", "w", encoding="utf-8") as mf:
            json.dump({"story_blueprint": payload.story_blueprint}, mf)

    if payload.affiliate_url or payload.storefront_url or payload.auto_publish_platforms:
        from app.services.affiliate_service import affiliate_service

        saved = affiliate_service.save_project_affiliate(
            project_id=project_id_str,
            affiliate_url=payload.affiliate_url or "",
            storefront_url=payload.storefront_url or "",
            cta_keyword=payload.cta_keyword or "IN4",
        )
        if payload.auto_publish_platforms:
            ap_file = f"/tmp/aivideo_storage/autopub_{project_id_str}.json"
            os.makedirs("/tmp/aivideo_storage", exist_ok=True)
            with open(ap_file, "w", encoding="utf-8") as f:
                json.dump({"platforms": payload.auto_publish_platforms, **saved}, f)

    try:
        generate_project_assets.delay(project_id_str)
        logger.info(f"Dispatched generate_project_assets Celery task for project {project_id_str}")
    except Exception as exc:
        logger.warning(f"Celery dispatch failed: {exc}. Running generation via FastAPI background task.")
        background_tasks.add_task(_execute_asset_generation, project_id_str)

    return GenerateProjectResponse(
        project_id=project.id,
        status="GENERATING_ASSETS",
    )


@router.get("/{project_id}/preview", response_model=ProjectPreviewResponse)
async def get_project_preview(project_id: str, db: AsyncSession = Depends(get_db)):
    """Returns project, script, slides, voiceovers, and latest render status. Supports 'latest' / 'default-preview-id'."""
    project: Optional[Project] = None

    if project_id in ("default-preview-id", "latest"):
        latest_res = await db.execute(select(Project).order_by(desc(Project.created_at)).limit(1))
        project = latest_res.scalar_one_or_none()
    else:
        try:
            proj_uuid = uuid.UUID(project_id)
            res = await db.execute(select(Project).where(Project.id == proj_uuid))
            project = res.scalar_one_or_none()
        except ValueError:
            project = None

    if not project:
        demo_id = uuid.uuid4()
        return ProjectPreviewResponse(
            project_id=demo_id,
            title="TKH CAPITAL — Thị trường đứng yên hay chuẩn bị có biến?",
            topic_keyword="VN-Index tuần này",
            target_ratio="9:16",
            video_style="fintech",
            depth_mode="deep",
            brand_name="TKH CAPITAL",
            auto_render=False,
            status="REVIEW_READY",
            full_text="Nhập mã cổ phiếu (VD: FPT, VIC, MBB, VN-Index) hoặc dán bài phân tích vào thanh phía trên để xuất video tự động.",
            seo_title="VN-Index lúc này là cơ hội gom hàng hay chuẩn bị có biến?",
            seo_description="Cùng TKH Capital bóc tách dòng tiền, thanh khoản và định giá thị trường.",
            hashtags=["#chungkhoan", "#vnindex", "#dautu", "#tkhcapital"],
            scenes=[],
        )

    script_res = await db.execute(select(Script).where(Script.project_id == project.id))
    script = script_res.scalar_one_or_none()

    scenes_list: List[ScenePreview] = []
    if script:
        scene_res = await db.execute(
            select(Scene).where(Scene.script_id == script.id).order_by(Scene.scene_order)
        )
        for s in scene_res.scalars().all():
            scenes_list.append(
                ScenePreview(
                    id=s.id,
                    scene_order=s.scene_order,
                    narrative_text=s.narrative_text,
                    visual_prompt=s.visual_prompt,
                    sfx_tag=s.sfx_tag,
                    audio_url=s.audio_url,
                    image_url=s.image_url,
                    slide_data=s.slide_data,
                    word_timestamps=s.word_timestamps,
                    duration_seconds=s.duration_seconds,
                )
            )

    job_res = await db.execute(
        select(RenderJob)
        .where(RenderJob.project_id == project.id)
        .order_by(desc(RenderJob.created_at))
        .limit(1)
    )
    latest_job = job_res.scalar_one_or_none()

    return ProjectPreviewResponse(
        project_id=project.id,
        title=project.title,
        topic_keyword=project.topic_keyword,
        target_ratio=project.target_ratio.value if hasattr(project.target_ratio, "value") else str(project.target_ratio),
        video_style=getattr(project, "video_style", None) or "fintech",
        depth_mode=getattr(project, "depth_mode", None) or "deep",
        brand_name=getattr(project, "brand_name", None) or "TKH CAPITAL",
        auto_render=bool(getattr(project, "auto_render", False)),
        status=project.status.value if hasattr(project.status, "value") else str(project.status),
        latest_video_url=latest_job.output_video_url if latest_job else None,
        render_progress=latest_job.progress_percentage if latest_job else 0,
        render_error=latest_job.error_message if latest_job else None,
        full_text=script.full_text if script else "",
        seo_title=script.seo_title if script else project.title,
        seo_description=script.seo_description if script else "",
        hashtags=script.hashtags if script else [],
        scenes=scenes_list,
    )


@router.post("/{project_id}/render", response_model=RenderTriggerResponse)
async def trigger_render(
    project_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    render_job = RenderJob(
        project_id=project_id,
        progress_percentage=0,
    )
    db.add(render_job)

    stmt = (
        Project.__table__.update()
        .where(Project.id == project_id)
        .values(status=ProjectStatus.RENDERING)
    )
    await db.execute(stmt)
    await db.commit()
    await db.refresh(render_job)

    job_id_str = str(render_job.id)
    proj_id_str = str(project_id)

    try:
        task = render_final_video.delay(proj_id_str, job_id_str)
        render_job.celery_task_id = task.id
        await db.commit()
        task_id = task.id
    except Exception as exc:
        logger.warning(f"Celery dispatch failed: {exc}. Running render pipeline via FastAPI background task.")
        background_tasks.add_task(_execute_render_pipeline, proj_id_str, job_id_str, lambda pct: None)
        task_id = job_id_str

    return RenderTriggerResponse(
        task_id=task_id,
        render_job_id=render_job.id,
        status="RENDERING",
    )


@router.get("/{project_id}/render-status")
async def get_render_status(project_id: uuid.UUID):
    async def sse_event_stream():
        while True:
            async with AsyncSessionLocal() as poll_db:
                job_res = await poll_db.execute(
                    select(RenderJob)
                    .where(RenderJob.project_id == project_id)
                    .order_by(desc(RenderJob.created_at))
                    .limit(1)
                )
                job = job_res.scalar_one_or_none()

            if job:
                pct = job.progress_percentage
                video_url = job.output_video_url
                err = job.error_message
                is_done = pct >= 100 or err is not None

                payload = {
                    "project_id": str(project_id),
                    "render_job_id": str(job.id),
                    "progress_percentage": pct,
                    "status": "FAILED" if err else ("COMPLETED" if pct >= 100 else "RENDERING"),
                    "output_video_url": video_url,
                    "error_message": err,
                }
                yield {"event": "progress", "data": json.dumps(payload)}

                if is_done:
                    break

            await asyncio.sleep(1.0)

    return EventSourceResponse(sse_event_stream())
