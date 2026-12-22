import os
from app.services.affiliate_service import affiliate_service
from app.services.llm_service import CREATIVE_STYLE_CONFIGS
from app.services.omnichannel_service import omnichannel_service
from app.workers.ffmpeg_engine.cinema_compositor import Cinema25DCompositor


def test_sixty_fps_and_affiliate_mode_registered():
    assert Cinema25DCompositor.FPS == 60
    assert "affiliate_haul" in CREATIVE_STYLE_CONFIGS


def test_affiliate_monetization_pack_and_bundle_export(tmp_path):
    pid = "test-aff-proj-001"
    affiliate_service.save_project_affiliate(
        project_id=pid,
        affiliate_url="https://s.shopee.vn/5LDuf3LcvO",
        storefront_url="https://collshp.com/namphuongday?view=storefront",
        cta_keyword="IN4",
        product_name="Kệ đũa inox 304",
    )
    dummy_mp4 = tmp_path / "demo_60fps.mp4"
    dummy_mp4.write_bytes(b"0" * 2048)

    pack = omnichannel_service.export_monetization_bundle(
        project_id=pid,
        title="Review Kệ Đũa Inox Tối Giản Đáng Tiền",
        description="Tổng hợp đồ bếp mới mua siêu ưng",
        hashtags=["#review", "#dogiadung"],
        video_style="affiliate_haul",
        video_path=str(dummy_mp4),
    )
    assert len(pack["viral_hooks_3s"]) == 3
    assert "https://s.shopee.vn/5LDuf3LcvO" in pack["platforms"]["youtube"]["description"]
    assert any("https://s.shopee.vn/5LDuf3LcvO" in r for r in pack["comment_auto_replies"])
    bundle_txt = f"/tmp/aivideo_storage/bundles/{pid}/CAPTION_VA_AFFILIATE_KIT.txt"
    assert os.path.exists(bundle_txt)

    st = omnichannel_service.get_all_channels_status()
    assert "tiktok" in st and "youtube" in st and "instagram" in st
