import html
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)


class AffiliateService:
    """Product URL Extractor (Firecrawl / Smart Meta-JSON-LD) + Omnichannel View & Affiliate Funnel Kit."""

    STORE_FILE = "/tmp/aivideo_storage/affiliate_configs.json"

    def __init__(self):
        self.firecrawl_key = os.environ.get("FIRECRAWL_API_KEY", "")

    def _load_store(self) -> Dict[str, Any]:
        if not os.path.exists(self.STORE_FILE):
            return {}
        try:
            with open(self.STORE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def save_project_affiliate(
        self,
        project_id: str,
        affiliate_url: str = "",
        storefront_url: str = "",
        cta_keyword: str = "IN4",
        product_name: str = "",
    ) -> Dict[str, Any]:
        os.makedirs(os.path.dirname(self.STORE_FILE), exist_ok=True)
        store = self._load_store()
        entry = {
            "affiliate_url": affiliate_url.strip(),
            "storefront_url": storefront_url.strip(),
            "cta_keyword": (cta_keyword.strip() or "IN4").upper(),
            "product_name": product_name.strip(),
        }
        store[str(project_id)] = entry
        with open(self.STORE_FILE, "w", encoding="utf-8") as f:
            json.dump(store, f, ensure_ascii=False, indent=2)
        return entry

    def get_project_affiliate(self, project_id: str) -> Dict[str, Any]:
        return self._load_store().get(str(project_id), {})

    async def extract_product_url(self, url: str) -> Dict[str, str]:
        """Extracts product title, price, and USP summary via Firecrawl API or OpenGraph/JSON-LD fallback."""
        clean_url = url.strip()
        if not clean_url.startswith(("http://", "https://")):
            return {"title": clean_url, "description": "", "url": clean_url}

        # 1. Firecrawl API if FIRECRAWL_API_KEY is present
        if self.firecrawl_key:
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    resp = await client.post(
                        "https://api.firecrawl.dev/v1/scrape",
                        headers={"Authorization": f"Bearer {self.firecrawl_key}"},
                        json={"url": clean_url, "formats": ["markdown"]},
                    )
                    if resp.status_code == 200:
                        data = resp.json().get("data") or {}
                        meta = data.get("metadata") or {}
                        md = (data.get("markdown") or "")[:1200]
                        return {
                            "title": meta.get("title") or meta.get("ogTitle") or clean_url,
                            "description": md or meta.get("description") or "",
                            "url": clean_url,
                        }
            except Exception as exc:
                logger.warning(f"Firecrawl scrape fallback to direct HTTP ({exc})")

        # 2. Direct OpenGraph + Meta extractor
        try:
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
                )
            }
            async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
                resp = await client.get(clean_url, headers=headers)
                raw_html = resp.text[:80000]

            def _meta(prop: str) -> str:
                m = re.search(
                    rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)["\']',
                    raw_html,
                    flags=re.IGNORECASE,
                )
                return html.unescape(m.group(1)).strip() if m else ""

            title = _meta("og:title") or _meta("twitter:title")
            if not title:
                tm = re.search(r"<title[^>]*>(.*?)</title>", raw_html, flags=re.IGNORECASE | re.DOTALL)
                title = html.unescape(tm.group(1)).strip() if tm else clean_url
            desc = _meta("og:description") or _meta("description")
            return {"title": title[:220], "description": desc[:600], "url": clean_url}
        except Exception as exc:
            logger.warning(f"Direct product URL parse fallback ({exc})")
            return {"title": clean_url, "description": "", "url": clean_url}

    def generate_monetization_pack(
        self,
        project_id: str,
        title: str,
        description: str,
        hashtags: List[str],
        video_style: str = "affiliate_haul",
        scenes: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Builds ready-to-monetize View Retention Hooks + 3-Platform Copy + @namphuongdays 'Xin In4' Affiliate Kit."""
        saved = self.get_project_affiliate(project_id)
        aff_link = saved.get("affiliate_url") or "https://s.shopee.vn/your-affiliate-link"
        bio_link = saved.get("storefront_url") or "https://collshp.com/storefront"
        kw = saved.get("cta_keyword") or (
            "MCP" if video_style == "dark_authority" else ("VIP" if video_style == "fintech" else "IN4")
        )

        base_tags = list(dict.fromkeys([*(hashtags or []), "#xuhuong", "#review", "#learnontiktok"]))
        tag_str = " ".join(base_tags[:8])
        clean_title = (title or "Tổng hợp món hời đáng tiền nhất tháng").strip()

        is_story_film = video_style in ("real_cinema", "ghibli_2d", "pixar_3d", "anime_cinematic", "docu_cinema")
        if video_style == "fintech":
            hooks = [
                f"90% nhà đầu tư cá nhân đang nhìn nhầm tín hiệu này tại {clean_title[:35]}!",
                f"Đừng vội xuống tiền trước khi xem 60 giây bóc tách dòng tiền ngầm này!",
                f"Tại sao tổ chức lớn âm thầm gom hàng ngay lúc đám đông chán nản nhất?",
            ]
            comment_bait = f"Comment '{kw}' để nhận bản báo cáo định giá & danh mục theo dõi đầy đủ 👇"
            replies = [
                f"Gửi bạn link báo cáo & công cụ lọc dòng tiền chuẩn nhé: {aff_link}",
                f"Mình để trọn bộ danh mục & tài liệu miễn phí trên Bio tại đây nha: {bio_link}",
                f"Bạn check link này nhé, có cập nhật realtime luôn ạ: {aff_link}",
            ]
        elif video_style == "stick_explainer":
            hooks = [
                f"Tại sao càng lướt điện thoại bạn càng lười và mệt rã rời? 3 mẹo gõ não cứu ngay từ sáng mai!",
                f"Làm thế nào để nghiện việc học và tập trung sâu mà không cần ép bản thân?",
                f"Lưu lại ngay để sáng mai nhắc mình — 90% người trẻ dính bẫy Dopamine rẻ tiền mà không biết!",
            ]
            comment_bait = f'Lưu lại video để sáng mai áp dụng nhé! Ai muốn bộ sổ/sách tập trung mình hay dùng thì comment "{kw}" 👇'
            replies = [
                f"Gửi bạn link bộ sách & sổ lập kế hoạch mình hay dùng để giữ tập trung nha: {aff_link}",
                f"Mình gom đủ sách tâm lý học & đồ học tập chuẩn ở trang Bio này nè: {bio_link}",
                f"Chúc bạn hack lại sự tập trung thành công sau 3 ngày nhé! Link đây nha: {aff_link}",
            ]
        elif video_style == "book_insight":
            hooks = [
                f"Đừng xem video AI nữa — xem hết 60 giây tóm tắt sách {clean_title[:36]} áp vào đời thực Việt Nam!",
                f"Đọc cuốn sách gốc mới thấm: vì sao lương 30 triệu vẫn trắng tay còn lương 12 triệu lại có 500 triệu?",
                f"Lưu lại ngay để dùng cả đời — 4 nguyên lý sách hay gắn ví dụ thực tế Việt Nam!",
            ]
            comment_bait = f'Mọi người thấy thấm cho mình xin 1 follow nhé 💕 Ai cần link mua cuốn sách gốc bản dịch chuẩn thì nhắn "{kw}" nha!'
            replies = [
                f"Mình gửi link mua bản sách gốc chính hãng đang có mã giảm trên TikTok Shop/Shopee đây nhé: {aff_link}",
                f"Trọn bộ sách tư duy hay nhất mình đã đọc mình gom sẵn ở tủ sách Bio đây nha: {bio_link}",
                f"Cảm ơn bạn đã lưu video! Link cuốn sách gốc mình để ở đây nhé: {aff_link}",
            ]
        elif video_style == "dark_authority":
            hooks = [
                f"Ngách kiếm tiền AI ít ai chịu chỉ (hướng dẫn miễn phí từng bước)",
                f"Claude + AI Studio = quy trình tự đẻ video 60FPS không cần lộ mặt",
                f"Không cần làm part-time nữa nếu bạn biết kết nối 2 công cụ AI này",
            ]
            comment_bait = f'Comment "{kw}" để mình tự động nhắn link hướng dẫn + bộ công cụ miễn phí 👇'
            replies = [
                f"Mình vừa gửi thẳng bản hướng dẫn từng bước (Notion + link công cụ) qua tin nhắn cho bạn rồi nha! Check hộp thư hoặc bấm thẳng ở đây: {aff_link}",
                f"Link công cụ AI trong clip (có gói dùng thử miễn phí) mình ghim sẵn tại Bio đây nhé: {bio_link}",
                f"Bước 1 đăng ký tài khoản ở đây ({aff_link}) rồi mở phần Connectors dán URL MCP là chạy luôn nha!",
            ]
        elif is_story_film:
            hooks = [
                f"Có những điều phải đi qua nửa thành phố lúc chiều muộn mới chợt hiểu ra...",
                f"Dành tặng những ai đang lặng lẽ cố gắng mỗi ngày giữa phố đông.",
                f"Xem đến giây cuối nhé, có lẽ bạn sẽ thấy chính mình ở trong đó.",
            ]
            has_real_aff = bool(saved.get("affiliate_url"))
            comment_bait = (
                f"Mọi người cần thông tin cuốn sách / món đồ xuất hiện trong phim thì nhắn '{kw}' ở bình luận nhé."
                if has_real_aff
                else (description[:160] if description else "Một góc nhỏ bình yên cuối ngày dành cho bạn.")
            )
            replies = [
                f"Cảm ơn bạn đã đồng cảm cùng câu chuyện nhỏ này, mình gửi link ở đây nhé: {aff_link}",
                f"Mình có gom các góc nhỏ và đồ dùng chữa lành ở trang Bio này nha: {bio_link}",
                f"Chúc bạn một buổi tối thật nhẹ nhàng nhé: {aff_link}",
            ]
        else:
            hooks = [
                f"Món đồ nhỏ trong căn phòng mới mà tuần nào mình cũng thấy đáng tiền.",
                f"Trải nghiệm thực tế sau một tuần sử dụng — góc nhìn thật không quảng cáo lố.",
                f"Góc nhỏ gọn gàng hơn hẳn từ ngày đổi sang món này.",
            ]
            comment_bait = f"Bạn nào cần chỗ mua chuẩn mình đang dùng thì nhắn chữ '{kw}' ở bình luận nhé 👇"
            replies = [
                f"Mình gửi link mua chính hãng đang có mã giảm nha: {aff_link}",
                f"Link món này kèm toàn bộ đồ trong clip mình gom sẵn ở tủ đồ Bio nè: {bio_link}",
                f"Đây nha bạn ơi, mình mua đúng chỗ này dùng ưng lắm: {aff_link}",
            ]

        # Anti-duplicate 3-platform distinct metadata (Tailored for YT Shorts SEO, TikTok FYP, Instagram Reels)
        saved_meta_path = f"/tmp/aivideo_storage/bundles/{project_id}/platform_metadata.json"
        distinct_meta: Dict[str, Any] = {}
        if os.path.exists(saved_meta_path):
            try:
                with open(saved_meta_path, "r", encoding="utf-8") as mf:
                    distinct_meta = json.load(mf)
            except Exception:
                distinct_meta = {}

        base_clean_tags = [t if t.startswith("#") else f"#{t}" for t in (hashtags or []) if t.strip()]
        yt_tags = list(dict.fromkeys([*base_clean_tags[:3], "#Shorts", "#YouTubeShorts", "#PhimNganHay", "#CauChuyenYnghia"]))[:6]
        tt_tags = list(dict.fromkeys([*base_clean_tags[:2], "#xuhuong", "#tiktokvn", "#gocnhin", "#latkeo"]))[:6]
        ig_tags = list(dict.fromkeys([*base_clean_tags[:2], "#reelsvn", "#cinematicreels", "#chualanh", "#storytelling"]))[:6]

        yt_title_default = f"{clean_title[:72]} — Cái kết bất ngờ #Shorts" if "#Shorts" not in clean_title else clean_title[:90]
        tt_title_default = f"Đoạn kết khiến nhiều người lặng đi: {clean_title[:65]}"
        ig_title_default = f"{clean_title[:68]} | Một câu chuyện nhỏ cuối ngày"

        yt_title = (distinct_meta.get("youtube") or {}).get("title") or yt_title_default
        tt_title = (distinct_meta.get("tiktok") or {}).get("title") or tt_title_default
        ig_title = (distinct_meta.get("instagram") or {}).get("title") or ig_title_default

        tiktok_caption = (distinct_meta.get("tiktok") or {}).get("caption") or (
            f"{tt_title}\n\n{comment_bait}\n{' '.join(tt_tags)}"
        ).strip()
        youtube_title = yt_title if "#Shorts" in yt_title else f"{yt_title[:84]} #Shorts"
        youtube_desc = (distinct_meta.get("youtube") or {}).get("description") or (
            f"{clean_title}\n\n"
            f"📌 Tóm tắt: {description or hooks[0]}\n"
            f"👉 Link / Tài liệu đính kèm: {aff_link}\n"
            f"🌿 Danh mục đề xuất: {bio_link}\n\n"
            f"{' '.join(yt_tags)}"
        ).strip()
        instagram_caption = (distinct_meta.get("instagram") or {}).get("caption") or (
            f"{ig_title}\n.\n"
            f"{hooks[1]}\n.\n"
            f"{description[:180] if description else comment_bait}\n.\n"
            f"🔖 Lưu lại để xem khi cần nhé.\n"
            f"{' '.join(ig_tags)}"
        )
        facebook_caption = (
            f"{clean_title}\n\n"
            f"{description[:240] if description else comment_bait}\n\n"
            f"{tag_str} #Reels #XuHuong"
        )

        return {
            "project_id": project_id,
            "affiliate_url": aff_link,
            "storefront_url": bio_link,
            "cta_keyword": kw,
            "comment_bait": comment_bait,
            "hooks": hooks,
            "reply_templates": replies,
            "viral_hooks_3s": hooks,
            "platforms": {
                "tiktok": {
                    "title": tt_title,
                    "caption": tiktok_caption,
                    "hashtags": (distinct_meta.get("tiktok") or {}).get("hashtags") or tt_tags,
                    "pinned_comment": f"📌 Mọi người cần thông tin thì nhắn '{kw}' dưới này hoặc ghé Bio ({bio_link}) nha!",
                },
                "youtube": {
                    "title": youtube_title,
                    "description": youtube_desc,
                    "hashtags": (distinct_meta.get("youtube") or {}).get("hashtags") or yt_tags,
                    "pinned_comment": f"👉 Link đính kèm trong video: {aff_link}",
                },
                "instagram": {
                    "title": ig_title,
                    "caption": instagram_caption,
                    "hashtags": (distinct_meta.get("instagram") or {}).get("hashtags") or ig_tags,
                    "first_comment": f"🌿 Link chi tiết cho bạn nào cần: {aff_link}",
                },
                "facebook": {
                    "title": clean_title,
                    "caption": facebook_caption,
                    "hashtags": base_tags[:6],
                    "first_comment": f"👉 Mình để link chi tiết dưới phần bình luận này nhé: {aff_link}",
                },
            },
            "comment_auto_replies": replies,
            "prime_posting_hours_vn": [
                {"slot": "11:30 - 12:30", "reason": "Giờ nghỉ trưa — lượt xem trọn video & tương tác bình luận cao"},
                {"slot": "19:45 - 20:45", "reason": "Giờ vàng lướt TikTok, IG Reels & FB Reels buổi tối"},
                {"slot": "21:30 - 22:45", "reason": "Khung giờ phim ngắn chữa lành, tâm sự đêm & YouTube Shorts"},
            ],
        }

    async def generate_distinct_platform_metadata(
        self,
        project_id: str,
        title: str,
        hook_text: str,
        twist_text: str,
        golden_quote: str,
        hashtags: List[str],
        video_style: str = "real_cinema",
    ) -> Dict[str, Any]:
        """Uses Gemini 3.1 to generate 3 genuinely distinct anti-duplicate metadata packages (YT Shorts / TikTok / IG Reels)."""
        from app.services.llm_service import llm_service

        prompt = (
            "Từ 1 bộ phim ngắn dưới đây, hãy tạo ĐÚNG 3 bộ Metadata KHÁC BIỆT HOÀN TOÀN (KHÔNG copy giống nhau giữa các sàn) "
            "phù hợp thuật toán từng nền tảng:\n"
            f"- Tiêu đề gốc: {title}\n"
            f"- Hook 3s: {hook_text}\n"
            f"- Twist 180°: {twist_text}\n"
            f"- Kim Cú: {golden_quote}\n\n"
            "YÊU CẦU CHỐNG TRÙNG LẶP:\n"
            "1. `youtube`: Tiêu đề chuẩn SEO tìm kiếm (<= 75 ký tự + #Shorts), mô tả súc tích có điểm nhấn & lời kêu gọi đăng ký, 5 hashtags riêng YT.\n"
            "2. `tiktok`: Tiêu đề ngắn gây tò mò cực mạnh, caption 2 dòng kèm câu hỏi khơi tranh luận kéo comment, 5 hashtags FYP TikTok VN.\n"
            "3. `instagram`: Tiêu đề giàu chất thơ/thẩm mỹ, caption tản văn ngắn ngắt dòng tinh tế kêu gọi bấm Lưu (Save), 5 hashtags Reels.\n"
            "Trả về JSON:\n"
            "{\"youtube\": {\"title\": \"...\", \"description\": \"...\", \"hashtags\": [\"#Shorts\", ...]}, "
            "\"tiktok\": {\"title\": \"...\", \"caption\": \"...\", \"hashtags\": [\"#xuhuong\", ...]}, "
            "\"instagram\": {\"title\": \"...\", \"caption\": \"...\", \"hashtags\": [\"#reelsvn\", ...]}}"
        )
        generated: Optional[Dict[str, Any]] = None
        try:
            res = await llm_service._call_smart_json(
                "Bạn là chuyên gia tối ưu thuật toán đa nền tảng (YouTube Shorts, TikTok, Instagram Reels).",
                prompt,
                temperature=0.72,
                max_tokens=1400,
            )
            if isinstance(res, dict) and all(isinstance(res.get(k), dict) for k in ("youtube", "tiktok", "instagram")):
                generated = res
        except Exception as exc:
            logger.warning(f"3-platform distinct metadata LLM fallback: {exc}")

        if generated:
            bundle_dir = os.path.join("/tmp/aivideo_storage", "bundles", str(project_id))
            os.makedirs(bundle_dir, exist_ok=True)
            with open(os.path.join(bundle_dir, "platform_metadata.json"), "w", encoding="utf-8") as mf:
                json.dump(generated, mf, ensure_ascii=False, indent=2)

        pack = self.generate_monetization_pack(
            project_id=project_id,
            title=title,
            description=golden_quote or twist_text,
            hashtags=hashtags,
            video_style=video_style,
        )
        return pack["platforms"]


affiliate_service = AffiliateService()
