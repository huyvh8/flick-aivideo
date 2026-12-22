import json
import logging
import os
import secrets
import time
import urllib.parse
from typing import Any, Dict, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class TikTokService:
    """TikTok Content Posting API v2 + OAuth2 client (supports Inbox/Drafts & Direct Publish)."""

    AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
    TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
    INBOX_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
    PUBLISH_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/video/init/"
    TOKEN_FILE = "/tmp/aivideo_storage/tiktok_token.json"

    def is_configured(self) -> bool:
        return bool(settings.TIKTOK_CLIENT_KEY and settings.TIKTOK_CLIENT_SECRET)

    def _load_token(self) -> Optional[Dict[str, Any]]:
        if not os.path.exists(self.TOKEN_FILE):
            return None
        try:
            with open(self.TOKEN_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def _save_token(self, token_data: Dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(self.TOKEN_FILE), exist_ok=True)
        expires_in = int(token_data.get("expires_in", 86400))
        token_data["expires_at"] = int(time.time()) + expires_in
        with open(self.TOKEN_FILE, "w", encoding="utf-8") as f:
            json.dump(token_data, f, ensure_ascii=False, indent=2)

    def disconnect(self) -> None:
        if os.path.exists(self.TOKEN_FILE):
            os.remove(self.TOKEN_FILE)

    def get_status(self) -> Dict[str, Any]:
        token = self._load_token()
        connected = bool(token and token.get("access_token"))
        return {
            "configured": self.is_configured(),
            "connected": connected,
            "open_id": token.get("open_id") if connected else None,
        }

    def get_auth_url(self) -> str:
        if not self.is_configured():
            raise ValueError("Chưa cấu hình TIKTOK_CLIENT_KEY và TIKTOK_CLIENT_SECRET trong .env")

        params = {
            "client_key": settings.TIKTOK_CLIENT_KEY,
            "scope": "user.info.basic,video.upload,video.publish",
            "response_type": "code",
            "redirect_uri": settings.TIKTOK_REDIRECT_URI,
            "state": secrets.token_urlsafe(16),
        }
        return f"{self.AUTH_URL}?{urllib.parse.urlencode(params)}"

    async def exchange_code(self, code: str) -> Dict[str, Any]:
        if not self.is_configured():
            raise ValueError("Chưa cấu hình TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET")

        payload = {
            "client_key": settings.TIKTOK_CLIENT_KEY,
            "client_secret": settings.TIKTOK_CLIENT_SECRET,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": settings.TIKTOK_REDIRECT_URI,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                self.TOKEN_URL,
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            data = resp.json()
            if resp.status_code != 200 or "access_token" not in data:
                err_msg = data.get("error_description") or data.get("error") or resp.text
                raise RuntimeError(f"TikTok OAuth failed: {err_msg}")
            self._save_token(data)
            return data

    async def _refresh_if_needed(self, token: Dict[str, Any]) -> Dict[str, Any]:
        expires_at = token.get("expires_at", 0)
        if time.time() < expires_at - 120:
            return token
        refresh_token = token.get("refresh_token")
        if not refresh_token or not self.is_configured():
            return token

        payload = {
            "client_key": settings.TIKTOK_CLIENT_KEY,
            "client_secret": settings.TIKTOK_CLIENT_SECRET,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                self.TOKEN_URL,
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            data = resp.json()
            if resp.status_code == 200 and "access_token" in data:
                self._save_token(data)
                return data
        return token

    async def upload_video(
        self,
        video_path: str,
        title: str,
        mode: str = "inbox",
        privacy_level: str = "SELF_ONLY",
    ) -> Dict[str, Any]:
        """Uploads a local MP4 video to TikTok via FILE_UPLOAD."""
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Không tìm thấy file video: {video_path}")

        token = self._load_token()
        if not token or not token.get("access_token"):
            raise PermissionError("Chưa kết nối tài khoản TikTok. Vui lòng bấm 'Kết nối TikTok' trước.")

        token = await self._refresh_if_needed(token)
        access_token = token["access_token"]
        file_size = os.path.getsize(video_path)

        # TikTok requires chunk_size == total_file_size for single-chunk uploads <= 64MB
        chunk_size = file_size
        total_chunk_count = 1

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        }

        if mode == "publish":
            init_url = self.PUBLISH_INIT_URL
            body: Dict[str, Any] = {
                "post_info": {
                    "title": title[:2200],
                    "privacy_level": privacy_level,
                    "disable_duet": False,
                    "disable_comment": False,
                    "disable_stitch": False,
                },
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": file_size,
                    "chunk_size": chunk_size,
                    "total_chunk_count": total_chunk_count,
                },
            }
        else:
            init_url = self.INBOX_INIT_URL
            body = {
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": file_size,
                    "chunk_size": chunk_size,
                    "total_chunk_count": total_chunk_count,
                }
            }

        async with httpx.AsyncClient(timeout=120.0) as client:
            init_resp = await client.post(init_url, headers=headers, json=body)
            init_data = init_resp.json()
            err = init_data.get("error", {})
            if init_resp.status_code != 200 or (err.get("code") and err.get("code") != "ok"):
                raise RuntimeError(f"TikTok init failed: {err.get('message') or init_resp.text}")

            data_obj = init_data.get("data", {})
            upload_url = data_obj.get("upload_url")
            publish_id = data_obj.get("publish_id")
            if not upload_url:
                raise RuntimeError("TikTok không trả về upload_url")

            with open(video_path, "rb") as f:
                video_bytes = f.read()

            put_headers = {
                "Content-Range": f"bytes 0-{file_size - 1}/{file_size}",
                "Content-Type": "video/mp4",
            }
            put_resp = await client.put(upload_url, headers=put_headers, content=video_bytes)
            if put_resp.status_code not in (200, 201, 206):
                raise RuntimeError(f"TikTok upload chunk failed ({put_resp.status_code}): {put_resp.text}")

        logger.info(f"Uploaded video to TikTok (mode={mode}, publish_id={publish_id})")
        return {
            "status": "UPLOADED",
            "mode": mode,
            "publish_id": publish_id,
            "message": (
                "Đã đẩy video vào Hộp thư / Bản nháp TikTok của bạn!"
                if mode != "publish"
                else "Đã gửi video lên TikTok thành công!"
            ),
        }


tiktok_service = TikTokService()
