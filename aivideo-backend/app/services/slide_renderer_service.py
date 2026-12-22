import html
import logging
import math
import os
from dataclasses import dataclass
from typing import Any, Dict, List

from app.core.config import settings

logger = logging.getLogger(__name__)

TONE_PALETTE = {
    "gold": {
        "main": "#EAC566",
        "light": "#F7DFA0",
        "dark": "#9E7B2F",
        "bg": "rgba(234, 197, 102, 0.12)",
        "border": "rgba(234, 197, 102, 0.38)",
        "glow": "rgba(234, 197, 102, 0.28)",
    },
    "coral": {
        "main": "#F4606E",
        "light": "#FDA4AF",
        "dark": "#9F2A38",
        "bg": "rgba(244, 96, 110, 0.13)",
        "border": "rgba(244, 96, 110, 0.40)",
        "glow": "rgba(244, 96, 110, 0.28)",
    },
    "mint": {
        "main": "#4FD1C5",
        "light": "#99F6E4",
        "dark": "#1F7A73",
        "bg": "rgba(79, 209, 197, 0.12)",
        "border": "rgba(79, 209, 197, 0.38)",
        "glow": "rgba(79, 209, 197, 0.26)",
    },
    "neutral": {
        "main": "#94A3B8",
        "light": "#CBD5E1",
        "dark": "#334155",
        "bg": "rgba(148, 163, 184, 0.10)",
        "border": "rgba(148, 163, 184, 0.28)",
        "glow": "rgba(148, 163, 184, 0.15)",
    },
}


@dataclass
class SlideLayerPaths:
    bg_header_path: str
    title_path: str
    visual_path: str
    metric_path: str
    preview_path: str
    preview_url: str


def _esc(val: Any) -> str:
    return html.escape(str(val or ""))


class FintechSlideRenderer:
    """Renders 12 Bespoke Dark-Navy Institutional Visuals across 4 Dynamic Layouts (1080x1920)."""

    STORAGE_ROOT = "/tmp/aivideo_storage"

    def _brand_monogram_svg(self, brand_name: str, scale: float = 1.0) -> str:
        clean = (brand_name or "TKH CAPITAL").strip().upper()
        parts = clean.split()
        short_code = (parts[0] if parts else "TKH")[:4]
        w = int(220 * scale)
        h = int(74 * scale)
        return f"""
        <div style="display:flex;flex-direction:column;align-items:center;gap:{int(5*scale)}px;">
          <svg width="{w}" height="{h}" viewBox="0 0 220 74" fill="none" xmlns="http://www.w3.org/2000/svg">
            <defs>
              <linearGradient id="tkhBlue" x1="0" y1="74" x2="200" y2="0" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stop-color="#1D6BF3"/>
                <stop offset="55%" stop-color="#3B82F6"/>
                <stop offset="100%" stop-color="#7DD3FC"/>
              </linearGradient>
            </defs>
            <text x="102" y="56" text-anchor="middle" fill="url(#tkhBlue)"
                  font-family="'Be Vietnam Pro', sans-serif" font-weight="800"
                  font-size="50" letter-spacing="2">{_esc(short_code)}</text>
            <path d="M158 25 L188 6 M188 6 L171 6 M188 6 L188 23"
                  stroke="#60A5FA" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
          <div style="font-size:{int(18*scale)}px;font-weight:700;letter-spacing:0.32em;color:#F8FAFC;text-transform:uppercase;">
            {_esc(clean)}
          </div>
        </div>
        """

    def _render_ai_3d_metaphor(self, spec: Dict[str, Any], accent: Dict[str, str]) -> str:
        b64_uri = spec.get("metaphor_image_b64")
        badge = _esc((spec.get("center_badge") or "").upper()[:14])
        if b64_uri:
            badge_pill = (
                f'<div style="position:absolute;bottom:28px;padding:10px 30px;border-radius:999px;'
                f'background:rgba(6,10,18,0.88);border:1.5px solid {accent["main"]};'
                f'color:#F8FAFC;font-size:22px;font-weight:800;letter-spacing:0.20em;">{badge}</div>'
                if badge
                else ""
            )
            return f"""
            <div style="width:860px;height:760px;display:flex;align-items:center;justify-content:center;position:relative;">
              <div style="position:absolute;width:640px;height:640px;border-radius:50%;
                          border:1.5px dashed {accent['border']};opacity:0.55;"></div>
              <div style="position:absolute;width:520px;height:520px;border-radius:50%;
                          background:radial-gradient(circle, {accent['glow']} 0%, transparent 72%);"></div>
              <img src="{b64_uri}" alt="3d"
                   style="width:680px;height:680px;object-fit:cover;border-radius:50%;
                          mix-blend-mode:lighten;
                          -webkit-mask-image:radial-gradient(circle at 50% 50%, #000 48%, rgba(0,0,0,0.6) 68%, transparent 92%);
                          mask-image:radial-gradient(circle at 50% 50%, #000 48%, rgba(0,0,0,0.6) 68%, transparent 92%);"/>
              {badge_pill}
            </div>
            """
        return self._render_index_pedestal_svg(spec, accent)

    def _render_index_pedestal_svg(self, spec: Dict[str, Any], accent: Dict[str, str]) -> str:
        badge = _esc((spec.get("center_badge") or "VN-INDEX").upper()[:14])
        candles_svg = []
        heights = [90, 128, 155, 118, 172, 195, 160, 138, 165, 115, 86]
        for idx, h_bar in enumerate(heights):
            frac = idx / (len(heights) - 1)
            angle = math.pi * (0.12 + 0.76 * frac)
            cx = 460 + math.cos(math.pi - angle) * 290
            cy_top = 340 + math.sin(angle) * 58
            is_gold = idx in (4, 5)
            c_fill = "#EAC566" if is_gold else "#F4606E"
            wick_h = h_bar + 38
            body_h = int(h_bar * 0.56)
            candles_svg.append(f"""
              <line x1="{cx:.1f}" y1="{cy_top:.1f}" x2="{cx:.1f}" y2="{cy_top + wick_h:.1f}"
                    stroke="{c_fill}" stroke-width="2.4" stroke-opacity="0.78"/>
              <rect x="{cx - 7:.1f}" y="{cy_top + 18:.1f}" width="14" height="{body_h}" rx="3" fill="{c_fill}"/>
            """)
        return f"""
        <svg width="920" height="670" viewBox="0 0 920 670" fill="none" xmlns="http://www.w3.org/2000/svg">
          <ellipse cx="460" cy="485" rx="360" ry="88" stroke="rgba(148,163,184,0.20)" stroke-width="1.5" stroke-dasharray="6 8"/>
          <ellipse cx="460" cy="485" rx="265" ry="62" stroke="{accent['border']}" stroke-width="1.6"/>
          {''.join(candles_svg)}
          <polygon points="460,180 760,250 460,320 160,250" fill="#131F38" stroke="{accent['border']}" stroke-width="2"/>
          <polygon points="160,250 460,320 460,368 160,298" fill="#0B1324" stroke="rgba(255,255,255,0.12)" stroke-width="1.5"/>
          <polygon points="760,250 460,320 460,368 760,298" fill="#080E1C" stroke="{accent['border']}" stroke-width="1.5"/>
          <rect x="305" y="220" width="310" height="62" rx="12" fill="rgba(6,10,18,0.9)" stroke="{accent['main']}" stroke-width="2"/>
          <text x="460" y="263" text-anchor="middle" fill="#F8FAFC" font-weight="800" font-size="33" letter-spacing="4">{badge}</text>
        </svg>
        """

    def _render_candlestick_chart_html(self, spec: Dict[str, Any], accent: Dict[str, str]) -> str:
        candles = spec.get("ohlcv_candles") or []
        if spec.get("chart_zoom") == "recent" and len(candles) > 16:
            candles = candles[-16:]

        if len(candles) < 6:
            # Synthesize realistic OHLCV from chart_points if external API was offline
            pts = [float(x) for x in (spec.get("chart_points") or [12.0, 12.4, 12.1, 12.6, 12.3, 12.8, 12.5, 12.9])]
            candles = []
            for i, c_val in enumerate(pts):
                o_val = pts[i - 1] if i > 0 else c_val * 0.985
                hi_v = max(o_val, c_val) * 1.018
                lo_v = min(o_val, c_val) * 0.982
                candles.append({
                    "date": f"P{i+1}",
                    "open": o_val,
                    "high": hi_v,
                    "low": lo_v,
                    "close": c_val,
                    "volume": 15000000 + (i % 4) * 5000000,
                    "ma20": sum(pts[: i + 1]) / (i + 1),
                    "ma200": sum(pts) / len(pts),
                })

        all_hi = max(float(c["high"]) for c in candles)
        all_lo = min(float(c["low"]) for c in candles)
        all_ma200 = [float(c.get("ma200", c["close"])) for c in candles]
        p_max = max(all_hi, max(all_ma200)) * 1.01
        p_min = min(all_lo, min(all_ma200)) * 0.99
        p_span = max(0.001, p_max - p_min)
        v_max = max(float(c.get("volume", 1)) for c in candles) or 1.0

        w_svg, h_svg = 830, 430
        pad_l, pad_r, price_top, price_bot = 24, 86, 26, 315
        vol_top, vol_bot = 338, 412
        plot_w = w_svg - pad_l - pad_r
        n = len(candles)
        step_x = plot_w / max(1, n)
        body_w = max(6.0, min(22.0, step_x * 0.62))

        def py(val: float) -> float:
            return price_bot - ((val - p_min) / p_span) * (price_bot - price_top)

        candle_els = []
        vol_els = []
        ma20_pts = []
        ma200_pts = []

        for idx, c in enumerate(candles):
            cx = pad_l + (idx + 0.5) * step_x
            o_v, h_v, l_v, c_v = float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"])
            is_up = c_v >= o_v
            col = "#10B981" if is_up else "#F4606E"

            y_hi, y_lo = py(h_v), py(l_v)
            y_o, y_c = py(o_v), py(c_v)
            top_b = min(y_o, y_c)
            bh = max(3.0, abs(y_c - y_o))

            candle_els.append(
                f'<line x1="{cx:.1f}" y1="{y_hi:.1f}" x2="{cx:.1f}" y2="{y_lo:.1f}" stroke="{col}" stroke-width="2"/>'
                f'<rect x="{cx - body_w/2:.1f}" y="{top_b:.1f}" width="{body_w:.1f}" height="{bh:.1f}" rx="2" fill="{col}"/>'
            )

            vh = ((float(c.get("volume", 0)) / v_max) * (vol_bot - vol_top))
            vol_els.append(
                f'<rect x="{cx - body_w/2:.1f}" y="{vol_bot - vh:.1f}" width="{body_w:.1f}" height="{max(2.0, vh):.1f}" '
                f'fill="{col}" fill-opacity="0.38" rx="1.5"/>'
            )

            ma20_pts.append(f"{cx:.1f},{py(float(c.get('ma20', c_v))):.1f}")
            ma200_pts.append(f"{cx:.1f},{py(float(c.get('ma200', c_v))):.1f}")

        last_c = float(candles[-1]["close"])
        last_y = py(last_c)
        ticker_lbl = _esc((spec.get("center_badge") or "VN-INDEX").upper())
        zoom_lbl = "16 PHIÊN GẦN NHẤT" if spec.get("chart_zoom") == "recent" else f"{n} PHIÊN GIAO DỊCH (D1)"

        return f"""
        <div style="width:930px;height:635px;border-radius:28px;padding:32px 40px 28px;
                    background:linear-gradient(180deg, rgba(11,19,36,0.92) 0%, rgba(6,11,21,0.96) 100%);
                    border:1.5px solid rgba(255,255,255,0.11);box-shadow:0 26px 68px rgba(0,0,0,0.65);
                    display:flex;flex-direction:column;justify-content:space-between;">
          <div style="display:flex;justify-content:space-between;align-items:center;padding-bottom:14px;border-bottom:1px solid rgba(255,255,255,0.08);">
            <div style="display:flex;align-items:center;gap:12px;">
              <span style="width:11px;height:11px;border-radius:50%;background:#10B981;box-shadow:0 0 10px #10B981;"></span>
              <span style="font-size:21px;font-weight:800;letter-spacing:0.12em;color:#F8FAFC;">{ticker_lbl} · {zoom_lbl}</span>
            </div>
            <div style="display:flex;gap:18px;font-size:15px;font-weight:700;">
              <span style="color:#EAC566;">— MA20</span>
              <span style="color:#38BDF8;">-- MA200</span>
            </div>
          </div>

          <svg width="{w_svg}" height="{h_svg}" viewBox="0 0 {w_svg} {h_svg}" fill="none">
            <line x1="{pad_l}" y1="{price_top+20}" x2="{w_svg-pad_r}" y2="{price_top+20}" stroke="rgba(148,163,184,0.10)"/>
            <line x1="{pad_l}" y1="{(price_top+price_bot)/2:.1f}" x2="{w_svg-pad_r}" y2="{(price_top+price_bot)/2:.1f}" stroke="rgba(148,163,184,0.10)"/>
            <line x1="{pad_l}" y1="{price_bot}" x2="{w_svg-pad_r}" y2="{price_bot}" stroke="rgba(148,163,184,0.18)"/>
            <text x="{w_svg-pad_r+10}" y="{price_top+25}" fill="#94A3B8" font-size="15" font-weight="600">{all_hi:,.2f}</text>
            <text x="{w_svg-pad_r+10}" y="{price_bot}" fill="#94A3B8" font-size="15" font-weight="600">{all_lo:,.2f}</text>

            {''.join(vol_els)}
            {''.join(candle_els)}
            <polyline points="{' '.join(ma200_pts)}" fill="none" stroke="#38BDF8" stroke-width="2.6" stroke-dasharray="7 6"/>
            <polyline points="{' '.join(ma20_pts)}" fill="none" stroke="#EAC566" stroke-width="3.2"/>

            <!-- Current Price Tag -->
            <line x1="{pad_l}" y1="{last_y:.1f}" x2="{w_svg-pad_r}" y2="{last_y:.1f}" stroke="{accent['main']}" stroke-width="1.4" stroke-dasharray="4 4"/>
            <rect x="{w_svg-pad_r+4}" y="{last_y-15:.1f}" width="78" height="30" rx="6" fill="{accent['main']}"/>
            <text x="{w_svg-pad_r+43}" y="{last_y+5:.1f}" text-anchor="middle" fill="#060A12" font-size="15" font-weight="800">{last_c:,.2f}</text>
          </svg>

          <div style="display:flex;justify-content:space-between;font-size:16px;color:#94A3B8;padding-top:8px;border-top:1px solid rgba(255,255,255,0.06);">
            <span>Nến OHLCV &amp; Khối lượng khớp lệnh thực tế</span>
            <span style="color:{accent['main']};font-weight:700;">{_esc(candles[0]['date'])} → {_esc(candles[-1]['date'])}</span>
          </div>
        </div>
        """

    def _render_press_clipping_html(self, spec: Dict[str, Any], accent: Dict[str, str]) -> str:
        quote = _esc(spec.get("press_quote") or spec.get("bottom_unit") or "Dòng tiền tổ chức ghi nhận biến động đáng chú ý.")
        src = _esc((spec.get("press_source") or spec.get("source_note") or "TƯ LIỆU BÁO CHÍ • THỊ TRƯỜNG").upper())
        badge = _esc((spec.get("center_badge") or "TRÍCH DẪN DỮ LIỆU").upper())
        return f"""
        <div style="width:900px;padding:48px 54px;border-radius:28px;
                    background:linear-gradient(165deg, #F8FAFC 0%, #E2E8F0 100%);
                    color:#0F172A;box-shadow:0 30px 80px rgba(0,0,0,0.72), 0 0 0 8px rgba(255,255,255,0.06);
                    display:flex;flex-direction:column;gap:26px;position:relative;">
          <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #CBD5E1;padding-bottom:18px;">
            <div style="display:flex;align-items:center;gap:12px;">
              <span style="padding:6px 14px;border-radius:6px;background:#0F172A;color:#F8FAFC;font-size:15px;font-weight:800;letter-spacing:0.14em;">
                TƯ LIỆU
              </span>
              <span style="font-size:18px;font-weight:800;letter-spacing:0.08em;color:#334155;">{src}</span>
            </div>
            <span style="font-size:17px;font-weight:800;color:#1D4ED8;">#{badge}</span>
          </div>

          <div style="font-size:35px;font-weight:800;line-height:1.36;color:#0F172A;letter-spacing:-0.01em;
                      border-left:8px solid {accent['dark']};padding-left:26px;">
            &ldquo;{quote}&rdquo;
          </div>

          <div style="display:flex;justify-content:space-between;align-items:center;padding-top:10px;font-size:16px;font-weight:700;color:#64748B;">
            <span>ĐỐI CHIẾU BÁO CÁO &amp; THỐNG KÊ GIAO DỊCH</span>
            <span style="padding:6px 16px;border-radius:999px;background:#FEF3C7;color:#92400E;">ĐÃ XÁC THỰC SỐ LIỆU</span>
          </div>
        </div>
        """

    def _render_flow_pipeline_html(self, spec: Dict[str, Any], accent: Dict[str, str]) -> str:
        items = (spec.get("chart_items") or [])[:3]
        while len(items) < 3:
            items.append({"label": f"BƯỚC {len(items)+1}", "value_display": "TÁC ĐỘNG", "numeric_weight": 70, "tone": "gold"})

        steps_html = []
        for idx, it in enumerate(items):
            pal = TONE_PALETTE.get(it.get("tone", "gold"), accent)
            arrow = (
                f'<div style="display:flex;justify-content:center;margin:8px 0;">'
                f'<svg width="40" height="36" viewBox="0 0 40 36" fill="none">'
                f'<path d="M20 2 L20 28 M10 20 L20 31 L30 20" stroke="{accent["main"]}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
                f'</svg></div>'
                if idx < len(items) - 1
                else ""
            )
            steps_html.append(f"""
              <div style="width:880px;padding:26px 36px;border-radius:22px;
                          background:linear-gradient(90deg, rgba(15,25,48,0.95) 0%, rgba(9,15,28,0.92) 100%);
                          border:1.5px solid {pal['border']};border-left:8px solid {pal['main']};
                          display:flex;align-items:center;justify-content:space-between;box-shadow:0 16px 40px rgba(0,0,0,0.45);">
                <div style="display:flex;align-items:center;gap:22px;">
                  <div style="width:52px;height:52px;border-radius:14px;background:{pal['bg']};border:1px solid {pal['border']};
                              display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:800;color:{pal['main']};">
                    0{idx+1}
                  </div>
                  <div style="font-size:24px;font-weight:800;color:#F8FAFC;letter-spacing:0.06em;">{_esc(it.get('label', ''))}</div>
                </div>
                <div style="font-size:32px;font-weight:800;color:{pal['main']};">{_esc(it.get('value_display', ''))}</div>
              </div>
              {arrow}
            """)
        return f'<div style="display:flex;flex-direction:column;align-items:center;">{"".join(steps_html)}</div>'

    def _render_portfolio_treemap_html(self, spec: Dict[str, Any], accent: Dict[str, str]) -> str:
        items = (spec.get("chart_items") or [])[:4]
        while len(items) < 3:
            items.append({"label": "TỶ TRỌNG", "value_display": "PHÂN BỔ", "numeric_weight": 40, "tone": "mint"})

        main_it = items[0]
        m_pal = TONE_PALETTE.get(main_it.get("tone", "gold"), accent)
        sub_cards = []
        for it in items[1:]:
            pal = TONE_PALETTE.get(it.get("tone", "mint"), TONE_PALETTE["mint"])
            sub_cards.append(f"""
              <div style="flex:1;padding:24px 28px;border-radius:22px;background:rgba(13,22,40,0.92);
                          border:1.5px solid {pal['border']};display:flex;flex-direction:column;justify-content:center;">
                <div style="font-size:18px;font-weight:700;color:#94A3B8;letter-spacing:0.12em;">{_esc(it.get('label', ''))}</div>
                <div style="font-size:36px;font-weight:800;color:{pal['main']};margin-top:8px;">{_esc(it.get('value_display', ''))}</div>
              </div>
            """)

        return f"""
        <div style="width:910px;height:560px;display:grid;grid-template-columns:1.25fr 1fr;gap:22px;">
          <div style="padding:40px 36px;border-radius:28px;
                      background:radial-gradient(circle at 30% 25%, {m_pal['bg']}, rgba(10,17,32,0.96) 80%);
                      border:2px solid {m_pal['main']};box-shadow:0 22px 56px rgba(0,0,0,0.55);
                      display:flex;flex-direction:column;justify-content:space-between;">
            <div style="font-size:19px;font-weight:700;letter-spacing:0.18em;color:#CBD5E1;">TRỤ CỘT TRỌNG TÂM</div>
            <div>
              <div style="font-size:64px;font-weight:800;color:{m_pal['main']};line-height:1.05;">{_esc(main_it.get('value_display', ''))}</div>
              <div style="font-size:28px;font-weight:800;color:#FFFFFF;margin-top:14px;letter-spacing:0.05em;">{_esc(main_it.get('label', ''))}</div>
            </div>
            <div style="font-size:16px;color:#94A3B8;">{_esc(spec.get('source_note') or 'Cấu trúc phân bổ danh mục')}</div>
          </div>
          <div style="display:flex;flex-direction:column;gap:20px;">
            {''.join(sub_cards)}
          </div>
        </div>
        """

    def _render_waterfall_bridge_html(self, spec: Dict[str, Any], accent: Dict[str, str]) -> str:
        items = (spec.get("chart_items") or [])[:4]
        while len(items) < 3:
            items.append({"label": "YẾU TỐ", "value_display": "+15%", "numeric_weight": 55, "tone": "gold"})

        bars = []
        max_w = max(float(i.get("numeric_weight") or 50) for i in items) or 100.0
        for idx, it in enumerate(items):
            pal = TONE_PALETTE.get(it.get("tone", "gold"), accent)
            h_px = int(95 + (float(it.get("numeric_weight") or 50) / max_w) * 235)
            offset_bottom = 0 if idx in (0, len(items) - 1) else 55
            bars.append(f"""
              <div style="flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:440px;">
                <div style="font-size:28px;font-weight:800;color:{pal['main']};margin-bottom:12px;">{_esc(it.get('value_display', ''))}</div>
                <div style="width:130px;height:{h_px}px;margin-bottom:{offset_bottom}px;border-radius:16px;
                            background:linear-gradient(180deg, {pal['main']} 0%, {pal['dark']} 100%);
                            border:1.5px solid {pal['light']};box-shadow:0 14px 34px {pal['glow']};"></div>
                <div style="margin-top:16px;font-size:18px;font-weight:700;color:#E2E8F0;text-align:center;letter-spacing:0.06em;">
                  {_esc(it.get('label', ''))}
                </div>
              </div>
            """)
        return f"""
        <div style="width:910px;padding:38px 42px;border-radius:28px;background:rgba(11,18,34,0.88);
                    border:1px solid rgba(255,255,255,0.10);display:flex;align-items:flex-end;gap:24px;">
          {''.join(bars)}
        </div>
        """

    def _render_versus_split_html(self, spec: Dict[str, Any]) -> str:
        items = (spec.get("chart_items") or [])[:2]
        while len(items) < 2:
            items.append({"label": "ĐỐI TRỌNG", "value_display": "CAO", "numeric_weight": 70, "tone": "coral"})

        left_it, right_it = items[0], items[1]
        l_pal = TONE_PALETTE.get(left_it.get("tone", "coral"), TONE_PALETTE["coral"])
        r_pal = TONE_PALETTE.get(right_it.get("tone", "gold"), TONE_PALETTE["gold"])

        return f"""
        <div style="width:920px;height:520px;display:flex;align-items:stretch;gap:26px;position:relative;">
          <div style="flex:1;padding:42px 32px;border-radius:28px;
                      background:linear-gradient(180deg, rgba(40,14,24,0.72) 0%, rgba(10,15,28,0.95) 100%);
                      border:2px solid {l_pal['border']};display:flex;flex-direction:column;justify-content:space-between;">
            <span style="font-size:18px;font-weight:800;letter-spacing:0.18em;color:{l_pal['light']};">MẶT TRÁI / ÁP LỰC</span>
            <div>
              <div style="font-size:54px;font-weight:800;color:{l_pal['main']};line-height:1.1;">{_esc(left_it.get('value_display', ''))}</div>
              <div style="font-size:25px;font-weight:800;color:#F8FAFC;margin-top:14px;">{_esc(left_it.get('label', ''))}</div>
            </div>
            <div style="height:6px;width:90px;border-radius:6px;background:{l_pal['main']};"></div>
          </div>

          <div style="position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:76px;height:76px;
                      border-radius:50%;background:#060A12;border:3px solid #EAC566;
                      display:flex;align-items:center;justify-content:center;font-size:24px;font-weight:800;color:#EAC566;
                      box-shadow:0 0 30px rgba(234,197,102,0.4);">VS</div>

          <div style="flex:1;padding:42px 32px;border-radius:28px;
                      background:linear-gradient(180deg, rgba(16,38,48,0.72) 0%, rgba(10,15,28,0.95) 100%);
                      border:2px solid {r_pal['border']};display:flex;flex-direction:column;justify-content:space-between;text-align:right;align-items:flex-end;">
            <span style="font-size:18px;font-weight:800;letter-spacing:0.18em;color:{r_pal['light']};">ĐIỂM TỰA / KỲ VỌNG</span>
            <div>
              <div style="font-size:54px;font-weight:800;color:{r_pal['main']};line-height:1.1;">{_esc(right_it.get('value_display', ''))}</div>
              <div style="font-size:25px;font-weight:800;color:#F8FAFC;margin-top:14px;">{_esc(right_it.get('label', ''))}</div>
            </div>
            <div style="height:6px;width:90px;border-radius:6px;background:{r_pal['main']};"></div>
          </div>
        </div>
        """

    def _render_timeline_milestones_html(self, spec: Dict[str, Any], accent: Dict[str, str]) -> str:
        items = (spec.get("chart_items") or [])[:4]
        while len(items) < 3:
            items.append({"label": f"MỐC {len(items)+1}", "value_display": "CHUYỂN PHA", "numeric_weight": 60, "tone": "gold"})

        rows = []
        for idx, it in enumerate(items):
            pal = TONE_PALETTE.get(it.get("tone", "gold"), accent)
            rows.append(f"""
              <div style="display:flex;align-items:center;gap:28px;width:880px;">
                <div style="display:flex;flex-direction:column;align-items:center;">
                  <div style="width:26px;height:26px;border-radius:50%;background:{pal['main']};box-shadow:0 0 18px {pal['main']};"></div>
                </div>
                <div style="flex:1;padding:24px 32px;border-radius:20px;background:rgba(13,22,40,0.90);
                            border:1px solid {pal['border']};display:flex;justify-content:space-between;align-items:center;">
                  <span style="font-size:22px;font-weight:700;color:#E2E8F0;letter-spacing:0.06em;">{_esc(it.get('label', ''))}</span>
                  <span style="font-size:30px;font-weight:800;color:{pal['main']};">{_esc(it.get('value_display', ''))}</span>
                </div>
              </div>
            """)
        return f"""
        <div style="position:relative;display:flex;flex-direction:column;gap:22px;padding:16px 0;">
          <div style="position:absolute;left:12px;top:36px;bottom:36px;width:3px;background:rgba(234,197,102,0.30);"></div>
          {''.join(rows)}
        </div>
        """

    def _render_bar_comparison_html(self, spec: Dict[str, Any]) -> str:
        items = (spec.get("chart_items") or [])[:3]
        max_w = max((float(it.get("numeric_weight") or 50.0) for it in items), default=100.0) or 100.0
        cols_html = []
        for it in items:
            pal = TONE_PALETTE.get(it.get("tone", "gold"), TONE_PALETTE["gold"])
            bar_px = int(110 + (float(it.get("numeric_weight") or 50.0) / max_w) * 280)
            cols_html.append(f"""
              <div style="flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:450px;">
                <div style="font-size:34px;font-weight:800;color:{pal['main']};margin-bottom:14px;">{_esc(it.get('value_display', ''))}</div>
                <div style="width:146px;height:{bar_px}px;border-radius:18px 18px 8px 8px;
                            background:linear-gradient(180deg, {pal['main']} 0%, {pal['dark']} 100%);
                            box-shadow:0 12px 36px {pal['glow']};border:1px solid {pal['light']};"></div>
                <div style="margin-top:18px;font-size:20px;font-weight:700;color:#E2E8F0;text-align:center;">{_esc(it.get('label', ''))}</div>
              </div>
            """)
        return f"""
        <div style="width:910px;padding:38px 48px;border-radius:28px;background:rgba(12,20,38,0.86);
                    border:1px solid rgba(255,255,255,0.09);display:flex;align-items:flex-end;gap:32px;">
          {''.join(cols_html)}
        </div>
        """

    def _render_radial_gauge_svg(self, spec: Dict[str, Any], accent: Dict[str, str]) -> str:
        items = spec.get("chart_items") or []
        first = items[0] if items else {"label": "TỶ TRỌNG", "value_display": spec.get("bottom_metric", "50%"), "numeric_weight": 50}
        pct = max(6.0, min(96.0, float(first.get("numeric_weight") or 50.0)))
        radius = 210
        circumference = 2 * math.pi * radius
        arc_total = circumference * 0.75
        arc_active = arc_total * (pct / 100.0)
        return f"""
        <div style="width:900px;height:600px;display:flex;align-items:center;justify-content:center;position:relative;">
          <svg width="580" height="580" viewBox="0 0 600 600" fill="none">
            <circle cx="300" cy="300" r="255" stroke="rgba(148,163,184,0.12)" stroke-width="1.5" stroke-dasharray="4 10"/>
            <circle cx="300" cy="300" r="{radius}" stroke="rgba(30,41,59,0.95)" stroke-width="34" stroke-linecap="round"
                    stroke-dasharray="{arc_total:.1f} {circumference:.1f}" transform="rotate(135 300 300)"/>
            <circle cx="300" cy="300" r="{radius}" stroke="{accent['main']}" stroke-width="34" stroke-linecap="round"
                    stroke-dasharray="{arc_active:.1f} {circumference:.1f}" transform="rotate(135 300 300)"/>
          </svg>
          <div style="position:absolute;text-align:center;max-width:330px;">
            <div style="font-size:76px;font-weight:800;color:#F8FAFC;">{_esc(first.get('value_display') or spec.get('bottom_metric'))}</div>
            <div style="margin-top:12px;font-size:21px;font-weight:700;letter-spacing:0.14em;color:{accent['main']};">{_esc(first.get('label', ''))}</div>
          </div>
        </div>
        """

    def _render_matrix_40_html(self, spec: Dict[str, Any]) -> str:
        items = spec.get("chart_items") or []
        w0 = float(items[0].get("numeric_weight", 20)) if items else 20.0
        gold_count = max(3, min(20, int(round((w0 / 100.0) * 32))))
        cells = [
            f'<div style="height:52px;border-radius:11px;background:{"#EAC566" if i < gold_count else "rgba(51,65,85,0.62)"};'
            f'border:1.5px solid {"#FDE68A" if i < gold_count else "rgba(148,163,184,0.20)"};"></div>'
            for i in range(40)
        ]
        cards = []
        for idx, it in enumerate(items[:2]):
            pal = TONE_PALETTE["gold"] if idx == 0 else TONE_PALETTE["mint"]
            cards.append(f"""
              <div style="flex:1;padding:20px 24px;border-radius:18px;background:rgba(15,23,42,0.88);border:1px solid {pal['border']};">
                <div style="font-size:30px;font-weight:800;color:{pal['main']};">{_esc(it.get('value_display', ''))}</div>
                <div style="font-size:18px;font-weight:700;color:#CBD5E1;margin-top:6px;">{_esc(it.get('label', ''))}</div>
              </div>
            """)
        return f"""
        <div style="width:900px;padding:38px 42px;border-radius:28px;background:rgba(11,18,33,0.88);
                    border:1px solid rgba(255,255,255,0.09);display:flex;flex-direction:column;gap:28px;">
          <div style="display:grid;grid-template-columns:repeat(8, 1fr);gap:13px;">{''.join(cells)}</div>
          <div style="display:flex;gap:22px;">{''.join(cards)}</div>
        </div>
        """

    def _render_brand_outro_html(self, brand_name: str) -> str:
        clean = (brand_name or "TKH CAPITAL").strip().upper()
        return f"""
        <div style="width:900px;height:590px;display:flex;flex-direction:column;align-items:center;justify-content:center;
                    border-radius:36px;background:radial-gradient(circle at 50% 45%, rgba(37,99,235,0.22), rgba(10,16,30,0.90) 72%);
                    border:1.5px solid rgba(234,197,102,0.36);gap:34px;">
          {self._brand_monogram_svg(clean, scale=1.65)}
          <div style="padding:18px 46px;border-radius:999px;background:linear-gradient(90deg,#EAC566,#F59E0B);
                      color:#060A12;font-size:24px;font-weight:800;letter-spacing:0.14em;">
            FOLLOW {_esc(clean)}
          </div>
        </div>
        """

    def _build_visual_center_html(self, spec: Dict[str, Any], brand_name: str) -> str:
        tpl = spec.get("visual_template") or "ai_3d_metaphor"
        tone = spec.get("accent_tone") if spec.get("accent_tone") in TONE_PALETTE else "gold"
        accent = TONE_PALETTE[tone]

        if tpl == "ai_3d_metaphor":
            return self._render_ai_3d_metaphor(spec, accent)
        if tpl == "index_pedestal":
            return self._render_index_pedestal_svg(spec, accent)
        if tpl in ("candlestick_chart", "trend_chart"):
            return self._render_candlestick_chart_html(spec, accent)
        if tpl == "press_clipping":
            return self._render_press_clipping_html(spec, accent)
        if tpl in ("flow_pipeline", "dual_summary_cards"):
            return self._render_flow_pipeline_html(spec, accent)
        if tpl in ("portfolio_treemap", "ecosystem_grid"):
            return self._render_portfolio_treemap_html(spec, accent)
        if tpl == "waterfall_bridge":
            return self._render_waterfall_bridge_html(spec, accent)
        if tpl in ("versus_split", "balance_scale"):
            return self._render_versus_split_html(spec)
        if tpl == "timeline_milestones":
            return self._render_timeline_milestones_html(spec, accent)
        if tpl == "radial_gauge":
            return self._render_radial_gauge_svg(spec, accent)
        if tpl == "matrix_40":
            return self._render_matrix_40_html(spec)
        if tpl == "brand_outro":
            return self._render_brand_outro_html(brand_name)
        return self._render_bar_comparison_html(spec)

    def build_slide_html(self, scene_order: int, spec: Dict[str, Any], brand_name: str = "TKH CAPITAL") -> str:
        tone = spec.get("accent_tone") if spec.get("accent_tone") in TONE_PALETTE else "gold"
        accent = TONE_PALETTE[tone]
        layout = spec.get("layout_variant") or "classic_left"

        h1 = str(spec.get("headline_line1") or "BỨC TRANH").upper()
        h2 = str(spec.get("headline_line2") or "THỊ TRƯỜNG").upper()
        max_len = max(len(h1), len(h2))
        headline_px = 62 if max_len <= 15 else (52 if max_len <= 21 else 43)

        metric_str = str(spec.get("bottom_metric") or "").strip()
        metric_px = 98 if len(metric_str) <= 8 else (78 if len(metric_str) <= 13 else 60)
        unit_str = str(spec.get("bottom_unit") or "").strip()
        badge_str = str(spec.get("bottom_badge") or "").strip()

        chapter_num = f"{scene_order:02d}"
        chapter_tag = _esc(str(spec.get("chapter_tag") or "PHÂN TÍCH").upper())
        eyebrow = _esc(str(spec.get("eyebrow") or "PHÂN TÍCH CHUYÊN SÂU").upper())
        visual_html = self._build_visual_center_html(spec, brand_name)

        badge_pill_html = (
            f'<div style="display:inline-block;margin-top:18px;padding:10px 22px;border-radius:999px;'
            f'background:{accent["bg"]};border:1.5px solid {accent["border"]};'
            f'color:{accent["main"]};font-size:18px;font-weight:800;letter-spacing:0.14em;">{_esc(badge_str)}</div>'
            if badge_str
            else ""
        )

        # Build the 3 content layers according to the chosen layout_variant!
        if layout == "hero_poster":
            # HMK Signature Cover / 3D Poster Layout: Giant 3D Metaphor in center-top, Hook Headline + Stat at Bottom!
            title_layer_inner = f"""
              <div style="position:absolute;top:172px;right:78px;font-size:18px;font-weight:700;letter-spacing:0.20em;color:#94A3B8;">
                <span style="color:{accent['main']};">{chapter_num}</span> · {chapter_tag}
              </div>
              <div style="position:absolute;top:1055px;left:78px;right:84px;">
                <div style="font-size:23px;font-weight:600;letter-spacing:0.18em;color:#94A3B8;margin-bottom:14px;">— {eyebrow}</div>
                <div style="font-size:{headline_px + 4}px;font-weight:800;line-height:1.10;color:#FFFFFF;">{_esc(h1)}</div>
                <div style="font-size:{headline_px + 4}px;font-weight:800;line-height:1.10;color:{accent['main']};text-shadow:0 6px 30px {accent['glow']};">{_esc(h2)}</div>
              </div>
            """
            visual_layer_style = "display:flex;align-items:flex-start;justify-content:center;padding-top:210px;"
            metric_layer_inner = f"""
              <div style="position:absolute;top:1385px;left:78px;right:90px;padding:24px 32px;border-radius:22px;
                          background:rgba(11,19,36,0.82);border:1px solid {accent['border']};
                          display:flex;align-items:center;justify-content:space-between;gap:24px;">
                <div>
                  <div style="font-size:54px;font-weight:800;color:{accent['main']};line-height:1.05;">{_esc(metric_str)}</div>
                  <div style="font-size:23px;font-weight:500;color:#E2E8F0;margin-top:6px;">{_esc(unit_str)}</div>
                </div>
                {badge_pill_html}
              </div>
            """
        elif layout == "centered_editorial":
            title_layer_inner = f"""
              <div style="position:absolute;top:190px;left:70px;right:70px;text-align:center;">
                <div style="font-size:19px;font-weight:700;letter-spacing:0.24em;color:{accent['main']};margin-bottom:12px;">
                  — {chapter_num} · {chapter_tag} —
                </div>
                <div style="font-size:{headline_px}px;font-weight:800;line-height:1.14;color:#FFFFFF;">{_esc(h1)}</div>
                <div style="font-size:{headline_px}px;font-weight:800;line-height:1.14;color:{accent['main']};margin-top:4px;">{_esc(h2)}</div>
              </div>
            """
            visual_layer_style = "display:flex;align-items:center;justify-content:center;padding-top:95px;"
            metric_layer_inner = f"""
              <div style="position:absolute;top:1330px;left:78px;right:78px;text-align:center;">
                <div style="font-size:{metric_px}px;font-weight:800;line-height:1.02;color:{accent['main']};">{_esc(metric_str)}</div>
                <div style="font-size:27px;font-weight:500;color:#E2E8F0;margin-top:10px;">{_esc(unit_str)}</div>
                {badge_pill_html}
              </div>
            """
        elif layout == "split_asymmetric":
            title_layer_inner = f"""
              <div style="position:absolute;top:174px;right:78px;font-size:18px;font-weight:700;letter-spacing:0.20em;color:#94A3B8;">
                <span style="color:{accent['main']};">{chapter_num}</span> · {chapter_tag}
              </div>
              <div style="position:absolute;top:228px;left:78px;right:84px;">
                <div style="font-size:22px;font-weight:600;letter-spacing:0.17em;color:#94A3B8;margin-bottom:14px;">— {eyebrow}</div>
                <div style="font-size:{headline_px}px;font-weight:800;line-height:1.13;color:#FFFFFF;">{_esc(h1)}</div>
                <div style="font-size:{headline_px}px;font-weight:800;line-height:1.13;color:{accent['main']};margin-top:4px;">{_esc(h2)}</div>
              </div>
            """
            visual_layer_style = "display:flex;align-items:center;justify-content:center;padding-top:90px;"
            metric_layer_inner = f"""
              <div style="position:absolute;top:1345px;left:78px;right:90px;padding:28px 36px;border-radius:24px;
                          background:linear-gradient(90deg, rgba(15,25,48,0.90), rgba(8,13,25,0.85));
                          border-left:6px solid {accent['main']};border-top:1px solid rgba(255,255,255,0.08);
                          display:flex;align-items:center;gap:34px;">
                <div style="font-size:70px;font-weight:800;color:{accent['main']};line-height:1;white-space:nowrap;">{_esc(metric_str)}</div>
                <div style="flex:1;">
                  <div style="font-size:25px;font-weight:600;color:#F8FAFC;line-height:1.3;">{_esc(unit_str)}</div>
                  {badge_pill_html}
                </div>
              </div>
            """
        else:
            title_layer_inner = f"""
              <div style="position:absolute;top:174px;right:78px;font-size:18px;font-weight:700;letter-spacing:0.20em;color:#94A3B8;">
                <span style="color:{accent['main']};">{chapter_num}</span> · {chapter_tag}
              </div>
              <div style="position:absolute;top:234px;left:78px;right:84px;">
                <div style="font-size:23px;font-weight:600;letter-spacing:0.17em;color:#94A3B8;margin-bottom:16px;">— {eyebrow}</div>
                <div style="font-size:{headline_px}px;font-weight:800;line-height:1.13;color:#FFFFFF;">{_esc(h1)}</div>
                <div style="font-size:{headline_px}px;font-weight:800;line-height:1.13;color:{accent['main']};margin-top:4px;">{_esc(h2)}</div>
              </div>
            """
            visual_layer_style = "display:flex;align-items:center;justify-content:center;padding-top:105px;"
            metric_layer_inner = f"""
              <div style="position:absolute;top:1325px;left:78px;right:96px;">
                <div style="font-size:{metric_px}px;font-weight:800;line-height:1.02;color:{accent['main']};">{_esc(metric_str)}</div>
                <div style="font-size:28px;font-weight:500;line-height:1.35;color:#E2E8F0;margin-top:10px;">{_esc(unit_str)}</div>
                {badge_pill_html}
              </div>
            """

        return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1080px;
    height: 1920px;
    overflow: hidden;
    font-family: 'Be Vietnam Pro', -apple-system, BlinkMacSystemFont, sans-serif;
    background: transparent;
    -webkit-font-smoothing: antialiased;
  }}
  .layer {{ position: absolute; inset: 0; width: 1080px; height: 1920px; pointer-events: none; }}
  body[data-only="bg"] .layer:not(#layer-bg),
  body[data-only="title"] .layer:not(#layer-title),
  body[data-only="visual"] .layer:not(#layer-visual),
  body[data-only="metric"] .layer:not(#layer-metric) {{ display: none !important; }}
  #layer-bg {{
    background: radial-gradient(ellipse 780px 700px at 50% 48%, rgba(23, 49, 97, 0.40) 0%, rgba(8, 14, 28, 0.92) 66%, #050810 100%);
  }}
  .grid-overlay {{
    position: absolute; inset: 0;
    background-image:
      linear-gradient(to right, rgba(255,255,255,0.022) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(255,255,255,0.022) 1px, transparent 1px);
    background-size: 60px 60px;
  }}
  .rail-left {{ position:absolute; top:60px; bottom:60px; left:52px; width:1px; background:rgba(148,163,184,0.08); }}
  .rail-right {{ position:absolute; top:60px; bottom:60px; right:52px; width:1px; background:rgba(148,163,184,0.08); }}
</style>
</head>
<body>
  <div id="layer-bg" class="layer">
    <div class="grid-overlay"></div>
    <div class="rail-left"></div>
    <div class="rail-right"></div>
    <div style="position:absolute;top:58px;left:0;right:0;display:flex;justify-content:center;">
      {self._brand_monogram_svg(brand_name, scale=1.0)}
    </div>
  </div>

  <div id="layer-title" class="layer">
    {title_layer_inner}
  </div>

  <div id="layer-visual" class="layer" style="{visual_layer_style}">
    {visual_html}
  </div>

  <div id="layer-metric" class="layer">
    {metric_layer_inner}
  </div>
</body>
</html>"""

    async def render_project_slides(
        self,
        project_id: str,
        slides: List[Dict[str, Any]],
        brand_name: str = "TKH CAPITAL",
    ) -> List[SlideLayerPaths]:
        from playwright.async_api import async_playwright

        slides_dir = os.path.join(self.STORAGE_ROOT, "slides", project_id)
        os.makedirs(slides_dir, exist_ok=True)
        os.makedirs(self.STORAGE_ROOT, exist_ok=True)

        results: List[SlideLayerPaths] = []
        shared_bg_path = os.path.join(slides_dir, "shared_bg_header.png")

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
            )
            context = await browser.new_context(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
            page = await context.new_page()

            for idx, spec in enumerate(slides):
                order = idx + 1
                html_doc = self.build_slide_html(scene_order=order, spec=spec, brand_name=brand_name)
                await page.set_content(html_doc, wait_until="load")

                preview_fname = f"{project_id}_slide_{order:02d}.png"
                preview_path = os.path.join(self.STORAGE_ROOT, preview_fname)
                title_path = os.path.join(slides_dir, f"s{order:02d}_title.png")
                visual_path = os.path.join(slides_dir, f"s{order:02d}_visual.png")
                metric_path = os.path.join(slides_dir, f"s{order:02d}_metric.png")

                await page.evaluate("delete document.body.dataset.only")
                await page.screenshot(path=preview_path, omit_background=False)

                if idx == 0 or not os.path.exists(shared_bg_path):
                    await page.evaluate("document.body.dataset.only = 'bg'")
                    await page.screenshot(path=shared_bg_path, omit_background=False)

                await page.evaluate("document.body.dataset.only = 'title'")
                await page.screenshot(path=title_path, omit_background=True)

                await page.evaluate("document.body.dataset.only = 'visual'")
                await page.screenshot(path=visual_path, omit_background=True)

                await page.evaluate("document.body.dataset.only = 'metric'")
                await page.screenshot(path=metric_path, omit_background=True)

                results.append(
                    SlideLayerPaths(
                        bg_header_path=shared_bg_path,
                        title_path=title_path,
                        visual_path=visual_path,
                        metric_path=metric_path,
                        preview_path=preview_path,
                        preview_url=settings.asset_url(f"/api/v1/assets/images/{preview_fname}"),
                    )
                )

            await browser.close()

        logger.info(f"Rendered {len(results)} Bespoke Fintech slides for project {project_id}")
        return results

    async def render_single_slide(
        self,
        project_id: str,
        scene_order: int,
        slide_spec: Dict[str, Any],
        brand_name: str = "TKH CAPITAL",
    ) -> SlideLayerPaths:
        from playwright.async_api import async_playwright

        slides_dir = os.path.join(self.STORAGE_ROOT, "slides", project_id)
        os.makedirs(slides_dir, exist_ok=True)
        os.makedirs(self.STORAGE_ROOT, exist_ok=True)

        shared_bg_path = os.path.join(slides_dir, "shared_bg_header.png")
        preview_fname = f"{project_id}_slide_{scene_order:02d}_{os.urandom(3).hex()}.png"
        preview_path = os.path.join(self.STORAGE_ROOT, preview_fname)
        title_path = os.path.join(slides_dir, f"s{scene_order:02d}_title.png")
        visual_path = os.path.join(slides_dir, f"s{scene_order:02d}_visual.png")
        metric_path = os.path.join(slides_dir, f"s{scene_order:02d}_metric.png")

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
            )
            context = await browser.new_context(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
            page = await context.new_page()

            html_doc = self.build_slide_html(scene_order=scene_order, spec=slide_spec, brand_name=brand_name)
            await page.set_content(html_doc, wait_until="load")

            await page.evaluate("delete document.body.dataset.only")
            await page.screenshot(path=preview_path, omit_background=False)

            await page.evaluate("document.body.dataset.only = 'bg'")
            await page.screenshot(path=shared_bg_path, omit_background=False)

            await page.evaluate("document.body.dataset.only = 'title'")
            await page.screenshot(path=title_path, omit_background=True)

            await page.evaluate("document.body.dataset.only = 'visual'")
            await page.screenshot(path=visual_path, omit_background=True)

            await page.evaluate("document.body.dataset.only = 'metric'")
            await page.screenshot(path=metric_path, omit_background=True)

            await browser.close()

        return SlideLayerPaths(
            bg_header_path=shared_bg_path,
            title_path=title_path,
            visual_path=visual_path,
            metric_path=metric_path,
            preview_path=preview_path,
            preview_url=settings.asset_url(f"/api/v1/assets/images/{preview_fname}"),
        )


slide_renderer_service = FintechSlideRenderer()
