import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel, Field, model_validator

from app.core.config import settings

logger = logging.getLogger(__name__)

VALID_VISUAL_TEMPLATES = {
    "ai_3d_metaphor",
    "candlestick_chart",
    "press_clipping",
    "flow_pipeline",
    "portfolio_treemap",
    "waterfall_bridge",
    "versus_split",
    "timeline_milestones",
    "bar_comparison",
    "radial_gauge",
    "matrix_40",
    "index_pedestal",
    "balance_scale",
    "trend_chart",
    "ecosystem_grid",
    "dual_summary_cards",
    "brand_outro",
}

VALID_LAYOUT_VARIANTS = {
    "hero_poster",
    "centered_editorial",
    "split_asymmetric",
    "classic_left",
}

VALID_ACCENT_TONES = {"gold", "coral", "mint"}

CREATIVE_STYLE_CONFIGS: Dict[str, Dict[str, str]] = {
    "real_cinema": {
        "label": "Phim Ngắn & Vlog Quay Thật 100% (Chữa Lành / Đời Thực)",
        "default_mood": "emotional",
        "style_prefix": (
            "Authentic 35mm Kodak Vision3 500T live-action indie short film cinematography, natural golden-hour and "
            "rainy window practical lighting, shallow depth of field, candid unposed atmosphere, organic film grain"
        ),
    },
    "ghibli_2d": {
        "label": "Hoạt Hình Vẽ Tay Ghibli / Chữa Lành (2D Gouache)",
        "default_mood": "fantasy",
        "style_prefix": (
            "Authentic Studio Ghibli and Hayao Miyazaki hand-painted 2D cel animation frame on warm watercolor paper texture, "
            "lush gouache painted clouds and sunlit greenery, nostalgic cozy atmosphere, expressive hand-drawn 2D characters, "
            "full-bleed 9:16 vertical composition"
        ),
    },
    "pixar_3d": {
        "label": "Hoạt hình 3D Pixar / Disney",
        "default_mood": "fantasy",
        "style_prefix": (
            "3D Pixar and Disney feature animation movie frame, expressive stylized characters with big emotive eyes, "
            "warm volumetric lighting, subsurface skin scattering, lush detailed 3D environment, full-bleed 9:16 vertical framing"
        ),
    },
    "anime_cinematic": {
        "label": "Anime / Webtoon Điện ảnh",
        "default_mood": "epic",
        "style_prefix": (
            "Masterpiece Makoto Shinkai and CoMix Wave cinematic anime film frame, dramatic god-rays and golden rim lighting, "
            "crisp cel-shaded expressive anime characters, painterly atmospheric sky, full-bleed 9:16 vertical composition"
        ),
    },
    "doodle_2d": {
        "label": "Hoạt hình 2D Minimalist / Giải thích",
        "default_mood": "cheerful",
        "style_prefix": (
            "Clean viral 2D editorial cartoon illustration on deep midnight slate canvas #0B1220, "
            "expressive warm-toned stylized 2D characters, glowing cyan and amber visual metaphors, Kurzgesagt art style"
        ),
    },
    "docu_cinema": {
        "label": "Phim Tài liệu / Điện ảnh Kể chuyện",
        "default_mood": "thriller",
        "style_prefix": (
            "35mm Kodak Vision3 IMAX documentary film still, dramatic natural chiaroscuro lighting, cinematic "
            "atmosphere, shallow depth of field, authentic textures, investigative storytelling, 9:16 vertical frame"
        ),
    },
    "affiliate_haul": {
        "label": "Review Đời Thực & Affiliate Kiếm Tiền (Quay Thật)",
        "default_mood": "cheerful",
        "style_prefix": (
            "Aesthetic cozy modern sunlit apartment lifestyle cinematography, warm Scandinavian and Korean home vibe, "
            "close-up tactile product detail on clean wooden table, Sony A7IV 35mm f/1.4 shallow depth of field"
        ),
    },
    "dark_authority": {
        "label": "Dark-Room Authority & Phễu Comment-to-DM (Kiểu @jaxautomates)",
        "default_mood": "thriller",
        "style_prefix": (
            "Low-key moody dark bedroom talking-head cinematography, single dim warm key light on speaker positioned on the left "
            "fading smoothly into pure pitch-black shadow on the right, authentic candid webcam/iPhone low-light grain, minimalist dark aesthetic"
        ),
    },
    "book_insight": {
        "label": "Tư Duy Sách Hay + Ví Dụ Việt Nam (Kiểu @tuduysachhay)",
        "default_mood": "cheerful",
        "style_prefix": (
            "Minimalist flat 2D black-and-white editorial cartoon illustration with thick crisp ink outlines and 1-2 muted pastel color pops "
            "(cream yellow #E5D58B and sage green #8FA368) on a pure flat dark charcoal chalkboard background #0F1112, "
            "expressive relatable Vietnamese cartoon mascot character Tèo, clean Paint-style explainer art, strictly NO text, NO letters, NO watermarks"
        ),
    },
    "stick_explainer": {
        "label": "Gõ Não Người Que Nền Vàng (Kiểu @gonaox 2.6M View)",
        "default_mood": "cheerful",
        "style_prefix": (
            "Minimalist hand-drawn black felt-tip marker stick-figure doodle illustration on a PURE SOLID WHITE #FFFFFF background, "
            "expressive round-headed stick figure character with crisp uniform black ink lines, zero shading, zero gray texture, "
            "strictly NO text, NO letters, NO numbers, NO watermarks"
        ),
    },
}

VALID_SPEAKER_ROLES = {"narrator", "male_char", "female_char"}
VALID_CAMERA_MOTIONS = {"zoom_in", "zoom_out", "pan_right", "pan_left", "tilt_up"}
VALID_BGM_MOODS = {"thriller", "epic", "fantasy", "cheerful", "emotional"}

DIVERSE_TEMPLATE_SEQUENCE = [
    "ai_3d_metaphor",
    "press_clipping",
    "candlestick_chart",
    "flow_pipeline",
    "portfolio_treemap",
    "ai_3d_metaphor",
    "radial_gauge",
    "versus_split",
    "waterfall_bridge",
    "ai_3d_metaphor",
    "candlestick_chart",
    "timeline_milestones",
    "bar_comparison",
    "ai_3d_metaphor",
    "matrix_40",
    "press_clipping",
    "versus_split",
]


class ChartDataItem(BaseModel):
    label: str = Field(default="CHỈ SỐ")
    value_display: str = Field(default="100%")
    numeric_weight: float = Field(default=60.0)
    tone: str = Field(default="gold")

    @model_validator(mode="before")
    @classmethod
    def _clean_nulls(cls, data: Any) -> Any:
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if v is not None}
        return data


class FintechSlideSpec(BaseModel):
    chapter_tag: str = Field(default="PHÂN TÍCH")
    eyebrow: str = Field(default="BỨC TRANH THỊ TRƯỜNG")
    headline_line1: str = Field(default="BỀ MẶT ĐỨNG YÊN")
    headline_line2: str = Field(default="BÊN DƯỚI DỊCH CHUYỂN")
    accent_tone: str = Field(default="gold")
    layout_variant: str = Field(default="classic_left")
    visual_template: str = Field(default="ai_3d_metaphor")
    metaphor_prompt: Optional[str] = Field(default=None)
    press_quote: Optional[str] = Field(default=None)
    press_source: Optional[str] = Field(default=None)
    chart_zoom: str = Field(default="full")
    center_badge: Optional[str] = Field(default=None)
    chart_items: List[ChartDataItem] = Field(default_factory=list)
    chart_points: List[float] = Field(default_factory=list)
    source_note: Optional[str] = Field(default=None)
    bottom_metric: str = Field(default="100%")
    bottom_unit: str = Field(default="")
    bottom_badge: Optional[str] = Field(default=None)
    metaphor_image_b64: Optional[str] = Field(default=None)
    ohlcv_candles: Optional[List[Dict[str, Any]]] = Field(default=None)

    @model_validator(mode="before")
    @classmethod
    def _strip_none_for_defaults(cls, data: Any) -> Any:
        if isinstance(data, dict):
            nullable_keys = {
                "metaphor_prompt", "press_quote", "press_source", "center_badge",
                "source_note", "bottom_badge", "metaphor_image_b64", "ohlcv_candles",
            }
            return {k: v for k, v in data.items() if (v is not None or k in nullable_keys)}
        return data


class SceneGenerationOutput(BaseModel):
    scene_id: int
    text: str = Field(description="Natural human Vietnamese storytelling or dialogue (16-26 words)")
    visual_prompt: str = Field(default="Cinematic vertical 9:16 film frame")
    action_prompt: Optional[str] = Field(default=None)
    broll_query: Optional[str] = Field(default=None)
    beat_type: Optional[str] = Field(default=None)
    sfx_tag: Optional[str] = Field(default="subtle_pulse")
    speaker_role: str = Field(default="narrator")
    speaker_name: str = Field(default="Dẫn chuyện")
    camera_motion: str = Field(default="zoom_in")
    chapter_tag: Optional[str] = Field(default=None)
    duration_est: float = Field(default=5.2, ge=2.0, le=18.0)
    slide_data: Optional[FintechSlideSpec] = None

    @model_validator(mode="before")
    @classmethod
    def _clean_scene_nulls(cls, data: Any) -> Any:
        if isinstance(data, dict):
            nullable = {"action_prompt", "broll_query", "beat_type", "sfx_tag", "chapter_tag", "slide_data"}
            return {k: v for k, v in data.items() if (v is not None or k in nullable)}
        return data


class ScriptGenerationOutput(BaseModel):
    title: str
    description: str
    hashtags: List[str] = Field(default_factory=list)
    character_bible: Optional[str] = Field(default=None)
    bgm_mood: Optional[str] = Field(default=None)
    scenes: List[SceneGenerationOutput] = Field(min_length=1)


class LLMService:
    """Asynchronous LLM Service producing bespoke HMK-style multi-medium storyboards."""

    OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"
    GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(
        self,
        provider: Optional[str] = None,
        gemini_key: Optional[str] = None,
        openai_key: Optional[str] = None,
    ):
        self.provider = provider or settings.LLM_PROVIDER
        self.gemini_key = gemini_key or settings.GEMINI_API_KEY
        self.gemini_model = settings.GEMINI_MODEL
        self.openai_key = openai_key or settings.OPENAI_API_KEY
        self.openai_model = "gpt-4o-mini"
        self.cf_account_id = settings.CLOUDFLARE_ACCOUNT_ID
        self.cf_api_token = settings.CLOUDFLARE_API_TOKEN
        self.timeout = httpx.Timeout(75.0, connect=12.0)

    def _build_fintech_system_prompt(
        self,
        aspect_ratio: str,
        depth_mode: str,
        brand_name: str,
        is_pasted_script: bool,
    ) -> str:
        brand_upper = (brand_name or "TKH CAPITAL").strip().upper()
        brand_short = brand_upper.split()[0] if brand_upper.split() else "TKH"
        brand_tag = "#" + re.sub(r"[^a-z0-9]", "", brand_upper.lower())

        if depth_mode == "quick":
            slide_range = "EXACTLY 10 to 12 slides (~75 to 95 seconds). Never fewer than 10 slides."
        else:
            slide_range = "EXACTLY 16 to 19 slides (~140 to 185 seconds, matching @hmkcapital's full deep-dive). Never fewer than 16 slides."

        source_mode_rule = (
            "The user pasted their own analysis/script. Preserve ALL factual numbers, stock tickers, and arguments faithfully while designing bespoke visual slides for each argument."
            if is_pasted_script
            else "Use the REAL-TIME OHLCV CANDLESTICK & FINANCIAL PRESS DATA provided below for exact prices, MA20/MA200, RSI, volume, and real news headlines."
        )

        return f"""You are the Creative Director & Chief Investment Strategist at "{brand_upper}" (modeled directly on @hmkcapital's bespoke institutional TikTok documentaries).

Target Aspect Ratio: {aspect_ratio}
Target Length: {slide_range}
Source Data Rule: {source_mode_rule}

### ANTI-TEMPLATE RULE (CRITICAL — EVERY VIDEO MUST FEEL BESPOKE & HAND-CRAFTED):
NEVER repeat the same `visual_template` back-to-back or in a mechanical loop! Mix these **11 distinct visual mediums** organically to match the exact meaning of each sentence:
1. `"ai_3d_metaphor"` (Use 4–6 times per video, ALWAYS on Slide 1 Hook + key conceptual turning points!):
   - Write a vivid, topic-specific English `metaphor_prompt` for a single 3D dark-metallic & gold sculptural metaphor (e.g., `"giant obsidian magnet pulling glowing gold stock certificates"`, `"open dark titanium bank vault revealing glowing golden crystal pillars"`, `"steel cage trapping a glowing red candlestick"`, `"cracking dark brick dam holding back golden liquidity"`, `"3D brass auction gavel striking a miniature glass skyscraper"`).
   - Pair with `layout_variant: "hero_poster"` (3D object dominates upper-center, giant hook headline sits at bottom!).
2. `"candlestick_chart"` (Use 1–2 times per video — renders REAL daily OHLCV green/red candlesticks + Volume + MA20/MA200 of the ticker!):
   - Set `chart_zoom: "full"` (2-month view) on the first chart slide and `chart_zoom: "recent"` (zoomed 15-session price action) if used a second time. Pair with `layout_variant: "centered_editorial"`.
3. `"press_clipping"` (Use 2 times per video — renders an authentic newspaper/earnings report clipping card like CafeF / Vietstock / BCTC!):
   - Set `press_quote` (concise 14–24 word Vietnamese factual excerpt/headline with concrete numbers) and `press_source` (e.g. `"CAFEF • DỮ LIỆU GIAO DỊCH"` or `"BÁO CÁO TÀI CHÍNH"`). Pair with `layout_variant: "centered_editorial"`.
4. `"flow_pipeline"` (3-step causal chain in `chart_items` [3 items]: Trigger -> Mechanism -> Outcome, e.g. `KHỐI NGOẠI GOM` -> `CẠN CUNG TRÔI NỔI` -> `SIẾT NỀN GIÁ`).
5. `"portfolio_treemap"` (3–4 proportional bento blocks in `chart_items` showing asset/revenue/holding breakdown, e.g. self-trading holdings, revenue segments, or index weights).
6. `"waterfall_bridge"` (3–4 items in `chart_items` showing step-by-step financial build-up or erosion: Doanh thu -> Chi phí/Dự phòng -> Lợi nhuận ròng).
7. `"versus_split"` (Exactly 2 contrasting forces head-to-head in `chart_items` with a dramatic VS divider, paired with `layout_variant: "split_asymmetric"`).
8. `"timeline_milestones"` (3–4 chronological phases or upcoming catalysts in `chart_items`, e.g. `GIAI ĐOẠN 1` -> `HIỆN TẠI` -> `KỲ VỌNG KRX`).
9. `"bar_comparison"` (2–3 3D isometric bevelled columns comparing valuation/scale metrics).
10. `"radial_gauge"` (Single precision 270° gauge arc for a percentage KPI like `14%` kế hoạch năm or `32%` cổ phiếu trên MA200).
11. `"matrix_40"` (40-unit illuminated grid contrasting a small group vs the majority, e.g. `4 trụ lớn` vs `36 mã còn lại`).
12. `"brand_outro"` (MANDATORY on Final Slide ONLY): `chapter_tag: "{brand_short}"`, `eyebrow: "ĐỒNG HÀNH CÙNG {brand_upper}"`, `headline_line1: "CÙNG {brand_short}"`, `headline_line2: "NHÌN SÂU HƠN"`, `bottom_metric: "FOLLOW"`, `bottom_unit: "{brand_upper} • Cùng bóc tách thị trường"`, `bottom_badge: "VÀO NHÓM PHÂN TÍCH TẠI BIO"`.

### VIETNAMESE SPELLING & DRAMATIC VOICEOVER RHYTHM (CRITICAL):
- Check Vietnamese spelling carefully (e.g. write `"BA TRỤ CỘT"` never `"BA TRỤ CỔNG"`; `"KHỐI LƯỢNG ĐỒNG THUẬN"` never `"VOL KHÔNG THẦU"`).
- `headline_line1` and `headline_line2`: 2 to 4 impactful Vietnamese words in ALL CAPS per line.
- Each `chart_items[i].label`: concise (max 16 chars) so it never clips inside boxes.
- **Voiceover `"text"` (DRAMATIC, PUNCHY, RHYTHMIC — NEVER BORING TEXTBOOK PROSE!)**:
  - Each slide MUST be **20 to 28 Vietnamese words**, structured in **2 contrasting beats separated by `...` or ` — `**:
    - Beat 1 (Tension / Mystery / Contrast setup) + `...` or ` — ` + Beat 2 (Hard-hitting numeric reveal or sharp rhetorical question!).
    - BAD (boring flat textbook): `"Báo cáo giao dịch ghi nhận khối ngoại mua ròng 300 tỷ đồng cổ phiếu VIX trong phiên giao dịch vừa qua."`
    - GOOD (punchy HMK cadence): `"Giữa lúc nhỏ lẻ hoảng loạn bán tháo vì tin xấu... khối ngoại và tự doanh lại âm thầm tung hơn 570 tỷ đồng gom sạch lượng cung giá rẻ!"`
    - GOOD (rhetorical hook): `"Sau 9 tháng, VIX mới đạt vỏn vẹn 14% kế hoạch năm... Nhưng vì sao ngay tại vùng tin xấu nhất — dòng tiền lớn lại bất ngờ nhập cuộc?"`

### OUTPUT JSON SCHEMA:
{{
  "title": "Sharp analytical Vietnamese title",
  "description": "2-sentence insightful caption ending with an investor question",
  "hashtags": ["#chungkhoan", "#vnindex", "{brand_tag}"],
  "scenes": [
    {{
      "scene_id": 1,
      "text": "22-30 words of calm Vietnamese narration",
      "visual_prompt": "3D fintech slide",
      "sfx_tag": "subtle_pulse",
      "duration_est": 7.5,
      "slide_data": {{
        "chapter_tag": "DÒNG TIỀN",
        "eyebrow": "TÍN HIỆU NGƯỢC ĐÁM ĐÔNG",
        "headline_line1": "ĐÁM ĐÔNG HOÀI NGHI",
        "headline_line2": "TAY TO ÂM THẦM GOM?",
        "accent_tone": "gold",
        "layout_variant": "hero_poster",
        "visual_template": "ai_3d_metaphor",
        "metaphor_prompt": "giant dark obsidian magnet pulling glowing golden stock bars out of dark mist",
        "press_quote": null,
        "press_source": null,
        "chart_zoom": "full",
        "center_badge": "VIX",
        "chart_items": [
          {{"label": "KHỐI NGOẠI", "value_display": "+300 TỶ", "numeric_weight": 82, "tone": "gold"}},
          {{"label": "TỰ DOANH", "value_display": "+270 TỶ", "numeric_weight": 74, "tone": "mint"}}
        ],
        "source_note": "HOSE • Thống kê dòng tiền",
        "bottom_metric": ">570 TỶ",
        "bottom_unit": "Tổng lực gom ròng từ khối ngoại và tự doanh",
        "bottom_badge": "DÒNG TIỀN LỚN HÀNH ĐỘNG"
      }}
    }}
  ]
}}"""

    def _truncate_words(self, text: str, max_words: int = 5) -> str:
        words = text.strip().split()
        return " ".join(words[:max_words])

    def normalize_script_output(
        self,
        output: ScriptGenerationOutput,
        brand_name: str = "TKH CAPITAL",
        recent_prices: Optional[List[float]] = None,
        ohlcv_candles: Optional[List[Dict[str, Any]]] = None,
        news_items: Optional[List[Dict[str, str]]] = None,
        ticker: Optional[str] = None,
    ) -> ScriptGenerationOutput:
        brand_upper = (brand_name or "TKH CAPITAL").strip().upper()
        brand_short = brand_upper.split()[0] if brand_upper.split() else "TKH"
        brand_tag = "#" + re.sub(r"[^a-z0-9]", "", brand_upper.lower())

        existing_tags_lower = {h.lower() for h in output.hashtags}
        for must_tag in ["#chungkhoan", "#vnindex", brand_tag]:
            if must_tag.lower() not in existing_tags_lower:
                output.hashtags.append(must_tag)

        # Map legacy template aliases to upgraded rich templates
        alias_map = {
            "index_pedestal": "ai_3d_metaphor",
            "balance_scale": "versus_split",
            "trend_chart": "candlestick_chart",
            "ecosystem_grid": "portfolio_treemap",
            "dual_summary_cards": "flow_pipeline",
        }

        recent_used: List[str] = []
        candlestick_count = 0
        news_idx = 0
        total_scenes = len(output.scenes)

        for idx, sc in enumerate(output.scenes):
            sc.scene_id = idx + 1
            spec = sc.slide_data or FintechSlideSpec()

            spec.chapter_tag = re.sub(r"^[\-\—\·\s]+", "", (spec.chapter_tag or "PHÂN TÍCH")).strip().upper()[:22]
            spec.eyebrow = re.sub(r"^[\-\—\·\s]+", "", (spec.eyebrow or "GÓC NHÌN ĐẦU TƯ")).strip().upper()[:42]
            spec.headline_line1 = self._truncate_words((spec.headline_line1 or "BỨC TRANH").upper(), 5)
            spec.headline_line2 = self._truncate_words((spec.headline_line2 or "THỊ TRƯỜNG").upper(), 5)

            if spec.accent_tone not in VALID_ACCENT_TONES:
                spec.accent_tone = "gold"

            is_first = idx == 0
            is_last = total_scenes >= 2 and idx == total_scenes - 1

            raw_tpl = alias_map.get(spec.visual_template, spec.visual_template)

            if is_last:
                spec.visual_template = "brand_outro"
                spec.layout_variant = "centered_editorial"
                spec.chapter_tag = brand_short
                spec.eyebrow = f"ĐỒNG HÀNH CÙNG {brand_upper}"
                spec.headline_line1 = f"CÙNG {brand_short}"
                spec.headline_line2 = "NHÌN SÂU HƠN"
                spec.accent_tone = "gold"
                spec.center_badge = brand_upper
                spec.bottom_metric = "FOLLOW"
                spec.bottom_unit = f"{brand_upper} • Cùng bóc tách thị trường"
                spec.bottom_badge = spec.bottom_badge or "VÀO NHÓM PHÂN TÍCH TẠI BIO"
            else:
                if is_first:
                    raw_tpl = "ai_3d_metaphor"
                elif raw_tpl not in VALID_VISUAL_TEMPLATES or raw_tpl == "brand_outro":
                    raw_tpl = DIVERSE_TEMPLATE_SEQUENCE[idx % len(DIVERSE_TEMPLATE_SEQUENCE)]

                # Prevent non-3D template repetition within a 4-slide window!
                window = recent_used[-3:] if raw_tpl != "ai_3d_metaphor" else recent_used[-1:]
                if raw_tpl in window:
                    for cand in DIVERSE_TEMPLATE_SEQUENCE:
                        if cand not in recent_used[-3:]:
                            raw_tpl = cand
                            break

                spec.visual_template = raw_tpl
                recent_used.append(raw_tpl)

                # Assign harmonious varied layout_variant per template
                if raw_tpl == "ai_3d_metaphor":
                    spec.layout_variant = "hero_poster"
                    if not spec.metaphor_prompt:
                        subj = ticker or spec.center_badge or "stock market"
                        spec.metaphor_prompt = (
                            f"sculptural 3D dark metallic financial emblem representing {spec.headline_line1} "
                            f"{spec.headline_line2} for {subj}, glowing gold and ruby accents"
                        )
                elif raw_tpl in ("candlestick_chart", "press_clipping"):
                    spec.layout_variant = "centered_editorial"
                elif raw_tpl in ("versus_split", "portfolio_treemap", "waterfall_bridge"):
                    spec.layout_variant = "split_asymmetric"
                else:
                    if spec.layout_variant not in VALID_LAYOUT_VARIANTS or spec.layout_variant == "hero_poster":
                        spec.layout_variant = "classic_left"

                if raw_tpl == "candlestick_chart":
                    candlestick_count += 1
                    spec.chart_zoom = "full" if candlestick_count == 1 else "recent"
                    if ohlcv_candles:
                        spec.ohlcv_candles = ohlcv_candles

                if raw_tpl == "press_clipping":
                    if not spec.press_quote:
                        if news_items and news_idx < len(news_items):
                            ni = news_items[news_idx]
                            spec.press_quote = ni["title"]
                            spec.press_source = f"{ni['source']} • {ni['pub_date']}"
                            news_idx += 1
                        else:
                            spec.press_quote = sc.text
                            spec.press_source = spec.source_note or f"{brand_upper} • BÁO CÁO PHÂN TÍCH"
                    elif not spec.press_source:
                        spec.press_source = spec.source_note or "TƯ LIỆU THỊ TRƯỜNG • BÁO TÀI CHÍNH"

            if ticker and not spec.center_badge:
                spec.center_badge = ticker

            if not spec.chart_items:
                spec.chart_items = [
                    ChartDataItem(label="TRỌNG TÂM", value_display=spec.bottom_metric or "100%", numeric_weight=78, tone=spec.accent_tone),
                    ChartDataItem(label="ĐỐI CHIẾU", value_display="THAM CHIẾU", numeric_weight=45, tone="neutral"),
                    ChartDataItem(label="XU HƯỚNG", value_display="THEO DÕI", numeric_weight=60, tone="mint"),
                ]
            else:
                for item in spec.chart_items:
                    item.label = item.label.strip().upper()[:18]
                    item.value_display = str(item.value_display).strip()[:16]
                    item.numeric_weight = max(8.0, min(100.0, float(item.numeric_weight or 50.0)))
                    if item.tone not in {"gold", "coral", "mint", "neutral"}:
                        item.tone = spec.accent_tone

            if not spec.chart_points or len(spec.chart_points) < 4:
                spec.chart_points = list(recent_prices) if (recent_prices and len(recent_prices) >= 4) else [48, 52, 50, 58, 55, 63, 60, 67]

            spec.bottom_metric = (spec.bottom_metric or "TÂM ĐIỂM").strip()[:16]
            spec.bottom_unit = (spec.bottom_unit or "").strip()[:68]
            if spec.bottom_badge:
                spec.bottom_badge = spec.bottom_badge.strip().upper()[:40]

            sc.slide_data = spec

        return output

    async def _call_gemini(self, system_prompt: str, user_message: str, min_scenes: int = 10) -> Optional[ScriptGenerationOutput]:
        if not self.gemini_key:
            return None

        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": f"{system_prompt}\n\nUSER INPUT & RESEARCH DATA:\n{user_message}"}
                    ]
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.68,
                "maxOutputTokens": 32768,
            },
        }

        models_to_try: List[str] = list(
            dict.fromkeys(
                [
                    "gemini-3.1-flash-lite",
                    "gemini-3.1-flash-lite-preview",
                    "gemini-flash-latest",
                    self.gemini_model,
                ]
            )
        )

        last_exc: Optional[Exception] = None
        req_timeout = httpx.Timeout(55.0, connect=8.0)
        async with httpx.AsyncClient(timeout=req_timeout) as client:
            for model_name in models_to_try:
                url = f"{self.GEMINI_API_BASE}/{model_name}:generateContent?key={self.gemini_key}"
                logger.info(f"Calling Google Gemini ({model_name}) for storyboard...")
                for attempt in range(2):
                    try:
                        resp = await client.post(url, json=payload)
                        if resp.status_code in (404, 429, 503):
                            logger.warning(f"Gemini ({model_name}) returned {resp.status_code}; failing over immediately...")
                            break
                        resp.raise_for_status()
                        data = resp.json()
                        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
                        parsed = ScriptGenerationOutput.model_validate(json.loads(raw_text))
                        if len(parsed.scenes) < min_scenes and attempt == 0:
                            logger.warning(f"Gemini returned {len(parsed.scenes)} scenes (< {min_scenes}); retrying...")
                            continue
                        return parsed
                    except Exception as exc:
                        last_exc = exc
                        logger.warning(f"Gemini ({model_name}) attempt {attempt + 1} failed: {exc}")
                        break
        if last_exc:
            raise last_exc
        return None

    async def _call_cloudflare_llm(self, system_prompt: str, user_message: str) -> Optional[ScriptGenerationOutput]:
        """Fast 3-second JSON storyboard generation via Cloudflare Workers AI Llama-3.3-70B."""
        if not (self.cf_account_id and self.cf_api_token):
            return None
        url = (
            f"https://api.cloudflare.com/client/v4/accounts/{self.cf_account_id}"
            "/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast"
        )
        headers = {"Authorization": f"Bearer {self.cf_api_token}", "Content-Type": "application/json"}
        payload = {
            "messages": [
                {
                    "role": "system",
                    "content": system_prompt + "\nIMPORTANT: Output raw valid JSON object only with AT LEAST 8 scenes in `scenes`, no markdown fences.",
                },
                {"role": "user", "content": user_message},
            ],
            "max_tokens": 6144,
            "temperature": 0.65,
            "response_format": {"type": "json_object"},
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=8.0)) as client:
            for attempt in range(2):
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code >= 400 and attempt == 0 and "response_format" in payload:
                    payload.pop("response_format", None)
                    continue
                resp.raise_for_status()
                result_obj = resp.json().get("result", {})
                raw_resp = result_obj.get("response", "")
                if isinstance(raw_resp, dict):
                    parsed = ScriptGenerationOutput.model_validate(raw_resp)
                else:
                    txt = str(raw_resp).strip()
                    if "```" in txt:
                        txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.DOTALL).strip()
                    start_b, end_b = txt.find("{"), txt.rfind("}")
                    if start_b != -1 and end_b > start_b:
                        txt = txt[start_b : end_b + 1]
                    parsed = ScriptGenerationOutput.model_validate(json.loads(txt))
                if len(parsed.scenes) >= 5 or attempt == 1:
                    return parsed

    async def _call_smart_json(
        self,
        system_prompt: str,
        user_message: str,
        temperature: float = 0.72,
        max_tokens: int = 2400,
    ) -> Optional[Dict[str, Any]]:
        """Gemini 3.1 Flash Lite primary JSON call (native literary Vietnamese in ~1.4s) with Cloudflare fallback."""
        if self.gemini_key:
            payload = {
                "contents": [{"parts": [{"text": f"{system_prompt}\n\nINPUT:\n{user_message}"}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "temperature": temperature,
                    "maxOutputTokens": max_tokens,
                },
            }
            async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=8.0)) as client:
                for gm in ("gemini-3.1-flash-lite", "gemini-3.1-flash-lite-preview", "gemini-flash-latest"):
                    try:
                        resp = await client.post(
                            f"{self.GEMINI_API_BASE}/{gm}:generateContent?key={self.gemini_key}",
                            json=payload,
                        )
                        if resp.status_code in (404, 429, 503):
                            continue
                        resp.raise_for_status()
                        raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                        parsed = json.loads(raw_text)
                        if isinstance(parsed, dict):
                            return parsed
                    except Exception as exc:
                        logger.warning(f"Gemini JSON ({gm}) fallback: {exc}")
        return await self._call_cloudflare_json(
            system_prompt, user_message, temperature=temperature, max_tokens=max_tokens
        )

    async def _call_cloudflare_json(
        self,
        system_prompt: str,
        user_message: str,
        temperature: float = 0.72,
        max_tokens: int = 2048,
    ) -> Optional[Dict[str, Any]]:
        """Fast raw JSON dict call via Cloudflare Workers AI Llama-3.3-70B."""
        if not (self.cf_account_id and self.cf_api_token):
            return None
        url = (
            f"https://api.cloudflare.com/client/v4/accounts/{self.cf_account_id}"
            "/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast"
        )
        headers = {"Authorization": f"Bearer {self.cf_api_token}", "Content-Type": "application/json"}
        payload = {
            "messages": [
                {"role": "system", "content": system_prompt + "\nReturn STRICT valid JSON object only."},
                {"role": "user", "content": user_message},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(35.0, connect=8.0)) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400 and "response_format" in payload:
                payload.pop("response_format", None)
                resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            raw_resp = resp.json().get("result", {}).get("response", "")
            if isinstance(raw_resp, dict):
                return raw_resp
            txt = str(raw_resp).strip()
            if "```" in txt:
                txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.DOTALL).strip()
            s_i, e_i = txt.find("{"), txt.rfind("}")
            if s_i != -1 and e_i > s_i:
                txt = txt[s_i : e_i + 1]
            return json.loads(txt)

    @staticmethod
    def _resolve_story_blueprint(video_style: str, topic: str, requested_blueprint: Optional[str]) -> str:
        from app.services.viral_story_service import STORY_BLUEPRINTS

        if requested_blueprint and requested_blueprint in STORY_BLUEPRINTS:
            return requested_blueprint
        low = topic.lower()
        if video_style == "affiliate_haul":
            return "real_review_story"
        if video_style == "ghibli_2d":
            return "ghibli_fable"
        if video_style == "docu_cinema" or any(k in low for k in ("kinh doanh", "ông chủ", "thương trường", "giàu", "bán hàng")):
            return "dark_biz_story"
        if any(k in low for k in ("hiệu ứng", "tâm lý", "lòng người", "quy luật", "bản chất", "tỉnh ngộ", "công sở")):
            return "zhihu_awakening"
        return "douyin_twist"

    async def _plan_viral_story_architecture(
        self,
        topic: str,
        video_style: str,
        blueprint_key: str,
    ) -> Optional[Dict[str, Any]]:
        """Pass 1 (Story Architect): Designs a tight Douyin/Zhihu/Bilibili 4-Act Twist & Golden Quote BEFORE writing scenes."""
        from app.services.viral_story_service import STORY_BLUEPRINTS

        bp = STORY_BLUEPRINTS.get(blueprint_key, STORY_BLUEPRINTS["douyin_twist"])
        sys_p = f"""Bạn là Tổng Biên Kịch phim ngắn triệu view chuyên công thức Douyin / Zhihu Diêm Tuyển (知乎盐选) / Bilibili.
Khung kịch bản bắt buộc: {bp['label']} ({bp['cn_origin']}).
Cấu trúc 4 hồi: {bp['structure']}

NHIỆM VỤ PASS 1 (THIẾT KẾ LÕI CỐT TRUYỆN SÂU SẮC):
- TUYỆT ĐỐI CẤM sáo ngữ AI ("ước mơ bị bỏ quên", "bình yên sau tuổi 25", "trong thế giới hối hả", "hãy cùng khám phá", "nhìn dòng xe trôi dưới mưa").
- Phải xây dựng MỘT CÂU CHUYỆN CÓ THẬT CỤ THỂ (có nhân vật rõ ràng, hành động dị thường, 1 vật chứng cụ thể xuyên suốt, 1 cú lật kèo 180° làm người xem bất ngờ/nghẹn ngào ở Hồi 3, và đúng 1 câu Kim Cú 金句 sắc lẹm ở kết phim).
- Dùng 100% tiếng Việt tự nhiên, đời thường, không lẫn tiếng Anh rác.

Trả về JSON:
{{
  "vn_title": "<Tiêu đề tiếng Việt ngắn gọn, gây tò mò>",
  "hook_3s": "<Câu mở đầu 18-26 từ chứa mâu thuẫn hoặc hành động dị thường ngay giây đầu tiên>",
  "protagonist": "<Nhân vật chính & hoàn cảnh cụ thể>",
  "character_bible": "<English visual DNA LOCK (40-65 words): exact age, face features, hairstyle, fixed outfit colors/textures, lighting mood, and recurring concrete prop to keep character 100% consistent across all scenes>",
  "concrete_prop": "<1 vật chứng vật lý nhỏ xuyên suốt câu chuyện>",
  "misdirection_arc": "<Phần đầu làm người xem hiểu lầm / bức xúc điều gì>",
  "hidden_clue": "<Chi tiết bất thường nhỏ mở khóa bí mật ở giữa phim>",
  "plot_twist_180": "<Cú lật kèo 180 độ đảo ngược hoàn toàn nhận thức ở cảnh 6-7>",
  "golden_quote": "<1 câu Kim Cú tiếng Việt sâu sắc, sắc lẹm, chạm tim để kết phim>"
}}"""
        try:
            plan = await self._call_smart_json(
                sys_p, f"Chủ đề / chất liệu đầu vào:\n{topic}", temperature=0.75, max_tokens=1400
            )
            if plan and plan.get("hook_3s") and plan.get("plot_twist_180"):
                logger.info(f"Pass-1 Story Architecture locked ({blueprint_key}): {plan.get('vn_title')}")
                return plan
        except Exception as exc:
            logger.warning(f"Pass-1 Story Architecture skipped ({exc})")
        return None

    async def _critic_polish_creative_script(
        self,
        script: ScriptGenerationOutput,
        blueprint_plan: Optional[Dict[str, Any]],
        video_style: str,
    ) -> ScriptGenerationOutput:
        """Pass 2.5 (Harsh Script-Doctor Critic): Purges clichés, sharpens subtext, and ensures every scene advances the twist."""
        if not (self.gemini_key or (self.cf_account_id and self.cf_api_token)) or len(script.scenes) < 4:
            return script

        draft_lines = [{"scene_id": s.scene_id, "beat": s.beat_type or "setup", "text": s.text} for s in script.scenes]
        golden_hint = (blueprint_plan or {}).get("golden_quote", "")
        twist_hint = (blueprint_plan or {}).get("plot_twist_180", "")

        sys_p = f"""Bạn là Tổng Biên Tập khó tính chuyên sửa lời thoại phim ngắn Douyin / Zhihu triệu view.
Kiểm tra bản nháp {len(draft_lines)} phân cảnh dưới đây và VIẾT LẠI CHO SẮC SẢO, SÂU SẮC, ĐỜI THƯỜNG HƠN:
1. XÓA SẠCH mọi câu sáo rỗng, chung chung, dịch thô (tuyệt đối KHÔNG gọi bố/mẹ là "anh ta/cô ta", không viết câu cụt 5-7 từ rời rạc!).
2. Giữ ĐÚNG số lượng {len(draft_lines)} cảnh (`scene_id` từ 1 đến {len(draft_lines)}).
3. Mỗi cảnh BẮT BUỘC có **18–26 từ tiếng Việt tự nhiên, giàu hình ảnh và nội tâm**, nối mạch mượt mà như lời kể phim điện ảnh; cảnh trước tạo lực đẩy cho cảnh sau.
4. Cảnh 1 PHẢI móc họng giữ chân ngay trong 3 giây bằng chi tiết cụ thể.
5. Cảnh 6–7 PHẢI làm cú lật kèo nổ rõ ràng và chạm cảm xúc ({twist_hint[:180]}).
6. Cảnh cuối PHẢI chốt bằng câu Kim Cú đắt giá, gọn mà thấm ({golden_hint[:160]}).
7. Tiêu đề `title` phải 100% tiếng Việt tự nhiên.

Trả về JSON: {{"title": "...", "lines": [{{"scene_id": 1, "text": "..."}}]}}"""
        try:
            polished = await self._call_smart_json(
                sys_p,
                f"TIÊU ĐỀ NHÁP: {script.title}\nBẢN NHÁP:\n{json.dumps(draft_lines, ensure_ascii=False)}",
                temperature=0.58,
                max_tokens=2600,
            )
            if polished:
                new_title = str(polished.get("title") or "").strip()
                if new_title and len(new_title) >= 6:
                    script.title = new_title
                line_map = {
                    int(item["scene_id"]): str(item["text"]).strip()
                    for item in (polished.get("lines") or [])
                    if isinstance(item, dict) and item.get("scene_id") and item.get("text")
                }
                for sc in script.scenes:
                    if sc.scene_id in line_map and len(line_map[sc.scene_id].split()) >= 10:
                        sc.text = line_map[sc.scene_id]
                logger.info(f"Pass-2.5 Critic polished {len(line_map)}/{len(script.scenes)} scenes ({video_style})")
        except Exception as exc:
            logger.warning(f"Pass-2.5 Critic polish skipped ({exc})")
        return script

    def _build_creative_system_prompt(
        self,
        video_style: str,
        depth_mode: str,
        brand_name: str,
        is_pasted_script: bool,
        blueprint_plan: Optional[Dict[str, Any]] = None,
        blueprint_key: str = "douyin_twist",
    ) -> str:
        from app.services.viral_story_service import STORY_BLUEPRINTS

        cfg = CREATIVE_STYLE_CONFIGS.get(video_style, CREATIVE_STYLE_CONFIGS["ghibli_2d"])
        bp = STORY_BLUEPRINTS.get(blueprint_key, STORY_BLUEPRINTS["douyin_twist"])
        scene_range = (
            "EXACTLY 8 to 9 tightly-plotted scenes (~45-55s)"
            if depth_mode == "quick"
            else "EXACTLY 12 to 13 tightly-plotted scenes (~65-80s)"
        )
        is_real_camera = video_style in ("real_cinema", "affiliate_haul", "dark_authority")

        plan_block = ""
        if blueprint_plan:
            plan_block = (
                "\nLOCKED PASS-1 STORY ARCHITECTURE (FOLLOW THIS PLOT, CHARACTER BIBLE, PROP, TWIST & GOLDEN QUOTE FAITHFULLY!):\n"
                f"- Title: {blueprint_plan.get('vn_title', '')}\n"
                f"- Scene 1 Hook (0-4s): {blueprint_plan.get('hook_3s', '')}\n"
                f"- Protagonist: {blueprint_plan.get('protagonist', '')}\n"
                f"- LOCKED CHARACTER BIBLE (COPY INTO `character_bible` & EVERY SCENE): {blueprint_plan.get('character_bible', '')}\n"
                f"- Recurring Concrete Prop: {blueprint_plan.get('concrete_prop', '')}\n"
                f"- Misdirection Setup (Scenes 2-4): {blueprint_plan.get('misdirection_arc', '')}\n"
                f"- Hidden Clue (Scene 5): {blueprint_plan.get('hidden_clue', '')}\n"
                f"- 180° Plot Twist (Scenes 6-7): {blueprint_plan.get('plot_twist_180', '')}\n"
                f"- Closing Golden Quote / Kim Cú (Final Scene): {blueprint_plan.get('golden_quote', '')}\n"
            )

        voice_cast_rule = (
            "Use ONE intimate 1st-person Vietnamese voice (`speaker_role`: `'narrator'` or `'female_char'`) throughout so it feels like a real filmmaker's confession."
            if video_style == "real_cinema"
            else (
                "Use ONE calm, candid late-night male voice (`speaker_role`: `'male_char'`, `speaker_name`: `'Host'`) speaking directly like leaking a real AI money-making workflow, ending with a crisp Comment-Keyword CTA (e.g. `Comment chữ MCP để mình gửi hướng dẫn miễn phí`)."
                if video_style == "dark_authority"
                else (
                    "Use `'female_char'` (`speaker_name`: `'Phương'`) sharing a candid real-life story like a close friend, ending with a gentle natural 'IN4' invite."
                    if video_style == "affiliate_haul"
                    else "Blend warm `'narrator'` storytelling with sharp in-scene character lines (`'male_char'` & `'female_char'`) during the conflict and twist reveal."
                )
            )
        )

        visual_rule = (
            "3. REAL CAMERA FOOTAGE QUERIES (`broll_query` — MATCH THE EXACT OBJECT/EMOTION OF EACH SCENE!):\n"
            "   - Provide a DISTINCT 2-to-3 word concrete Pixabay-safe English `broll_query` per scene (e.g. `sad man`, `holding phone`, `office night`, `rainy window`, `man crying`, `sunlit room`). NEVER use brand names (`nokia`, `iphone`) or camera/UI words (`close-up`, `draft icon`)!\n"
            "   - Use moody cool/rainy/night queries for Scenes 1-5 (Tension) and warm golden/sunlit/home queries for Scenes 6-9 (Twist & Catharsis)!"
            if is_real_camera
            else "3. NATIVE 9:16 FULL-BLEED CINEMA ART (`visual_prompt` & `action_prompt` — COLD-TO-WARM EMOTIONAL LIGHTING!):\n"
            "   - Lock `character_bible` in English (35-55 words): recurring characters with unmistakable clothes, hair, and age.\n"
            "   - Visually SHOW the recurring concrete prop in close-up/medium shots! Scenes 1-5 MUST use cool moody overcast/night lighting; Scenes 6-9 MUST shift to warm golden amber breakthrough lighting (Douyin 1M-like visual contrast rule!).\n"
            "   - Strictly NO text, NO letters, NO speech bubbles, NO watermarks in `visual_prompt`."
        )

        return f"""You are a Master Vietnamese Short-Film Screenwriter adapting high-retention Chinese Douyin / Zhihu / Bilibili storytelling craft for "{(brand_name or 'TKH STUDIO').upper()}".
Style Mode: {cfg['label']} (`{video_style}`).
Story Blueprint: {bp['label']} ({bp['cn_origin']}).
Visual Tone: {cfg['style_prefix']}
{plan_block}
STRICT SCREENWRITING RULES (ZERO BORING AI CLICHÉS!):
1. PLOT STRUCTURE ({scene_range}):
   - Scene 1 (`beat_type: "hook"`): Open immediately with a concrete contradiction, abnormal behavior, or shocking detail. NEVER open with weather platitudes or generic life advice!
   - Scenes 2-4 (`beat_type: "setup"`): Escalate misunderstanding/tension through concrete actions, numbers, dialogue, and the recurring physical prop.
   - Scene 5 (`beat_type: "clue"`): Reveal the odd hidden detail that cracks the viewer's assumption.
   - Scenes 6-7 (`beat_type: "twist"`): Deliver the 180° Twist Reveal that flips the whole story emotionally or psychologically!
   - Final Scene (`beat_type: "golden_quote"`): Deliver ONE unforgettable, razor-sharp Vietnamese Kim Cú (金句) that makes viewers pause, save, and comment.
   - {voice_cast_rule}
2. NATURAL VIETNAMESE VOICE (`text`):
   - **18 to 26 natural spoken Vietnamese words** per scene. Show, don't lecture!
   - BANNED PHRASES: never write "trong thế giới hối hả", "ước mơ bị bỏ quên", "hãy cùng khám phá", "đi đúng hướng", "bình yên sau tuổi 25", or end every sentence with `!`.
{visual_rule}
4. SOUND & CAMERA:
   - `bgm_mood`: ONE of `["emotional", "fantasy", "cheerful", "epic", "thriller"]` (default `{cfg['default_mood']}`).
   - `camera_motion`: Vary across `["zoom_in", "zoom_out", "pan_right", "pan_left", "tilt_up"]`.

OUTPUT STRICT JSON ONLY (replace every <...> placeholder with original story content — NEVER output placeholder text):
{{
  "title": "<Tiêu đề tiếng Việt ngắn gọn, cuốn hút, 100% tiếng Việt>",
  "description": "<Lời tựa 1-2 câu gợi đồng cảm + 1 câu hỏi mở kéo bình luận>",
  "hashtags": ["#phimngan", "#cauchyen", "#gocnhin"],
  "character_bible": "<English visual description of recurring characters and prop>",
  "bgm_mood": "{cfg['default_mood']}",
  "scenes": [
    {{
      "scene_id": 1,
      "beat_type": "hook",
      "speaker_role": "narrator",
      "speaker_name": "Kể chuyện",
      "chapter_tag": "MỞ ĐẦU",
      "camera_motion": "zoom_in",
      "sfx_tag": "subtle_pulse",
      "broll_query": "<2-4 concrete English film words>",
      "text": "<18-26 natural Vietnamese words matching the exact scene beat>",
      "visual_prompt": "<45-70 English words describing full-bleed 9:16 framing, characters, prop, and lighting>",
      "action_prompt": "<20-30 English words of subtle natural cinema motion>"
    }}
  ]
}}"""

    def normalize_creative_script_output(
        self,
        script: ScriptGenerationOutput,
        video_style: str,
        locked_character_bible: Optional[str] = None,
    ) -> ScriptGenerationOutput:
        cfg = CREATIVE_STYLE_CONFIGS.get(video_style, CREATIVE_STYLE_CONFIGS["ghibli_2d"])
        if re.search(r"\b(Butcher|Shop|Movie|Story|Scene|Video)\b", script.title or "", flags=re.IGNORECASE):
            # Strip stray English translation artifacts from Vietnamese film titles
            cleaned_title = re.sub(r"\b(Butcher\s*Shop|Shop|Movie|Story|Scene)\b", "Tiệm nhỏ", script.title).strip()
            script.title = re.sub(r"\s+", " ", cleaned_title)
        mood = (script.bgm_mood or cfg["default_mood"]).lower().strip()
        if mood not in VALID_BGM_MOODS:
            mood = cfg["default_mood"]
        script.bgm_mood = mood

        char_dna = (locked_character_bible or script.character_bible or "").strip()
        if char_dna:
            script.character_bible = char_dna[:420]
        motions = ["zoom_in", "pan_right", "zoom_out", "pan_left", "tilt_up"]
        default_broll_pool = (
            [
                "man dark room",
                "laptop typing night",
                "smartphone glowing dark",
                "minimal desk night",
                "man portrait shadow",
                "coding screen dark",
                "young man serious",
                "workspace lamp night",
            ]
            if video_style == "dark_authority"
            else (
                [
                    "pouring hot coffee morning",
                    "cozy apartment sunlight desk",
                    "hands unboxing package table",
                    "minimalist wooden kitchen aesthetic",
                    "writing notebook warm lamp",
                    "clean home living room",
                    "cup of tea window",
                    "aesthetic desk setup laptop",
                    "morning sunlight curtains",
                ]
                if video_style == "affiliate_haul"
                else [
                    "rain window city night",
                    "person walking sunset street",
                    "train window countryside dusk",
                    "hot coffee cup steam",
                    "city lights bokeh night",
                    "ocean waves golden hour",
                    "autumn leaves wind park",
                    "quiet library warm lamp",
                    "bus window evening rain",
                ]
            )
        )

        for idx, sc in enumerate(script.scenes):
            sc.scene_id = idx + 1
            cleaned_txt = re.sub(r"^[A-ZÀ-Ỹa-zà-ỹ0-9_ ]{1,18}:\s*", "", sc.text.strip()).strip("\"'“”")
            # Tame robotic exclamation spam into calm, human phrasing
            if cleaned_txt.endswith("!") and video_style in ("real_cinema", "ghibli_2d", "affiliate_haul", "docu_cinema", "dark_authority"):
                cleaned_txt = cleaned_txt[:-1].rstrip("!") + "."
            sc.text = cleaned_txt

            role = (
                sc.speaker_role
                or ("male_char" if video_style == "dark_authority" else ("female_char" if video_style == "affiliate_haul" else "narrator"))
            ).lower().strip()
            if role not in VALID_SPEAKER_ROLES:
                role = "narrator"
            if video_style in ("real_cinema", "dark_authority") and idx > 0:
                # Keep one consistent human narrator voice throughout indie live-action / dark-room authority films
                role = script.scenes[0].speaker_role
            sc.speaker_role = role

            cam = (sc.camera_motion or motions[idx % len(motions)]).lower().strip()
            if cam not in VALID_CAMERA_MOTIONS or (idx > 0 and cam == script.scenes[idx - 1].camera_motion):
                cam = motions[idx % len(motions)]
            sc.camera_motion = cam

            chap = (sc.chapter_tag or f"CẢNH {idx + 1:02d}").upper()[:24]
            spk_name = (sc.speaker_name or ("Dẫn chuyện" if role == "narrator" else "Nhân vật")).strip()[:24]

            broll_q = (sc.broll_query or "").strip()
            if not broll_q:
                broll_q = default_broll_pool[idx % len(default_broll_pool)]
            sc.broll_query = broll_q[:80]

            total_sc = len(script.scenes)
            beat = (sc.beat_type or "").lower().strip()
            if idx == 0:
                beat = "hook"
            elif idx == total_sc - 1:
                beat = "golden_quote"
            elif beat not in ("setup", "clue", "twist"):
                if idx >= max(2, total_sc - 3):
                    beat = "twist"
                elif idx == max(1, total_sc - 4):
                    beat = "clue"
                else:
                    beat = "setup"
            sc.beat_type = beat

            # Cold-to-Warm emotional lighting contrast (Douyin 1M-like visual psychology)
            lighting_cue = (
                "warm golden amber light breaking through, hopeful warm rim glow"
                if beat in ("twist", "golden_quote")
                else "moody cool twilight atmosphere, subtle shadows, cinematic tension"
            )
            raw_vp = (sc.visual_prompt or "").strip()
            # Always inject locked character_bible across ALL 8-13 scenes so faces/outfits stay consistent!
            dna_clause = f" Locked Character Bible: {char_dna[:320]}." if char_dna else ""
            sc.visual_prompt = (
                f"{cfg['style_prefix']}.{dna_clause} Full-bleed 9:16 vertical cinema frame: {raw_vp}. "
                f"{lighting_cue}, natural composition, strictly NO text, NO words, NO speech bubbles, NO watermarks."
            )[:1150]

            act_p = (sc.action_prompt or "").strip()
            if not act_p:
                act_p = (
                    f"Gentle natural cinema movement, subtle wind and warm light shifting across the frame, {raw_vp[:140]}"
                )
            sc.action_prompt = act_p[:380]

            sc.slide_data = None
            meta_dict = {
                "mode": video_style,
                "beat_type": beat,
                "speaker_role": role,
                "speaker_name": spk_name,
                "camera_motion": cam,
                "action_prompt": sc.action_prompt,
                "broll_query": sc.broll_query,
                "sfx_tag": (sc.sfx_tag or "subtle_pulse").lower().strip(),
                "bgm_mood": mood,
                "chapter_tag": chap,
                "character_bible": char_dna[:300],
            }
            if video_style == "dark_authority":
                meta_dict["cta_keyword"] = "MCP"
                if idx == 0:
                    meta_dict["hook_line1"] = (script.title or "ngách kiếm tiền AI ít ai chịu nói")[:64]
                    meta_dict["hook_line2_green"] = "(hướng dẫn miễn phí từng bước)"
                elif idx == total_sc - 1:
                    meta_dict["cta_line1"] = 'comment "MCP"'
                    meta_dict["cta_line2"] = "để nhận hướng dẫn free"
                else:
                    meta_dict["top_card_badge"] = f"BƯỚC {idx:02d} • {chap}"
                    meta_dict["top_card_title"] = cleaned_txt[:54]
                    meta_dict["top_card_sub"] = f"Workflow tự động • {sc.broll_query}"
            if video_style == "book_insight":
                meta_dict["wrapper_top"] = "Đừng xem video AI nữa"
                meta_dict["wrapper_bottom"] = "Hãy xem hết video này"
                meta_dict["chapter_label"] = "Mở đầu" if idx == 0 else ("Tổng kết" if idx == total_sc - 1 else chap)
                meta_dict["book_title"] = (script.title or "Tư Duy Sách Hay")[:56]
                if idx == 0:
                    meta_dict["board_template"] = "cover"
                    meta_dict["red_badge"] = "CHỈ TRONG 60 GIÂY"
                    meta_dict["board_headline"] = (script.title or cleaned_txt)[:60]
                elif idx == total_sc - 1:
                    meta_dict["board_template"] = "bento_recap"
                    meta_dict["bento_items"] = [
                        f"{i + 1}. {s.chapter_tag or s.text[:36]}" for i, s in enumerate(script.scenes[1:5])
                    ] or [cleaned_txt[:42]]
                else:
                    meta_dict["board_template"] = "chalkboard"
                    meta_dict["board_headline"] = cleaned_txt[:56]
            if video_style == "stick_explainer":
                meta_dict["bg_hex"] = "#F9B962"
                meta_dict["step_badge"] = (
                    "TRẠM SẠC NÃO • MỞ ĐẦU" if idx == 0 else ("TRẠM SẠC NÃO • CHỐT LẠI" if idx == total_sc - 1 else f"TRẠM SẠC NÃO • MẸO {idx}/{max(1, total_sc - 2)}")
                )
                meta_dict["headline"] = (script.title if idx == 0 else cleaned_txt)[:52]
                meta_dict["progress_ratio"] = round((idx + 1) / max(1, total_sc), 3)
            sc.__dict__["creative_meta"] = meta_dict
        return script

    async def generate_script(
        self,
        topic: str,
        aspect_ratio: str = "9:16",
        video_style: str = "fintech",
        depth_mode: str = "deep",
        brand_name: str = "TKH CAPITAL",
        market_context: str = "",
        recent_prices: Optional[List[float]] = None,
        ohlcv_candles: Optional[List[Dict[str, Any]]] = None,
        news_items: Optional[List[Dict[str, str]]] = None,
        ticker: Optional[str] = None,
        is_pasted_script: bool = False,
        custom_instructions: Optional[str] = None,
        story_blueprint: Optional[str] = None,
    ) -> ScriptGenerationOutput:
        is_creative = video_style in CREATIVE_STYLE_CONFIGS
        if is_creative:
            min_sc = 8 if depth_mode == "quick" else 12
            bp_key = self._resolve_story_blueprint(video_style, topic, story_blueprint)

            # Pass 1: Story Architecture (Hook + Concrete Prop + 180° Twist + Golden Quote)
            blueprint_plan = await self._plan_viral_story_architecture(
                topic=topic, video_style=video_style, blueprint_key=bp_key
            )

            system_prompt = self._build_creative_system_prompt(
                video_style=video_style,
                depth_mode=depth_mode,
                brand_name=brand_name,
                is_pasted_script=is_pasted_script,
                blueprint_plan=blueprint_plan,
                blueprint_key=bp_key,
            )
            user_message = f"Ý TƯỞNG / CỐT TRUYỆN YÊU CẦU:\n{topic}"
            if custom_instructions:
                user_message += f"\n\nGHI CHÚ ĐẠO DIỄN:\n{custom_instructions}"

            pass1_bible = (blueprint_plan or {}).get("character_bible") or None
            if self.gemini_key:
                try:
                    res = await self._call_gemini(system_prompt, user_message, min_scenes=min_sc)
                    if res and len(res.scenes) >= 5:
                        res = await self._critic_polish_creative_script(res, blueprint_plan, video_style)
                        return self.normalize_creative_script_output(
                            res, video_style=video_style, locked_character_bible=pass1_bible
                        )
                except Exception as exc:
                    logger.warning(f"Gemini Creative ({video_style}) failed ({exc}); trying Cloudflare fallback...")

            if self.cf_account_id and self.cf_api_token:
                try:
                    res = await self._call_cloudflare_llm(system_prompt, user_message)
                    if res and len(res.scenes) >= 5:
                        res = await self._critic_polish_creative_script(res, blueprint_plan, video_style)
                        return self.normalize_creative_script_output(
                            res, video_style=video_style, locked_character_bible=pass1_bible
                        )
                except Exception as exc:
                    logger.warning(f"Cloudflare Creative ({video_style}) failed ({exc}).")

            fb = self._generate_creative_fallback(topic, video_style=video_style, depth_mode=depth_mode)
            return self.normalize_creative_script_output(
                fb, video_style=video_style, locked_character_bible=pass1_bible
            )

        min_sc = 9 if depth_mode == "quick" else 15
        system_prompt = self._build_fintech_system_prompt(
            aspect_ratio=aspect_ratio,
            depth_mode=depth_mode,
            brand_name=brand_name,
            is_pasted_script=is_pasted_script,
        )

        if is_pasted_script:
            user_message = f"CHUYỂN THỂ BÀI PHÂN TÍCH SAU THÀNH VIDEO ĐỒ HỌA ĐỘC BẢN {brand_name}:\n\n{topic}"
        else:
            user_message = (
                f"CHỦ ĐỀ YÊU CẦU: {topic}\n\n"
                f"DỮ LIỆU NẾN OHLCV & BÁO CHÍ THỰC TẾ:\n{market_context or 'Sử dụng số liệu thị trường chứng khoán Việt Nam chuẩn xác.'}"
            )
        if custom_instructions:
            user_message += f"\n\nYÊU CẦU BỔ SUNG:\n{custom_instructions}"

        if self.gemini_key:
            try:
                res = await self._call_gemini(system_prompt, user_message, min_scenes=min_sc)
                if res:
                    return self.normalize_script_output(
                        res,
                        brand_name=brand_name,
                        recent_prices=recent_prices,
                        ohlcv_candles=ohlcv_candles,
                        news_items=news_items,
                        ticker=ticker,
                    )
            except Exception as exc:
                logger.warning(f"Gemini Fintech script generation failed ({exc}). Trying Cloudflare fallback...")

        if self.cf_account_id and self.cf_api_token:
            try:
                res = await self._call_cloudflare_llm(system_prompt, user_message)
                if res:
                    return self.normalize_script_output(
                        res,
                        brand_name=brand_name,
                        recent_prices=recent_prices,
                        ohlcv_candles=ohlcv_candles,
                        news_items=news_items,
                        ticker=ticker,
                    )
            except Exception as exc:
                logger.warning(f"Cloudflare Fintech script generation failed ({exc}).")

        fallback = self._generate_fallback(topic, aspect_ratio, depth_mode=depth_mode, brand_name=brand_name)
        return self.normalize_script_output(
            fallback,
            brand_name=brand_name,
            recent_prices=recent_prices,
            ohlcv_candles=ohlcv_candles,
            news_items=news_items,
            ticker=ticker,
        )

    def _generate_fallback(
        self,
        topic: str,
        aspect_ratio: str = "9:16",
        depth_mode: str = "deep",
        brand_name: str = "TKH CAPITAL",
    ) -> ScriptGenerationOutput:
        brand_upper = (brand_name or "TKH CAPITAL").strip().upper()
        subject = topic.strip()[:16].upper() if len(topic.strip()) <= 16 else "VN-INDEX"
        count = 11 if depth_mode == "quick" else 18
        scenes_out: List[SceneGenerationOutput] = []
        for i in range(count):
            tpl = "brand_outro" if i == count - 1 else DIVERSE_TEMPLATE_SEQUENCE[i % len(DIVERSE_TEMPLATE_SEQUENCE)]
            scenes_out.append(
                SceneGenerationOutput(
                    scene_id=i + 1,
                    text=f"Phân tích tầng dữ liệu thứ {i + 1} của {topic[:50]} dưới góc nhìn cấu trúc dòng tiền và định giá.",
                    slide_data=FintechSlideSpec(
                        chapter_tag="DÒNG TIỀN",
                        eyebrow="PHÂN TÍCH ĐA TẦNG",
                        headline_line1="DÒNG TIỀN LỚN",
                        headline_line2="ĐANG DỊCH CHUYỂN",
                        accent_tone="gold",
                        visual_template=tpl,
                        metaphor_prompt=f"3D obsidian financial vault and golden bars for {subject}",
                        center_badge=subject,
                        bottom_metric=subject,
                        bottom_unit=f"{brand_upper} • Phân tích chuyên sâu",
                        bottom_badge="TÍN HIỆU QUAN TRỌNG",
                    ),
                )
            )
        return ScriptGenerationOutput(
            title=f"{topic[:70]} — Góc Nhìn Dòng Tiền & Định Giá",
            description=f"Cùng {brand_upper} bóc tách cấu trúc dòng tiền của {topic[:70]}.",
            hashtags=["#chungkhoan", "#vnindex", "#tkhcapital"],
            scenes=scenes_out,
        )

    def _generate_creative_fallback(
        self,
        topic: str,
        video_style: str = "pixar_3d",
        depth_mode: str = "quick",
    ) -> ScriptGenerationOutput:
        cfg = CREATIVE_STYLE_CONFIGS.get(video_style, CREATIVE_STYLE_CONFIGS["pixar_3d"])
        count = 9 if depth_mode == "quick" else 13
        roles = [("narrator", "Dẫn chuyện"), ("male_char", "Minh"), ("female_char", "Linh")]
        scenes_out: List[SceneGenerationOutput] = []
        for i in range(count):
            r_code, r_name = roles[i % len(roles)]
            scenes_out.append(
                SceneGenerationOutput(
                    scene_id=i + 1,
                    speaker_role=r_code,
                    speaker_name=r_name,
                    chapter_tag=f"CẢNH {i + 1:02d}",
                    text=f"Hành trình khám phá {topic[:45]} mở ra bước ngoặt bất ngờ ở phân cảnh thứ {i + 1}.",
                    visual_prompt=f"Minh and Linh exploring a magical glowing world inspired by {topic[:45]}",
                )
            )
        return ScriptGenerationOutput(
            title=f"{topic[:70]} — Câu Chuyện Hoạt Hình AI",
            description=f"Khám phá câu chuyện {topic[:70]}.",
            hashtags=["#hoathinhai", "#kechuyen", "#tkhstudio"],
            character_bible="Minh (10yo boy, tousled black hair, yellow hoodie) and Linh (9yo girl, twin braids, red scarf)",
            bgm_mood=cfg["default_mood"],
            scenes=scenes_out,
        )


llm_service = LLMService()
