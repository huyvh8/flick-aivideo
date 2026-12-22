import asyncio
import json
import logging
import os
import time
import uuid
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.models.project import AspectRatio, Project, ProjectStatus
from app.models.scene import RenderJob
from app.models.user import User, Workspace
from app.services.affiliate_service import affiliate_service
from app.services.omnichannel_service import omnichannel_service
from app.workers.tasks import (
    SyncSessionLocal,
    _execute_asset_generation,
    _execute_render_pipeline,
    _update_job_progress,
    _update_project_and_job_failed,
    _update_project_and_job_success,
    _load_project_data,
)
from sqlalchemy import select

logger = logging.getLogger(__name__)

CURATED_TOPIC_SEEDS: Dict[str, List[str]] = {
    "real_cinema": [
        "Người bố keo kiệt nhất con hẻm rút sạch sổ tiết kiệm đưa người lạ trước cổng xưởng — cú lật kèo từ tờ biên nhận gấp tư 3 năm trước",
        "Hiệu ứng con cua trong giỏ của ngư dân: Vì sao người cản bước ước mơ của bạn gắt gao nhất lại là người quen gần nhất?",
        "Mười năm bận rộn ở thành phố chê mẹ hay hỏi chuyện vụn vặt — đến đêm về quê đột xuất thấy 47 tin nhắn nháp mẹ chưa dám gửi",
        "Quy luật 100 bát cơm nơi công sở: Giúp đồng nghiệp 99 lần được coi là hiển nhiên, từ chối đúng 1 lần lại bị mang tiếng ích kỷ",
    ],
    "ghibli_2d": [
        "Tiệm cầm đồ thời gian bên ga tàu sương mù đổi 1 năm ký ức lấy 3 phút gọi về quá khứ — vị khách già gọi cho chính mình năm 22 tuổi",
        "Con chó vàng cụt tai đêm nào cũng lẽo đẽo đi sau lưng cô gái tăng ca lúc 11 giờ — cú lật kèo dưới chiếc vòng cổ vải đỏ",
        "Người thợ sửa đồng hồ ở thị trấn nơi mọi người sợ già đi: Bi kịch khi chàng họa sĩ xin khóa chặt mãi buổi chiều nắng đẹp nhất",
        "Hộp thư dưới gốc cây cổ thụ chỉ nhận những lá thư gửi người đã khuất — một đêm mùa đông hộp thư bỗng có thư hồi âm",
    ],
    "stick_explainer": [
        "Tại sao càng lướt điện thoại càng lười? 3 mẹo gõ não thoát bẫy Dopamine rẻ tiền",
        "Làm thế nào để nghiện việc học bằng quy tắc 2 phút và hiệu ứng Zeigarnik?",
        "Tại sao càng thức khuya bạn càng muốn lướt mạng? Cơ chế tâm lý trả thù giấc ngủ",
        "3 thói quen 5 phút mỗi sáng giúp bạn tập trung sâu gấp 3 lần người thường",
    ],
    "book_insight": [
        "Tâm Lý Học Về Tiền (Morgan Housel): Vì sao thằng Hùng lương 30 triệu vẫn trắng tay còn thằng Tèo lương 12 triệu lại có 500 triệu?",
        "Getting To Yes (Harvard): Cách thằng Tèo đàm phán giữ nguyên tiền phòng trọ 4 triệu thay vì xách vali ra đi",
        "Atomic Habits (James Clear): Chữa bệnh lười của dân văn phòng Việt Nam bằng quy tắc 2 phút và Kaizen",
        "Hiệu Ứng Cánh Bướm & Tư Duy Phản Biện: Tại sao 90% người trẻ kẹt trong bẫy dopamine xấu từ điện thoại?",
    ],
    "dark_authority": [
        "Ngách kiếm tiền AI ít ai chịu nói: Kết nối Claude + OpenArt MCP tạo video ngắn bán tự động",
        "Không cần làm part-time: Quy trình 3 bước làm Reels Affiliate công cụ AI bằng phễu Comment-to-DM",
        "Claude + YouTube Shorts = nguồn thu nhập thụ động từ SaaS Affiliate 30% trọn đời",
        "Lộ quy trình kéo 100 comment 1 ngày chỉ với khung hình Dark-Room 15 giây và ManyChat miễn phí",
    ],
    "affiliate_haul": [
        "Bỏ 3 triệu mua đồ trang trí theo mạng càng bày càng ngột ngạt — bước ngoặt khi dọn tối giản và đổi đúng 1 ánh đèn vàng ấm",
        "Hối hận sau 2 lần mua đồ bếp giá rẻ nhanh hỏng: 1 thay đổi nhỏ giúp buổi sáng đi làm bớt vội vàng hơn hẳn",
        "Căn phòng trọ 18m2 hết bừa bộn dây điện sau 15 phút sắp xếp lại bàn làm việc",
        "Thử dùng chiếc bình giữ nhiệt tối giản suốt 1 tuần đi làm để xem có thật sự đáng tiền không",
    ],
    "pixar_3d": [
        "Chú robot gỉ sét pin còn 3% suốt 7 năm chỉ lau đúng 1 chiếc ghế gỗ trống — bí mật chiếc kẹp tóc ngôi sao trong khoang ngực",
        "Cậu bé nhút nhát đánh thức chiếc đồng hồ cũ trên gác mái và phát hiện ông nội từng gửi lại một lời hứa chưa kịp nói",
        "Tiệm sửa đồ chơi mở cửa lúc nửa đêm khi những món đồ bị bỏ rơi quyết định đi tìm lại chủ cũ",
        "Hành trình của chiếc đèn lồng giấy lạc đường trong đêm hội trăng tìm lại cô chủ nhỏ",
    ],
    "fintech": [
        "VN-Index giằng co vùng cản lớn: Dòng tiền khối ngoại và tự doanh đang gom nhóm nào?",
        "FPT — Bóc tách động lực tăng trưởng mảng AI và định giá dài hạn năm nay",
        "Nhóm ngân hàng MBB TCB ACB: Tín hiệu biên lãi ròng NIM và chất lượng tài sản",
        "Bẫy FOMO vùng đỉnh ngắn hạn và cách dòng tiền tổ chức phân phối âm thầm",
    ],
}


class AutoPilotService:
    """Autonomous Content Factory Queue: Topic Ideation -> Script -> 60FPS Render -> 5-Channel Auto-Publish."""

    CAMPAIGNS_FILE = "/tmp/aivideo_storage/autopilot_campaigns.json"
    _running_campaigns: set = set()

    @classmethod
    def _read_campaigns(cls) -> List[Dict[str, Any]]:
        if not os.path.exists(cls.CAMPAIGNS_FILE):
            return []
        try:
            with open(cls.CAMPAIGNS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    @classmethod
    def _write_campaigns(cls, campaigns: List[Dict[str, Any]]) -> None:
        os.makedirs(os.path.dirname(cls.CAMPAIGNS_FILE), exist_ok=True)
        with open(cls.CAMPAIGNS_FILE, "w", encoding="utf-8") as f:
            json.dump(campaigns[-25:], f, ensure_ascii=False, indent=2)

    async def suggest_viral_topics(self, video_style: str = "real_cinema", count: int = 4) -> List[str]:
        """Generates twist-rich Vietnamese short-film concepts modeled on Douyin/Zhihu/Bilibili via Gemini 3.1."""
        from app.services.llm_service import llm_service

        fallback = CURATED_TOPIC_SEEDS.get(video_style) or CURATED_TOPIC_SEEDS["real_cinema"]
        if not (settings.GEMINI_API_KEY or (settings.CLOUDFLARE_ACCOUNT_ID and settings.CLOUDFLARE_API_TOKEN)):
            return fallback[:count]

        style_desc = {
            "real_cinema": "phim ngắn lật kèo cảm xúc tình thân hoặc tỉnh ngộ lòng người kiểu Douyin / Zhihu triệu view (có nhân vật, vật chứng cụ thể, cú lật kèo 180 độ)",
            "ghibli_2d": "phim hoạt hình cổ tích người lớn kiểu Bilibili / Studio Ghibli có phép màu, cú đảo góc nhìn và câu kết đắt giá",
            "stick_explainer": "video giải thích tư duy/tâm lý/học tập nền vàng ấm người que kiểu @gonaox (câu hỏi nghịch lý 3s đầu, 3 mẹo cụ thể dễ nhớ, CTA lưu và gửi bạn bè)",
            "book_insight": "tóm tắt 1 cuốn sách kinh điển thế giới và áp thẳng vào ví dụ đời thực hài hước tại Việt Nam (nhân vật Tèo, thuê trọ, tăng lương, chi tiêu) kiểu @tuduysachhay.net",
            "dark_authority": "reel Dark-Room Authority kiểu @jaxautomates chia sẻ ngách kiếm tiền công cụ AI + phễu Comment-to-DM (ngắn gọn, thẳng thắn, kết bằng CTA comment từ khóa)",
            "affiliate_haul": "vlog kể chuyện trải nghiệm không gian sống thật kiểu Tiểu Hồng Thư có vấn đề cụ thể và bước ngoặt tự nhiên",
            "pixar_3d": "phim hoạt hình 3D Pixar có tình bạn cảm động và cú lật kèo lấy nước mắt",
            "anime_cinematic": "phim ngắn Anime Makoto Shinkai giàu kịch tính và lời hứa tuổi trẻ",
            "fintech": "phân tích chuyên sâu dòng tiền chứng khoán Việt Nam VN-Index và cổ phiếu dẫn dắt",
        }.get(video_style, "phim ngắn giàu cảm xúc có cú lật kèo")

        prompt = (
            f"Hãy nghĩ đúng {count} cốt truyện phim ngắn tiếng Việt cực sâu sắc, có vật chứng cụ thể và cú lật kèo 180° "
            f"(TUYỆT ĐỐI CẤM câu chung chung kiểu 'ước mơ bị bỏ quên' hay 'bình yên tuổi 25') theo phong cách: {style_desc}. "
            'Trả về JSON: {"topics": ["...", "..."]}.'
        )
        try:
            parsed = await llm_service._call_smart_json(
                "Bạn là Giám đốc Nội dung triệu view Douyin/Zhihu Việt hóa.",
                prompt,
                temperature=0.78,
                max_tokens=900,
            )
            if isinstance(parsed, dict):
                topics = [str(t).strip() for t in (parsed.get("topics") or []) if str(t).strip()]
                if len(topics) >= 2:
                    return topics[:count]
        except Exception as exc:
            logger.warning(f"AutoPilot topic brainstorm fallback ({exc})")
        return fallback[:count]

    def list_campaigns(self) -> List[Dict[str, Any]]:
        return self._read_campaigns()[::-1]

    def create_campaign(
        self,
        topics: List[str],
        video_style: str = "real_cinema",
        depth_mode: str = "quick",
        brand_name: str = "TKH STUDIO",
        platforms: Optional[List[str]] = None,
        affiliate_url: str = "",
        storefront_url: str = "",
        cta_keyword: str = "IN4",
        schedule_slots: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        clean_topics = [t.strip() for t in topics if t and t.strip()][:10]
        if not clean_topics:
            raise ValueError("Danh sách chủ đề AutoPilot không được để trống.")

        slots = schedule_slots or ["11:30", "19:45", "21:30"]
        plats = platforms if platforms is not None else ["tiktok", "youtube", "instagram", "facebook", "webhook"]
        campaign_id = f"camp_{uuid.uuid4().hex[:10]}"

        items = [
            {
                "item_id": f"item_{idx + 1:02d}",
                "topic": topic_str,
                "slot": slots[idx % len(slots)],
                "status": "QUEUED",
                "project_id": None,
                "video_url": None,
                "publish_results": {},
                "error": None,
            }
            for idx, topic_str in enumerate(clean_topics)
        ]

        campaign = {
            "campaign_id": campaign_id,
            "created_at": int(time.time()),
            "video_style": video_style,
            "depth_mode": depth_mode,
            "brand_name": brand_name,
            "platforms": plats,
            "affiliate_url": affiliate_url,
            "storefront_url": storefront_url,
            "cta_keyword": cta_keyword,
            "status": "QUEUED",
            "completed_count": 0,
            "total_count": len(items),
            "items": items,
        }
        all_camps = self._read_campaigns()
        all_camps.append(campaign)
        self._write_campaigns(all_camps)
        return campaign

    def _update_campaign_state(self, campaign_id: str, mutator) -> Optional[Dict[str, Any]]:
        camps = self._read_campaigns()
        updated = None
        for c in camps:
            if c.get("campaign_id") == campaign_id:
                mutator(c)
                updated = c
                break
        if updated is not None:
            self._write_campaigns(camps)
        return updated

    @staticmethod
    def _create_project_sync(topic: str, video_style: str, depth_mode: str, brand_name: str) -> str:
        with SyncSessionLocal() as session:
            ws = session.execute(select(Workspace).limit(1)).scalar_one_or_none()
            if not ws:
                user = session.execute(select(User).limit(1)).scalar_one_or_none()
                if not user:
                    user = User(
                        email="creator@tkhcapital.vn",
                        hashed_password="mock_hashed_password",
                        full_name="TKH Studio",
                    )
                    session.add(user)
                    session.flush()
                ws = Workspace(name="TKH Studio Workspace", owner_id=user.id)
                session.add(ws)
                session.flush()

            proj = Project(
                workspace_id=ws.id,
                user_id=ws.owner_id,
                title=f"{brand_name}: {topic[:180]}",
                topic_keyword=topic,
                video_style=video_style,
                depth_mode=depth_mode,
                brand_name=brand_name,
                auto_render=False,
                target_ratio=AspectRatio.RATIO_9_16,
                status=ProjectStatus.GENERATING_ASSETS,
            )
            session.add(proj)
            session.commit()
            return str(proj.id)

    @staticmethod
    def _create_render_job_sync(project_id: str) -> str:
        with SyncSessionLocal() as session:
            proj_uuid = uuid.UUID(project_id)
            proj = session.execute(select(Project).where(Project.id == proj_uuid)).scalar_one()
            proj.status = ProjectStatus.RENDERING
            job = RenderJob(project_id=proj_uuid, progress_percentage=5)
            session.add(job)
            session.commit()
            return str(job.id)

    def _run_single_item_blocking(
        self,
        topic: str,
        video_style: str,
        depth_mode: str,
        brand_name: str,
        platforms: List[str],
        affiliate_url: str,
        storefront_url: str,
        cta_keyword: str,
    ) -> Dict[str, Any]:
        project_id = self._create_project_sync(topic, video_style, depth_mode, brand_name)
        if affiliate_url or storefront_url:
            affiliate_service.save_project_affiliate(
                project_id=project_id,
                affiliate_url=affiliate_url,
                storefront_url=storefront_url,
                cta_keyword=cta_keyword,
            )
        _execute_asset_generation(project_id)
        job_id = self._create_render_job_sync(project_id)
        try:
            video_url = _execute_render_pipeline(
                project_id=project_id,
                job_id=job_id,
                progress_callback=lambda pct: _update_job_progress(job_id, pct),
            )
            _update_project_and_job_success(project_id, job_id, video_url)
        except Exception as exc:
            _update_project_and_job_failed(project_id, job_id, str(exc))
            raise

        from app.services.telegram_approval_service import telegram_approval_service

        pub_res: Dict[str, Any] = {}
        approval_state = "PENDING_APPROVAL"
        if platforms and telegram_approval_service.can_publish(project_id):
            data = _load_project_data(project_id)
            local_mp4 = os.path.join("/tmp/aivideo_storage", f"{project_id}_final.mp4")
            pub_out = asyncio.run(
                omnichannel_service.publish_omnichannel(
                    project_id=project_id,
                    video_path=local_mp4,
                    title=data.get("title", brand_name),
                    description=data.get("description", ""),
                    hashtags=data.get("hashtags") or [],
                    video_style=video_style,
                    platforms=platforms,
                )
            )
            pub_res = pub_out.get("results", {})
            approval_state = "PUBLISHED"
        else:
            pub_res = {
                "approval_gate": {
                    "status": "PENDING_APPROVAL",
                    "message": "Đã gửi thẻ duyệt 10 giây qua Telegram — chờ bấm '✅ Duyệt đăng 3 sàn' trước khi public.",
                }
            }

        return {
            "project_id": project_id,
            "video_url": video_url,
            "approval_status": approval_state,
            "publish_results": pub_res,
        }

    async def execute_campaign_async(self, campaign_id: str) -> None:
        if campaign_id in self._running_campaigns:
            return
        self._running_campaigns.add(campaign_id)
        try:
            camp = self._update_campaign_state(campaign_id, lambda c: c.update({"status": "RUNNING"}))
            if not camp:
                return

            for idx, item in enumerate(camp["items"]):
                if item.get("status") == "COMPLETED":
                    continue

                def _mark_running(c, i=idx):
                    c["items"][i]["status"] = "RENDERING"

                self._update_campaign_state(campaign_id, _mark_running)
                try:
                    out = await asyncio.to_thread(
                        self._run_single_item_blocking,
                        item["topic"],
                        camp["video_style"],
                        camp["depth_mode"],
                        camp["brand_name"],
                        camp["platforms"],
                        camp.get("affiliate_url", ""),
                        camp.get("storefront_url", ""),
                        camp.get("cta_keyword", "IN4"),
                    )

                    def _mark_done(c, i=idx, res=out):
                        c["items"][i].update(
                            {
                                "status": "COMPLETED",
                                "project_id": res["project_id"],
                                "video_url": res["video_url"],
                                "publish_results": res["publish_results"],
                                "error": None,
                            }
                        )
                        c["completed_count"] = sum(1 for x in c["items"] if x["status"] == "COMPLETED")

                    self._update_campaign_state(campaign_id, _mark_done)
                except Exception as item_exc:
                    logger.error(f"AutoPilot item {idx + 1} in {campaign_id} failed: {item_exc}")

                    def _mark_err(c, i=idx, err=str(item_exc)):
                        c["items"][i].update({"status": "FAILED", "error": err[:240]})

                    self._update_campaign_state(campaign_id, _mark_err)

            self._update_campaign_state(campaign_id, lambda c: c.update({"status": "COMPLETED"}))
        finally:
            self._running_campaigns.discard(campaign_id)


autopilot_service = AutoPilotService()
