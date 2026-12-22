import logging
import math
import os
import subprocess
import textwrap
from typing import Any, Dict, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

logger = logging.getLogger(__name__)


class Cinema25DCompositor:
    """Full-Bleed 1080x1920 @ 60 FPS True Cinema Compositor (Live Camera Film + Native 9:16 Animation)."""

    FPS = 60

    @staticmethod
    def _escape_ass_path(ass_path: str) -> str:
        return (
            os.path.abspath(ass_path)
            .replace("\\", "/")
            .replace(":", "\\:")
            .replace("'", "'\\''")
        )

    @classmethod
    def _render_live_footage_clip(
        cls,
        live_video_path: str,
        output_path: str,
        duration: float,
        width: int,
        height: int,
        ass_subtitle_path: Optional[str] = None,
        beat_type: str = "setup",
        is_first: bool = False,
        is_last: bool = False,
    ) -> str:
        """Renders real human camera footage at 60 FPS with Cold-to-Warm Douyin emotional color grading."""
        if beat_type in ("twist", "golden_quote"):
            # Warm golden breakthrough after the 180-degree twist
            color_grade = "eq=contrast=1.06:saturation=1.10:brightness=-0.005,colorbalance=rs=0.048:gs=0.014:bs=-0.042"
        else:
            # Subtle cool-neutral moody tension during hook & misdirection
            color_grade = "eq=contrast=1.05:saturation=0.96:brightness=-0.018,colorbalance=rs=-0.012:gs=0.004:bs=0.022"

        vf_chain = [
            f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=fast_bilinear",
            f"crop={width}:{height}",
            color_grade,
        ]
        if is_first:
            vf_chain.append("fade=t=in:st=0:d=0.38")
        if is_last and duration > 0.7:
            vf_chain.append(f"fade=t=out:st={max(0.1, duration - 0.48):.3f}:d=0.48")
        if ass_subtitle_path and os.path.exists(ass_subtitle_path):
            vf_chain.append(f"ass='{cls._escape_ass_path(ass_subtitle_path)}'")
        vf_chain.append("format=yuv420p")

        cmd = [
            "ffmpeg", "-y",
            "-threads", "1",
            "-stream_loop", "-1",
            "-i", live_video_path,
            "-t", f"{duration:.3f}",
            "-an",
            "-vf", ",".join(vf_chain),
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.2",
            "-preset", "superfast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-r", str(cls.FPS),
            "-video_track_timescale", "60000", "-threads", "1",
            output_path,
        ]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120)
        if res.returncode != 0:
            raise RuntimeError(
                f"Live footage 60fps render failed: {res.stderr.decode('utf-8', 'ignore')[-400:]}"
            )
        return output_path

    @staticmethod
    def _decode_motion_video_frames(video_path: str, target_w: int, target_h: int) -> list[np.ndarray]:
        """Decodes an AI-generated I2V MP4 clip with 30fps motion smoothing into full-bleed RGB uint16 frames."""
        if not video_path or not os.path.exists(video_path) or os.path.getsize(video_path) < 12000:
            return []
        try:
            vf = (
                f"minterpolate=fps=30:mi_mode=blend,"
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                f"crop={target_w}:{target_h}"
            )
            res = subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-i", video_path,
                    "-vf", vf,
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
                ],
                check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30,
            )
            frame_bytes = target_w * target_h * 3
            n_frames = len(res.stdout) // frame_bytes
            if n_frames < 8:
                return []
            arr = np.frombuffer(res.stdout[: n_frames * frame_bytes], dtype=np.uint8).reshape(
                (n_frames, target_h, target_w, 3)
            )
            return [arr[i].astype(np.uint16) for i in range(n_frames)]
        except Exception as exc:
            logger.warning(f"Failed decoding I2V motion clip {video_path} ({exc}); falling back to 2.5D")
            return []

    @staticmethod
    def _load_ui_font(size: int, bold: bool = True) -> Any:
        """Loads a clean sans-serif font with full Vietnamese diacritic support across Linux Docker and macOS."""
        candidates = (
            [
                "/usr/share/fonts/truetype/bevietnam/BeVietnamPro-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
                "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
                "/Library/Fonts/Arial Unicode.ttf",
                "/System/Library/Fonts/HelveticaNeue.ttc",
            ]
            if bold
            else [
                "/usr/share/fonts/truetype/bevietnam/BeVietnamPro-Medium.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
                "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
                "/Library/Fonts/Arial Unicode.ttf",
                "/System/Library/Fonts/HelveticaNeue.ttc",
            ]
        )
        for p in candidates:
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    continue
        return ImageFont.load_default()

    @classmethod
    def build_dark_authority_top_overlay(
        cls,
        output_png_path: str,
        width: int = 1080,
        height: int = 1920,
        beat_type: str = "setup",
        is_first: bool = False,
        is_last: bool = False,
        authority_meta: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Renders the pure-black top-band overlay (Hook / Pop-in UI Card / Comment-Keyword CTA) matching @jaxautomates."""
        meta = authority_meta or {}
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)

        def _draw_centered_lines(lines: list[str], font: Any, y_start: int, fill: tuple, line_gap: int = 14) -> int:
            y = y_start
            for ln in lines:
                bbox = draw.textbbox((0, 0), ln, font=font)
                tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                draw.text(((width - tw) // 2, y), ln, font=font, fill=fill)
                y += th + line_gap
            return y

        if is_last or beat_type == "golden_quote":
            kw = str(meta.get("cta_keyword") or "MCP").strip().upper()
            cta_l1 = str(meta.get("cta_line1") or f'comment "{kw}"').strip()
            cta_l2 = str(meta.get("cta_line2") or "để nhận hướng dẫn free").strip()
            f_cta = cls._load_ui_font(62, bold=True)
            lines = textwrap.wrap(cta_l1, width=22)[:2] + textwrap.wrap(cta_l2, width=26)[:2]
            _draw_centered_lines(lines, f_cta, y_start=235, fill=(255, 255, 255, 255), line_gap=18)
        elif is_first or beat_type == "hook":
            h1 = str(meta.get("hook_line1") or "ngách làm video AI ít ai chịu nói").strip()
            h2 = str(meta.get("hook_line2_green") or "(hướng dẫn miễn phí từng bước)").strip()
            f_main = cls._load_ui_font(54, bold=True)
            f_green = cls._load_ui_font(42, bold=True)
            main_lines = textwrap.wrap(h1, width=26)[:2]
            next_y = _draw_centered_lines(main_lines, f_main, y_start=215, fill=(255, 255, 255, 255), line_gap=16)
            green_lines = textwrap.wrap(h2, width=32)[:2]
            _draw_centered_lines(green_lines, f_green, y_start=next_y + 10, fill=(46, 204, 113, 255), line_gap=12)
        else:
            card_img_path = meta.get("top_card_image_path")
            if card_img_path and os.path.exists(card_img_path):
                # Crisp pop-in UI screenshot card in top black band
                card_img = Image.open(card_img_path).convert("RGBA")
                max_w, max_h = int(width * 0.80), 340
                card_img.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
                cw, ch = card_img.size
                cx, cy = (width - cw) // 2, 165 + (max_h - ch) // 2
                draw.rounded_rectangle(
                    (cx - 10, cy - 10, cx + cw + 10, cy + ch + 10),
                    radius=22,
                    fill=(17, 20, 27, 245),
                    outline=(48, 56, 70, 255),
                    width=3,
                )
                canvas.alpha_composite(card_img, (cx, cy))
            else:
                # Sleek dark-glass UI / Proof / Tool-Equation card
                badge = str(meta.get("top_card_badge") or meta.get("chapter_tag") or "WORKFLOW AI").strip().upper()
                title = str(meta.get("top_card_title") or "Claude + AI Studio → Reels 60FPS").strip()
                sub = str(meta.get("top_card_sub") or "Tự động hóa kịch bản, phụ đề & phễu Comment → DM").strip()

                x1, y1, x2, y2 = 96, 175, width - 96, 495
                draw.rounded_rectangle(
                    (x1, y1, x2, y2),
                    radius=26,
                    fill=(16, 20, 28, 250),
                    outline=(44, 52, 68, 255),
                    width=3,
                )
                # Green accent badge pill
                f_badge = cls._load_ui_font(26, bold=True)
                bb = draw.textbbox((0, 0), badge, font=f_badge)
                bw, bh = bb[2] - bb[0], bb[3] - bb[1]
                px1 = (width - (bw + 44)) // 2
                py1 = y1 + 30
                draw.rounded_rectangle(
                    (px1, py1, px1 + bw + 44, py1 + bh + 20),
                    radius=18,
                    fill=(20, 48, 32, 255),
                    outline=(46, 204, 113, 210),
                    width=2,
                )
                draw.text((px1 + 22, py1 + 9), badge, font=f_badge, fill=(46, 204, 113, 255))

                # Card headline (metric or tool equation)
                f_title = cls._load_ui_font(44, bold=True)
                t_lines = textwrap.wrap(title, width=28)[:2]
                ny = _draw_centered_lines(t_lines, f_title, y_start=py1 + bh + 44, fill=(255, 255, 255, 255), line_gap=12)

                # Subtext (URL / step path / delta)
                f_sub = cls._load_ui_font(28, bold=False)
                s_lines = textwrap.wrap(sub, width=42)[:2]
                _draw_centered_lines(s_lines, f_sub, y_start=min(ny + 8, y2 - 74), fill=(156, 163, 175, 255), line_gap=8)

        os.makedirs(os.path.dirname(os.path.abspath(output_png_path)), exist_ok=True)
        canvas.save(output_png_path, format="PNG")
        return output_png_path

    @classmethod
    def _build_left_band_feather_mask(cls, mask_path: str, band_w: int = 640, band_h: int = 660) -> str:
        """Creates a smooth grayscale alpha mask fading the right/top/bottom edges seamlessly into pure #000000."""
        y_arr = np.linspace(0, band_h - 1, band_h, dtype=np.float32)[:, None]
        x_arr = np.linspace(0, band_w - 1, band_w, dtype=np.float32)[None, :]

        # Top/bottom 54px soft feather into pure black bands
        top_a = np.clip(y_arr / 54.0, 0.0, 1.0)
        bot_a = np.clip((band_h - 1 - y_arr) / 54.0, 0.0, 1.0)
        # Right-side 210px smooth dissolve so speaker melts into the dark right caption column
        right_a = np.clip((band_w - 1 - x_arr) / 210.0, 0.0, 1.0)
        alpha = np.clip(top_a * bot_a * right_a * 255.0, 0, 255).astype(np.uint8)
        Image.fromarray(alpha, mode="L").save(mask_path, format="PNG")
        return mask_path

    _libass_available: Optional[bool] = None

    @classmethod
    def _has_libass(cls) -> bool:
        if cls._libass_available is None:
            try:
                out = subprocess.check_output(
                    ["ffmpeg", "-hide_banner", "-filters"], stderr=subprocess.DEVNULL, text=True, timeout=5
                )
                cls._libass_available = " ass " in out
            except Exception:
                cls._libass_available = False
        return cls._libass_available

    @staticmethod
    def _parse_ass_dialogues(ass_path: str) -> list[tuple[float, float, str]]:
        """Parses ASS Dialogue events into (start_sec, end_sec, plain_text) for portable Pillow caption fallback."""
        import re

        def _t2s(ts: str) -> float:
            h, m, s = ts.strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)

        events: list[tuple[float, float, str]] = []
        with open(ass_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if not line.startswith("Dialogue:"):
                    continue
                parts = line.split(",", 9)
                if len(parts) < 10:
                    continue
                st, en = _t2s(parts[1]), _t2s(parts[2])
                txt = re.sub(r"\{[^}]*\}", "", parts[9]).strip().replace("\\N", "\n")
                if txt and en > st:
                    events.append((st, en, txt))
        return events

    @classmethod
    def _render_caption_box_png(cls, text: str, out_png: str, box_w: int = 420, box_h: int = 240) -> str:
        """Renders a crisp @jaxautomates right-column cream-yellow (#F5E6A3) caption chunk as transparent PNG."""
        img = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        font = cls._load_ui_font(44, bold=True)
        lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
        if len(lines) == 1 and len(lines[0]) > 14:
            lines = textwrap.wrap(lines[0], width=14)[:3]
        metrics = [draw.textbbox((0, 0), ln, font=font) for ln in lines]
        heights = [m[3] - m[1] for m in metrics]
        gap = 12
        total_h = sum(heights) + gap * max(0, len(lines) - 1)
        y = max(4, (box_h - total_h) // 2)
        for ln, bb, lh in zip(lines, metrics, heights):
            lw = bb[2] - bb[0]
            x = max(4, (box_w - lw) // 2)
            # Subtle dark shadow + pale cream-yellow (#F5E6A3) fill
            draw.text((x + 2, y + 2), ln, font=font, fill=(0, 0, 0, 210))
            draw.text((x, y), ln, font=font, fill=(245, 230, 163, 255))
            y += lh + gap
        img.save(out_png, format="PNG")
        return out_png

    @classmethod
    def render_dark_authority_clip(
        cls,
        image_path: str,
        output_path: str,
        duration: float,
        width: int = 1080,
        height: int = 1920,
        ass_subtitle_path: Optional[str] = None,
        live_video_path: Optional[str] = None,
        beat_type: str = "setup",
        is_first: bool = False,
        is_last: bool = False,
        authority_meta: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Renders @jaxautomates-style 3-band pure-black Dark-Room Authority 9:16 60 FPS clip."""
        work_dir = os.path.dirname(os.path.abspath(output_path))
        stem = os.path.splitext(os.path.basename(output_path))[0]
        overlay_png = os.path.join(work_dir, f"{stem}_top_overlay.png")
        mask_png = os.path.join(work_dir, f"{stem}_left_mask.png")

        band_w = int(width * 0.60)   # 648px on 1080w
        band_h = int(height * 0.35)  # 672px on 1920h
        band_y = int(height * 0.30)  # y=576..1248 (pure black top & bottom bands)

        cls.build_dark_authority_top_overlay(
            output_png_path=overlay_png,
            width=width,
            height=height,
            beat_type=beat_type,
            is_first=is_first,
            is_last=is_last,
            authority_meta=authority_meta,
        )
        cls._build_left_band_feather_mask(mask_png, band_w=band_w, band_h=band_h)

        use_video = bool(live_video_path and os.path.exists(live_video_path) and os.path.getsize(live_video_path) > 15000)
        if use_video:
            src_args = ["-stream_loop", "-1", "-i", live_video_path]
        else:
            src_args = ["-loop", "1", "-framerate", "30", "-i", image_path]

        has_ass_file = bool(ass_subtitle_path and os.path.exists(ass_subtitle_path))
        use_libass = has_ass_file and cls._has_libass()
        extra_inputs: list[str] = []
        cap_chain = ""
        cur_label = "top_done"

        if has_ass_file and not use_libass:
            # Portable Pillow right-column caption overlays (works even when FFmpeg lacks libass, e.g. macOS Homebrew)
            events = cls._parse_ass_dialogues(ass_subtitle_path)
            cap_x = int(width * 0.56)
            cap_y = band_y + (band_h - 240) // 2
            for ci, (st, en, txt) in enumerate(events):
                cpng = os.path.join(work_dir, f"{stem}_cap_{ci:02d}.png")
                cls._render_caption_box_png(txt, cpng, box_w=int(width * 0.40), box_h=240)
                in_idx = 3 + ci
                extra_inputs.extend(["-loop", "1", "-i", cpng])
                next_label = f"cap_{ci}"
                cap_chain += (
                    f"[{cur_label}][{in_idx}:v]overlay={cap_x}:{cap_y}:shortest=1:"
                    f"enable='between(t,{st:.3f},{en:.3f})'[{next_label}];"
                )
                cur_label = next_label

        sub_filter = f",ass='{cls._escape_ass_path(ass_subtitle_path)}'" if use_libass else ""
        fade_tail = ""
        # No black fade-in on Frame 0 so TikTok/Shorts auto-cover is never black
        if is_last and duration > 0.6:
            fade_tail += f",fade=t=out:st={max(0.1, duration - 0.35):.3f}:d=0.35"

        filter_complex = (
            f"color=c=black:s={width}x{height}:r={cls.FPS}:d={duration:.3f}[bg];"
            f"[0:v]scale={band_w}:{band_h}:force_original_aspect_ratio=increase:flags=fast_bilinear,"
            f"crop={band_w}:{band_h},"
            f"eq=contrast=1.08:saturation=0.90:brightness=-0.04,format=rgba[fg_rgb];"
            f"[1:v]format=gray[msk];"
            f"[fg_rgb][msk]alphamerge[fg_soft];"
            f"[bg][fg_soft]overlay=0:{band_y}:shortest=1[mid];"
            f"[mid][2:v]overlay=0:0:shortest=1[{cur_label if not cap_chain else 'top_done'}];"
            f"{cap_chain}"
            f"[{cur_label}]null{sub_filter}{fade_tail},format=yuv420p[vout]"
        )

        cmd = [
            "ffmpeg", "-y",
            "-threads", "1",
            *src_args,
            "-loop", "1", "-i", mask_png,
            "-loop", "1", "-i", overlay_png,
            *extra_inputs,
            "-t", f"{duration:.3f}",
            "-filter_complex", filter_complex,
            "-map", "[vout]",
            "-an",
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.2",
            "-preset", "superfast", "-crf", "22",
            "-pix_fmt", "yuv420p", "-r", str(cls.FPS),
            "-video_track_timescale", "60000", "-threads", "1",
            output_path,
        ]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120)
        if res.returncode != 0:
            raise RuntimeError(
                f"Dark-Authority 60fps render failed: {res.stderr.decode('utf-8', 'ignore')[-400:]}"
            )
        return output_path

    @classmethod
    def _draw_doodle_wallpaper(
        cls, draw: Any, x0: int, y0: int, w: int, h: int, color: tuple
    ) -> None:
        """Draws subtle low-opacity hand-drawn chalkboard doodle icons (books, coins, stars, arrows) like @tuduysachhay.net."""
        step_x, step_y = 148, 126
        idx = 0
        for row, cy in enumerate(range(y0 + 54, y0 + h - 30, step_y)):
            offset = (step_x // 2) if (row % 2 == 1) else 0
            for cx in range(x0 + 64 + offset, x0 + w - 40, step_x):
                kind = idx % 5
                if kind == 0:
                    # Open book outline
                    draw.rectangle((cx - 26, cy - 16, cx, cy + 16), outline=color, width=2)
                    draw.rectangle((cx, cy - 16, cx + 26, cy + 16), outline=color, width=2)
                elif kind == 1:
                    # Coin / circle with inner ring
                    draw.ellipse((cx - 20, cy - 20, cx + 20, cy + 20), outline=color, width=2)
                    draw.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), outline=color, width=2)
                elif kind == 2:
                    # Lightbulb / idea spark
                    draw.ellipse((cx - 15, cy - 22, cx + 15, cy + 8), outline=color, width=2)
                    draw.line((cx - 8, cy + 12, cx + 8, cy + 12), fill=color, width=2)
                    draw.line((cx, cy - 32, cx, cy - 26), fill=color, width=2)
                elif kind == 3:
                    # Upward trend arrow
                    draw.line((cx - 20, cy + 14, cx - 4, cy - 2, cx + 6, cy + 6, cx + 20, cy - 14), fill=color, width=2)
                    draw.line((cx + 10, cy - 14, cx + 20, cy - 14, cx + 20, cy - 4), fill=color, width=2)
                else:
                    # Sparkle / diamond
                    draw.polygon([(cx, cy - 16), (cx + 12, cy), (cx, cy + 16), (cx - 12, cy)], outline=color, width=2)
                idx += 1

    @classmethod
    def _paste_tilted_badge(
        cls, canvas: Image.Image, text: str, center_xy: tuple[int, int], fill: tuple, text_fill: tuple, angle: float = -3.5, font_size: int = 26
    ) -> None:
        font = cls._load_ui_font(font_size, bold=True)
        tmp_draw = ImageDraw.Draw(canvas)
        bb = tmp_draw.textbbox((0, 0), text, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pw, ph = tw + 34, th + 20
        badge = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        bd = ImageDraw.Draw(badge)
        bd.rounded_rectangle((0, 0, pw - 1, ph - 1), radius=12, fill=fill)
        bd.text((17, 9), text, font=font, fill=text_fill)
        rot = badge.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
        canvas.alpha_composite(rot, (center_xy[0] - rot.width // 2, center_xy[1] - rot.height // 2))

    @classmethod
    def build_book_insight_frame_png(
        cls,
        output_png_path: str,
        width: int = 1080,
        height: int = 1920,
        book_meta: Optional[Dict[str, Any]] = None,
        illustration_path: Optional[str] = None,
        bento_active_idx: int = -1,
    ) -> str:
        """Builds the @tuduysachhay.net 9:16 pure-black wrapper + 16:9 chalkboard/teal/bento explainer frame."""
        meta = book_meta or {}
        board_w = width
        board_h = int(width * 9 / 16)  # 608px on 1080w
        board_y = 632  # Exact centered 16:9 frame inside 9:16 pure-black canvas

        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 255))
        draw = ImageDraw.Draw(canvas)

        # 1. Persistent 9:16 Black Wrapper Typography
        top_hook = str(meta.get("wrapper_top") or "Đừng xem video AI nữa").strip()
        chapter_lbl = str(meta.get("chapter_label") or meta.get("chapter_tag") or "Mở đầu").strip()
        bot_hook = str(meta.get("wrapper_bottom") or "Hãy xem video này").strip()

        f_wrap_top = cls._load_ui_font(56, bold=True)
        f_chap = cls._load_ui_font(34, bold=True)
        f_wrap_bot = cls._load_ui_font(46, bold=False)

        for txt, fnt, y_pos, col in (
            (top_hook, f_wrap_top, 468, (255, 255, 255, 255)),
            (chapter_lbl, f_chap, 566, (238, 242, 246, 255)),
            (bot_hook, f_wrap_bot, board_y + board_h + 72, (186, 194, 206, 255)),
        ):
            bb = draw.textbbox((0, 0), txt, font=fnt)
            tw = bb[2] - bb[0]
            draw.text(((width - tw) // 2, y_pos), txt, font=fnt, fill=col)

        # 2. 16:9 Board Background (Teal Cover / Dark Chalkboard / Bento Recap)
        template = str(meta.get("board_template") or "chalkboard").lower().strip()
        is_cover = template == "cover"
        bg_col = (14, 92, 99, 255) if is_cover else (15, 17, 19, 255)
        doodle_col = (255, 255, 255, 24) if is_cover else (255, 255, 255, 16)

        board_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        bd = ImageDraw.Draw(board_layer)
        bd.rectangle((0, board_y, board_w, board_y + board_h), fill=bg_col)
        cls._draw_doodle_wallpaper(bd, 0, board_y, board_w, board_h, doodle_col)
        # Subtle top & bottom 1px hairline border framing the 16:9 viewport
        bd.line((0, board_y, width, board_y), fill=(42, 48, 56, 255), width=2)
        bd.line((0, board_y + board_h, width, board_y + board_h), fill=(42, 48, 56, 255), width=2)
        canvas.alpha_composite(board_layer)
        draw = ImageDraw.Draw(canvas)

        if template == "bento_recap":
            # 2x2 Bento Grid Recap matching @tuduysachhay.net "Tổng kết"
            items = meta.get("bento_items") or [
                "1. GIÀU = TIỀN CHƯA TIÊU",
                "2. CẮT BẪY NÂNG LỐI SỐNG",
                "3. QUỸ DỰ PHÒNG = TỰ DO",
                "4. ĐỀU ĐẶN ĐỂ LÃI KÉP CHẠY",
            ]
            items = list(items)[:4]
            f_card = cls._load_ui_font(31, bold=True)
            f_hdr = cls._load_ui_font(26, bold=True)
            book_badge = str(meta.get("book_title") or "TỔNG KẾT SÁCH HAY").upper()
            bb = draw.textbbox((0, 0), book_badge, font=f_hdr)
            draw.text(((width - (bb[2] - bb[0])) // 2, board_y + 24), book_badge, font=f_hdr, fill=(148, 163, 184, 255))

            pad_x, gap_x, gap_y = 44, 24, 24
            cw = (width - pad_x * 2 - gap_x) // 2
            ch = 218
            start_y = board_y + 78
            for ci, raw_label in enumerate(items):
                col_i, row_i = ci % 2, ci // 2
                cx1 = pad_x + col_i * (cw + gap_x)
                cy1 = start_y + row_i * (ch + gap_y)
                active = (ci == bento_active_idx) or (bento_active_idx < 0 and ci == 0)
                if active:
                    fill_c = (255, 255, 255, 255)
                    out_c = (59, 130, 246, 255)
                    txt_c = (15, 23, 42, 255)
                    bw = 5
                else:
                    fill_c = (26, 30, 36, 255)
                    out_c = (51, 58, 70, 255)
                    txt_c = (203, 213, 225, 255)
                    bw = 2
                draw.rounded_rectangle((cx1, cy1, cx1 + cw, cy1 + ch), radius=20, fill=fill_c, outline=out_c, width=bw)
                lines = textwrap.wrap(str(raw_label).upper(), width=20)[:3]
                lh_list = [draw.textbbox((0, 0), ln, font=f_card)[3] - draw.textbbox((0, 0), ln, font=f_card)[1] for ln in lines]
                tot_h = sum(lh_list) + 12 * max(0, len(lines) - 1)
                ty = cy1 + (ch - tot_h) // 2
                for ln, lh in zip(lines, lh_list):
                    lw = draw.textbbox((0, 0), ln, font=f_card)[2] - draw.textbbox((0, 0), ln, font=f_card)[0]
                    draw.text((cx1 + (cw - lw) // 2, ty), ln, font=f_card, fill=txt_c)
                    ty += lh + 12
        else:
            # Right-side bespoke 2D editorial cartoon illustration (feathered smoothly into chalkboard!)
            if illustration_path and os.path.exists(illustration_path):
                ill = Image.open(illustration_path).convert("RGBA")
                ill_w, ill_h = 440, 490
                ill = ImageOps.fit(ill, (ill_w, ill_h), method=Image.Resampling.LANCZOS)
                # Rounded corner + soft edge feather so illustration integrates seamlessly on board
                mask = Image.new("L", (ill_w, ill_h), 0)
                md = ImageDraw.Draw(mask)
                md.rounded_rectangle((6, 6, ill_w - 6, ill_h - 6), radius=26, fill=255)
                ill.putalpha(mask)
                ix, iy = width - ill_w - 36, board_y + (board_h - ill_h) // 2
                if is_cover:
                    draw.rounded_rectangle((ix - 5, iy - 5, ix + ill_w + 5, iy + ill_h + 5), radius=28, outline=(255, 255, 255, 110), width=3)
                canvas.alpha_composite(ill, (ix, iy))

            # Left-side editorial headline + tilted red badge + yellow pill / comic speech bubble
            left_x = 46
            left_w = 530
            cursor_y = board_y + 66

            red_badge = str(meta.get("red_badge") or "").strip()
            if red_badge:
                cls._paste_tilted_badge(
                    canvas,
                    red_badge.upper(),
                    center_xy=(left_x + min(245, len(red_badge) * 9 + 40), cursor_y + 24),
                    fill=(225, 29, 72, 255),
                    text_fill=(255, 255, 255, 255),
                    angle=-2.8,
                    font_size=24,
                )
                cursor_y += 78

            headline = str(meta.get("board_headline") or meta.get("headline") or "").strip().upper()
            hl_color = (250, 204, 21, 255) if is_cover else (
                (74, 222, 128, 255) if str(meta.get("headline_tone", "")).lower() == "mint" else (248, 250, 252, 255)
            )
            f_hl = cls._load_ui_font(44 if is_cover else 40, bold=True)
            hl_lines = textwrap.wrap(headline, width=18)[:4]
            for li, ln in enumerate(hl_lines):
                col_now = (255, 255, 255, 255) if (is_cover and li < 2) else hl_color
                if is_cover:
                    for ox, oy in ((-2, 0), (2, 0), (0, -2), (0, 2), (2, 3)):
                        draw.text((left_x + ox, cursor_y + oy), ln, font=f_hl, fill=(8, 15, 20, 235))
                draw.text((left_x, cursor_y), ln, font=f_hl, fill=col_now)
                bb = draw.textbbox((0, 0), ln, font=f_hl)
                cursor_y += (bb[3] - bb[1]) + 14

            yellow_pill = str(meta.get("yellow_pill") or "").strip()
            if yellow_pill:
                cursor_y += 14
                f_pill = cls._load_ui_font(24, bold=True)
                p_txt = yellow_pill.upper()
                bb = draw.textbbox((0, 0), p_txt, font=f_pill)
                pw, ph = min(left_w, (bb[2] - bb[0]) + 30), (bb[3] - bb[1]) + 18
                draw.rounded_rectangle((left_x, cursor_y, left_x + pw, cursor_y + ph), radius=8, fill=(229, 213, 139, 255))
                draw.text((left_x + 15, cursor_y + 8), p_txt, font=f_pill, fill=(17, 17, 17, 255))
                cursor_y += ph + 14

            olive_pill = str(meta.get("olive_pill") or "").strip()
            if olive_pill:
                f_pill = cls._load_ui_font(24, bold=True)
                o_txt = olive_pill.upper()
                bb = draw.textbbox((0, 0), o_txt, font=f_pill)
                pw, ph = min(left_w, (bb[2] - bb[0]) + 30), (bb[3] - bb[1]) + 18
                draw.rounded_rectangle((left_x, cursor_y, left_x + pw, cursor_y + ph), radius=8, fill=(143, 163, 104, 255))
                draw.text((left_x + 15, cursor_y + 8), o_txt, font=f_pill, fill=(17, 17, 17, 255))
                cursor_y += ph + 14

            speech = str(meta.get("speech_bubble") or "").strip()
            if speech:
                cursor_y += 10
                f_sp = cls._load_ui_font(24, bold=True)
                sp_lines = textwrap.wrap(f'"{speech.upper()}"', width=26)[:2]
                max_lw = max(draw.textbbox((0, 0), ln, font=f_sp)[2] for ln in sp_lines)
                box_w = min(left_w, max_lw + 36)
                box_h = len(sp_lines) * 34 + 24
                draw.rounded_rectangle(
                    (left_x, cursor_y, left_x + box_w, cursor_y + box_h),
                    radius=16,
                    fill=(255, 255, 255, 248),
                    outline=(30, 41, 59, 255),
                    width=2,
                )
                # Speech bubble pointer toward right-hand cartoon character
                draw.polygon(
                    [(left_x + box_w - 2, cursor_y + box_h // 2 - 10), (left_x + box_w + 18, cursor_y + box_h // 2), (left_x + box_w - 2, cursor_y + box_h // 2 + 10)],
                    fill=(255, 255, 255, 248),
                )
                sy = cursor_y + 12
                for ln in sp_lines:
                    draw.text((left_x + 18, sy), ln, font=f_sp, fill=(15, 23, 42, 255))
                    sy += 34

            book_tag = str(meta.get("book_title") or "").strip()
            if book_tag and not is_cover:
                f_bk = cls._load_ui_font(22, bold=False)
                draw.text((left_x, board_y + board_h - 42), f"Sách: {book_tag}", font=f_bk, fill=(148, 163, 184, 235))

        os.makedirs(os.path.dirname(os.path.abspath(output_png_path)), exist_ok=True)
        canvas.convert("RGB").save(output_png_path, format="PNG")
        return output_png_path

    @classmethod
    def render_book_insight_clip(
        cls,
        image_path: str,
        output_path: str,
        duration: float,
        width: int = 1080,
        height: int = 1920,
        ass_subtitle_path: Optional[str] = None,
        book_meta: Optional[Dict[str, Any]] = None,
        is_first: bool = False,
        is_last: bool = False,
    ) -> str:
        """Renders @tuduysachhay.net 9:16 pure-black wrapper + 16:9 chalkboard/bento explainer @ 60 FPS."""
        work_dir = os.path.dirname(os.path.abspath(output_path))
        stem = os.path.splitext(os.path.basename(output_path))[0]
        meta = dict(book_meta or {})
        template = str(meta.get("board_template") or ("bento_recap" if is_last else ("cover" if is_first else "chalkboard"))).lower()
        meta["board_template"] = template

        extra_inputs: list[str] = []
        fc_parts: list[str] = []

        if template == "bento_recap":
            # Progressive 4-card bento highlight across duration!
            n_cards = min(4, max(1, len(meta.get("bento_items") or [1, 2, 3, 4])))
            seg_d = duration / n_cards
            base_png = os.path.join(work_dir, f"{stem}_bento_0.png")
            cls.build_book_insight_frame_png(base_png, width=width, height=height, book_meta=meta, bento_active_idx=0)
            cur_label = "0:v"
            in_counter = 1
            for bi in range(1, n_cards):
                bpng = os.path.join(work_dir, f"{stem}_bento_{bi}.png")
                cls.build_book_insight_frame_png(bpng, width=width, height=height, book_meta=meta, bento_active_idx=bi)
                extra_inputs.extend(["-loop", "1", "-i", bpng])
                st = bi * seg_d
                en = duration + 0.1
                nxt = f"bento_{bi}"
                fc_parts.append(f"[{cur_label}][{in_counter}:v]overlay=0:0:shortest=1:enable='between(t,{st:.3f},{en:.3f})'[{nxt}]")
                cur_label = nxt
                in_counter += 1
        else:
            use_hand_draw = bool(meta.get("hand_draw", True)) and bool(image_path and os.path.exists(image_path))
            if use_hand_draw:
                board_no_art_png = os.path.join(work_dir, f"{stem}_board_no_art.png")
                cls.build_book_insight_frame_png(
                    board_no_art_png, width=width, height=height, book_meta=meta, illustration_path=""
                )
                board_h = int(round(width * 9 / 16))
                board_y = (height - board_h) // 2
                ill_w, ill_h = 440, 490
                ix, iy = width - ill_w - 36, board_y + (board_h - ill_h) // 2

                has_ass = bool(ass_subtitle_path and os.path.exists(ass_subtitle_path))
                use_libass = has_ass and cls._has_libass()
                cap_events: list[tuple[float, float, str]] = []
                if has_ass and not use_libass:
                    for ci, (st, en, txt) in enumerate(cls._parse_ass_dialogues(ass_subtitle_path)):
                        cpng = os.path.join(work_dir, f"{stem}_sub_{ci:02d}.png")
                        cls._render_book_caption_png(txt, cpng, width=width)
                        cap_events.append((st, en, cpng))

                from app.workers.ffmpeg_engine.whiteboard_hand_animator import render_whiteboard_hand_clip

                return render_whiteboard_hand_clip(
                    board_without_art_png=board_no_art_png,
                    illustration_path=image_path,
                    output_path=output_path,
                    duration=duration,
                    width=width,
                    height=height,
                    ill_box=(ix, iy, ill_w, ill_h),
                    is_cover=(template == "cover"),
                    ass_subtitle_path=ass_subtitle_path,
                    caption_events=cap_events,
                    is_first=is_first,
                    is_last=is_last,
                    render_fps=30,
                    output_fps=cls.FPS,
                    use_libass=use_libass,
                    escaped_ass_path=cls._escape_ass_path(ass_subtitle_path) if use_libass else "",
                )

            base_png = os.path.join(work_dir, f"{stem}_board.png")
            cls.build_book_insight_frame_png(
                base_png, width=width, height=height, book_meta=meta, illustration_path=image_path
            )
            cur_label = "0:v"
            in_counter = 1

        # Burn clean white captions in the lower black letterbox (above TikTok's bottom handle/caption UI)
        has_ass = bool(ass_subtitle_path and os.path.exists(ass_subtitle_path))
        use_libass = has_ass and cls._has_libass()
        if has_ass and not use_libass:
            events = cls._parse_ass_dialogues(ass_subtitle_path)
            for ci, (st, en, txt) in enumerate(events):
                cpng = os.path.join(work_dir, f"{stem}_sub_{ci:02d}.png")
                cls._render_book_caption_png(txt, cpng, width=width)
                extra_inputs.extend(["-loop", "1", "-i", cpng])
                nxt = f"sub_{ci}"
                fc_parts.append(
                    f"[{cur_label}][{in_counter}:v]overlay=0:1428:shortest=1:enable='between(t,{st:.3f},{en:.3f})'[{nxt}]"
                )
                cur_label = nxt
                in_counter += 1

        sub_filter = f",ass='{cls._escape_ass_path(ass_subtitle_path)}'" if use_libass else ""
        fade_tail = ""
        if is_last and duration > 0.6:
            fade_tail += f",fade=t=out:st={max(0.1, duration - 0.35):.3f}:d=0.35"

        fc_parts.append(f"[{cur_label}]fps={cls.FPS}{sub_filter}{fade_tail},format=yuv420p[vout]")
        cmd = [
            "ffmpeg", "-y", "-threads", "1",
            "-loop", "1", "-framerate", "30", "-i", base_png,
            *extra_inputs,
            "-t", f"{duration:.3f}",
            "-filter_complex", ";".join(fc_parts),
            "-map", "[vout]", "-an",
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.2",
            "-preset", "superfast", "-crf", "21",
            "-pix_fmt", "yuv420p", "-r", str(cls.FPS),
            "-video_track_timescale", "60000", "-threads", "1",
            output_path,
        ]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120)
        if res.returncode != 0:
            raise RuntimeError(f"Book-Insight 60fps render failed: {res.stderr.decode('utf-8', 'ignore')[-400:]}")
        return output_path

    @classmethod
    def _render_book_caption_png(cls, text: str, out_png: str, width: int = 1080) -> str:
        """Renders crisp white lower-bar subtitles matching @tuduysachhay.net (safe above TikTok bottom HUD)."""
        img = Image.new("RGBA", (width, 130), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        font = cls._load_ui_font(36, bold=True)
        lines = textwrap.wrap(text.strip(), width=34)[:2]
        y = 16
        for ln in lines:
            bb = draw.textbbox((0, 0), ln, font=font)
            lw, lh = bb[2] - bb[0], bb[3] - bb[1]
            x = max(56, (width - lw) // 2)
            # Subtle dark pill behind subtitle for crystal readability
            draw.rounded_rectangle((x - 16, y - 6, x + lw + 16, y + lh + 10), radius=10, fill=(14, 16, 20, 210))
            draw.text((x, y), ln, font=font, fill=(248, 250, 252, 255))
            y += lh + 16
        img.save(out_png, format="PNG")
        return out_png

    @staticmethod
    def _parse_hex_rgb(hex_color: str, default: tuple[int, int, int] = (249, 185, 98)) -> tuple[int, int, int]:
        h = (hex_color or "").strip().lstrip("#")
        if len(h) == 6:
            try:
                return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
            except ValueError:
                pass
        return default

    @classmethod
    def _multiply_blend_ink_doodle(
        cls, canvas_rgb: Image.Image, doodle_path: str, box_size: int = 820, center_y: int = 960
    ) -> Image.Image:
        """Multiply-blends a black-ink-on-white doodle seamlessly onto warm golden paper with zero box edges."""
        if not doodle_path or not os.path.exists(doodle_path):
            return canvas_rgb
        doodle = Image.open(doodle_path).convert("RGB")
        doodle = ImageOps.fit(doodle, (box_size, box_size), method=Image.Resampling.LANCZOS)
        d_arr = np.asarray(doodle, dtype=np.float32)

        # Cleanly push near-white paper background (>226) to pure 255 while keeping crisp dark ink & soft accent pops
        lum = 0.299 * d_arr[:, :, 0] + 0.587 * d_arr[:, :, 1] + 0.114 * d_arr[:, :, 2]
        white_mask = lum > 226.0
        d_arr[white_mask] = 255.0
        # Soft feather along the outer 18px perimeter so stray edge pixels never create a visible rectangle
        h, w = d_arr.shape[:2]
        yy = np.minimum(np.arange(h), h - 1 - np.arange(h))[:, None]
        xx = np.minimum(np.arange(w), w - 1 - np.arange(w))[None, :]
        edge = np.clip(np.minimum(xx, yy) / 18.0, 0.0, 1.0)[:, :, None]
        d_arr = 255.0 - (255.0 - d_arr) * edge

        c_arr = np.asarray(canvas_rgb, dtype=np.float32).copy()
        cw, ch = canvas_rgb.size
        x0 = (cw - box_size) // 2
        y0 = max(0, min(ch - box_size, center_y - box_size // 2))
        roi = c_arr[y0 : y0 + box_size, x0 : x0 + box_size]
        blended = (roi * d_arr) / 255.0
        c_arr[y0 : y0 + box_size, x0 : x0 + box_size] = np.clip(blended, 0, 255)
        return Image.fromarray(c_arr.astype(np.uint8), mode="RGB")

    @classmethod
    def build_stick_explainer_frame_png(
        cls,
        output_png_path: str,
        width: int = 1080,
        height: int = 1920,
        stick_meta: Optional[Dict[str, Any]] = None,
        illustration_path: Optional[str] = None,
    ) -> str:
        """Builds the @gonaox-style warm golden 9:16 stick-figure explainer frame with bold black typography."""
        meta = stick_meta or {}
        bg_rgb = cls._parse_hex_rgb(str(meta.get("bg_hex") or "#F9B962"))
        canvas = Image.new("RGB", (width, height), bg_rgb)

        # 1. Multiply-blend ink doodle seamlessly in the center (y~550..1370)
        canvas = cls._multiply_blend_ink_doodle(
            canvas, illustration_path or "", box_size=int(width * 0.76), center_y=int(height * 0.505)
        )
        draw = ImageDraw.Draw(canvas)

        # 2. Subtle top story progress bar
        progress = float(meta.get("progress_ratio", 0.0) or 0.0)
        if 0.0 < progress <= 1.0:
            bar_x1, bar_x2, bar_y = 88, width - 88, 168
            draw.rounded_rectangle((bar_x1, bar_y, bar_x2, bar_y + 10), radius=5, fill=(216, 152, 68))
            fill_x2 = bar_x1 + max(14, int((bar_x2 - bar_x1) * progress))
            draw.rounded_rectangle((bar_x1, bar_y, fill_x2, bar_y + 10), radius=5, fill=(20, 20, 20))

        # 3. Minimalist black-outline step pill (e.g. "GÕ NÃO • MẸO 1/3")
        step_badge = str(meta.get("step_badge") or "").strip().upper()
        hl_y = 300
        if step_badge:
            f_pill = cls._load_ui_font(26, bold=True)
            bb = draw.textbbox((0, 0), step_badge, font=f_pill)
            pw, ph = (bb[2] - bb[0]) + 40, (bb[3] - bb[1]) + 18
            px1, py1 = (width - pw) // 2, 224
            draw.rounded_rectangle(
                (px1, py1, px1 + pw, py1 + ph),
                radius=22,
                fill=(255, 245, 224),
                outline=(20, 20, 20),
                width=3,
            )
            draw.text((px1 + 20, py1 + 8), step_badge, font=f_pill, fill=(20, 20, 20))
            hl_y = py1 + ph + 38

        # 4. Signature @gonaox bold black uppercase headline centered in upper third
        headline = str(meta.get("headline") or meta.get("board_headline") or "").strip().upper()
        if headline:
            f_hl = cls._load_ui_font(56, bold=True)
            lines = textwrap.wrap(headline, width=21)[:3]
            y = hl_y
            max_lw = 0
            for ln in lines:
                bb = draw.textbbox((0, 0), ln, font=f_hl)
                lw, lh = bb[2] - bb[0], bb[3] - bb[1]
                max_lw = max(max_lw, lw)
                draw.text(((width - lw) // 2, y), ln, font=f_hl, fill=(18, 18, 18))
                y += lh + 16
            # Subtle minimalist marker underline below headline
            ul_w = min(int(max_lw * 0.55), 340)
            if ul_w > 60:
                ux1 = (width - ul_w) // 2
                draw.rounded_rectangle((ux1, y + 6, ux1 + ul_w, y + 13), radius=4, fill=(18, 18, 18))

        os.makedirs(os.path.dirname(os.path.abspath(output_png_path)), exist_ok=True)
        canvas.save(output_png_path, format="PNG")
        return output_png_path

    @classmethod
    def _render_stick_caption_png(cls, text: str, out_png: str, width: int = 1080) -> str:
        """Renders crisp Safe-Zone dark-ink captions on warm-cream comic pill (avoids TikTok right icons & bottom HUD)."""
        img = Image.new("RGBA", (width, 160), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        font = cls._load_ui_font(40, bold=True)
        lines = textwrap.wrap(text.strip(), width=26)[:2]
        y = 14
        safe_left, safe_right = 76, width - 172
        safe_w = safe_right - safe_left
        for ln in lines:
            bb = draw.textbbox((0, 0), ln, font=font)
            lw, lh = bb[2] - bb[0], bb[3] - bb[1]
            x = safe_left + max(0, (safe_w - lw) // 2)
            draw.rounded_rectangle(
                (x - 20, y - 8, x + lw + 20, y + lh + 12),
                radius=14,
                fill=(255, 247, 230, 242),
                outline=(20, 20, 20, 230),
                width=3,
            )
            draw.text((x, y), ln, font=font, fill=(18, 18, 18, 255))
            y += lh + 24
        img.save(out_png, format="PNG")
        return out_png

    @classmethod
    def render_stick_explainer_clip(
        cls,
        image_path: str,
        output_path: str,
        duration: float,
        width: int = 1080,
        height: int = 1920,
        ass_subtitle_path: Optional[str] = None,
        stick_meta: Optional[Dict[str, Any]] = None,
        is_first: bool = False,
        is_last: bool = False,
    ) -> str:
        """Renders @gonaox-style warm golden 9:16 stick-figure explainer @ 60 FPS with subtle alive micro-zoom."""
        work_dir = os.path.dirname(os.path.abspath(output_path))
        stem = os.path.splitext(os.path.basename(output_path))[0]
        base_png = os.path.join(work_dir, f"{stem}_stick_board.png")
        cls.build_stick_explainer_frame_png(
            base_png, width=width, height=height, stick_meta=stick_meta, illustration_path=image_path
        )

        # Gentle 60 FPS alive zoom (1.00 -> 1.032) so sketch feels dynamically edited like CapCut
        total_frames = max(1, int(round(duration * cls.FPS)))
        fc_parts: list[str] = [
            f"[0:v]scale={int(width * 1.06)}:{int(height * 1.06)}:flags=bicubic,"
            f"zoompan=z='1+0.032*on/{total_frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={total_frames}:s={width}x{height}:fps={cls.FPS}[base_z]"
        ]
        cur_label = "base_z"
        extra_inputs: list[str] = []
        in_counter = 1

        has_ass = bool(ass_subtitle_path and os.path.exists(ass_subtitle_path))
        if has_ass:
            events = cls._parse_ass_dialogues(ass_subtitle_path)
            for ci, (st, en, txt) in enumerate(events):
                cpng = os.path.join(work_dir, f"{stem}_ssub_{ci:02d}.png")
                cls._render_stick_caption_png(txt, cpng, width=width)
                extra_inputs.extend(["-loop", "1", "-i", cpng])
                nxt = f"ssub_{ci}"
                fc_parts.append(
                    f"[{cur_label}][{in_counter}:v]overlay=0:1395:shortest=1:enable='between(t,{st:.3f},{en:.3f})'[{nxt}]"
                )
                cur_label = nxt
                in_counter += 1

        fade_tail = ""
        if is_last and duration > 0.6:
            fade_tail += f",fade=t=out:st={max(0.1, duration - 0.35):.3f}:d=0.35"

        fc_parts.append(f"[{cur_label}]null{fade_tail},format=yuv420p[vout]")
        cmd = [
            "ffmpeg", "-y", "-threads", "1",
            "-i", base_png,
            *extra_inputs,
            "-t", f"{duration:.3f}",
            "-filter_complex", ";".join(fc_parts),
            "-map", "[vout]", "-an",
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.2",
            "-preset", "superfast", "-crf", "21",
            "-pix_fmt", "yuv420p", "-r", str(cls.FPS),
            "-video_track_timescale", "60000", "-threads", "1",
            output_path,
        ]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120)
        if res.returncode != 0:
            raise RuntimeError(f"Stick-Explainer 60fps render failed: {res.stderr.decode('utf-8', 'ignore')[-400:]}")
        return output_path

    @classmethod
    def render_scene_clip(
        cls,
        image_path: str,
        output_path: str,
        duration: float,
        width: int = 1080,
        height: int = 1920,
        camera_motion: str = "zoom_in",
        style_mode: str = "ghibli_2d",
        brand_name: str = "TKH STUDIO",
        chapter_tag: str = "CẢNH 01",
        speaker_name: str = "Dẫn chuyện",
        speaker_role: str = "narrator",
        ass_subtitle_path: Optional[str] = None,
        motion_video_path: Optional[str] = None,
        pip_broll_path: Optional[str] = None,
        live_video_path: Optional[str] = None,
        beat_type: str = "setup",
        is_first: bool = False,
        is_last: bool = False,
        authority_meta: Optional[Dict[str, Any]] = None,
    ) -> str:
        base_no_ext, ext = os.path.splitext(image_path)

        # 0a. Stick-Figure Warm Golden Explainer Mode (@gonaox 226K-like style)
        if style_mode == "stick_explainer":
            return cls.render_stick_explainer_clip(
                image_path=image_path,
                output_path=output_path,
                duration=duration,
                width=width,
                height=height,
                ass_subtitle_path=ass_subtitle_path,
                stick_meta=authority_meta,
                is_first=is_first,
                is_last=is_last,
            )

        # 0b. Book-Insight Chalkboard Doodle Mode (@tuduysachhay.net 9:16 black wrapper + 16:9 chalkboard/bento)
        if style_mode == "book_insight":
            return cls.render_book_insight_clip(
                image_path=image_path,
                output_path=output_path,
                duration=duration,
                width=width,
                height=height,
                ass_subtitle_path=ass_subtitle_path,
                book_meta=authority_meta,
                is_first=is_first,
                is_last=is_last,
            )

        # 0b. Dark-Room Authority Mode (@jaxautomates 3-band #000000 layout + top UI cards + right-column captions)
        if style_mode == "dark_authority":
            if not live_video_path:
                for cand in (f"{base_no_ext}_live.mp4", f"{base_no_ext}.mp4"):
                    if os.path.exists(cand) and os.path.getsize(cand) > 15000:
                        live_video_path = cand
                        break
            return cls.render_dark_authority_clip(
                image_path=image_path,
                output_path=output_path,
                duration=duration,
                width=width,
                height=height,
                ass_subtitle_path=ass_subtitle_path,
                live_video_path=live_video_path,
                beat_type=beat_type,
                is_first=is_first,
                is_last=is_last,
                authority_meta=authority_meta,
            )

        # 1. Real Camera Footage Fast-Path (100% full-bleed live HD film at 60 FPS, zero AI faces!)
        if not live_video_path:
            for cand in (f"{base_no_ext}_live.mp4", f"{base_no_ext}.mp4"):
                if os.path.exists(cand) and os.path.getsize(cand) > 15000:
                    live_video_path = cand
                    break

        if live_video_path and os.path.exists(live_video_path):
            return cls._render_live_footage_clip(
                live_video_path=live_video_path,
                output_path=output_path,
                duration=duration,
                width=width,
                height=height,
                ass_subtitle_path=ass_subtitle_path,
                beat_type=beat_type,
                is_first=is_first,
                is_last=is_last,
            )

        # 2. Full-Bleed Native 9:16 Cinema / Animation Compositor (y=0..height, zero letterbox bars or UI clutter!)
        raw_candidate = f"{base_no_ext}_raw{ext}"
        src_path = raw_candidate if os.path.exists(raw_candidate) and os.path.getsize(raw_candidate) > 1000 else image_path
        src_pil = Image.open(src_path).convert("RGB")
        sw, sh = src_pil.size

        if not motion_video_path:
            auto_motion = f"{base_no_ext}_motion.mp4"
            if os.path.exists(auto_motion) and os.path.getsize(auto_motion) > 12000:
                motion_video_path = auto_motion

        motion_frames = cls._decode_motion_video_frames(motion_video_path, width, height) if motion_video_path else []

        # Soft optical lower-fifth shading (y = 78%..100%) so steady movie subtitles read naturally without boxes
        shade_1d = np.ones((height,), dtype=np.float32)
        y_shade_start = int(height * 0.78)
        shade_ramp = np.linspace(1.0, 0.70, height - y_shade_start, dtype=np.float32)
        shade_1d[y_shade_start:] = shade_ramp
        # Subtle top edge vignette (y = 0..7%)
        y_top_end = max(1, int(height * 0.07))
        shade_1d[:y_top_end] = np.linspace(0.86, 1.0, y_top_end, dtype=np.float32)
        shade_lut = (shade_1d[:, None, None] * 256.0).astype(np.uint16)

        total_frames = max(12, int(round(duration * cls.FPS)))
        target_aspect = width / float(height)

        if (sw / float(sh)) >= target_aspect:
            max_cw = sh * target_aspect
            max_ch = float(sh)
        else:
            max_cw = float(sw)
            max_ch = sw / target_aspect

        vf_args = []
        if ass_subtitle_path and os.path.exists(ass_subtitle_path):
            vf_args = ["-vf", f"ass='{cls._escape_ass_path(ass_subtitle_path)}'"]

        cmd = [
            "ffmpeg", "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{width}x{height}", "-pix_fmt", "rgb24",
            "-r", str(cls.FPS), "-i", "pipe:0",
            *vf_args,
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.2",
            "-preset", "superfast", "-crf", "22",
            "-pix_fmt", "yuv420p", "-r", str(cls.FPS),
            "-video_track_timescale", "60000", "-threads", os.getenv("FFMPEG_THREADS", "1"),
            output_path,
        ]

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        assert proc.stdin is not None

        try:
            n_mframes = len(motion_frames)
            for f_idx in range(total_frames):
                t = f_idx / float(cls.FPS)
                prog = f_idx / float(max(1, total_frames - 1))
                eased = 0.5 - 0.5 * math.cos(math.pi * prog)

                if n_mframes >= 8:
                    exact_pos = prog * (n_mframes - 1)
                    i0 = min(n_mframes - 1, int(exact_pos))
                    i1 = min(n_mframes - 1, i0 + 1)
                    frac = exact_pos - i0
                    if frac > 0.01 and i1 != i0:
                        w1 = int(frac * 256)
                        hero_u16 = ((motion_frames[i0] * (256 - w1)) + (motion_frames[i1] * w1)) >> 8
                    else:
                        hero_u16 = motion_frames[i0]
                else:
                    # Continuous, unhurried full-bleed cinema camera movement (no mid-scene jump-cuts or flashes!)
                    if camera_motion == "zoom_out":
                        scale = 1.095 - 0.085 * eased
                        cx, cy = sw * 0.5, sh * 0.49
                    elif camera_motion == "pan_right":
                        scale = 1.075
                        margin_x = max(0.0, (sw - max_cw / scale) * 0.45)
                        cx = sw * 0.5 - margin_x + (2.0 * margin_x * eased)
                        cy = sh * 0.49
                    elif camera_motion == "pan_left":
                        scale = 1.075
                        margin_x = max(0.0, (sw - max_cw / scale) * 0.45)
                        cx = sw * 0.5 + margin_x - (2.0 * margin_x * eased)
                        cy = sh * 0.49
                    elif camera_motion == "tilt_up":
                        scale = 1.075
                        margin_y = max(0.0, (sh - max_ch / scale) * 0.45)
                        cx = sw * 0.5
                        cy = sh * 0.5 + margin_y - (2.0 * margin_y * eased)
                    else:
                        scale = 1.01 + 0.085 * eased
                        cx, cy = sw * 0.5, sh * 0.49

                    cw = max_cw / scale
                    ch = max_ch / scale
                    x1 = max(0.0, min(sw - cw, cx - cw * 0.5))
                    y1 = max(0.0, min(sh - ch, cy - ch * 0.5))

                    hero_crop = src_pil.transform(
                        (width, height),
                        Image.Transform.EXTENT,
                        (x1, y1, x1 + cw, y1 + ch),
                        Image.Resampling.BILINEAR,
                    )
                    hero_u16 = np.asarray(hero_crop, dtype=np.uint16)

                # Apply soft optical lower-fifth shading for natural cinema subtitle legibility
                shaded = (hero_u16 * shade_lut) >> 8

                # Fade ONLY at very start of film (is_first) and very end of film (is_last) — seamless cuts in between!
                fade_gain = 1.0
                if is_first and t < 0.38:
                    fade_gain = 0.15 + 0.85 * (t / 0.38)
                elif is_last and (duration - t) < 0.48:
                    fade_gain = max(0.0, (duration - t) / 0.48)

                if fade_gain < 0.999:
                    frame = ((shaded * int(fade_gain * 256)) >> 8).astype(np.uint8)
                else:
                    frame = shaded.astype(np.uint8)

                proc.stdin.write(frame.tobytes())
        finally:
            proc.stdin.close()
            stderr_bytes = proc.stderr.read() if proc.stderr else b""
            ret = proc.wait(timeout=75)
            if ret != 0:
                raise RuntimeError(
                    f"Cinema25DCompositor FFmpeg error: {stderr_bytes.decode('utf-8', 'ignore')[-400:]}"
                )

        return output_path
