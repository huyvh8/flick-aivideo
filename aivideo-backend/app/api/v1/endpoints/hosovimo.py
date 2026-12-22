"""
HỒ SƠ VĨ MÔ Studio REST Endpoints
Clean persistent JSON store on shared PVC (/tmp/aivideo_storage/hosovimo_episodes) + Celery async render.
"""

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.celery_app import celery_app
from app.core.config import settings
from app.services.hosovimo_engine import (
    LOCATION_PRESETS,
    PROP_CATALOG,
    STARTER_PROMPTS,
    STORAGE_ROOT,
    TEMPLATE_CATALOG,
    generate_hosovimo_script,
    render_cover_thumbnail,
)

router = APIRouter()
EPISODES_DIR = STORAGE_ROOT / "hosovimo_episodes"


def _ep_path(ep_id: str) -> Path:
    safe = "".join(c for c in ep_id if c.isalnum() or c in ("-", "_"))
    if not safe:
        raise HTTPException(status_code=400, detail="Invalid episode id")
    return EPISODES_DIR / f"{safe}.json"


def _save_episode(ep: Dict[str, Any]) -> Dict[str, Any]:
    EPISODES_DIR.mkdir(parents=True, exist_ok=True)
    ep["updated_at"] = int(time.time())
    p = _ep_path(ep["id"])
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)
    return ep


def _load_episode(ep_id: str) -> Dict[str, Any]:
    p = _ep_path(ep_id)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy tập này.")
    return json.loads(p.read_text(encoding="utf-8"))


class GenerateScriptRequest(BaseModel):
    topic: str = Field(..., min_length=10, max_length=3000)
    brand_name: str = Field(default="HỒ SƠ VĨ MÔ", max_length=40)
    episode_code: str = Field(default="TẬP 04", max_length=20)
    location_preset: str = Field(default="hanoi_center")
    broll_query: Optional[str] = Field(default=None, max_length=120)


class RenderRequest(BaseModel):
    fps: int = Field(default=30, ge=24, le=60)


@router.get("/meta")
async def get_studio_meta():
    return {
        "locations": [{"id": k, **v} for k, v in LOCATION_PRESETS.items()],
        "props": PROP_CATALOG,
        "templates": TEMPLATE_CATALOG,
        "starters": STARTER_PROMPTS,
    }


@router.get("/episodes")
async def list_episodes():
    EPISODES_DIR.mkdir(parents=True, exist_ok=True)
    items: List[Dict[str, Any]] = []
    for p in EPISODES_DIR.glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            items.append({
                "id": d.get("id"),
                "title": d.get("title"),
                "episode_code": d.get("episode_code"),
                "brand_name": d.get("brand_name"),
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
async def create_script(req: GenerateScriptRequest):
    try:
        data = generate_hosovimo_script(
            topic=req.topic.strip(),
            brand_name=req.brand_name.strip() or "HỒ SƠ VĨ MÔ",
            episode_code=req.episode_code.strip() or "TẬP 04",
            location_preset=req.location_preset,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    if req.broll_query:
        data["broll_query"] = req.broll_query.strip()

    ep_id = uuid.uuid4().hex[:10]
    ep = {
        "id": ep_id,
        "status": "DRAFT",
        "progress": 0,
        "step_message": "Kịch bản 9 cảnh đã sẵn sàng — duyệt nhanh rồi bấm Xuất video.",
        "video_url": None,
        "thumb_url": None,
        "error": None,
        "created_at": int(time.time()),
        **data,
    }
    # Immediately generate live Cover Thumbnail preview (<0.4s!)
    try:
        thumb_path = STORAGE_ROOT / f"hsvm_{ep_id}_thumb.jpg"
        render_cover_thumbnail(ep, thumb_path)
        ep["thumb_url"] = settings.asset_url(f"/api/v1/assets/images/{thumb_path.name}?v={int(time.time())}")
    except Exception:
        pass
    return _save_episode(ep)


@router.get("/episodes/{ep_id}")
async def get_episode(ep_id: str):
    return _load_episode(ep_id)


@router.put("/episodes/{ep_id}")
async def update_episode(ep_id: str, payload: Dict[str, Any]):
    ep = _load_episode(ep_id)
    allowed = ("title", "brand_name", "episode_code", "location_preset", "custom_lat", "custom_lon", "broll_query", "tiktok_caption", "pinned_comment", "cover", "scenes")
    for k in allowed:
        if k in payload:
            ep[k] = payload[k]
    return _save_episode(ep)


@router.post("/episodes/{ep_id}/preview-thumb")
async def preview_thumb(ep_id: str):
    ep = _load_episode(ep_id)
    thumb_path = STORAGE_ROOT / f"hsvm_{ep_id}_thumb.jpg"
    render_cover_thumbnail(ep, thumb_path)
    ep["thumb_url"] = settings.asset_url(f"/api/v1/assets/images/{thumb_path.name}?v={int(time.time())}")
    return _save_episode(ep)


@router.post("/episodes/{ep_id}/render")
async def start_render(ep_id: str, req: RenderRequest = RenderRequest()):
    ep = _load_episode(ep_id)
    if ep.get("status") == "RENDERING":
        return ep
    ep["status"] = "RENDERING"
    ep["progress"] = 3
    ep["step_message"] = "Đã đưa vào hàng đợi Celery worker..."
    ep["error"] = None
    _save_episode(ep)
    celery_app.send_task("app.workers.tasks.render_hosovimo_episode_task", args=[ep_id, req.fps], queue="media_render")
    return ep


@router.delete("/episodes/{ep_id}")
async def delete_episode(ep_id: str):
    p = _ep_path(ep_id)
    if p.exists():
        p.unlink()
    for fname in (f"hsvm_{ep_id}.mp4", f"hsvm_{ep_id}_thumb.jpg"):
        fp = STORAGE_ROOT / fname
        if fp.exists():
            fp.unlink()
    return {"deleted": ep_id}
