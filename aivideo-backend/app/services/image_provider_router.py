import asyncio
import base64
import io
import json
import logging
import os
import time
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

import httpx
from PIL import Image, ImageFilter, ImageOps

from app.core.config import settings

logger = logging.getLogger(__name__)

ICT_TZ = timezone(timedelta(hours=7))


class QuotaExceededError(RuntimeError):
    """Raised when an image provider hits HTTP 429 / daily quota / neuron limit."""


class ImageProviderRouter:
    """Multi-provider AI image router with 07:00 ICT quota cooldown, circuit breaker, backoff retry, and seed locking."""

    DEFAULT_STATE_FILE = "/tmp/aivideo_storage/image_router_state.json"
    CIRCUIT_FAILURE_THRESHOLD = 3
    CIRCUIT_COOLDOWN_SECONDS = 300  # 5 minutes for transient 5xx/network failures

    def __init__(
        self,
        priority_chain: Optional[List[str]] = None,
        state_file: str = DEFAULT_STATE_FILE,
    ):
        raw_chain = priority_chain or [
            p.strip().lower()
            for p in (settings.IMAGE_PROVIDER_PRIORITY or "gemini_image,cloudflare_workers_ai,siliconflow,together,fal,pollinations").split(",")
            if p.strip()
        ]
        self.priority_chain: List[str] = raw_chain
        self.state_file = state_file
        self.timeout = httpx.Timeout(60.0, connect=10.0)
        self._state: Dict[str, Dict[str, Any]] = self._load_state()
        self._provider_handlers: Dict[str, Callable] = {
            "gemini_image": self._call_gemini_image,
            "cloudflare_workers_ai": self._call_cloudflare_workers_ai,
            "siliconflow": self._call_siliconflow,
            "together": self._call_together,
            "fal": self._call_fal,
            "pollinations": self._call_pollinations,
        }

    # --- Persistent Cooldown & Circuit-Breaker State ---
    @staticmethod
    def next_0700_ict_timestamp(now_utc: Optional[datetime] = None) -> float:
        """Computes the exact Unix timestamp for the next 07:00 ICT (UTC+7) quota reset."""
        now_ict = (now_utc or datetime.now(timezone.utc)).astimezone(ICT_TZ)
        reset_ict = now_ict.replace(hour=7, minute=0, second=0, microsecond=0)
        if now_ict >= reset_ict:
            reset_ict += timedelta(days=1)
        return reset_ict.timestamp()

    def _load_state(self) -> Dict[str, Dict[str, Any]]:
        if not os.path.exists(self.state_file):
            return {}
        try:
            with open(self.state_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_state(self) -> None:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.state_file)), exist_ok=True)
            tmp_path = f"{self.state_file}.{uuid.uuid4().hex[:6]}.tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(self._state, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.state_file)
        except Exception as exc:
            logger.warning(f"Failed persisting ImageProviderRouter state: {exc}")

    def is_provider_available(self, provider: str, now_ts: Optional[float] = None) -> bool:
        now = now_ts if now_ts is not None else time.time()
        entry = self._state.get(provider, {})
        cooldown_until = float(entry.get("cooldown_until", 0.0) or 0.0)
        if cooldown_until > now:
            return False
        circuit_until = float(entry.get("circuit_open_until", 0.0) or 0.0)
        if circuit_until > now:
            return False
        return True

    def mark_quota_cooldown(self, provider: str, reason: str = "HTTP 429 / quota exceeded", now_utc: Optional[datetime] = None) -> float:
        reset_ts = self.next_0700_ict_timestamp(now_utc=now_utc)
        reset_str = datetime.fromtimestamp(reset_ts, tz=ICT_TZ).strftime("%Y-%m-%d %H:%M ICT")
        self._state[provider] = {
            "cooldown_until": reset_ts,
            "cooldown_until_ict": reset_str,
            "reason": reason[:200],
            "consecutive_failures": 0,
            "circuit_open_until": 0.0,
            "updated_at": int(time.time()),
        }
        self._save_state()
        logger.warning(f"ImageProviderRouter: '{provider}' hit quota ({reason}); cooled down until {reset_str}")
        return reset_ts

    def record_transient_failure(self, provider: str, reason: str) -> None:
        entry = dict(self._state.get(provider, {}))
        fails = int(entry.get("consecutive_failures", 0)) + 1
        entry["consecutive_failures"] = fails
        entry["last_error"] = reason[:200]
        entry["updated_at"] = int(time.time())
        if fails >= self.CIRCUIT_FAILURE_THRESHOLD:
            entry["circuit_open_until"] = time.time() + self.CIRCUIT_COOLDOWN_SECONDS
            logger.warning(
                f"ImageProviderRouter: circuit OPEN for '{provider}' ({fails} failures) for {self.CIRCUIT_COOLDOWN_SECONDS}s"
            )
        self._state[provider] = entry
        self._save_state()

    def record_success(self, provider: str) -> None:
        entry = dict(self._state.get(provider, {}))
        if entry.get("consecutive_failures") or entry.get("circuit_open_until"):
            entry["consecutive_failures"] = 0
            entry["circuit_open_until"] = 0.0
            entry["updated_at"] = int(time.time())
            self._state[provider] = entry
            self._save_state()

    def _is_provider_configured(self, provider: str) -> bool:
        if provider == "gemini_image":
            return bool(settings.GEMINI_API_KEY)
        if provider == "cloudflare_workers_ai":
            return bool(settings.CLOUDFLARE_ACCOUNT_ID and settings.CLOUDFLARE_API_TOKEN)
        if provider == "siliconflow":
            return bool(settings.SILICONFLOW_API_KEY)
        if provider == "together":
            return bool(settings.TOGETHER_API_KEY)
        if provider == "fal":
            return bool(settings.FAL_KEY)
        if provider == "pollinations":
            return True  # Keyless free backup
        return False

    def get_status(self) -> Dict[str, Any]:
        now = time.time()
        self._state = self._load_state()
        providers_info = []
        for p in self.priority_chain:
            entry = self._state.get(p, {})
            cd_until = float(entry.get("cooldown_until", 0.0) or 0.0)
            cb_until = float(entry.get("circuit_open_until", 0.0) or 0.0)
            configured = self._is_provider_configured(p)
            if not configured:
                state_lbl = "unconfigured"
            elif cd_until > now:
                state_lbl = "quota_cooldown"
            elif cb_until > now:
                state_lbl = "circuit_open"
            else:
                state_lbl = "ready"
            providers_info.append(
                {
                    "provider": p,
                    "configured": configured,
                    "state": state_lbl,
                    "cooldown_until_ict": entry.get("cooldown_until_ict") if cd_until > now else None,
                    "consecutive_failures": int(entry.get("consecutive_failures", 0)),
                    "last_error": entry.get("reason") or entry.get("last_error"),
                }
            )
        return {"priority_chain": self.priority_chain, "providers": providers_info}

    # --- Helpers for saving native 9:16 master + oversampled _raw.jpg ---
    @staticmethod
    def _save_full_bleed_assets(
        raw_bytes: bytes, width: int, height: int, image_uuid: uuid.UUID
    ) -> str:
        pil_img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        storage_dir = "/tmp/aivideo_storage"
        os.makedirs(storage_dir, exist_ok=True)

        over_w, over_h = int(width * 1.08), int(height * 1.08)
        oversampled = ImageOps.fit(pil_img, (over_w, over_h), method=Image.Resampling.LANCZOS).filter(
            ImageFilter.UnsharpMask(radius=1.1, percent=60, threshold=3)
        )
        oversampled.save(os.path.join(storage_dir, f"{image_uuid}_raw.jpg"), format="JPEG", quality=94)

        fitted = ImageOps.fit(pil_img, (width, height), method=Image.Resampling.LANCZOS).filter(
            ImageFilter.UnsharpMask(radius=1.1, percent=55, threshold=3)
        )
        fitted.save(os.path.join(storage_dir, f"{image_uuid}.jpg"), format="JPEG", quality=94)
        return settings.asset_url(f"/api/v1/assets/images/{image_uuid}.jpg")

    @staticmethod
    def _is_quota_response(status_code: int, body_text: str) -> bool:
        if status_code == 429:
            return True
        low = (body_text or "").lower()
        return any(k in low for k in ("quota", "neurons", "rate limit", "daily free allocation", "limit exceeded"))

    @staticmethod
    def _encode_reference_data_uri(reference_image_path: Optional[str]) -> Optional[str]:
        if not reference_image_path or not os.path.exists(reference_image_path):
            return None
        try:
            with open(reference_image_path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
        except Exception:
            return None

    # --- Concrete Provider Adapters ---
    async def _call_gemini_image(
        self,
        prompt: str,
        width: int,
        height: int,
        image_uuid: uuid.UUID,
        scene_id: Optional[int],
        seed: Optional[int],
        reference_image_path: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """Generates studio-grade 9:16 cinema art via Gemini 3.1 Image / Nano Banana (Interactions API) with reference lock."""
        if not settings.GEMINI_API_KEY:
            return None

        aspect_ratio = "9:16" if height > width else ("16:9" if width > height else "1:1")
        url = "https://generativelanguage.googleapis.com/v1beta/interactions"
        headers = {
            "x-goog-api-key": settings.GEMINI_API_KEY,
            "Content-Type": "application/json",
        }
        models = ("gemini-3.1-flash-image", "gemini-3.1-flash-lite-image")

        # Attach Scene-1 anchor image for true multimodal character consistency when provided
        input_payload: Any = prompt[:2000]
        if reference_image_path and os.path.exists(reference_image_path):
            try:
                with open(reference_image_path, "rb") as f:
                    ref_b64 = base64.b64encode(f.read()).decode("ascii")
                input_payload = [
                    {"type": "image", "mime_type": "image/jpeg", "data": ref_b64},
                    {
                        "type": "text",
                        "text": (
                            "Keep the EXACT same protagonist face, hairstyle, age, and outfit from the reference image. "
                            f"New scene: {prompt[:1800]}"
                        ),
                    },
                ]
            except Exception:
                input_payload = prompt[:2000]

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for model_slug in models:
                payload = {
                    "model": model_slug,
                    "input": input_payload,
                    "response_format": {
                        "type": "image",
                        "aspect_ratio": aspect_ratio,
                        "image_size": "2K",
                    },
                }
                resp = await client.post(url, headers=headers, json=payload)
                if self._is_quota_response(resp.status_code, resp.text):
                    raise QuotaExceededError(f"Gemini {model_slug} HTTP {resp.status_code}: {resp.text[:160]}")
                if resp.status_code >= 400:
                    continue
                data = resp.json()
                img_blocks = [
                    it
                    for st in data.get("steps", [])
                    if st.get("type") == "model_output"
                    for it in st.get("content", [])
                    if it.get("type") == "image" and it.get("data")
                ]
                if not img_blocks:
                    continue
                raw_bytes = base64.b64decode(img_blocks[-1]["data"])
                local_url = self._save_full_bleed_assets(raw_bytes, width, height, image_uuid)
                return {"image_url": local_url, "provider": model_slug, "image_bytes": raw_bytes}
        return None

    async def _call_cloudflare_workers_ai(
        self,
        prompt: str,
        width: int,
        height: int,
        image_uuid: uuid.UUID,
        scene_id: Optional[int],
        seed: Optional[int],
        reference_image_path: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        if not (settings.CLOUDFLARE_ACCOUNT_ID and settings.CLOUDFLARE_API_TOKEN):
            return None
        gen_w, gen_h = (768, 1344) if height > width else ((1344, 768) if width > height else (1024, 1024))
        headers = {"Authorization": f"Bearer {settings.CLOUDFLARE_API_TOKEN}", "Content-Type": "application/json"}
        models = ["@cf/leonardo/phoenix-1.0", "@cf/leonardo/lucid-origin", "@cf/black-forest-labs/flux-1-schnell"]

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for slug in models:
                url = f"https://api.cloudflare.com/client/v4/accounts/{settings.CLOUDFLARE_ACCOUNT_ID}/ai/run/{slug}"
                payload: Dict[str, Any] = {"prompt": prompt[:1800]}
                if "flux-1-schnell" not in slug:
                    payload.update({"width": gen_w, "height": gen_h, "num_steps": 28, "guidance": 6.0})
                if seed is not None:
                    payload["seed"] = int(seed) % 2147483647

                resp = await client.post(url, headers=headers, json=payload)
                if self._is_quota_response(resp.status_code, resp.text):
                    raise QuotaExceededError(f"Cloudflare {slug} HTTP {resp.status_code}: {resp.text[:160]}")
                if resp.status_code >= 400:
                    continue

                ct = resp.headers.get("content-type", "").lower()
                if "image" in ct and len(resp.content) > 2000:
                    raw_bytes = resp.content
                else:
                    b64_img = resp.json().get("result", {}).get("image")
                    if not b64_img:
                        continue
                    raw_bytes = base64.b64decode(b64_img)

                local_url = self._save_full_bleed_assets(raw_bytes, width, height, image_uuid)
                prov_name = "leonardo_phoenix" if "phoenix" in slug else ("leonardo_lucid" if "lucid" in slug else "cloudflare_flux")
                return {"image_url": local_url, "provider": prov_name, "image_bytes": raw_bytes}
        return None

    async def _call_siliconflow(
        self,
        prompt: str,
        width: int,
        height: int,
        image_uuid: uuid.UUID,
        scene_id: Optional[int],
        seed: Optional[int],
        reference_image_path: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        if not settings.SILICONFLOW_API_KEY:
            return None
        image_size = "768x1344" if height > width else ("1344x768" if width > height else "1024x1024")
        headers = {"Authorization": f"Bearer {settings.SILICONFLOW_API_KEY}", "Content-Type": "application/json"}
        payload: Dict[str, Any] = {
            "model": "black-forest-labs/FLUX.1-schnell",
            "prompt": prompt[:1800],
            "image_size": image_size,
            "num_inference_steps": 20,
        }
        if seed is not None:
            payload["seed"] = int(seed) % 2147483647
        ref_uri = self._encode_reference_data_uri(reference_image_path)
        if ref_uri:
            payload["image"] = ref_uri

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post("https://api.siliconflow.cn/v1/images/generations", headers=headers, json=payload)
            if self._is_quota_response(resp.status_code, resp.text):
                raise QuotaExceededError(f"SiliconFlow HTTP {resp.status_code}: {resp.text[:160]}")
            resp.raise_for_status()
            img_list = resp.json().get("images") or resp.json().get("data") or []
            img_url = img_list[0].get("url") if img_list else None
            if not img_url:
                return None
            dl = await client.get(img_url, follow_redirects=True)
            dl.raise_for_status()
            local_url = self._save_full_bleed_assets(dl.content, width, height, image_uuid)
            return {"image_url": local_url, "provider": "siliconflow", "image_bytes": dl.content}

    async def _call_together(
        self,
        prompt: str,
        width: int,
        height: int,
        image_uuid: uuid.UUID,
        scene_id: Optional[int],
        seed: Optional[int],
        reference_image_path: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        if not settings.TOGETHER_API_KEY:
            return None
        gen_w, gen_h = (768, 1344) if height > width else ((1344, 768) if width > height else (1024, 1024))
        headers = {"Authorization": f"Bearer {settings.TOGETHER_API_KEY}", "Content-Type": "application/json"}
        payload: Dict[str, Any] = {
            "model": "black-forest-labs/FLUX.1-schnell",
            "prompt": prompt[:1800],
            "width": gen_w,
            "height": gen_h,
            "steps": 4,
            "n": 1,
            "response_format": "b64_json",
        }
        if seed is not None:
            payload["seed"] = int(seed) % 2147483647

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post("https://api.together.xyz/v1/images/generations", headers=headers, json=payload)
            if self._is_quota_response(resp.status_code, resp.text):
                raise QuotaExceededError(f"Together AI HTTP {resp.status_code}: {resp.text[:160]}")
            resp.raise_for_status()
            b64_img = (resp.json().get("data") or [{}])[0].get("b64_json")
            if not b64_img:
                return None
            raw_bytes = base64.b64decode(b64_img)
            local_url = self._save_full_bleed_assets(raw_bytes, width, height, image_uuid)
            return {"image_url": local_url, "provider": "together", "image_bytes": raw_bytes}

    async def _call_fal(
        self,
        prompt: str,
        width: int,
        height: int,
        image_uuid: uuid.UUID,
        scene_id: Optional[int],
        seed: Optional[int],
        reference_image_path: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        if not settings.FAL_KEY:
            return None
        headers = {"Authorization": f"Key {settings.FAL_KEY}", "Content-Type": "application/json"}
        image_size = "portrait_16_9" if height > width else ("landscape_16_9" if width > height else "square_hd")
        payload: Dict[str, Any] = {"prompt": prompt[:1800], "image_size": image_size, "num_images": 1}
        if seed is not None:
            payload["seed"] = int(seed) % 2147483647
        ref_uri = self._encode_reference_data_uri(reference_image_path)
        if ref_uri:
            payload["image_url"] = ref_uri

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post("https://fal.run/fal-ai/flux/schnell", headers=headers, json=payload)
            if self._is_quota_response(resp.status_code, resp.text):
                raise QuotaExceededError(f"fal.ai HTTP {resp.status_code}: {resp.text[:160]}")
            resp.raise_for_status()
            images = resp.json().get("images") or []
            img_url = images[0].get("url") if images else None
            if not img_url:
                return None
            dl = await client.get(img_url, follow_redirects=True)
            dl.raise_for_status()
            local_url = self._save_full_bleed_assets(dl.content, width, height, image_uuid)
            return {"image_url": local_url, "provider": "fal", "image_bytes": dl.content}

    async def _call_pollinations(
        self,
        prompt: str,
        width: int,
        height: int,
        image_uuid: uuid.UUID,
        scene_id: Optional[int],
        seed: Optional[int],
        reference_image_path: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        encoded_prompt = urllib.parse.quote(prompt[:900])
        locked_seed = int(seed) % 1000000 if seed is not None else (abs(hash(f"{prompt}_{image_uuid}")) % 1000000)
        gen_w, gen_h = (768, 1344) if height > width else ((1344, 768) if width > height else (1024, 1024))
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for model_name in ("flux", "turbo"):
                url = (
                    f"https://image.pollinations.ai/prompt/{encoded_prompt}"
                    f"?width={gen_w}&height={gen_h}&model={model_name}&nologo=true&seed={locked_seed}"
                )
                resp = await client.get(url, follow_redirects=True)
                if resp.status_code == 429:
                    raise QuotaExceededError(f"Pollinations HTTP 429 ({model_name})")
                if resp.status_code == 200 and len(resp.content) > 2000 and "image" in resp.headers.get("content-type", "").lower():
                    local_url = self._save_full_bleed_assets(resp.content, width, height, image_uuid)
                    return {"image_url": local_url, "provider": f"pollinations_{model_name}", "image_bytes": resp.content}
        return None

    # --- Main Routed Execution with Cooldown, Circuit-Breaker, and Exponential Backoff ---
    async def generate_image(
        self,
        prompt: str,
        width: int,
        height: int,
        image_uuid: uuid.UUID,
        scene_id: Optional[int] = None,
        seed: Optional[int] = None,
        reference_image_path: Optional[str] = None,
        max_retries_per_provider: int = 2,
    ) -> Optional[Dict[str, Any]]:
        """Tries each configured & healthy provider in priority order with backoff retry & automatic quota failover."""
        self._state = self._load_state()
        backoffs = [0.7, 1.6, 3.0]

        for provider in self.priority_chain:
            handler = self._provider_handlers.get(provider)
            if not handler:
                continue
            if not self._is_provider_configured(provider):
                continue
            if not self.is_provider_available(provider):
                logger.info(f"ImageProviderRouter: skipping '{provider}' (cooldown/circuit active)")
                continue

            for attempt in range(max_retries_per_provider):
                try:
                    res = await handler(
                        prompt=prompt,
                        width=width,
                        height=height,
                        image_uuid=image_uuid,
                        scene_id=scene_id,
                        seed=seed,
                        reference_image_path=reference_image_path,
                    )
                    if res:
                        self.record_success(provider)
                        return res
                    # Empty response -> treat as transient error and retry/fallback
                    raise RuntimeError(f"{provider} returned empty image payload")
                except QuotaExceededError as q_exc:
                    self.mark_quota_cooldown(provider, str(q_exc))
                    break  # Fail over immediately to next provider without wasting retries!
                except Exception as exc:
                    err_txt = str(exc)
                    if self._is_quota_response(0, err_txt):
                        self.mark_quota_cooldown(provider, err_txt)
                        break
                    self.record_transient_failure(provider, err_txt)
                    if attempt + 1 < max_retries_per_provider and self.is_provider_available(provider):
                        await asyncio.sleep(backoffs[min(attempt, len(backoffs) - 1)])
                        continue
                    logger.warning(f"ImageProviderRouter: '{provider}' exhausted retries ({err_txt}); failing over...")
                    break
        return None


image_provider_router = ImageProviderRouter()
