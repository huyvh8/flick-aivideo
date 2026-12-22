import pytest
from app.services.market_research_service import MarketResearchService


def test_detects_pasted_long_script():
    svc = MarketResearchService()
    long_script = """
    VN-Index đang đi ngang quanh mốc 1.280 điểm suốt 3 tuần qua nhưng thanh khoản tụt xuống dưới 13.000 tỷ mỗi phiên.
    Nhóm ngân hàng chiếm hơn 35% vốn hóa giữ nhịp chỉ số, trong khi 65% cổ phiếu midcap đã gãy đường MA200.
    Tỷ giá USD/VND và lợi suất trái phiếu Mỹ 10 năm vẫn neo cao trên 4,4%, khiến khối ngoại bán ròng hơn 2.500 tỷ đồng.
    Nhà đầu tư cá nhân đang căng cứng margin ở vùng đỉnh lịch sử trên 200.000 tỷ đồng.
    """
    assert svc.is_pasted_script(long_script) is True


def test_detects_short_topic_and_extracts_ticker():
    svc = MarketResearchService()
    assert svc.is_pasted_script("Cổ phiếu FPT có nên bắt đáy lúc này?") is False
    assert svc.extract_ticker("Cổ phiếu FPT có nên bắt đáy lúc này?") == "FPT"
    assert svc.extract_ticker("Phân tích mã VIC và họ Vingroup") == "VIC"
    assert svc.extract_ticker("Thị trường chứng khoán VN-Index tuần này") == "VNINDEX"
    assert svc.extract_ticker("Cho anh hỏi giá vàng và lãi suất") is None


@pytest.mark.asyncio
async def test_gather_context_for_pasted_script_skips_network():
    svc = MarketResearchService()
    script_text = (
        "Dòng 1: Thanh khoản HOSE giảm mạnh về 12.000 tỷ đồng.\n"
        "Dòng 2: Dư nợ margin toàn thị trường lập kỷ lục 210.000 tỷ đồng.\n"
        "Dòng 3: Cổ phiếu FPT đang giao dịch ở mức P/E 24 lần.\n"
        "Dòng 4: Khối ngoại rút ròng liên tiếp 10 phiên gần nhất."
    )
    res = await svc.gather_context(script_text)
    assert res.is_pasted_script is True
    assert res.ticker == "FPT"
    assert "12.000 tỷ" in res.summary_context
