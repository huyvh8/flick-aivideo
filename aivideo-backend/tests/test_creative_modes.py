from app.services.llm_service import SceneGenerationOutput, ScriptGenerationOutput, llm_service
from app.workers.ffmpeg_engine.cinema_compositor import Cinema25DCompositor
from app.workers.ffmpeg_engine.subtitle_builder import SubtitleBuilder


def test_normalize_creative_script_locks_character_dna_and_roles():
    raw = ScriptGenerationOutput(
        title="Cửa Hàng Thời Gian",
        description="Phim hoạt hình 3D Pixar",
        hashtags=["#pixar"],
        character_bible="Minh (10yo boy, yellow hoodie) and Linh (9yo girl, red scarf)",
        bgm_mood="fantasy",
        scenes=[
            SceneGenerationOutput(
                scene_id=1,
                speaker_role="narrator",
                speaker_name="Dẫn chuyện",
                camera_motion="zoom_in",
                text="Ngày xửa ngày xưa tại thị trấn sương mù...",
                visual_prompt="A glowing clock shop at dusk",
            ),
            SceneGenerationOutput(
                scene_id=2,
                speaker_role="female_char",
                speaker_name="Linh",
                camera_motion="zoom_in",  # duplicate motion should auto-diversify!
                text="Linh: Anh Minh ơi, nhìn chiếc đồng hồ phát sáng kìa!",
                visual_prompt="Linh pointing at the magical hourglass",
            ),
        ],
    )
    norm = llm_service.normalize_creative_script_output(raw, video_style="pixar_3d")
    assert "3D Pixar" in norm.scenes[0].visual_prompt
    assert "yellow hoodie" in norm.scenes[0].visual_prompt
    assert not norm.scenes[1].text.startswith("Linh:")
    assert norm.scenes[1].camera_motion != norm.scenes[0].camera_motion
    assert norm.scenes[0].action_prompt and len(norm.scenes[0].action_prompt) > 15
    meta = norm.scenes[1].__dict__["creative_meta"]
    assert meta["speaker_role"] == "female_char"
    assert meta["bgm_mood"] == "fantasy"
    assert "action_prompt" in meta


def test_subtitle_builder_speaker_colors_and_full_bleed_compositor():
    ass_rose = SubtitleBuilder.build_ass_content(
        [{"word": "Xin", "start": 0.0, "end": 0.3}, {"word": "chào", "start": 0.35, "end": 0.7}],
        highlight_color="rose",
    )
    assert SubtitleBuilder.COLOR_ROSE in ass_rose
    assert "Be Vietnam Pro" in ass_rose
    assert Cinema25DCompositor.FPS == 60
    assert not hasattr(Cinema25DCompositor, "_build_header_bar")
