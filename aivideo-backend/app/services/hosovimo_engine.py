"""
HỒ SƠ VĨ MÔ Studio — Self-Contained Production Broadcast Documentary Engine
1080x1920 | Midnight Slate x Electric Amber Gold x Radar Cyan x Signal Crimson
- Real Esri World Imagery z=17 satellite pin -> Real Pixabay 1080p B-roll
- 9 data-driven broadcast motion-graphic templates + 12 studio cutout props
- Locked Northern Hanoi narrator (voice_sfvz876qgbj2) via 3 short blocks + per-block word sync
- Investigative documentary BGM + transition SFX mastered to -13.2 LUFS
"""

import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
import difflib
import gc
import hashlib
import json
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from io import BytesIO
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from app.core.config import settings

logger = logging.getLogger(__name__)

W, H = 1080, 1920
SR = 24000

# Signature HỒ SƠ VĨ MÔ Brand Palette
C_BG_DARK = (11, 16, 24)      # #0B1018
C_BG_DEEP = (8, 12, 20)
C_GRID = (22, 34, 48)
C_AMBER = (245, 166, 35)      # #F5A623
C_GOLD_BRIGHT = (255, 206, 86)
C_CYAN = (34, 211, 238)       # #22D3EE
C_RED = (239, 68, 68)         # #EF4444
C_MINT = (110, 231, 183)
C_PAPER = (244, 239, 230)
C_INK = (18, 22, 30)
C_WHITE = (248, 250, 252)

BASE_DIR = Path(__file__).resolve().parents[2]
ASSETS_DIR = BASE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
PROPS_DIR = ASSETS_DIR / "hosovimo_props"
BGM_MP3 = ASSETS_DIR / "audio" / "bgm_intel_doc_pulse.mp3"
VOICES_CFG = ASSETS_DIR / "audio" / "voices_north_vn.json"

DEFAULT_VOICES: Dict[str, Dict[str, Any]] = {
    "north_male": {
        "id": "north_male",
        "label": "Nam Miền Bắc (Hà Nội)",
        "desc": "Ấm áp, sắc bén, kể chuyện cuốn",
        "voice_id": "voice_sfvz876qgbj2",
        "prebuilt_voice": "Orus",
        "edge_voice": "vi-VN-NamMinhNeural",
        "speed": 1.07,
        "style": (
            "Giọng nam miền Bắc Hà Nội ấm áp, thân thiện, thông minh, sắc bén như host "
            "phân tích kể chuyện; nhịp tự nhiên, nhấn rõ các con số, tuyệt đối giữ chất giọng Bắc chuẩn."
        ),
        "style_en": (
            "Narrate in a warm, sharp, engaging Northern Vietnamese (Hanoi) male documentary host voice "
            "with natural brisk pacing and clear emphasis on numbers"
        ),
        "preview_file": "voice_preview_north_male.mp3",
    },
    "north_female": {
        "id": "north_female",
        "label": "Nữ Miền Bắc (Hà Nội)",
        "desc": "Trong trẻo, rõ chữ, truyền cảm",
        "voice_id": "voice_dmvvt0jlrneo",
        "prebuilt_voice": "Kore",
        "edge_voice": "vi-VN-HoaiMyNeural",
        "speed": 1.06,
        "style": (
            "Giọng nữ miền Bắc Hà Nội trong trẻo, tự tin, gần gũi và lôi cuốn như biên tập viên "
            "kể chuyện TikTok; nhịp gãy gọn, nhấn rõ số liệu, tuyệt đối giữ 100% chất giọng Bắc Hà Nội chuẩn."
        ),
        "style_en": (
            "Narrate in a clear, warm, confident Northern Vietnamese (Hanoi) female storytelling host voice "
            "with crisp articulation and engaging rhythm"
        ),
        "preview_file": "voice_preview_north_female.mp3",
    },
}


def get_voice_catalog() -> Dict[str, Dict[str, Any]]:
    data = {k: dict(v) for k, v in DEFAULT_VOICES.items()}
    if VOICES_CFG.exists():
        try:
            loaded = json.loads(VOICES_CFG.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for k, v in loaded.items():
                    if isinstance(v, dict) and v.get("voice_id"):
                        data[k] = {**data.get(k, {}), **v}
        except Exception:
            pass
    return data


THEME_CATALOG: Dict[str, Dict[str, Any]] = {
    "amber_night": {
        "id": "amber_night",
        "label": "Vàng Đêm · Phân tích",
        "hex": "#F5A623",
        "bg_dark": (11, 16, 24),
        "grid": (22, 34, 48),
        "accent": (245, 166, 35),
        "accent2": (34, 211, 238),
        "alert": (239, 68, 68),
    },
    "cyan_radar": {
        "id": "cyan_radar",
        "label": "Xanh Radar · Công nghệ",
        "hex": "#22D3EE",
        "bg_dark": (7, 17, 30),
        "grid": (18, 38, 58),
        "accent": (34, 211, 238),
        "accent2": (245, 166, 35),
        "alert": (244, 63, 94),
    },
    "crimson_pulse": {
        "id": "crimson_pulse",
        "label": "Đỏ Tin Nóng · Cảnh báo",
        "hex": "#F43F5E",
        "bg_dark": (16, 11, 20),
        "grid": (38, 22, 34),
        "accent": (244, 63, 94),
        "accent2": (250, 204, 21),
        "alert": (239, 68, 68),
    },
}

FRAME_STYLE_CATALOG: List[Dict[str, str]] = [
    {"id": "tiktok_frame", "label": "Khung TikTok chuẩn", "desc": "Viền mảnh + thanh tiêu đề trên + phụ đề vùng an toàn"},
    {"id": "minimal_clean", "label": "Tối giản (không viền)", "desc": "Bỏ khung viền & thanh trên, chỉ giữ tiến độ + phụ đề"},
]


def _parse_hex_rgb(val: Any) -> Optional[Tuple[int, int, int]]:
    s = str(val or "").strip().lstrip("#")
    if len(s) != 6:
        return None
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return None


def _rgb_luma(rgb: Tuple[int, int, int]) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def _get_theme(episode: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    ep = episode or {}
    tid = ep.get("theme_id") or "amber_night"
    base = dict(THEME_CATALOG.get(tid, THEME_CATALOG["amber_night"]))
    pal = ep.get("palette")
    if isinstance(pal, dict):
        bg = _parse_hex_rgb(pal.get("bg_dark"))
        acc = _parse_hex_rgb(pal.get("accent"))
        acc2 = _parse_hex_rgb(pal.get("accent2"))
        if bg and _rgb_luma(bg) <= 48:
            base["bg_dark"] = bg
            base["grid"] = (min(255, bg[0] + 14), min(255, bg[1] + 18), min(255, bg[2] + 24))
        if acc and _rgb_luma(acc) >= 110:
            base["accent"] = acc
        if acc2 and _rgb_luma(acc2) >= 110:
            base["accent2"] = acc2
    return base
STORAGE_ROOT = Path("/tmp/aivideo_storage")

LOCATION_PRESETS: Dict[str, Dict[str, Any]] = {
    "hanoi_center": {"label": "Hà Nội · Trần Nhân Tông / Hoàn Kiếm", "lat": 21.0183, "lon": 105.8473, "pin_title": "HÀ NỘI · VIỆT NAM", "pin_sub": "TÂM ĐIỂM TÀI CHÍNH"},
    "hcmc_shtp": {"label": "TP.HCM · Khu Công nghệ cao (SHTP)", "lat": 10.8548, "lon": 106.7924, "pin_title": "KHU CNC TP.HCM · VN", "pin_sub": "TÂM ĐIỂM BÁN DẪN"},
    "hcmc_d1": {"label": "TP.HCM · Quận 1 / Phố Tài chính", "lat": 10.7725, "lon": 106.7042, "pin_title": "TP. HỒ CHÍ MINH · VN", "pin_sub": "TRUNG TÂM KINH TẾ"},
    "bacninh_ip": {"label": "Bắc Ninh · KCN Yên Phong (Amkor/Samsung)", "lat": 21.2136, "lon": 105.9722, "pin_title": "BẮC NINH · VIỆT NAM", "pin_sub": "CỨ ĐIỂM CÔNG NGHỆ"},
    "beijing_cbd": {"label": "Bắc Kinh · Khu Tài chính CBD", "lat": 39.9087, "lon": 116.4589, "pin_title": "BẮC KINH · TRUNG QUỐC", "pin_sub": "ĐỊA KINH TẾ CHÂU Á"},
    "shanghai_lujiazui": {"label": "Thượng Hải · Phố Đông Lujiazui", "lat": 31.2397, "lon": 121.4998, "pin_title": "THƯỢNG HẢI · TRUNG QUỐC", "pin_sub": "CẢNG TÀI CHÍNH"},
    "silicon_valley": {"label": "Thung lũng Silicon · Santa Clara (Mỹ)", "lat": 37.3708, "lon": -121.9669, "pin_title": "SILICON VALLEY · MỸ", "pin_sub": "THỦ PHỦ CHIP AI"},
    "singapore_mbs": {"label": "Singapore · Marina Bay Tài chính", "lat": 1.2834, "lon": 103.8607, "pin_title": "SINGAPORE · ĐÔNG NAM Á", "pin_sub": "TRUNG TÂM VỐN KHU VỰC"},
}

PROP_CATALOG: List[Dict[str, str]] = [
    {"id": "gold", "label": "Vàng thỏi 9999"},
    {"id": "condo", "label": "Tòa chung cư hiện đại"},
    {"id": "vault", "label": "Két sắt & Sổ lãi suất"},
    {"id": "genz", "label": "Người trẻ & Chìa khóa nhà"},
    {"id": "compass", "label": "La bàn tài chính"},
    {"id": "gpu", "label": "Chip GPU AI Silicon"},
    {"id": "wafer", "label": "Đĩa bán dẫn bị khóa cấm vận"},
    {"id": "euv", "label": "Thấu kính quang khắc EUV"},
    {"id": "rack", "label": "Tủ máy chủ AI Data Center"},
    {"id": "vnmap", "label": "Bản đồ mạch chip Việt Nam"},
    {"id": "cash", "label": "Xấp tiền mặt dòng tiền"},
    {"id": "signpost", "label": "Biển chỉ đường ngã rẽ"},
]

TEMPLATE_CATALOG: List[Dict[str, str]] = [
    {"id": "satellite_broll", "label": "01 · Vệ tinh thật → B-roll + 3 chỉ số"},
    {"id": "dossier_card", "label": "02 · Thẻ hồ sơ giấy kem + Highlight + Đạo cụ"},
    {"id": "bar_comparison", "label": "03 · Biểu đồ cột ngang đối chiếu + Thẻ số"},
    {"id": "trend_crash_chart", "label": "04 · Biểu đồ đường Đỉnh → Đáy + Tỷ giá"},
    {"id": "donut_metrics", "label": "05 · Vòng đồng hồ % + 3 thanh thu nhập"},
    {"id": "balance_scale", "label": "06 · Cân vật lý vàng 2 đĩa + Dòng tiền bay"},
    {"id": "two_cards", "label": "07 · Đạo cụ tâm điểm + 2 thẻ trụ cột song song"},
    {"id": "stress_meter", "label": "08 · Thẻ kiểm chứng khoảng cách + 3 mũi nhọn"},
    {"id": "crossroads_cta", "label": "09 · Ngã rẽ 2 phe tranh luận + CTA cuối"},
]

STARTER_PROMPTS: List[Dict[str, Any]] = [
    {
        "title": "Kinh tế · Giá nhà 6–7 tỷ & Lương 11 triệu",
        "location": "hanoi_center",
        "broll_query": "hanoi city buildings traffic aerial",
        "reference_url": "https://www.tiktok.com/@tinhbao.thitruong/video/7696851934577315088",
        "theme_id": "amber_night",
        "topic": (
            "Phân tích nghịch lý giá nhà và thu nhập cuối năm: Chung cư mở bán mới Hà Nội 102–128 tr/m², "
            "căn 60m² giá 6–7 tỷ trong khi lương trung bình người trẻ thành thị chỉ 11,2 tr/tháng. "
            "Trong khi đó vàng SJC biến động mạnh, chứng chỉ tiền gửi 8,4–9,1%/năm. "
            "Rút ra 3 nguyên tắc giữ tiền thông minh và đặt câu hỏi tranh luận cuối video: nên vay mua nhà hay thuê nhà đầu tư?"
        ),
    },
    {
        "title": "Công nghệ · Cuộc chiến Chip AI Mỹ – Trung",
        "location": "hcmc_shtp",
        "broll_query": "microchip processor circuit board technology",
        "reference_url": "",
        "theme_id": "cyan_radar",
        "topic": (
            "Giải mã cuộc đua cấm vận chip AI Mỹ – Trung và cơ hội của Việt Nam: Nvidia bị siết xuất khẩu chip cao cấp, "
            "Huawei tự làm chip Ascend nhưng kẹt công nghệ quang khắc EUV. "
            "Các hãng bán dẫn dịch chuyển chuỗi cung ứng sang Đông Nam Á, ngành bán dẫn Việt Nam tăng tốc nhưng cần giải bài toán nhân lực kỹ sư. "
            "Đặt câu hỏi: Việt Nam có bứt phá thành trung tâm chip mới trong 5 năm tới không?"
        ),
    },
    {
        "title": "Kinh doanh · Làn sóng xả hàng giá rẻ & Chủ shop VN",
        "location": "shanghai_lujiazui",
        "broll_query": "container ship cargo port factory industry",
        "reference_url": "",
        "theme_id": "crimson_pulse",
        "topic": (
            "Vì sao hàng giá siêu rẻ tràn ngập sàn thương mại điện tử và các shop bán lẻ truyền thống lao đao? "
            "Phân tích dư thừa công suất nhà máy, cuộc chiến giá hủy diệt biên lợi nhuận, và 3 hướng đi sống sót cho người kinh doanh nhỏ: "
            "bán ngách giải quyết nỗi đau thật, xây thương hiệu cá nhân và tối ưu trải nghiệm hậu mãi."
        ),
    },
]


def _sanitize_text(s: str) -> str:
    """Replace glyphs missing from BeVietnamPro (arrows, emojis) with clean Vietnamese/ASCII equivalents."""
    if not s:
        return ""
    s = s.replace("→", " sang ").replace("->", " sang ").replace("—", " - ").replace("–", "-")
    # Strip emojis outside BMP so Pillow never draws tofu boxes
    s = "".join(ch for ch in s if ord(ch) <= 0xFFFF)
    return re.sub(r"\s+", " ", s).strip()


def ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def ease_out_back(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)


def get_font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        FONTS_DIR / f"BeVietnamPro-{weight}.ttf",
        Path(f"/usr/share/fonts/truetype/be-vietnam-pro/BeVietnamPro-{weight}.ttf"),
        FONTS_DIR / "BeVietnamPro-Bold.ttf",
        Path("/usr/share/fonts/truetype/be-vietnam-pro/BeVietnamPro-Bold.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for p in candidates:
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def _mix_rgb(fg: Tuple[int, ...], bg: Tuple[int, int, int] = C_BG_DARK, alpha: Optional[float] = None) -> Tuple[int, int, int]:
    if alpha is None:
        a = (fg[3] / 255.0) if len(fg) >= 4 else 1.0
    else:
        a = alpha
    return (
        int(fg[0] * a + bg[0] * (1.0 - a)),
        int(fg[1] * a + bg[1] * (1.0 - a)),
        int(fg[2] * a + bg[2] * (1.0 - a)),
    )


def draw_rounded(d: ImageDraw.ImageDraw, box: Tuple[int, int, int, int], radius: int, fill: Any, outline: Any = None, width: int = 0) -> None:
    if d.mode == "RGB":
        if isinstance(fill, tuple) and len(fill) == 4:
            fill = None if fill[3] == 0 else _mix_rgb(fill)
        if isinstance(outline, tuple) and len(outline) == 4:
            outline = None if outline[3] == 0 else _mix_rgb(outline)
    d.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def draw_c_text(d: ImageDraw.ImageDraw, cx: int, y: int, txt: str, fnt: ImageFont.FreeTypeFont, fill: Tuple[int, ...]) -> None:
    txt = _sanitize_text(txt)
    tw = d.textlength(txt, font=fnt)
    d.text((cx - tw / 2.0, y), txt, font=fnt, fill=fill)


def wrap_text_px(d: ImageDraw.ImageDraw, txt: str, fnt: ImageFont.FreeTypeFont, max_w: int, max_lines: int = 3) -> List[str]:
    words = _sanitize_text(txt).split()
    if not words:
        return []
    lines: List[str] = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        if d.textlength(test, font=fnt) <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    lines.append(cur)
    return lines[:max_lines]


def load_sticker_prop(prop_id: str, max_dim: int = 500, border_px: int = 8) -> Image.Image:
    p = PROPS_DIR / f"{prop_id}.jpg"
    if not p.exists():
        p = PROPS_DIR / "compass.jpg"
    im = Image.open(p).convert("RGBA")
    arr = np.array(im)
    # Clean near-white studio background chroma removal
    white_mask = (arr[:, :, 0] > 238) & (arr[:, :, 1] > 238) & (arr[:, :, 2] > 238)
    arr[white_mask, 3] = 0
    im = Image.fromarray(arr)
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    if border_px > 0:
        pad = border_px + 6
        out = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
        alpha = im.split()[3]
        dilated = alpha.filter(ImageFilter.MaxFilter(border_px * 2 + 1))
        outline_img = Image.new("RGBA", im.size, (255, 255, 255, 255))
        outline_img.putalpha(dilated)
        out.paste(outline_img, (pad, pad), outline_img)
        out.paste(im, (pad, pad), im)
        return out
    return im


_PASTE_CACHE: Dict[Tuple[int, int, int], Image.Image] = {}


def paste_centered(canvas: Image.Image, img: Image.Image, cx: int, cy: int, scale: float = 1.0, angle: float = 0.0) -> None:
    s_key = int(round(scale * 100))
    a_key = int(round(angle * 10))
    if s_key == 100 and a_key == 0:
        im = img
    else:
        ckey = (id(img), s_key, a_key)
        im = _PASTE_CACHE.get(ckey)
        if im is None:
            im = img
            if abs(scale - 1.0) > 0.01:
                nw = max(4, int(im.width * scale))
                nh = max(4, int(im.height * scale))
                im = im.resize((nw, nh), Image.Resampling.LANCZOS)
            if abs(angle) > 0.2:
                im = im.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
            if len(_PASTE_CACHE) < 64:
                _PASTE_CACHE[ckey] = im
    x = int(cx - im.width / 2)
    y = int(cy - im.height / 2)
    canvas.paste(im, (x, y), im if im.mode == "RGBA" else None)


def make_tilted_tag(text: str, bg: Tuple[int, int, int], fg: Tuple[int, int, int], font_size: int = 30, angle: float = -5.0) -> Image.Image:
    text = _sanitize_text(text)
    fnt = get_font("Black", font_size)
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tw = int(tmp.textlength(text, font=fnt))
    bw, bh = tw + 46, font_size + 28
    card = Image.new("RGBA", (bw + 24, bh + 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((12, 12, 12 + bw, 12 + bh), radius=12, fill=bg + (248,), outline=(255, 255, 255, 210), width=3)
    d.text((12 + 23, 12 + 12), text, font=fnt, fill=fg + (255,))
    return card.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)


def build_midnight_radar_canvas(theme: Optional[Dict[str, Any]] = None) -> Image.Image:
    th = theme or THEME_CATALOG["amber_night"]
    bg_dark = th["bg_dark"]
    grid_col = th["grid"]
    acc = th["accent"]
    acc2 = th["accent2"]
    im = Image.new("RGB", (W, H), bg_dark)
    d = ImageDraw.Draw(im)
    for x in range(0, W, 60):
        d.line([(x, 0), (x, H)], fill=grid_col, width=1)
    for y in range(0, H, 60):
        d.line([(0, y), (W, y)], fill=grid_col, width=1)
    # Soft ambient top & center spotlight
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dg = ImageDraw.Draw(glow)
    dg.ellipse((140, 120, 940, 920), fill=(acc2[0], acc2[1], acc2[2], 18))
    dg.ellipse((160, 720, 920, 1480), fill=(acc[0], acc[1], acc[2], 16))
    glow = glow.filter(ImageFilter.GaussianBlur(80))
    im.paste(glow, (0, 0), glow)
    return im


def apply_whip_blur(rgb_img: Image.Image, radius: int, rgb_split: int = 0) -> Image.Image:
    if radius < 2:
        return rgb_img
    # Fast horizontal directional streak via resize squeeze-stretch + subtle RGB split
    w, h = rgb_img.size
    sw = max(40, int(w / max(1.2, 1.0 + radius * 0.22)))
    out = rgb_img.resize((sw, h), Image.Resampling.BILINEAR).resize((w, h), Image.Resampling.BILINEAR)
    if rgb_split >= 2:
        r, g, b = out.split()
        r = ImageChops.offset(r, rgb_split, 0)
        b = ImageChops.offset(b, -rgb_split, 0)
        out = Image.merge("RGB", (r, g, b))
    return out


def fetch_esri_satellite(lat: float, lon: float, out_jpg: Path, z: int = 17, cache_key: Optional[str] = None) -> Path:
    if out_jpg.exists():
        return out_jpg
    cached_path = (STORAGE_ROOT / "esri_cache" / f"{cache_key}_z{z}.jpg") if cache_key else None
    if cached_path and cached_path.exists() and cached_path.stat().st_size > 10_000:
        shutil.copyfile(cached_path, out_jpg)
        return out_jpg

    n = 2 ** z
    xt = (lon + 180.0) / 360.0 * n
    yt = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    cx, cy = int(xt), int(yt)
    fx, fy = xt - cx, yt - cy
    rx, ry = 2, 4  # 1280 x 2304 (> 1140 x 2028 -> zero black edges!)
    grid = Image.new("RGB", ((2 * rx + 1) * 256, (2 * ry + 1) * 256), C_BG_DARK)
    headers = {"User-Agent": "Mozilla/5.0"}

    coords = [(dx, dy) for dy in range(-ry, ry + 1) for dx in range(-rx, rx + 1)]

    def _grab(coord: Tuple[int, int]) -> Tuple[int, int, Optional[bytes]]:
        dx, dy = coord
        url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{cy + dy}/{cx + dx}"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=6) as resp:
                return dx, dy, resp.read()
        except Exception as exc:
            logger.warning("Esri tile fetch warn (%s,%s): %s", dx, dy, exc)
            return dx, dy, None

    with ThreadPoolExecutor(max_workers=6) as pool:
        for dx, dy, data in pool.map(_grab, coords):
            if data:
                try:
                    tile = Image.open(BytesIO(data)).convert("RGB")
                    grid.paste(tile, ((dx + rx) * 256, (dy + ry) * 256))
                except Exception:
                    pass

    px = int((rx + fx) * 256)
    py = int((ry + fy) * 256)
    cw, ch = 1140, 2028
    left = max(0, min(grid.width - cw, px - cw // 2))
    top = max(0, min(grid.height - ch, py - ch // 2))
    crop = grid.crop((left, top, left + cw, top + ch))
    crop = ImageEnhance.Sharpness(ImageEnhance.Contrast(crop).enhance(1.08)).enhance(1.12)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    crop.save(out_jpg, quality=92)
    if cached_path:
        try:
            cached_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_c = cached_path.with_suffix(".tmp.jpg")
            shutil.copyfile(out_jpg, tmp_c)
            tmp_c.replace(cached_path)
        except Exception:
            pass
    return out_jpg


def fetch_pixabay_broll_frames(query: str, work_dir: Path, fps_out: int = 6, max_sec: float = 4.5) -> List[Path]:
    """Download lightweight Pixabay B-roll and extract 720x1280 JPEG frames (cached by query)."""
    norm_q = (query or "city skyline aerial").strip().lower()
    cache_dir = STORAGE_ROOT / "broll_cache" / f"{hashlib.sha1(norm_q.encode('utf-8')).hexdigest()[:10]}_{fps_out}"
    cached = sorted(cache_dir.glob("broll_*.jpg")) if cache_dir.is_dir() else []
    if len(cached) >= 12:
        return cached

    pb_key = settings.PIXABAY_API_KEY
    mp4_path = work_dir / "broll_src.mp4"
    ff_threads = os.getenv("FFMPEG_THREADS", "2")
    if pb_key and not mp4_path.exists():
        for q in [query, "city skyline aerial buildings"]:
            if not q:
                continue
            try:
                url = f"https://pixabay.com/api/videos/?key={pb_key}&q={urllib.parse.quote(q)}&per_page=6"
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    hits = json.loads(r.read()).get("hits", [])
                for hit in hits:
                    if hit.get("duration", 0) >= 4:
                        vids = hit.get("videos") or {}
                        # Prefer tiny/small for sub-10s download & decode on low-CPU VMs
                        v = vids.get("tiny") or vids.get("small") or vids.get("medium") or vids.get("large")
                        if v and v.get("url"):
                            req2 = urllib.request.Request(v["url"], headers={"User-Agent": "Mozilla/5.0"})
                            with urllib.request.urlopen(req2, timeout=14) as r2, open(mp4_path, "wb") as wf:
                                shutil.copyfileobj(r2, wf, 65536)
                            break
                if mp4_path.exists() and mp4_path.stat().st_size > 10_000:
                    break
            except Exception as exc:
                logger.warning("Pixabay B-roll warn (%s): %s", q, exc)

    frame_paths: List[Path] = []
    if mp4_path.exists() and mp4_path.stat().st_size > 10_000:
        out_pat = str(work_dir / "broll_%04d.jpg")
        vf = (
            f"fps={fps_out},scale=720:1280:force_original_aspect_ratio=increase,"
            "crop=720:1280,eq=contrast=1.08:saturation=0.92:brightness=-0.04"
        )
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-threads", ff_threads, "-t", f"{max_sec:.2f}", "-i", str(mp4_path), "-vf", vf, "-q:v", "5", out_pat],
            check=False,
        )
        frame_paths = sorted(work_dir.glob("broll_*.jpg"))
        try:
            mp4_path.unlink(missing_ok=True)
        except Exception:
            pass
        if len(frame_paths) >= 12:
            try:
                tmp_c = cache_dir.with_name(cache_dir.name + ".tmp")
                shutil.rmtree(tmp_c, ignore_errors=True)
                tmp_c.mkdir(parents=True, exist_ok=True)
                for fp in frame_paths:
                    shutil.copyfile(fp, tmp_c / fp.name)
                if not cache_dir.exists():
                    tmp_c.replace(cache_dir)
                else:
                    shutil.rmtree(tmp_c, ignore_errors=True)
            except Exception:
                pass
    return frame_paths


def _save_pcm_or_wav(raw_bytes: bytes, mime_type: str, out_wav: Path) -> None:
    """Persist RIFF WAV directly or wrap headerless L16 PCM (Gemini 3.1/2.5 TTS) into a valid WAV."""
    if raw_bytes[:4] == b"RIFF":
        out_wav.write_bytes(raw_bytes)
        return
    mt = (mime_type or "").lower()
    rate_m = re.search(r"rate=(\d+)", mt)
    ch_m = re.search(r"channels=(\d+)", mt)
    sr = int(rate_m.group(1)) if rate_m else 24000
    ch = int(ch_m.group(1)) if ch_m else 1
    pcm = raw_bytes[:-1] if (len(raw_bytes) % 2) else raw_bytes
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(ch)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)


def _wav_duration_sec(wav_path: Path) -> float:
    try:
        with wave.open(str(wav_path), "rb") as wf:
            return wf.getnframes() / float(max(1, wf.getframerate()))
    except Exception:
        return 0.0


def _synth_full_voiceover(
    text: str,
    out_wav: Path,
    voice_id: Optional[str] = None,
    speed: Optional[float] = None,
    voice_key: str = "north_male",
) -> str:
    """Synthesize the ENTIRE episode in ONE atomic 1-shot API call so 100% of the video uses ONE single voice."""
    t0 = time.monotonic()
    src_wav = out_wav.with_suffix(".src.wav")
    src_mp3 = out_wav.with_suffix(".src.mp3")
    gk = settings.GEMINI_API_KEY
    catalog = get_voice_catalog()
    vcfg = catalog.get(voice_key, catalog["north_male"])
    resolved_voice_id = voice_id or vcfg["voice_id"]
    prebuilt_voice = vcfg.get("prebuilt_voice", "Orus" if voice_key != "north_female" else "Kore")
    resolved_speed = speed if speed is not None else float(vcfg.get("speed", 1.07))
    style = vcfg["style"]
    style_en = vcfg.get("style_en", "Narrate in a warm, natural Northern Vietnamese (Hanoi) documentary host voice")
    edge_voice = vcfg.get("edge_voice", "vi-VN-NamMinhNeural")
    expected_min_dur = max(1.2, len(text.split()) * 0.11)

    src_audio: Optional[Path] = None
    provider = ""

    if gk:
        # Tier 1 & 2: Gemini 3.8 TTS (exact locked Hanoi studio voice_id, 16k output tokens -> full episode 1-shot)
        for model in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"):
            payload = {
                "model": model,
                "input": [{
                    "type": "user_input",
                    "content": [{
                        "type": "text",
                        "text": text,
                        "annotations": [{"type": "speech_metadata", "style": style}],
                    }],
                }],
                "response_format": {"type": "audio", "mime_type": "audio/wav"},
                "generation_config": {"speech_config": [{"voice": resolved_voice_id}]},
            }
            for attempt in range(2):
                try:
                    req = urllib.request.Request(
                        "https://generativelanguage.googleapis.com/v1beta/interactions",
                        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                        headers={"x-goog-api-key": gk, "Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=110) as resp:
                        body = json.loads(resp.read().decode("utf-8"))
                    blocks = [
                        it for st in body.get("steps", []) if st.get("type") == "model_output"
                        for it in st.get("content", []) if it.get("type") == "audio" and it.get("data")
                    ]
                    if blocks:
                        raw = base64.b64decode(blocks[-1]["data"])
                        _save_pcm_or_wav(raw, blocks[-1].get("mime_type", "audio/wav"), src_wav)
                        if _wav_duration_sec(src_wav) >= expected_min_dur:
                            src_audio = src_wav
                            provider = f"{model}:{resolved_voice_id}"
                            break
                        logger.warning("[TTS-1SHOT] %s returned short clip (%.2fs < %.2fs)", model, _wav_duration_sec(src_wav), expected_min_dur)
                    break
                except urllib.error.HTTPError as exc:
                    logger.warning("[TTS-1SHOT] %s HTTP %s (att %d)", model, exc.code, attempt + 1)
                    if exc.code in (400, 401, 403, 404, 429):
                        break  # Fast-fail immediately to next quota bucket
                    time.sleep(1.5)
                except Exception as exc:
                    logger.warning("[TTS-1SHOT] %s error (att %d): %s", model, attempt + 1, exc)
                    if attempt == 0:
                        time.sleep(1.0)
            if src_audio:
                break

    if gk and not src_audio:
        # Tier 3 & 4: Gemini 3.1 / 2.5 Neural TTS (separate Free Tier quota buckets, natural Hanoi Orus/Kore)
        for model in ("gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"):
            payload = {
                "contents": [{"parts": [{"text": f"{style_en}:\n{text}"}]}],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {
                        "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": prebuilt_voice}},
                    },
                },
            }
            for attempt in range(2):
                try:
                    req = urllib.request.Request(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                        headers={"x-goog-api-key": gk, "Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=110) as resp:
                        body = json.loads(resp.read().decode("utf-8"))
                    parts = (body.get("candidates") or [{}])[0].get("content", {}).get("parts") or []
                    audio_part = next((p.get("inlineData") for p in parts if (p.get("inlineData") or {}).get("data")), None)
                    if audio_part:
                        raw = base64.b64decode(audio_part["data"])
                        _save_pcm_or_wav(raw, audio_part.get("mimeType", "audio/l16; rate=24000; channels=1"), src_wav)
                        if _wav_duration_sec(src_wav) >= expected_min_dur:
                            src_audio = src_wav
                            provider = f"{model}:{prebuilt_voice}"
                            break
                        logger.warning("[TTS-1SHOT] %s returned short clip (%.2fs < %.2fs)", model, _wav_duration_sec(src_wav), expected_min_dur)
                    break
                except urllib.error.HTTPError as exc:
                    logger.warning("[TTS-1SHOT] %s HTTP %s (att %d)", model, exc.code, attempt + 1)
                    if exc.code in (400, 401, 403, 404, 429):
                        break
                    time.sleep(1.5)
                except Exception as exc:
                    logger.warning("[TTS-1SHOT] %s error (att %d): %s", model, attempt + 1, exc)
                    if attempt == 0:
                        time.sleep(1.0)
            if src_audio:
                break

    if not src_audio:
        # Emergency fallback 1: Edge TTS (strict 6s timeout so datacenter IP blocks fail fast)
        try:
            import edge_tts

            async def _run_edge():
                comm = edge_tts.Communicate(text, voice=edge_voice, rate="+6%")
                await asyncio.wait_for(comm.save(str(src_mp3)), timeout=6.0)

            asyncio.run(_run_edge())
            if src_mp3.exists() and src_mp3.stat().st_size > 2000:
                src_audio = src_mp3
                provider = f"edge-tts:{edge_voice}"
        except Exception as exc:
            logger.warning("[TTS-1SHOT] Edge TTS fallback skipped: %s", exc)

    if not src_audio:
        # Emergency fallback 2: single full-episode gTTS (still 100% consistent single voice)
        from gtts import gTTS
        gTTS(text=text, lang="vi").save(str(src_mp3))
        src_audio = src_mp3
        provider = "gtts:vi"

    ff_threads = os.getenv("FFMPEG_THREADS", "1")
    af = (
        "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-45dB:"
        "stop_periods=-1:stop_duration=0.38:stop_threshold=-44dB,"
        "areverse,silenceremove=start_periods=1:start_silence=0.04:start_threshold=-45dB,areverse,"
        f"atempo={resolved_speed:.3f},"
        "highpass=f=85,equalizer=f=260:width_type=o:width=1.2:g=-1.5,"
        "equalizer=f=3200:width_type=o:width=1.4:g=1.8,"
        "acompressor=threshold=-17dB:ratio=2.0:attack=10:release=120:makeup=1.5dB"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-threads", ff_threads,
            "-i", str(src_audio), "-af", af,
            "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(out_wav),
        ],
        check=True,
    )
    for tmp_f in (src_wav, src_mp3):
        try:
            tmp_f.unlink(missing_ok=True)
        except Exception:
            pass

    logger.info(
        "[TTS-1SHOT] voice=%s provider=%s dur=%.2fs elapsed=%.1fs",
        voice_key, provider, _wav_duration_sec(out_wav), time.monotonic() - t0,
    )
    return provider


def _align_episode_words_and_scenes(
    scenes: List[Dict[str, Any]],
    vo_mono: np.ndarray,
    total_vo_dur: float,
) -> Tuple[List[Dict[str, Any]], List[Tuple[float, float]]]:
    """Snap scene boundaries to real 20ms RMS narrator pauses and build crisp per-word timings."""
    n_sc = len(scenes)
    if n_sc == 0:
        return [], []
    if n_sc == 1:
        boundaries = [0.0, float(total_vo_dur)]
    else:
        def _scene_weight(sc: Dict[str, Any]) -> float:
            toks = str(sc.get("narration", "")).split()
            if not toks:
                return 8.0
            return sum(
                max(2.0, len(t)) + (3.5 if t.endswith((".", "?", "!")) else (1.8 if t.endswith(",") else 0.0))
                for t in toks
            )

        weights = [_scene_weight(s) for s in scenes]
        tot_w = max(1.0, sum(weights))
        cum = 0.0
        exp_cuts: List[float] = []
        for wt in weights[:-1]:
            cum += wt
            exp_cuts.append(total_vo_dur * (cum / tot_w))

        # 20ms RMS energy envelope to locate natural breath/sentence pauses
        hop = max(1, int(SR * 0.02))
        n_env = max(1, len(vo_mono) // hop)
        trimmed = vo_mono[: n_env * hop].reshape(n_env, hop)
        rms = np.sqrt(np.mean(trimmed * trimmed, axis=1) + 1e-10)
        med_rms = float(np.median(rms)) if len(rms) else 0.05

        boundaries = [0.0]
        min_seg = min(1.2, total_vo_dur / max(2, n_sc * 2))
        for idx, t_exp in enumerate(exp_cuts):
            lo = max(boundaries[-1] + min_seg, t_exp - 0.85)
            hi = min(total_vo_dur - (n_sc - 1 - idx) * min_seg, t_exp + 0.85)
            if hi <= lo or len(rms) < 4:
                boundaries.append(round(max(boundaries[-1] + 0.1, min(total_vo_dur - 0.1, t_exp)), 3))
                continue
            i0 = max(0, int(lo / 0.02))
            i1 = min(len(rms) - 1, int(hi / 0.02))
            sl = rms[i0 : i1 + 1]
            # Prefer deep silence close to expected cut time
            rel_t = (np.arange(len(sl)) + i0) * 0.02
            score = sl + np.abs(rel_t - t_exp) * (med_rms * 0.18)
            best_i = i0 + int(np.argmin(score))
            t_snap = float(best_i * 0.02)
            boundaries.append(round(max(lo, min(hi, t_snap)), 3))
        boundaries.append(float(total_vo_dur))

    scene_windows: List[Tuple[float, float]] = [
        (boundaries[i], boundaries[i + 1]) for i in range(n_sc)
    ]
    all_words: List[Dict[str, Any]] = []
    for sc, (s0, s1) in zip(scenes, scene_windows):
        tokens = str(sc.get("narration", "")).split()
        if not tokens:
            continue
        w_wts = [
            max(2.0, len(t)) + (3.2 if t.endswith((".", "?", "!")) else (1.5 if t.endswith(",") else 0.0))
            for t in tokens
        ]
        tot_wt = max(1.0, sum(w_wts))
        pad = min(0.04, max(0.0, (s1 - s0) * 0.05))
        t_cur = s0 + pad
        usable = max(0.25, (s1 - s0) - 2 * pad)
        for tok, wt in zip(tokens, w_wts):
            dt = usable * (wt / tot_wt)
            all_words.append({"text": tok, "start": round(t_cur, 3), "end": round(t_cur + dt, 3)})
            t_cur += dt
    return all_words, scene_windows


def _make_sfx(kind: str) -> np.ndarray:
    rng = np.random.default_rng(404)
    if kind == "radar_ping":
        dur = 0.42
        t = np.arange(int(SR * dur), dtype=np.float32) / SR
        sig = (np.sin(2 * np.pi * 1320.0 * t) * 0.55 + np.sin(2 * np.pi * 2640.0 * t) * 0.22) * np.exp(-t * 9.5) * 0.24
    elif kind == "boom":
        dur = 0.60
        t = np.arange(int(SR * dur), dtype=np.float32) / SR
        freq = 36.0 + 100.0 * np.exp(-t * 10.0)
        sig = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 4.2) * 0.54
    elif kind == "whip":
        dur = 0.20
        n = int(SR * dur)
        t = np.arange(n, dtype=np.float32) / SR
        wn = rng.normal(0, 1, n).astype(np.float32)
        k = 10
        cs = np.cumsum(np.insert(np.pad(wn, (k // 2, k - 1 - k // 2), mode="edge"), 0, 0.0))
        sig = ((cs[k:] - cs[:-k]) / k) * (np.sin(np.pi * t / dur) ** 1.6) * 0.24
    else:  # pop
        dur = 0.12
        t = np.arange(int(SR * dur), dtype=np.float32) / SR
        freq = 320.0 + 520.0 * np.exp(-t * 32.0)
        sig = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 25.0) * 0.30
    return np.stack([sig, sig], axis=1)


def _load_cached_bgm_stereo(work_dir: Path) -> Optional[np.ndarray]:
    """Decode & lowpass BGM_MP3 once into STORAGE_ROOT cache for instant sub-10ms loads."""
    if not BGM_MP3.exists():
        return None
    cache_wav = STORAGE_ROOT / f"bgm_{SR}.wav"
    if not cache_wav.exists() or cache_wav.stat().st_size < 40_000:
        try:
            cache_wav.parent.mkdir(parents=True, exist_ok=True)
            tmp_w = work_dir / f"bgm_{SR}.tmp.wav"
            ff_threads = os.getenv("FFMPEG_THREADS", "1")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error", "-threads", ff_threads,
                    "-i", str(BGM_MP3), "-af", "lowpass=f=3600",
                    "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(tmp_w),
                ],
                check=True,
            )
            shutil.copyfile(tmp_w, cache_wav.with_suffix(".staging.wav"))
            cache_wav.with_suffix(".staging.wav").replace(cache_wav)
            tmp_w.unlink(missing_ok=True)
        except Exception as exc:
            logger.warning("BGM cache build warn: %s", exc)
            return None
    try:
        with wave.open(str(cache_wav), "rb") as wf:
            arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        return arr.reshape(-1, 2)
    except Exception:
        return None


def _mix_master_audio(
    vo_source: Union[Path, np.ndarray],
    sfx_events: List[Tuple[float, str, float]],
    total_dur: float,
    out_wav: Path,
    work_dir: Path,
) -> None:
    """Pure-NumPy 24kHz broadcast loudness mix (-13.2 LUFS target + soft limiter) in ~0.3s."""
    n_tot = int(round(total_dur * SR))
    mix = np.zeros((n_tot, 2), dtype=np.float32)

    if isinstance(vo_source, np.ndarray):
        vo_arr = vo_source.astype(np.float32, copy=False)
        vo = np.stack([vo_arr, vo_arr], axis=1) if vo_arr.ndim == 1 else vo_arr[:, :2]
    else:
        with wave.open(str(vo_source), "rb") as wf:
            ch = wf.getnchannels()
            arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        vo = np.stack([arr, arr], axis=1) if ch == 1 else arr.reshape(-1, ch)[:, :2]

    n_vo = min(len(vo), n_tot)
    mix[:n_vo] += vo[:n_vo]

    # Loop investigative BGM gently ducked under narrator
    bgm = _load_cached_bgm_stereo(work_dir)
    if bgm is not None and len(bgm) > 0:
        reps = int(math.ceil(n_tot / len(bgm))) + 1
        bgm_full = np.tile(bgm, (reps, 1))[:n_tot]
        fade_n = min(int(SR * 1.8), max(1, n_tot // 4))
        in_n = min(int(SR * 0.6), max(1, n_tot // 6))
        env = np.full(n_tot, 0.145, dtype=np.float32)
        env[:in_n] = np.linspace(0.02, 0.145, in_n, dtype=np.float32)
        env[-fade_n:] = np.linspace(0.145, 0.0, fade_n, dtype=np.float32)
        mix += bgm_full * env[:, None]

    # Overlay transition SFX
    for ts, kind, gain in sfx_events:
        idx = int(round(ts * SR))
        if 0 <= idx < n_tot:
            sfx = _make_sfx(kind) * gain
            end = min(n_tot, idx + len(sfx))
            mix[idx:end] += sfx[: end - idx]

    # Pure-NumPy broadcast loudness target (~-13.2 LUFS) + smooth -1.2 dBTP soft limiter
    mono = 0.5 * (mix[:, 0] + mix[:, 1])
    active = mono[np.abs(mono) > 0.015]
    rms = float(np.sqrt(np.mean(active * active))) if len(active) > SR // 4 else float(np.sqrt(np.mean(mono * mono) + 1e-9))
    if rms > 1e-4:
        gain = min(3.2, max(0.35, 0.215 / rms))
        mix *= gain

    knee, ceil = 0.72, 0.87
    mag = np.abs(mix)
    over = mag > knee
    if np.any(over):
        span = ceil - knee
        mix[over] = np.sign(mix[over]) * (knee + span * np.tanh((mag[over] - knee) / span))

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((np.clip(mix, -0.95, 0.95) * 32767.0).astype(np.int16).tobytes())

    del mix, vo
    gc.collect()


def build_subtitle_chunks(words: List[Dict[str, Any]], max_words: int = 6) -> List[Dict[str, Any]]:
    clauses: List[List[Dict[str, Any]]] = []
    cur: List[Dict[str, Any]] = []
    for w in words:
        cur.append(w)
        if str(w.get("text", "")).endswith((".", "?", "!", ",")):
            clauses.append(cur)
            cur = []
    if cur:
        clauses.append(cur)

    chunks: List[Dict[str, Any]] = []
    for cl in clauses:
        n = len(cl)
        if n <= max_words:
            chunks.append({"start": cl[0]["start"], "end": cl[-1]["end"] + 0.14, "words": cl})
        else:
            n_parts = max(2, math.ceil(n / 5.0))
            base, rem = n // n_parts, n % n_parts
            idx = 0
            for pi in range(n_parts):
                sz = base + (1 if pi < rem else 0)
                part = cl[idx : idx + sz]
                idx += sz
                if part:
                    chunks.append({"start": part[0]["start"], "end": part[-1]["end"] + 0.14, "words": part})
    for i in range(len(chunks) - 1):
        if chunks[i]["end"] > chunks[i + 1]["start"]:
            chunks[i]["end"] = chunks[i + 1]["start"]
    return chunks


def _load_fonts() -> Dict[str, ImageFont.FreeTypeFont]:
    return {
        "k72": get_font("Black", 72),
        "k64": get_font("Black", 64),
        "k56": get_font("Black", 56),
        "k52": get_font("Black", 52),
        "k48": get_font("Black", 48),
        "k44": get_font("Black", 44),
        "k40": get_font("Black", 40),
        "k36": get_font("Black", 36),
        "k32": get_font("Black", 32),
        "k30": get_font("Black", 30),
        "k28": get_font("Black", 28),
        "b34": get_font("Bold", 34),
        "b30": get_font("Bold", 30),
        "b28": get_font("Bold", 28),
        "b26": get_font("Bold", 26),
        "b24": get_font("Bold", 24),
        "b22": get_font("Bold", 22),
    }


def render_cover_thumbnail(episode: Dict[str, Any], out_jpg: Path) -> Path:
    fonts = _load_fonts()
    th = _get_theme(episode)
    acc = th["accent"]
    acc2 = th["accent2"]
    frame_style = episode.get("frame_style") or "tiktok_frame"
    bg = build_midnight_radar_canvas(th)
    d = ImageDraw.Draw(bg, "RGBA")

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dg = ImageDraw.Draw(glow)
    dg.ellipse((130, 620, 950, 1440), fill=(acc2[0], acc2[1], acc2[2], 34))
    dg.ellipse((220, 740, 860, 1340), fill=(acc[0], acc[1], acc[2], 36))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    bg.paste(glow, (0, 0), glow)

    if frame_style == "tiktok_frame":
        draw_rounded(d, (28, 72, W - 28, H - 110), 34, (0, 0, 0, 0), outline=(acc[0], acc[1], acc[2], 95), width=3)

    cov = episode.get("cover") or {}
    brand = _sanitize_text(episode.get("brand_name") or "").upper()
    ep_tag = _sanitize_text(episode.get("episode_code") or "").upper()
    pill_txt = " · ".join(x for x in (brand, ep_tag) if x)
    if pill_txt:
        pw = int(min(740, max(360, d.textlength(pill_txt, font=fonts["k32"]) + 88)))
        draw_rounded(d, (540 - pw // 2, 295, 540 + pw // 2, 362), 16, acc + (255,))
        draw_c_text(d, 540, 309, pill_txt[:34], fonts["k32"], C_BG_DEEP)

    line1 = _sanitize_text(cov.get("line1") or episode.get("title", "PHÂN TÍCH CHUYÊN SÂU")[:22]).upper()
    line2 = _sanitize_text(cov.get("line2") or "GÓC NHÌN & SỐ LIỆU THỰC").upper()
    red_bar = _sanitize_text(cov.get("red_bar") or "ĐIỀU GÌ ĐANG THỰC SỰ DIỄN RA?").upper()
    ticker = _sanitize_text(cov.get("bottom_ticker") or "DỮ LIỆU RÕ RÀNG · GÓC NHÌN ĐA CHIỀU").upper()

    f1 = fonts["k64"] if d.textlength(line1, font=fonts["k64"]) <= 940 else fonts["k52"]
    f2 = fonts["k52"] if d.textlength(line2, font=fonts["k52"]) <= 940 else fonts["k40"]
    fr = fonts["k36"] if d.textlength(red_bar, font=fonts["k36"]) <= 820 else fonts["k30"]
    draw_c_text(d, 540, 398 if pill_txt else 348, line1, f1, acc)
    draw_c_text(d, 540, 482 if pill_txt else 434, line2, f2, C_WHITE)

    ry = 566 if pill_txt else 522
    draw_rounded(d, (96, ry, 984, ry + 80), 16, (220, 38, 38, 245))
    draw_c_text(d, 540, ry + 20, red_bar, fr, C_WHITE)

    p_ids = cov.get("props") or ["condo", "gold", "compass"]
    while len(p_ids) < 3:
        p_ids.append("compass")
    p_left = load_sticker_prop(p_ids[0], 500)
    p_right = load_sticker_prop(p_ids[1], 500)
    p_mid = load_sticker_prop(p_ids[2], 420)
    paste_centered(bg, p_left, 295, 1025, scale=0.84)
    paste_centered(bg, p_right, 795, 1045, scale=0.82)
    paste_centered(bg, p_mid, 540, 1200, scale=0.72)

    draw_rounded(d, (88, 1425, 992, 1515), 20, (14, 21, 34, 244), outline=acc2, width=3)
    ft = fonts["k30"] if d.textlength(ticker, font=fonts["k30"]) <= 860 else fonts["b24"]
    draw_c_text(d, 540, 1450, ticker, ft, C_WHITE)

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    tmp_jpg = out_jpg.with_suffix(".tmp.jpg")
    bg.convert("RGB").save(tmp_jpg, format="JPEG", quality=93)
    tmp_jpg.replace(out_jpg)
    return out_jpg


def _draw_broadcast_chrome(
    frame: Image.Image,
    brand: str,
    kicker: str,
    source: str,
    idx: int,
    total_scenes: int,
    gt: float,
    total_dur: float,
    fonts: Dict[str, Any],
    theme: Optional[Dict[str, Any]] = None,
    frame_style: str = "tiktok_frame",
) -> None:
    th = theme or THEME_CATALOG["amber_night"]
    acc = th["accent"]
    acc2 = th["accent2"]
    d = ImageDraw.Draw(frame)

    if frame_style == "tiktok_frame":
        draw_rounded(d, (24, 72, W - 24, H - 108), 32, None, outline=_mix_rgb(acc, th["bg_dark"], 0.36), width=3)

    prog = max(0.0, min(1.0, gt / max(0.1, total_dur)))
    d.rectangle((56, 102, 1024, 106), fill=(32, 42, 60))
    d.rectangle((56, 102, 56 + int(968 * prog), 106), fill=acc)

    if frame_style == "tiktok_frame":
        draw_rounded(d, (56, 114, 1024, 174), 14, (12, 18, 29), outline=_mix_rgb(acc, (12, 18, 29), 0.50), width=2)
        pulse = 0.65 + 0.35 * math.sin(gt * 5.2)
        d.ellipse((78, 136, 94, 152), fill=_mix_rgb(acc, (12, 18, 29), pulse))
        b_txt = _sanitize_text(brand).upper()[:18]
        if b_txt:
            d.text((108, 130), b_txt, font=fonts["b24"], fill=acc)
            sep_x = int(124 + d.textlength(b_txt, font=fonts["b24"]))
            d.line([(sep_x, 128), (sep_x, 160)], fill=(70, 86, 112), width=2)
            d.text((sep_x + 16, 131), _sanitize_text(kicker).upper()[:30], font=fonts["b22"], fill=C_WHITE)
        else:
            d.text((108, 131), _sanitize_text(kicker).upper()[:42], font=fonts["b24"], fill=C_WHITE)
        d.text((925, 131), f"{idx:02d}/{total_scenes:02d}", font=fonts["b22"], fill=acc2)

    if source:
        src_txt = f"NGUỒN: {_sanitize_text(source)[:56]}"
        sw = d.textlength(src_txt, font=fonts["b22"])
        sx0 = int(505 - (sw + 34) / 2)
        draw_rounded(d, (sx0, 1416, sx0 + int(sw + 34), 1456), 10, (12, 18, 29), outline=(65, 86, 118), width=2)
        d.text((sx0 + 17, 1423), src_txt, font=fonts["b22"], fill=(196, 210, 232))


def _draw_safe_subtitle(
    frame: Image.Image,
    chunks: List[Dict[str, Any]],
    gt: float,
    f_sub: ImageFont.FreeTypeFont,
    accent: Tuple[int, int, int] = C_AMBER,
) -> None:
    active = None
    for ch in chunks:
        if ch["start"] <= gt <= ch["end"]:
            active = ch
            break
    if not active:
        return
    ws = active["words"]
    d = ImageDraw.Draw(frame)
    space_w = d.textlength(" ", font=f_sub)
    total_w = sum(d.textlength(w["text"], font=f_sub) for w in ws) + space_w * max(0, len(ws) - 1)
    lines = [ws[: len(ws) // 2], ws[len(ws) // 2 :]] if (total_w > 780 and len(ws) >= 4) else [ws]
    line_h = 54
    box_h = len(lines) * line_h + 26
    max_lw = max(sum(d.textlength(w["text"], font=f_sub) for w in ln) + space_w * max(0, len(ln) - 1) for ln in lines)
    box_w = int(min(840, max_lw + 48))
    cx = 505
    bx0, by0 = cx - box_w // 2, 1525 - box_h // 2
    draw_rounded(d, (bx0, by0, bx0 + box_w, by0 + box_h), 18, (10, 15, 24), outline=_mix_rgb(accent, (10, 15, 24), 0.48), width=2)
    hi_bg = _mix_rgb(accent, (10, 15, 24), 0.20)
    for li, ln in enumerate(lines):
        lw = sum(d.textlength(w["text"], font=f_sub) for w in ln) + space_w * max(0, len(ln) - 1)
        x = cx - lw / 2.0
        y = by0 + 13 + li * line_h
        for w in ln:
            wt = _sanitize_text(w["text"])
            is_now = w["start"] - 0.04 <= gt <= w["end"] + 0.08
            is_past = gt > w["end"] + 0.08
            col = accent if is_now else (C_WHITE if is_past else (210, 218, 232))
            if is_now:
                ww = d.textlength(wt, font=f_sub)
                draw_rounded(d, (int(x - 6), int(y - 3), int(x + ww + 6), int(y + 44)), 8, hi_bg)
            d.text((x + 2, y + 2), wt, font=f_sub, fill=(4, 6, 10))
            d.text((x, y), wt, font=f_sub, fill=col)
            x += d.textlength(wt, font=f_sub) + space_w


def _draw_balance_scale(frame: Image.Image, d: ImageDraw.ImageDraw, cx: int, cy: int, lt: float, p_left: Image.Image, p_right: Image.Image, left_lbl: str, right_lbl: str, f_lbl: ImageFont.FreeTypeFont) -> None:
    t_eff = max(0.0, lt - 0.5)
    angle_deg = 11.5 * (1.0 - math.exp(-t_eff * 2.1) * math.cos(t_eff * 5.4))
    d.rounded_rectangle((cx - 125, cy + 235, cx + 125, cy + 272), radius=14, fill=(165, 112, 24), outline=C_GOLD_BRIGHT, width=3)
    d.rounded_rectangle((cx - 82, cy + 208, cx + 82, cy + 240), radius=10, fill=C_AMBER, outline=C_GOLD_BRIGHT, width=2)
    d.rectangle((cx - 13, cy - 175, cx + 13, cy + 212), fill=C_AMBER)
    d.rectangle((cx - 4, cy - 175, cx + 4, cy + 212), fill=C_GOLD_BRIGHT)
    d.ellipse((cx - 20, cy - 202, cx + 20, cy - 162), fill=C_GOLD_BRIGHT, outline=(120, 78, 12), width=3)

    rad = math.radians(angle_deg)
    half_len = 258
    lx, ly = int(cx - math.cos(rad) * half_len), int((cy - 148) - math.sin(rad) * half_len)
    rx, ry = int(cx + math.cos(rad) * half_len), int((cy - 148) + math.sin(rad) * half_len)
    d.line((lx, ly, rx, ry), fill=(150, 98, 18), width=16)
    d.line((lx, ly, rx, ry), fill=C_GOLD_BRIGHT, width=7)
    d.ellipse((cx - 16, cy - 164, cx + 16, cy - 132), fill=C_CYAN, outline=C_GOLD_BRIGHT, width=4)

    chain_len = 205
    l_pan_y, r_pan_y = ly + chain_len, ry + chain_len
    for px, py, pany in ((lx, ly, l_pan_y), (rx, ry, r_pan_y)):
        d.line((px, py, px - 102, pany), fill=C_GOLD_BRIGHT, width=3)
        d.line((px, py, px + 102, pany), fill=C_GOLD_BRIGHT, width=3)
        d.line((px, py, px, pany), fill=(195, 138, 36), width=2)

    p_l = ease_out_cubic(min(1.0, lt / 0.55))
    p_r = ease_out_cubic(max(0.0, min(1.0, (lt - 0.35) / 0.55)))
    paste_centered(frame, p_left, lx, int(l_pan_y - 78 - (1.0 - p_l) * 160), scale=0.48)
    paste_centered(frame, p_right, rx, int(r_pan_y - 80 - (1.0 - p_r) * 180), scale=0.48)

    for px, pany in ((lx, l_pan_y), (rx, r_pan_y)):
        d.pieslice((px - 116, pany - 28, px + 116, pany + 38), start=0, end=180, fill=C_AMBER, outline=C_GOLD_BRIGHT, width=4)
        d.line((px - 116, pany + 4, px + 116, pany + 4), fill=C_GOLD_BRIGHT, width=5)

    draw_rounded(d, (lx - 142, l_pan_y + 46, lx + 142, l_pan_y + 92), 12, (24, 30, 44, 236), outline=C_RED, width=2)
    draw_c_text(d, lx, l_pan_y + 54, left_lbl[:16], f_lbl, C_RED)
    draw_rounded(d, (rx - 150, r_pan_y + 46, rx + 150, r_pan_y + 92), 12, (14, 26, 40, 240), outline=C_CYAN, width=2)
    draw_c_text(d, rx, r_pan_y + 54, right_lbl[:16], f_lbl, C_CYAN)


def render_single_scene_frame(
    sc: Dict[str, Any],
    lt: float,
    base_canvas: Image.Image,
    sat_img: Optional[Image.Image],
    broll_frames: Sequence[Union[Image.Image, Path]],
    props_cache: Dict[str, Image.Image],
    fonts: Dict[str, Any],
    loc_cfg: Dict[str, Any],
    broll_cache: Optional[Dict[str, Any]] = None,
    broll_fps: int = 12,
) -> Image.Image:
    tpl = sc.get("template") or "dossier_card"
    h1 = _sanitize_text(sc.get("headline1") or sc.get("headline") or "").upper()
    h2 = _sanitize_text(sc.get("headline2") or "").upper()
    hero_stat = _sanitize_text(sc.get("hero_stat") or "").upper()
    items = sc.get("items") or []
    note = _sanitize_text(sc.get("callout") or "")
    prop_id = sc.get("prop") or "compass"
    prop2_id = sc.get("prop2") or "vault"
    prop_im = props_cache.get(prop_id) or props_cache["compass"]
    prop2_im = props_cache.get(prop2_id) or props_cache["vault"]

    # 1. SATELLITE -> REAL B-ROLL OPENING
    if tpl == "satellite_broll":
        if lt < 2.35 and sat_img is not None:
            zm = 1.0 + 0.045 * ease_out_cubic(lt / 2.35)
            sw, sh = sat_img.size
            cw, ch = int(W / zm), int(H / zm)
            x0, y0 = max(0, (sw - cw) // 2), max(0, (sh - ch) // 2)
            fr = sat_img.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.BILINEAR)
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            do = ImageDraw.Draw(ov)
            do.rectangle((0, 0, W, 380), fill=(8, 12, 20, 120))
            do.rectangle((0, 1340, W, H), fill=(8, 12, 20, 175))
            px, py = 540, 845
            rw = int(18 + ((lt * 58) % 54))
            aw = int(205 * (1.0 - ((lt * 58) % 54) / 54.0))
            do.ellipse((px - rw, py - rw, px + rw, py + rw), outline=(34, 211, 238, aw), width=4)
            do.ellipse((px - 14, py - 14, px + 14, py + 14), fill=C_AMBER + (255,), outline=C_WHITE, width=3)
            draw_rounded(do, (px + 26, py - 44, px + 448, py + 44), 14, (10, 16, 28, 234), outline=C_CYAN, width=2)
            do.text((px + 44, py - 32), _sanitize_text(loc_cfg.get("pin_title", "VIỆT NAM"))[:24], font=fonts["k28"], fill=C_AMBER)
            do.text((px + 44, py + 6), _sanitize_text(loc_cfg.get("pin_sub", "HỒ SƠ 2026"))[:26], font=fonts["b22"], fill=C_CYAN)
            fr.paste(ov, (0, 0), ov)
        else:
            bt = max(0.0, lt - 2.35)
            if not broll_frames:
                fr = base_canvas.copy()
            else:
                b_idx = int(bt * broll_fps) % len(broll_frames)
                item = broll_frames[b_idx]
                if isinstance(item, Path):
                    if broll_cache is not None and broll_cache.get("idx") == b_idx and broll_cache.get("img") is not None:
                        fr = broll_cache["img"].copy()
                    else:
                        with Image.open(item) as bim:
                            loaded = bim.convert("RGB")
                            if loaded.size != (W, H):
                                loaded = loaded.resize((W, H), Image.Resampling.BILINEAR)
                        if broll_cache is not None:
                            broll_cache["idx"] = b_idx
                            broll_cache["img"] = loaded
                        fr = loaded.copy()
                else:
                    fr = item.copy()
            ov = Image.new("RGBA", (W, H), (8, 13, 22, 136))
            do = ImageDraw.Draw(ov)
            yo = int((1.0 - ease_out_back(min(1.0, bt / 0.45))) * 45)
            draw_rounded(do, (66, 255 + yo, 1014, 600 + yo), 26, (10, 16, 28, 232), outline=C_AMBER, width=3)
            draw_rounded(do, (106, 284 + yo, 520, 334 + yo), 10, (220, 38, 38, 245))
            do.text((126, 294 + yo), _sanitize_text(sc.get("kicker") or "NGHỊCH LÝ NÓNG").upper()[:24], font=fonts["k28"], fill=C_WHITE)
            do.text((106, 356 + yo), h1[:26], font=fonts["k48"], fill=C_WHITE)
            do.text((106, 424 + yo), h2[:28], font=fonts["k44"], fill=(210, 224, 242))
            do.text((106, 496 + yo), hero_stat[:22], font=fonts["k56"], fill=C_AMBER)

            cols = [C_AMBER, C_RED, C_CYAN]
            for i, it in enumerate(items[:3]):
                pp = ease_out_back(max(0.0, min(1.0, (bt - 0.45 - i * 0.22) / 0.40)))
                if pp <= 0.01:
                    continue
                px0, py0 = 66 + i * 324, int(1165 + (1.0 - pp) * 60)
                col = cols[i % 3]
                draw_rounded(do, (px0, py0, px0 + 300, py0 + 150), 20, (10, 17, 29, 238), outline=col, width=2)
                draw_c_text(do, px0 + 150, py0 + 22, str(it.get("label", ""))[:18].upper(), fonts["b22"], (185, 200, 222))
                draw_c_text(do, px0 + 150, py0 + 68, str(it.get("value", ""))[:12].upper(), fonts["k44"], col)
            fr.paste(ov, (0, 0), ov)
        return fr

    fr = base_canvas.copy()
    d = ImageDraw.Draw(fr)
    f_h1 = fonts["k48"] if d.textlength(h1, font=fonts["k48"]) <= 960 else fonts["k40"]
    f_h2 = fonts["k40"] if d.textlength(h2, font=fonts["k40"]) <= 960 else fonts["k32"]
    draw_c_text(d, 540, 210, h1, f_h1, C_WHITE)
    if h2:
        draw_c_text(d, 540, 276, h2, f_h2, C_AMBER if tpl not in ("bar_comparison", "stress_meter") else C_CYAN)

    # 2. DOSSIER CARD + STUDIO CUTOUT
    if tpl == "dossier_card":
        p_pr = ease_out_cubic(min(1.0, lt / 0.8))
        paste_centered(fr, prop_im, 825, int(860 + (1.0 - p_pr) * 120), scale=0.82)
        draw_rounded(d, (56, 368, 636, 856), 24, C_PAPER + (250,), outline=(188, 174, 150, 255), width=3)
        draw_rounded(d, (80, 390, 92, 430), 5, C_AMBER)
        d.text((106, 392), _sanitize_text(sc.get("kicker") or "HỒ SƠ DỮ LIỆU").upper()[:22], font=fonts["k30"], fill=C_INK)
        d.line([(80, 444), (612, 444)], fill=(206, 196, 178, 255), width=2)
        cy = 466
        cols = [C_RED, C_AMBER, C_INK]
        for idx, it in enumerate(items[:3]):
            rp = ease_out_cubic(max(0.0, min(1.0, (lt - 0.35 - idx * 0.65) / 0.55)))
            if rp > 0.01:
                d.text((84, cy), _sanitize_text(str(it.get("label", ""))).upper()[:28], font=fonts["b22"], fill=(92, 84, 72))
                val = _sanitize_text(str(it.get("value", ""))).upper()[:18]
                vw = d.textlength(val, font=fonts["k40"])
                col = cols[idx % 3]
                draw_rounded(d, (80, cy + 32, 80 + int((vw + 22) * rp), cy + 84), 10, _mix_rgb(col, C_PAPER, 0.26))
                d.text((90, cy + 34), val, font=fonts["k40"], fill=C_INK)
            cy += 112
        p_b = ease_out_back(max(0.0, min(1.0, (lt - 2.6) / 0.5)))
        if p_b > 0.01:
            by = int(918 + (1.0 - p_b) * 60)
            draw_rounded(d, (56, by, 636, by + 305), 24, (15, 24, 38, 246), outline=C_AMBER, width=3)
            d.text((88, by + 26), "CHỈ SỐ TRỌNG TÂM", font=fonts["b24"], fill=C_CYAN)
            d.text((88, by + 74), hero_stat[:16], font=fonts["k64"], fill=C_AMBER)
            for li, ln in enumerate(wrap_text_px(d, note, fonts["b24"], 510, 2)):
                d.text((88, by + 174 + li * 38), ln, font=fonts["b24"], fill=C_WHITE)
        return fr

    # 3. BAR COMPARISON
    if tpl == "bar_comparison":
        draw_rounded(d, (66, 355, 1014, 915), 26, (14, 22, 36, 242), outline=(60, 82, 114, 190), width=2)
        d.text((104, 386), _sanitize_text(sc.get("kicker") or "SO SÁNH TRỰC DIỆN").upper()[:36], font=fonts["b24"], fill=C_AMBER)
        ry = 450
        cols = [C_AMBER, C_CYAN, C_RED]
        for i, it in enumerate(items[:3]):
            bp = ease_out_cubic(max(0.0, min(1.0, (lt - 0.35 - i * 0.65) / 0.90)))
            pct = max(0.12, min(1.0, float(it.get("weight", 0.7 - i * 0.18))))
            col = cols[i % 3]
            d.text((104, ry), _sanitize_text(str(it.get("label", ""))).upper()[:30], font=fonts["k28"], fill=C_WHITE)
            val = _sanitize_text(str(it.get("value", ""))).upper()[:16]
            vw = d.textlength(val, font=fonts["k36"])
            d.text((974 - vw, ry - 4), val, font=fonts["k36"], fill=col)
            d.text((104, ry + 40), _sanitize_text(str(it.get("sub", "")))[:42], font=fonts["b22"], fill=(176, 194, 218))
            draw_rounded(d, (104, ry + 78, 974, ry + 114), 10, (28, 40, 60, 225))
            draw_rounded(d, (104, ry + 78, 104 + max(18, int(870 * pct * bp)), ry + 114), 10, col)
            ry += 152
        paste_centered(fr, prop_im, 280, 1150, scale=0.72)
        draw_rounded(d, (515, 965, 1014, 1300), 24, (14, 24, 40, 244), outline=C_CYAN, width=3)
        d.text((548, 995), "ĐIỂM NHẤN DỮ LIỆU", font=fonts["b24"], fill=C_CYAN)
        d.text((548, 1044), hero_stat[:15], font=fonts["k56"], fill=C_AMBER)
        for li, ln in enumerate(wrap_text_px(d, note, fonts["b24"], 430, 3)):
            d.text((548, 1136 + li * 38), ln, font=fonts["b24"], fill=C_WHITE)
        return fr

    # 4. TREND / CRASH CHART
    if tpl == "trend_crash_chart":
        draw_rounded(d, (68, 360, 1012, 890), 26, (13, 20, 33, 240), outline=(64, 82, 112, 190), width=2)
        for gy in (430, 545, 660, 775):
            d.line([(125, gy), (968, gy)], fill=(42, 56, 78, 130), width=2)
        pts = [(150, 660), (330, 560), (520, 462), (735, 595), (945, 685)]
        draw_p = ease_out_cubic(min(1.0, lt / 3.2))
        cur_f = draw_p * (len(pts) - 1)
        drawn = [pts[0]]
        for si in range(len(pts) - 1):
            if cur_f >= si + 1:
                drawn.append(pts[si + 1])
            elif cur_f > si:
                f = cur_f - si
                drawn.append((pts[si][0] + (pts[si + 1][0] - pts[si][0]) * f, pts[si][1] + (pts[si + 1][1] - pts[si][1]) * f))
                break
        if len(drawn) >= 2:
            d.polygon(drawn + [(drawn[-1][0], 815), (drawn[0][0], 815)], fill=_mix_rgb(C_AMBER, (13, 20, 33), 0.16))
            for si in range(len(drawn) - 1):
                d.line([drawn[si], drawn[si + 1]], fill=C_AMBER if si < 2 else C_RED, width=9)
        lbl0 = _sanitize_text(items[0]["label"])[:16] if len(items) > 0 else "ĐẦU KỲ"
        lbl1 = _sanitize_text(items[1]["value"])[:18] if len(items) > 1 else "ĐỈNH SÓNG"
        lbl2 = _sanitize_text(items[2]["value"])[:18] if len(items) > 2 else "HIỆN TẠI"
        if draw_p >= 0.48:
            px, py = pts[2]
            d.ellipse((px - 12, py - 12, px + 12, py + 12), fill=C_RED, outline=C_WHITE, width=3)
            draw_rounded(d, (px - 155, py - 76, px + 155, py - 20), 12, (220, 38, 38, 244))
            draw_c_text(d, int(px), int(py - 65), lbl1.upper(), fonts["k28"], C_WHITE)
        if draw_p >= 0.94:
            ex, ey = pts[-1]
            d.ellipse((ex - 12, ey - 12, ex + 12, ey + 12), fill=C_AMBER, outline=C_WHITE, width=3)
            draw_rounded(d, (ex - 295, ey + 22, ex - 4, ey + 82), 12, (16, 26, 42, 244), outline=C_AMBER, width=2)
            draw_c_text(d, int(ex - 150), int(ey + 35), lbl2.upper(), fonts["k28"], C_AMBER)
        d.text((145, 832), lbl0.upper(), font=fonts["b24"], fill=(176, 192, 214))
        paste_centered(fr, prop_im, 275, 1145, scale=0.76)
        draw_rounded(d, (515, 955, 1012, 1295), 24, (14, 24, 38, 245), outline=C_CYAN, width=3)
        d.text((545, 982), "BIẾN SỐ ĐI KÈM", font=fonts["b24"], fill=C_CYAN)
        d.text((545, 1034), hero_stat[:14], font=fonts["k64"], fill=C_WHITE)
        for li, ln in enumerate(wrap_text_px(d, note, fonts["b24"], 435, 3)):
            d.text((545, 1138 + li * 38), ln, font=fonts["b24"], fill=C_AMBER if li == 0 else (200, 216, 236))
        return fr

    # 5. DONUT METRICS
    if tpl == "donut_metrics":
        pct_num = 41.3
        m = re.search(r"(\d+(?:[.,]\d+)?)", hero_stat)
        if m:
            pct_num = max(5.0, min(98.0, float(m.group(1).replace(",", "."))))
        ss = 2
        r, thick = 148, 28
        s = (r + thick + 24) * 2 * ss
        rim = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        dr = ImageDraw.Draw(rim)
        pad = (thick + 16) * ss
        dr.arc((pad, pad, s - pad, s - pad), 0, 360, fill=(38, 50, 72, 220), width=thick * ss)
        dr.arc((pad, pad, s - pad, s - pad), -90, -90 + max(2.0, 360.0 * (pct_num / 100.0) * ease_out_cubic(min(1.0, lt / 1.4))), fill=C_CYAN + (255,), width=thick * ss)
        rim = rim.resize((s // ss, s // ss), Image.Resampling.LANCZOS)
        fr.paste(rim, (285 - rim.width // 2, 560 - rim.height // 2), rim)
        draw_c_text(d, 285, 524, hero_stat[:10], fonts["k52"], C_CYAN)
        draw_c_text(d, 285, 588, _sanitize_text(sc.get("kicker", ""))[:16].upper(), fonts["b22"], (206, 218, 236))
        draw_rounded(d, (72, 745, 498, 845), 16, (15, 23, 36, 235), outline=(56, 76, 106, 180), width=2)
        for li, ln in enumerate(wrap_text_px(d, note, fonts["b22"], 390, 2)):
            draw_c_text(d, 285, 762 + li * 34, ln, fonts["b22"], C_AMBER if li == 1 else (196, 212, 234))

        draw_rounded(d, (530, 390, 1020, 845), 22, (15, 23, 36, 235), outline=C_AMBER, width=2)
        d.text((560, 418), "ĐỐI CHIẾU CHỈ SỐ", font=fonts["k30"], fill=C_AMBER)
        by = 486
        cols = [(148, 163, 184), C_CYAN, C_AMBER]
        for bi, it in enumerate(items[:3]):
            bp = ease_out_cubic(max(0.0, min(1.0, (lt - 0.35 - bi * 0.35) / 0.75)))
            frac = max(0.15, min(1.0, float(it.get("weight", 0.55 + bi * 0.15))))
            col = cols[bi % 3]
            d.text((560, by), _sanitize_text(str(it.get("label", ""))).upper()[:20], font=fonts["b22"], fill=(204, 216, 234))
            val = _sanitize_text(str(it.get("value", ""))).upper()[:12]
            d.text((984 - d.textlength(val, font=fonts["k28"]), by - 4), val, font=fonts["k28"], fill=col)
            draw_rounded(d, (560, by + 38, 984, by + 64), 8, (30, 42, 62, 220))
            draw_rounded(d, (560, by + 38, 560 + max(14, int(424 * frac * bp)), by + 64), 8, col)
            by += 110
        paste_centered(fr, prop_im, 540, 1135, scale=0.84)
        return fr

    # 6. PHYSICS BALANCE SCALE
    if tpl == "balance_scale":
        draw_rounded(d, (76, 355, 1004, 520), 24, (14, 24, 38, 242), outline=C_CYAN, width=3)
        draw_c_text(d, 540, 378, _sanitize_text(sc.get("kicker", "CÂN BẰNG DÒNG TIỀN")).upper()[:36], fonts["b24"], C_CYAN)
        draw_c_text(d, 540, 424, hero_stat[:26], fonts["k48"], C_AMBER)
        l_lbl = _sanitize_text(items[0]["label"]).upper() if len(items) > 0 else "RỦI RO FOMO"
        r_lbl = _sanitize_text(items[1]["label"]).upper() if len(items) > 1 else "DÒNG TIỀN THỰC"
        _draw_balance_scale(fr, d, 540, 800, lt, prop_im, prop2_im, l_lbl, r_lbl, fonts["k28"])
        p_q = ease_out_cubic(max(0.0, min(1.0, (lt - 2.4) / 0.6)))
        if p_q > 0.01:
            ty = int(1155 + (1.0 - p_q) * 50)
            draw_rounded(d, (76, ty, 1004, ty + 180), 22, C_PAPER + (248,), outline=C_AMBER, width=3)
            draw_c_text(d, 540, ty + 24, "KẾT LUẬN DÒNG TIỀN:", fonts["b24"], (95, 86, 72))
            for li, ln in enumerate(wrap_text_px(d, note, fonts["k32"], 860, 2)):
                draw_c_text(d, 540, ty + 66 + li * 46, ln, fonts["k32"], C_INK if li == 0 else C_RED)
        return fr

    # 7. TWO PILLAR CARDS + CENTERPIECE PROP
    if tpl == "two_cards":
        paste_centered(fr, prop_im, 540, 535, scale=0.78)
        if hero_stat:
            tag = make_tilted_tag(hero_stat[:26], (220, 38, 38), C_WHITE, 28, -4)
            paste_centered(fr, tag, 540, 742, scale=0.88)
        cols = [C_AMBER, C_CYAN]
        for idx, it in enumerate(items[:2]):
            cp = ease_out_back(max(0.0, min(1.0, (lt - 0.8 - idx * 1.4) / 0.50)))
            if cp <= 0.01:
                continue
            x0, yo = 66 + idx * 490, int((1.0 - cp) * 65)
            col = cols[idx % 2]
            draw_rounded(d, (x0, 810 + yo, x0 + 458, 1295 + yo), 26, (14, 22, 36, 246), outline=col, width=3)
            draw_rounded(d, (x0 + 28, 840 + yo, x0 + 235, 886 + yo), 10, col)
            draw_c_text(d, x0 + 131, 848 + yo, f"ĐIỂM 0{idx+1}", fonts["k28"], C_BG_DEEP)
            d.text((x0 + 28, 916 + yo), _sanitize_text(str(it.get("value", ""))).upper()[:15], font=fonts["k40"], fill=col)
            d.line([(x0 + 28, 984 + yo), (x0 + 430, 984 + yo)], fill=(54, 72, 100, 180), width=2)
            for li, ln in enumerate(wrap_text_px(d, str(it.get("label", "")) + " " + str(it.get("sub", "")), fonts["b26"], 402, 5)):
                d.text((x0 + 28, 1008 + yo + li * 44), ln, font=fonts["b26"], fill=(224, 234, 246))
        return fr

    # 8. STRESS METER + 3 OPPORTUNITY CARDS
    if tpl == "stress_meter":
        yo = int((1.0 - ease_out_back(min(1.0, lt / 0.55))) * 55)
        draw_rounded(d, (66, 355 + yo, 1014, 940 + yo), 28, C_PAPER + (250,), outline=C_AMBER, width=4)
        d.text((108, 392 + yo), _sanitize_text(sc.get("kicker") or "PHÉP THỬ THỰC TẾ").upper()[:36], font=fonts["b26"], fill=(96, 86, 72))
        d.line([(108, 438 + yo), (972, 438 + yo)], fill=(202, 190, 170, 255), width=2)
        it0 = items[0] if len(items) > 0 else {"label": "HIỆN TẠI", "value": "15%", "weight": 0.22}
        it1 = items[1] if len(items) > 1 else {"label": "MỤC TIÊU", "value": "100%", "weight": 0.92}
        p_b1 = ease_out_cubic(max(0.0, min(1.0, (lt - 0.4) / 1.0)))
        p_b2 = ease_out_cubic(max(0.0, min(1.0, (lt - 1.6) / 1.2)))
        for bi, (it, col, pb, by) in enumerate([(it0, C_RED, p_b1, 468), (it1, C_AMBER, p_b2, 616)]):
            d.text((108, by + yo), _sanitize_text(str(it.get("label", ""))).upper()[:30], font=fonts["b24"], fill=C_INK)
            val = _sanitize_text(str(it.get("value", ""))).upper()[:14]
            d.text((972 - d.textlength(val, font=fonts["k36"]), by - 6 + yo), val, font=fonts["k36"], fill=col if bi == 0 else C_BG_DEEP)
            draw_rounded(d, (108, by + 46 + yo, 972, by + 110 + yo), 14, (218, 208, 192, 255))
            frac = max(0.14, min(1.0, float(it.get("weight", 0.25 if bi == 0 else 0.9))))
            draw_rounded(d, (108, by + 46 + yo, 108 + max(24, int(864 * frac * pb)), by + 110 + yo), 14, col)
        draw_rounded(d, (108, 774 + yo, 972, 896 + yo), 16, (14, 22, 36, 245))
        draw_c_text(d, 540, 796 + yo, hero_stat[:32], fonts["k30"], C_AMBER)
        draw_c_text(d, 540, 844 + yo, note[:46], fonts["b24"], C_WHITE)

        tracks = items[2:5] if len(items) >= 5 else [{"label": "BƯỚC 01", "value": "ĐỌC DÒNG TIỀN"}, {"label": "BƯỚC 02", "value": "GIỮ THANH KHOẢN"}, {"label": "BƯỚC 03", "value": "TĂNG THU NHẬP"}]
        tcols = [C_AMBER, C_CYAN, C_MINT]
        for i, tr in enumerate(tracks[:3]):
            tp = ease_out_back(max(0.0, min(1.0, (lt - 3.2 - i * 0.35) / 0.45)))
            if tp <= 0.01:
                continue
            px0, py0 = 66 + i * 324, int(1015 + (1.0 - tp) * 55)
            col = tcols[i % 3]
            draw_rounded(d, (px0, py0, px0 + 300, py0 + 210), 22, (14, 22, 36, 244), outline=col, width=3)
            draw_c_text(d, px0 + 150, py0 + 34, f"MŨI NHỌN 0{i+1}", fonts["b22"], (170, 188, 214))
            for li, ln in enumerate(wrap_text_px(d, str(tr.get("value") or tr.get("label", "")).upper(), fonts["k30"], 260, 2)):
                draw_c_text(d, px0 + 150, py0 + 86 + li * 44, ln, fonts["k30"], col if li == 0 else C_WHITE)
        return fr

    # 9. CROSSROADS 2-SIDE DEBATE CTA
    paste_centered(fr, props_cache["signpost"], 540, 925, scale=0.86)
    side1 = items[0] if len(items) > 0 else {"label": "CHỌN AN TOÀN", "sub": "Giữ tiền chờ cơ hội"}
    side2 = items[1] if len(items) > 1 else {"label": "CHỌN TẤN CÔNG", "sub": "Chớp thời cơ đi trước"}
    p_l = ease_out_back(max(0.0, min(1.0, (lt - 0.4) / 0.5)))
    p_r = ease_out_back(max(0.0, min(1.0, (lt - 1.8) / 0.5)))
    if p_l > 0.01:
        lx = int(56 - (1.0 - p_l) * 140)
        draw_rounded(d, (lx, 395, lx + 465, 655), 24, (16, 25, 40, 244), outline=C_AMBER, width=3)
        draw_rounded(d, (lx + 24, 420, lx + 170, 466), 10, C_AMBER)
        draw_c_text(d, lx + 97, 428, "PHE 1", fonts["k28"], C_BG_DEEP)
        d.text((lx + 24, 488), _sanitize_text(str(side1.get("label", ""))).upper()[:18], font=fonts["k32"], fill=C_WHITE)
        for li, ln in enumerate(wrap_text_px(d, str(side1.get("sub", "")), fonts["b24"], 415, 2)):
            d.text((lx + 24, 544 + li * 36), ln, font=fonts["b24"], fill=(195, 210, 230))
    if p_r > 0.01:
        rx = int(558 + (1.0 - p_r) * 140)
        draw_rounded(d, (rx, 515, rx + 465, 775), 24, (16, 25, 40, 244), outline=C_CYAN, width=3)
        draw_rounded(d, (rx + 24, 540, rx + 170, 586), 10, C_CYAN)
        draw_c_text(d, rx + 97, 548, "PHE 2", fonts["k28"], C_BG_DEEP)
        d.text((rx + 24, 608), _sanitize_text(str(side2.get("label", ""))).upper()[:18], font=fonts["k32"], fill=C_WHITE)
        for li, ln in enumerate(wrap_text_px(d, str(side2.get("sub", "")), fonts["b24"], 415, 2)):
            d.text((rx + 24, 664 + li * 36), ln, font=fonts["b24"], fill=(195, 210, 230))
    draw_rounded(d, (96, 1215, 984, 1345), 22, C_AMBER + (245,))
    draw_c_text(d, 540, 1236, "BÌNH LUẬN LỰA CHỌN CỦA BẠN BÊN DƯỚI", fonts["k30"], C_BG_DEEP)
    draw_c_text(d, 540, 1282, note[:46] or "FOLLOW KÊNH ĐỂ XEM PHẦN TIẾP THEO", fonts["b24"], (26, 36, 52))
    return fr


def _pick_fast_workdir(ep_id: str) -> Path:
    """Prefer RAM-backed /dev/shm when >=100 MiB is free to eliminate HDD I/O contention."""
    shm = Path("/dev/shm")
    try:
        if shm.is_dir() and os.access(shm, os.W_OK) and shutil.disk_usage(shm).free > 100 * 1024 * 1024:
            return Path(tempfile.mkdtemp(prefix=f"hsvm_{ep_id}_", dir=str(shm)))
    except Exception:
        pass
    return Path(tempfile.mkdtemp(prefix=f"hsvm_{ep_id}_"))


def render_hosovimo_episode(
    episode: Dict[str, Any],
    fps: int = 60,
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> Tuple[str, str]:
    """Full end-to-end AI Video Studio episode renderer -> (video_url, thumb_url)."""
    t_render0 = time.monotonic()
    ep_id = episode["id"]
    out_fps = min(120, max(24, int(fps or episode.get("fps") or 60)))
    if out_fps >= 120:
        grid_fps, broll_fps, maxrate, bufsize = 24, 15, "4800k", "9600k"
    elif out_fps >= 60:
        grid_fps, broll_fps, maxrate, bufsize = 16, 12, "3400k", "6800k"
    else:
        grid_fps, broll_fps, maxrate, bufsize = 12, 10, "2600k", "5200k"
    work_dir = _pick_fast_workdir(ep_id)
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    out_mp4 = STORAGE_ROOT / f"hsvm_{ep_id}.mp4"
    out_thumb = STORAGE_ROOT / f"hsvm_{ep_id}_thumb.jpg"

    def prog(p: int, msg: str):
        if on_progress:
            on_progress(p, msg)

    try:
        prog(6, "Tải bản đồ vệ tinh Esri thật...")
        loc_key = episode.get("location_preset") or "hanoi_center"
        loc_cfg = dict(LOCATION_PRESETS.get(loc_key, LOCATION_PRESETS["hanoi_center"]))
        has_custom_loc = bool(episode.get("custom_lat") and episode.get("custom_lon"))
        if has_custom_loc:
            loc_cfg["lat"] = float(episode["custom_lat"])
            loc_cfg["lon"] = float(episode["custom_lon"])
        sat_jpg = fetch_esri_satellite(loc_cfg["lat"], loc_cfg["lon"], work_dir / "sat.jpg", cache_key=None if has_custom_loc else loc_key)
        sat_img: Optional[Image.Image] = Image.open(sat_jpg).convert("RGB")

        prog(12, f"Tải & tách khung B-roll HD Pixabay ({broll_fps} FPS)...")
        broll_paths = fetch_pixabay_broll_frames(episode.get("broll_query") or "city skyline aerial", work_dir, fps_out=broll_fps, max_sec=5.5)

        voice_key = episode.get("voice_key") or "north_male"
        v_catalog = get_voice_catalog()
        v_meta = v_catalog.get(voice_key, v_catalog["north_male"])
        scenes = episode.get("scenes") or []
        assert len(scenes) >= 3, "Cần tối thiểu 3 cảnh để dựng video."

        prog(20, f"Thu âm 1-shot đồng nhất giọng {v_meta['label']}...")
        full_narration = " ".join(str(s.get("narration", "")).strip() for s in scenes if str(s.get("narration", "")).strip())
        vo_full = work_dir / "vo_full.wav"
        tts_provider = _synth_full_voiceover(full_narration, vo_full, voice_key=voice_key)
        episode["tts_provider"] = tts_provider

        with wave.open(str(vo_full), "rb") as wf:
            full_audio = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        vo_dur = len(full_audio) / float(SR)

        prog(34, "Đồng bộ nhịp thở giọng đọc & chia khung cảnh...")
        all_words, scene_windows = _align_episode_words_and_scenes(scenes, full_audio, vo_dur)
        total_dur = max(vo_dur + 0.8, scene_windows[-1][1] + 0.7)
        scene_windows[-1] = (scene_windows[-1][0], total_dur)
        sub_chunks = build_subtitle_chunks(all_words, max_words=6)

        prog(42, "Tạo ảnh bìa 9:16 & trộn nhạc nền + SFX chuẩn phát sóng...")
        render_cover_thumbnail(episode, out_thumb)

        sfx_events: List[Tuple[float, str, float]] = [(0.05, "radar_ping", 0.55), (2.35, "whip", 0.68), (2.42, "boom", 0.54)]
        for si in range(1, len(scene_windows)):
            st = scene_windows[si][0]
            sfx_events.append((max(0.0, st - 0.04), "whip", 0.65))
            if si % 2 == 0:
                sfx_events.append((st + 0.25, "pop", 0.45))
        master_wav = work_dir / "master.wav"
        _mix_master_audio(full_audio, sfx_events, total_dur, master_wav, work_dir)
        del full_audio

        out_w, out_h = 720, 1280
        prog(48, f"Dựng khung hình mượt HD 720×1280 ({grid_fps}Hz → {out_fps} FPS)...")
        fonts = _load_fonts()
        theme = _get_theme(episode)
        frame_style = episode.get("frame_style") or "tiktok_frame"
        base_canvas = build_midnight_radar_canvas(theme)
        needed_props = {"compass", "vault", "signpost"}
        for sc in scenes:
            if sc.get("prop"):
                needed_props.add(sc["prop"])
            if sc.get("prop2"):
                needed_props.add(sc["prop2"])
        props_cache = {pid: load_sticker_prop(pid, 500) for pid in needed_props}
        broll_cache: Dict[str, Any] = {"idx": -1, "img": None}
        brand = episode.get("brand_name") or ""

        def _active_sub_state(t_now: float) -> Tuple[int, int]:
            for ci, ch in enumerate(sub_chunks):
                if ch["start"] <= t_now <= ch["end"]:
                    for wi, w in enumerate(ch["words"]):
                        if w["start"] - 0.04 <= t_now <= w["end"] + 0.08:
                            return ci, wi
                    return ci, -1
            return -1, -1

        step_dt = 1.0 / grid_fps
        total_steps = max(1, int(round(total_dur * grid_fps)))
        trans_dur = 0.24
        last_pct = 48
        last_key: Optional[Tuple[Any, ...]] = None
        settled_scene: Dict[str, Any] = {"idx": -1, "img": None}
        concat_entries: List[List[Any]] = []
        frame_count = 0
        _PASTE_CACHE.clear()

        for fi in range(total_steps):
            gt = fi * step_dt
            s_idx = len(scene_windows) - 1
            for i, (w0, w1) in enumerate(scene_windows):
                if w0 <= gt < w1:
                    s_idx = i
                    break
            w0, w1 = scene_windows[s_idx]
            lt = gt - w0
            sc = scenes[s_idx]

            # Free Scene-1 satellite/B-roll memory once we move past Scene 1
            if s_idx > 0 and (sat_img is not None or broll_cache.get("img") is not None):
                sat_img = None
                broll_cache["img"] = None
                broll_cache["idx"] = -1

            tpl = sc.get("template") or "dossier_card"
            sub_st = _active_sub_state(gt)
            settle_t = 999.0 if tpl == "satellite_broll" else (3.0 if tpl == "balance_scale" else 2.6)
            is_dynamic = (s_idx > 0 and lt < trans_dur) or lt < settle_t
            if is_dynamic:
                frame_key: Tuple[Any, ...] = (s_idx, fi, sub_st)
            else:
                # Settled hold tail: crisp word highlight + 1.0s progress bar tick
                hold_sub = sub_st if out_fps >= 60 else (sub_st[0], sub_st[1] // 2 if sub_st[1] >= 0 else -1)
                frame_key = (s_idx, "hold", hold_sub, int(gt))

            if last_key is not None and frame_key == last_key and concat_entries:
                concat_entries[-1][1] += step_dt
            else:
                if not is_dynamic and settled_scene["idx"] == s_idx and settled_scene["img"] is not None:
                    fr = settled_scene["img"].copy()
                else:
                    fr = render_single_scene_frame(
                        sc, lt, base_canvas, sat_img, broll_paths, props_cache, fonts, loc_cfg,
                        broll_cache=broll_cache, broll_fps=broll_fps,
                    )
                    if s_idx > 0 and lt < trans_dur:
                        tp = lt / trans_dur
                        fr = apply_whip_blur(fr, int(round((1.0 - tp) * 24)), rgb_split=int((1.0 - tp) * 7))
                    elif not is_dynamic:
                        settled_scene["idx"] = s_idx
                        settled_scene["img"] = fr.copy()

                _draw_broadcast_chrome(fr, brand, sc.get("kicker") or f"CẢNH {s_idx+1}", sc.get("source") or "", s_idx + 1, len(scenes), gt, total_dur, fonts, theme=theme, frame_style=frame_style)
                _draw_safe_subtitle(fr, sub_chunks, gt, fonts["b34"], accent=theme["accent"])
                small = fr.resize((out_w, out_h), Image.Resampling.BILINEAR)
                if small.mode != "RGB":
                    small = small.convert("RGB")
                f_path = work_dir / f"kf_{frame_count:04d}.jpg"
                small.save(f_path, format="JPEG", quality=84)
                concat_entries.append([f_path, step_dt])
                frame_count += 1
                last_key = frame_key
                del fr, small

            if fi % 160 == 159:
                gc.collect()

            pct = 48 + int(34 * (fi / max(1, total_steps)))
            if pct >= last_pct + 4:
                last_pct = pct
                prog(pct, f"Đang dựng hình {frame_count} khung chính ({pct}%)...")

        settled_scene["img"] = None
        _PASTE_CACHE.clear()
        gc.collect()

        # Write FFmpeg concat manifest (repeat last image per FFmpeg concat demuxer spec)
        concat_txt = work_dir / "concat.txt"
        lines: List[str] = []
        for f_path, dur_s in concat_entries:
            lines.append(f"file '{f_path.as_posix()}'")
            lines.append(f"duration {dur_s:.4f}")
        if concat_entries:
            lines.append(f"file '{concat_entries[-1][0].as_posix()}'")
        concat_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

        prog(85, f"Đóng gói MP4 chuẩn TikTok ({frame_count} khung → {out_fps} FPS)...")
        tmp_mp4 = STORAGE_ROOT / f"hsvm_{ep_id}.tmp.mp4"
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(master_wav),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "ultrafast", "-tune", "fastdecode", "-crf", "23", "-r", str(out_fps),
            "-maxrate", maxrate, "-bufsize", bufsize,
            "-x264-params", "rc-lookahead=0:ref=1:bframes=0:scenecut=0:subme=0:me=dia:aq-mode=0:trellis=0:threads=2",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "128k", "-ar", str(SR),
            "-shortest", str(tmp_mp4),
        ]
        res = subprocess.run(cmd, check=False, capture_output=True, text=True)
        if res.returncode != 0:
            tmp_mp4.unlink(missing_ok=True)
            raise RuntimeError(f"FFmpeg encode failed with code {res.returncode}: {res.stderr[-300:]}")
        tmp_mp4.replace(out_mp4)
    finally:
        try:
            shutil.rmtree(work_dir, ignore_errors=True)
        except Exception:
            pass
        gc.collect()

    elapsed_s = round(time.monotonic() - t_render0, 1)
    episode["render_seconds"] = elapsed_s
    episode["fps"] = out_fps
    logger.info(
        "[HSVM] Finished ep=%s frames=%d fps=%d tts=%s elapsed=%.1fs size=%dB",
        ep_id, frame_count, out_fps, episode.get("tts_provider"), elapsed_s, out_mp4.stat().st_size,
    )
    ts = int(time.time())
    prog(100, f"Hoàn tất xuất video MP4 {out_fps} FPS ({elapsed_s}s)!")
    return (
        settings.asset_url(f"/api/v1/assets/videos/{out_mp4.name}?v={ts}"),
        settings.asset_url(f"/api/v1/assets/images/{out_thumb.name}?v={ts}"),
    )


def _extract_json_blob(txt: str) -> Dict[str, Any]:
    clean = re.sub(r"^```(?:json)?\s*|\s*```$", "", (txt or "").strip())
    try:
        return json.loads(clean)
    except Exception:
        s0 = clean.find("{")
        s1 = clean.rfind("}")
        if s0 >= 0 and s1 > s0:
            return json.loads(clean[s0 : s1 + 1])
        raise


def _call_gemini_json(
    prompt: str,
    temperature: float = 0.45,
    timeout: int = 45,
    use_google_search: bool = False,
) -> Dict[str, Any]:
    gk = settings.GEMINI_API_KEY
    if not gk:
        raise RuntimeError("Thiếu GEMINI_API_KEY trên server.")
    model_candidates = [
        "gemini-3.5-flash-lite",
        settings.GEMINI_MODEL or "gemini-4-hydrogen",
        "gemini-4-hydrogen",
        "gemini-3.1-flash-lite",
    ]
    seen = set()
    last_err = None
    for m in model_candidates:
        if not m or m in seen:
            continue
        seen.add(m)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={gk}"
        payload: Dict[str, Any] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature},
        }
        if use_google_search:
            payload["tools"] = [{"google_search": {}}]
        else:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        for att in range(2):
            try:
                req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts") or []
                txt = "\n".join(str(p.get("text") or "") for p in parts if p.get("text")).strip()
                return _extract_json_blob(txt)
            except Exception as exc:
                last_err = exc
                logger.warning("Gemini JSON call (%s, search=%s, att %d) failed: %s", m, use_google_search, att + 1, exc)
                if use_google_search and "429" in str(exc):
                    raise RuntimeError(f"Search grounding quota 429: {exc}")
                if att == 0 and any(code in str(exc) for code in ("429", "503")):
                    time.sleep(2)
                    continue
                break
    raise RuntimeError(f"Không thể gọi Gemini: {last_err}")


def analyze_reference_url(url: str) -> Dict[str, Any]:
    """Extract metadata & broadcast style DNA from a TikTok / YouTube / Reels / web sample link."""
    clean_url = (url or "").strip()
    if not clean_url:
        raise ValueError("Chưa nhập link video mẫu.")
    if not re.match(r"^https?://", clean_url, flags=re.I):
        clean_url = "https://" + clean_url

    parsed_u = urllib.parse.urlsplit(clean_url)
    host = (parsed_u.netloc or "").lower()
    platform = "tiktok" if "tiktok" in host else ("youtube" if ("youtu.be" in host or "youtube" in host) else ("instagram" if "instagram" in host else "web"))
    handle_m = re.search(r"/@([A-Za-z0-9._-]+)", parsed_u.path)
    author = f"@{handle_m.group(1)}" if handle_m else ""
    title = ""
    description = ""
    thumb_url = ""
    fetched = False
    ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

    # Tier 1: Lightweight official oEmbed (works well on TikTok & YouTube even from cloud IPs)
    oembed_url = None
    if platform == "tiktok":
        oembed_url = f"https://www.tiktok.com/oembed?url={urllib.parse.quote(clean_url, safe='')}"
    elif platform == "youtube":
        oembed_url = f"https://www.youtube.com/oembed?url={urllib.parse.quote(clean_url, safe='')}&format=json"

    if oembed_url:
        try:
            req = urllib.request.Request(oembed_url, headers={"User-Agent": ua, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                oe = json.loads(resp.read().decode("utf-8", errors="ignore"))
            title = (oe.get("title") or "").strip()
            author = (oe.get("author_unique_id") and f"@{oe['author_unique_id']}") or oe.get("author_name") or author
            thumb_url = (oe.get("thumbnail_url") or "").strip()
            if title or author:
                fetched = True
        except Exception as exc:
            logger.info("oEmbed lookup skipped (%s): %s", platform, exc)

    # Tier 2: Lightweight HTML og:title / og:description fallback (max 128 KB)
    if not title:
        try:
            req = urllib.request.Request(clean_url, headers={"User-Agent": ua, "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                html = resp.read(131072).decode("utf-8", errors="ignore")
            m_t = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', html, re.I) or re.search(r"<title[^>]*>([^<]+)</title>", html, re.I)
            m_d = re.search(r'<meta[^>]+(?:property=["\']og:description["\']|name=["\']description["\'])[^>]+content=["\']([^"\']+)', html, re.I)
            m_i = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', html, re.I)
            if m_t:
                title = m_t.group(1).strip()
                fetched = True
            if m_d:
                description = m_d.group(1).strip()
            if m_i and not thumb_url:
                thumb_url = m_i.group(1).strip()
        except Exception as exc:
            logger.info("HTML meta scrape skipped: %s", exc)

    fallback_dna = {
        "summary": (
            f"Học phong cách dựng video ngắn chuyên nghiệp từ {author or platform.upper()}: "
            "mở đầu bằng cú sốc/nghịch lý 2 giây đầu, cắt cảnh nhanh 9 nhịp kèm đồ họa số liệu nổi bật và câu hỏi chốt kích bình luận."
        ),
        "hook_style": "Mở thẳng vào con số gây sốc hoặc câu hỏi đánh trúng tâm lý ngay giây đầu tiên",
        "pacing": "Nhanh, gãy gọn 9 cảnh (~75–85 giây), mỗi cảnh 1 ý đắt giá kèm số liệu/đồ họa minh họa",
        "tone": "Sắc bén, gãy gọn, tự nhiên như người kể chuyện chia sẻ góc nhìn thật",
        "recommended_theme": "amber_night",
        "recommended_voice": "north_male",
        "suggested_broll_query": "city skyline aerial finance technology",
    }
    style_dna = dict(fallback_dna)
    if settings.GEMINI_API_KEY:
        try:
            ref_prompt = f"""Bạn là chuyên gia phân tích format video ngắn TikTok/Shorts/Reels.
Phân tích video mẫu sau để rút ra CÔNG THỨC PHONG CÁCH (Style DNA) áp dụng cho video mới của người dùng (trả về JSON thuần, tiếng Việt ngắn gọn):
- Nền tảng: {platform}
- Kênh/Tác giả: {author or "không rõ"}
- Link: {clean_url}
- Tiêu đề/Caption đọc được: {title or "(nền tảng ẩn tiêu đề)"}
- Mô tả đọc được: {description or "(không có)"}

Trả về JSON đúng schema:
{{
  "summary": "Tóm tắt 1-2 câu ngắn gọn phong cách học được từ video mẫu",
  "hook_style": "Cách mở đầu 3 giây đầu",
  "pacing": "Nhịp cắt cảnh & độ dài câu",
  "tone": "Tông giọng kể chuyện",
  "recommended_theme": "amber_night hoặc cyan_radar hoặc crimson_pulse",
  "recommended_voice": "north_male hoặc north_female",
  "suggested_broll_query": "3-5 English keywords for Pixabay 1080p B-roll"
}}"""
            ai_dna = _call_gemini_json(ref_prompt, temperature=0.35, timeout=30)
            if isinstance(ai_dna, dict) and ai_dna.get("summary"):
                if ai_dna.get("recommended_theme") not in THEME_CATALOG:
                    ai_dna["recommended_theme"] = "amber_night"
                if ai_dna.get("recommended_voice") not in ("north_male", "north_female"):
                    ai_dna["recommended_voice"] = "north_male"
                style_dna.update(ai_dna)
        except Exception as exc:
            logger.warning("Gemini reference analysis fallback: %s", exc)

    return {
        "url": clean_url,
        "platform": platform,
        "author": author,
        "title": title,
        "description": description,
        "thumbnail_url": thumb_url,
        "fetched": fetched,
        "style_dna": style_dna,
    }


_VI_STOPWORDS = {
    "cua", "va", "cho", "trong", "nhung", "nguoi", "viet", "nam", "vi", "sao", "tai",
    "khi", "co", "khong", "cac", "mot", "la", "den", "nay", "hay", "voi", "nhu", "tu",
    "ve", "ra", "bi", "duoc", "se", "da", "dang", "phai", "nen", "hon", "rat", "nhieu",
    "de", "thi", "van", "chi", "lam", "video", "kenh", "tap", "nghich", "ly", "cau",
    "chuyen", "su", "that", "bi", "mat", "cach", "gioi", "tre", "hien", "nay", "moi",
    "the", "nao", "gi", "con", "so", "ve", "vao", "tren", "duoi", "sau", "truoc", "ban",
    "cang", "ngay", "nhung", "dieu", "mat", "nhanh", "manh", "cao", "thap", "lon", "nho",
}

_FLUFF_BANNED_PATTERNS = (
    "5 thoi quen", "3 thoi quen", "day som de thanh cong", "bi quyet thanh cong",
    "cach lam giau nhanh", "dung bo lo", "luat hap dan", "nang luong vu tru",
)


def _vi_fold(text: str) -> str:
    s = (text or "").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9\s]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


_VI_SYNONYM_PHRASES: Tuple[Tuple[str, str], ...] = (
    ("tri tue nhan tao", "concept_ai"),
    ("tu dong hoa", "concept_ai"),
    ("may hoc", "concept_ai"),
    ("mua nha", "concept_bds_nha"),
    ("thue nha", "concept_bds_nha"),
    ("so huu nha", "concept_bds_nha"),
    ("bat dong san", "concept_bds_nha"),
    ("chung cu", "concept_bds_nha"),
    ("can ho", "concept_bds_nha"),
    ("nha noi do", "concept_bds_nha"),
    ("ban dan", "concept_chip_ai"),
    ("quang khac", "concept_chip_ai"),
    ("thu nhap", "concept_thu_nhap"),
    ("muc luong", "concept_thu_nhap"),
    ("tri hoan", "concept_tri_hoan"),
    ("that nghiep", "concept_viec_lam"),
    ("thi truong lao dong", "concept_viec_lam"),
    ("tuyen dung", "concept_viec_lam"),
)


def _vi_concepts(text: str) -> set:
    folded = _vi_fold(text)
    toks = folded.split()
    concepts = set()
    if "ai" in toks:
        concepts.add("concept_ai")
    if "chip" in toks or "nvidia" in toks or "euv" in toks:
        concepts.add("concept_chip_ai")
    if "luong" in toks:
        concepts.add("concept_thu_nhap")
    for phrase, tag in _VI_SYNONYM_PHRASES:
        if phrase in folded:
            concepts.add(tag)
    return concepts


def _vi_keywords(text: str) -> set:
    toks = _vi_fold(text).split()
    return {t for t in toks if (len(t) >= 3 or t in ("ai", "my", "ev") or any(c.isdigit() for c in t)) and t not in _VI_STOPWORDS}


def is_duplicate_idea(cand_title: str, cand_extra: str, existing_texts: Sequence[str]) -> bool:
    """Deterministic Vietnamese semantic deduplicator: blocks exact, near-exact, and rephrased topic repeats."""
    ct_norm = _vi_fold(cand_title)
    if not ct_norm:
        return True
    c_kw_title = _vi_keywords(cand_title)
    c_kw_all = _vi_keywords(f"{cand_title} {cand_extra}")
    c_concepts = _vi_concepts(cand_title)
    c_concepts_all = _vi_concepts(f"{cand_title} {cand_extra}")

    for raw_ex in existing_texts:
        ex_norm = _vi_fold(str(raw_ex or ""))
        if not ex_norm:
            continue
        if len(ct_norm) >= 12 and (ct_norm in ex_norm or ex_norm in ct_norm):
            return True
        if difflib.SequenceMatcher(None, ct_norm, ex_norm[: max(len(ct_norm) + 30, 120)]).ratio() >= 0.62:
            return True
        e_concepts = _vi_concepts(ex_norm)
        # Block rephrased same-pillar ideas (e.g. "Thuê nhà" vs "Mua nhà nội đô", "AI & thu nhập" vs "Tự động hóa & bằng đại học")
        if c_concepts and e_concepts:
            shared_c = c_concepts & e_concepts
            if len(shared_c) >= 2 or (shared_c & {"concept_bds_nha", "concept_chip_ai", "concept_tri_hoan"}):
                return True
            if "concept_ai" in shared_c and ({"concept_thu_nhap", "concept_viec_lam"} & (c_concepts_all | e_concepts)):
                return True
        e_kw = _vi_keywords(ex_norm)
        if not e_kw:
            continue
        for c_kw in (c_kw_title, c_kw_all):
            if not c_kw:
                continue
            inter = len(c_kw & e_kw)
            if inter == 0:
                continue
            union = len(c_kw | e_kw)
            jacc = inter / float(max(1, union))
            overlap = inter / float(max(1, min(len(c_kw), len(e_kw))))
            if jacc >= 0.36 or (inter >= 3 and overlap >= 0.55):
                return True
    return False


def _is_high_quality_idea(item: Dict[str, Any]) -> bool:
    """Hard editorial gate: rejects generic motivational fluff or dataless garbage."""
    title = str(item.get("title") or "").strip()
    prompt = str(item.get("prompt") or "").strip()
    hook = str(item.get("viral_hook") or "").strip()
    key_data = item.get("key_data") if isinstance(item.get("key_data"), list) else []
    clean_data = [str(x).strip() for x in key_data if str(x).strip()]
    if len(title) < 12 or len(prompt) < 110 or len(hook) < 15 or len(clean_data) < 2:
        return False
    combined_data = " ".join(clean_data) + " " + prompt
    if not re.search(r"\d", combined_data):
        return False
    folded = _vi_fold(f"{title} {hook} {prompt}")
    if any(bad in folded for bad in _FLUFF_BANNED_PATTERNS):
        return False
    return True


def generate_style_ideas(
    style_profile: Dict[str, Any],
    existing_texts: Sequence[str],
    count: int = 5,
    focus_area: str = "",
) -> Tuple[List[Dict[str, Any]], bool]:
    """Generate research-backed, cross-disciplinary, non-duplicate viral ideas locked to a Style Profile."""
    req_count = max(3, min(8, int(count or 5)))
    ask_n = req_count + 3  # Over-generate slightly so strict dedup + quality gate still yields a full crisp batch
    cur_year = time.strftime("%Y")
    cur_month = time.strftime("%m/%Y")

    st_name = style_profile.get("name") or "Phong cách đã ghim"
    st_summary = style_profile.get("summary") or ""
    st_hook = style_profile.get("hook_style") or ""
    st_pacing = style_profile.get("pacing") or ""
    st_tone = style_profile.get("tone") or ""
    st_custom = (style_profile.get("custom_instructions") or "").strip()

    blacklist_lines = [str(t).strip()[:160] for t in existing_texts if str(t).strip()][:65]
    blacklist_block = "\n".join(f"- {ln}" for ln in blacklist_lines) if blacklist_lines else "- (Chưa có chủ đề cũ)"
    focus_block = (
        f"\nTRỌNG TÂM NGƯỜI DÙNG MUỐN ĐÀO SÂU ĐỢT NÀY: {focus_area.strip()}\n"
        if focus_area.strip()
        else "\nTRỌNG TÂM ĐỢT NÀY: Tự chọn các chủ đề nóng, giàu tri thức liên ngành nhất tại Việt Nam & toàn cầu hiện nay.\n"
    )

    prompt = f"""Bạn là Tổng biên tập nghiên cứu nội dung đa ngành & chiến lược gia viral TikTok/Shorts hàng đầu (thời điểm hiện tại: {cur_month}).
Nhiệm vụ: Nghiên cứu & đề xuất ĐÚNG {ask_n} ý tưởng video CỰC KỲ HẤP DẪN, CÓ CHIỀU SÂU TRI THỨC & KHẢ NĂNG LÊN XU HƯỚNG CAO, bám sát 100% PHONG CÁCH ĐÃ GHIM dưới đây.

PHONG CÁCH KÊNH ĐANG ÁP DỤNG (BẮT BUỘC TUÂN THỦ):
- Tên phong cách: {st_name}
- Tóm tắt DNA: {st_summary}
- Kiểu mở Hook 2-3s đầu: {st_hook}
- Nhịp kể & cấu trúc: {st_pacing}
- Giọng điệu: {st_tone}
{f"- QUY TẮC RIÊNG BẮT BUỘC TỪ NGƯỜI DÙNG: {st_custom}" if st_custom else ""}
{focus_block}
DANH SÁCH CHỦ ĐỀ ĐÃ LÀM / ĐÃ GỢI Ý / ĐÃ BỎ QUA — TUYỆT ĐỐI CẤM TRÙNG LẶP HOẶC ĐỔI CÁCH DIỄN ĐẠT NA NÁ:
{blacklist_block}

TIÊU CHUẨN BIÊN TẬP BẮT BUỘC (CẤM TUYỆT ĐỐI NỘI DUNG RÁC):
1. KHÔNG ĐƯỢC RÁC: Tuyệt đối cấm đạo lý suông, motivation chung chung ("5 thói quen thành công", "dậy sớm"), tin đồn showbiz nhảm, hay bài liệt kê hời hợt.
2. TỔNG HỢP TRI THỨC ĐA LĨNH VỰC: Mỗi ý tưởng PHẢI kết nối ít nhất 2–3 lĩnh vực (ví dụ: Kinh tế vĩ mô × Tâm lý hành vi × Đô thị học; Công nghệ AI × Địa chính trị × Thị trường lao động; Tài chính cá nhân × Nhân khẩu học × Lịch sử kinh tế; Chuỗi cung ứng × Năng lượng × Hành vi tiêu dùng; Khoa học thần kinh × Thiết kế sản phẩm × Kinh tế chú ý).
3. NGHIÊN CỨU & SỐ LIỆU THỰC TẾ: Mỗi ý tưởng PHẢI kèm ít nhất 3 con số/số liệu thực tế có đơn vị rõ ràng (%, tỷ USD, triệu đồng, năm...) và nêu nguồn uy tín tham chiếu (IMF, World Bank, WEF, GSO/Tổng cục Thống kê, NHNN, OECD, McKinsey, Gartner, nghiên cứu đại học/báo cáo ngành {cur_year}...). Tuyệt đối KHÔNG tự bịa số liệu ảo.
4. CƠ CHẾ VIRAL THẬT SỰ:
   - Hook 2 giây đầu phải tạo nghịch lý / cú lật nhận thức mạnh.
   - Đánh trực diện vào tiền bạc, sự nghiệp, sức khỏe, tâm lý hoặc tương lai sát sườn người xem Việt Nam.
   - Có góc tranh luận 2 phe tự nhiên để bùng nổ bình luận & chia sẻ.
5. ĐA DẠNG TRONG CÙNG 1 ĐỢT & KHÔNG LẶP CHỦ ĐỀ LÕI: {ask_n} ý tưởng phải thuộc các chủ đề lõi HOÀN TOÀN KHÁC NHAU (nếu danh sách cấm đã có BĐS/nhà ở, AI/việc làm, chip bán dẫn hoặc trì hoãn thì TUYỆT ĐỐI chuyển sang các mảng hoàn toàn mới như y sinh học, năng lượng, địa chính trị thương mại, lịch sử kinh tế, tâm lý học đám đông, nông nghiệp công nghệ, hạ tầng giao thông, kinh tế văn hóa/giải trí, nhân khẩu học...).

TRẢ VỀ DUY NHẤT JSON THUẦN (không lời dẫn, không ```json) ĐÚNG SCHEMA:
{{
  "ideas": [
    {{
      "title": "Tiêu đề sắc bén, gợi tò mò (10-18 từ)",
      "domain": "2-3 lĩnh vực giao thoa (vd: Kinh tế vĩ mô · Tâm lý hành vi · Đô thị)",
      "viral_hook": "Câu mở đầu 2 giây đầu cực gắt tạo nghịch lý hoặc cú lật nhận thức",
      "viral_score": 92,
      "viral_reason": "1 câu giải thích ngắn vì sao ý này dễ lên xu hướng & bùng nổ bình luận",
      "key_data": [
        "Số liệu nghiên cứu 1 có con số + đơn vị rõ ràng",
        "Số liệu nghiên cứu 2 có con số + đơn vị rõ ràng",
        "Số liệu nghiên cứu 3 có con số + đơn vị rõ ràng"
      ],
      "sources": ["Nguồn uy tín 1", "Nguồn uy tín 2"],
      "prompt": "Đoạn prompt hoàn chỉnh 100-150 từ tiếng Việt chứa đầy đủ nghịch lý, 3-4 số liệu thực tế có đơn vị, phân tích đa ngành, 3 bài học/hệ quả thực chiến và câu hỏi tranh luận 2 phe cuối video — sẵn sàng đưa thẳng vào AI viết kịch bản 9 cảnh."
    }}
  ]
}}"""

    grounded = False
    raw_candidates: List[Dict[str, Any]] = []

    # Tier 1: Real-time Google Search grounded research
    try:
        res = _call_gemini_json(prompt, temperature=0.65, timeout=70, use_google_search=True)
        if isinstance(res, dict) and isinstance(res.get("ideas"), list) and res["ideas"]:
            raw_candidates.extend(x for x in res["ideas"] if isinstance(x, dict))
            grounded = True
    except Exception as exc:
        logger.warning("Grounded idea generation fallback to pure JSON: %s", exc)

    def _filter_batch(cands: List[Dict[str, Any]], seen_pool: List[str]) -> List[Dict[str, Any]]:
        accepted: List[Dict[str, Any]] = []
        now = int(time.time())
        for item in cands:
            if len(accepted) >= req_count:
                break
            if not _is_high_quality_idea(item):
                continue
            title = str(item.get("title") or "").strip()
            hook = str(item.get("viral_hook") or "").strip()
            prompt_txt = str(item.get("prompt") or "").strip()
            if is_duplicate_idea(title, f"{hook} {prompt_txt[:140]}", seen_pool):
                continue
            key_data = [str(d).strip() for d in (item.get("key_data") or []) if str(d).strip()][:4]
            sources = [str(s).strip() for s in (item.get("sources") or []) if str(s).strip()][:4]
            try:
                vscore = max(75, min(99, int(item.get("viral_score") or 88)))
            except Exception:
                vscore = 88
            clean_obj = {
                "id": f"idea_{uuid.uuid4().hex[:8]}",
                "title": title[:160],
                "domain": str(item.get("domain") or "Đa lĩnh vực · Nghiên cứu").strip()[:80],
                "viral_hook": hook[:220],
                "viral_score": vscore,
                "viral_reason": str(item.get("viral_reason") or "").strip()[:220],
                "key_data": key_data,
                "sources": sources,
                "prompt": prompt_txt[:1600],
                "grounded": grounded,
                "status": "fresh",
                "episode_id": None,
                "created_at": now,
                "used_at": None,
            }
            accepted.append(clean_obj)
            seen_pool.append(f"{title} {hook}")
        return accepted

    pool = list(existing_texts)
    winners = _filter_batch(raw_candidates, pool)

    # Tier 2 fallback if search grounding failed or too many items were filtered as duplicates
    if len(winners) < min(3, req_count):
        try:
            res2 = _call_gemini_json(prompt, temperature=0.72, timeout=65, use_google_search=False)
            extra = [x for x in (res2.get("ideas") or []) if isinstance(x, dict)] if isinstance(res2, dict) else []
            need = req_count - len(winners)
            prev_grounded = grounded
            grounded = False
            more = _filter_batch(extra, pool)[:need]
            grounded = prev_grounded
            winners.extend(more)
        except Exception as exc:
            if not winners:
                raise RuntimeError(f"Không thể nghiên cứu ý tưởng mới: {exc}")

    return winners[:req_count], grounded


def refine_style_profile(profile: Dict[str, Any], feedback: str) -> Dict[str, Any]:
    """Use Gemini to absorb user's Vietnamese customization feedback into structured Style DNA."""
    fb = (feedback or "").strip()
    if not fb:
        return dict(profile)

    updated = dict(profile)
    existing_custom = (updated.get("custom_instructions") or "").strip()
    fallback_custom = f"{existing_custom}\n- {fb}".strip() if existing_custom else fb

    if not settings.GEMINI_API_KEY:
        updated["custom_instructions"] = fallback_custom
        return updated

    prompt = f"""Bạn là đạo diễn phong cách video ngắn TikTok/Shorts/Reels.
Người dùng đã lưu một PHONG CÁCH (Style Profile) và vừa gửi yêu cầu TÙY CHỈNH để AI hiểu và áp dụng đồng bộ cho các video sau.

PHONG CÁCH HIỆN TẠI:
- Tên: {updated.get("name", "")}
- Tóm tắt: {updated.get("summary", "")}
- Hook 3s: {updated.get("hook_style", "")}
- Nhịp cắt: {updated.get("pacing", "")}
- Giọng điệu: {updated.get("tone", "")}
- Yêu cầu riêng trước đó: {existing_custom or "(chưa có)"}
- Giọng đọc hiện tại: {updated.get("voice_key", "north_male")}
- Tông màu hiện tại: {updated.get("theme_id", "amber_night")}
- Khung hiển thị hiện tại: {updated.get("frame_style", "tiktok_frame")}
- Từ khóa B-roll hiện tại: {updated.get("suggested_broll_query", "")}

YÊU CẦU TÙY CHỈNH MỚI TỪ NGƯỜI DÙNG:
{fb}

NHIỆM VỤ: Cập nhật lại Style DNA bằng tiếng Việt ngắn gọn, rõ ràng, cụ thể để AI viết kịch bản luôn tuân thủ chính xác ở mọi tập sau. Giữ lại điểm tốt cũ nếu người dùng không yêu cầu đổi.
Trả về DUY NHẤT JSON thuần (không ```json):
{{
  "summary": "Tóm tắt 1-2 câu đã cập nhật đúng ý người dùng",
  "hook_style": "Cách mở đầu 3 giây đầu",
  "pacing": "Nhịp cắt cảnh & cấu trúc câu",
  "tone": "Giọng điệu & sắc thái kể chuyện",
  "custom_instructions": "Danh sách quy tắc ngắn gọn, rõ ràng AI BẮT BUỘC tuân theo từ góp ý của người dùng",
  "voice_key": "north_male hoặc north_female (giữ nguyên nếu người dùng không yêu cầu đổi)",
  "theme_id": "amber_night hoặc cyan_radar hoặc crimson_pulse (giữ nguyên nếu người dùng không yêu cầu đổi)",
  "frame_style": "tiktok_frame hoặc minimal_clean (giữ nguyên nếu người dùng không yêu cầu đổi)",
  "suggested_broll_query": "3-5 English keywords for Pixabay B-roll"
}}"""
    try:
        res = _call_gemini_json(prompt, temperature=0.35, timeout=35)
        if isinstance(res, dict):
            for k in ("summary", "hook_style", "pacing", "tone", "custom_instructions", "suggested_broll_query"):
                val = str(res.get(k) or "").strip()
                if val:
                    updated[k] = val
            if res.get("voice_key") in ("north_male", "north_female"):
                updated["voice_key"] = res["voice_key"]
            if res.get("theme_id") in THEME_CATALOG:
                updated["theme_id"] = res["theme_id"]
            if res.get("frame_style") in ("tiktok_frame", "minimal_clean"):
                updated["frame_style"] = res["frame_style"]
            if not updated.get("custom_instructions"):
                updated["custom_instructions"] = fallback_custom
            return updated
    except Exception as exc:
        logger.warning("refine_style_profile fallback: %s", exc)

    updated["custom_instructions"] = fallback_custom
    return updated


def generate_hosovimo_script(
    topic: str,
    brand_name: str = "",
    episode_code: str = "",
    location_preset: str = "hanoi_center",
    reference_url: str = "",
    reference_style: Optional[Dict[str, Any]] = None,
    voice_key: str = "north_male",
    theme_id: str = "amber_night",
    frame_style: str = "tiktok_frame",
    style_profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate a sharp 9-scene broadcast documentary video script from any prompt + optional pinned/reference style."""
    prop_ids = [p["id"] for p in PROP_CATALOG]
    tpl_ids = [t["id"] for t in TEMPLATE_CATALOG]

    ref_info = reference_style
    if style_profile:
        ref_info = {
            "style_profile_id": style_profile.get("id", ""),
            "name": style_profile.get("name", ""),
            "url": style_profile.get("source_url") or reference_url or "",
            "platform": style_profile.get("platform") or "custom",
            "author": style_profile.get("author") or "",
            "title": style_profile.get("title") or style_profile.get("name") or "",
            "style_dna": {
                "summary": style_profile.get("summary", ""),
                "hook_style": style_profile.get("hook_style", ""),
                "pacing": style_profile.get("pacing", ""),
                "tone": style_profile.get("tone", ""),
                "custom_instructions": style_profile.get("custom_instructions", ""),
                "recommended_theme": style_profile.get("theme_id", theme_id),
                "recommended_voice": style_profile.get("voice_key", voice_key),
                "suggested_broll_query": style_profile.get("suggested_broll_query", ""),
            },
        }
    elif reference_url and not ref_info:
        try:
            ref_info = analyze_reference_url(reference_url)
        except Exception:
            ref_info = None

    ref_block = ""
    if ref_info:
        dna = ref_info.get("style_dna") or ref_info
        custom_instr = str(dna.get("custom_instructions") or ref_info.get("custom_instructions") or "").strip()
        style_label = ref_info.get("name") or ref_info.get("author") or ref_info.get("title") or ref_info.get("url") or "Phong cách đã lưu"
        ref_block = (
            "\nPHONG CÁCH ĐÃ GHIM & ĐỒNG BỘ CỦA NGƯỜI DÙNG (BẮT BUỘC TUÂN THỦ NHỊP KỂ, CẤU TRÚC & CHẤT RIÊNG NÀY):\n"
            f"- Tên/Nguồn phong cách: {style_label}\n"
            f"- Tóm tắt style: {dna.get('summary', '')}\n"
            f"- Cách mở hook 3s đầu: {dna.get('hook_style', '')}\n"
            f"- Nhịp cắt & giọng kể: {dna.get('pacing', '')} | {dna.get('tone', '')}\n"
        )
        if custom_instr:
            ref_block += f"- YÊU CẦU TÙY CHỈNH RIÊNG BẮT BUỘC TỪ NGƯỜI DÙNG:\n{custom_instr}\n"

    channel_line = f'cho kênh "{brand_name}"' if brand_name.strip() else "đa năng (KHÔNG tự bịa tên kênh cố định)"
    voice_note = "giọng nữ miền Bắc truyền cảm, gãy gọn" if voice_key == "north_female" else "giọng nam miền Bắc ấm áp, sắc bén"

    prompt = f"""Bạn là biên kịch & đạo diễn video ngắn TikTok/Shorts/Reels chuyên nghiệp {channel_line}, chuyên dựng dạng đồ họa dữ liệu & kể chuyện cuốn hút (nhịp sắc bén, hiện đại, rõ số liệu, không sáo rỗng).
{ref_block}
NHIỆM VỤ: Từ ý tưởng/prompt của người dùng dưới đây, viết kịch bản HOÀN CHỈNH gồm ĐÚNG 9 CẢNH (tổng 300–355 từ tiếng Việt, ~75–85 giây đọc bằng {voice_note}) trả về DUY NHẤT JSON hợp lệ (không bọc ```json).

Ý TƯỞNG / PROMPT NGƯỜI DÙNG NHẬP:
{topic}

QUY TẮC BẮT BUỘC:
- Bám sát 100% chủ đề và số liệu người dùng đưa; tuyệt đối KHÔNG tự bịa số liệu ảo và KHÔNG nhắc tới tên kênh nào khác ngoài tên người dùng nhập (nếu người dùng không nhập tên kênh thì không nhắc tên kênh trong lời đọc hay callout).
- Cảnh 1 (template: "satellite_broll"): Vào thẳng cú sốc/nghịch lý/câu hỏi đắt giá ngay câu đầu tiên. TUYỆT ĐỐI KHÔNG nhắc "từ vệ tinh", "từ trên cao", "nhìn vào màn hình".
- Đảo đều các template trong danh sách {tpl_ids}: Cảnh 1 dùng "satellite_broll", Cảnh 9 dùng "crossroads_cta", Cảnh 2–8 dùng đa dạng (dossier_card, bar_comparison, trend_crash_chart, donut_metrics, balance_scale, two_cards, stress_meter) — KHÔNG để 2 cảnh liên tiếp trùng template.
- KHÔNG dùng ký tự mũi tên "→" hay emoji trong chữ hiển thị (viết "95% CÒN 34%" hoặc "8-13%").
- Lời đọc ("narration") viết rõ chữ/số để giọng đọc tiếng Việt phát âm tự nhiên (ví dụ "191 triệu", "8,4 đến 9,1 phần trăm"), mỗi cảnh 28–42 từ.
- Chọn "prop" và "prop2" chỉ từ danh sách: {prop_ids}.

SCHEMA JSON CHÍNH XÁC:
{{
  "title": "Tiêu đề ngắn gọn sắc bén của video",
  "broll_query": "3-5 English keywords for Pixabay B-roll matching this exact topic",
  "palette": {{
    "bg_dark": "#0B1018 (màu nền tối sâu sang trọng phù hợp chủ đề)",
    "accent": "#F5A623 (màu nhấn sáng nổi bật phù hợp chủ đề & phong cách)",
    "accent2": "#22D3EE (màu nhấn phụ hài hòa tương phản tốt)"
  }},
  "tiktok_caption": "Caption TikTok ngắn cuốn + 5 hashtag phù hợp chủ đề",
  "pinned_comment": "Câu hỏi tranh luận 2 phe để ghim đầu bình luận",
  "cover": {{
    "line1": "DÒNG CHÍNH NỔI BẬT (TỐI ĐA 4 TỪ)",
    "line2": "DÒNG PHỤ CÓ SỐ LIỆU/Ý CHÍNH (TỐI ĐA 6 TỪ)",
    "red_bar": "THANH ĐỎ HOOK CÂU HỎI (TỐI ĐA 7 TỪ)",
    "bottom_ticker": "3 ĐIỂM NỔI BẬT NGĂN CÁCH BẰNG DẤU CHẤM",
    "props": ["prop_id_1", "prop_id_2", "prop_id_3"]
  }},
  "scenes": [
    {{
      "id": 1,
      "template": "satellite_broll",
      "kicker": "NHÃN NGẮN 2-4 TỪ",
      "headline1": "TIÊU ĐỀ DÒNG 1 (TỐI ĐA 5 TỪ)",
      "headline2": "TIÊU ĐỀ DÒNG 2 (TỐI ĐA 5 TỪ)",
      "hero_stat": "CON SỐ HOẶC ĐIỂM NHẤN CHÍNH",
      "callout": "Câu chốt ngắn 1 dòng (tối đa 10 từ)",
      "source": "Nguồn số liệu ngắn gọn (để trống nếu không cần)",
      "prop": "prop_id",
      "prop2": "prop_id_2",
      "items": [
        {{"label": "Nhãn 1", "value": "Số 1", "sub": "Mô tả ngắn", "weight": 0.85}},
        {{"label": "Nhãn 2", "value": "Số 2", "sub": "Mô tả ngắn", "weight": 0.60}},
        {{"label": "Nhãn 3", "value": "Số 3", "sub": "Mô tả ngắn", "weight": 0.40}}
      ],
      "narration": "Lời đọc tiếng Việt tự nhiên cho cảnh này (28-42 từ)."
    }}
  ]
}}"""

    parsed = _call_gemini_json(prompt, temperature=0.45, timeout=65)
    if not isinstance(parsed.get("scenes"), list) or len(parsed["scenes"]) < 3:
        raise RuntimeError("Gemini trả về kịch bản không đủ số cảnh.")
    parsed["brand_name"] = brand_name.strip()
    parsed["episode_code"] = ""
    parsed["location_preset"] = location_preset
    parsed["topic"] = topic
    parsed["reference_url"] = reference_url.strip() or (style_profile.get("source_url", "") if style_profile else "")
    parsed["reference_style"] = ref_info
    if style_profile:
        parsed["style_profile_id"] = style_profile.get("id", "")
        parsed["style_profile_name"] = style_profile.get("name", "")
    parsed["voice_key"] = voice_key if voice_key in ("north_male", "north_female") else "north_male"
    parsed["theme_id"] = theme_id if theme_id in THEME_CATALOG else "amber_night"
    parsed["frame_style"] = frame_style if frame_style in ("tiktok_frame", "minimal_clean") else "tiktok_frame"
    return parsed
