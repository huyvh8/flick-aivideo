import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.project import Project, Script
from app.models.scene import Scene
from app.services.image_service import image_service
from app.services.slide_renderer_service import slide_renderer_service
from app.services.tts_service import tts_service
from app.services.video_motion_service import video_motion_service

router = APIRouter()


class UpdateSceneRequest(BaseModel):
    narrative_text: Optional[str] = None
    visual_prompt: Optional[str] = None
    slide_data: Optional[Dict[str, Any]] = None
    regenerate_image: bool = False
    regenerate_voice: bool = False


class UpdateSceneResponse(BaseModel):
    id: uuid.UUID
    scene_order: int
    narrative_text: str
    visual_prompt: str
    audio_url: str
    image_url: str
    slide_data: Optional[Dict[str, Any]] = None
    word_timestamps: Optional[List[Dict[str, Any]]] = None
    duration_seconds: float


@router.put("/{scene_id}", response_model=UpdateSceneResponse)
async def update_scene(
    scene_id: uuid.UUID,
    payload: UpdateSceneRequest,
    db: AsyncSession = Depends(get_db),
):
    """Updates scene voiceover text or Fintech slide fields and re-renders on demand."""
    result = await db.execute(select(Scene).where(Scene.id == scene_id))
    scene = result.scalar_one_or_none()
    if not scene:
        raise HTTPException(status_code=404, detail="Không tìm thấy phân cảnh")

    script_res = await db.execute(select(Script).where(Script.id == scene.script_id))
    script = script_res.scalar_one_or_none()
    project: Optional[Project] = None
    if script:
        proj_res = await db.execute(select(Project).where(Project.id == script.project_id))
        project = proj_res.scalar_one_or_none()

    video_style = (getattr(project, "video_style", None) or "fintech") if project else "fintech"
    brand_name = (getattr(project, "brand_name", None) or "TKH CAPITAL") if project else "TKH CAPITAL"
    proj_id_str = str(project.id) if project else str(scene.script_id)

    if (payload.narrative_text and payload.narrative_text != scene.narrative_text) or payload.regenerate_voice:
        new_text = payload.narrative_text or scene.narrative_text
        spk_role = (scene.slide_data or {}).get("speaker_role", "narrator")
        beat_t = (scene.slide_data or {}).get("beat_type", "setup")
        voice_res = await tts_service.generate_voiceover(
            new_text,
            speaker_role=spk_role,
            natural_mode=(video_style != "fintech"),
            beat_type=beat_t,
        )
        scene.narrative_text = new_text
        scene.audio_url = voice_res.audio_url or scene.audio_url
        pad = 0.42 if video_style == "fintech" else 0.28
        scene.duration_seconds = round(voice_res.duration_seconds + pad, 2)
        scene.word_timestamps = [w.model_dump() for w in voice_res.word_timestamps]

    if video_style == "fintech" and (payload.slide_data is not None or payload.regenerate_image):
        merged_spec = dict(scene.slide_data or {})
        if payload.slide_data:
            merged_spec.update(payload.slide_data)
        if merged_spec.get("visual_template") == "ai_3d_metaphor" and (
            not merged_spec.get("metaphor_image_b64") or payload.regenerate_image
        ):
            m_prompt = merged_spec.get("metaphor_prompt") or f"3D dark metallic financial emblem for {merged_spec.get('headline_line1', '')}"
            new_b64 = await image_service.generate_dark_3d_metaphor_b64(m_prompt, scene_id=scene.scene_order)
            if new_b64:
                merged_spec["metaphor_image_b64"] = new_b64
        rendered = await slide_renderer_service.render_single_slide(
            project_id=proj_id_str,
            scene_order=scene.scene_order,
            slide_spec=merged_spec,
            brand_name=brand_name,
        )
        scene.slide_data = merged_spec
        scene.image_url = rendered.preview_url
    elif video_style != "fintech" and (
        (payload.visual_prompt and payload.visual_prompt != scene.visual_prompt) or payload.regenerate_image
    ):
        new_prompt = payload.visual_prompt or scene.visual_prompt
        prompt_edited = bool(payload.visual_prompt and payload.visual_prompt != scene.visual_prompt)

        # Deduplicate Pixabay clips across sibling scenes AND exclude this scene's previous clip on regenerate
        sib_res = await db.execute(select(Scene).where(Scene.script_id == scene.script_id))
        used_video_ids = {
            int(s.slide_data["pixabay_video_id"])
            for s in sib_res.scalars().all()
            if isinstance(s.slide_data, dict) and s.slide_data.get("pixabay_video_id") is not None
        }
        cur_broll = None if prompt_edited else (scene.slide_data or {}).get("broll_query")
        regen_seed = abs(hash(f"seed_{proj_id_str}_{scene.scene_order}_{uuid.uuid4().hex[:6]}")) % 2_000_000_000

        img_res = await image_service.generate_scene_image(
            prompt=new_prompt,
            aspect_ratio="9:16",
            scene_id=scene.scene_order,
            style_mode=video_style,
            broll_query=cur_broll,
            used_video_ids=used_video_ids,
            seed=regen_seed,
        )
        scene.visual_prompt = new_prompt
        scene.image_url = img_res.image_url
        merged_meta = dict(scene.slide_data or {})
        if img_res.meta_video_id is not None:
            merged_meta["pixabay_video_id"] = img_res.meta_video_id
        else:
            merged_meta.pop("pixabay_video_id", None)
        merged_meta["image_provider"] = img_res.provider

        if img_res.image_url and "assets/images/" in img_res.image_url:
            import os
            fname = img_res.image_url.split("assets/images/")[-1]
            base_no_ext, ext = os.path.splitext(os.path.join("/tmp/aivideo_storage", fname))
            # Skip I2V when scene already has real live-action camera footage (_live.mp4)
            if os.path.exists(f"{base_no_ext}_live.mp4"):
                merged_meta["has_motion_clip"] = False
            else:
                raw_src = f"{base_no_ext}_raw{ext}"
                act_p = merged_meta.get("action_prompt") or new_prompt
                out_m = await video_motion_service.animate_scene_image(
                    image_path=raw_src if os.path.exists(raw_src) else f"{base_no_ext}{ext}",
                    action_prompt=act_p,
                    output_mp4_path=f"{base_no_ext}_motion.mp4",
                    scene_id=scene.scene_order,
                    duration_seconds=scene.duration_seconds,
                )
                merged_meta["has_motion_clip"] = bool(out_m)
        scene.slide_data = merged_meta

    await db.commit()
    await db.refresh(scene)

    return UpdateSceneResponse(
        id=scene.id,
        scene_order=scene.scene_order,
        narrative_text=scene.narrative_text,
        visual_prompt=scene.visual_prompt,
        audio_url=scene.audio_url or "",
        image_url=scene.image_url or "",
        slide_data=scene.slide_data,
        word_timestamps=scene.word_timestamps,
        duration_seconds=scene.duration_seconds,
    )
