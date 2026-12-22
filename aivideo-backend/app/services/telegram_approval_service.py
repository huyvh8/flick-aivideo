import asyncio
import json
import logging
import os
import subprocess
import time
import uuid
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class TelegramApprovalService:
    """10-Second Human-in-the-Loop Telegram Approval Gate preventing accidental publishing before APPROVED."""

    QUEUE_FILE = "/tmp/aivideo_storage/approval_queue.json"
    CONFIG_FILE = "/tmp/aivideo_storage/telegram_config.json"

    VALID_STATUSES = {"PENDING_APPROVAL", "APPROVED", "PUBLISHED", "REJECTED", "RERENDERING"}

    @staticmethod
    def _read_json(path: str, default: Any) -> Any:
        if not os.path.exists(path):
            return default
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    @staticmethod
    def _write_json(path: str, data: Any) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        tmp = f"{path}.{uuid.uuid4().hex[:6]}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def get_telegram_config(self) -> Dict[str, Any]:
        saved = self._read_json(self.CONFIG_FILE, {})
        token = (saved.get("bot_token") or settings.TELEGRAM_BOT_TOKEN or "").strip()
        chat_id = str(saved.get("chat_id") or settings.TELEGRAM_CHAT_ID or "").strip()
        return {
            "configured": bool(token and chat_id),
            "bot_token_set": bool(token),
            "chat_id": chat_id or None,
            "auto_publish_without_approval": bool(settings.AUTO_PUBLISH_WITHOUT_APPROVAL),
        }

    def save_telegram_config(self, bot_token: str, chat_id: str) -> Dict[str, Any]:
        data = {"bot_token": bot_token.strip(), "chat_id": str(chat_id).strip(), "saved_at": int(time.time())}
        self._write_json(self.CONFIG_FILE, data)
        return self.get_telegram_config()

    def _get_credentials(self) -> tuple[str, str]:
        saved = self._read_json(self.CONFIG_FILE, {})
        token = (saved.get("bot_token") or settings.TELEGRAM_BOT_TOKEN or "").strip()
        chat_id = str(saved.get("chat_id") or settings.TELEGRAM_CHAT_ID or "").strip()
        return token, chat_id

    def list_approvals(self) -> List[Dict[str, Any]]:
        store = self._read_json(self.QUEUE_FILE, {})
        items = list(store.values()) if isinstance(store, dict) else []
        items.sort(key=lambda x: x.get("updated_at", 0), reverse=True)
        return items[:30]

    def get_approval(self, project_id: str) -> Optional[Dict[str, Any]]:
        store = self._read_json(self.QUEUE_FILE, {})
        return store.get(str(project_id)) if isinstance(store, dict) else None

    def can_publish(self, project_id: str) -> bool:
        """Hard safety gate: NEVER publish unless APPROVED/PUBLISHED or AUTO_PUBLISH_WITHOUT_APPROVAL=True."""
        if settings.AUTO_PUBLISH_WITHOUT_APPROVAL:
            return True
        rec = self.get_approval(project_id)
        if not rec:
            return False
        return rec.get("approval_status") in ("APPROVED", "PUBLISHED")

    def _upsert_record(self, project_id: str, record: Dict[str, Any]) -> Dict[str, Any]:
        store = self._read_json(self.QUEUE_FILE, {})
        if not isinstance(store, dict):
            store = {}
        store[str(project_id)] = record
        self._write_json(self.QUEUE_FILE, store)
        return record

    @staticmethod
    def build_inline_keyboard(project_id: str) -> Dict[str, Any]:
        pid = str(project_id)
        return {
            "inline_keyboard": [
                [{"text": "✅ Duyệt đăng 3 sàn", "callback_data": f"approve:{pid}"}],
                [
                    {"text": "🔄 Render lại ảnh/giọng", "callback_data": f"rerender:{pid}"},
                    {"text": "❌ Hủy bỏ", "callback_data": f"reject:{pid}"},
                ],
            ]
        }

    @staticmethod
    def format_telegram_caption(
        title: str,
        video_style: str,
        hook_text: str,
        twist_text: str,
        golden_quote_text: str,
        tech_specs: Dict[str, Any],
        platforms: List[str],
        platform_metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        plat_lbl = " • ".join(p.upper() for p in (platforms or ["tiktok", "youtube", "instagram"]))
        yt_t = ((platform_metadata or {}).get("youtube") or {}).get("title") or title
        tt_t = ((platform_metadata or {}).get("tiktok") or {}).get("title") or title
        ig_t = ((platform_metadata or {}).get("instagram") or {}).get("title") or title

        lines = [
            f"🎬 <b>DUYỆT NHANH 10S — {title[:70]}</b>",
            f"📐 <code>{tech_specs.get('resolution', '1080x1920')} • {tech_specs.get('fps', 60)} FPS • {tech_specs.get('duration', 0)}s • {tech_specs.get('size_mb', 0)} MB</code>",
            f"🎨 Phong cách: <b>{video_style}</b> | 📢 3 sàn: <b>{plat_lbl}</b>",
            "",
            f"🪝 <b>Hook 3s:</b> {(hook_text or 'N/A')[:140]}",
            f"⚡ <b>Twist 180°:</b> {(twist_text or 'N/A')[:150]}",
            f"💎 <b>Kim Cú:</b> {(golden_quote_text or 'N/A')[:140]}",
            "",
            f"▶️ <b>YT Shorts:</b> {yt_t[:68]}",
            f"🎵 <b>TikTok:</b> {tt_t[:68]}",
            f"📸 <b>IG Reels:</b> {ig_t[:68]}",
        ]
        return "\n".join(lines)[:1015]

    @staticmethod
    def _build_light_preview_mp4(video_path: str, project_id: str) -> str:
        """Creates a lightweight <=15MB preview MP4 for instant 10-second Telegram viewing if master is large."""
        if not os.path.exists(video_path):
            return video_path
        if os.path.getsize(video_path) <= 18 * 1024 * 1024:
            return video_path
        preview_path = f"/tmp/aivideo_storage/{project_id}_tg_preview.mp4"
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", video_path,
                    "-vf", "scale=540:960", "-r", "30",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
                    "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
                    preview_path,
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45,
            )
            if os.path.exists(preview_path) and os.path.getsize(preview_path) > 20000:
                return preview_path
        except Exception as exc:
            logger.warning(f"Telegram preview compression fallback: {exc}")
        return video_path

    async def submit_for_approval(
        self,
        project_id: str,
        title: str,
        video_style: str,
        video_path: str,
        video_url: str,
        scenes: List[Dict[str, Any]],
        platforms: Optional[List[str]] = None,
        platform_metadata: Optional[Dict[str, Any]] = None,
        tech_specs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Creates a PENDING_APPROVAL record and dispatches the 10-second preview + 3 inline buttons to Telegram."""
        target_plats = platforms or ["tiktok", "youtube", "instagram"]
        hook_txt = scenes[0].get("narrative_text", "") if scenes else ""
        twist_sc = next((s for s in scenes if (s.get("slide_data") or {}).get("beat_type") == "twist"), None)
        twist_txt = twist_sc.get("narrative_text", "") if twist_sc else (scenes[-2].get("narrative_text", "") if len(scenes) >= 2 else "")
        golden_txt = scenes[-1].get("narrative_text", "") if scenes else ""

        size_mb = round(os.path.getsize(video_path) / (1024 * 1024), 2) if os.path.exists(video_path) else 0.0
        total_dur = round(sum(float(s.get("duration_seconds", 0.0)) for s in scenes), 1)
        specs = tech_specs or {
            "resolution": "1080x1920",
            "fps": 60,
            "codec": "H.264 High",
            "duration": total_dur,
            "size_mb": size_mb,
            "target_lufs": -17.0,
        }

        caption = self.format_telegram_caption(
            title=title,
            video_style=video_style,
            hook_text=hook_txt,
            twist_text=twist_txt,
            golden_quote_text=golden_txt,
            tech_specs=specs,
            platforms=target_plats,
            platform_metadata=platform_metadata,
        )
        keyboard = self.build_inline_keyboard(project_id)

        token, chat_id = self._get_credentials()
        telegram_sent = False
        telegram_msg_id = None
        delivery_note = "Chưa gắn TELEGRAM_BOT_TOKEN/CHAT_ID — đã tạo thẻ duyệt mẫu sẵn sàng trên Web Studio"

        if token and chat_id:
            try:
                preview_mp4 = await asyncio.to_thread(self._build_light_preview_mp4, video_path, project_id)
                async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0)) as client:
                    if os.path.exists(preview_mp4) and os.path.getsize(preview_mp4) < 48 * 1024 * 1024:
                        with open(preview_mp4, "rb") as vf:
                            resp = await client.post(
                                f"https://api.telegram.org/bot{token}/sendVideo",
                                data={
                                    "chat_id": chat_id,
                                    "caption": caption,
                                    "parse_mode": "HTML",
                                    "supports_streaming": "true",
                                    "reply_markup": json.dumps(keyboard),
                                },
                                files={"video": (f"{project_id[:8]}_preview.mp4", vf, "video/mp4")},
                            )
                    else:
                        resp = await client.post(
                            f"https://api.telegram.org/bot{token}/sendMessage",
                            json={
                                "chat_id": chat_id,
                                "text": f"{caption}\n\n🔗 Preview: {video_url}",
                                "parse_mode": "HTML",
                                "reply_markup": keyboard,
                            },
                        )
                    if resp.status_code == 200 and resp.json().get("ok"):
                        telegram_sent = True
                        telegram_msg_id = resp.json().get("result", {}).get("message_id")
                        delivery_note = f"Đã gửi thẻ duyệt + video preview về Telegram (msg #{telegram_msg_id})"
                    else:
                        delivery_note = f"Telegram API HTTP {resp.status_code}: {resp.text[:160]}"
            except Exception as exc:
                delivery_note = f"Lỗi gửi Telegram ({exc}) — thẻ duyệt vẫn sẵn sàng trên Web Studio"
                logger.warning(delivery_note)

        record = {
            "project_id": str(project_id),
            "title": title,
            "video_style": video_style,
            "video_path": video_path,
            "video_url": video_url,
            "approval_status": "PENDING_APPROVAL",
            "platforms": target_plats,
            "hook_text": hook_txt,
            "twist_text": twist_txt,
            "golden_quote_text": golden_txt,
            "tech_specs": specs,
            "platform_metadata": platform_metadata or {},
            "telegram_sent": telegram_sent,
            "telegram_message_id": telegram_msg_id,
            "telegram_delivery_note": delivery_note,
            "telegram_card": {"caption_html": caption, "reply_markup": keyboard},
            "publish_results": {},
            "created_at": int(time.time()),
            "updated_at": int(time.time()),
        }
        return self._upsert_record(project_id, record)

    async def process_action(
        self,
        project_id: str,
        action: str,
        actor: str = "operator",
        publish_callback: Optional[Any] = None,
        rerender_callback: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Executes approve / rerender / reject transition and triggers publish or rerender accordingly."""
        rec = self.get_approval(project_id)
        if not rec:
            raise ValueError(f"Không tìm thấy thẻ duyệt cho project {project_id}")

        act = action.lower().strip()
        if act == "approve":
            rec["approval_status"] = "APPROVED"
            rec["approved_by"] = actor
            rec["updated_at"] = int(time.time())
            self._upsert_record(project_id, rec)

            if publish_callback:
                pub_out = await publish_callback(rec)
                rec["publish_results"] = pub_out.get("results", pub_out) if isinstance(pub_out, dict) else {}
                rec["approval_status"] = "PUBLISHED"
                rec["updated_at"] = int(time.time())
                self._upsert_record(project_id, rec)
            return rec

        if act == "rerender":
            rec["approval_status"] = "RERENDERING"
            rec["rerender_requested_by"] = actor
            rec["updated_at"] = int(time.time())
            self._upsert_record(project_id, rec)
            if rerender_callback:
                await rerender_callback(rec)
            return rec

        if act == "reject":
            rec["approval_status"] = "REJECTED"
            rec["rejected_by"] = actor
            rec["updated_at"] = int(time.time())
            return self._upsert_record(project_id, rec)

        raise ValueError(f"Hành động duyệt không hợp lệ: {action}")

    async def handle_telegram_webhook(
        self,
        update_payload: Dict[str, Any],
        publish_callback: Optional[Any] = None,
        rerender_callback: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Handles Telegram inline button callback_query (`approve:<pid>`, `rerender:<pid>`, `reject:<pid>`)."""
        cq = update_payload.get("callback_query")
        if not isinstance(cq, dict):
            return {"ok": True, "ignored": True}

        cb_data = str(cq.get("data") or "")
        cb_id = cq.get("id")
        actor = (cq.get("from") or {}).get("username") or "telegram_owner"
        if ":" not in cb_data:
            return {"ok": False, "error": "Invalid callback_data format"}

        action, project_id = cb_data.split(":", 1)
        rec = await self.process_action(
            project_id=project_id,
            action=action,
            actor=f"telegram:@{actor}",
            publish_callback=publish_callback,
            rerender_callback=rerender_callback,
        )

        token, _ = self._get_credentials()
        if token and cb_id:
            status_lbl = {
                "APPROVED": "✅ Đã duyệt! Đang đẩy lên 3 sàn...",
                "PUBLISHED": "🚀 Đã duyệt & đẩy lên 3 sàn thành công!",
                "RERENDERING": "🔄 Đang chạy lại ảnh & giọng đọc...",
                "REJECTED": "❌ Đã hủy video này.",
            }.get(rec["approval_status"], rec["approval_status"])
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    await client.post(
                        f"https://api.telegram.org/bot{token}/answerCallbackQuery",
                        json={"callback_query_id": cb_id, "text": status_lbl},
                    )
            except Exception:
                pass

        return {"ok": True, "action": action, "approval": rec}


telegram_approval_service = TelegramApprovalService()
