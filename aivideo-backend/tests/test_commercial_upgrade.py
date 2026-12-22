import asyncio
import os
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone

import pytest

from app.services.affiliate_service import affiliate_service
from app.services.image_provider_router import ICT_TZ, ImageProviderRouter, QuotaExceededError
from app.services.llm_service import SceneGenerationOutput, ScriptGenerationOutput, llm_service
from app.services.telegram_approval_service import TelegramApprovalService
from app.workers.ffmpeg_engine.audio_mixer import AudioMixer
from app.workers.ffmpeg_engine.subtitle_builder import SubtitleBuilder


def test_image_router_next_0700_ict_cooldown_math():
    # 02:00 ICT -> resets same day 07:00 ICT
    t_before = datetime(2026, 12, 6, 2, 0, tzinfo=ICT_TZ)
    reset_before = datetime.fromtimestamp(ImageProviderRouter.next_0700_ict_timestamp(t_before), tz=ICT_TZ)
    assert (reset_before.year, reset_before.month, reset_before.day, reset_before.hour) == (2026, 12, 6, 7)

    # 14:30 ICT -> resets next day 07:00 ICT
    t_after = datetime(2026, 12, 6, 14, 30, tzinfo=ICT_TZ)
    reset_after = datetime.fromtimestamp(ImageProviderRouter.next_0700_ict_timestamp(t_after), tz=ICT_TZ)
    assert (reset_after.year, reset_after.month, reset_after.day, reset_after.hour) == (2026, 12, 7, 7)


def test_image_router_429_cooldown_persistence_and_fallback():
    with tempfile.TemporaryDirectory() as td:
        state_path = os.path.join(td, "router_state.json")
        router = ImageProviderRouter(
            priority_chain=["cloudflare_workers_ai", "siliconflow"],
            state_file=state_path,
        )
        router._is_provider_configured = lambda p: True  # type: ignore[method-assign]

        calls = []

        async def _cf_429(**kwargs):
            calls.append(("cf", kwargs.get("seed")))
            raise QuotaExceededError("HTTP 429: daily free allocation of 10,000 neurons exceeded")

        async def _sf_ok(**kwargs):
            calls.append(("sf", kwargs.get("seed")))
            return {"image_url": "http://localhost:8000/api/v1/assets/images/ok.jpg", "provider": "siliconflow"}

        router._provider_handlers["cloudflare_workers_ai"] = _cf_429
        router._provider_handlers["siliconflow"] = _sf_ok

        # 1st call: Cloudflare raises 429 -> cooled down to 07:00 ICT -> instant failover to SiliconFlow!
        res1 = asyncio.run(router.generate_image("Ghibli tea shop", 1080, 1920, uuid.uuid4(), seed=12345))
        assert res1 is not None and res1["provider"] == "siliconflow"
        assert calls == [("cf", 12345), ("sf", 12345)]
        assert not router.is_provider_available("cloudflare_workers_ai")

        # Reload fresh router instance from persisted state file -> must SKIP Cloudflare immediately!
        router2 = ImageProviderRouter(
            priority_chain=["cloudflare_workers_ai", "siliconflow"],
            state_file=state_path,
        )
        router2._is_provider_configured = lambda p: True  # type: ignore[method-assign]
        router2._provider_handlers["cloudflare_workers_ai"] = _cf_429
        router2._provider_handlers["siliconflow"] = _sf_ok

        calls.clear()
        res2 = asyncio.run(router2.generate_image("Ghibli tea shop scene 2", 1080, 1920, uuid.uuid4(), seed=12345))
        assert res2 is not None and res2["provider"] == "siliconflow"
        assert calls == [("sf", 12345)]  # Cloudflare bypassed cleanly!


def test_image_router_circuit_breaker_opens_after_transient_failures():
    with tempfile.TemporaryDirectory() as td:
        router = ImageProviderRouter(priority_chain=["together"], state_file=os.path.join(td, "cb.json"))
        for i in range(ImageProviderRouter.CIRCUIT_FAILURE_THRESHOLD):
            router.record_transient_failure("together", f"HTTP 502 error #{i}")
        assert not router.is_provider_available("together")


def test_character_bible_locked_across_all_scenes():
    long_bible = (
        "62-year-old Vietnamese father with weathered kind eyes, short graying hair, wearing a faded light-blue "
        "collared cotton shirt with frayed cuffs and worn dark trousers, warm soft dusk rim lighting, carrying "
        "a folded yellowed paper receipt tucked inside his front shirt pocket across every scene"
    )
    assert len(long_bible) > 260  # Previously would have been silently dropped!
    raw = ScriptGenerationOutput(
        title="Chiếc áo sờn vai",
        description="Phim ngắn",
        hashtags=["#phimngan"],
        scenes=[
            SceneGenerationOutput(scene_id=i + 1, text=f"Cảnh {i + 1} kể về chiếc áo cũ.", visual_prompt=f"Scene {i + 1} shot")
            for i in range(8)
        ],
    )
    norm = llm_service.normalize_creative_script_output(
        raw, video_style="ghibli_2d", locked_character_bible=long_bible
    )
    assert norm.character_bible and "62-year-old Vietnamese father" in norm.character_bible
    for sc in norm.scenes:
        assert "Locked Character Bible:" in sc.visual_prompt
        assert "faded light-blue collared cotton shirt" in sc.visual_prompt


def test_safe_zone_kinetic_subtitles_and_hook_golden_quote_highlight():
    words = [
        {"word": "Bố", "start": 0.0, "end": 0.3},
        {"word": "đã", "start": 0.3, "end": 0.5},
        {"word": "quỳ", "start": 0.5, "end": 0.8},
        {"word": "xuống", "start": 0.8, "end": 1.1},
        {"word": "trả", "start": 1.1, "end": 1.4},
        {"word": "nợ", "start": 1.4, "end": 1.8},
    ]
    ass_hook = SubtitleBuilder.build_ass_content(words, width=1080, height=1920, cinema_mode=True, beat_type="hook")
    assert f",{SubtitleBuilder.SAFE_ZONE_MARGIN_L},{SubtitleBuilder.SAFE_ZONE_MARGIN_R},{SubtitleBuilder.SAFE_ZONE_MARGIN_V},1" in ass_hook
    assert SubtitleBuilder.COLOR_ROSE in ass_hook  # Hook keyword highlighted

    ass_gq = SubtitleBuilder.build_ass_content(words, width=1080, height=1920, cinema_mode=True, beat_type="golden_quote")
    assert SubtitleBuilder.COLOR_AMBER_GOLD in ass_gq  # Golden Quote keyword highlighted

    ass_setup = SubtitleBuilder.build_ass_content(words, width=1080, height=1920, cinema_mode=True, beat_type="setup")
    assert "\\b1}" not in ass_setup  # Setup stays calm, steady cinema white


def test_audio_mixer_dynamic_bgm_crossfade_ambient_sfx_and_lufs():
    with tempfile.TemporaryDirectory() as td:
        vo = os.path.join(td, "vo.wav")
        cold = os.path.join(td, "cold.wav")
        warm = os.path.join(td, "warm.wav")
        amb = os.path.join(td, "amb.wav")
        riser = os.path.join(td, "riser.wav")
        out_aac = os.path.join(td, "mixed.aac")

        for path, expr, dur in [
            (vo, "0.25*sin(2*PI*220*t)", 8.0),
            (cold, "0.18*sin(2*PI*110*t)", 6.0),
            (warm, "0.18*sin(2*PI*330*t)", 6.0),
            (amb, "0.08*sin(2*PI*80*t)", 5.0),
            (riser, "0.20*sin(2*PI*440*t)", 1.2),
        ]:
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=44100:d={dur}", "-ac", "2", path],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )

        res = AudioMixer.mix_audio(
            voiceover_path=vo,
            output_path=out_aac,
            bgm_path=cold,
            bgm_warm_path=warm,
            twist_timestamp=4.5,
            ambient_path=amb,
            ambient_duration=4.5,
            sfx_items=[{"file_path": riser, "timestamp": 3.3, "volume": 0.45}],
            total_duration=8.0,
            bgm_volume=0.24,
            target_lufs=-17.0,
        )
        assert os.path.exists(res) and os.path.getsize(res) > 10000


def test_telegram_approval_gate_state_machine_and_anti_duplicate_metadata():
    with tempfile.TemporaryDirectory() as td:
        svc = TelegramApprovalService()
        svc.QUEUE_FILE = os.path.join(td, "approvals.json")
        svc.CONFIG_FILE = os.path.join(td, "tg_cfg.json")

        pid = f"test_{uuid.uuid4().hex[:8]}"
        pack = affiliate_service.generate_monetization_pack(
            project_id=pid,
            title="Chiếc áo sờn vai của bố",
            description="Cú lật kèo tình thân 3 năm",
            hashtags=["#phimngan", "#tinhcha"],
            video_style="real_cinema",
        )
        # Verify 3 platforms have genuinely distinct titles, captions/descriptions, and hashtag sets
        yt_p, tt_p, ig_p = pack["platforms"]["youtube"], pack["platforms"]["tiktok"], pack["platforms"]["instagram"]
        assert len({yt_p["title"], tt_p["title"], ig_p["title"]}) == 3
        assert len({yt_p["description"], tt_p["caption"], ig_p["caption"]}) == 3
        assert yt_p["hashtags"] != tt_p["hashtags"] and tt_p["hashtags"] != ig_p["hashtags"]

        # Submit -> PENDING_APPROVAL -> MUST BLOCK publishing!
        rec = asyncio.run(
            svc.submit_for_approval(
                project_id=pid,
                title="Chiếc áo sờn vai của bố",
                video_style="real_cinema",
                video_path="/tmp/nonexistent_demo.mp4",
                video_url="http://localhost:8000/api/v1/assets/videos/demo.mp4",
                scenes=[
                    {"narrative_text": "Hook 3 giây cực mạnh", "duration_seconds": 6.0, "slide_data": {"beat_type": "hook"}},
                    {"narrative_text": "Twist 180 độ rơi tờ biên nhận", "duration_seconds": 6.0, "slide_data": {"beat_type": "twist"}},
                    {"narrative_text": "Kim Cú thấm thía về cha", "duration_seconds": 6.0, "slide_data": {"beat_type": "golden_quote"}},
                ],
                platforms=["tiktok", "youtube", "instagram"],
                platform_metadata=pack["platforms"],
            )
        )
        assert rec["approval_status"] == "PENDING_APPROVAL"
        assert svc.can_publish(pid) is False
        buttons = rec["telegram_card"]["reply_markup"]["inline_keyboard"]
        assert buttons[0][0]["callback_data"] == f"approve:{pid}"
        assert buttons[1][0]["callback_data"] == f"rerender:{pid}"
        assert buttons[1][1]["callback_data"] == f"reject:{pid}"

        # Simulate Telegram inline button callback -> approve -> PUBLISHED!
        published_called = []

        async def _mock_pub(r):
            published_called.append(r["project_id"])
            return {"results": {"tiktok": {"status": "published"}, "youtube": {"status": "published"}}}

        cb_res = asyncio.run(
            svc.handle_telegram_webhook(
                {"callback_query": {"id": "cb1", "from": {"username": "owner"}, "data": f"approve:{pid}"}},
                publish_callback=_mock_pub,
            )
        )
        assert cb_res["ok"] is True
        assert cb_res["approval"]["approval_status"] == "PUBLISHED"
        assert published_called == [pid]
        assert svc.can_publish(pid) is True

        # Reject flow blocks publishing
        pid2 = f"test_{uuid.uuid4().hex[:8]}"
        asyncio.run(
            svc.submit_for_approval(
                project_id=pid2, title="Video 2", video_style="ghibli_2d",
                video_path="/tmp/x.mp4", video_url="http://localhost:8000/x.mp4", scenes=[],
            )
        )
        rej = asyncio.run(svc.process_action(pid2, "reject"))
        assert rej["approval_status"] == "REJECTED"
        assert svc.can_publish(pid2) is False


def test_extract_search_queries_strips_style_and_character_bible():
    from app.services.image_service import ImageService

    prompt = (
        "Authentic 35mm Kodak Vision3 500T live-action indie short film cinematography, "
        "natural golden-hour and rainy window practical lighting, shallow depth of field. "
        "Locked Character Bible: Male, 28, sharp jawline, messy dark hair, wearing a stiff charcoal slim-fit suit. "
        "Full-bleed 9:16 vertical cinema frame: Close-up of the man's face, eyes welling up with tears, "
        "illuminated by the warm, flickering glow of the phone screen. "
        "warm golden amber light breaking through, strictly NO text, NO words, NO watermarks."
    )
    queries = ImageService._extract_search_queries(prompt)
    joined = " ".join(queries).lower()
    assert queries, "Expected concrete subject queries"
    assert "authentic" not in joined
    assert "kodak" not in joined
    assert "modern technology" not in joined
    assert any(w in joined for w in ("man", "face", "eyes", "tears", "phone"))


def test_pixabay_video_rejects_off_topic_rooster_and_lipstick_hits(monkeypatch):
    import uuid
    import httpx
    from app.services.image_service import ImageService

    fake_hits = [
        {"id": 101, "tags": "rooster, chicken, farm, poultry", "likes": 999, "videos": {"medium": {"url": "http://x/1.mp4", "width": 720, "height": 1280}}},
        {"id": 102, "tags": "lipstick, makeup, bride, wedding", "likes": 888, "videos": {"medium": {"url": "http://x/2.mp4", "width": 720, "height": 1280}}},
        {"id": 103, "tags": "ruins, burnt, house, living", "likes": 777, "videos": {"medium": {"url": "http://x/3.mp4", "width": 720, "height": 1280}}},
    ]

    class _FakeResp:
        status_code = 200
        def json(self):
            return {"hits": fake_hits}

    class _FakeClient:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, *a, **kw): return _FakeResp()

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    svc = ImageService(pixabay_key="dummy")
    res = asyncio.run(svc._call_pixabay_video("old nokia phone close-up", 1080, 1920, uuid.uuid4(), scene_id=2))
    assert res is None, "Off-topic rooster/lipstick/ruins clips must be rejected so AI cinema router handles the scene"


def test_dark_authority_subtitles_right_column_cream_yellow():
    from app.workers.ffmpeg_engine.subtitle_builder import SubtitleBuilder

    words = [
        {"word": "I've", "start": 0.0, "end": 0.3},
        {"word": "used", "start": 0.3, "end": 0.6},
        {"word": "MCP", "start": 0.6, "end": 1.0},
        {"word": "making", "start": 1.0, "end": 1.4},
        {"word": "$30,000", "start": 1.4, "end": 1.9},
    ]
    ass = SubtitleBuilder.build_ass_content(words, width=1080, height=1920, dark_authority=True)
    # Right-column alignment=5, MarginL>=600, pale cream-yellow (&H00A3E6F5&)
    assert SubtitleBuilder.COLOR_AUTHORITY_CREAM in ass
    assert ",5,604,54,0,1" in ass
    # Preserves uppercase acronyms/currencies while keeping casual lowercase
    assert "i've used MCP" in ass
    assert "making $30,000" in ass


def test_dark_authority_top_overlay_hook_card_cta(tmp_path):
    from PIL import Image
    from app.workers.ffmpeg_engine.cinema_compositor import Cinema25DCompositor

    for name, kwargs in [
        ("hook.png", {"beat_type": "hook", "is_first": True, "authority_meta": {"hook_line1": "AI side hustle", "hook_line2_green": "(free guide)"}}),
        ("card.png", {"beat_type": "setup", "authority_meta": {"top_card_badge": "STEP 1", "top_card_title": "Claude + OpenArt", "top_card_sub": "mcp.openart.ai"}}),
        ("cta.png", {"beat_type": "golden_quote", "is_last": True, "authority_meta": {"cta_keyword": "MCP"}}),
    ]:
        out = str(tmp_path / name)
        Cinema25DCompositor.build_dark_authority_top_overlay(out, width=1080, height=1920, **kwargs)
        im = Image.open(out)
        assert im.size == (1080, 1920)
        # Ensure non-transparent pixels exist in top band and bottom band stays pure transparent
        assert im.crop((0, 120, 1080, 540)).getbbox() is not None
        assert im.crop((0, 1250, 1080, 1920)).getbbox() is None


def test_dark_authority_monetization_pack_comment_to_dm(tmp_path, monkeypatch):
    from app.services.affiliate_service import AffiliateService

    monkeypatch.setattr(AffiliateService, "STORE_FILE", str(tmp_path / "aff.json"))
    svc = AffiliateService()
    pack = svc.generate_monetization_pack(
        project_id="proj-dark-1",
        title="Claude + OpenArt MCP",
        description="Auto workflow",
        hashtags=["#ai", "#automation"],
        video_style="dark_authority",
    )
    assert pack["cta_keyword"] == "MCP"
    assert "MCP" in pack["comment_bait"]
    assert len(pack["hooks"]) >= 3
    assert len(pack["reply_templates"]) >= 3


def test_gemini_38_tts_voice_and_style_selection():
    from app.services.tts_service import TTSService

    v_narr, s_hook = TTSService._gemini_voice_and_style("narrator", natural_mode=True, beat_type="hook")
    v_male, s_twist = TTSService._gemini_voice_and_style("male_char", natural_mode=True, beat_type="twist")
    v_fem, s_fin = TTSService._gemini_voice_and_style("female_char", natural_mode=False)
    assert v_narr == "Charon" and "storyteller" in s_hook.lower()
    assert v_male == "Puck" and "realization" in s_twist.lower()
    assert v_fem == "Aoede" and "analyst" in s_fin.lower()


def test_image_router_includes_gemini_image_tier0():
    from app.core.config import settings
    from app.services.image_provider_router import ImageProviderRouter

    assert "gemini_image" in settings.IMAGE_PROVIDER_PRIORITY.split(",")
    router = ImageProviderRouter(priority_chain=["gemini_image", "cloudflare_workers_ai", "pollinations"])
    assert "gemini_image" in router._provider_handlers


def test_book_insight_cover_chalkboard_and_bento_frames(tmp_path):
    from PIL import Image
    from app.workers.ffmpeg_engine.cinema_compositor import Cinema25DCompositor

    for name, meta, active_idx in [
        ("cover.png", {"board_template": "cover", "chapter_label": "Mở đầu", "red_badge": "CHỈ 90 GIÂY", "board_headline": "LƯƠNG 30TR TRẮNG TAY"}, -1),
        ("board.png", {"board_template": "chalkboard", "chapter_label": "Bước 1", "board_headline": "QUỸ DỰ PHÒNG", "yellow_pill": "HÙNG 30TR", "olive_pill": "TÈO 12TR", "speech_bubble": "Tăng ca nhé!"}, -1),
        ("bento.png", {"board_template": "bento_recap", "chapter_label": "Tổng kết", "bento_items": ["1. A", "2. B", "3. C", "4. D"]}, 1),
    ]:
        out = str(tmp_path / name)
        Cinema25DCompositor.build_book_insight_frame_png(out, width=1080, height=1920, book_meta=meta, bento_active_idx=active_idx)
        im = Image.open(out)
        assert im.size == (1080, 1920)
        # Pure black top letterbox (y=0..300) and bottom HUD safe area (y=1700..1920)
        assert im.getpixel((540, 120)) == (0, 0, 0)
        assert im.getpixel((540, 1820)) == (0, 0, 0)


def test_stick_explainer_multiply_blend_and_warm_canvas(tmp_path):
    from PIL import Image, ImageDraw
    from app.workers.ffmpeg_engine.cinema_compositor import Cinema25DCompositor

    # Create a mock black-ink doodle on pure white background
    doodle = Image.new("RGB", (512, 512), (255, 255, 255))
    d = ImageDraw.Draw(doodle)
    d.ellipse((150, 150, 360, 360), outline=(10, 10, 10), width=12)
    doodle_path = str(tmp_path / "ink.jpg")
    doodle.save(doodle_path, format="JPEG", quality=95)

    out_png = str(tmp_path / "stick.png")
    Cinema25DCompositor.build_stick_explainer_frame_png(
        out_png,
        width=1080,
        height=1920,
        stick_meta={
            "bg_hex": "#F9B962",
            "step_badge": "MẸO 1 / 3",
            "headline": "TẠI SAO CÀNG LƯỚT CÀNG LƯỜI?",
            "progress_ratio": 0.5,
        },
        illustration_path=doodle_path,
    )
    im = Image.open(out_png)
    assert im.size == (1080, 1920)
    # Background corners & white interior of doodle must stay exact warm golden #F9B962 (249, 185, 98) — zero white box!
    assert im.getpixel((40, 40)) == (249, 185, 98)
    assert im.getpixel((540, 960)) == (249, 185, 98)
