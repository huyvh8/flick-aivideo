from app.services.llm_service import (
    ChartDataItem,
    FintechSlideSpec,
    LLMService,
    SceneGenerationOutput,
    ScriptGenerationOutput,
)


def test_normalize_fintech_script_enforces_uppercase_and_brand_outro():
    svc = LLMService()
    raw = ScriptGenerationOutput(
        title="Thị trường đứng yên hay bẫy thanh khoản?",
        description="Phân tích dòng tiền và định giá VN-Index.",
        hashtags=["#vnindex", "#chungkhoan"],
        scenes=[
            SceneGenerationOutput(
                scene_id=1,
                text="Bề mặt chỉ số dường như đứng yên nhưng dòng tiền bên dưới đang âm thầm rút ra khỏi các nhóm ngành.",
                visual_prompt="fintech slide 1",
                slide_data=FintechSlideSpec(
                    chapter_tag="dòng tiền",
                    eyebrow="— dưới sự tĩnh lặng",
                    headline_line1="đáng sợ hơn",
                    headline_line2="một cú sập?",
                    accent_tone="invalid_tone",
                    visual_template="unknown_template",
                    bottom_metric="12.000 tỷ",
                    bottom_unit="khớp lệnh mỗi phiên",
                ),
            ),
            SceneGenerationOutput(
                scene_id=2,
                text="Hãy theo dõi TKH Capital để cùng bóc tách sâu hơn cấu trúc thị trường mỗi tuần.",
                visual_prompt="outro",
                slide_data=FintechSlideSpec(
                    chapter_tag="TKH",
                    eyebrow="đồng hành",
                    headline_line1="cùng tkh",
                    headline_line2="nhìn sâu hơn",
                    accent_tone="gold",
                    visual_template="bar_comparison",
                    bottom_metric="FOLLOW",
                    bottom_unit="TKH CAPITAL",
                ),
            ),
        ],
    )

    normalized = svc.normalize_script_output(raw, brand_name="TKH CAPITAL", recent_prices=[1220, 1245, 1260, 1250, 1275, 1268])
    s1 = normalized.scenes[0].slide_data
    assert s1 is not None
    assert s1.chapter_tag == "DÒNG TIỀN"
    assert s1.eyebrow == "DƯỚI SỰ TĨNH LẶNG"
    assert s1.headline_line1 == "ĐÁNG SỢ HƠN"
    assert s1.headline_line2 == "MỘT CÚ SẬP?"
    assert s1.accent_tone == "gold"
    assert s1.visual_template == "ai_3d_metaphor"
    assert s1.layout_variant == "hero_poster"
    assert len(s1.chart_items) >= 2

    s_last = normalized.scenes[-1].slide_data
    assert s_last is not None
    assert s_last.visual_template == "brand_outro"
    assert "#tkhcapital" in [h.lower() for h in normalized.hashtags]


def test_fallback_generator_supports_quick_and_deep_modes():
    svc = LLMService()
    quick_res = svc._generate_fallback("FPT", "9:16", depth_mode="quick", brand_name="TKH CAPITAL")
    deep_res = svc._generate_fallback("VN-Index", "9:16", depth_mode="deep", brand_name="TKH CAPITAL")
    assert len(quick_res.scenes) >= 10
    assert len(deep_res.scenes) >= 18
    assert deep_res.scenes[-1].slide_data.visual_template == "brand_outro"
