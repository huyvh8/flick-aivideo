import asyncio
import concurrent.futures
import logging
import os
import shutil
import subprocess
import tempfile
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import sessionmaker

from app.core.celery_app import celery_app
from app.core.config import settings
from app.models.project import Project, ProjectStatus, Script
from app.models.scene import RenderJob, Scene
from app.services.affiliate_service import affiliate_service
from app.services.image_service import image_service
from app.services.llm_service import CREATIVE_STYLE_CONFIGS, FintechSlideSpec, llm_service
from app.services.market_research_service import market_research_service
from app.services.omnichannel_service import omnichannel_service
from app.services.slide_renderer_service import slide_renderer_service
from app.services.storage_service import storage_service
from app.services.tts_service import tts_service
from app.services.video_motion_service import video_motion_service
from app.workers.ffmpeg_engine.audio_mixer import AudioMixer
from app.workers.ffmpeg_engine.cinema_compositor import Cinema25DCompositor
from app.workers.ffmpeg_engine.fintech_compositor import FintechCompositor
from app.workers.ffmpeg_engine.ken_burns import KenBurnsEngine
from app.workers.ffmpeg_engine.subtitle_builder import SubtitleBuilder
from app.workers.ffmpeg_engine.video_renderer import VideoRenderer

logger = logging.getLogger(__name__)

SYNC_DATABASE_URL = settings.DATABASE_URL.replace("+asyncpg", "+psycopg2")
sync_engine = create_engine(SYNC_DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=10)
SyncSessionLocal = sessionmaker(bind=sync_engine, autocommit=False, autoflush=False)


def _update_job_progress(job_id: str, progress: int, error_message: Optional[str] = None):
    with SyncSessionLocal() as session:
        try:
            job_uuid = uuid.UUID(job_id) if isinstance(job_id, str) else job_id
            stmt = (
                update(RenderJob)
                .where(RenderJob.id == job_uuid)
                .values(progress_percentage=progress, error_message=error_message)
            )
            session.execute(stmt)
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.warning(f"Failed to update job progress in DB: {exc}")


def _update_project_and_job_success(project_id: str, job_id: str, video_url: str):
    with SyncSessionLocal() as session:
        try:
            proj_uuid = uuid.UUID(project_id) if isinstance(project_id, str) else project_id
            job_uuid = uuid.UUID(job_id) if isinstance(job_id, str) else job_id

            session.execute(
                update(Project).where(Project.id == proj_uuid).values(status=ProjectStatus.COMPLETED)
            )
            session.execute(
                update(RenderJob)
                .where(RenderJob.id == job_uuid)
                .values(
                    progress_percentage=100,
                    output_video_url=video_url,
                    error_message=None,
                )
            )
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.error(f"Failed to record render success in DB: {exc}")


def _update_project_and_job_failed(project_id: str, job_id: str, error_msg: str):
    with SyncSessionLocal() as session:
        try:
            proj_uuid = uuid.UUID(project_id) if isinstance(project_id, str) else project_id
            job_uuid = uuid.UUID(job_id) if isinstance(job_id, str) else job_id

            session.execute(
                update(Project).where(Project.id == proj_uuid).values(status=ProjectStatus.FAILED)
            )
            session.execute(
                update(RenderJob)
                .where(RenderJob.id == job_uuid)
                .values(error_message=error_msg)
            )
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.error(f"Failed to record render failure in DB: {exc}")


def _load_project_data(project_id: str) -> Dict[str, Any]:
    with SyncSessionLocal() as session:
        proj_uuid = uuid.UUID(project_id) if isinstance(project_id, str) else project_id
        project = session.execute(select(Project).where(Project.id == proj_uuid)).scalar_one_or_none()
        if not project:
            return {}

        script = session.execute(select(Script).where(Script.project_id == proj_uuid)).scalar_one_or_none()
        scenes = []
        if script:
            scenes = list(
                session.execute(
                    select(Scene).where(Scene.script_id == script.id).order_by(Scene.scene_order)
                ).scalars().all()
            )

        return {
            "project_id": str(project.id),
            "title": (script.seo_title if script and script.seo_title else project.title),
            "description": (script.seo_description if script and script.seo_description else ""),
            "hashtags": (script.hashtags if script and script.hashtags else []),
            "video_style": getattr(project, "video_style", None) or "fintech",
            "depth_mode": getattr(project, "depth_mode", None) or "deep",
            "brand_name": getattr(project, "brand_name", None) or "TKH CAPITAL",
            "target_ratio": project.target_ratio.value if hasattr(project.target_ratio, "value") else str(project.target_ratio),
            "scenes": [
                {
                    "id": str(s.id),
                    "scene_order": s.scene_order,
                    "narrative_text": s.narrative_text,
                    "visual_prompt": s.visual_prompt,
                    "sfx_tag": s.sfx_tag,
                    "audio_url": s.audio_url,
                    "image_url": s.image_url,
                    "slide_data": s.slide_data,
                    "word_timestamps": s.word_timestamps or [],
                    "duration_seconds": max(2.5, s.duration_seconds or 3.0),
                }
                for s in scenes
            ],
        }


async def _generate_all_ai_assets_async(
    project_id: str,
    topic: str,
    ratio_str: str,
    video_style: str = "fintech",
    depth_mode: str = "deep",
    brand_name: str = "TKH CAPITAL",
) -> Dict[str, Any]:
    """Runs Market Research + LLM Script + Parallel Voiceovers + Fintech Slide Rendering."""
    market_ctx = ""
    recent_prices: List[float] = []
    ohlcv_candles: List[Dict[str, Any]] = []
    news_items: List[Dict[str, str]] = []
    detected_ticker: Optional[str] = None
    is_pasted = False

    is_creative_mode = video_style in CREATIVE_STYLE_CONFIGS
    if video_style == "fintech":
        research = await market_research_service.gather_context(topic)
        market_ctx = research.summary_context
        recent_prices = research.recent_prices
        ohlcv_candles = research.ohlcv_candles
        news_items = research.news_items
        detected_ticker = research.ticker
        is_pasted = research.is_pasted_script
    else:
        is_pasted = len(topic.strip()) > 320
        if video_style == "affiliate_haul":
            import re as _re

            urls = _re.findall(r"https?://[^\s]+", topic)
            if urls:
                prod_info = await affiliate_service.extract_product_url(urls[0])
                existing_aff = affiliate_service.get_project_affiliate(project_id)
                if not existing_aff.get("affiliate_url"):
                    affiliate_service.save_project_affiliate(
                        project_id=project_id,
                        affiliate_url=urls[0],
                        storefront_url=existing_aff.get("storefront_url", ""),
                        cta_keyword=existing_aff.get("cta_keyword", "IN4"),
                        product_name=prod_info.get("title", ""),
                    )
                if prod_info.get("title") and prod_info["title"] != urls[0]:
                    topic = f"{topic}\n\nTHÔNG TIN SẢN PHẨM BÓC TÁCH TỰ ĐỘNG:\nTên: {prod_info['title']}\nMô tả: {prod_info.get('description', '')}"

    story_blueprint: Optional[str] = None
    meta_file = f"/tmp/aivideo_storage/meta_{project_id}.json"
    if os.path.exists(meta_file):
        try:
            import json as _mjson

            with open(meta_file, "r", encoding="utf-8") as mf:
                story_blueprint = _mjson.load(mf).get("story_blueprint")
        except Exception:
            pass

    script_output = await llm_service.generate_script(
        topic=topic,
        aspect_ratio=ratio_str,
        video_style=video_style,
        depth_mode=depth_mode,
        brand_name=brand_name,
        market_context=market_ctx,
        recent_prices=recent_prices,
        ohlcv_candles=ohlcv_candles,
        news_items=news_items,
        ticker=detected_ticker,
        is_pasted_script=is_pasted,
        story_blueprint=story_blueprint,
    )

    img_sem = asyncio.Semaphore(3)

    if is_creative_mode:
        # Deterministic seed per project/video + Scene-1 reference image passthrough for Character Consistency!
        used_video_ids: set = set()
        vid_lock = asyncio.Lock()
        project_seed = abs(hash(f"seed_{project_id}")) % 2_000_000_000
        ref_holder: Dict[str, Optional[str]] = {"path": None}

        async def _gen_creative_img(sc_obj, is_anchor: bool = False):
            if video_style in ("real_cinema", "affiliate_haul", "dark_authority"):
                async with vid_lock:
                    return await image_service.generate_scene_image(
                        prompt=sc_obj.visual_prompt,
                        aspect_ratio=ratio_str,
                        scene_id=sc_obj.scene_id,
                        style_mode=video_style,
                        broll_query=getattr(sc_obj, "broll_query", None),
                        used_video_ids=used_video_ids,
                        seed=project_seed,
                    )
            async with img_sem:
                res = await image_service.generate_scene_image(
                    prompt=sc_obj.visual_prompt,
                    aspect_ratio=ratio_str,
                    scene_id=sc_obj.scene_id,
                    style_mode=video_style,
                    broll_query=getattr(sc_obj, "broll_query", None),
                    seed=project_seed,
                    reference_image_path=None if is_anchor else ref_holder["path"],
                )
                if is_anchor and res and res.image_url and "assets/images/" in res.image_url:
                    fname = res.image_url.split("assets/images/")[-1]
                    cand = os.path.join("/tmp/aivideo_storage", fname)
                    if os.path.exists(cand):
                        ref_holder["path"] = cand
                return res

        dialogue_pairs = [(sc.text, getattr(sc, "speaker_role", "narrator")) for sc in script_output.scenes]
        # Generate Scene 1 anchor image first (when AI art mode) so Scenes 2..N receive reference_image_path + locked seed!
        if video_style not in ("real_cinema", "affiliate_haul", "dark_authority") and len(script_output.scenes) > 1:
            voice_task = tts_service.generate_dialogue_voiceovers(dialogue_pairs, natural_mode=True)
            first_img = await _gen_creative_img(script_output.scenes[0], is_anchor=True)
            rest_imgs, voice_results = await asyncio.gather(
                asyncio.gather(*(_gen_creative_img(sc, is_anchor=False) for sc in script_output.scenes[1:])),
                voice_task,
            )
            creative_imgs = [first_img, *rest_imgs]
        else:
            voice_results, creative_imgs = await asyncio.gather(
                tts_service.generate_dialogue_voiceovers(dialogue_pairs, natural_mode=True),
                asyncio.gather(*(_gen_creative_img(sc, is_anchor=(i == 0)) for i, sc in enumerate(script_output.scenes))),
            )

        # Animate AI keyframes sequentially (skip when scene already has real live-action .mp4 camera footage!)
        i2v_sem = asyncio.Semaphore(1)

        async def _animate_one(idx_i: int) -> bool:
            sc_obj = script_output.scenes[idx_i]
            img_res = creative_imgs[idx_i]
            vo_res = voice_results[idx_i]
            if not img_res.image_url or "assets/images/" not in img_res.image_url:
                return False
            fname = img_res.image_url.split("assets/images/")[-1]
            base_no_ext, ext = os.path.splitext(os.path.join("/tmp/aivideo_storage", fname))
            # If real live camera footage already exists on disk, no synthetic AI I2V needed!
            if os.path.exists(f"{base_no_ext}_live.mp4") or img_res.provider == "pixabay_video":
                return True

            raw_src = f"{base_no_ext}_raw{ext}"
            src_img = raw_src if os.path.exists(raw_src) else f"{base_no_ext}{ext}"
            motion_dst = f"{base_no_ext}_motion.mp4"
            act_p = getattr(sc_obj, "action_prompt", None) or sc_obj.visual_prompt

            async with i2v_sem:
                out_mp4 = await video_motion_service.animate_scene_image(
                    image_path=src_img,
                    action_prompt=act_p,
                    output_mp4_path=motion_dst,
                    scene_id=sc_obj.scene_id,
                    duration_seconds=vo_res.duration_seconds,
                )
                return bool(out_mp4 and os.path.exists(out_mp4))

        motion_flags = await asyncio.gather(*(_animate_one(i) for i in range(len(script_output.scenes))))

        scene_assets = []
        for idx, sc in enumerate(script_output.scenes):
            voice_res = voice_results[idx]
            img_res = creative_imgs[idx]
            c_meta = dict(
                sc.__dict__.get("creative_meta")
                or {
                    "mode": video_style,
                    "speaker_role": getattr(sc, "speaker_role", "narrator"),
                    "speaker_name": getattr(sc, "speaker_name", "Dẫn chuyện"),
                    "camera_motion": getattr(sc, "camera_motion", "zoom_in"),
                    "bgm_mood": script_output.bgm_mood or "fantasy",
                    "chapter_tag": getattr(sc, "chapter_tag", None) or f"CẢNH {idx + 1:02d}",
                }
            )
            c_meta["has_motion_clip"] = bool(motion_flags[idx])
            if getattr(img_res, "meta_video_id", None) is not None:
                c_meta["pixabay_video_id"] = img_res.meta_video_id
            c_meta["image_provider"] = getattr(img_res, "provider", None)
            beat_t = c_meta.get("beat_type", "setup")
            # Give Twist & Golden Quote extra emotional breathing space so the punchline truly lingers!
            tail_pad = 0.65 if beat_t == "golden_quote" else (0.36 if beat_t == "twist" else 0.18)
            scene_assets.append({
                "scene_order": sc.scene_id,
                "narrative_text": sc.text,
                "visual_prompt": sc.visual_prompt,
                "sfx_tag": sc.sfx_tag,
                "audio_url": voice_res.audio_url,
                "image_url": img_res.image_url,
                "slide_data": c_meta,
                "word_timestamps": [w.model_dump() for w in voice_res.word_timestamps],
                "duration_seconds": round(voice_res.duration_seconds + tail_pad, 2),
            })

        return {
            "title": script_output.title,
            "description": script_output.description,
            "hashtags": script_output.hashtags,
            "full_text": "\n".join(sc.text for sc in script_output.scenes),
            "scenes": scene_assets,
        }

    # Generate bespoke 3D metaphors concurrently while batch-synthesizing voiceovers (2 WebSocket calls total!)
    async def _populate_3d_metaphor(sc_obj):
        spec = sc_obj.slide_data
        if video_style == "fintech" and spec and spec.visual_template == "ai_3d_metaphor" and spec.metaphor_prompt:
            async with img_sem:
                spec.metaphor_image_b64 = await image_service.generate_dark_3d_metaphor_b64(
                    spec.metaphor_prompt, scene_id=sc_obj.scene_id
                )

    voice_task = tts_service.generate_batch_voiceovers([sc.text for sc in script_output.scenes])
    metaphor_task = asyncio.gather(*(_populate_3d_metaphor(sc) for sc in script_output.scenes))
    voice_results, _ = await asyncio.gather(voice_task, metaphor_task)
    voice_providers = [vr.provider for vr in voice_results]

    # Enforce 100% single consistent voice across all scenes (never mix 2 speakers!)
    if len(set(voice_providers)) > 1:
        target_prov = "edge_tts" if "edge_tts" in voice_providers else ("gemini_tts" if "gemini_tts" in voice_providers else "gtts")
        logger.info(f"Detected mixed TTS providers ({set(voice_providers)}); unifying all scenes to {target_prov}...")
        for idx, sc in enumerate(script_output.scenes):
            if voice_providers[idx] != target_prov:
                try:
                    await asyncio.sleep(1.2)
                    if target_prov == "edge_tts":
                        retry_v = await tts_service._call_edge_tts(sc.text)
                    elif target_prov == "gemini_tts":
                        retry_v = await tts_service._call_gemini_tts(sc.text)
                    else:
                        retry_v = await tts_service._call_gtts(sc.text)
                    if retry_v:
                        voice_results[idx] = retry_v
                        voice_providers[idx] = target_prov
                except Exception as exc:
                    logger.warning(f"TTS unification retry ({target_prov}) failed for scene {idx + 1}: {exc}")

        # Final guarantee: if still mixed, unify everything to reliable gTTS so speaker never changes mid-video
        if len(set(voice_providers)) > 1:
            for idx, sc in enumerate(script_output.scenes):
                if voice_providers[idx] != "gtts":
                    g_res = await tts_service._call_gtts(sc.text)
                    if g_res:
                        voice_results[idx] = g_res
                        voice_providers[idx] = "gtts"

    # Generate visuals: Fintech 4-layer slides OR legacy B-roll
    slide_Specs_dicts = [
        (sc.slide_data or FintechSlideSpec()).model_dump() for sc in script_output.scenes
    ]
    rendered_slides = []
    if video_style == "fintech":
        rendered_slides = await slide_renderer_service.render_project_slides(
            project_id=project_id,
            slides=slide_Specs_dicts,
            brand_name=brand_name,
        )

    scene_assets = []
    for idx, sc in enumerate(script_output.scenes):
        voice_res = voice_results[idx]
        if video_style == "fintech" and idx < len(rendered_slides):
            img_url = rendered_slides[idx].preview_url
            # Add +0.42s breathing room so numbers register cleanly before next slide
            scene_dur = round(voice_res.duration_seconds + 0.42, 2)
        else:
            img_res = await image_service.generate_scene_image(
                prompt=sc.visual_prompt,
                aspect_ratio=ratio_str,
                scene_id=sc.scene_id,
            )
            img_url = img_res.image_url
            scene_dur = voice_res.duration_seconds

        scene_assets.append({
            "scene_order": sc.scene_id,
            "narrative_text": sc.text,
            "visual_prompt": sc.visual_prompt,
            "sfx_tag": sc.sfx_tag,
            "audio_url": voice_res.audio_url,
            "image_url": img_url,
            "slide_data": slide_Specs_dicts[idx] if video_style == "fintech" else None,
            "word_timestamps": [w.model_dump() for w in voice_res.word_timestamps],
            "duration_seconds": scene_dur,
        })

    return {
        "title": script_output.title,
        "description": script_output.description,
        "hashtags": script_output.hashtags,
        "full_text": "\n".join(sc.text for sc in script_output.scenes),
        "scenes": scene_assets,
    }


def _execute_asset_generation(project_id: str, progress_cb: Optional[Any] = None):
    """Generates Research, LLM Script, Voiceovers, and Slide Layers; chains into Render if auto_render=True."""
    with SyncSessionLocal() as session:
        proj_uuid = uuid.UUID(project_id) if isinstance(project_id, str) else project_id
        project = session.execute(select(Project).where(Project.id == proj_uuid)).scalar_one_or_none()
        if not project:
            raise ValueError(f"Project not found with id {project_id}")

        topic = project.topic_keyword
        ratio_str = project.target_ratio.value if hasattr(project.target_ratio, "value") else str(project.target_ratio)
        video_style = getattr(project, "video_style", None) or "fintech"
        depth_mode = getattr(project, "depth_mode", None) or "deep"
        brand_name = getattr(project, "brand_name", None) or "TKH CAPITAL"
        should_auto_render = bool(getattr(project, "auto_render", False))

    generated = asyncio.run(
        _generate_all_ai_assets_async(
            project_id=project_id,
            topic=topic,
            ratio_str=ratio_str,
            video_style=video_style,
            depth_mode=depth_mode,
            brand_name=brand_name,
        )
    )

    auto_job_id: Optional[str] = None
    with SyncSessionLocal() as session:
        proj_uuid = uuid.UUID(project_id) if isinstance(project_id, str) else project_id
        project = session.execute(select(Project).where(Project.id == proj_uuid)).scalar_one_or_none()
        if not project:
            return

        script = Script(
            project_id=proj_uuid,
            full_text=generated["full_text"],
            seo_title=generated["title"][:255],
            seo_description=generated["description"],
            hashtags=generated["hashtags"],
        )
        session.add(script)
        session.flush()

        for sc in generated["scenes"]:
            scene_record = Scene(
                script_id=script.id,
                scene_order=sc["scene_order"],
                narrative_text=sc["narrative_text"],
                visual_prompt=sc["visual_prompt"],
                sfx_tag=sc["sfx_tag"],
                audio_url=sc["audio_url"],
                image_url=sc["image_url"],
                slide_data=sc.get("slide_data"),
                word_timestamps=sc["word_timestamps"],
                duration_seconds=sc["duration_seconds"],
            )
            session.add(scene_record)

        project.title = generated["title"][:255]
        if should_auto_render:
            project.status = ProjectStatus.RENDERING
            render_job = RenderJob(project_id=proj_uuid, progress_percentage=8)
            session.add(render_job)
            session.flush()
            auto_job_id = str(render_job.id)
        else:
            project.status = ProjectStatus.REVIEW_READY
        session.commit()

    if should_auto_render and auto_job_id:
        logger.info(f"Auto-render enabled for project {project_id}; dispatching render_final_video (job {auto_job_id})...")
        try:
            render_final_video.delay(project_id, auto_job_id)
        except Exception as dispatch_exc:
            logger.warning(f"Celery render dispatch fallback to inline ({dispatch_exc})...")
            try:
                video_url = _execute_render_pipeline(
                    project_id=project_id,
                    job_id=auto_job_id,
                    progress_callback=lambda pct: _update_job_progress(auto_job_id, pct),
                )
                _update_project_and_job_success(project_id, auto_job_id, video_url)
            except Exception as render_exc:
                _update_project_and_job_failed(project_id, auto_job_id, str(render_exc))
                raise


MOOD_BGM_CATALOG: Dict[str, List[tuple[str, str]]] = {
    "thriller": [
        ("complex", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/The%20Complex.mp3"),
        ("crypto", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Crypto.mp3"),
        ("volatile", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Volatile%20Reaction.mp3"),
        ("darkwalk", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Dark%20Walk.mp3"),
    ],
    "epic": [
        ("heroic_age", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Heroic%20Age.mp3"),
    ],
    "fantasy": [
        ("enchanted_journey", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Enchanted%20Journey.mp3"),
    ],
    "cheerful": [
        ("carefree", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Carefree.mp3"),
    ],
    "emotional": [
        ("heartbreaking", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Heartbreaking.mp3"),
    ],
    "warm_piano": [
        ("touching_moments_two", "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Touching%20Moments%20Two%20-%20Higher.mp3"),
    ],
}


_LYRIA_COOLDOWN_UNTIL: float = 0.0

LYRIA_MOOD_PROMPTS: Dict[str, str] = {
    "emotional": "Instrumental only, no vocals: intimate melancholic cinema piano with subtle warm cello swells, 72 BPM, clean modern indie film score.",
    "warm_piano": "Instrumental only, no vocals: hopeful warm solo grand piano with gentle strings breakthrough, 82 BPM, uplifting emotional short film ending.",
    "thriller": "Instrumental only, no vocals: minimalist dark pulse bass and subtle atmospheric synth pads, 92 BPM, sleek tech documentary tension.",
    "fantasy": "Instrumental only, no vocals: nostalgic Studio Ghibli style acoustic piano, soft flute and gentle strings, 78 BPM, dreamy bittersweet wonder.",
    "epic": "Instrumental only, no vocals: cinematic orchestral drums and soaring string ostinato, 108 BPM, dramatic hero rise.",
    "cheerful": "Instrumental only, no vocals: cozy acoustic guitar and light lo-fi Rhodes chords, 96 BPM, sunny morning lifestyle vlog.",
}


def _try_generate_lyria_bgm(mood: str, out_wav: str) -> Optional[str]:
    """Attempts to compose original cinema BGM via Gemini Lyria 3.5 (auto-cooldown on Free Tier 429)."""
    global _LYRIA_COOLDOWN_UNTIL
    import base64
    import time as _time
    import httpx
    from app.core.config import settings

    if not settings.GEMINI_API_KEY or _time.time() < _LYRIA_COOLDOWN_UNTIL:
        return None
    if os.path.exists(out_wav) and os.path.getsize(out_wav) > 120000:
        return out_wav

    prompt = LYRIA_MOOD_PROMPTS.get(mood, LYRIA_MOOD_PROMPTS["emotional"])
    try:
        resp = httpx.post(
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            headers={"x-goog-api-key": settings.GEMINI_API_KEY, "Content-Type": "application/json"},
            json={"model": "lyria-3.5", "input": prompt},
            timeout=60.0,
        )
        if resp.status_code == 429:
            _LYRIA_COOLDOWN_UNTIL = _time.time() + 900.0
            logger.info("Lyria 3.5 rate-limited (HTTP 429); cooling down 15m and using catalog BGM.")
            return None
        if resp.status_code >= 400:
            return None
        aud_blocks = [
            it
            for st in resp.json().get("steps", [])
            if st.get("type") == "model_output"
            for it in st.get("content", [])
            if it.get("type") == "audio" and it.get("data")
        ]
        if not aud_blocks:
            return None
        raw_bytes = base64.b64decode(aud_blocks[-1]["data"])
        raw_tmp = out_wav + ".raw"
        with open(raw_tmp, "wb") as f:
            f.write(raw_bytes)
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", raw_tmp,
                "-af", "highpass=f=40,afade=t=in:st=0:d=1.0,loudnorm=I=-16:TP=-1.5:LRA=9",
                "-ar", "44100", "-ac", "2", out_wav,
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
        )
        if os.path.exists(raw_tmp):
            os.remove(raw_tmp)
        logger.info(f"Composed original Lyria 3.5 BGM ({mood}) -> {out_wav}")
        return out_wav
    except Exception as exc:
        logger.warning(f"Lyria 3.5 BGM fallback ({exc})")
        return None


def _ensure_sound_design_assets(project_id: str, story_text: str = "") -> Dict[str, Optional[str]]:
    """Prepares cached Twist Riser+Hit SFX, context-matched Ambient Bed (rain / station / city), and Warm Piano BGM."""
    os.makedirs("/tmp/aivideo_storage", exist_ok=True)
    riser_path = "/tmp/aivideo_storage/sfx_twist_riser_hit_v1.wav"
    low = (story_text or "").lower()
    is_rain = any(k in low for k in ("mưa", "rain", "đêm", "khuya", "bão", "lạnh", "cửa sổ"))
    amb_key = "rain" if is_rain else "station_city"
    ambient_path = f"/tmp/aivideo_storage/ambient_{amb_key}_v1.wav"

    # 1. Twist Riser (0..1.25s rising filtered air swell) + Subtle Warm Impact Hit (1.25..1.70s)
    if not os.path.exists(riser_path) or os.path.getsize(riser_path) < 8000:
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-f", "lavfi", "-i", "anoisesrc=color=pink:r=44100:d=1.30:a=0.18",
                    "-f", "lavfi", "-i", "aevalsrc='0.48*sin(2*PI*(95-48*t)*t)*exp(-4.8*t)':s=44100:d=0.65",
                    "-filter_complex",
                    "[0:a]bandpass=f=850:width_type=h:w=900,afade=t=in:st=0:d=1.18:curve=exp,afade=t=out:st=1.20:d=0.10[rise];"
                    "[1:a]adelay=1220|1220,lowpass=f=220[hit];"
                    "[rise][hit]amix=inputs=2:duration=longest:normalize=0,volume=0.82[out]",
                    "-map", "[out]", "-ar", "44100", "-ac", "2", riser_path,
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
            )
        except Exception as exc:
            logger.warning(f"Twist riser SFX synthesis skipped: {exc}")
            riser_path = None

    # 2. Gentle Ambient Bed (soft rain or distant city/train station evening hum)
    if not os.path.exists(ambient_path) or os.path.getsize(ambient_path) < 20000:
        try:
            if is_rain:
                amb_af = "highpass=f=450,lowpass=f=3600,aecho=0.8:0.7:45:0.25,volume=0.45"
                src_in = "anoisesrc=color=pink:r=44100:d=18:a=0.16"
            else:
                amb_af = "highpass=f=90,lowpass=f=850,aecho=0.7:0.8:90:0.30,volume=0.40"
                src_in = "anoisesrc=color=brown:r=44100:d=18:a=0.18"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i", src_in,
                    "-af", amb_af, "-ar", "44100", "-ac", "2", ambient_path,
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
            )
        except Exception as exc:
            logger.warning(f"Ambient bed synthesis skipped: {exc}")
            ambient_path = None

    # 3. Warm Piano / Strings resolution BGM for Twist & Golden Quote half
    warm_bgm_path, _ = _ensure_fintech_bgm_and_tick(project_id, mood="warm_piano")
    return {"riser_hit": riser_path, "ambient": ambient_path, "warm_bgm": warm_bgm_path}


def _ensure_fintech_bgm_and_tick(project_id: str = "", mood: str = "thriller") -> tuple[Optional[str], Optional[str]]:
    """Downloads/caches mood-matched royalty-free score + Sub-Bass Whoosh Hit SFX."""
    import httpx

    os.makedirs("/tmp/aivideo_storage", exist_ok=True)
    tracks = MOOD_BGM_CATALOG.get(mood) or MOOD_BGM_CATALOG["thriller"]
    chosen_idx = (sum(ord(c) for c in project_id) % len(tracks)) if project_id else 0
    track_key, track_url = tracks[chosen_idx]
    bgm_path = f"/tmp/aivideo_storage/dark_thriller_bgm_{track_key}.wav"
    tick_path = "/tmp/aivideo_storage/fintech_cinematic_hit_v2.wav"

    lyria_path = f"/tmp/aivideo_storage/lyria_bgm_{mood}.wav"
    if _try_generate_lyria_bgm(mood, lyria_path):
        bgm_path = lyria_path
    elif not os.path.exists(bgm_path) or os.path.getsize(bgm_path) < 100000:
        raw_mp3 = f"/tmp/aivideo_storage/raw_{track_key}.mp3"
        try:
            if not os.path.exists(raw_mp3) or os.path.getsize(raw_mp3) < 250000:
                subprocess.run(
                    [
                        "curl", "-fsSL", "--max-time", "8", "-r", "0-2200000",
                        "-A", "AIVideoStudio/1.0", track_url, "-o", raw_mp3,
                    ],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                )
            if not os.path.exists(raw_mp3) or os.path.getsize(raw_mp3) < 100000:
                raise RuntimeError("Downloaded BGM too small")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-t", "90", "-i", raw_mp3,
                    "-af", "highpass=f=40,afade=t=in:st=0:d=1.2,afade=t=out:st=88:d=1.8,loudnorm=I=-16:TP=-1.5:LRA=9",
                    "-ar", "44100", "-ac", "2", bgm_path,
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
            )
            logger.info(f"Prepared Mood BGM ({mood}/{track_key}) -> {bgm_path}")
        except Exception as dl_exc:
            logger.warning(f"BGM ({mood}) download timed out ({dl_exc}); generating rich mood score...")
            try:
                mood_exprs = {
                    "fantasy": "0.24*sin(2*PI*261.63*t)*exp(-2.2*mod(t,0.75)) + 0.20*sin(2*PI*329.63*t)*exp(-2.5*mod(t+0.25,0.75)) + 0.18*sin(2*PI*392.00*t)*exp(-2.0*mod(t+0.5,0.75)) + 0.14*sin(2*PI*523.25*t)*exp(-3.0*mod(t,1.5))",
                    "epic": "0.34*sin(2*PI*65.41*t)*exp(-3.2*mod(t,0.5)) + 0.22*sin(2*PI*130.81*t)*exp(-2.5*mod(t,1.0)) + 0.18*sin(2*PI*196.00*t)",
                    "cheerful": "0.24*sin(2*PI*329.63*t)*exp(-5.0*mod(t,0.33)) + 0.20*sin(2*PI*392.00*t)*exp(-5.0*mod(t+0.16,0.33)) + 0.16*sin(2*PI*523.25*t)*exp(-4.0*mod(t,0.66))",
                    "emotional": "0.24*sin(2*PI*220.0*t)*exp(-1.5*mod(t,1.5)) + 0.18*sin(2*PI*261.63*t)*exp(-1.5*mod(t+0.5,1.5)) + 0.16*sin(2*PI*329.63*t)*exp(-1.5*mod(t+1.0,1.5))",
                    "warm_piano": "0.22*sin(2*PI*261.63*t)*exp(-1.4*mod(t,1.2)) + 0.18*sin(2*PI*329.63*t)*exp(-1.4*mod(t+0.3,1.2)) + 0.16*sin(2*PI*392.00*t)*exp(-1.3*mod(t+0.6,1.2)) + 0.12*sin(2*PI*523.25*t)*exp(-1.6*mod(t+0.9,1.2))",
                    "thriller": "0.35*sin(2*PI*55*t)*exp(-4*mod(t,0.5)) + 0.18*sin(2*PI*110*t)*exp(-6*mod(t,0.25)) + 0.12*sin(2*PI*164.81*t)",
                }
                expr = mood_exprs.get(mood, mood_exprs["thriller"])
                subprocess.run(
                    [
                        "ffmpeg", "-y",
                        "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=44100:d=24",
                        "-af", "aecho=0.8:0.88:120:0.35,lowpass=f=2400,loudnorm=I=-16.5:TP=-1.5:LRA=8",
                        "-ar", "44100", "-ac", "2", bgm_path,
                    ],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
                )
            except Exception:
                bgm_path = None

    # Cinematic Sub-Bass Impact + Crisp Metallic Whoosh Transition Hit
    if not os.path.exists(tick_path) or os.path.getsize(tick_path) < 5000:
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-f", "lavfi", "-i", "aevalsrc='0.55*sin(2*PI*(68-30*t)*t)*exp(-5.5*t)':s=44100:d=0.65",
                    "-f", "lavfi", "-i", "anoisesrc=color=pink:r=44100:d=0.65:a=0.22",
                    "-filter_complex",
                    "[1:a]bandpass=f=1100:width_type=h:w=700,afade=t=in:st=0:d=0.12,afade=t=out:st=0.15:d=0.45[wh];"
                    "[0:a][wh]amix=inputs=2:normalize=0,volume=0.85[hit]",
                    "-map", "[hit]", "-ar", "44100", "-ac", "2", tick_path,
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
            )
        except Exception:
            tick_path = None

    return bgm_path, tick_path


def _execute_render_pipeline(
    project_id: str,
    job_id: str,
    progress_callback: Any,
) -> str:
    progress_callback(10)
    data = _load_project_data(project_id)
    target_ratio = data.get("target_ratio", "9:16")
    video_style = data.get("video_style", "fintech")
    brand_name = data.get("brand_name", "TKH CAPITAL")
    scenes = data.get("scenes", [])

    if not scenes:
        raise RuntimeError(f"No scenes found for project {project_id}")

    width, height = (
        (1080, 1920)
        if target_ratio == "9:16"
        else ((1080, 1080) if target_ratio == "1:1" else (1920, 1080))
    )
    total_duration = sum(s["duration_seconds"] for s in scenes)

    with tempfile.TemporaryDirectory(prefix=f"render_{project_id}_") as temp_dir:
        progress_callback(15)
        num_scenes = len(scenes)
        scene_clip_paths: List[str] = [os.path.join(temp_dir, f"clip_{idx + 1:02d}.mp4") for idx in range(num_scenes)]

        if video_style == "fintech":
            slides_dir = os.path.join("/tmp/aivideo_storage", "slides", project_id)
            shared_bg = os.path.join(slides_dir, "shared_bg_header.png")

            # Re-render slide PNG layers if missing on disk
            missing_any = not os.path.exists(shared_bg) or any(
                not os.path.exists(os.path.join(slides_dir, f"s{sc['scene_order']:02d}_title.png"))
                for sc in scenes
            )
            if missing_any:
                logger.info(f"Regenerating Fintech slide layers on disk for {project_id}...")
                specs_list = [sc.get("slide_data") or FintechSlideSpec().model_dump() for sc in scenes]
                asyncio.run(
                    slide_renderer_service.render_project_slides(
                        project_id=project_id,
                        slides=specs_list,
                        brand_name=brand_name,
                    )
                )

            completed_count = 0

            def _render_one_fintech_clip(idx_sc: tuple[int, Dict[str, Any]]) -> str:
                idx, sc = idx_sc
                order = sc["scene_order"]
                out_clip = scene_clip_paths[idx]
                FintechCompositor.render_scene_clip(
                    bg_header_path=shared_bg,
                    title_path=os.path.join(slides_dir, f"s{order:02d}_title.png"),
                    visual_path=os.path.join(slides_dir, f"s{order:02d}_visual.png"),
                    metric_path=os.path.join(slides_dir, f"s{order:02d}_metric.png"),
                    output_path=out_clip,
                    duration=sc["duration_seconds"],
                    width=width,
                    height=height,
                    is_first=(idx == 0),
                    is_last=(idx == num_scenes - 1),
                )
                return out_clip

            # Keep max_workers=1 for live-video decoding so host Mac never lags!
            pool_workers = 1 if video_style in ("real_cinema", "affiliate_haul", "dark_authority") else 2
            with concurrent.futures.ThreadPoolExecutor(max_workers=pool_workers) as pool:
                futures = [pool.submit(_render_one_fintech_clip, (i, s)) for i, s in enumerate(scenes)]
                for fut in concurrent.futures.as_completed(futures):
                    fut.result()
                    completed_count += 1
                    progress_callback(15 + int((completed_count / num_scenes) * 40))
        elif video_style in CREATIVE_STYLE_CONFIGS:
            # 2.5D AI Animation & Cinema Compositor with single-pass role-colored Karaoke subtitles
            completed_count = 0

            def _render_one_creative_clip(idx_sc: tuple[int, Dict[str, Any]]) -> str:
                idx, sc = idx_sc
                order = sc["scene_order"]
                duration = sc["duration_seconds"]
                out_clip = scene_clip_paths[idx]
                meta = sc.get("slide_data") or {}
                spk_role = meta.get("speaker_role", "narrator")
                spk_name = meta.get("speaker_name", "Dẫn chuyện")
                cam_motion = meta.get("camera_motion", "zoom_in")
                chap_tag = meta.get("chapter_tag", f"CẢNH {order:02d}")

                image_path = os.path.join(temp_dir, f"scene_{order}.jpg")
                img_url = sc.get("image_url")
                if img_url and "assets/images/" in img_url:
                    local_fname = img_url.split("assets/images/")[-1]
                    local_src = os.path.join("/tmp/aivideo_storage", local_fname)
                    if os.path.exists(local_src):
                        image_path = local_src
                if not os.path.exists(image_path):
                    subprocess.run(
                        ["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=0x111827:s={width}x{height}:d=1", "-frames:v", "1", image_path],
                        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )

                is_dark_auth = video_style == "dark_authority"
                is_book_mode = video_style == "book_insight"
                is_stick_mode = video_style == "stick_explainer"
                hl_color = "cyan" if spk_role == "male_char" else ("rose" if spk_role == "female_char" else "yellow")
                sc_ass = os.path.join(temp_dir, f"sub_{order:02d}.ass")
                SubtitleBuilder.export_ass_file(
                    words_data=sc.get("word_timestamps") or [],
                    output_file_path=sc_ass,
                    width=width,
                    height=height,
                    highlight_color=hl_color,
                    cinema_mode=not is_dark_auth,
                    beat_type=meta.get("beat_type", "setup"),
                    dark_authority=is_dark_auth,
                )

                aff_cfg = affiliate_service.get_project_affiliate(project_id) if (is_dark_auth or is_book_mode or is_stick_mode) else {}
                auth_meta = dict(meta)
                if is_dark_auth and aff_cfg.get("cta_keyword"):
                    auth_meta["cta_keyword"] = aff_cfg["cta_keyword"]
                    auth_meta["cta_line1"] = f'comment "{aff_cfg["cta_keyword"]}"'

                Cinema25DCompositor.render_scene_clip(
                    image_path=image_path,
                    output_path=out_clip,
                    duration=duration,
                    width=width,
                    height=height,
                    camera_motion=cam_motion,
                    style_mode=video_style,
                    brand_name=brand_name,
                    chapter_tag=chap_tag,
                    speaker_name=spk_name,
                    speaker_role=spk_role,
                    ass_subtitle_path=sc_ass,
                    beat_type=meta.get("beat_type", "setup"),
                    is_first=(idx == 0),
                    is_last=(idx == num_scenes - 1),
                    authority_meta=auth_meta if (is_dark_auth or is_book_mode or is_stick_mode) else None,
                )
                return out_clip

            # Keep max_workers=1 for live-video decoding so host Mac never lags!
            pool_workers = 1 if video_style in ("real_cinema", "affiliate_haul", "dark_authority") else 2
            with concurrent.futures.ThreadPoolExecutor(max_workers=pool_workers) as pool:
                futures = [pool.submit(_render_one_creative_clip, (i, s)) for i, s in enumerate(scenes)]
                for fut in concurrent.futures.as_completed(futures):
                    fut.result()
                    completed_count += 1
                    progress_callback(15 + int((completed_count / num_scenes) * 42))
        else:
            # Legacy B-roll / Ken Burns pipeline
            for idx, sc in enumerate(scenes):
                order = sc["scene_order"]
                duration = sc["duration_seconds"]
                image_path = os.path.join(temp_dir, f"scene_{order}.png")
                broll_video_src = None
                img_url = sc.get("image_url")
                image_loaded = False

                if img_url and "assets/images/" in img_url:
                    local_fname = img_url.split("assets/images/")[-1]
                    local_src = os.path.join("/tmp/aivideo_storage", local_fname)
                    broll_candidate = os.path.splitext(local_src)[0] + ".mp4"
                    if os.path.exists(broll_candidate) and os.path.getsize(broll_candidate) > 10000:
                        broll_video_src = broll_candidate
                        image_loaded = True
                    elif os.path.exists(local_src):
                        shutil.copyfile(local_src, image_path)
                        image_loaded = True

                clip_output = scene_clip_paths[idx]
                if broll_video_src:
                    fade_out_start = max(0.1, duration - 0.25)
                    vf_broll = (
                        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                        f"crop={width}:{height},fps=30,"
                        f"eq=contrast=1.08:saturation=1.18:brightness=-0.02,vignette=PI/5,"
                        f"fade=t=in:st=0:d=0.25,fade=t=out:st={fade_out_start:.3f}:d=0.25,format=yuv420p"
                    )
                    subprocess.run([
                        "ffmpeg", "-y", "-stream_loop", "-1", "-i", broll_video_src,
                        "-t", f"{duration:.3f}", "-an", "-vf", vf_broll,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-threads", os.getenv("FFMPEG_THREADS", "1"),
                        clip_output,
                    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    if not image_loaded or not os.path.exists(image_path) or os.path.getsize(image_path) == 0:
                        subprocess.run([
                            "ffmpeg", "-y", "-f", "lavfi",
                            "-i", f"color=c=0x111827:s={width}x{height}:d=1",
                            "-frames:v", "1", image_path
                        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    KenBurnsEngine.render_scene(
                        image_path=image_path,
                        output_path=clip_output,
                        scene_order=order,
                        duration=duration,
                        width=width,
                        height=height,
                    )
                progress_callback(15 + int(((idx + 1) / num_scenes) * 35))

        # Concatenate all scene clips seamlessly
        renderer = VideoRenderer(output_width=width, output_height=height)
        raw_concat_video = os.path.join(temp_dir, "raw_concatenated.mp4")
        renderer.concatenate_clips(scene_clip_paths, raw_concat_video, timeout=180)
        progress_callback(62)

        # Subtitles: Burned single-pass in creative modes, disabled in Fintech mode, full-pass only for legacy broll
        ass_sub_path: Optional[str] = None
        if video_style not in ("fintech", *CREATIVE_STYLE_CONFIGS.keys()):
            all_words: List[Dict[str, Any]] = []
            time_offset = 0.0
            for sc in scenes:
                sc_words = sc.get("word_timestamps", [])
                if sc_words and time_offset > 0 and float(sc_words[0].get("start", 0.0)) < time_offset:
                    for w in sc_words:
                        all_words.append({
                            "word": w["word"],
                            "start": round(float(w["start"]) + time_offset, 3),
                            "end": round(float(w["end"]) + time_offset, 3),
                        })
                else:
                    all_words.extend(sc_words)
                time_offset += sc["duration_seconds"]

            ass_sub_path = os.path.join(temp_dir, "subtitles.ass")
            SubtitleBuilder.export_ass_file(
                words_data=all_words,
                output_file_path=ass_sub_path,
                width=width,
                height=height,
                highlight_color="yellow",
            )

        # Assemble Voiceover + Dynamic Cold->Warm BGM + Context Ambient + Twist Riser/Hit SFX
        voice_audio_path = os.path.join(temp_dir, "voiceover.wav")
        scene_audio_files: List[str] = []
        sfx_items: List[Dict[str, Any]] = []
        first_meta = (scenes[0].get("slide_data") or {}) if scenes else {}
        is_story_cinema = video_style in CREATIVE_STYLE_CONFIGS
        bgm_mood = "thriller" if video_style == "fintech" else ("emotional" if video_style in ("real_cinema", "ghibli_2d") else first_meta.get("bgm_mood", "fantasy"))
        bgm_path, tick_path = _ensure_fintech_bgm_and_tick(project_id, mood=bgm_mood)

        sound_assets = (
            _ensure_sound_design_assets(
                project_id,
                story_text=" ".join(s.get("narrative_text", "") for s in scenes[:3]),
            )
            if is_story_cinema
            else {"riser_hit": None, "ambient": None, "warm_bgm": None}
        )

        running_ts = 0.0
        twist_ts: Optional[float] = None
        prev_chapter = None
        if video_style == "fintech" and tick_path:
            sfx_items.append({"file_path": tick_path, "timestamp": 0.05, "volume": 0.58})
        for idx, sc in enumerate(scenes):
            aud_url = sc.get("audio_url")
            local_aud = None
            if aud_url and "assets/audio/" in aud_url:
                aud_fname = aud_url.split("assets/audio/")[-1]
                candidate = os.path.join("/tmp/aivideo_storage", aud_fname)
                if os.path.exists(candidate) and os.path.getsize(candidate) > 200:
                    local_aud = candidate

            seg_wav = os.path.join(temp_dir, f"aud_{idx:02d}.wav")
            if local_aud:
                subprocess.run([
                    "ffmpeg", "-y", "-i", local_aud,
                    "-af", f"apad=whole_dur={sc['duration_seconds']:.3f}",
                    "-t", f"{sc['duration_seconds']:.3f}",
                    "-ar", "44100", "-ac", "2", seg_wav
                ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                subprocess.run([
                    "ffmpeg", "-y", "-f", "lavfi",
                    "-i", f"anullsrc=r=44100:cl=stereo:d={sc['duration_seconds']:.3f}",
                    seg_wav
                ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            scene_audio_files.append(seg_wav)

            sc_meta = sc.get("slide_data") or {}
            sc_beat = sc_meta.get("beat_type", "")
            if is_story_cinema and sc_beat == "twist" and twist_ts is None:
                twist_ts = running_ts
                if sound_assets.get("riser_hit"):
                    # Trigger 1.25s riser right before the Twist so the subtle impact lands on the exact twist cut!
                    sfx_items.append(
                        {"file_path": sound_assets["riser_hit"], "timestamp": max(0.0, twist_ts - 1.22), "volume": 0.48}
                    )

            chapter_now = sc_meta.get("chapter_tag")
            if video_style == "fintech" and tick_path and idx > 0:
                if chapter_now != prev_chapter:
                    sfx_items.append({"file_path": tick_path, "timestamp": running_ts, "volume": 0.58})
                elif idx % 2 == 0:
                    sfx_items.append({"file_path": tick_path, "timestamp": running_ts, "volume": 0.28})
            prev_chapter = chapter_now
            running_ts += sc["duration_seconds"]

        aud_list_txt = os.path.join(temp_dir, "audio_concat.txt")
        with open(aud_list_txt, "w", encoding="utf-8") as f:
            for af in scene_audio_files:
                f.write(f"file '{os.path.abspath(af)}'\n")

        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", aud_list_txt,
            "-c:a", "pcm_s16le", voice_audio_path
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        mixed_audio_path = os.path.join(temp_dir, "mixed_audio.aac")
        AudioMixer.mix_audio(
            voiceover_path=voice_audio_path,
            output_path=mixed_audio_path,
            bgm_path=bgm_path if bgm_path and os.path.exists(bgm_path) else None,
            bgm_warm_path=sound_assets.get("warm_bgm") if is_story_cinema else None,
            twist_timestamp=twist_ts,
            ambient_path=sound_assets.get("ambient") if is_story_cinema else None,
            ambient_duration=(twist_ts + 0.5) if (twist_ts and twist_ts > 2.0) else (total_duration * 0.55),
            ambient_volume=0.14,
            sfx_items=sfx_items[:16],
            total_duration=total_duration,
            bgm_volume=0.58 if video_style == "fintech" else 0.24,
            target_lufs=-17.0,
            timeout=120,
        )
        progress_callback(78)

        # Final Mux (instant stream copy in Fintech mode!)
        final_mp4_path = os.path.join(temp_dir, f"{project_id}_final.mp4")
        renderer.assemble_final_video(
            raw_video_path=raw_concat_video,
            audio_path=mixed_audio_path,
            subtitle_path=ass_sub_path,
            final_output_path=final_mp4_path,
            total_duration=total_duration,
            progress_callback=lambda p: progress_callback(78 + int(p * 0.16)),
        )
        progress_callback(95)

        if settings.R2_ACCESS_KEY_ID and settings.R2_SECRET_ACCESS_KEY:
            destination_key = f"videos/{project_id}/final.mp4"
            video_url = asyncio.run(
                storage_service.upload_file(
                    local_path=final_mp4_path,
                    destination_key=destination_key,
                    content_type="video/mp4",
                )
            )
        else:
            os.makedirs("/tmp/aivideo_storage", exist_ok=True)
            final_filename = f"{project_id}_final.mp4"
            local_dest = os.path.join("/tmp/aivideo_storage", final_filename)
            shutil.copyfile(final_mp4_path, local_dest)
            video_url = settings.asset_url(f"/api/v1/assets/videos/{final_filename}")

        # Always generate the Omnichannel Copy + Affiliate 'Xin In4' Monetization Bundle on disk!
        local_mp4_for_pub = os.path.join("/tmp/aivideo_storage", f"{project_id}_final.mp4")
        if not os.path.exists(local_mp4_for_pub) and os.path.exists(final_mp4_path):
            shutil.copyfile(final_mp4_path, local_mp4_for_pub)

        try:
            from app.services.telegram_approval_service import telegram_approval_service

            hook_txt = scenes[0].get("narrative_text", "") if scenes else ""
            twist_sc = next((s for s in scenes if (s.get("slide_data") or {}).get("beat_type") == "twist"), None)
            twist_txt = twist_sc.get("narrative_text", "") if twist_sc else (scenes[-2].get("narrative_text", "") if len(scenes) >= 2 else "")
            golden_txt = scenes[-1].get("narrative_text", "") if scenes else ""

            distinct_platform_meta = asyncio.run(
                affiliate_service.generate_distinct_platform_metadata(
                    project_id=project_id,
                    title=data.get("title", brand_name),
                    hook_text=hook_txt,
                    twist_text=twist_txt,
                    golden_quote=golden_txt,
                    hashtags=data.get("hashtags") or [],
                    video_style=video_style,
                )
            )

            omnichannel_service.export_monetization_bundle(
                project_id=project_id,
                title=data.get("title", brand_name),
                description=data.get("description", ""),
                hashtags=data.get("hashtags") or [],
                video_style=video_style,
                video_path=local_mp4_for_pub,
            )

            target_plats = ["tiktok", "youtube", "instagram"]
            ap_file = f"/tmp/aivideo_storage/autopub_{project_id}.json"
            if os.path.exists(ap_file):
                import json as _json

                with open(ap_file, "r", encoding="utf-8") as f:
                    ap_cfg = _json.load(f)
                if ap_cfg.get("platforms"):
                    target_plats = ap_cfg["platforms"]

            # Always submit 10-second preview card to Telegram Approval Gate (PENDING_APPROVAL)
            asyncio.run(
                telegram_approval_service.submit_for_approval(
                    project_id=project_id,
                    title=data.get("title", brand_name),
                    video_style=video_style,
                    video_path=local_mp4_for_pub,
                    video_url=video_url,
                    scenes=scenes,
                    platforms=target_plats,
                    platform_metadata=distinct_platform_meta,
                )
            )

            # HARD GUARD: NEVER auto-publish unless APPROVED or AUTO_PUBLISH_WITHOUT_APPROVAL=True
            if target_plats and telegram_approval_service.can_publish(project_id):
                asyncio.run(
                    omnichannel_service.publish_omnichannel(
                        project_id=project_id,
                        video_path=local_mp4_for_pub,
                        title=data.get("title", brand_name),
                        description=data.get("description", ""),
                        hashtags=data.get("hashtags") or [],
                        video_style=video_style,
                        platforms=target_plats,
                    )
                )
        except Exception as pub_exc:
            logger.warning(f"Post-render approval/monetization step warning: {pub_exc}")

        progress_callback(100)
        return video_url


@celery_app.task(bind=True, name="app.workers.tasks.generate_project_assets")
def generate_project_assets(self, project_id: str):
    logger.info(f"Starting asset generation for project: {project_id}")
    self.update_state(state="PROGRESS", meta={"progress": 20, "stage": "LLM & Market Research"})
    try:
        _execute_asset_generation(
            project_id,
            progress_cb=lambda pct: self.update_state(state="PROGRESS", meta={"progress": pct, "stage": "Auto-Rendering"}),
        )
        self.update_state(state="PROGRESS", meta={"progress": 100, "stage": "Done"})
        return {"project_id": project_id, "status": "COMPLETED"}
    except Exception as exc:
        logger.error(f"Asset generation task failed: {exc}", exc_info=True)
        with SyncSessionLocal() as session:
            proj_uuid = uuid.UUID(project_id) if isinstance(project_id, str) else project_id
            session.execute(update(Project).where(Project.id == proj_uuid).values(status=ProjectStatus.FAILED))
            session.commit()
        raise


@celery_app.task(bind=True, name="app.workers.tasks.render_final_video")
def render_final_video(self, project_id: str, render_job_id: str):
    logger.info(f"Starting Render Task | Project: {project_id} | Job: {render_job_id}")

    def on_progress(pct: int):
        self.update_state(state="PROGRESS", meta={"progress": pct, "stage": "Rendering"})
        _update_job_progress(render_job_id, pct)

    try:
        on_progress(5)
        video_url = _execute_render_pipeline(
            project_id=project_id,
            job_id=render_job_id,
            progress_callback=on_progress,
        )
        _update_project_and_job_success(project_id, render_job_id, video_url)
        logger.info(f"Render completed successfully for {project_id}. URL: {video_url}")
        return {
            "project_id": project_id,
            "render_job_id": render_job_id,
            "video_url": video_url,
            "status": "COMPLETED",
        }
    except Exception as exc:
        err_msg = str(exc)
        logger.error(f"Render Task failed for project {project_id}: {err_msg}", exc_info=True)
        _update_project_and_job_failed(project_id, render_job_id, err_msg)
        raise


@celery_app.task(bind=True, name="app.workers.tasks.render_hosovimo_episode_task")
def render_hosovimo_episode_task(self, ep_id: str, fps: int = 60):
    from app.api.v1.endpoints.hosovimo import _load_episode, _save_episode
    from app.services.hosovimo_engine import render_hosovimo_episode

    logger.info(f"[HSVM] Starting render task | ep={ep_id} fps={fps}")
    ep = _load_episode(ep_id)

    def on_progress(pct: int, msg: str):
        ep["status"] = "RENDERING"
        ep["progress"] = pct
        ep["step_message"] = msg
        _save_episode(ep)
        self.update_state(state="PROGRESS", meta={"progress": pct, "step": msg})

    try:
        video_url, thumb_url = render_hosovimo_episode(ep, fps=fps, on_progress=on_progress)
        ep["status"] = "COMPLETED"
        ep["progress"] = 100
        secs = ep.get("render_seconds")
        out_fps = ep.get("fps") or fps
        prov = (ep.get("tts_provider") or "").split(":")[0]
        ep["step_message"] = f"Đã xuất xong MP4 {out_fps} FPS ({secs}s · {prov})!" if secs else f"Đã xuất xong MP4 {out_fps} FPS + ảnh bìa!"
        ep["video_url"] = video_url
        ep["thumb_url"] = thumb_url
        ep["error"] = None
        _save_episode(ep)
        return {"id": ep_id, "status": "COMPLETED", "video_url": video_url, "thumb_url": thumb_url, "tts_provider": ep.get("tts_provider"), "render_seconds": secs, "fps": out_fps}
    except Exception as exc:
        logger.error(f"[HSVM] Render failed for {ep_id}: {exc}", exc_info=True)
        ep["status"] = "FAILED"
        ep["error"] = str(exc)
        ep["step_message"] = f"Lỗi khi dựng video: {exc}"
        _save_episode(ep)
        raise
