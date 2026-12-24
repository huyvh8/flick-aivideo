from unittest.mock import patch
from PIL import Image

from app.services.hosovimo_engine import (
    ASSETS_DIR,
    FRAME_STYLE_CATALOG,
    LOCATION_PRESETS,
    PROP_CATALOG,
    TEMPLATE_CATALOG,
    THEME_CATALOG,
    _draw_broadcast_chrome,
    _load_fonts,
    _make_sfx,
    analyze_reference_url,
    build_midnight_radar_canvas,
    build_subtitle_chunks,
    get_voice_catalog,
    load_sticker_prop,
    render_cover_thumbnail,
    render_single_scene_frame,
)


def test_hosovimo_all_9_templates_and_cover_render(tmp_path):
    fonts = _load_fonts()
    base = build_midnight_radar_canvas(THEME_CATALOG["amber_night"])
    sat = Image.new("RGB", (1140, 2028), (20, 32, 46))
    broll = [Image.new("RGB", (1080, 1920), (14, 24, 38))]
    props = {p["id"]: load_sticker_prop(p["id"], 420) for p in PROP_CATALOG}
    loc = LOCATION_PRESETS["hanoi_center"]

    for idx, tpl in enumerate(TEMPLATE_CATALOG):
        sc = {
            "id": idx + 1,
            "template": tpl["id"],
            "kicker": "PHÂN TÍCH TEST",
            "headline1": "TIÊU ĐỀ DÒNG MỘT",
            "headline2": "TIÊU ĐỀ DÒNG HAI",
            "hero_stat": "48 NĂM",
            "callout": "Nhận định ngắn gọn về dòng tiền thực",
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
        # Verify both frame styles work cleanly with blank brand_name (no hardcoded channel!)
        _draw_broadcast_chrome(fr, "", sc["kicker"], sc["source"], idx + 1, 9, 5.0, 60.0, fonts, theme=THEME_CATALOG["cyan_radar"], frame_style="tiktok_frame")
        _draw_broadcast_chrome(fr, "", sc["kicker"], "", idx + 1, 9, 5.0, 60.0, fonts, theme=THEME_CATALOG["crimson_pulse"], frame_style="minimal_clean")

    # Verify streaming Path-based B-roll (zero-RAM) & single-frame cache
    broll_jpg = tmp_path / "broll_0001.jpg"
    Image.new("RGB", (1080, 1920), (14, 24, 38)).save(broll_jpg)
    broll_cache = {"idx": -1, "img": None}
    fr_path = render_single_scene_frame(
        {"id": 1, "template": "satellite_broll", "kicker": "TEST", "headline1": "H1", "headline2": "H2", "hero_stat": "99%", "items": []},
        3.5, base, sat, [broll_jpg], props, fonts, loc, broll_cache=broll_cache, broll_fps=12,
    )
    assert fr_path.size == (1080, 1920) and broll_cache["idx"] == 0 and broll_cache["img"] is not None

    # Verify cover thumbnail across all 3 themes & blank brand_name
    for tid in THEME_CATALOG:
        ep = {
            "id": f"demo_{tid}",
            "brand_name": "",
            "episode_code": "",
            "theme_id": tid,
            "frame_style": "tiktok_frame" if tid != "crimson_pulse" else "minimal_clean",
            "title": "Demo Universal",
            "cover": {
                "line1": "GIÁ NHÀ 6-7 TỶ",
                "line2": "LƯƠNG 11,2 TRIỆU THÁNG",
                "red_bar": "NÊN VAY MUA HAY THUÊ NHÀ?",
                "bottom_ticker": "DỮ LIỆU RÕ RÀNG · GÓC NHÌN ĐA CHIỀU",
                "props": ["condo", "gold", "compass"],
            },
        }
        out_thumb = tmp_path / f"thumb_{tid}.jpg"
        render_cover_thumbnail(ep, out_thumb)
        assert out_thumb.exists() and out_thumb.stat().st_size > 10_000
        assert Image.open(out_thumb).size == (1080, 1920)


def test_voices_themes_and_reference_url_parser():
    voices = get_voice_catalog()
    assert "north_male" in voices and "north_female" in voices
    for k in ("north_male", "north_female"):
        assert voices[k]["voice_id"].startswith("voice_")
        preview = ASSETS_DIR / "audio" / voices[k]["preview_file"]
        assert preview.exists() and preview.stat().st_size > 10_000

    assert len(FRAME_STYLE_CATALOG) == 2

    # Reference link analyzer must gracefully parse TikTok handle even when offline
    with patch("app.services.hosovimo_engine.urllib.request.urlopen", side_effect=OSError("offline")), \
         patch("app.services.hosovimo_engine.settings.GEMINI_API_KEY", ""):
        res = analyze_reference_url("https://www.tiktok.com/@tinhbao.thitruong/video/7696851934577315088")
        assert res["platform"] == "tiktok"
        assert res["author"] == "@tinhbao.thitruong"
        assert res["style_dna"]["summary"]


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


def test_1shot_pcm_wav_wrapper_and_pause_alignment(tmp_path):
    import numpy as np
    import wave
    from app.services.hosovimo_engine import SR, _align_episode_words_and_scenes, _mix_master_audio, _save_pcm_or_wav

    # Verify raw headerless L16 PCM (Gemini 3.1/2.5 TTS) wraps cleanly into a valid RIFF WAV
    raw_pcm = (np.zeros(SR, dtype=np.int16)).tobytes()
    out_wav = tmp_path / "wrapped.wav"
    _save_pcm_or_wav(raw_pcm, "audio/l16; rate=24000; channels=1", out_wav)
    with wave.open(str(out_wav), "rb") as wf:
        assert wf.getframerate() == 24000 and wf.getnchannels() == 1 and wf.getnframes() == SR

    # Verify pause-snapping scene alignment + pure-NumPy broadcast audio master
    vo = np.sin(2 * np.pi * 220 * np.arange(SR * 12, dtype=np.float32) / SR) * 0.15
    vo[SR * 4 : int(SR * 4.3)] = 0.0  # artificial pause between scene 1 and 2
    vo[SR * 8 : int(SR * 8.3)] = 0.0  # artificial pause between scene 2 and 3
    scenes = [
        {"narration": "Cảnh một nói về cú sốc thị trường công nghệ hiện nay."},
        {"narration": "Cảnh hai phân tích sâu chuỗi cung ứng bán dẫn toàn cầu."},
        {"narration": "Cảnh ba rút ra bài học quan trọng cho người trẻ Việt Nam."},
    ]
    words, wins = _align_episode_words_and_scenes(scenes, vo, 12.0)
    assert len(wins) == 3 and len(words) >= 20
    assert wins[0][0] == 0.0 and wins[-1][1] == 12.0

    master = tmp_path / "master.wav"
    _mix_master_audio(vo, [(0.05, "radar_ping", 0.5)], 12.5, master, tmp_path)
    assert master.exists() and master.stat().st_size > 100_000


def test_saved_style_profiles_refine_and_prompt_sync(tmp_path):
    from app.services.hosovimo_engine import generate_hosovimo_script, refine_style_profile

    base_style = {
        "id": "st_demo1234",
        "name": "Tình Báo Thị Trường",
        "is_default": True,
        "source_url": "https://www.tiktok.com/@tinhbao.thitruong",
        "platform": "tiktok",
        "author": "@tinhbao.thitruong",
        "summary": "Phong cách tình báo kinh tế sắc bén.",
        "hook_style": "Mở bằng số liệu gây sốc 2s đầu",
        "pacing": "Nhanh 9 nhịp",
        "tone": "Quyền uy, rõ ràng",
        "custom_instructions": "",
        "voice_key": "north_male",
        "theme_id": "cyan_radar",
        "frame_style": "tiktok_frame",
        "brand_name": "HỒ SƠ KINH TẾ",
        "location_preset": "hanoi_center",
        "suggested_broll_query": "financial charts digital radar",
    }

    # 1. Offline refine_style_profile must still absorb user feedback into custom_instructions
    with patch("app.services.hosovimo_engine.settings.GEMINI_API_KEY", ""):
        refined_off = refine_style_profile(base_style, "Luôn chèn ít nhất 3 con số có đơn vị rõ ràng")
        assert "3 con số" in refined_off["custom_instructions"]

    # 2. Online refine_style_profile updates structured DNA from Gemini JSON
    fake_ai_refine = {
        "summary": "Phong cách phân tích vĩ mô sắc bén, giàu số liệu thực tế.",
        "hook_style": "Câu hỏi gắt + con số nghịch lý ngay 2 giây đầu",
        "pacing": "Câu ngắn dưới 15 từ, cắt cảnh dồn dập",
        "tone": "Bí ẩn, khách quan, sắc bén",
        "custom_instructions": "- Chèn ít nhất 3 con số thực tế\n- Kết bằng 2 phe tranh luận",
        "voice_key": "north_male",
        "theme_id": "amber_night",
        "frame_style": "tiktok_frame",
        "suggested_broll_query": "stock market radar neon",
    }
    with patch("app.services.hosovimo_engine.settings.GEMINI_API_KEY", "test-key"), \
         patch("app.services.hosovimo_engine._call_gemini_json", return_value=fake_ai_refine):
        refined_on = refine_style_profile(base_style, "Làm giọng bí ẩn hơn, chuyển tông vàng đêm")
        assert refined_on["theme_id"] == "amber_night"
        assert "2 phe tranh luận" in refined_on["custom_instructions"]

    # 3. generate_hosovimo_script injects pinned style DNA + custom_instructions into prompt & attaches profile metadata
    captured = {}

    def fake_gemini(prompt, **kw):
        captured["prompt"] = prompt
        return {
            "title": "Test đồng bộ style",
            "broll_query": "gold bullion finance modern",
            "palette": {"bg_dark": "#0A1220", "accent": "#FFD166", "accent2": "#38BDF8"},
            "tiktok_caption": "Caption #test",
            "pinned_comment": "Phe 1 hay Phe 2?",
            "cover": {"line1": "A", "line2": "B", "red_bar": "C?", "bottom_ticker": "D", "props": ["gpu"]},
            "scenes": [
                {"id": 1, "template": "satellite_broll", "narration": "Cảnh 1"},
                {"id": 2, "template": "dossier_card", "narration": "Cảnh 2"},
                {"id": 3, "template": "crossroads_cta", "narration": "Cảnh 3"},
            ],
        }

    with patch("app.services.hosovimo_engine._call_gemini_json", side_effect=fake_gemini):
        ep = generate_hosovimo_script(
            topic="Phân tích giá vàng và dòng tiền 2026",
            brand_name=refined_on["brand_name"],
            voice_key=refined_on["voice_key"],
            theme_id=refined_on["theme_id"],
            frame_style=refined_on["frame_style"],
            style_profile=refined_on,
        )
    assert "2 phe tranh luận" in captured["prompt"]
    assert "Tình Báo Thị Trường" in captured["prompt"]
    assert ep["style_profile_id"] == "st_demo1234"
    assert ep["style_profile_name"] == "Tình Báo Thị Trường"
    assert ep["episode_code"] == ""
    assert ep["broll_query"] == "gold bullion finance modern"

    # 4. Verify dynamic AI palette contrast guard
    from app.services.hosovimo_engine import _get_theme
    th = _get_theme(ep)
    assert th["accent"] == (255, 209, 102) and th["bg_dark"] == (10, 18, 32)
    # Unsafe bright bg must be rejected by contrast guard
    th_safe = _get_theme({"palette": {"bg_dark": "#FFFFFF", "accent": "#111111"}})
    assert th_safe["bg_dark"] == (11, 16, 24) and th_safe["accent"] == (245, 166, 35)


def test_viral_idea_deduplicator_and_anti_garbage_filter():
    from app.services.hosovimo_engine import _is_high_quality_idea, generate_style_ideas, is_duplicate_idea

    # 1. Deduplicator must catch exact, rephrased, synonym-pillar, and accent-stripped duplicates
    existing = [
        "Cuộc Đua Chip AI Mỹ Trung Và Cơ Hội Cho Việt Nam",
        "Nghịch lý giá nhà chung cư 70 triệu/m2 trong khi lương Gen Z 12 triệu",
        "Nghịch lý AI và thu nhập Gen Z",
    ]
    assert is_duplicate_idea("Mỹ Trung đua chip AI và cơ hội bán dẫn Việt Nam", "", existing) is True
    assert is_duplicate_idea("Bẫy Thu Nhập 30 Triệu Đồng Và Sự Sụp Đổ Của Giấc Mơ Mua Nhà Nội Đô", "", existing) is True
    assert is_duplicate_idea("Nghịch Lý Tự Động Hóa: Bằng Đại Học Đang Mất Giá Trị Trước Trí Tuệ Nhân Tạo", "thị trường lao động", existing) is True
    assert is_duplicate_idea("Tại sao Nhật Bản giảm phát 30 năm nhưng người dân vẫn sống thọ top 1 thế giới?", "Kinh tế vĩ mô và nhân khẩu học", existing) is False

    # 2. Anti-garbage quality gate must reject motivational fluff / dataless ideas
    fluff = {
        "title": "5 thói quen dậy sớm để thành công nhanh",
        "viral_hook": "Hãy dậy lúc 5 giờ sáng mỗi ngày để thay đổi cuộc đời bạn!",
        "key_data": ["Dậy sớm rất tốt", "Nhiều người giàu dậy sớm"],
        "prompt": "Hãy dậy sớm mỗi ngày để làm việc hiệu quả hơn, quản lý thời gian tốt hơn và thay đổi tư duy thành công trong cuộc sống hiện đại ngày nay.",
    }
    assert _is_high_quality_idea(fluff) is False

    research_backed = {
        "title": "Hiệu ứng Lipstick & bẫy chi tiêu 45% thu nhập của tầng lớp trung lưu mới",
        "domain": "Kinh tế hành vi · Tài chính cá nhân · Xã hội học",
        "viral_hook": "Kinh tế càng thắt chặt, doanh số cà phê đặc sản và đồ xa xỉ cỡ nhỏ lại tăng vọt 28%.",
        "viral_score": 94,
        "viral_reason": "Chạm trúng thói quen tiêu dùng hàng ngày + có khái niệm kinh tế học thú vị.",
        "key_data": [
            "45% thu nhập người trẻ đô thị đi vào các khoản thưởng nhỏ dưới 200 nghìn đồng",
            "Doanh số nhóm sản phẩm xa xỉ cỡ nhỏ tăng 28% giai đoạn thắt chặt chi tiêu",
            "Lạm phát lối sống bào mòn 35% năng lực tích lũy tài sản sau 5 năm",
        ],
        "sources": ["Báo cáo hành vi tiêu dùng Đông Nam Á", "Kinh tế học hành vi"],
        "prompt": "Phân tích hiệu ứng Lipstick trong kinh tế học hành vi: khi thu nhập tăng chậm, 45% người trẻ đô thị lại tăng chi 28% cho những khoản thưởng nhỏ dưới 200 nghìn mỗi ngày khiến năng lực tích lũy giảm 35% sau 5 năm. Rút ra 3 nguyên tắc kiểm soát dòng tiền và chốt câu hỏi 2 phe: nên sống tận hưởng hiện tại hay thắt chặt đầu tư sớm?",
    }
    assert _is_high_quality_idea(research_backed) is True

    # 3. generate_style_ideas drops duplicates + fluff and keeps clean researched ideas
    dup_cand = dict(research_backed, title="Cuộc đua chip AI Mỹ Trung và cơ hội bán dẫn Việt Nam")
    with patch("app.services.hosovimo_engine._call_gemini_json", return_value={"ideas": [dup_cand, fluff, research_backed]}):
        ideas, grounded = generate_style_ideas(
            {"id": "st_1", "name": "Tình Báo Thị Trường", "summary": "Sắc bén đa ngành"},
            existing_texts=existing,
            count=3,
        )
    assert grounded is True
    assert len(ideas) == 1
    assert ideas[0]["title"] == research_backed["title"]
    assert ideas[0]["status"] == "fresh"


def test_episode_update_preview_thumb_and_render_endpoints(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.v1.endpoints import hosovimo as ep_api

    app = FastAPI()
    app.include_router(ep_api.router, prefix="/api/v1/hosovimo")
    client = TestClient(app)

    fake_script = {
        "title": "Kịch bản test API",
        "brand_name": "",
        "episode_code": "",
        "location_preset": "hanoi_center",
        "topic": "Phân tích dòng tiền và lạm phát 2026 chi tiết",
        "broll_query": "finance city",
        "tiktok_caption": "Cap #test",
        "pinned_comment": "Phe 1 hay 2?",
        "voice_key": "north_male",
        "theme_id": "amber_night",
        "frame_style": "tiktok_frame",
        "cover": {"line1": "TEST", "line2": "OK", "red_bar": "HỎI?", "bottom_ticker": "A · B", "props": ["gpu"]},
        "scenes": [
            {"id": 1, "template": "satellite_broll", "narration": "Cảnh 1 test"},
            {"id": 2, "template": "dossier_card", "narration": "Cảnh 2 test"},
            {"id": 3, "template": "crossroads_cta", "narration": "Cảnh 3 test"},
        ],
    }

    with patch.object(ep_api, "STORAGE_ROOT", tmp_path), \
         patch.object(ep_api, "EPISODES_DIR", tmp_path / "eps"), \
         patch.object(ep_api, "STYLES_FILE", tmp_path / "styles.json"), \
         patch.object(ep_api, "generate_hosovimo_script", return_value=dict(fake_script)), \
         patch.object(ep_api.celery_app, "send_task") as mock_send:
        # 1. Meta & styles CRUD
        assert client.get("/api/v1/hosovimo/meta").status_code == 200
        st_res = client.post("/api/v1/hosovimo/styles", json={"name": "Kênh Test", "default_fps": 60})
        assert st_res.status_code == 200
        st_id = st_res.json()["id"]
        assert client.put(f"/api/v1/hosovimo/styles/{st_id}", json={"name": "Kênh Test 2", "default_fps": 120}).status_code == 200
        assert len(client.get("/api/v1/hosovimo/styles").json()["styles"]) == 1

        # 2. Generate script -> GET -> PUT -> preview-thumb -> render -> DELETE
        gen_res = client.post(
            "/api/v1/hosovimo/generate-script",
            json={"topic": "Phân tích dòng tiền và lạm phát 2026 chi tiết", "style_profile_id": st_id},
        )
        assert gen_res.status_code == 200
        ep_id = gen_res.json()["id"]

        assert client.get(f"/api/v1/hosovimo/episodes/{ep_id}").status_code == 200
        upd_res = client.put(f"/api/v1/hosovimo/episodes/{ep_id}", json={"title": "Bản nháp mới", "fps": 120})
        assert upd_res.status_code == 200 and upd_res.json()["title"] == "Bản nháp mới"

        th_res = client.post(f"/api/v1/hosovimo/episodes/{ep_id}/preview-thumb")
        assert th_res.status_code == 200 and th_res.json().get("thumb_url")

        rnd_res = client.post(f"/api/v1/hosovimo/episodes/{ep_id}/render", json={"fps": 60, "force": False})
        assert rnd_res.status_code == 200 and rnd_res.json()["status"] == "RENDERING" and rnd_res.json()["fps"] == 60
        mock_send.assert_called_once()

        # 3. Guard: <3 scenes must fail fast with 400
        client.put(f"/api/v1/hosovimo/episodes/{ep_id}", json={"scenes": [{"id": 1, "narration": "only 1"}]})
        bad_rnd = client.post(f"/api/v1/hosovimo/episodes/{ep_id}/render", json={"fps": 60, "force": True})
        assert bad_rnd.status_code == 400

        # 4. Cleanup DELETE endpoints
        assert client.delete(f"/api/v1/hosovimo/episodes/{ep_id}").status_code == 200
        assert client.delete(f"/api/v1/hosovimo/styles/{st_id}").status_code == 200


def test_adaptive_edit_styles_beat_sync_and_no_subtitles():
    import inspect
    from PIL import Image
    from app.services import hosovimo_engine as eng

    # 1. Verify zero burned-in subtitles in render_hosovimo_episode
    render_src = inspect.getsource(eng.render_hosovimo_episode)
    assert "_draw_safe_subtitle" not in render_src

    # 2. Verify all 5 edit styles produce distinct canvases (editorial_magazine is light!)
    c_mag = eng.build_edit_style_canvas("editorial_magazine")
    c_cin = eng.build_edit_style_canvas("cinematic_broll")
    c_kin = eng.build_edit_style_canvas("kinetic_bold")
    c_min = eng.build_edit_style_canvas("clean_minimal")
    c_dos = eng.build_edit_style_canvas("intel_dossier")
    assert c_mag.getpixel((540, 960))[0] > 220  # Warm light editorial paper
    assert c_cin.getpixel((540, 960))[0] < 40   # Deep cinema dark
    assert c_min.size == (eng.W, eng.H) and c_kin.size == (eng.W, eng.H) and c_dos.size == (eng.W, eng.H)

    # 3. Verify spoken-word beat sync aligns item reveals to narration timestamps
    sc = {
        "template": "split_visual",
        "headline1": "BẪY AN SINH",
        "headline2": "KHÔNG LƯƠNG HƯU",
        "hero_stat": "1,2 TRIỆU",
        "callout": "Cần bảo hiểm xã hội",
        "items": [
            {"label": "THU NHẬP NGÀY", "value": "1,2 TRIỆU", "sub": "Chạy 12 tiếng", "cue": "1,2 triệu"},
            {"label": "KHẤU HAO XE", "value": "35%", "sub": "Xăng và sửa xe", "cue": "khấu hao"},
            {"label": "LƯƠNG HƯU", "value": "0 ĐỒNG", "sub": "Không đóng BHXH", "cue": "lương hưu"},
        ],
    }
    words = [
        {"text": "Mỗi", "start": 10.0, "end": 10.3},
        {"text": "ngày", "start": 10.3, "end": 10.6},
        {"text": "kiếm", "start": 10.6, "end": 11.0},
        {"text": "1,2", "start": 13.6, "end": 14.0},
        {"text": "triệu", "start": 14.0, "end": 14.4},
        {"text": "nhưng", "start": 15.0, "end": 15.3},
        {"text": "khấu", "start": 16.0, "end": 16.4},
        {"text": "hao", "start": 16.4, "end": 16.8},
        {"text": "và", "start": 17.0, "end": 17.2},
        {"text": "lương", "start": 18.2, "end": 18.6},
        {"text": "hưu", "start": 18.6, "end": 19.0},
    ]
    beats = eng._compute_scene_beat_times(sc, 10.0, words, 10.0)
    assert 3.2 <= beats["items"][0] <= 3.7  # Synced to "1,2 triệu" at lt=3.6s!
    assert 5.6 <= beats["items"][1] <= 6.2  # Synced to "khấu hao" at lt=6.0s!
    assert 7.8 <= beats["items"][2] <= 8.5  # Synced to "lương hưu" at lt=8.2s!

    # 4. Smoke-render all 5 new visual-first templates + all 6 transitions with real photo
    fonts = eng._load_fonts()
    props = {"compass": eng.load_sticker_prop("compass", 300), "vault": eng.load_sticker_prop("vault", 300), "signpost": eng.load_sticker_prop("signpost", 300)}
    fake_photo = Image.new("RGB", (900, 1200), (45, 90, 140))
    sc_media = {"kind": "photo", "photo": fake_photo, "frames": []}
    prev_fr = None
    for idx, (tpl, es) in enumerate([
        ("cinematic_hero", "cinematic_broll"),
        ("split_visual", "editorial_magazine"),
        ("stat_spotlight", "kinetic_bold"),
        ("timeline_steps", "clean_minimal"),
        ("quote_punch", "intel_dossier"),
    ]):
        sc_t = dict(sc, template=tpl)
        base = eng.build_edit_style_canvas(es)
        fr = eng.render_single_scene_frame(
            sc_t, 5.0, base, None, [], props, fonts, eng.LOCATION_PRESETS["hanoi_center"],
            edit_style=es, scene_media=sc_media, scene_dur=10.0, beats=beats, scene_idx=idx,
        )
        assert fr.size == (eng.W, eng.H)
        if prev_fr is not None:
            for tr in ("fade", "slide_up", "slide_left", "zoom_in", "whip", "cut"):
                out = eng._apply_scene_transition(prev_fr, fr, tr, 0.5)
                assert out.size == (eng.W, eng.H)
        prev_fr = fr
