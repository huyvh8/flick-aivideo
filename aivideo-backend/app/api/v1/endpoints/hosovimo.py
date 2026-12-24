"""
AI Video Studio REST Endpoints
Clean persistent JSON store on shared PVC (/tmp/aivideo_storage/hosovimo_episodes) + Celery async render.
Supports:
- Reference video URL analyzer (TikTok / YouTube / Reels / web)
- Locked Northern Vietnamese Male & Female voices + instant MP3 preview
- 3 broadcast themes + TikTok frame / minimal clean mode
"""

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.core.celery_app import celery_app
from app.core.config import settings
from app.services.hosovimo_engine import (
    ASSETS_DIR,
    EDIT_STYLE_CATALOG,
    FRAME_STYLE_CATALOG,
    LOCATION_PRESETS,
    PROP_CATALOG,
    STARTER_PROMPTS,
    STORAGE_ROOT,
    TEMPLATE_CATALOG,
    THEME_CATALOG,
    analyze_reference_url,
    generate_hosovimo_script,
    generate_style_ideas,
    get_voice_catalog,
    is_duplicate_idea,
    refine_style_profile,
    render_cover_thumbnail,
)

router = APIRouter()
EPISODES_DIR = STORAGE_ROOT / "hosovimo_episodes"
STYLES_FILE = STORAGE_ROOT / "hosovimo_styles.json"
_STYLE_LOCK = threading.Lock()


def _load_styles() -> List[Dict[str, Any]]:
    if not STYLES_FILE.exists():
        return []
    try:
        raw = json.loads(STYLES_FILE.read_text(encoding="utf-8"))
        styles = raw if isinstance(raw, list) else raw.get("styles", [])
        if not isinstance(styles, list):
            return []
        for s in styles:
            if not isinstance(s.get("idea_bank"), list):
                s["idea_bank"] = []
        return sorted(styles, key=lambda s: (bool(s.get("is_default")), int(s.get("updated_at") or 0)), reverse=True)
    except Exception:
        return []


def _save_styles(styles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    STYLES_FILE.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(styles, key=lambda s: (bool(s.get("is_default")), int(s.get("updated_at") or 0)), reverse=True)
    tmp = STYLES_FILE.with_name(f"{STYLES_FILE.stem}.{uuid.uuid4().hex[:6]}.tmp")
    tmp.write_text(json.dumps({"styles": ordered}, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STYLES_FILE)
    return ordered


def _find_style(style_id: str) -> Optional[Dict[str, Any]]:
    for st in _load_styles():
        if st.get("id") == style_id:
            return st
    return None


def _build_style_from_analysis(analysis: Dict[str, Any], name: Optional[str] = None, make_default: bool = True) -> Dict[str, Any]:
    dna = analysis.get("style_dna") or {}
    now = int(time.time())
    author = (analysis.get("author") or "").strip()
    title = (analysis.get("title") or "").strip()
    platform = (analysis.get("platform") or "web").strip()
    auto_name = (name or "").strip() or (author.lstrip("@") if author else "") or (title[:38] if title else f"Phong cách {platform.upper()}")
    voice_k = dna.get("recommended_voice") if dna.get("recommended_voice") in ("north_male", "north_female") else "north_male"
    theme_k = dna.get("recommended_theme") if dna.get("recommended_theme") in THEME_CATALOG else "amber_night"
    return {
        "id": f"st_{uuid.uuid4().hex[:8]}",
        "name": auto_name[:60],
        "is_default": make_default,
        "source_url": (analysis.get("url") or "").strip(),
        "platform": platform,
        "author": author,
        "title": title,
        "summary": (dna.get("summary") or "").strip(),
        "hook_style": (dna.get("hook_style") or "").strip(),
        "pacing": (dna.get("pacing") or "").strip(),
        "tone": (dna.get("tone") or "").strip(),
        "custom_instructions": "",
        "voice_key": voice_k,
        "theme_id": theme_k,
        "frame_style": "tiktok_frame",
        "default_fps": 60,
        "brand_name": "",
        "location_preset": "hanoi_center",
        "suggested_broll_query": "",
        "idea_bank": [],
        "created_at": now,
        "updated_at": now,
    }


def _upsert_style_from_analysis(analysis: Dict[str, Any], name: Optional[str] = None, make_default: bool = True) -> Dict[str, Any]:
    styles = _load_styles()
    src_url = (analysis.get("url") or "").strip()
    existing = next((s for s in styles if src_url and (s.get("source_url") or "").strip() == src_url), None)
    fresh = _build_style_from_analysis(analysis, name=name, make_default=make_default)
    if existing:
        # Preserve user's customized name, custom_instructions & visual overrides when refreshing an existing pinned URL
        fresh["id"] = existing["id"]
        fresh["created_at"] = existing.get("created_at", fresh["created_at"])
        if existing.get("name"):
            fresh["name"] = existing["name"]
        if existing.get("custom_instructions"):
            fresh["custom_instructions"] = existing["custom_instructions"]
        for keep_k in ("brand_name", "frame_style", "location_preset", "default_fps"):
            if existing.get(keep_k):
                fresh[keep_k] = existing[keep_k]
        if isinstance(existing.get("idea_bank"), list):
            fresh["idea_bank"] = existing["idea_bank"]
        styles = [s for s in styles if s.get("id") != existing["id"]]
    if make_default:
        for s in styles:
            s["is_default"] = False
        fresh["is_default"] = True
    elif not any(s.get("is_default") for s in styles):
        fresh["is_default"] = True
    styles.insert(0, fresh)
    _save_styles(styles[:30])
    return fresh


def _ep_path(ep_id: str) -> Path:
    safe = "".join(c for c in ep_id if c.isalnum() or c in ("-", "_"))
    if not safe:
        raise HTTPException(status_code=400, detail="Invalid episode id")
    return EPISODES_DIR / f"{safe}.json"


def _save_episode(ep: Dict[str, Any]) -> Dict[str, Any]:
    EPISODES_DIR.mkdir(parents=True, exist_ok=True)
    ep["updated_at"] = int(time.time())
    p = _ep_path(ep["id"])
    tmp = p.with_name(f"{p.stem}.{uuid.uuid4().hex[:6]}.tmp")
    tmp.write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)
    return ep


STALE_RENDER_SEC = 480  # Auto-recover if worker was killed/restarted mid-render


def _normalize_stale_render(ep: Dict[str, Any]) -> Dict[str, Any]:
    if ep.get("status") == "RENDERING":
        age = int(time.time()) - int(ep.get("updated_at") or 0)
        if age > STALE_RENDER_SEC:
            ep["status"] = "FAILED"
            ep["error"] = "Tiến trình dựng trước bị gián đoạn — hãy bấm Xuất lại Video MP4."
            ep["step_message"] = "Bị gián đoạn, sẵn sàng xuất lại."
            _save_episode(ep)
    return ep


def _load_episode(ep_id: str) -> Dict[str, Any]:
    p = _ep_path(ep_id)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án này.")
    ep = json.loads(p.read_text(encoding="utf-8"))
    return _normalize_stale_render(ep)


class AnalyzeReferenceRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=1200)
    auto_save: bool = Field(default=True)
    name: Optional[str] = Field(default=None, max_length=60)


class StyleProfilePayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    is_default: bool = Field(default=True)
    source_url: str = Field(default="", max_length=1200)
    platform: str = Field(default="custom", max_length=30)
    author: str = Field(default="", max_length=80)
    title: str = Field(default="", max_length=200)
    summary: str = Field(default="", max_length=600)
    hook_style: str = Field(default="", max_length=300)
    pacing: str = Field(default="", max_length=300)
    tone: str = Field(default="", max_length=300)
    custom_instructions: str = Field(default="", max_length=1500)
    voice_key: str = Field(default="north_male")
    theme_id: str = Field(default="amber_night")
    frame_style: str = Field(default="tiktok_frame")
    default_fps: int = Field(default=60, ge=24, le=120)
    brand_name: str = Field(default="", max_length=40)
    location_preset: str = Field(default="hanoi_center")
    suggested_broll_query: str = Field(default="", max_length=120)


class StyleUpdatePayload(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    is_default: Optional[bool] = Field(default=None)
    source_url: Optional[str] = Field(default=None, max_length=1200)
    summary: Optional[str] = Field(default=None, max_length=600)
    hook_style: Optional[str] = Field(default=None, max_length=300)
    pacing: Optional[str] = Field(default=None, max_length=300)
    tone: Optional[str] = Field(default=None, max_length=300)
    custom_instructions: Optional[str] = Field(default=None, max_length=1500)
    voice_key: Optional[str] = Field(default=None)
    theme_id: Optional[str] = Field(default=None)
    frame_style: Optional[str] = Field(default=None)
    default_fps: Optional[int] = Field(default=None, ge=24, le=120)
    brand_name: Optional[str] = Field(default=None, max_length=40)
    location_preset: Optional[str] = Field(default=None)
    suggested_broll_query: Optional[str] = Field(default=None, max_length=120)


class StyleRefineRequest(BaseModel):
    feedback: str = Field(..., min_length=3, max_length=1200)


class StyleIdeasGenerateRequest(BaseModel):
    count: int = Field(default=5, ge=3, le=8)
    focus_area: str = Field(default="", max_length=240)


class StyleIdeaStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(fresh|used|dismissed)$")
    episode_id: Optional[str] = Field(default=None, max_length=40)


class GenerateScriptRequest(BaseModel):
    topic: str = Field(..., min_length=10, max_length=3500)
    style_profile_id: Optional[str] = Field(default=None, max_length=40)
    source_idea_id: Optional[str] = Field(default=None, max_length=40)
    reference_url: str = Field(default="", max_length=1200)
    reference_style: Optional[Dict[str, Any]] = Field(default=None)
    voice_key: Optional[str] = Field(default=None)
    theme_id: Optional[str] = Field(default=None)
    frame_style: Optional[str] = Field(default=None)
    fps: Optional[int] = Field(default=None, ge=24, le=120)
    brand_name: str = Field(default="", max_length=40)
    episode_code: str = Field(default="", max_length=20)
    location_preset: Optional[str] = Field(default=None)
    broll_query: Optional[str] = Field(default=None, max_length=120)
    edit_style: Optional[str] = Field(default="auto", max_length=40)


class RenderRequest(BaseModel):
    fps: int = Field(default=60, ge=24, le=120)
    force: bool = Field(default=False)


@router.get("/meta")
def get_studio_meta():
    voices = []
    for k, v in get_voice_catalog().items():
        voices.append({
            "id": k,
            "label": v["label"],
            "desc": v.get("desc", ""),
            "preview_url": settings.asset_url(f"/api/v1/hosovimo/voice-preview/{k}"),
        })
    themes = [
        {"id": k, "label": v["label"], "hex": v["hex"]}
        for k, v in THEME_CATALOG.items()
    ]
    return {
        "voices": voices,
        "themes": themes,
        "frame_styles": FRAME_STYLE_CATALOG,
        "edit_styles": EDIT_STYLE_CATALOG,
        "locations": [{"id": k, **v} for k, v in LOCATION_PRESETS.items()],
        "props": PROP_CATALOG,
        "templates": TEMPLATE_CATALOG,
        "starters": STARTER_PROMPTS,
    }


@router.get("/voice-preview/{voice_key}")
def get_voice_preview(voice_key: str):
    v = get_voice_catalog().get(voice_key)
    if not v:
        raise HTTPException(status_code=404, detail="Không tìm thấy giọng đọc.")
    fp = ASSETS_DIR / "audio" / v.get("preview_file", "")
    if not fp.exists():
        raise HTTPException(status_code=404, detail="Chưa có file nghe thử.")
    return FileResponse(str(fp), media_type="audio/mpeg", filename=fp.name)


@router.post("/analyze-reference")
def analyze_reference(req: AnalyzeReferenceRequest):
    try:
        res = analyze_reference_url(req.url)
        if req.auto_save:
            with _STYLE_LOCK:
                res["saved_style"] = _upsert_style_from_analysis(res, name=req.name, make_default=True)
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/styles")
def list_styles():
    with _STYLE_LOCK:
        return {"styles": _load_styles()}


@router.post("/styles")
def create_style(req: StyleProfilePayload):
    with _STYLE_LOCK:
        styles = _load_styles()
        now = int(time.time())
        voice_k = req.voice_key if req.voice_key in ("north_male", "north_female") else "north_male"
        theme_k = req.theme_id if req.theme_id in THEME_CATALOG else "amber_night"
        frame_k = req.frame_style if req.frame_style in ("tiktok_frame", "minimal_clean") else "tiktok_frame"
        loc_k = req.location_preset if req.location_preset in LOCATION_PRESETS else "hanoi_center"
        item = {
            "id": f"st_{uuid.uuid4().hex[:8]}",
            "name": req.name.strip(),
            "is_default": bool(req.is_default),
            "source_url": req.source_url.strip(),
            "platform": req.platform.strip() or "custom",
            "author": req.author.strip(),
            "title": req.title.strip(),
            "summary": req.summary.strip(),
            "hook_style": req.hook_style.strip(),
            "pacing": req.pacing.strip(),
            "tone": req.tone.strip(),
            "custom_instructions": req.custom_instructions.strip(),
            "voice_key": voice_k,
            "theme_id": theme_k,
            "frame_style": frame_k,
            "default_fps": int(req.default_fps or 60),
            "brand_name": req.brand_name.strip(),
            "location_preset": loc_k,
            "suggested_broll_query": "",
            "idea_bank": [],
            "created_at": now,
            "updated_at": now,
        }
        if item["is_default"] or not any(s.get("is_default") for s in styles):
            for s in styles:
                s["is_default"] = False
            item["is_default"] = True
        styles.insert(0, item)
        _save_styles(styles[:30])
        return item


@router.put("/styles/{style_id}")
def update_style(style_id: str, req: StyleUpdatePayload):
    with _STYLE_LOCK:
        styles = _load_styles()
        target = next((s for s in styles if s.get("id") == style_id), None)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy phong cách đã lưu.")
        patch = req.model_dump(exclude_none=True)
        if "voice_key" in patch and patch["voice_key"] not in ("north_male", "north_female"):
            patch.pop("voice_key")
        if "theme_id" in patch and patch["theme_id"] not in THEME_CATALOG:
            patch.pop("theme_id")
        if "frame_style" in patch and patch["frame_style"] not in ("tiktok_frame", "minimal_clean"):
            patch.pop("frame_style")
        if "location_preset" in patch and patch["location_preset"] not in LOCATION_PRESETS:
            patch.pop("location_preset")
        if patch.get("is_default") is True:
            for s in styles:
                s["is_default"] = False
        for k, v in patch.items():
            target[k] = v.strip() if isinstance(v, str) else v
        target["updated_at"] = int(time.time())
        _save_styles(styles)
        return target


@router.post("/styles/{style_id}/refine")
def refine_style(style_id: str, req: StyleRefineRequest):
    with _STYLE_LOCK:
        cur = next((s for s in _load_styles() if s.get("id") == style_id), None)
    if cur is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy phong cách đã lưu.")
    refined = refine_style_profile(cur, req.feedback)
    with _STYLE_LOCK:
        styles = _load_styles()
        idx = next((i for i, s in enumerate(styles) if s.get("id") == style_id), None)
        if idx is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy phong cách đã lưu.")
        # Preserve any idea_bank updates that happened while Gemini was running
        refined["idea_bank"] = styles[idx].get("idea_bank", [])
        refined["updated_at"] = int(time.time())
        styles[idx] = refined
        _save_styles(styles)
        return refined


def _collect_existing_topic_texts(style: Dict[str, Any]) -> List[str]:
    """Collect ALL existing episodes (workspace-wide) + ALL ideas in this style so nothing ever repeats."""
    seen_texts: List[str] = []
    if EPISODES_DIR.exists():
        for p in EPISODES_DIR.glob("*.json"):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                t = str(d.get("title") or "").strip()
                tp = str(d.get("topic") or "").strip()[:180]
                if t:
                    seen_texts.append(f"{t} {tp}".strip())
            except Exception:
                continue
    for idea in style.get("idea_bank") or []:
        if isinstance(idea, dict):
            it = str(idea.get("title") or "").strip()
            ih = str(idea.get("viral_hook") or "").strip()
            if it:
                seen_texts.append(f"{it} {ih}".strip())
    return seen_texts


def _mark_matching_ideas_used(style_id: str, ep_id: str, ep_title: str, ep_topic: str, source_idea_id: Optional[str] = None) -> None:
    """Automatically mark the chosen or semantically overlapping fresh idea as 'used' so it never reappears."""
    with _STYLE_LOCK:
        styles = _load_styles()
        target = next((s for s in styles if s.get("id") == style_id), None)
        if not target:
            return
        bank = target.get("idea_bank") or []
        changed = False
        now = int(time.time())
        ep_sig = [f"{ep_title} {ep_topic[:200]}"]
        for idea in bank:
            if not isinstance(idea, dict) or idea.get("status") != "fresh":
                continue
            is_exact = bool(source_idea_id and idea.get("id") == source_idea_id)
            is_overlap = is_duplicate_idea(str(idea.get("title") or ""), str(idea.get("viral_hook") or ""), ep_sig)
            if is_exact or is_overlap:
                idea["status"] = "used"
                idea["episode_id"] = ep_id
                idea["used_at"] = now
                changed = True
        if changed:
            target["updated_at"] = now
            _save_styles(styles)


@router.post("/styles/{style_id}/ideas/generate")
def generate_ideas_for_style(style_id: str, req: StyleIdeasGenerateRequest = StyleIdeasGenerateRequest()):
    with _STYLE_LOCK:
        style = next((s for s in _load_styles() if s.get("id") == style_id), None)
    if style is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy phong cách đã lưu.")
    existing_texts = _collect_existing_topic_texts(style)
    try:
        new_ideas, grounded = generate_style_ideas(
            style_profile=style,
            existing_texts=existing_texts,
            count=req.count,
            focus_area=req.focus_area,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    with _STYLE_LOCK:
        styles = _load_styles()
        idx = next((i for i, s in enumerate(styles) if s.get("id") == style_id), None)
        if idx is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy phong cách đã lưu.")
        cur_style = styles[idx]
        bank = list(cur_style.get("idea_bank") or [])
        merged = new_ideas + bank
        fresh_items = [x for x in merged if x.get("status") == "fresh"][:30]
        history_items = [x for x in merged if x.get("status") != "fresh"][:60]
        cur_style["idea_bank"] = fresh_items + history_items
        cur_style["updated_at"] = int(time.time())
        styles[idx] = cur_style
        _save_styles(styles)
        return {"style": cur_style, "added": new_ideas, "grounded": grounded}


@router.post("/styles/{style_id}/ideas/{idea_id}/status")
def update_style_idea_status(style_id: str, idea_id: str, req: StyleIdeaStatusRequest):
    with _STYLE_LOCK:
        styles = _load_styles()
        target = next((s for s in styles if s.get("id") == style_id), None)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy phong cách đã lưu.")
        idea = next((x for x in (target.get("idea_bank") or []) if isinstance(x, dict) and x.get("id") == idea_id), None)
        if not idea:
            raise HTTPException(status_code=404, detail="Không tìm thấy ý tưởng này.")
        idea["status"] = req.status
        if req.episode_id is not None:
            idea["episode_id"] = req.episode_id
        if req.status == "used":
            idea["used_at"] = int(time.time())
        target["updated_at"] = int(time.time())
        _save_styles(styles)
        return {"style": target, "idea": idea}


@router.delete("/styles/{style_id}")
def delete_style(style_id: str):
    with _STYLE_LOCK:
        styles = _load_styles()
        remaining = [s for s in styles if s.get("id") != style_id]
        if len(remaining) == len(styles):
            raise HTTPException(status_code=404, detail="Không tìm thấy phong cách đã lưu.")
        if remaining and not any(s.get("is_default") for s in remaining):
            remaining[0]["is_default"] = True
        _save_styles(remaining)
        return {"deleted": style_id, "styles": _load_styles()}


@router.get("/episodes")
def list_episodes():
    EPISODES_DIR.mkdir(parents=True, exist_ok=True)
    items: List[Dict[str, Any]] = []
    for p in EPISODES_DIR.glob("*.json"):
        try:
            d = _normalize_stale_render(json.loads(p.read_text(encoding="utf-8")))
            ref_st = d.get("reference_style") if isinstance(d.get("reference_style"), dict) else {}
            st_name = (d.get("style_profile_name") or "").strip() or (ref_st.get("name") or ref_st.get("author") or "").strip()
            items.append({
                "id": d.get("id"),
                "title": d.get("title"),
                "brand_name": d.get("brand_name", ""),
                "voice_key": d.get("voice_key", "north_male"),
                "frame_style": d.get("frame_style", "tiktok_frame"),
                "edit_style": d.get("edit_style", "cinematic_broll"),
                "fps": int(d.get("fps") or 60),
                "style_profile_id": d.get("style_profile_id", ""),
                "style_profile_name": st_name,
                "status": d.get("status", "DRAFT"),
                "progress": d.get("progress", 0),
                "step_message": d.get("step_message", ""),
                "video_url": d.get("video_url"),
                "thumb_url": d.get("thumb_url"),
                "updated_at": d.get("updated_at", 0),
            })
        except Exception:
            continue
    items.sort(key=lambda x: x.get("updated_at", 0), reverse=True)
    return {"episodes": items[:30]}


@router.post("/generate-script")
def create_script(req: GenerateScriptRequest):
    style_prof = _find_style(req.style_profile_id) if req.style_profile_id else None
    resolved_voice = req.voice_key or (style_prof.get("voice_key") if style_prof else None) or "north_male"
    resolved_theme = req.theme_id or (style_prof.get("theme_id") if style_prof else None) or "amber_night"
    resolved_frame = req.frame_style or (style_prof.get("frame_style") if style_prof else None) or "tiktok_frame"
    resolved_fps = req.fps or (style_prof.get("default_fps") if style_prof else None) or 60
    resolved_brand = req.brand_name.strip() or (style_prof.get("brand_name", "") if style_prof else "")
    resolved_loc = req.location_preset or (style_prof.get("location_preset") if style_prof else None) or "hanoi_center"
    try:
        data = generate_hosovimo_script(
            topic=req.topic.strip(),
            brand_name=resolved_brand,
            episode_code="",
            location_preset=resolved_loc,
            reference_url=req.reference_url.strip(),
            reference_style=req.reference_style,
            voice_key=resolved_voice,
            theme_id=resolved_theme,
            frame_style=resolved_frame,
            style_profile=style_prof,
            edit_style=(req.edit_style or "auto"),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    data["fps"] = int(resolved_fps)
    ep_id = uuid.uuid4().hex[:10]
    ep = {
        "id": ep_id,
        "status": "DRAFT",
        "progress": 0,
        "step_message": "Kịch bản 9 cảnh đã sẵn sàng — duyệt nhanh rồi bấm Xuất Video MP4.",
        "video_url": None,
        "thumb_url": None,
        "error": None,
        "created_at": int(time.time()),
        **data,
    }
    try:
        thumb_path = STORAGE_ROOT / f"hsvm_{ep_id}_thumb.jpg"
        render_cover_thumbnail(ep, thumb_path)
        ep["thumb_url"] = settings.asset_url(f"/api/v1/assets/images/{thumb_path.name}?v={int(time.time())}")
    except Exception:
        pass
    saved_ep = _save_episode(ep)
    if style_prof:
        try:
            _mark_matching_ideas_used(
                style_id=style_prof["id"],
                ep_id=ep_id,
                ep_title=str(saved_ep.get("title") or ""),
                ep_topic=req.topic.strip(),
                source_idea_id=req.source_idea_id,
            )
        except Exception:
            pass
    return saved_ep


@router.get("/episodes/{ep_id}")
def get_episode(ep_id: str):
    return _load_episode(ep_id)


@router.put("/episodes/{ep_id}")
def update_episode(ep_id: str, payload: Dict[str, Any]):
    ep = _load_episode(ep_id)
    allowed = (
        "title", "brand_name", "episode_code", "location_preset",
        "custom_lat", "custom_lon", "broll_query", "tiktok_caption",
        "pinned_comment", "cover", "scenes", "voice_key", "theme_id",
        "frame_style", "edit_style", "fps", "palette", "reference_url", "reference_style", "style_profile_id", "style_profile_name",
    )
    for k in allowed:
        if k in payload:
            ep[k] = payload[k]
    return _save_episode(ep)


@router.post("/episodes/{ep_id}/preview-thumb")
def preview_thumb(ep_id: str):
    ep = _load_episode(ep_id)
    thumb_path = STORAGE_ROOT / f"hsvm_{ep_id}_thumb.jpg"
    render_cover_thumbnail(ep, thumb_path)
    ep["thumb_url"] = settings.asset_url(f"/api/v1/assets/images/{thumb_path.name}?v={int(time.time())}")
    return _save_episode(ep)


@router.post("/episodes/{ep_id}/render")
def start_render(ep_id: str, req: RenderRequest = RenderRequest()):
    ep = _load_episode(ep_id)
    if len(ep.get("scenes") or []) < 3:
        raise HTTPException(status_code=400, detail="Cần tối thiểu 3 cảnh hợp lệ để xuất video.")
    if ep.get("status") == "RENDERING" and not req.force:
        return ep
    ep["fps"] = int(req.fps)
    ep["status"] = "RENDERING"
    ep["progress"] = 3
    ep["step_message"] = "Đã đưa vào hàng đợi dựng video..."
    ep["error"] = None
    _save_episode(ep)
    celery_app.send_task("app.workers.tasks.render_hosovimo_episode_task", args=[ep_id, req.fps], queue="media_render")
    return ep


@router.delete("/episodes/{ep_id}")
def delete_episode(ep_id: str):
    p = _ep_path(ep_id)
    if p.exists():
        p.unlink()
    for fname in (f"hsvm_{ep_id}.mp4", f"hsvm_{ep_id}_thumb.jpg"):
        fp = STORAGE_ROOT / fname
        if fp.exists():
            fp.unlink()
    return {"deleted": ep_id}
