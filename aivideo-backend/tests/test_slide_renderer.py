from app.services.slide_renderer_service import FintechSlideRenderer


def test_all_eight_visual_templates_generate_valid_html():
    renderer = FintechSlideRenderer()
    templates = [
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
        "brand_outro",
    ]
    for idx, tpl in enumerate(templates, start=1):
        html_doc = renderer.build_slide_html(
            scene_order=idx,
            spec={
                "chapter_tag": "DÒNG TIỀN",
                "eyebrow": "DƯỚI SỰ TĨNH LẶNG",
                "headline_line1": "ĐÁNG SỢ HƠN",
                "headline_line2": "MỘT CÚ SẬP?",
                "accent_tone": "gold",
                "visual_template": tpl,
                "center_badge": "VN-INDEX",
                "chart_items": [
                    {"label": "TIỀN MẶT", "value_display": "12.000 tỷ", "numeric_weight": 35, "tone": "gold"},
                    {"label": "MARGIN", "value_display": "KỶ LỤC", "numeric_weight": 85, "tone": "coral"},
                    {"label": "ĐỘ RỘNG", "value_display": "32%", "numeric_weight": 32, "tone": "mint"},
                ],
                "chart_points": [1240, 1255, 1248, 1262, 1270, 1265, 1268],
                "bottom_metric": "12.000 tỷ",
                "bottom_unit": "khớp lệnh bình quân mỗi phiên trên HOSE",
                "bottom_badge": "THẤP NHẤT 21 THÁNG",
            },
            brand_name="TKH CAPITAL",
        )
        assert "TKH CAPITAL" in html_doc
        assert 'id="layer-bg"' in html_doc
        assert 'id="layer-title"' in html_doc
        assert 'id="layer-visual"' in html_doc
        assert 'id="layer-metric"' in html_doc
