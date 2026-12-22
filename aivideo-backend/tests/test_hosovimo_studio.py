import os
from pathlib import Path
from PIL import Image

from app.services.hosovimo_engine import (
    LOCATION_PRESETS,
    PROP_CATALOG,
    TEMPLATE_CATALOG,
    _load_fonts,
    _make_sfx,
    build_midnight_radar_canvas,
    build_subtitle_chunks,
    load_sticker_prop,
    render_cover_thumbnail,
    render_single_scene_frame,
)


def test_hosovimo_all_9_templates_and_cover_render(tmp_path):
    fonts = _load_fonts()
    base = build_midnight_radar_canvas()
    sat = Image.new("RGB", (1140, 2028), (20, 32, 46))
    broll = [Image.new("RGB", (1080, 1920), (14, 24, 38))]
    props = {p["id"]: load_sticker_prop(p["id"], 420) for p in PROP_CATALOG}
    loc = LOCATION_PRESETS["hanoi_center"]

    for idx, tpl in enumerate(TEMPLATE_CATALOG):
        sc = {
            "id": idx + 1,
            "template": tpl["id"],
            "kicker": "HỒ SƠ TEST",
            "headline1": "TIÊU ĐỀ DÒNG MỘT",
            "headline2": "TIÊU ĐỀ DÒNG HAI",
            "hero_stat": "48 NĂM",
            "callout": "Nhận định ngắn gọn về dòng tiền thực 2027",
            "source": "GSO • 2026",
            "prop": PROP_CATALOG[idx % len(PROP_CATALOG)]["id"],
            "prop2": "vault",
            "items": [
                {"label": "Mục 1", "value": "128 TR", "sub": "Sơ cấp", "weight": 0.9},
                {"label": "Mục 2", "value": "83 TR", "sub": "Thứ cấp", "weight": 0.6},
                {"label": "Mục 3", "value": "-26%", "sub": "Ven đô", "weight": 0.4},
            ],
            "narration": "Đây là lời đọc kiểm thử cho khung hình chuẩn 1080x1920.",
        }
        fr = render_single_scene_frame(sc, 3.2, base, sat, broll, props, fonts, loc)
        assert fr.size == (1080, 1920)

    ep = {
        "id": "demo01",
        "brand_name": "HỒ SƠ VĨ MÔ",
        "episode_code": "TẬP 04",
        "title": "Demo",
        "cover": {
            "line1": "VÀNG TỪ ĐỈNH 191 TR",
            "line2": "NHÀ 6-7 TỶ • LƯƠNG 11,2 TR",
            "red_bar": "48 NĂM NHỊN ĂN - 2027 CHỌN GÌ?",
            "bottom_ticker": "VÀNG -29% • NHÀ -26% • LÃI 9,1%",
            "props": ["condo", "gold", "compass"],
        },
    }
    out_thumb = tmp_path / "thumb.jpg"
    render_cover_thumbnail(ep, out_thumb)
    assert out_thumb.exists() and out_thumb.stat().st_size > 10_000
    assert Image.open(out_thumb).size == (1080, 1920)


def test_hosovimo_subtitle_chunks_and_sfx():
    words = [
        {"text": "Giá", "start": 0.0, "end": 0.2},
        {"text": "nhà", "start": 0.2, "end": 0.4},
        {"text": "đã", "start": 0.4, "end": 0.6},
        {"text": "giảm,", "start": 0.6, "end": 0.9},
        {"text": "nhưng", "start": 1.0, "end": 1.2},
        {"text": "vẫn", "start": 1.2, "end": 1.4},
        {"text": "rất", "start": 1.4, "end": 1.6},
        {"text": "đắt.", "start": 1.6, "end": 1.9},
    ]
    chunks = build_subtitle_chunks(words, max_words=6)
    assert len(chunks) == 2
    assert chunks[0]["end"] <= chunks[1]["start"]
    for kind in ("radar_ping", "boom", "whip", "pop"):
        sfx = _make_sfx(kind)
        assert sfx.ndim == 2 and sfx.shape[1] == 2 and len(sfx) > 1000
