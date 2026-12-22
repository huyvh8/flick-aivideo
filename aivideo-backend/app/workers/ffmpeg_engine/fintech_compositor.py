import logging
import math
import os
import subprocess
from typing import Optional, Tuple

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _load_cropped_rgba_u16(path: str) -> Optional[Tuple[np.ndarray, np.ndarray, int, int, int, int]]:
    img = Image.open(path).convert("RGBA")
    bbox = img.getbbox()
    if not bbox:
        return None
    x0, y0, x1, y1 = bbox
    cropped = np.asarray(img.crop(bbox), dtype=np.uint16)
    rgb = cropped[:, :, :3]
    alpha = cropped[:, :, 3:4]
    return rgb, alpha, x0, y0, (x1 - x0), (y1 - y0)


def _paste_rgba_u16(
    canvas: np.ndarray,
    layer: Optional[Tuple[np.ndarray, np.ndarray, int, int, int, int]],
    opacity: float,
    dy: int = 0,
) -> None:
    if layer is None or opacity <= 0.005:
        return
    rgb, alpha, x0, y0, w, h = layer
    ch, cw, _ = canvas.shape

    dst_y0 = y0 + dy
    dst_y1 = dst_y0 + h
    src_y0 = 0
    src_y1 = h

    if dst_y0 < 0:
        src_y0 = -dst_y0
        dst_y0 = 0
    if dst_y1 > ch:
        src_y1 -= dst_y1 - ch
        dst_y1 = ch
    if dst_y0 >= dst_y1 or x0 >= cw:
        return

    dst_x1 = min(cw, x0 + w)
    src_x1 = dst_x1 - x0

    op_int = min(256, max(0, int(round(opacity * 256))))
    s_a = (alpha[src_y0:src_y1, 0:src_x1] * op_int) >> 8
    roi = canvas[dst_y0:dst_y1, x0:dst_x1].astype(np.uint16)
    s_rgb = rgb[src_y0:src_y1, 0:src_x1]

    blended = (roi * (255 - s_a) + s_rgb * s_a) // 255
    canvas[dst_y0:dst_y1, x0:dst_x1] = blended.astype(np.uint8)


class FintechCompositor:
    """Continuous-motion uint16 compositor: staggered reveal + continuous 3D levitation + live gold progress bar."""

    @classmethod
    def render_scene_clip(
        cls,
        bg_header_path: str,
        title_path: str,
        visual_path: str,
        metric_path: str,
        output_path: str,
        duration: float,
        width: int = 1080,
        height: int = 1920,
        fps: int = 60,
        is_first: bool = False,
        is_last: bool = False,
        timeout: int = 180,
    ) -> str:
        dur = max(2.2, round(float(duration), 3))
        total_frames = max(16, int(round(dur * fps)))

        bg_rgb = np.asarray(Image.open(bg_header_path).convert("RGB"), dtype=np.uint8)
        ttl_layer = _load_cropped_rgba_u16(title_path)
        vis_layer = _load_cropped_rgba_u16(visual_path)
        met_layer = _load_cropped_rgba_u16(metric_path)

        vf_args: list[str] = []
        if width != 1080 or height != 1920:
            vf_args = [
                "-vf",
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x050810",
            ]

        cmd = [
            "ffmpeg",
            "-y",
            "-f", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", "1080x1920",
            "-r", str(fps),
            "-i", "pipe:0",
            *vf_args,
            "-an",
            "-c:v", "libx264",
            "-threads", "2",
            "-profile:v", "high",
            "-level", "4.2",
            "-preset", "superfast",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-r", str(fps),
            "-video_track_timescale", "60000",
            output_path,
        ]

        # Precompute base canvas with Title + Metric + subtle progress track for steady phase
        base_steady = bg_rgb.copy()
        _paste_rgba_u16(base_steady, ttl_layer, 1.0, dy=0)
        _paste_rgba_u16(base_steady, met_layer, 1.0, dy=0)
        # Draw subtle dark progress track at y=1694..1698, x=78..1002
        base_steady[1694:1698, 78:1002] = (30, 41, 59)

        # Pre-cache the 19 integer vertical levitation positions (-9..+9 px) of the center visual
        levitation_frames: dict[int, np.ndarray] = {}
        for dy_val in range(-9, 10):
            f_arr = base_steady.copy()
            _paste_rgba_u16(f_arr, vis_layer, 1.0, dy=dy_val)
            levitation_frames[dy_val] = f_arr

        intro_end_t = 0.88
        outro_dur = 0.28
        fade_out_st = max(1.2, dur - outro_dur)
        bg_u16 = bg_rgb.astype(np.uint16)

        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            assert proc.stdin is not None
            last_bytes: Optional[bytes] = None

            for f_idx in range(total_frames):
                t = f_idx / fps
                prog_x = 78 + int(((f_idx + 1) / total_frames) * (1002 - 78))
                float_dy = max(-9, min(9, int(round(9.0 * math.sin(1.8 * t)))))

                in_steady = (t >= intro_end_t) and (t < fade_out_st)
                if in_steady:
                    # Reuse every odd frame during steady float to cut pipe bandwidth in half while keeping 24fps smooth!
                    if f_idx % 2 == 1 and last_bytes is not None:
                        proc.stdin.write(last_bytes)
                        continue
                    frame = levitation_frames[float_dy].copy()
                    frame[1694:1698, 78:prog_x] = (234, 197, 102)
                    last_bytes = frame.tobytes()
                    proc.stdin.write(last_bytes)
                    continue

                if t < intro_end_t:
                    frame = bg_rgb.copy()
                    p_ttl = _ease_out_cubic((t - 0.02) / 0.32)
                    _paste_rgba_u16(frame, ttl_layer, p_ttl, dy=int(round((1.0 - p_ttl) * 26)))

                    p_vis = _ease_out_cubic((t - 0.14) / 0.38)
                    _paste_rgba_u16(frame, vis_layer, p_vis, dy=float_dy + int(round((1.0 - p_vis) * 22)))

                    p_met = _ease_out_cubic((t - 0.42) / 0.38)
                    _paste_rgba_u16(frame, met_layer, p_met, dy=int(round((1.0 - p_met) * 28)))

                    frame[1694:1698, 78:1002] = (30, 41, 59)
                    frame[1694:1698, 78:prog_x] = (234, 197, 102)

                    # Start first slide at 60% brightness (never pure black thumbnail at 0:00!)
                    if is_first and t < 0.22:
                        k = int(round((0.60 + 0.40 * (t / 0.22)) * 256))
                        frame = ((frame.astype(np.uint16) * k) >> 8).astype(np.uint8)
                else:
                    # Outro dissolve: keeps TKH CAPITAL header locked on non-final slides
                    frac = min(1.0, (t - fade_out_st) / outro_dur)
                    w_bg = int(round(frac * 256))
                    w_fg = 256 - w_bg
                    fg_u16 = levitation_frames[float_dy].astype(np.uint16)
                    if is_last:
                        frame = ((fg_u16 * w_fg) >> 8).astype(np.uint8)
                    else:
                        frame = ((fg_u16 * w_fg + bg_u16 * w_bg) >> 8).astype(np.uint8)

                last_bytes = frame.tobytes()
                proc.stdin.write(last_bytes)

            proc.stdin.close()
            stderr_b = proc.stderr.read() if proc.stderr else b""
            ret = proc.wait(timeout=timeout)
        except Exception:
            proc.kill()
            raise

        if ret != 0:
            raise RuntimeError(f"FintechCompositor FFmpeg failed ({ret}): {stderr_b.decode('utf-8', errors='ignore')[-400:]}")

        if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
            raise RuntimeError(f"Rendered fintech clip missing or empty: {output_path}")

        return output_path
