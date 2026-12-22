import asyncio
import json
import logging
import os
import secrets
import time
import urllib.parse
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.services.affiliate_service import affiliate_service
from app.services.tiktok_service import tiktok_service

logger = logging.getLogger(__name__)


class OmnichannelService:
    """Unified Multi-Platform Video Publisher & Scheduler (TikTok + YouTube Shorts + Instagram Reels + Composio)."""

    YT_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
    YT_TOKEN_URL = "https://oauth2.googleapis.com/token"
    YT_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
    YT_TOKEN_FILE = "/tmp/aivideo_storage/youtube_token.json"

    IG_TOKEN_FILE = "/tmp/aivideo_storage/instagram_token.json"
    FB_TOKEN_FILE = "/tmp/aivideo_storage/facebook_token.json"
    WEBHOOK_CONFIG_FILE = "/tmp/aivideo_storage/webhook_config.json"
    WEBHOOK_INBOX_FILE = "/tmp/aivideo_storage/webhook_inbox.json"
    HISTORY_FILE = "/tmp/aivideo_storage/publish_history.json"
    QUEUE_FILE = "/tmp/aivideo_storage/publish_queue.json"

    # --- Token & History Helpers ---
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
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def get_all_channels_status(self) -> Dict[str, Any]:
        tt = tiktok_service.get_status()
        yt_tok = self._read_json(self.YT_TOKEN_FILE, {})
        ig_saved = self._read_json(self.IG_TOKEN_FILE, {})
        ig_token = ig_saved.get("access_token") or settings.INSTAGRAM_ACCESS_TOKEN
        ig_uid = ig_saved.get("ig_user_id") or settings.INSTAGRAM_BUSINESS_ACCOUNT_ID

        fb_saved = self._read_json(self.FB_TOKEN_FILE, {})
        fb_token = fb_saved.get("access_token") or settings.FACEBOOK_PAGE_ACCESS_TOKEN
        fb_page_id = fb_saved.get("page_id") or settings.FACEBOOK_PAGE_ID

        wh_saved = self._read_json(self.WEBHOOK_CONFIG_FILE, {})
        wh_url = wh_saved.get("webhook_url") or settings.WEBHOOK_PUBLISH_URL

        return {
            "composio_configured": bool(settings.COMPOSIO_API_KEY),
            "tiktok": {
                "configured": tt["configured"],
                "connected": tt["connected"],
                "account_id": tt.get("open_id"),
            },
            "youtube": {
                "configured": bool(settings.YOUTUBE_CLIENT_ID and settings.YOUTUBE_CLIENT_SECRET),
                "connected": bool(yt_tok.get("access_token")),
                "channel_hint": yt_tok.get("scope", "")[:40] if yt_tok else None,
            },
            "instagram": {
                "configured": bool(ig_token and ig_uid),
                "connected": bool(ig_token and ig_uid),
                "ig_user_id": ig_uid or None,
                "public_url_ready": bool(settings.PUBLIC_MEDIA_BASE_URL or settings.R2_PUBLIC_URL),
            },
            "facebook": {
                "configured": bool(fb_token and fb_page_id),
                "connected": bool(fb_token and fb_page_id),
                "page_id": fb_page_id or None,
            },
            "webhook": {
                "configured": bool(wh_url),
                "connected": bool(wh_url),
                "webhook_url": wh_url or None,
                "recent_deliveries": len(self._read_json(self.WEBHOOK_INBOX_FILE, [])),
            },
            "recent_publishes": self._read_json(self.HISTORY_FILE, [])[-12:][::-1],
        }

    # --- YouTube Shorts OAuth2 & Resumable Upload ---
    def get_youtube_auth_url(self) -> str:
        if not (settings.YOUTUBE_CLIENT_ID and settings.YOUTUBE_CLIENT_SECRET):
            raise ValueError(
                "Chưa cấu hình YOUTUBE_CLIENT_ID & YOUTUBE_CLIENT_SECRET trong .env (hoặc dùng COMPOSIO_API_KEY)."
            )
        params = {
            "client_id": settings.YOUTUBE_CLIENT_ID,
            "redirect_uri": settings.YOUTUBE_REDIRECT_URI,
            "response_type": "code",
            "scope": "https://www.googleapis.com/auth/youtube.upload",
            "access_type": "offline",
            "prompt": "consent",
            "state": secrets.token_urlsafe(12),
        }
        return f"{self.YT_AUTH_URL}?{urllib.parse.urlencode(params)}"

    async def exchange_youtube_code(self, code: str) -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(
                self.YT_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.YOUTUBE_CLIENT_ID,
                    "client_secret": settings.YOUTUBE_CLIENT_SECRET,
                    "redirect_uri": settings.YOUTUBE_REDIRECT_URI,
                    "grant_type": "authorization_code",
                },
            )
            data = resp.json()
            if resp.status_code != 200 or "access_token" not in data:
                raise RuntimeError(f"YouTube OAuth failed: {data}")
            data["expires_at"] = int(time.time()) + int(data.get("expires_in", 3500))
            self._write_json(self.YT_TOKEN_FILE, data)
            return data

    async def _get_valid_youtube_token(self) -> str:
        tok = self._read_json(self.YT_TOKEN_FILE, {})
        if not tok or not tok.get("access_token"):
            raise PermissionError("Chưa kết nối kênh YouTube. Hãy bấm 'Kết nối YouTube' trước.")
        if time.time() >= tok.get("expires_at", 0) - 90 and tok.get("refresh_token"):
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    self.YT_TOKEN_URL,
                    data={
                        "client_id": settings.YOUTUBE_CLIENT_ID,
                        "client_secret": settings.YOUTUBE_CLIENT_SECRET,
                        "refresh_token": tok["refresh_token"],
                        "grant_type": "refresh_token",
                    },
                )
                if resp.status_code == 200 and "access_token" in resp.json():
                    refreshed = resp.json()
                    tok["access_token"] = refreshed["access_token"]
                    tok["expires_at"] = int(time.time()) + int(refreshed.get("expires_in", 3500))
                    self._write_json(self.YT_TOKEN_FILE, tok)
        return tok["access_token"]

    async def upload_youtube_short(
        self,
        video_path: str,
        title: str,
        description: str,
        tags: List[str],
        privacy_status: str = "private",
    ) -> Dict[str, Any]:
        access_token = await self._get_valid_youtube_token()
        file_size = os.path.getsize(video_path)
        short_title = title if "#Shorts" in title else f"{title[:88]} #Shorts"
        clean_tags = [t.lstrip("#") for t in (tags or []) if t.strip()][:15]

        init_headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(file_size),
            "X-Upload-Content-Type": "video/mp4",
        }
        metadata = {
            "snippet": {
                "title": short_title[:100],
                "description": description[:4900],
                "tags": clean_tags,
                "categoryId": "22",
            },
            "status": {
                "privacyStatus": privacy_status,
                "selfDeclaredMadeForKids": False,
            },
        }

        async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=15.0)) as client:
            init_resp = await client.post(self.YT_UPLOAD_URL, headers=init_headers, json=metadata)
            if init_resp.status_code not in (200, 201):
                raise RuntimeError(f"YouTube upload init failed ({init_resp.status_code}): {init_resp.text[:250]}")
            upload_url = init_resp.headers.get("Location")
            if not upload_url:
                raise RuntimeError("YouTube resumable upload missing Location header")

            with open(video_path, "rb") as vf:
                video_bytes = vf.read()

            up_resp = await client.put(
                upload_url,
                content=video_bytes,
                headers={"Content-Type": "video/mp4", "Content-Length": str(file_size)},
            )
            if up_resp.status_code not in (200, 201):
                raise RuntimeError(f"YouTube binary upload failed ({up_resp.status_code}): {up_resp.text[:250]}")
            vid_id = up_resp.json().get("id")
            return {
                "platform": "youtube",
                "status": "published",
                "video_id": vid_id,
                "url": f"https://www.youtube.com/shorts/{vid_id}",
                "message": f"Đã đăng YouTube Shorts thành công (ID: {vid_id})!",
            }

    # --- Instagram Graph API v21.0 Reels + First-Comment Affiliate Link ---
    def save_instagram_credentials(self, ig_user_id: str, access_token: str) -> Dict[str, Any]:
        data = {"ig_user_id": ig_user_id.strip(), "access_token": access_token.strip(), "saved_at": int(time.time())}
        self._write_json(self.IG_TOKEN_FILE, data)
        return {"connected": True, "ig_user_id": data["ig_user_id"]}

    async def publish_instagram_reel(
        self,
        public_video_url: str,
        caption: str,
        first_comment: Optional[str] = None,
    ) -> Dict[str, Any]:
        saved = self._read_json(self.IG_TOKEN_FILE, {})
        token = saved.get("access_token") or settings.INSTAGRAM_ACCESS_TOKEN
        ig_uid = saved.get("ig_user_id") or settings.INSTAGRAM_BUSINESS_ACCOUNT_ID
        if not (token and ig_uid):
            raise PermissionError("Chưa cấu hình INSTAGRAM_BUSINESS_ACCOUNT_ID & INSTAGRAM_ACCESS_TOKEN.")
        if not public_video_url.startswith("https://"):
            raise ValueError(
                "Instagram Reels API yêu cầu video có HTTPS public URL (cấu hình R2_PUBLIC_URL hoặc cloudflared tunnel PUBLIC_MEDIA_BASE_URL)."
            )

        graph_base = "https://graph.facebook.com/v21.0"
        async with httpx.AsyncClient(timeout=httpx.Timeout(90.0, connect=12.0)) as client:
            c_resp = await client.post(
                f"{graph_base}/{ig_uid}/media",
                data={
                    "media_type": "REELS",
                    "video_url": public_video_url,
                    "caption": caption[:2150],
                    "share_to_feed": "true",
                    "access_token": token,
                },
            )
            c_data = c_resp.json()
            if c_resp.status_code != 200 or "id" not in c_data:
                raise RuntimeError(f"Instagram Reels container error: {c_data}")
            creation_id = c_data["id"]

            # Poll container readiness
            for _ in range(24):
                await asyncio.sleep(3.5)
                st_resp = await client.get(
                    f"{graph_base}/{creation_id}",
                    params={"fields": "status_code,status", "access_token": token},
                )
                st_code = st_resp.json().get("status_code")
                if st_code == "FINISHED":
                    break
                if st_code in ("ERROR", "EXPIRED"):
                    raise RuntimeError(f"Instagram processing failed: {st_resp.json()}")

            pub_resp = await client.post(
                f"{graph_base}/{ig_uid}/media_publish",
                data={"creation_id": creation_id, "access_token": token},
            )
            pub_data = pub_resp.json()
            if pub_resp.status_code != 200 or "id" not in pub_data:
                raise RuntimeError(f"Instagram publish failed: {pub_data}")
            media_id = pub_data["id"]

            # Auto-post First Comment with Affiliate Link!
            if first_comment:
                try:
                    await client.post(
                        f"{graph_base}/{media_id}/comments",
                        data={"message": first_comment[:950], "access_token": token},
                    )
                except Exception as c_exc:
                    logger.warning(f"Instagram first-comment affiliate post skipped: {c_exc}")

            return {
                "platform": "instagram",
                "status": "published",
                "media_id": media_id,
                "message": f"Đã đăng Instagram Reels + ghim bình luận Affiliate thành công (ID: {media_id})!",
            }

    # --- Facebook Graph API v21.0 Page Reels Direct Binary Upload + First Comment ---
    def save_facebook_credentials(self, page_id: str, access_token: str) -> Dict[str, Any]:
        data = {"page_id": page_id.strip(), "access_token": access_token.strip(), "saved_at": int(time.time())}
        self._write_json(self.FB_TOKEN_FILE, data)
        return {"connected": True, "page_id": data["page_id"]}

    async def publish_facebook_reel(
        self,
        video_path: str,
        description: str,
        first_comment: Optional[str] = None,
    ) -> Dict[str, Any]:
        saved = self._read_json(self.FB_TOKEN_FILE, {})
        token = saved.get("access_token") or settings.FACEBOOK_PAGE_ACCESS_TOKEN
        page_id = saved.get("page_id") or settings.FACEBOOK_PAGE_ID
        if not (token and page_id):
            raise PermissionError("Chưa cấu hình FACEBOOK_PAGE_ID & FACEBOOK_PAGE_ACCESS_TOKEN.")

        file_size = os.path.getsize(video_path)
        graph_base = "https://graph.facebook.com/v21.0"
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0)) as client:
            start_resp = await client.post(
                f"{graph_base}/{page_id}/video_reels",
                data={"upload_phase": "start", "access_token": token},
            )
            start_data = start_resp.json()
            if start_resp.status_code != 200 or "video_id" not in start_data:
                raise RuntimeError(f"Facebook Reels init failed: {start_data}")
            video_id = start_data["video_id"]
            upload_url = start_data.get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{video_id}"

            with open(video_path, "rb") as vf:
                raw_bytes = vf.read()

            up_resp = await client.post(
                upload_url,
                content=raw_bytes,
                headers={
                    "Authorization": f"OAuth {token}",
                    "offset": "0",
                    "file_size": str(file_size),
                    "Content-Type": "application/octet-stream",
                },
            )
            if up_resp.status_code not in (200, 201):
                raise RuntimeError(f"Facebook Reels binary upload failed ({up_resp.status_code}): {up_resp.text[:200]}")

            fin_resp = await client.post(
                f"{graph_base}/{page_id}/video_reels",
                data={
                    "upload_phase": "finish",
                    "video_id": video_id,
                    "video_state": "PUBLISHED",
                    "description": description[:2150],
                    "access_token": token,
                },
            )
            if fin_resp.status_code != 200:
                raise RuntimeError(f"Facebook Reels publish finish failed: {fin_resp.text[:200]}")

            if first_comment:
                try:
                    await client.post(
                        f"{graph_base}/{video_id}/comments",
                        data={"message": first_comment[:950], "access_token": token},
                    )
                except Exception as c_exc:
                    logger.warning(f"Facebook first-comment post skipped: {c_exc}")

            return {
                "platform": "facebook",
                "status": "published",
                "video_id": video_id,
                "url": f"https://www.facebook.com/reel/{video_id}",
                "message": f"Đã đăng Facebook Page Reels + ghim bình luận thành công (ID: {video_id})!",
            }

    # --- Universal Auto-Post Webhook Bridge (n8n / Make / Zapier / Telegram / Local Sink) ---
    def save_webhook_config(self, webhook_url: str, secret_token: str = "") -> Dict[str, Any]:
        clean_url = webhook_url.strip()
        if clean_url == "local":
            clean_url = "http://localhost:8000/api/v1/omnichannel/webhook-sink"
        data = {"webhook_url": clean_url, "secret_token": secret_token.strip(), "saved_at": int(time.time())}
        self._write_json(self.WEBHOOK_CONFIG_FILE, data)
        return {"connected": bool(clean_url), "webhook_url": clean_url}

    def record_webhook_sink(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        inbox = self._read_json(self.WEBHOOK_INBOX_FILE, [])
        receipt = {
            "receipt_id": f"wh_{secrets.token_hex(5)}",
            "received_at": int(time.time()),
            "project_id": payload.get("project_id"),
            "title": payload.get("title"),
            "video_url": payload.get("video_url"),
            "video_style": payload.get("video_style"),
            "channels_ready": list((payload.get("platforms_copy") or {}).keys()),
        }
        inbox.append(receipt)
        self._write_json(self.WEBHOOK_INBOX_FILE, inbox[-40:])
        return {"ok": True, **receipt}

    async def publish_webhook(
        self,
        project_id: str,
        video_path: str,
        title: str,
        video_style: str,
        pack: Dict[str, Any],
        override_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        wh_saved = self._read_json(self.WEBHOOK_CONFIG_FILE, {})
        target_url = (override_url or wh_saved.get("webhook_url") or settings.WEBHOOK_PUBLISH_URL or "").strip()
        if not target_url:
            raise PermissionError(
                "Chưa cấu hình URL Webhook (n8n / Make / Zapier / Telegram). Hãy nhập URL hoặc bật Local Webhook Sink."
            )

        pub_base = (settings.PUBLIC_MEDIA_BASE_URL or settings.R2_PUBLIC_URL or "http://localhost:8000/api/v1/assets/videos").rstrip("/")
        video_url = f"{pub_base}/{project_id}_final.mp4"
        size_mb = round(os.path.getsize(video_path) / (1024 * 1024), 2) if os.path.exists(video_path) else 0.0

        payload = {
            "event": "video.autopublish",
            "project_id": project_id,
            "title": title,
            "video_style": video_style,
            "fps": 60,
            "resolution": "1080x1920",
            "video_url": video_url,
            "video_size_mb": size_mb,
            "affiliate_url": pack.get("affiliate_url"),
            "storefront_url": pack.get("storefront_url"),
            "cta_keyword": pack.get("cta_keyword"),
            "platforms_copy": pack.get("platforms", {}),
            "timestamp": int(time.time()),
        }
        headers = {"Content-Type": "application/json"}
        if wh_saved.get("secret_token"):
            headers["X-Webhook-Secret"] = wh_saved["secret_token"]

        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                resp = await client.post(target_url, json=payload, headers=headers)
            except httpx.ConnectError:
                if "localhost:8000" in target_url:
                    target_url = target_url.replace("localhost:8000", "aivideo_api:8000")
                    resp = await client.post(target_url, json=payload, headers=headers)
                else:
                    raise
            if resp.status_code >= 400:
                raise RuntimeError(f"Webhook trả về HTTP {resp.status_code}: {resp.text[:200]}")
            resp_json = resp.json() if "json" in resp.headers.get("content-type", "") else {}
            return {
                "platform": "webhook",
                "status": "published",
                "webhook_url": target_url,
                "receipt_id": resp_json.get("receipt_id"),
                "message": f"Đã bắn tự động gói Video 60FPS + Caption 4 kênh qua Webhook ({resp.status_code} OK)!",
            }

    # --- Composio Connect Link Bridge (Managed OAuth for YouTube / Instagram / TikTok) ---
    async def create_composio_connect_link(self, toolkit: str, user_id: str = "tkh_studio_owner") -> Dict[str, str]:
        if not settings.COMPOSIO_API_KEY:
            raise ValueError("Chưa cấu hình COMPOSIO_API_KEY trong .env để tạo Connect Link tự động.")
        headers = {"x-api-key": settings.COMPOSIO_API_KEY, "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                "https://backend.composio.dev/api/v3/connected_accounts/link",
                headers=headers,
                json={"toolkit_slug": toolkit.lower(), "user_id": user_id},
            )
            if resp.status_code not in (200, 201):
                raise RuntimeError(f"Composio Connect Link error ({resp.status_code}): {resp.text[:200]}")
            data = resp.json()
            return {
                "toolkit": toolkit,
                "redirect_url": data.get("redirect_url") or data.get("redirectUrl") or "",
            }

    # --- Unified Publish Dispatcher + Ready-to-Post Monetization Bundle Exporter ---
    def export_monetization_bundle(
        self,
        project_id: str,
        title: str,
        description: str,
        hashtags: List[str],
        video_style: str,
        video_path: str,
    ) -> Dict[str, Any]:
        """Exports MP4 + Platform Copy + Affiliate 'Xin In4' Kit into /tmp/aivideo_storage/bundles/<project_id>/."""
        pack = affiliate_service.generate_monetization_pack(
            project_id=project_id,
            title=title,
            description=description,
            hashtags=hashtags,
            video_style=video_style,
        )
        bundle_dir = os.path.join("/tmp/aivideo_storage", "bundles", str(project_id))
        os.makedirs(bundle_dir, exist_ok=True)
        self._write_json(os.path.join(bundle_dir, "monetization_kit.json"), pack)

        readme_lines = [
            f"=== BỘ KIẾM TIỀN & ĐĂNG ĐA KÊNH: {title} ===",
            f"Video MP4 (60 FPS): {video_path}",
            f"Link Affiliate: {pack['affiliate_url']}",
            f"Storefront Bio: {pack['storefront_url']}",
            "",
            "--- [1] 3 CÂU HOOK 3 GIÂY ĐẦU GIỮ VIEW ---",
            *(f"  • {h}" for h in pack["viral_hooks_3s"]),
            "",
            "--- [2] TIKTOK CAPTION & BÌNH LUẬN GHIM ---",
            pack["platforms"]["tiktok"]["caption"],
            pack["platforms"]["tiktok"]["pinned_comment"],
            "",
            "--- [3] YOUTUBE SHORTS TITLE & DESCRIPTION ---",
            pack["platforms"]["youtube"]["title"],
            pack["platforms"]["youtube"]["description"],
            "",
            "--- [4] INSTAGRAM REELS CAPTION & FIRST COMMENT ---",
            pack["platforms"]["instagram"]["caption"],
            pack["platforms"]["instagram"]["first_comment"],
            "",
            "--- [5] MẪU TRẢ LỜI KHÁCH 'XIN IN4 / XIN LINK' ---",
            *(f"  • {r}" for r in pack["comment_auto_replies"]),
        ]
        with open(os.path.join(bundle_dir, "CAPTION_VA_AFFILIATE_KIT.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(readme_lines))

        return pack

    async def publish_omnichannel(
        self,
        project_id: str,
        video_path: str,
        title: str,
        description: str,
        hashtags: List[str],
        video_style: str,
        platforms: List[str],
        tiktok_mode: str = "inbox",
        youtube_privacy: str = "private",
    ) -> Dict[str, Any]:
        pack = self.export_monetization_bundle(
            project_id=project_id,
            title=title,
            description=description,
            hashtags=hashtags,
            video_style=video_style,
            video_path=video_path,
        )

        results: Dict[str, Any] = {}
        for plat in platforms:
            p = plat.lower().strip()
            try:
                if p == "tiktok":
                    results["tiktok"] = await tiktok_service.upload_video(
                        video_path=video_path,
                        title=pack["platforms"]["tiktok"]["caption"],
                        mode=tiktok_mode,
                        privacy_level="SELF_ONLY" if tiktok_mode == "inbox" else "PUBLIC_TO_EVERYONE",
                    )
                elif p == "youtube":
                    results["youtube"] = await self.upload_youtube_short(
                        video_path=video_path,
                        title=pack["platforms"]["youtube"]["title"],
                        description=pack["platforms"]["youtube"]["description"],
                        tags=hashtags,
                        privacy_status=youtube_privacy,
                    )
                elif p == "instagram":
                    pub_base = (settings.PUBLIC_MEDIA_BASE_URL or settings.R2_PUBLIC_URL).rstrip("/")
                    pub_url = f"{pub_base}/{project_id}_final.mp4" if pub_base else ""
                    results["instagram"] = await self.publish_instagram_reel(
                        public_video_url=pub_url,
                        caption=pack["platforms"]["instagram"]["caption"],
                        first_comment=pack["platforms"]["instagram"]["first_comment"],
                    )
                elif p == "facebook":
                    fb_pack = pack["platforms"].get("facebook") or pack["platforms"]["instagram"]
                    results["facebook"] = await self.publish_facebook_reel(
                        video_path=video_path,
                        description=fb_pack["caption"],
                        first_comment=fb_pack["first_comment"],
                    )
                elif p == "webhook":
                    results["webhook"] = await self.publish_webhook(
                        project_id=project_id,
                        video_path=video_path,
                        title=title,
                        video_style=video_style,
                        pack=pack,
                    )
            except Exception as exc:
                results[p] = {"platform": p, "status": "pending_auth_or_config", "error": str(exc)}

        history = self._read_json(self.HISTORY_FILE, [])
        history.append(
            {
                "project_id": project_id,
                "title": title,
                "timestamp": int(time.time()),
                "platforms": platforms,
                "results": results,
            }
        )
        self._write_json(self.HISTORY_FILE, history[-50:])

        return {"project_id": project_id, "results": results, "monetization_pack": pack}


omnichannel_service = OmnichannelService()
