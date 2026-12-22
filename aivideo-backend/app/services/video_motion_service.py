import asyncio
import base64
import json
import logging
import os
import time
from typing import Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class VideoMotionService:
    """Multi-Provider AI Image-to-Video (I2V) Engine for real character action & interaction.

    Routing Tiers:
      0. Google Gemini Omni 1.2 Flash (`gemini-omni-1.2-flash` Interactions API, first-frame-to-video, paid tier)
      1. SiliconFlow Cloud API (`Wan-AI/Wan2.1-I2V-14B-720P-Turbo`) if SILICONFLOW_API_KEY is set
      2. fal.ai Cloud API (`fal-ai/wan-i2v`) if FAL_KEY is set
      3. Free HuggingFace ZeroGPU Dual-Cluster (`Wan 2.2 I2V Lightning` + `Lightricks LTX-Video Distilled`)
    """

    WAN22_SPACE = "https://saravutw-wan2-2-i2v-lightning-4-8step-custom.hf.space"
    LTX_SPACE = "https://lightricks-ltx-video-distilled.hf.space"

    def __init__(self):
        self.gemini_key = settings.GEMINI_API_KEY
        self.fal_key = settings.FAL_KEY
        self.siliconflow_key = settings.SILICONFLOW_API_KEY
        self.hf_token = settings.HF_TOKEN
        self._gemini_omni_cooldown_until = 0.0

    def _hf_headers(self) -> dict[str, str]:
        if self.hf_token and len(self.hf_token.strip()) > 8:
            return {"Authorization": f"Bearer {self.hf_token.strip()}"}
        return {}

    async def animate_scene_image(
        self,
        image_path: str,
        action_prompt: str,
        output_mp4_path: str,
        scene_id: int = 1,
        duration_seconds: float = 3.8,
    ) -> Optional[str]:
        """Generates a real animated MP4 clip from a keyframe image + character action prompt."""
        if not os.path.exists(image_path):
            return None

        os.makedirs(os.path.dirname(os.path.abspath(output_mp4_path)), exist_ok=True)
        clean_action = (
            f"{action_prompt.strip()}, expressive character movement, natural body gestures, "
            "dynamic interaction, smooth cinematic animation, high quality"
        )

        # 0. Premier Tier: Google Gemini Omni 1.2 Flash (true 9:16 first-frame-to-video!)
        if self.gemini_key and time.time() >= self._gemini_omni_cooldown_until:
            try:
                res = await self._call_gemini_omni_i2v(
                    image_path, clean_action, output_mp4_path, scene_id, duration_seconds
                )
                if res:
                    return res
            except Exception as exc:
                logger.warning(f"Gemini Omni 1.2 Flash I2V scene {scene_id} failed ({exc}); falling back...")

        # 1. Commercial Tier: SiliconFlow Wan I2V
        if self.siliconflow_key:
            try:
                res = await self._call_siliconflow_i2v(image_path, clean_action, output_mp4_path, scene_id)
                if res:
                    return res
            except Exception as exc:
                logger.warning(f"SiliconFlow I2V scene {scene_id} failed ({exc}); falling back...")

        # 2. Commercial Tier: fal.ai Wan I2V
        if self.fal_key:
            try:
                res = await self._call_fal_i2v(image_path, clean_action, output_mp4_path, scene_id)
                if res:
                    return res
            except Exception as exc:
                logger.warning(f"fal.ai I2V scene {scene_id} failed ({exc}); falling back...")

        # 3. Free ZeroGPU Sequential Quota-Refund Pipeline:
        # LTX-Video Distilled uses only ~7 GPU-seconds/clip (refunding unused reservation immediately),
        # with Wan 2.2 Lightning as secondary fallback!
        providers = [
            ("ltx_zerogpu", self._call_ltx_zerogpu),
            ("wan22_zerogpu", self._call_wan22_zerogpu),
        ]

        for prov_name, fn in providers:
            try:
                res = await fn(image_path, clean_action, output_mp4_path, scene_id, duration_seconds)
                if res and os.path.exists(res) and os.path.getsize(res) > 15000:
                    logger.info(f"Generated real I2V action clip ({prov_name}) for scene {scene_id} -> {res}")
                    # Brief pause lets ZeroGPU settle unused GPU-second refund before next scene!
                    await asyncio.sleep(1.3)
                    return res
            except Exception as exc:
                logger.warning(f"ZeroGPU I2V ({prov_name}) scene {scene_id} failed ({exc}); trying backup cluster...")
                await asyncio.sleep(1.0)

        return None

    async def _call_gemini_omni_i2v(
        self,
        image_path: str,
        action_prompt: str,
        output_mp4_path: str,
        scene_id: int,
        duration_seconds: float,
    ) -> Optional[str]:
        """Generates a real 9:16 first-frame-to-video MP4 clip via Gemini Omni 1.2 Flash (Interactions API)."""
        if not self.gemini_key or not os.path.exists(image_path):
            return None

        with open(image_path, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode("ascii")
        ext = os.path.splitext(image_path)[1].lower()
        mime = "image/png" if ext == ".png" else "image/jpeg"

        prompt = (
            "Use this image as the starting frame. In a single continuous unbroken 9:16 vertical cinema shot, "
            f"animate natural realistic motion: {action_prompt}. No dialogue. No text overlays."
        )
        payload = {
            "model": "gemini-omni-1.2-flash",
            "input": [
                {"type": "image", "mime_type": mime, "data": img_b64},
                {"type": "text", "text": prompt},
            ],
        }
        headers = {
            "x-goog-api-key": self.gemini_key,
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=10.0)) as client:
            resp = await client.post(
                "https://generativelanguage.googleapis.com/v1beta/interactions",
                headers=headers,
                json=payload,
            )
            if resp.status_code == 429:
                # Immediately cool down on Free Tier (limit: 0) so remaining scenes never waste latency
                self._gemini_omni_cooldown_until = time.time() + 600.0
                logger.info("Gemini Omni 1.2 Flash rate-limited (HTTP 429); cooling down 10m.")
                return None
            if resp.status_code >= 400:
                logger.warning(f"Gemini Omni 1.2 Flash HTTP {resp.status_code}: {resp.text[:180]}")
                return None

            data = resp.json()
            vid_blocks = [
                it
                for st in data.get("steps", [])
                if st.get("type") == "model_output"
                for it in st.get("content", [])
                if it.get("type") == "video" and it.get("data")
            ]
            if not vid_blocks:
                return None
            raw_mp4 = base64.b64decode(vid_blocks[-1]["data"])
            if len(raw_mp4) < 20000:
                return None
            with open(output_mp4_path, "wb") as f:
                f.write(raw_mp4)
            logger.info(f"Generated Gemini Omni 1.2 Flash real video ({len(raw_mp4)} bytes) for scene {scene_id}")
            return output_mp4_path

    async def _call_ltx_zerogpu(
        self,
        image_path: str,
        action_prompt: str,
        output_mp4_path: str,
        scene_id: int,
        duration_seconds: float,
    ) -> Optional[str]:
        base = self.LTX_SPACE
        hdrs = self._hf_headers()
        clip_dur = 2.6  # Optimal 2.6s (~7 GPU-sec) fits 7-8 real action clips inside free ZeroGPU window!

        async with httpx.AsyncClient(timeout=httpx.Timeout(95.0, connect=10.0), follow_redirects=True) as client:
            with open(image_path, "rb") as f:
                up = await client.post(
                    f"{base}/gradio_api/upload",
                    headers=hdrs,
                    files={"files": (f"scene_{scene_id}.jpg", f, "image/jpeg")},
                )
            up.raise_for_status()
            srv_path = up.json()[0]

            payload = {
                "data": [
                    action_prompt,
                    "worst quality, static, frozen statue, blurry, jittery, distorted, deformed hands, text, watermark",
                    {"path": srv_path, "meta": {"_type": "gradio.FileData"}},
                    None,
                    512,
                    512,
                    "image-to-video",
                    clip_dur,
                    9,
                    42 + scene_id,
                    True,
                    1.0,
                    True,
                ]
            }
            call = await client.post(f"{base}/gradio_api/call/image_to_video", headers=hdrs, json=payload)
            call.raise_for_status()
            eid = call.json()["event_id"]

            video_url = await self._consume_gradio_sse(client, f"{base}/gradio_api/call/image_to_video/{eid}", hdrs)
            if not video_url:
                return None

            dl = await client.get(video_url, headers=hdrs)
            dl.raise_for_status()
            with open(output_mp4_path, "wb") as out_f:
                out_f.write(dl.content)
            return output_mp4_path

    async def _call_wan22_zerogpu(
        self,
        image_path: str,
        action_prompt: str,
        output_mp4_path: str,
        scene_id: int,
        duration_seconds: float,
    ) -> Optional[str]:
        base = self.WAN22_SPACE
        hdrs = self._hf_headers()
        clip_dur = max(3.0, min(4.2, round(duration_seconds, 1)))

        async with httpx.AsyncClient(timeout=httpx.Timeout(115.0, connect=10.0), follow_redirects=True) as client:
            with open(image_path, "rb") as f:
                up = await client.post(
                    f"{base}/gradio_api/upload",
                    headers=hdrs,
                    files={"files": (f"scene_{scene_id}.jpg", f, "image/jpeg")},
                )
            up.raise_for_status()
            srv_path = up.json()[0]

            payload = {
                "data": [
                    {
                        "path": srv_path,
                        "url": f"{base}/gradio_api/file={srv_path}",
                        "orig_name": f"scene_{scene_id}.jpg",
                        "mime_type": "image/jpeg",
                        "meta": {"_type": "gradio.FileData"},
                    },
                    None,
                    action_prompt,
                    4,
                    "blurry, low quality, static, frozen, deformed, watermark, bad anatomy",
                    clip_dur,
                    1.0,
                    1.0,
                    42 + scene_id,
                    True,
                    5,
                    "UniPCMultistep",
                    3.0,
                    16,
                    False,
                    True,
                ]
            }
            call = await client.post(f"{base}/gradio_api/call/generate_video", headers=hdrs, json=payload)
            call.raise_for_status()
            eid = call.json()["event_id"]

            video_url = await self._consume_gradio_sse(client, f"{base}/gradio_api/call/generate_video/{eid}", hdrs)
            if not video_url:
                return None

            dl = await client.get(video_url, headers=hdrs)
            dl.raise_for_status()
            with open(output_mp4_path, "wb") as out_f:
                out_f.write(dl.content)
            return output_mp4_path

    @staticmethod
    async def _consume_gradio_sse(client: httpx.AsyncClient, sse_url: str, headers: dict[str, str]) -> Optional[str]:
        event_type = ""
        async with client.stream("GET", sse_url, headers=headers) as stream:
            async for raw_line in stream.aiter_lines():
                line = raw_line.strip()
                if not line:
                    continue
                if line.startswith("event:"):
                    event_type = line.split(":", 1)[1].strip()
                elif line.startswith("data:"):
                    data_str = line.split(":", 1)[1].strip()
                    if event_type == "error":
                        raise RuntimeError(f"Gradio SSE error: {data_str}")
                    if event_type == "complete" and data_str and data_str != "null":
                        parsed = json.loads(data_str)
                        if isinstance(parsed, list) and parsed:
                            first = parsed[0]
                            if isinstance(first, dict):
                                if "video" in first and isinstance(first["video"], dict):
                                    return first["video"].get("url")
                                return first.get("url")
        return None

    async def _call_fal_i2v(
        self, image_path: str, action_prompt: str, output_mp4_path: str, scene_id: int
    ) -> Optional[str]:
        import base64

        with open(image_path, "rb") as f:
            b64_uri = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("ascii")

        headers = {"Authorization": f"Key {self.fal_key}", "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0), follow_redirects=True) as client:
            resp = await client.post(
                "https://fal.run/fal-ai/wan-i2v",
                headers=headers,
                json={"image_url": b64_uri, "prompt": action_prompt, "num_frames": 81, "frames_per_second": 16},
            )
            resp.raise_for_status()
            v_url = (resp.json().get("video") or {}).get("url")
            if not v_url:
                return None
            dl = await client.get(v_url)
            dl.raise_for_status()
            with open(output_mp4_path, "wb") as out_f:
                out_f.write(dl.content)
            return output_mp4_path

    async def _call_siliconflow_i2v(
        self, image_path: str, action_prompt: str, output_mp4_path: str, scene_id: int
    ) -> Optional[str]:
        import base64

        with open(image_path, "rb") as f:
            b64_uri = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("ascii")

        headers = {"Authorization": f"Bearer {self.siliconflow_key}", "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0), follow_redirects=True) as client:
            sub = await client.post(
                "https://api.siliconflow.com/v1/video/submit",
                headers=headers,
                json={
                    "model": "Wan-AI/Wan2.1-I2V-14B-720P-Turbo",
                    "prompt": action_prompt,
                    "image": b64_uri,
                },
            )
            sub.raise_for_status()
            req_id = sub.json().get("requestId")
            if not req_id:
                return None

            for _ in range(45):
                await asyncio.sleep(3.0)
                st = await client.post(
                    "https://api.siliconflow.com/v1/video/status",
                    headers=headers,
                    json={"requestId": req_id},
                )
                st.raise_for_status()
                body = st.json()
                status_val = body.get("status")
                if status_val == "Succeed":
                    videos = (body.get("results") or {}).get("videos") or []
                    if videos and videos[0].get("url"):
                        dl = await client.get(videos[0]["url"])
                        dl.raise_for_status()
                        with open(output_mp4_path, "wb") as out_f:
                            out_f.write(dl.content)
                        return output_mp4_path
                    return None
                if status_val in ("Failed", "Canceled"):
                    return None
        return None


video_motion_service = VideoMotionService()
