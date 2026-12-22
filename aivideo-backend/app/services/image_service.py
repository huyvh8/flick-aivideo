import asyncio
import logging
import os
import urllib.parse
import uuid
from typing import Any, Dict, List, Optional
import httpx
from pydantic import BaseModel, Field

from app.core.config import settings

logger = logging.getLogger(__name__)


class ImageGenerationResult(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    scene_id: Optional[int] = None
    image_url: str
    width: int
    height: int
    prompt: str
    provider: str = Field(description="flux_1 or leonardo or pollinations_flux or simulated")
    meta_video_id: Optional[int] = None
    image_bytes: Optional[bytes] = Field(default=None, exclude=True)


class ImageService:
    """Asynchronous Image Generation Service (REQ-IMG-01, REQ-IMG-02, REQ-IMG-03).

    Tiers:
    1. Official BFL Flux.1 (if FLUX_API_KEY provided)
    2. Leonardo AI (if LEONARDO_API_KEY provided)
    3. Pollinations Free Flux.1 Engine (100% Free, No key needed, real Flux.1 models)
    4. Simulated fallback placeholder
    """

    FLUX_API_URL = "https://api.bfl.ml/v1/flux-pro-1.1"
    LEONARDO_API_URL = "https://cloud.leonardo.ai/api/rest/v1/generations"

    def __init__(
        self,
        flux_key: Optional[str] = None,
        leonardo_key: Optional[str] = None,
        pixabay_key: Optional[str] = None,
        cf_account_id: Optional[str] = None,
        cf_api_token: Optional[str] = None,
    ):
        self.flux_key = flux_key or settings.FLUX_API_KEY
        self.leonardo_key = leonardo_key or settings.LEONARDO_API_KEY
        self.pixabay_key = pixabay_key or settings.PIXABAY_API_KEY
        self.cf_account_id = cf_account_id or settings.CLOUDFLARE_ACCOUNT_ID
        self.cf_api_token = cf_api_token or settings.CLOUDFLARE_API_TOKEN
        self.flux_timeout = httpx.Timeout(15.0, connect=5.0)
        self.general_timeout = httpx.Timeout(45.0, connect=10.0)

    @staticmethod
    def get_dimensions(aspect_ratio: str) -> tuple[int, int]:
        """Maps aspect ratio string to pixel width and height (REQ-IMG-02)."""
        if aspect_ratio == "16:9":
            return 1920, 1080
        elif aspect_ratio == "1:1":
            return 1080, 1080
        else:  # default "9:16"
            return 1080, 1920

    async def generate_scene_image(
        self,
        prompt: str,
        aspect_ratio: str = "9:16",
        scene_id: Optional[int] = None,
        style_mode: str = "broll",
        broll_query: Optional[str] = None,
        used_video_ids: Optional[set] = None,
        seed: Optional[int] = None,
        reference_image_path: Optional[str] = None,
    ) -> ImageGenerationResult:
        """Generates native 9:16 cinema art via ImageProviderRouter (with 429 cooldown failover) or real HD film footage."""
        from app.services.image_provider_router import image_provider_router

        width, height = self.get_dimensions(aspect_ratio)
        image_uuid = uuid.uuid4()
        is_stock_first_mode = style_mode in ("affiliate_haul",)
        is_cinema_ai_mode = style_mode in (
            "real_cinema", "dark_authority", "book_insight", "stick_explainer", "ghibli_2d", "pixar_3d", "anime_cinematic", "doodle_2d", "docu_cinema"
        )
        is_real_camera_mode = style_mode in ("real_cinema", "affiliate_haul", "dark_authority")
        is_ai_art_mode = style_mode in ("book_insight", "stick_explainer", "ghibli_2d", "pixar_3d", "anime_cinematic", "doodle_2d", "docu_cinema")

        # 0. Lifestyle Haul mode: real camera footage first; all Cinema/Story/Dark-Authority modes use bespoke 9:16 Cinema AI FIRST (never cheesy mismatched Western stock!)
        if is_stock_first_mode and self.pixabay_key:
            try:
                px_vid = await self._call_pixabay_video(
                    broll_query or prompt,
                    width,
                    height,
                    image_uuid,
                    scene_id,
                    used_video_ids=used_video_ids,
                )
                if px_vid:
                    return px_vid
            except Exception as exc:
                logger.warning(f"Pixabay real film footage ({style_mode}, scene {scene_id}) failed: {exc}.")

        # 0.5. Studio Cinema & Animation modes: Multi-Provider Router (Gemini 3.1 Image -> Cloudflare Leonardo Phoenix/Lucid -> SiliconFlow -> Together -> Fal -> Pollinations)
        if is_cinema_ai_mode or is_real_camera_mode:
            try:
                routed = await image_provider_router.generate_image(
                    prompt=prompt,
                    width=width,
                    height=height,
                    image_uuid=image_uuid,
                    scene_id=scene_id,
                    seed=seed,
                    reference_image_path=reference_image_path,
                )
                if routed:
                    return ImageGenerationResult(
                        id=image_uuid,
                        scene_id=scene_id,
                        image_url=routed["image_url"],
                        width=width,
                        height=height,
                        prompt=prompt,
                        provider=routed["provider"],
                        image_bytes=routed.get("image_bytes"),
                    )
            except Exception as exc:
                logger.warning(f"ImageProviderRouter ({style_mode}) fallback error: {exc}")

        # Step 1: Try Primary Provider (Official Flux.1) if key is present
        if self.flux_key:
            try:
                logger.info(f"Attempting Official Flux.1 generation for scene {scene_id}...")
                result = await self._call_flux(prompt, width, height, image_uuid, scene_id)
                if result:
                    return result
            except (httpx.TimeoutException, httpx.HTTPError, Exception) as exc:
                logger.warning(f"Official Flux.1 API failed: {exc}. Trying fallback...")

        # Step 2: Try Fallback Provider (Leonardo AI) if key is present
        if self.leonardo_key:
            try:
                logger.info(f"Attempting Leonardo API generation for scene {scene_id}...")
                result = await self._call_leonardo(prompt, width, height, image_uuid, scene_id)
                if result:
                    return result
            except Exception as exc:
                logger.warning(f"Leonardo API also failed: {exc}.")

        # Step 2.5: Prioritize real HD live-action Video B-roll (Pixabay) ONLY in legacy broll mode
        if not is_ai_art_mode and self.pixabay_key:
            try:
                px_vid = await self._call_pixabay_video(prompt, width, height, image_uuid, scene_id)
                if px_vid:
                    return px_vid
            except Exception as exc:
                logger.warning(f"Pixabay B-roll failed: {exc}. Trying Cloudflare FLUX...")

        if not is_ai_art_mode and self.cf_account_id and self.cf_api_token:
            try:
                cf_res = await self._call_cloudflare_flux(prompt, width, height, image_uuid, scene_id)
                if cf_res:
                    return cf_res
            except Exception as exc:
                logger.warning(f"Cloudflare FLUX.1-schnell failed: {exc}.")

        if not is_ai_art_mode and self.pixabay_key:
            try:
                px_img = await self._call_pixabay_image(prompt, width, height, image_uuid, scene_id)
                if px_img:
                    return px_img
            except Exception as exc:
                logger.warning(f"Pixabay photo fallback failed: {exc}.")

        # Step 3: Try Pollinations Free Flux.1 (100% Free, No key needed, real Flux output)
        try:
            free_flux = await self._call_pollinations_flux(prompt, width, height, image_uuid, scene_id)
            if free_flux:
                return free_flux
        except Exception as exc:
            logger.warning(f"Pollinations Free Flux failed: {exc}. Trying Wikimedia Commons...")

        # Step 4: Try Wikimedia Commons real photo search ONLY in legacy broll mode (never cinema/AI art!)
        if not is_ai_art_mode and not is_real_camera_mode:
            try:
                wiki_img = await self._call_wikimedia_search(prompt, width, height, image_uuid, scene_id)
                if wiki_img:
                    return wiki_img
            except Exception as exc:
                logger.warning(f"Wikimedia Commons search failed: {exc}. Using simulated placeholder.")

        # Step 5: Simulated Generator
        return self._generate_simulated_image(prompt, width, height, image_uuid, scene_id)

    async def _call_pollinations_flux(
        self, prompt: str, width: int, height: int, image_uuid: uuid.UUID, scene_id: Optional[int]
    ) -> Optional[ImageGenerationResult]:
        """Generates high-definition images for free via Pollinations AI (tries flux then turbo)."""
        encoded_prompt = urllib.parse.quote(prompt)
        seed = abs(hash(f"{prompt}_{image_uuid}")) % 1000000

        async with httpx.AsyncClient(timeout=self.general_timeout) as client:
            for model_name in ["flux", "turbo"]:
                pollinations_url = (
                    f"https://image.pollinations.ai/prompt/{encoded_prompt}"
                    f"?width={width}&height={height}&model={model_name}&nologo=true&seed={seed}"
                )
                logger.info(f"Calling Pollinations ({model_name}) for scene {scene_id} ({width}x{height})...")
                resp = await client.get(pollinations_url)
                if resp.status_code == 200 and len(resp.content) > 1000:
                    storage_dir = "/tmp/aivideo_storage"
                    os.makedirs(storage_dir, exist_ok=True)
                    local_path = os.path.join(storage_dir, f"{image_uuid}.jpg")
                    with open(local_path, "wb") as f:
                        f.write(resp.content)

                    image_url = settings.asset_url(f"/api/v1/assets/images/{image_uuid}.jpg")
                    logger.info(f"Pollinations ({model_name}) image saved for scene {scene_id} -> {image_url}")
                    return ImageGenerationResult(
                        id=image_uuid,
                        scene_id=scene_id,
                        image_url=image_url,
                        width=width,
                        height=height,
                        prompt=prompt,
                        provider=f"pollinations_{model_name}",
                        image_bytes=resp.content,
                    )
                elif resp.status_code in (402, 429):
                    logger.warning(f"Pollinations ({model_name}) returned {resp.status_code}, trying next model...")
                    await asyncio.sleep(1.0)
        return None

    @staticmethod
    def _compose_vertical_cinema_preview(pil_img: Any, width: int, height: int) -> Any:
        """Fits AI cinema artwork edge-to-edge onto the full 9:16 canvas with zero letterbox bars."""
        from PIL import Image, ImageFilter, ImageOps

        fitted = ImageOps.fit(pil_img, (width, height), method=Image.Resampling.LANCZOS)
        return fitted.filter(ImageFilter.UnsharpMask(radius=1.1, percent=55, threshold=3))

    async def _call_cloudflare_portrait_cinema(
        self, prompt: str, width: int, height: int, image_uuid: uuid.UUID, scene_id: Optional[int]
    ) -> Optional[ImageGenerationResult]:
        """Generates true native 9:16 full-bleed cinema art via Cloudflare Leonardo Phoenix 1.0 / Lucid Origin."""
        import base64
        import io
        from PIL import Image, ImageFilter, ImageOps

        gen_w, gen_h = (768, 1344) if height > width else ((1344, 768) if width > height else (1024, 1024))
        headers = {
            "Authorization": f"Bearer {self.cf_api_token}",
            "Content-Type": "application/json",
        }
        models = ["@cf/leonardo/phoenix-1.0", "@cf/leonardo/lucid-origin"]

        async with httpx.AsyncClient(timeout=self.general_timeout) as client:
            for model_slug in models:
                url = f"https://api.cloudflare.com/client/v4/accounts/{self.cf_account_id}/ai/run/{model_slug}"
                for attempt in range(2):
                    try:
                        resp = await client.post(
                            url,
                            headers=headers,
                            json={"prompt": prompt[:1800], "width": gen_w, "height": gen_h, "num_steps": 25},
                        )
                        if resp.status_code == 429 and attempt == 0:
                            await asyncio.sleep(2.0)
                            continue
                        if resp.status_code >= 400:
                            break

                        ct = resp.headers.get("content-type", "").lower()
                        if "image" in ct and len(resp.content) > 2000:
                            raw_bytes = resp.content
                        else:
                            b64_img = resp.json().get("result", {}).get("image")
                            if not b64_img:
                                break
                            raw_bytes = base64.b64decode(b64_img)

                        pil_img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
                        storage_dir = "/tmp/aivideo_storage"
                        os.makedirs(storage_dir, exist_ok=True)

                        # Save 1.08x oversampled native 9:16 master so 60fps subpixel camera drift never touches edges
                        over_w, over_h = int(width * 1.08), int(height * 1.08)
                        oversampled = ImageOps.fit(
                            pil_img, (over_w, over_h), method=Image.Resampling.LANCZOS
                        ).filter(ImageFilter.UnsharpMask(radius=1.1, percent=60, threshold=3))
                        raw_path = os.path.join(storage_dir, f"{image_uuid}_raw.jpg")
                        oversampled.save(raw_path, format="JPEG", quality=94)

                        fitted = ImageOps.fit(
                            pil_img, (width, height), method=Image.Resampling.LANCZOS
                        ).filter(ImageFilter.UnsharpMask(radius=1.1, percent=55, threshold=3))
                        local_path = os.path.join(storage_dir, f"{image_uuid}.jpg")
                        fitted.save(local_path, format="JPEG", quality=94)

                        local_url = settings.asset_url(f"/api/v1/assets/images/{image_uuid}.jpg")
                        prov = "leonardo_phoenix" if "phoenix" in model_slug else "leonardo_lucid"
                        logger.info(f"Native 9:16 {prov} ({gen_w}x{gen_h} -> {width}x{height}) saved for scene {scene_id}")
                        return ImageGenerationResult(
                            id=image_uuid,
                            scene_id=scene_id,
                            image_url=local_url,
                            width=width,
                            height=height,
                            prompt=prompt,
                            provider=prov,
                            image_bytes=raw_bytes,
                        )
                    except Exception as exc:
                        logger.warning(f"Cloudflare {model_slug} attempt {attempt + 1} failed: {exc}")
        return None

    async def _call_cloudflare_flux(
        self, prompt: str, width: int, height: int, image_uuid: uuid.UUID, scene_id: Optional[int]
    ) -> Optional[ImageGenerationResult]:
        """Generates sharp AI art via Cloudflare Workers AI (@cf/black-forest-labs/flux-1-schnell)."""
        import base64
        import io
        from PIL import Image

        url = f"https://api.cloudflare.com/client/v4/accounts/{self.cf_account_id}/ai/run/@cf/black-forest-labs/flux-1-schnell"
        headers = {
            "Authorization": f"Bearer {self.cf_api_token}",
            "Content-Type": "application/json",
        }
        logger.info(f"Generating AI image via Cloudflare FLUX.1-schnell for scene {scene_id}...")
        for attempt in range(2):
            async with httpx.AsyncClient(timeout=self.general_timeout) as client:
                resp = await client.post(url, headers=headers, json={"prompt": prompt})
                if resp.status_code == 429 and attempt == 0:
                    await asyncio.sleep(2.0)
                    continue
                resp.raise_for_status()
                data = resp.json()
                b64_img = data.get("result", {}).get("image")
                if not b64_img:
                    return None

                raw_bytes = base64.b64decode(b64_img)
                pil_img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")

                storage_dir = "/tmp/aivideo_storage"
                os.makedirs(storage_dir, exist_ok=True)
                # Save uncropped full 1024x1024 source for 2.5D Cinema Pan/Zoom compositor
                raw_path = os.path.join(storage_dir, f"{image_uuid}_raw.jpg")
                pil_img.save(raw_path, format="JPEG", quality=93)

                fitted = self._compose_vertical_cinema_preview(pil_img, width, height)
                local_path = os.path.join(storage_dir, f"{image_uuid}.jpg")
                fitted.save(local_path, format="JPEG", quality=93)

                local_url = settings.asset_url(f"/api/v1/assets/images/{image_uuid}.jpg")
                logger.info(f"Cloudflare FLUX.1-schnell image saved for scene {scene_id} -> {local_url}")
                return ImageGenerationResult(
                    id=image_uuid,
                    scene_id=scene_id,
                    image_url=local_url,
                    width=width,
                    height=height,
                    prompt=prompt,
                    provider="cloudflare_flux",
                    image_bytes=raw_bytes,
                )
        return None

    async def generate_dark_3d_metaphor_b64(self, metaphor_prompt: str, scene_id: int = 1) -> Optional[str]:
        """Generates a bespoke Dark-Navy 3D isometric financial metaphor via Cloudflare FLUX.1-schnell as a data URI."""
        if not (self.cf_account_id and self.cf_api_token and metaphor_prompt):
            return None

        import base64
        import io
        from PIL import Image

        styled_prompt = (
            f"Minimalist luxury 3D cinema4d isometric financial metaphor object: {metaphor_prompt}. "
            "Matte dark obsidian metal, brushed champagne gold and glowing ruby-coral accents, "
            "single centered sculptural object floating in void on a pure solid pitch-black #050810 background, "
            "dramatic studio rim lighting, clean institutional fintech art direction, "
            "strictly NO text, NO letters, NO numbers, NO labels, NO watermarks."
        )
        url = f"https://api.cloudflare.com/client/v4/accounts/{self.cf_account_id}/ai/run/@cf/black-forest-labs/flux-1-schnell"
        headers = {
            "Authorization": f"Bearer {self.cf_api_token}",
            "Content-Type": "application/json",
        }
        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=8.0)) as client:
                    resp = await client.post(url, headers=headers, json={"prompt": styled_prompt})
                    if resp.status_code == 429 and attempt == 0:
                        await asyncio.sleep(2.0)
                        continue
                    resp.raise_for_status()
                    b64_img = resp.json().get("result", {}).get("image")
                    if not b64_img:
                        return None
                    raw_bytes = base64.b64decode(b64_img)
                    pil_img = Image.open(io.BytesIO(raw_bytes)).convert("RGB").resize((768, 768), Image.Resampling.LANCZOS)
                    out_buf = io.BytesIO()
                    pil_img.save(out_buf, format="JPEG", quality=90)
                    clean_b64 = base64.b64encode(out_buf.getvalue()).decode("ascii")
                    logger.info(f"Generated bespoke 3D metaphor via Cloudflare FLUX for scene {scene_id}")
                    return f"data:image/jpeg;base64,{clean_b64}"
            except Exception as exc:
                logger.warning(f"3D metaphor FLUX generation attempt {attempt + 1} failed (scene {scene_id}): {exc}")
        return None

    @staticmethod
    def _extract_search_queries(prompt: str) -> List[str]:
        """Extracts concise subject queries from a visual prompt, stripping style/Character Bible boilerplate."""
        import re

        cleaned = prompt.strip()
        # Extract the actual scene subject clause if wrapped in Character Bible / style prefix
        frame_match = re.search(r"(?:cinema frame|scene action|frame)\s*:\s*(.+)", cleaned, flags=re.IGNORECASE | re.DOTALL)
        if frame_match:
            cleaned = frame_match.group(1)
        else:
            cleaned = re.sub(r"Locked Character Bible\s*:.*?(?:\.\s|$)", " ", cleaned, flags=re.IGNORECASE | re.DOTALL)

        # Strip trailing lighting / negative-prompt boilerplate
        cleaned = re.split(
            r"(?:strictly\s+NO|cold\s+desaturated|warm\s+golden\s+amber|natural\s+composition|soft\s+cel-shaded)",
            cleaned,
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0]

        stop_words = {
            "cinematic", "dramatic", "shot", "lighting", "photorealistic", "realistic",
            "vertical", "composition", "ultra", "high", "contrast", "sharp", "focus",
            "glowing", "atmosphere", "depth", "field", "vibrant", "colors", "lens", "flare",
            "about", "with", "from", "that", "this", "representing", "future", "details",
            "intricate", "revealing", "macro", "wide", "angle", "soft", "warm", "volumetric",
            "sunlight", "historical", "aspirational", "concluding", "scene", "style", "8k", "4k",
            "35mm", "framing", "shallow", "rim", "mood", "color", "palette", "subject",
            "authentic", "kodak", "vision3", "500t", "live", "action", "indie", "short", "film",
            "cinematography", "natural", "golden", "hour", "practical", "candid", "unposed",
            "organic", "grain", "locked", "character", "bible", "full", "bleed", "strictly",
            "watermarks", "speech", "bubbles", "words", "text", "close", "medium", "frame",
            "looking", "looks", "very", "into", "onto", "over", "their", "wearing", "stiff",
            "messy", "charcoal", "slim", "fit", "modern", "sleek", "contrasting", "sharply",
            "moody", "twilight", "amber", "breaking", "through", "hopeful", "glow", "illuminated",
            "flickering", "subtle", "desaturated", "muted", "tones", "cold", "cool", "light",
            "the", "and", "for", "his", "her", "its", "our", "are", "was", "were", "has", "have",
            "silently", "slowly", "quietly", "icon", "draft", "nokia", "iphone",
        }
        tokens = re.findall(r"[A-Za-z]{3,}", cleaned)
        keywords: List[str] = []
        seen: set = set()
        for t in tokens:
            tl = t.lower()
            if tl not in stop_words and tl not in seen:
                seen.add(tl)
                keywords.append(tl)

        queries: List[str] = []
        if len(keywords) >= 2:
            queries.append(" ".join(keywords[:2]))
        if len(keywords) >= 3:
            queries.append(f"{keywords[0]} {keywords[2]}")
        if keywords:
            queries.append(keywords[0])
        return queries

    async def _call_pixabay_video(
        self,
        prompt: str,
        width: int,
        height: int,
        image_uuid: uuid.UUID,
        scene_id: Optional[int],
        used_video_ids: Optional[set] = None,
    ) -> Optional[ImageGenerationResult]:
        """Fetches real HD human-shot camera footage from Pixabay Film with strict tag relevance & deduplication."""
        import re
        import shutil
        import subprocess

        raw_q = prompt.strip()
        queries: List[str] = []
        if 2 <= len(raw_q.split()) <= 5 and len(raw_q) <= 48 and "kodak" not in raw_q.lower() and "bible" not in raw_q.lower():
            queries.append(raw_q)
        for q in self._extract_search_queries(prompt):
            if q not in queries:
                queries.append(q)
        if not queries:
            return None

        # Reject random farm/animal/makeup/flower/ruin stock videos unless explicitly requested by the query
        off_topic_tags = {
            "rooster", "chicken", "hen", "poultry", "cock", "farm", "duck", "goose", "cow",
            "pig", "sheep", "goat", "horse", "dog", "cat", "puppy", "kitten", "bird", "parrot",
            "insect", "butterfly", "bee", "spider", "fish", "aquarium",
            "lipstick", "makeup", "bride", "wedding", "flower", "blossom", "petal",
            "ruins", "burnt", "burned", "abstract", "pattern", "colours",
        }

        is_vertical_target = height > width
        async with httpx.AsyncClient(timeout=self.general_timeout) as client:
            selected_hits: List[tuple[tuple[int, int, int, int], Dict[str, Any]]] = []
            for q in queries:
                query_terms = [
                    t for t in re.findall(r"[a-z]{3,}", q.lower())
                    if t not in {"close", "shot", "view", "old", "new", "icon", "draft", "nokia", "silently", "throwing"}
                ]
                if not query_terms:
                    continue
                resp = await client.get(
                    "https://pixabay.com/api/videos/",
                    params={
                        "key": self.pixabay_key,
                        "q": q,
                        "video_type": "film",
                        "per_page": 20,
                        "safesearch": "true",
                    },
                )
                if resp.status_code != 200:
                    continue
                raw_hits = resp.json().get("hits", [])
                scored_hits: List[tuple[tuple[int, int, int, int], Dict[str, Any]]] = []
                for h in raw_hits:
                    if used_video_ids is not None and h.get("id") in used_video_ids:
                        continue
                    hit_tags = set(re.findall(r"[a-z]{3,}", (h.get("tags") or "").lower()))
                    # Drop off-topic animal/makeup/flower/ruin hits unless explicitly in query_terms
                    if any(bad in hit_tags and bad not in query_terms for bad in off_topic_tags):
                        continue
                    tag_matches = sum(1 for qt in query_terms if any(qt == tg or qt in tg or tg in qt for tg in hit_tags))
                    if tag_matches < 1:
                        continue
                    vids = h.get("videos", {})
                    vi = vids.get("medium") or vids.get("large") or vids.get("small") or {}
                    vw, vh = int(vi.get("width", 0) or 0), int(vi.get("height", 0) or 0)
                    vert_match = 1 if (is_vertical_target and vh >= vw and vh > 0) else 0
                    # Rank by strict relevance first, then orientation match, then clean resolution
                    scored_hits.append(((tag_matches, vert_match, min(vw, vh), int(h.get("likes", 0) or 0)), h))

                if scored_hits:
                    scored_hits.sort(key=lambda item: item[0], reverse=True)
                    selected_hits = scored_hits
                    logger.info(
                        f"Pixabay film relevant hits={len(scored_hits)} for scene {scene_id} "
                        f"(query='{q}', top_tags='{scored_hits[0][1].get('tags', '')[:50]}')"
                    )
                    break

            if not selected_hits:
                logger.info(f"No tag-relevant unused Pixabay video for scene {scene_id} (queries={queries}); falling back to AI cinema router.")
                return None

            for _score, hit in selected_hits:
                videos = hit.get("videos", {})
                # Prefer medium (Full HD 1080p/720p) over huge 4K large files for fast 60fps rendering
                vid_info = videos.get("medium") or videos.get("large") or videos.get("small")
                vid_url = vid_info.get("url") if vid_info else None
                if not vid_url:
                    continue

                vid_resp = await client.get(vid_url, follow_redirects=True)
                if vid_resp.status_code != 200 or len(vid_resp.content) < 15000:
                    continue

                vid_id = hit.get("id")
                if used_video_ids is not None and vid_id is not None:
                    used_video_ids.add(vid_id)

                storage_dir = "/tmp/aivideo_storage"
                os.makedirs(storage_dir, exist_ok=True)
                mp4_path = os.path.join(storage_dir, f"{image_uuid}.mp4")
                live_mp4_path = os.path.join(storage_dir, f"{image_uuid}_live.mp4")
                jpg_path = os.path.join(storage_dir, f"{image_uuid}.jpg")
                with open(mp4_path, "wb") as f:
                    f.write(vid_resp.content)
                shutil.copyfile(mp4_path, live_mp4_path)

                subprocess.run(
                    [
                        "ffmpeg", "-y", "-ss", "0.5", "-i", mp4_path,
                        "-vframes", "1",
                        "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}",
                        jpg_path,
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if not os.path.exists(jpg_path) or os.path.getsize(jpg_path) == 0:
                    continue

                local_url = settings.asset_url(f"/api/v1/assets/images/{image_uuid}.jpg")
                logger.info(f"Pixabay real film footage (id={vid_id}) saved for scene {scene_id} -> {live_mp4_path}")
                return ImageGenerationResult(
                    id=image_uuid,
                    scene_id=scene_id,
                    image_url=local_url,
                    width=width,
                    height=height,
                    prompt=prompt,
                    provider="pixabay_video",
                    meta_video_id=int(vid_id) if vid_id is not None else None,
                )
        return None

    async def _call_pixabay_image(
        self, prompt: str, width: int, height: int, image_uuid: uuid.UUID, scene_id: Optional[int]
    ) -> Optional[ImageGenerationResult]:
        """Fetches high-res curated photography from Pixabay and fits to target aspect ratio."""
        import io
        from PIL import Image, ImageOps

        queries = self._extract_search_queries(prompt)
        orientation = "vertical" if height > width else "horizontal"
        async with httpx.AsyncClient(timeout=self.general_timeout) as client:
            hits: List[Dict[str, Any]] = []
            for q in queries:
                resp = await client.get(
                    "https://pixabay.com/api/",
                    params={
                        "key": self.pixabay_key,
                        "q": q,
                        "image_type": "photo",
                        "orientation": orientation,
                        "per_page": 10,
                        "safesearch": "true",
                    },
                )
                if resp.status_code == 200:
                    hits = resp.json().get("hits", [])
                    if hits:
                        break
            if not hits:
                return None

            chosen_idx = ((scene_id or 1) - 1) % len(hits)
            for offset in range(len(hits)):
                hit = hits[(chosen_idx + offset) % len(hits)]
                img_url = hit.get("largeImageURL") or hit.get("webformatURL")
                if not img_url:
                    continue
                img_resp = await client.get(img_url, follow_redirects=True)
                if img_resp.status_code == 200 and len(img_resp.content) > 5000:
                    pil_img = Image.open(io.BytesIO(img_resp.content)).convert("RGB")
                    fitted = ImageOps.fit(pil_img, (width, height), method=Image.Resampling.LANCZOS)
                    storage_dir = "/tmp/aivideo_storage"
                    os.makedirs(storage_dir, exist_ok=True)
                    local_path = os.path.join(storage_dir, f"{image_uuid}.jpg")
                    fitted.save(local_path, format="JPEG", quality=92)
                    local_url = settings.asset_url(f"/api/v1/assets/images/{image_uuid}.jpg")
                    logger.info(f"Pixabay photo saved for scene {scene_id} -> {local_url}")
                    return ImageGenerationResult(
                        id=image_uuid,
                        scene_id=scene_id,
                        image_url=local_url,
                        width=width,
                        height=height,
                        prompt=prompt,
                        provider="pixabay_photo",
                        image_bytes=img_resp.content,
                    )
        return None

    async def _call_wikimedia_search(
        self, prompt: str, width: int, height: int, image_uuid: uuid.UUID, scene_id: Optional[int]
    ) -> Optional[ImageGenerationResult]:
        """Fetches real high-res topic-relevant photos from Wikimedia Commons and fits to target aspect ratio."""
        import io
        import re
        from PIL import Image, ImageOps

        queries_to_try = self._extract_search_queries(prompt)
        if not queries_to_try:
            return None

        headers = {"User-Agent": "AIVideoAuto/1.0 (https://github.com/aivideo-auto)"}
        async with httpx.AsyncClient(timeout=self.general_timeout, headers=headers) as client:
            candidates: List[str] = []
            for query in queries_to_try:
                params = {
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": f"filetype:bitmap {query}",
                    "gsrnamespace": 6,
                    "gsrlimit": 10,
                    "prop": "imageinfo",
                    "iiprop": "url|mime",
                    "iiurlwidth": max(width, 1080),
                    "format": "json",
                }
                logger.info(f"Searching Wikimedia Commons for scene {scene_id} with query: '{query}'...")
                resp = await client.get("https://commons.wikimedia.org/w/api.php", params=params)
                if resp.status_code != 200:
                    continue
                pages = resp.json().get("query", {}).get("pages", {})
                for page in pages.values():
                    info_list = page.get("imageinfo", [])
                    if not info_list:
                        continue
                    info = info_list[0]
                    if info.get("mime", "") not in ("image/jpeg", "image/png", "image/webp"):
                        continue
                    img_url = info.get("thumburl") or info.get("url")
                    if img_url:
                        candidates.append(img_url)
                if candidates:
                    break

            if not candidates:
                return None

            # Pick a distinct candidate per scene_id so consecutive scenes get different photos
            chosen_idx = ((scene_id or 1) - 1) % len(candidates)
            for offset in range(len(candidates)):
                img_url = candidates[(chosen_idx + offset) % len(candidates)]
                try:
                    img_resp = await client.get(img_url, follow_redirects=True)
                    if img_resp.status_code == 200 and len(img_resp.content) > 5000:
                        pil_img = Image.open(io.BytesIO(img_resp.content)).convert("RGB")
                        fitted = ImageOps.fit(pil_img, (width, height), method=Image.Resampling.LANCZOS)

                        storage_dir = "/tmp/aivideo_storage"
                        os.makedirs(storage_dir, exist_ok=True)
                        local_path = os.path.join(storage_dir, f"{image_uuid}.jpg")
                        fitted.save(local_path, format="JPEG", quality=92)

                        local_url = settings.asset_url(f"/api/v1/assets/images/{image_uuid}.jpg")
                        logger.info(f"Wikimedia photo saved for scene {scene_id} -> {local_url}")
                        return ImageGenerationResult(
                            id=image_uuid,
                            scene_id=scene_id,
                            image_url=local_url,
                            width=width,
                            height=height,
                            prompt=prompt,
                            provider="wikimedia",
                            image_bytes=img_resp.content,
                        )
                except Exception:
                    continue
        return None

    async def _call_flux(
        self, prompt: str, width: int, height: int, image_uuid: uuid.UUID, scene_id: Optional[int]
    ) -> Optional[ImageGenerationResult]:
        headers = {
            "x-key": self.flux_key,
            "Content-Type": "application/json",
        }
        payload = {
            "prompt": prompt,
            "width": width,
            "height": height,
            "prompt_upsampling": False,
        }
        async with httpx.AsyncClient(timeout=self.flux_timeout) as client:
            resp = await client.post(self.FLUX_API_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            result_url = data.get("result", {}).get("sample") or data.get("sample")
            if result_url:
                return ImageGenerationResult(
                    id=image_uuid,
                    scene_id=scene_id,
                    image_url=result_url,
                    width=width,
                    height=height,
                    prompt=prompt,
                    provider="flux_1",
                )
        return None

    async def _call_leonardo(
        self, prompt: str, width: int, height: int, image_uuid: uuid.UUID, scene_id: Optional[int]
    ) -> Optional[ImageGenerationResult]:
        headers = {
            "Authorization": f"Bearer {self.leonardo_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        payload = {
            "prompt": prompt,
            "width": width,
            "height": height,
            "num_images": 1,
        }
        async with httpx.AsyncClient(timeout=self.general_timeout) as client:
            resp = await client.post(self.LEONARDO_API_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            generation_id = data.get("sdGenerationJob", {}).get("generationId")
            if generation_id:
                return ImageGenerationResult(
                    id=image_uuid,
                    scene_id=scene_id,
                    image_url=f"https://cdn.leonardo.ai/generations/{generation_id}.png",
                    width=width,
                    height=height,
                    prompt=prompt,
                    provider="leonardo",
                )
        return None

    def _generate_simulated_image(
        self, prompt: str, width: int, height: int, image_uuid: uuid.UUID, scene_id: Optional[int]
    ) -> ImageGenerationResult:
        """Generates a fast local cinematic gradient backdrop so rendering never stalls on external timeouts."""
        from PIL import Image, ImageDraw

        palettes = [
            ((15, 23, 42), (88, 28, 135)),    # Deep slate -> royal purple
            ((17, 24, 39), (14, 116, 144)),   # Midnight -> cyan
            ((30, 27, 75), (157, 23, 77)),    # Indigo -> rose
            ((20, 30, 48), (36, 59, 85)),     # Steel blue
            ((24, 24, 27), (180, 83, 9)),     # Charcoal -> amber
        ]
        idx = (scene_id or 0) % len(palettes)
        c1, c2 = palettes[idx]

        img = Image.new("RGB", (width, height), c1)
        draw = ImageDraw.Draw(img)
        for y in range(height):
            ratio = y / max(1, height - 1)
            r = int(c1[0] + (c2[0] - c1[0]) * ratio)
            g = int(c1[1] + (c2[1] - c1[1]) * ratio)
            b = int(c1[2] + (c2[2] - c1[2]) * ratio)
            draw.line([(0, y), (width, y)], fill=(r, g, b))

        storage_dir = "/tmp/aivideo_storage"
        os.makedirs(storage_dir, exist_ok=True)
        local_path = os.path.join(storage_dir, f"{image_uuid}.jpg")
        img.save(local_path, format="JPEG", quality=90)

        local_url = settings.asset_url(f"/api/v1/assets/images/{image_uuid}.jpg")
        return ImageGenerationResult(
            id=image_uuid,
            scene_id=scene_id,
            image_url=local_url,
            width=width,
            height=height,
            prompt=prompt,
            provider="simulated",
        )

    async def generate_scenes_batch(
        self,
        scenes: List[Dict[str, Any]],
        aspect_ratio: str = "9:16",
    ) -> List[ImageGenerationResult]:
        """Generates images for scenes sequentially with a short gap to avoid free-tier burst rate limits."""
        results: List[ImageGenerationResult] = []
        for idx, sc in enumerate(scenes):
            if idx > 0:
                await asyncio.sleep(1.5)
            res = await self.generate_scene_image(
                prompt=sc["visual_prompt"],
                aspect_ratio=aspect_ratio,
                scene_id=sc.get("scene_id"),
            )
            results.append(res)
        return results


image_service = ImageService()
