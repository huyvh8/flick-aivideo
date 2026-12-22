import json
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

# Proven Chinese Douyin / Zhihu Salt-Selection (盐选) / Bilibili / Xiaohongshu Story Blueprints
STORY_BLUEPRINTS: Dict[str, Dict[str, str]] = {
    "douyin_twist": {
        "label": "Lật Kèo Cảm Xúc (Douyin / Zhihu 1M+)",
        "cn_origin": "抖音百万催泪反转 • 刀后见糖",
        "structure": (
            "Act 1 (Sc 1): Shocking/infuriating concrete contradiction in 1st person. "
            "Act 2 (Sc 2-4): Misdirection building anger or heartbreak around ONE recurring physical prop. "
            "Act 3 (Sc 5-6): 180-degree Twist — what seemed cold/selfish was actually silent sacrifice or hidden truth. "
            "Act 4 (Sc 7-8): Gut-punch emotional realization + unforgettable Vietnamese Golden Quote (金句)."
        ),
    },
    "zhihu_awakening": {
        "label": "Tỉnh Ngộ Nhân Sinh & Tâm Lý (Zhihu 100K+)",
        "cn_origin": "知乎高赞 • 人性清醒",
        "structure": (
            "Act 1 (Sc 1): Brutal counter-intuitive human-nature truth or concrete workplace/family dilemma. "
            "Act 2 (Sc 2-4): Vivid real-life parable with named characters & sharp dialogue exposing hidden human motives. "
            "Act 3 (Sc 5-6): The sharp awakening moment that flips the naive worldview upside down. "
            "Act 4 (Sc 7-8): Razor-sharp closing wisdom (Kim Cú) viewers screenshot & save."
        ),
    },
    "ghibli_fable": {
        "label": "Cổ Tích Người Lớn & Ngụ Ngôn (Bilibili / Ghibli)",
        "cn_origin": "B站高分治愈动画 • 奇幻寓言",
        "structure": (
            "Act 1 (Sc 1): Uncanny magical-realist premise with one strict rule (e.g. Memory Pawnshop, Unsent Letter Station). "
            "Act 2 (Sc 2-4): A quiet visitor arrives with an unexpected request and a treasured physical keepsake. "
            "Act 3 (Sc 5-6): The POV / time-loop twist reveals who the visitor or shopkeeper truly is. "
            "Act 4 (Sc 7-8): Warm golden dawn resolution + poetic line that lingers for hours."
        ),
    },
    "dark_biz_story": {
        "label": "Thương Trường & Bản Chất Lòng Người (Douyin Kinh Doanh)",
        "cn_origin": "抖音高认知商战 • 人性博弈",
        "structure": (
            "Act 1 (Sc 1): A veteran boss or streetwise merchant makes a seemingly foolish money move. "
            "Act 2 (Sc 2-4): Bystanders laugh or employees misunderstand while a quiet test unfolds. "
            "Act 3 (Sc 5-6): The veteran reveals the 3-step human-nature calculation behind that move. "
            "Act 4 (Sc 7-8): Sharp business & life principle that elevates the viewer's perspective."
        ),
    },
    "real_review_story": {
        "label": "Storytelling Chia Sẻ Thật (Tiểu Hồng Thư)",
        "cn_origin": "小红书真实痛点反转",
        "structure": (
            "Act 1 (Sc 1): Relatable everyday embarrassment or frustrating small problem (NEVER an ad intro). "
            "Act 2 (Sc 2-4): Wasting money on cheap gimmicks until discovering one smart practical detail. "
            "Act 3 (Sc 5-6): Honest before/after turning point with tactile real-world nuance. "
            "Act 4 (Sc 7-8): Warm friend-to-friend closing + subtle natural 'IN4' invite."
        ),
    },
}

# Curated Vault of 15 High-Depth Million-View Chinese Viral Story Concepts (Transcreated for Vietnamese Audience)
CHINESE_VIRAL_VAULT: List[Dict[str, Any]] = [
    {
        "id": "cn_twist_01",
        "source_badge": "Douyin 2.8M Likes • Lật Kèo Tình Thân",
        "blueprint": "douyin_twist",
        "recommended_style": "real_cinema",
        "title": "Người bố keo kiệt nhất xóm và cuốn sổ tiết kiệm trước cổng bệnh viện",
        "hook_3s": "Bố tôi nổi tiếng keo kiệt nhất con hẻm, đôi dép mòn vẹt 4 năm không chịu thay, vậy mà chiều nay tôi bắt gặp ông rút sạch sổ tiết kiệm đưa cho một người đàn ông lạ.",
        "concrete_prop": "tờ giấy biên nhận gấp tư trong túi áo sơ mi cũ sờn",
        "twist_summary": "Người đàn ông kia chính là chủ xưởng nơi tôi từng làm vỡ lô hàng 80 triệu năm mới ra trường — bố đã âm thầm trả góp suốt 3 năm để tôi không bị kiện và vẫn giữ trọn danh dự.",
        "golden_quote": "Có những người cả đời không biết nói một câu thương con, chỉ biết lặng lẽ gánh hết phần gió bão phía sau lưng.",
        "topic_prompt": (
            "Kịch bản phim ngắn lật kèo cảm xúc theo cấu trúc Douyin triệu view: "
            "Nhân vật 'tôi' luôn xấu hổ và giận người bố keo kiệt đến mức mặc áo sờn cổ, ăn cơm với đậu phụ mỗi ngày. "
            "Một chiều mưa, 'tôi' tình cờ thấy bố rút hết tiền tiết kiệm trong ngân hàng dúi vào tay một người đàn ông lạ mặt trước cổng xưởng. "
            "Tôi lao tới chất vấn vì tưởng ông bị lừa hoặc giấu giếm chuyện mờ ám. "
            "Cú lật kèo 180 độ: tờ biên nhận gấp tư rơi ra — hóa ra 3 năm trước khi tôi mới đi làm lỡ gây thiệt hại lớn bị dọa kiện, chính bố đã quỳ xuống xin người ta đừng báo cho tôi biết, rồi còng lưng làm thêm đêm và ăn uống kham khổ suốt 3 năm để trả nợ thay con."
        ),
    },
    {
        "id": "cn_ghibli_01",
        "source_badge": "Bilibili 4.1M Views • Hoạt Hình Chữa Lành",
        "blueprint": "ghibli_fable",
        "recommended_style": "ghibli_2d",
        "title": "Tiệm cầm đồ thời gian bên ga tàu sương mù và cuộc gọi về năm 22 tuổi",
        "hook_3s": "Cuối ga tàu cũ có một tiệm cầm đồ kỳ lạ: không nhận vàng bạc, chỉ đổi đúng một năm ký ức hạnh phúc lấy ba phút gọi điện về quá khứ.",
        "concrete_prop": "chiếc điện thoại quay số bằng đồng cũ và tờ vé tàu phai mực",
        "twist_summary": "Người đàn ông tóc bạc bước vào tiệm không gọi cho người yêu cũ hay để mua vé số — ông gọi cho chính mình năm 22 tuổi đúng tối cãi nhau bỏ nhà đi, chỉ để nói một câu: 'Đừng đóng sầm cửa, quay lại ăn nốt bát canh mẹ nấu đi.' Chủ tiệm mỉm cười vì ông chính là người giữ những cuộc gọi chưa từng kịp nói.",
        "golden_quote": "Thứ đắt giá nhất đời người chưa từng là điều ta đánh mất, mà là lời xin lỗi ta cứ hẹn để ngày mai.",
        "topic_prompt": (
            "Hoạt hình Ghibli cổ tích người lớn kiểu Bilibili 4 triệu view: "
            "Tiệm cầm đồ thời gian cuối ga tàu sương mù chỉ đổi 1 năm ký ức lấy 3 phút gọi điện về quá khứ qua chiếc điện thoại đồng cổ. "
            "Một vị khách trung niên mệt mỏi bước vào. Cô chủ tiệm trẻ tưởng ông sẽ gọi về mua đất, sửa sai sự nghiệp hay tìm lại mối tình đầu. "
            "Cú lật kèo nghẹn ngào: đầu dây bên kia vang lên giọng một chàng trai 22 tuổi đang giận dữ chuẩn bị bỏ nhà lên thành phố sau trận cãi vã. "
            "Ông không dặn mua cổ phiếu, chỉ nghẹn giọng bảo: 'Cậu quay lại ăn nốt bát canh trên bàn đi, đừng để 15 năm sau mới biết đó là bữa cơm nóng cuối cùng mẹ nấu.'"
        ),
    },
    {
        "id": "cn_zhihu_01",
        "source_badge": "Zhihu 210K Upvotes • Tỉnh Ngộ Nhân Sinh",
        "blueprint": "zhihu_awakening",
        "recommended_style": "real_cinema",
        "title": "Hiệu ứng con cua trong giỏ: Vì sao người thân quen hay cản bước bạn nhất?",
        "hook_3s": "Có một thí nghiệm tàn nhẫn của ngư dân: bỏ một con cua vào xô thì phải đậy nắp, nhưng bỏ cả chục con vào cùng một xô thì chẳng bao giờ cần nắp đậy.",
        "concrete_prop": "chiếc xô nước biển không nắp và bản kế hoạch bị gạch xóa",
        "twist_summary": "Mỗi khi một con cua sắp bò tới miệng xô, chính những con cua ở dưới sẽ dùng càng kéo tuột nó xuống. Ngoài đời cũng vậy: người lạ chẳng hơi đâu chế giễu ước mơ của bạn — người hay khuyên bạn 'ổn định đi, đừng mơ mộng' lại thường là những người sợ nhìn thấy bạn rời khỏi chiếc xô chung.",
        "golden_quote": "Đừng cố giải thích bầu trời rộng thế nào với những người chỉ quen nhìn qua miệng giếng.",
        "topic_prompt": (
            "Phim ngắn tỉnh ngộ nhân sinh kiểu Zhihu cao điểm: "
            "Mở đầu bằng hình ảnh thực tế chiếc xô cua không cần nắp đậy của ngư dân. "
            "Nối sang câu chuyện một người trẻ muốn nghỉ công việc lương thấp tù túng để học kỹ năng mới: người phản đối gắt gao nhất không phải sếp hay đối thủ, mà là đám bạn nhậu cũ và họ hàng cười nhạo 'làm màu'. "
            "Cú lật nhận thức sắc lẹm: họ không hẳn xấu bụng, chỉ là nếu bạn bước lên một tầng cao mới, sự thành công của bạn sẽ vô tình trở thành tấm gương soi thẳng vào nỗi sợ hãi và sự an phận của chính họ."
        ),
    },
    {
        "id": "cn_ghibli_02",
        "source_badge": "Douyin 3.5M Likes • Đảo Góc Nhìn Đẫm Nước Mắt",
        "blueprint": "ghibli_fable",
        "recommended_style": "ghibli_2d",
        "title": "Con chó hoang cứ bám theo cô gái tăng ca mỗi đêm lúc 11 giờ",
        "hook_3s": "Suốt hai tháng trời, cứ 11 giờ đêm bước ra khỏi ga tàu điện, cô gái lại phát bực vì một con chó vàng cụt tai cứ lầm lũi đi sau lưng mình, đuổi thế nào cũng không đi.",
        "concrete_prop": "chiếc vòng cổ vải đỏ đã bạc màu và ổ bánh mì thừa",
        "twist_summary": "Một đêm mưa mất điện trong con ngõ vắng, có bóng người lạ tiến sát từ phía sau — con chó gầy gò lao ra chắn trước mặt sủa vang đến khản giọng rồi bị đá văng vào lề. Khi cô ôm nó tới phòng thú y, bác sĩ gỡ chiếc thẻ đồng kẹt dưới vòng vải đỏ: đó chính là con cún nhà cũ cô gửi ở quê 6 năm trước đã đi lạc.",
        "golden_quote": "Thế giới này có hàng vạn người lướt qua ta lúc rực rỡ, nhưng chỉ có kẻ thật lòng mới nhận ra bóng lưng ta giữa đêm mưa.",
        "topic_prompt": (
            "Hoạt hình vẽ tay Ghibli lật kèo kiểu Douyin 3.5 triệu tim (đảo góc nhìn): "
            "Một cô nhân viên văn phòng trẻ mệt mỏi luôn khó chịu vì con chó vàng gầy gò cụt tai cứ bám theo cô suốt đoạn đường tối từ ga tàu về phòng trọ lúc 11 giờ đêm. Cô nhiều lần xua đuổi nó. "
            "Một tối mưa to mất đèn đường, có kẻ khả nghi bám sát sau lưng cô. Con chó nhỏ lao thẳng ra chắn trước mặt sủa dữ dội bảo vệ cô rồi bị thương. "
            "Cú lật kèo: dưới ánh đèn vàng phòng khám, cô lật chiếc vòng vải đỏ bạc màu trên cổ nó và chết lặng thấy dòng tên khắc tay bằng nét chữ nguệch ngoạc của chính mình 6 năm trước."
        ),
    },
    {
        "id": "cn_biz_01",
        "source_badge": "Douyin 1.9M Likes • Tư Duy Thương Trường",
        "blueprint": "dark_biz_story",
        "recommended_style": "docu_cinema",
        "title": "Bát phở 40 nghìn và cách ông chủ già nhìn thấu nhân phẩm trong 3 phút",
        "hook_3s": "Ông chủ chuỗi nhà hàng trăm tỷ tuyển giám đốc điều hành không hỏi bằng cấp, ông chỉ mời ba ứng viên xuất sắc nhất đi ăn một bát phở 40 nghìn ngoài vỉa hè.",
        "concrete_prop": "tờ tiền thối thừa 50 nghìn đặt cạnh hộp đũa",
        "twist_summary": "Người thứ nhất chê quán bẩn để thể hiện đẳng cấp; người thứ hai nịnh ông chủ hết lời; chỉ duy nhất người thứ ba lặng lẽ trả lại tờ 50 nghìn bà chủ quán thối nhầm và nhắc ông chủ giữ vệ sinh tay. Ông chủ chọn ngay người thứ ba vì: cách một người đối xử với người yếu thế hơn mình lúc không có lợi ích chính là trần nhân phẩm của họ.",
        "golden_quote": "Tài năng quyết định bạn đi nhanh bao xa, nhưng cách bạn đối xử với người không mang lại lợi ích cho mình mới quyết định bạn đứng vững bao lâu.",
        "topic_prompt": (
            "Phim ngắn điện ảnh thương trường & nhìn người kiểu Douyin triệu view: "
            "Một ông chủ tập đoàn lớn mời 3 ứng viên sáng giá cho ghế Giám đốc đi ăn sáng ở quán phở bình dân. "
            "Cả 3 tưởng đây chỉ là bữa ăn xã giao: người thứ nhất khoe bằng MBA nhưng gắt gỏng với cô phục vụ; người thứ hai chỉ lo rót trà lấy lòng sếp; người thứ ba bình thản ăn, lịch sự cảm ơn và trả lại tờ tiền bà chủ quán lỡ thối thừa 50 nghìn. "
            "Cú lật kèo: thực chất bà chủ quán là người quen của ông chủ cố tình thử lòng. Ông chủ nói thẳng lý do chọn người thứ ba — trong kinh doanh, kẻ khinh người yếu sẽ sẵn sàng bán đứng đối tác khi thời thế đổi chiều."
        ),
    },
    {
        "id": "cn_twist_02",
        "source_badge": "Zhihu 150K Upvotes • Ngược Đời Gây Ám Ảnh",
        "blueprint": "douyin_twist",
        "recommended_style": "real_cinema",
        "title": "Mười năm không về ăn Tết và tờ lịch treo tường dừng ở tháng Chạp",
        "hook_3s": "Suốt 5 năm lên thành phố lập nghiệp, tôi chỉ gọi về nhà đúng hai lần mỗi năm vì nghĩ mẹ quá rảnh rỗi nên lúc nào cũng hỏi những câu vụn vặt phiền phức.",
        "concrete_prop": "tờ lịch giấy đỏ khoanh tròn ngày 28 Tết và hũ dưa hành mốc trắng",
        "twist_summary": "Hôm bất ngờ về sớm không báo trước, tôi thấy mẹ ngồi một mình trong bếp tập bấm từng phím trên chiếc điện thoại cũ — trên màn hình là 47 tin nhắn nháp mẹ viết sẵn rồi lại xóa đi vì sợ làm phiền lúc tôi đang họp.",
        "golden_quote": "Sự bận rộn của tuổi trẻ có thể hẹn lại ngày mai, nhưng tuổi già của bố mẹ thì không bao giờ biết chờ đợi.",
        "topic_prompt": (
            "Phim ngắn tâm lý đời thực chạm sâu kiểu Zhihu / Douyin: "
            "Nhân vật 'tôi' luôn gắt gỏng mỗi khi mẹ gọi điện hỏi 'con ăn cơm chưa, trời lạnh nhớ mặc áo', coi đó là sự phiền toái vì mình đang bận họp hành ở thành phố. "
            "Một tối muộn về quê đột xuất không báo trước, 'tôi' cầm chiếc điện thoại cũ của mẹ đem đi sạc giúp. "
            "Cú lật kèo làm người xem lặng đi: mở mục ghi chú thấy hàng chục dòng tin nhắn nháp mẹ gõ sai chính tả ghi 'Con mệt không, cuối tuần rảnh gọi mẹ nhé' nhưng đều dừng lại ở chữ 'Đã lưu nháp' vì mẹ sợ làm phiền con."
        ),
    },
    {
        "id": "cn_ghibli_03",
        "source_badge": "Bilibili 2.9M Views • Hoạt Hình Triết Lý",
        "blueprint": "ghibli_fable",
        "recommended_style": "ghibli_2d",
        "title": "Người thợ sửa đồng hồ ở thị trấn nơi mọi người đều sợ già đi",
        "hook_3s": "Ở thị trấn nọ có một người thợ sửa đồng hồ kỳ lạ: anh nhận làm dừng kim đồng hồ miễn phí cho bất cứ ai muốn giữ mãi khoảnh khắc đẹp nhất đời mình.",
        "concrete_prop": "chiếc đồng hồ quả quýt bằng đồng bị kẹt ở 5 giờ chiều",
        "twist_summary": "Chàng họa sĩ trẻ xin dừng thời gian ở buổi chiều nắng đẹp nhất bên người thương. Ban đầu tất cả thật hoàn hảo — nhưng sau 100 ngày nắng không tắt, hoa không tàn cũng chẳng bao giờ nở thêm nụ mới, nụ cười của người thương đóng băng vô hồn. Anh mới bật khóc xin người thợ cho kim đồng hồ chạy lại.",
        "golden_quote": "Hoa đẹp vì hoa sẽ tàn, và tuổi trẻ quý giá chính vì nó không bao giờ quay lại lần thứ hai.",
        "topic_prompt": (
            "Hoạt hình vẽ tay Ghibli triết lý sâu sắc kiểu Bilibili triệu view: "
            "Một người thợ sửa đồng hồ già trên ngọn đồi có phép màu làm thời gian đứng yên theo ý khách hàng. "
            "Cậu họa sĩ trẻ mang chiếc đồng hồ quả quýt tới xin khóa chặt mãi buổi chiều hoàng hôn rực rỡ nhất. "
            "Khúc đầu tưởng như thiên đường: mặt trời mãi đỏ rực, gió mãi êm. "
            "Cú lật kèo rợn người mà thấm thía: khi không có ngày mai, không còn cơn mưa, cũng chẳng còn cuộc gặp gỡ mới — mọi thứ biến thành bức tranh chết. Cậu chạy lên đồi xin thả kim đồng hồ chạy tiếp, chấp nhận cả vết xước để được thực sự sống."
        ),
    },
    {
        "id": "cn_zhihu_02",
        "source_badge": "Xiaohongshu 180K Saves • Bản Chất Lòng Người",
        "blueprint": "zhihu_awakening",
        "recommended_style": "real_cinema",
        "title": "Quy luật 100 bát cơm: Tại sao giúp người ta 99 lần vẫn bị oán ở lần thứ 100?",
        "hook_3s": "Cho một người đói một bát gạo, họ coi bạn là ân nhân cả đời. Nhưng cho họ một tấn gạo miễn phí, ngày bạn ngừng cho, họ sẽ coi bạn là kẻ thù.",
        "concrete_prop": "cuốn sổ ghi nợ nhăn nheo và cánh cửa đóng sầm",
        "twist_summary": "Câu chuyện một anh nhân viên hiền lành suốt 2 năm luôn làm giúp việc cho đồng nghiệp không đòi hỏi. Đến đúng hôm anh bị sốt xin nghỉ một buổi từ chối làm thay, cả phòng lại quay sang trách anh 'ích kỷ, thay đổi rồi'. Bản chất lòng người: lòng tốt không có ranh giới sẽ nhanh chóng bị xem là nghĩa vụ.",
        "golden_quote": "Lòng tốt phải có răng nanh — nếu sự tử tế của bạn không đi kèm ranh giới, người ta sẽ chỉ nhớ đúng lần duy nhất bạn nói không.",
        "topic_prompt": (
            "Phim ngắn tỉnh ngộ tâm lý công sở & lòng người kiểu Xiaohongshu / Zhihu 180K lượt lưu: "
            "Mở đầu bằng câu ngạn ngữ sắc lạnh 'Đấu mễ ân, thăng mễ cừu' (cho một bát gạo là ơn, cho một đấu gạo thành thù). "
            "Minh họa qua câu chuyện thật: Nam suốt hai năm luôn nhận làm giúp báo cáo, chạy việc vặt cho đồng nghiệp vì ngại mất lòng. "
            "Đúng hôm mẹ Nam nhập viện, anh từ chối làm hộ một lần duy nhất — ngay lập tức người từng được anh giúp nhiều nhất lại đi nói xấu anh 'kiêu ngạo, sống tính toán'. "
            "Cú tỉnh ngộ: ranh giới không làm bạn trở thành người xấu, ranh giới giúp lòng tốt của bạn giữ được giá trị."
        ),
    },
    {
        "id": "cn_pixar_01",
        "source_badge": "Douyin 2.2M Likes • Hoạt Hình 3D Cảm Động",
        "blueprint": "douyin_twist",
        "recommended_style": "pixar_3d",
        "title": "Chú robot cũ kỹ ngày nào cũng quét sạch một chiếc ghế đá trống trong công viên",
        "hook_3s": "Trong công viên bỏ hoang có một chú robot gỉ sét pin chỉ còn 3%, nhưng suốt bảy năm trời ngày nào nó cũng cố lê ra lau sạch đúng một chiếc ghế đá không ai ngồi.",
        "concrete_prop": "chiếc kẹp tóc hình ngôi sao kẹt dưới khe ghế gỗ",
        "twist_summary": "Mọi người đi ngang tưởng chip nhớ của nó bị lỗi vòng lặp. Cho đến một buổi sáng mùa thu, một cô gái trưởng thành quay lại tìm kỷ vật tuổi thơ, bật khóc khi thấy robot run rẩy chìa ra chiếc kẹp tóc ngôi sao nó giữ suốt 7 năm trước khi màn hình tắt hẳn — lệnh cuối cùng của nó không phải 'dọn rác', mà là 'đợi cô chủ nhỏ quay lại'.",
        "golden_quote": "Cỗ máy không có trái tim, nhưng đôi khi nó lại giữ lời hứa lâu hơn cả con người.",
        "topic_prompt": (
            "Phim hoạt hình 3D Pixar cảm động kiểu Douyin 2.2 triệu tim: "
            "Chú robot dọn dẹp cũ kỹ với vỏ sơn tróc và vạch pin đỏ chót ngày nào cũng chống chọi mưa gió lau sạch một chiếc ghế gỗ duy nhất trong công viên cũ. "
            "Đám trẻ con và người đi đường cười nhạo nó bị hỏng mạch. "
            "Cú lật kèo vỡ òa: một cô gái lớn quay lại công viên sắp giải tỏa, ngồi xuống chiếc ghế gỗ quen thuộc. Chú robot mở khoang ngực gỉ sét, đưa cho cô chiếc kẹp tóc ngôi sao cô đánh rơi năm 8 tuổi, mỉm cười hiện chữ 'Hoàn thành nhiệm vụ' rồi cạn pin."
        ),
    },
    {
        "id": "cn_review_01",
        "source_badge": "Xiaohongshu 95K Saves • Review Kể Chuyện Thật",
        "blueprint": "real_review_story",
        "recommended_style": "affiliate_haul",
        "title": "Bỏ 3 triệu mua đồ decor rườm rà mới hiểu vì sao căn phòng nhỏ vẫn ngột ngạt",
        "hook_3s": "Hồi mới chuyển vào căn phòng 18 mét vuông này, mình tốn gần ba triệu mua đủ thứ đồ trang trí theo mạng, nhưng càng bày nhiều càng thấy mệt mỏi mỗi tối đi làm về.",
        "concrete_prop": "chiếc đèn bàn ánh sáng vàng ấm 2700K và khay gỗ tối giản",
        "twist_summary": "Hóa ra cảm giác chật chội không nằm ở diện tích phòng, mà nằm ở ánh sáng trắng chói gắt và mặt bàn đầy dây điện lộn xộn. Chỉ cần dọn bớt 70% đồ thừa, đổi sang một ánh đèn vàng ấm và hộp giấu dây gọn gàng, căn phòng trọ nhỏ bỗng biến thành nơi chỉ muốn về ngay sau giờ tan tầm.",
        "golden_quote": "Nhà không cần rộng mới thấy dễ thở, chỉ cần bớt đi những thứ không cần thiết để nhường chỗ cho sự gọn gàng.",
        "topic_prompt": (
            "Vlog kể chuyện chia sẻ trải nghiệm không gian sống thật theo công thức Tiểu Hồng Thư (không nói giọng quảng cáo): "
            "Kể thật câu chuyện từng mua sắm bốc đồng theo trend khiến căn phòng trọ 18m2 bừa bộn, đèn tuýp trắng chói khiến tối nào về cũng căng thẳng khó ngủ. "
            "Bước ngoặt: dọn tối giản lại mặt bàn, thay ánh sáng đèn bàn vàng ấm dịu mắt và hộp gom dây điện gọn gàng — chia sẻ cảm giác dễ chịu thực tế mỗi tối đọc sách, cuối video nhắc nhẹ ai cần chỗ mua chiếc đèn và khay gỗ gọn gàng này thì nhắn 'IN4' ở bình luận."
        ),
    },
]


class ViralStorySourceService:
    """Live Chinese Viral Content Harvester (Douyin / Zhihu / Bilibili) + Million-View Story Vault."""

    CACHE_FILE = "/tmp/aivideo_storage/cn_trends_cache.json"
    CACHE_TTL_SECONDS = 900  # 15 minutes polite cache

    def get_blueprints(self) -> Dict[str, Dict[str, str]]:
        return STORY_BLUEPRINTS

    def get_vault_stories(
        self,
        blueprint: Optional[str] = None,
        style: Optional[str] = None,
        limit: int = 12,
    ) -> List[Dict[str, Any]]:
        items = list(CHINESE_VIRAL_VAULT)
        if blueprint and blueprint != "all":
            items = [x for x in items if x.get("blueprint") == blueprint]
        if style and style != "all":
            matched = [x for x in items if x.get("recommended_style") == style]
            if matched:
                items = matched
        return items[:limit]

    def _load_cache(self) -> Optional[Dict[str, Any]]:
        if not os.path.exists(self.CACHE_FILE):
            return None
        try:
            with open(self.CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if time.time() - data.get("fetched_at", 0) <= self.CACHE_TTL_SECONDS:
                return data
        except Exception:
            return None
        return None

    def _save_cache(self, payload: Dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(self.CACHE_FILE), exist_ok=True)
        with open(self.CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    async def fetch_live_chinese_trends(self, force_refresh: bool = False) -> Dict[str, Any]:
        """Pulls live trending topics from Zhihu Hot, Douyin Hot, and Bilibili Popular and adapts top picks into VN."""
        if not force_refresh:
            cached = self._load_cache()
            if cached:
                return cached

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
            )
        }
        raw_items: List[Dict[str, Any]] = []

        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True, headers=headers) as client:
            # 1. Zhihu Hot (rich storytelling & psychology questions)
            try:
                r_zh = await client.get("https://60s.viki.moe/v2/zhihu")
                if r_zh.status_code == 200:
                    for it in (r_zh.json().get("data") or [])[:8]:
                        raw_items.append(
                            {
                                "source": "Zhihu Hot",
                                "cn_title": str(it.get("title", "")).strip(),
                                "cn_detail": str(it.get("detail", ""))[:220].strip(),
                                "heat": str(it.get("hot_value_desc") or "Hot"),
                                "url": str(it.get("link") or ""),
                            }
                        )
            except Exception as exc:
                logger.warning(f"Live Zhihu Hot fetch skipped: {exc}")

            # 2. Douyin Hot (viral emotional & societal trends)
            try:
                r_dy = await client.get("https://60s.viki.moe/v2/douyin")
                if r_dy.status_code == 200:
                    for it in (r_dy.json().get("data") or [])[:8]:
                        hv = it.get("hot_value")
                        heat_txt = f"{round(int(hv)/10000, 1)}万" if str(hv).isdigit() else "Hot"
                        raw_items.append(
                            {
                                "source": "Douyin Hot",
                                "cn_title": str(it.get("title", "")).strip(),
                                "cn_detail": "",
                                "heat": heat_txt,
                                "url": str(it.get("link") or ""),
                            }
                        )
            except Exception as exc:
                logger.warning(f"Live Douyin Hot fetch skipped: {exc}")

            # 3. Bilibili Popular (animation, storytelling & deep essays)
            try:
                r_bl = await client.get("https://api.bilibili.com/x/web-interface/popular?ps=6&pn=1")
                if r_bl.status_code == 200:
                    for it in (r_bl.json().get("data", {}).get("list") or [])[:6]:
                        views = (it.get("stat") or {}).get("view", 0)
                        raw_items.append(
                            {
                                "source": f"Bilibili ({it.get('tname', 'Popular')})",
                                "cn_title": str(it.get("title", "")).strip(),
                                "cn_detail": str(it.get("desc", ""))[:180].strip(),
                                "heat": f"{round(int(views)/10000, 1)}万 views" if views else "Hot",
                                "url": f"https://www.bilibili.com/video/av{it.get('aid', '')}",
                            }
                        )
            except Exception as exc:
                logger.warning(f"Live Bilibili Popular fetch skipped: {exc}")

        adapted_trends = await self._adapt_cn_trends_to_vietnamese_hooks(raw_items)
        result = {
            "fetched_at": int(time.time()),
            "live_count": len(adapted_trends),
            "live_trends": adapted_trends,
            "vault_stories": CHINESE_VIRAL_VAULT,
            "blueprints": STORY_BLUEPRINTS,
        }
        if adapted_trends:
            self._save_cache(result)
        return result

    async def _adapt_cn_trends_to_vietnamese_hooks(self, raw_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Translates & transforms live Chinese trending topics into deep Vietnamese short-film angles."""
        if not raw_items:
            return []
        if not (settings.GEMINI_API_KEY or (settings.CLOUDFLARE_ACCOUNT_ID and settings.CLOUDFLARE_API_TOKEN)):
            return [
                {
                    "id": f"live_{i}",
                    "source_badge": f"{it['source']} • {it['heat']}",
                    "cn_title": it["cn_title"],
                    "vn_title": it["cn_title"],
                    "hook_3s": it["cn_detail"] or it["cn_title"],
                    "recommended_style": "real_cinema",
                    "blueprint": "zhihu_awakening",
                    "topic_prompt": f"Chuyển thể chủ đề đang hot trên {it['source']}: {it['cn_title']} ({it['cn_detail']})",
                    "url": it["url"],
                }
                for i, it in enumerate(raw_items[:8])
            ]

        condensed = [
            {"idx": i, "source": it["source"], "heat": it["heat"], "title": it["cn_title"], "detail": it["cn_detail"][:120]}
            for i, it in enumerate(raw_items[:12])
        ]
        prompt = (
            "Bạn là Giám đốc Nội dung chuyên săn trend Trung Quốc (Douyin, Zhihu, Bilibili) và Việt hóa thành phim ngắn triệu view. "
            "Từ danh sách chủ đề nóng bên Trung dưới đây, hãy chọn ra 6 chủ đề CÓ CHIỀU SÂU TÂM LÝ / XÃ HỘI / CÔNG NGHỆ / CUỘC SỐNG hay nhất (bỏ tin thể thao vụn vặt), "
            "và chuyển thể thành ý tưởng phim ngắn tiếng Việt cực cuốn có Hook 3 giây gây tò mò.\n"
            f"DANH SÁCH NGUỒN TRUNG:\n{json.dumps(condensed, ensure_ascii=False)}\n\n"
            "Trả về STRICT JSON:\n"
            "{\"picks\": [{\"idx\": 0, \"vn_title\": \"Tiêu đề tiếng Việt sâu sắc\", \"hook_3s\": \"Câu mở đầu 3 giây gây sốc hoặc tò mò\", "
            "\"recommended_style\": \"real_cinema hoặc docu_cinema hoặc ghibli_2d\", \"blueprint\": \"zhihu_awakening hoặc douyin_twist hoặc dark_biz_story\", "
            "\"topic_prompt\": \"Mô tả cốt truyện & góc nhìn sắc sảo 2-3 câu tiếng Việt để dựng phim\"}]}"
        )
        from app.services.llm_service import llm_service

        try:
            parsed = await llm_service._call_smart_json(
                "Bạn là Giám đốc Nội dung chuyên Việt hóa trend nóng Trung Quốc thành kịch bản phim ngắn có chiều sâu.",
                prompt,
                temperature=0.6,
                max_tokens=2000,
            )
            if isinstance(parsed, dict):
                picks = parsed.get("picks") or parsed.get("items") or []
                if isinstance(picks, list):
                    out: List[Dict[str, Any]] = []
                    for k, pk in enumerate(picks):
                        if not isinstance(pk, dict):
                            continue
                        try:
                            src_idx = int(pk.get("idx", k))
                        except Exception:
                            src_idx = k
                        src = raw_items[src_idx] if 0 <= src_idx < len(raw_items) else raw_items[k % len(raw_items)]
                        out.append(
                            {
                                "id": f"live_{k}_{int(time.time()) % 10000}",
                                "source_badge": f"{src['source']} • {src['heat']}",
                                "cn_title": src["cn_title"],
                                "vn_title": str(pk.get("vn_title") or src["cn_title"]).strip(),
                                "hook_3s": str(pk.get("hook_3s") or "").strip(),
                                "recommended_style": str(pk.get("recommended_style") or "real_cinema"),
                                "blueprint": str(pk.get("blueprint") or "zhihu_awakening"),
                                "topic_prompt": str(pk.get("topic_prompt") or pk.get("vn_title") or src["cn_title"]).strip(),
                                "url": src["url"],
                            }
                        )
                    if out:
                        return out
        except Exception as exc:
            logger.warning(f"CN trend Vietnamese adaptation fallback ({exc})")

        return [
            {
                "id": f"live_{i}",
                "source_badge": f"{it['source']} • {it['heat']}",
                "cn_title": it["cn_title"],
                "vn_title": it["cn_title"],
                "hook_3s": it["cn_detail"] or it["cn_title"],
                "recommended_style": "real_cinema",
                "blueprint": "zhihu_awakening",
                "topic_prompt": f"Việt hóa phân tích sâu chủ đề hot từ {it['source']}: {it['cn_title']}",
                "url": it["url"],
            }
            for i, it in enumerate(raw_items[:6])
        ]

    async def adapt_external_story_or_url(self, source_input: str) -> Dict[str, Any]:
        """Accepts a Chinese/Vietnamese story URL or raw text and transcreates it into a twist-rich film premise."""
        raw_text = source_input.strip()
        if raw_text.startswith(("http://", "https://")):
            try:
                async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                    if settings.FIRECRAWL_API_KEY:
                        r = await client.post(
                            "https://api.firecrawl.dev/v1/scrape",
                            headers={"Authorization": f"Bearer {settings.FIRECRAWL_API_KEY}"},
                            json={"url": raw_text, "formats": ["markdown"]},
                        )
                        if r.status_code == 200:
                            raw_text = (r.json().get("data", {}).get("markdown") or raw_text)[:4000]
                    else:
                        r = await client.get(raw_text, headers={"User-Agent": "Mozilla/5.0"})
                        cleaned = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", r.text, flags=re.S | re.I)
                        raw_text = re.sub(r"\s+", " ", cleaned).strip()[:4000]
            except Exception as exc:
                logger.warning(f"External URL scrape warning ({exc}); using raw input.")

        from app.services.llm_service import llm_service

        if not (settings.GEMINI_API_KEY or (settings.CLOUDFLARE_ACCOUNT_ID and settings.CLOUDFLARE_API_TOKEN)):
            return {
                "vn_title": raw_text[:80],
                "blueprint": "douyin_twist",
                "recommended_style": "real_cinema",
                "topic_prompt": raw_text[:1200],
            }

        prompt = (
            "Bạn là biên kịch triệu view chuyên chuyển thể nội dung từ Trung Quốc / quốc tế sang phim ngắn tiếng Việt sâu sắc "
            "(KHÔNG dịch thô từng chữ — phải giữ lõi kịch tính, cài vật chứng cụ thể, tạo cú lật kèo 180° và 1 câu Kim Cú đắt giá).\n"
            f"NGUỒN GỐC:\n{raw_text[:2800]}\n\n"
            "Trả về STRICT JSON:\n"
            "{\"vn_title\": \"...\", \"hook_3s\": \"...\", \"concrete_prop\": \"...\", \"twist_summary\": \"...\", "
            "\"golden_quote\": \"...\", \"blueprint\": \"douyin_twist|zhihu_awakening|ghibli_fable|dark_biz_story\", "
            "\"recommended_style\": \"real_cinema|ghibli_2d|pixar_3d|docu_cinema\", \"topic_prompt\": \"Đề cương 3-5 câu tiếng Việt giàu chi tiết để dựng phim\"}"
        )
        parsed = await llm_service._call_smart_json(
            "Bạn là Tổng Biên Kịch chuyên Việt hóa truyện Trung Quốc thành phim ngắn sâu sắc.",
            prompt,
            temperature=0.65,
            max_tokens=1400,
        )
        return parsed or {"vn_title": raw_text[:80], "blueprint": "douyin_twist", "recommended_style": "real_cinema", "topic_prompt": raw_text[:1200]}


viral_story_service = ViralStorySourceService()
