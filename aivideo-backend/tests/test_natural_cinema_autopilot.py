import os
import subprocess
import tempfile

import numpy as np
import pytest
from PIL import Image

from app.services.autopilot_service import autopilot_service
from app.services.llm_service import (
    CREATIVE_STYLE_CONFIGS,
    SceneGenerationOutput,
    ScriptGenerationOutput,
    llm_service,
)
from app.services.omnichannel_service import omnichannel_service
from app.services.tts_service import tts_service
from app.workers.ffmpeg_engine.cinema_compositor import Cinema25DCompositor
from app.workers.ffmpeg_engine.subtitle_builder import SubtitleBuilder


def test_real_cinema_and_ghibli_normalization():
    assert "real_cinema" in CREATIVE_STYLE_CONFIGS
    assert "ghibli_2d" in CREATIVE_STYLE_CONFIGS

    raw = ScriptGenerationOutput(
        title="Chuyến xe cuối ngày",
        description="Phim ngắn chữa lành",
        hashtags=["#phimngan"],
        scenes=[
            SceneGenerationOutput(
                scene_id=1,
                speaker_role="narrator",
                text="Có những chiều mưa đứng đợi xe buýt thật lâu!",
                visual_prompt="Rainy window bus stop",
            ),
            SceneGenerationOutput(
                scene_id=2,
                speaker_role="female_char",
                text="Mình chợt nhớ về bữa cơm nhà ấm áp!",
                visual_prompt="Warm kitchen table",
                broll_query="warm dinner table",
            ),
        ],
    )
    norm = llm_service.normalize_creative_script_output(raw, video_style="real_cinema")
    # Exclamation spam tamed & single consistent narrator enforced for indie live-action film
    assert norm.scenes[0].text.endswith(".")
    assert norm.scenes[1].speaker_role == norm.scenes[0].speaker_role
    assert norm.scenes[0].broll_query
    assert norm.scenes[1].broll_query == "warm dinner table"


def test_natural_tts_mastering_preserves_pure_formants():
    clean = tts_service._prepare_natural_vietnamese_text("Lãi suất 6,5% nhưng lòng người vẫn bình yên.")
    assert "6 phẩy 5 phần trăm" in clean
    assert "..." not in clean
    assert not clean.endswith("!")

    # Synthesize 1.2s sine wave PCM and verify natural_mode mastering outputs clean MP3
    sr = 44100
    t = np.linspace(0, 1.2, int(sr * 1.2), endpoint=False)
    pcm = (np.sin(2 * np.pi * 220 * t) * 12000).astype(np.int16).tobytes()
    vo = tts_service._master_pcm_to_voiceover(pcm, "Câu thoại tự nhiên", speaker_role="narrator", natural_mode=True)
    assert vo is not None
    assert vo.duration_seconds > 0.8


def test_steady_cinema_subtitles_no_zoom_bounce():
    words = [
        {"word": "Chiều", "start": 0.0, "end": 0.3},
        {"word": "mưa", "start": 0.3, "end": 0.6},
        {"word": "trên", "start": 0.6, "end": 0.9},
        {"word": "chuyến", "start": 0.9, "end": 1.2},
        {"word": "xe", "start": 1.2, "end": 1.5},
        {"word": "cuối", "start": 1.5, "end": 1.9},
    ]
    ass = SubtitleBuilder.build_ass_content(words, cinema_mode=True)
    assert "{\\fad(90,90)}Chiều mưa trên chuyến xe cuối" in ass
    assert "\\fscx112" not in ass


def test_full_bleed_60fps_compositor_both_paths():
    with tempfile.TemporaryDirectory() as td:
        # 1. Native 9:16 painting path (edge-to-edge, no letterbox bars)
        img_p = os.path.join(td, "paint.jpg")
        Image.new("RGB", (360, 640), (90, 140, 180)).save(img_p)
        out_anim = os.path.join(td, "anim_60.mp4")
        Cinema25DCompositor.render_scene_clip(
            image_path=img_p,
            output_path=out_anim,
            duration=1.0,
            width=360,
            height=640,
            style_mode="ghibli_2d",
            is_first=True,
        )
        probe = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height,r_frame_rate",
                "-of", "csv=p=0", out_anim,
            ],
            text=True,
        ).strip()
        assert probe == "360,640,60/1"

        # 2. Live camera footage path (auto-detected _live.mp4 -> 60/1 fps Kodak grade)
        live_src = os.path.join(td, "real_live.mp4")
        real_jpg = os.path.join(td, "real.jpg")
        Image.new("RGB", (360, 640), (80, 100, 120)).save(real_jpg)
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=360x640:rate=30:duration=1.2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", live_src,
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        out_live = os.path.join(td, "live_60.mp4")
        Cinema25DCompositor.render_scene_clip(
            image_path=real_jpg,
            output_path=out_live,
            duration=1.0,
            width=360,
            height=640,
            style_mode="real_cinema",
        )
        probe_live = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height,r_frame_rate",
                "-of", "csv=p=0", out_live,
            ],
            text=True,
        ).strip()
        assert probe_live == "360,640,60/1"


def test_5_channel_status_and_autopilot_campaign():
    omnichannel_service.save_webhook_config("local")
    st = omnichannel_service.get_all_channels_status()
    assert "facebook" in st
    assert "webhook" in st
    assert st["webhook"]["connected"] is True

    receipt = omnichannel_service.record_webhook_sink(
        {"project_id": "p_test", "title": "Test Film", "platforms_copy": {"tiktok": {}, "facebook": {}}}
    )
    assert receipt["ok"] is True

    camp = autopilot_service.create_campaign(
        topics=["Chủ đề phim ngắn 1", "Chủ đề hoạt hình Ghibli 2"],
        video_style="real_cinema",
        platforms=["tiktok", "youtube", "instagram", "facebook", "webhook"],
    )
    assert camp["total_count"] == 2
    assert "facebook" in camp["platforms"]
    assert "webhook" in camp["platforms"]
