import asyncio
import logging
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

KNOWN_VN_TICKERS = {
    "VIC", "VHM", "VRE", "VPL", "FPT", "VCB", "BID", "CTG", "TCB", "MBB", "VPB",
    "ACB", "STB", "HDB", "SHB", "LPB", "TPB", "VIB", "MSB", "OCB", "EIB", "NAB",
    "HPG", "HSG", "NKG", "GDA", "SSI", "VND", "VCI", "HCM", "MBS", "SHS", "VIX",
    "FTS", "BSI", "CTS", "MWG", "PNJ", "FRT", "DGW", "PET", "MSN", "VNM", "SAB",
    "MCH", "QNS", "GAS", "PLX", "BSR", "PVD", "PVS", "PVT", "OIL", "POW", "NT2",
    "REE", "PC1", "GEG", "HDG", "GVR", "PHR", "DPR", "DGC", "DCM", "DPM", "BFC",
    "CSV", "LAS", "KDH", "NLG", "NVL", "PDR", "DIG", "DXG", "CEO", "HDC", "TCH",
    "KBC", "IDC", "SZC", "VGC", "BCM", "ITA", "SIP", "NTC", "GMD", "HAH", "VSC",
    "VJC", "HVN", "ACV", "SCS", "CMG", "CTR", "ELC", "ITD", "VGI", "FOX", "FOC",
    "PTB", "VHC", "ANV", "IDI", "FMC", "DBC", "BAF", "HAG", "PAN", "LTG", "TR1",
    "KOS", "BMP", "NTP", "CTD", "HBC", "VCG", "HHV", "LCG", "FCN", "C4G", "KSB",
    "BVH", "MIG", "BMI", "PVI",
}

VN_STOPWORDS_3 = {
    "ANH", "CHO", "CỦA", "NÊN", "HAY", "KHI", "MUA", "BÁN", "GIÁ", "SAO", "VỚI",
    "ĐỢT", "NĂM", "QUÝ", "LÀM", "VID", "NÀY", "CON", "CÁC", "MỘT", "HAI", "BAO",
    "LÂU", "ĐÂU", "TẠO", "ĐÁY", "LÊN", "RƠI", "VÀO", "CÒN", "MỚI", "TỐT", "XẤU",
    "HƠN", "KÉM", "NHƯ", "THẾ", "NÀO", "TẠI", "BỞI", "ĐẾN", "TRỞ", "LẠI", "NỮA",
    "VẪN", "ĐANG", "SẮP", "CÓ", "KHÔNG", "THE", "AND", "FOR", "USD", "VND", "FED",
    "GDP", "CPI", "FDI", "ODA", "ROE", "ROA", "EPS", "NIM", "NPL", "CASA",
}


@dataclass
class MarketResearchResult:
    is_pasted_script: bool
    ticker: Optional[str] = None
    summary_context: str = ""
    recent_prices: List[float] = field(default_factory=list)
    ohlcv_candles: List[Dict[str, Any]] = field(default_factory=list)
    news_items: List[Dict[str, str]] = field(default_factory=list)


class MarketResearchService:
    """Fetches real Vietnam stock OHLCV candlesticks (VNDirect dchart) and financial press headlines."""

    USER_AGENT = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )

    def is_pasted_script(self, text: str) -> bool:
        clean = text.strip()
        non_empty_lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
        return len(clean) >= 320 or len(non_empty_lines) >= 4

    def extract_ticker(self, text: str) -> Optional[str]:
        upper = text.upper()
        if re.search(r"\bVN[-\s]?INDEX\b|\bVNINDEX\b", upper):
            return "VNINDEX"

        tokens = re.findall(r"\b[A-Z0-9]{3}\b", upper)
        for tok in tokens:
            if tok in KNOWN_VN_TICKERS:
                return tok

        orig_upper_tokens = re.findall(r"\b[A-Z]{3}\b", text)
        for tok in orig_upper_tokens:
            if tok not in VN_STOPWORDS_3:
                return tok

        return None

    def _compute_rsi(self, closes: List[float], period: int = 14) -> Optional[float]:
        if len(closes) < period + 1:
            return None
        deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
        recent = deltas[-period:]
        gains = sum(d for d in recent if d > 0) / period
        losses = sum(-d for d in recent if d < 0) / period
        if losses == 0:
            return 100.0
        rs = gains / losses
        return round(100.0 - (100.0 / (1.0 + rs)), 1)

    async def _fetch_dchart_ohlcv(
        self, client: httpx.AsyncClient, ticker: str
    ) -> tuple[str, List[float], List[Dict[str, Any]]]:
        """Fetches real daily OHLCV candles from VNDirect dchart API."""
        now_ts = int(time.time()) + 86400 * 5
        from_ts = now_ts - 86400 * 400
        url = (
            f"https://dchart-api.vndirect.com.vn/dchart/history"
            f"?resolution=D&symbol={urllib.parse.quote(ticker)}&from={from_ts}&to={now_ts}"
        )
        headers = {
            "User-Agent": self.USER_AGENT,
            "Accept": "*/*",
            "Origin": "https://dchart.vndirect.com.vn",
            "Referer": "https://dchart.vndirect.com.vn/",
        }
        try:
            resp = await client.get(url, headers=headers, timeout=6.0)
            if resp.status_code != 200:
                return "", [], []
            data = resp.json()
            closes = [float(x) for x in data.get("c", [])]
            opens = [float(x) for x in data.get("o", [])]
            highs = [float(x) for x in data.get("h", [])]
            lows = [float(x) for x in data.get("l", [])]
            vols = [float(x) for x in data.get("v", [])]
            timestamps = [int(x) for x in data.get("t", [])]

            n = min(len(closes), len(opens), len(highs), len(lows), len(vols), len(timestamps))
            if n < 15:
                return "", [], []

            candles_all: List[Dict[str, Any]] = []
            for i in range(n):
                ma20_i = sum(closes[max(0, i - 19) : i + 1]) / len(closes[max(0, i - 19) : i + 1])
                ma200_i = sum(closes[max(0, i - 199) : i + 1]) / len(closes[max(0, i - 199) : i + 1])
                dt_str = datetime.fromtimestamp(timestamps[i], tz=timezone.utc).strftime("%d/%m")
                candles_all.append({
                    "date": dt_str,
                    "open": round(opens[i], 2),
                    "high": round(highs[i], 2),
                    "low": round(lows[i], 2),
                    "close": round(closes[i], 2),
                    "volume": int(vols[i]),
                    "ma20": round(ma20_i, 2),
                    "ma200": round(ma200_i, 2),
                })

            last_c = closes[-1]
            prev_c = closes[-2] if n >= 2 else last_c
            chg_1d = round(((last_c - prev_c) / prev_c) * 100, 2) if prev_c else 0.0
            high_1y = max(highs[-250:])
            low_1y = min(lows[-250:])
            drawdown = round(((last_c - high_1y) / high_1y) * 100, 1) if high_1y else 0.0
            ma20_now = candles_all[-1]["ma20"]
            ma200_now = candles_all[-1]["ma200"]
            rsi14 = self._compute_rsi(closes, 14)

            avg_vol_20 = int(sum(vols[-20:]) / min(20, n))
            last_vol = int(vols[-1])
            vol_ratio = round(last_vol / avg_vol_20, 2) if avg_vol_20 > 0 else 1.0

            unit = "điểm" if ticker == "VNINDEX" else "nghìn đồng/cp"
            # Estimate matched value in tỷ đồng for individual stocks (price in nghìn * vol / 1e6)
            est_val_ty = round((last_c * 1000.0 * last_vol) / 1e9, 1) if ticker != "VNINDEX" else 0.0

            summary_lines = [
                f"- Thị giá / Điểm số mới nhất ({candles_all[-1]['date']}): {last_c} {unit} ({chg_1d:+.2f}% phiên gần nhất).",
                f"- Biên độ 52 tuần: Đỉnh {high_1y} {unit} | Đáy {low_1y} {unit} | Hiện cách đỉnh {drawdown}%.",
                f"- Chỉ báo kỹ thuật thực tế: MA20 = {ma20_now}, MA200 = {ma200_now}" + (f", RSI(14) = {rsi14}." if rsi14 else "."),
                f"- Khối lượng khớp lệnh phiên gần nhất: {last_vol:,} cp (gấp {vol_ratio}x trung bình 20 phiên = {avg_vol_20:,} cp)"
                + (f", giá trị khớp ước tính ~{est_val_ty:,.1f} tỷ đồng." if est_val_ty > 0 else "."),
            ]

            tail_60 = closes[-60:] if n >= 60 else closes
            step = max(1, len(tail_60) // 10)
            sampled = [round(tail_60[i], 2) for i in range(0, len(tail_60), step)][:10]
            if sampled[-1] != round(last_c, 2):
                sampled[-1] = round(last_c, 2)

            return "\n".join(summary_lines), sampled, candles_all[-38:]
        except Exception as exc:
            logger.warning(f"VNDirect dchart OHLCV fetch skipped for {ticker}: {exc}")
            return "", [], []

    async def _fetch_vietnam_finance_news(
        self, client: httpx.AsyncClient, query: str
    ) -> tuple[str, List[Dict[str, str]]]:
        search_q = f"{query} chứng khoán Việt Nam"
        rss_url = (
            f"https://news.google.com/rss/search?q={urllib.parse.quote(search_q)}"
            "&hl=vi&gl=VN&ceid=VN:vi"
        )
        headers = {"User-Agent": self.USER_AGENT}
        try:
            resp = await client.get(rss_url, headers=headers, timeout=5.0)
            if resp.status_code != 200:
                return "", []
            root = ET.fromstring(resp.text)
            headlines: List[str] = []
            structured_news: List[Dict[str, str]] = []
            for item in root.findall(".//item")[:7]:
                title_el = item.find("title")
                pub_el = item.find("pubDate")
                source_el = item.find("source")
                if title_el is not None and title_el.text:
                    raw_title = title_el.text.strip()
                    # Split "Headline - SourceName"
                    parts = raw_title.rsplit(" - ", 1)
                    clean_headline = parts[0].strip()
                    src_name = (
                        source_el.text.strip()
                        if (source_el is not None and source_el.text)
                        else (parts[1].strip() if len(parts) > 1 else "Báo Tài Chính")
                    )
                    pub_short = (pub_el.text[:16] if pub_el is not None and pub_el.text else "").strip()
                    headlines.append(f"- [{src_name} | {pub_short}] {clean_headline}")
                    structured_news.append({
                        "title": clean_headline,
                        "source": src_name.upper(),
                        "pub_date": pub_short,
                    })
            return "\n".join(headlines), structured_news
        except Exception as exc:
            logger.debug(f"Google News RSS lookup skipped: {exc}")
            return "", []

    async def gather_context(self, user_input: str) -> MarketResearchResult:
        clean_input = user_input.strip()
        ticker = self.extract_ticker(clean_input)
        target_ticker = ticker or "VNINDEX"
        news_query = f"cổ phiếu {ticker}" if ticker and ticker != "VNINDEX" else clean_input

        # Always fetch real OHLCV candles & press items (even for pasted scripts!) so charts use real candles!
        async with httpx.AsyncClient(follow_redirects=True) as client:
            (dchart_info, chart_pts, candles), (news_info, news_items) = await asyncio.gather(
                self._fetch_dchart_ohlcv(client, target_ticker),
                self._fetch_vietnam_finance_news(client, news_query),
            )

        if self.is_pasted_script(clean_input):
            extra = f"\n\n[DỮ LIỆU ĐỒ THỊ THAM CHIẾU ({target_ticker})]:\n{dchart_info}" if dchart_info else ""
            return MarketResearchResult(
                is_pasted_script=True,
                ticker=ticker,
                summary_context=clean_input + extra,
                recent_prices=chart_pts,
                ohlcv_candles=candles,
                news_items=news_items,
            )

        sections: List[str] = [f"CHỦ ĐỀ / MÃ TRỌNG TÂM: {clean_input} (Mã tham chiếu: {target_ticker})"]
        if dchart_info:
            sections.append("DỮ LIỆU NẾN OHLCV & KỸ THUẬT THỰC TẾ MỚI NHẤT:\n" + dchart_info)
        if news_info:
            sections.append("TIN TỨC BÁO CHÍ TÀI CHÍNH MỚI NHẤT:\n" + news_info)

        return MarketResearchResult(
            is_pasted_script=False,
            ticker=ticker,
            summary_context="\n\n".join(sections),
            recent_prices=chart_pts,
            ohlcv_candles=candles,
            news_items=news_items,
        )


market_research_service = MarketResearchService()
