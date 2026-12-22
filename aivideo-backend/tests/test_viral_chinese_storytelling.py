import os
import subprocess
import tempfile

from PIL import Image

from app.services.llm_service import SceneGenerationOutput, ScriptGenerationOutput, llm_service
from app.services.viral_story_service import CHINESE_VIRAL_VAULT, STORY_BLUEPRINTS, viral_story_service
from app.workers.ffmpeg_engine.cinema_compositor import Cinema25DCompositor


def test_chinese_viral_vault_has_complete_twist_structure():
    assert len(CHINESE_VIRAL_VAULT) >= 10
    assert {"douyin_twist", "zhihu_awakening", "ghibli_fable", "dark_biz_story", "real_review_story"} <= set(
        STORY_BLUEPRINTS.keys()
    )
    for item in CHINESE_VIRAL_VAULT:
        assert item["hook_3s"] and len(item["hook_3s"]) >= 25
        assert item["concrete_prop"]
        assert item["twist_summary"] and len(item["twist_summary"]) >= 30
        assert item["golden_quote"] and len(item["golden_quote"]) >= 20
        assert item["topic_prompt"]

    ghibli_only = viral_story_service.get_vault_stories(style="ghibli_2d")
    assert len(ghibli_only) >= 3
    assert all(x["recommended_style"] == "ghibli_2d" for x in ghibli_only)


def test_blueprint_auto_resolution_and_cold_to_warm_beats():
    assert llm_service._resolve_story_blueprint("ghibli_2d", "tiệm trà cũ", "auto") == "ghibli_fable"
    assert llm_service._resolve_story_blueprint("real_cinema", "hiệu ứng tâm lý công sở", "auto") == "zhihu_awakening"
    assert llm_service._resolve_story_blueprint("real_cinema", "người bố keo kiệt", "auto") == "douyin_twist"
    assert llm_service._resolve_story_blueprint("real_cinema", "bất kỳ", "dark_biz_story") == "dark_biz_story"

    raw = ScriptGenerationOutput(
        title="Người bố keo kiệt nhất xóm",
        description="Cú lật kèo tình thân",
        hashtags=["#phimngan"],
        scenes=[
            SceneGenerationOutput(scene_id=i + 1, text=f"Cảnh số {i + 1} với chi tiết tờ biên nhận cũ.", visual_prompt="Quiet street")
            for i in range(6)
        ],
    )
    norm = llm_service.normalize_creative_script_output(raw, video_style="ghibli_2d")
    beats = [sc.beat_type for sc in norm.scenes]
    assert beats[0] == "hook"
    assert beats[-1] == "golden_quote"
    assert "twist" in beats
    assert "moody cool twilight" in norm.scenes[0].visual_prompt
    assert "warm golden amber light" in norm.scenes[-1].visual_prompt


def test_live_footage_cold_to_warm_60fps_render():
    with tempfile.TemporaryDirectory() as td:
        src_mp4 = os.path.join(td, "sample_live.mp4")
        src_jpg = os.path.join(td, "sample.jpg")
        Image.new("RGB", (360, 640), (70, 90, 110)).save(src_jpg)
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=360x640:rate=30:duration=1.0",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", src_mp4,
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        out_warm = os.path.join(td, "warm_twist.mp4")
        Cinema25DCompositor.render_scene_clip(
            image_path=src_jpg,
            output_path=out_warm,
            duration=0.8,
            width=360,
            height=640,
            style_mode="real_cinema",
            beat_type="twist",
            is_last=True,
        )
        probe = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", out_warm,
            ],
            text=True,
        ).strip()
        assert probe == "60/1"
