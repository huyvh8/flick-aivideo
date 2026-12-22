"""Stroke-by-Stroke Whiteboard Hand-with-Pen Drawing Animator for Book Insight Reels.

Extracts actual foreground character/prop strokes from 2D cartoon illustrations,
orders them like a human illustrator (object-by-object, top-to-bottom nearest-neighbor),
and composites a realistic transparent hand-holding-pen tracing the artwork in sync
with the beat's voiceover narration — piped directly into FFmpeg at 60 FPS.
"""
from __future__ import annotations

import math
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

ASSETS_DIR = Path(__file__).resolve().parents[3] / "assets"
HAND_RAW_PATH = ASSETS_DIR / "hand_pen_raw.png"
HAND_RGBA_CACHE = ASSETS_DIR / "hand_pen_rgba.png"


def _build_fallback_hand_rgba(target_w: int = 340) -> Tuple[Image.Image, Tuple[int, int]]:
    """Clean vector fallback hand + white marker pen if photographic asset is unavailable."""
    w, h = 420, 420
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Sleek black/white stylus pointing toward upper-left (tip at ~24, 24)
    d.polygon([(24, 24), (58, 42), (42, 58)], fill=(250, 204, 21, 255))
    d.polygon([(42, 58), (58, 42), (255, 225), (230, 250)], fill=(241, 245, 249, 255), outline=(15, 23, 42, 255))
    d.polygon([(195, 195), (220, 170), (265, 215), (240, 240)], fill=(30, 41, 59, 255))
    # Stylized editorial hand gripping the marker from bottom-right
    d.rounded_rectangle((140, 125, 310, 265), radius=52, fill=(244, 194, 158, 255), outline=(140, 88, 60, 255), width=4)
    d.rounded_rectangle((220, 210, 415, 415), radius=48, fill=(238, 184, 146, 255), outline=(140, 88, 60, 255), width=4)
    # Cuff
    d.polygon([(290, 310), (420, 280), (420, 420), (310, 420)], fill=(30, 41, 59, 255))
    scale = target_w / float(w)
    out = img.resize((target_w, int(round(h * scale))), Image.Resampling.LANCZOS)
    return out, (int(round(24 * scale)), int(round(24 * scale)))


def load_hand_pen_asset(target_w: int = 330) -> Tuple[Image.Image, Tuple[int, int]]:
    """Load & chroma-key hand_pen_raw.png to clean transparent RGBA with exact upper-left pen-tip anchor."""
    if HAND_RAW_PATH.exists():
        raw = Image.open(HAND_RAW_PATH).convert("RGBA")
        arr = np.array(raw, dtype=np.float32)
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

        # Detect whether background is bright chroma green (#00FF00) or pure white
        border_sample = np.concatenate([arr[0, :, :3], arr[-1, :, :3], arr[:, 0, :3], arr[:, -1, :3]], axis=0)
        bg_med = np.median(border_sample, axis=0)
        if bg_med[1] > 150 and bg_med[1] > bg_med[0] * 1.35 and bg_med[1] > bg_med[2] * 1.35:
            # Green screen key + smooth spill suppression
            greenness = g - np.maximum(r, b)
            alpha = np.clip((55.0 - greenness) / 38.0, 0.0, 1.0)
            # Suppress green fringe on edge pixels
            spill = np.clip((g - np.maximum(r, b)) * 0.85, 0.0, 255.0)
            arr[:, :, 1] = np.clip(g - spill, 0.0, 255.0)
            arr[:, :, 3] = np.round(alpha * 255.0)
        else:
            # Distance-from-border-color key (fallback for solid non-green backgrounds)
            dist = np.sqrt(np.sum((arr[:, :, :3] - bg_med[None, None, :]) ** 2, axis=2))
            alpha = np.clip((dist - 22.0) / 28.0, 0.0, 1.0)
            arr[:, :, 3] = np.round(alpha * 255.0)

        cleaned = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")
        # Crop to opaque content bbox
        alpha_mask = cleaned.getchannel("A").point(lambda p: 255 if p > 35 else 0)
        bbox = alpha_mask.getbbox()
        if bbox:
            cleaned = cleaned.crop(bbox)
        # Scale proportionally to target_w
        cw, ch = cleaned.size
        if cw > 10 and ch > 10:
            new_h = max(10, int(round(ch * (target_w / float(cw)))))
            cleaned = cleaned.resize((target_w, new_h), Image.Resampling.LANCZOS)
            # Auto-detect exact pen tip: opaque pixel closest to upper-left corner (min x + y)
            a_np = np.array(cleaned.getchannel("A"))
            ys, xs = np.where(a_np > 140)
            if len(xs) > 0:
                tip_idx = int(np.argmin(xs + ys))
                tip_xy = (int(xs[tip_idx]), int(ys[tip_idx]))
            else:
                tip_xy = (16, 16)
            try:
                cleaned.save(HAND_RGBA_CACHE, format="PNG")
            except OSError:
                pass
            return cleaned, tip_xy

    return _build_fallback_hand_rgba(target_w=target_w)


def _extract_ordered_stroke_tiles(
    ill_rgb: np.ndarray,
    tile_size: int = 10,
) -> Tuple[List[Tuple[int, int]], np.ndarray]:
    """Extract foreground drawing tiles ordered naturally like a human artist (left-to-right object groups, top-to-bottom)."""
    h, w, _ = ill_rgb.shape
    # Sample border to detect exact flat background color (#0E5C63 teal or #0F1112 charcoal)
    pad = max(4, min(14, min(h, w) // 20))
    border = np.concatenate(
        [
            ill_rgb[:pad, :, :].reshape(-1, 3),
            ill_rgb[-pad:, :, :].reshape(-1, 3),
            ill_rgb[:, :pad, :].reshape(-1, 3),
            ill_rgb[:, -pad:, :].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_rgb = np.median(border, axis=0).astype(np.float32)

    diff = np.sqrt(np.sum((ill_rgb.astype(np.float32) - bg_rgb[None, None, :]) ** 2, axis=2))
    fg_mask = diff > 26.0

    # Also detect strong local edges (so black outlines inside characters are always prioritized)
    gray = 0.299 * ill_rgb[:, :, 0] + 0.587 * ill_rgb[:, :, 1] + 0.114 * ill_rgb[:, :, 2]
    gx = np.abs(np.diff(gray, axis=1, prepend=gray[:, :1]))
    gy = np.abs(np.diff(gray, axis=0, prepend=gray[:1, :]))
    edge_mag = gx + gy

    gy_cnt = (h + tile_size - 1) // tile_size
    gx_cnt = (w + tile_size - 1) // tile_size

    # Collect active tiles with (cx, cy, edge_score)
    active_tiles: List[Tuple[int, int, float]] = []
    col_counts = np.zeros(gx_cnt, dtype=np.int32)
    for ty in range(gy_cnt):
        y0, y1 = ty * tile_size, min(h, (ty + 1) * tile_size)
        for tx in range(gx_cnt):
            x0, x1 = tx * tile_size, min(w, (tx + 1) * tile_size)
            fg_ratio = float(np.mean(fg_mask[y0:y1, x0:x1]))
            if fg_ratio >= 0.08:
                cx = (x0 + x1) // 2
                cy = (y0 + y1) // 2
                es = float(np.mean(edge_mag[y0:y1, x0:x1]))
                active_tiles.append((cx, cy, es))
                col_counts[tx] += 1

    if not active_tiles:
        # Fallback: sweep entire illustration in zig-zag rows
        pts = [
            ((tx * tile_size) + tile_size // 2, (ty * tile_size) + tile_size // 2)
            for ty in range(gy_cnt)
            for tx in (range(gx_cnt) if ty % 2 == 0 else range(gx_cnt - 1, -1, -1))
        ]
        return pts, bg_rgb

    # Split into horizontal object groups if there is a clear vertical empty valley (e.g. Left guy vs Right guy!)
    mid_lo, mid_hi = int(gx_cnt * 0.35), int(gx_cnt * 0.65)
    split_x = None
    if mid_hi > mid_lo:
        valley_cols = [tx for tx in range(mid_lo, mid_hi) if col_counts[tx] <= 1]
        if valley_cols:
            split_x = int((valley_cols[len(valley_cols) // 2] + 0.5) * tile_size)

    if split_x is not None:
        groups = [
            [t for t in active_tiles if t[0] < split_x],
            [t for t in active_tiles if t[0] >= split_x],
        ]
    else:
        groups = [active_tiles]

    ordered: List[Tuple[int, int]] = []
    for grp in groups:
        if not grp:
            continue
        # Within each object group: Pass 1 = outline/high-edge strokes (top-down nearest-neighbor),
        # Pass 2 = remaining interior fill tiles (fast nearest-neighbor sweep)
        edge_thresh = float(np.percentile([t[2] for t in grp], 45))
        outline_pts = [(t[0], t[1]) for t in grp if t[2] >= edge_thresh]
        fill_pts = [(t[0], t[1]) for t in grp if t[2] < edge_thresh]

        for pts in (outline_pts, fill_pts):
            if not pts:
                continue
            rem = list(pts)
            # Start near top-left of the group
            rem.sort(key=lambda p: (p[1] * 1.4 + p[0]))
            cur = rem.pop(0)
            ordered.append(cur)
            while rem:
                cx, cy = cur
                best_i = 0
                best_cost = 1e18
                for i, (nx, ny) in enumerate(rem):
                    dx = nx - cx
                    dy = ny - cy
                    # Favor nearby tiles and gentle top-to-bottom progression
                    cost = math.hypot(dx, dy) + (18.0 if ny < cy - 24 else 0.0)
                    if cost < best_cost:
                        best_cost = cost
                        best_i = i
                cur = rem.pop(best_i)
                ordered.append(cur)

    return ordered, bg_rgb


def _composite_rgba_onto_rgb(
    base_rgb: np.ndarray,
    overlay_rgba: np.ndarray,
    x: int,
    y: int,
) -> None:
    """Fast in-place alpha compositing of RGBA numpy sprite onto RGB frame with boundary clipping."""
    bh, bw, _ = base_rgb.shape
    oh, ow, _ = overlay_rgba.shape

    x1 = max(0, x)
    y1 = max(0, y)
    x2 = min(bw, x + ow)
    y2 = min(bh, y + oh)
    if x1 >= x2 or y1 >= y2:
        return

    ox1 = x1 - x
    oy1 = y1 - y
    ox2 = ox1 + (x2 - x1)
    oy2 = oy1 + (y2 - y1)

    ov_slice = overlay_rgba[oy1:oy2, ox1:ox2]
    alpha = ov_slice[:, :, 3:4].astype(np.float32) / 255.0
    dst = base_rgb[y1:y2, x1:x2].astype(np.float32)
    src = ov_slice[:, :, :3].astype(np.float32)
    base_rgb[y1:y2, x1:x2] = np.clip(src * alpha + dst * (1.0 - alpha), 0, 255).astype(np.uint8)


def render_whiteboard_hand_clip(
    *,
    board_without_art_png: str,
    illustration_path: str,
    output_path: str,
    duration: float,
    width: int = 1080,
    height: int = 1920,
    ill_box: Tuple[int, int, int, int] = (604, 715, 440, 490),
    is_cover: bool = False,
    ass_subtitle_path: Optional[str] = None,
    caption_events: Optional[List[Tuple[float, float, str]]] = None,
    is_first: bool = False,
    is_last: bool = False,
    render_fps: int = 30,
    output_fps: int = 60,
    use_libass: bool = False,
    escaped_ass_path: str = "",
) -> str:
    """Render a full 9:16 clip where a hand holding a pen draws `illustration_path` stroke-by-stroke synced to narration."""
    ix, iy, ill_w, ill_h = ill_box
    board_base = Image.open(board_without_art_png).convert("RGB")
    if board_base.size != (width, height):
        board_base = board_base.resize((width, height), Image.Resampling.LANCZOS)
    base_arr = np.array(board_base, dtype=np.uint8)

    # Prepare fitted illustration + rounded mask matching Cinema25DCompositor
    ill_img = ImageOps.fit(
        Image.open(illustration_path).convert("RGB"),
        (ill_w, ill_h),
        method=Image.Resampling.LANCZOS,
    )
    ill_arr = np.array(ill_img, dtype=np.uint8)

    # Rounded corner alpha mask for seamless integration into board
    corner_mask_img = Image.new("L", (ill_w, ill_h), 0)
    ImageDraw.Draw(corner_mask_img).rounded_rectangle((6, 6, ill_w - 6, ill_h - 6), radius=26, fill=255)
    corner_mask = np.array(corner_mask_img, dtype=np.float32) / 255.0

    # Extract ordered stroke tiles
    tile_size = 10
    stroke_tiles, _ = _extract_ordered_stroke_tiles(ill_arr, tile_size=tile_size)
    total_tiles = len(stroke_tiles)

    # Pre-load hand-with-pen RGBA sprite & tip anchor
    hand_img, (tip_x, tip_y) = load_hand_pen_asset(target_w=330)
    hand_arr = np.array(hand_img, dtype=np.uint8)

    # Pre-stamp a soft circular brush stamp (radius=11) for organic chalk/marker reveal
    brush_r = 11
    yy, xx = np.ogrid[-brush_r : brush_r + 1, -brush_r : brush_r + 1]
    dist_sq = xx * xx + yy * yy
    brush_stamp = np.clip((brush_r * brush_r - dist_sq) / (brush_r * brush_r * 0.45), 0.0, 1.0).astype(np.float32)

    # Pre-load PNG caption overlays if libass is unavailable
    preloaded_caps: List[Tuple[float, float, np.ndarray]] = []
    if caption_events:
        for st, en, cpng in caption_events:
            if os.path.exists(cpng):
                preloaded_caps.append((st, en, np.array(Image.open(cpng).convert("RGBA"), dtype=np.uint8)))

    # Build FFmpeg command reading raw RGB24 frames from stdin -> H.264 60 FPS
    sub_filter = f",ass='{escaped_ass_path}'" if (use_libass and escaped_ass_path) else ""
    fade_tail = ""
    if is_first:
        fade_tail += ",fade=t=in:st=0:d=0.22"
    if is_last and duration > 0.6:
        fade_tail += f",fade=t=out:st={max(0.1, duration - 0.35):.3f}:d=0.35"

    vf = f"fps={output_fps}{sub_filter}{fade_tail},format=yuv420p"
    cmd = [
        "ffmpeg", "-y", "-threads", "1",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
        "-r", str(render_fps),
        "-i", "-",
        "-vf", vf,
        "-an",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.2",
        "-preset", "superfast", "-crf", "21",
        "-pix_fmt", "yuv420p", "-r", str(output_fps),
        "-video_track_timescale", "60000", "-threads", "1",
        output_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    # Progressive reveal mask in illustration coordinates (0..1)
    reveal_mask = np.zeros((ill_h, ill_w), dtype=np.float32)
    base_patch = base_arr[iy : iy + ill_h, ix : ix + ill_w].astype(np.float32)
    ill_f = ill_arr.astype(np.float32)

    total_frames = max(1, int(round(duration * render_fps)))
    draw_end_frame = max(1, int(round(total_frames * 0.84)))
    exit_frames = max(1, total_frames - draw_end_frame)

    revealed_idx = 0
    smooth_x = float(ix + stroke_tiles[0][0]) if stroke_tiles else float(ix + ill_w // 2)
    smooth_y = float(iy + stroke_tiles[0][1]) if stroke_tiles else float(iy + ill_h // 2)
    last_draw_x, last_draw_y = smooth_x, smooth_y

    try:
        for f_idx in range(total_frames):
            t_sec = f_idx / float(render_fps)

            if f_idx <= draw_end_frame:
                progress = min(1.0, (f_idx + 1) / float(draw_end_frame))
                target_idx = min(total_tiles, int(round(progress * total_tiles)))
                while revealed_idx < target_idx:
                    tx, ty = stroke_tiles[revealed_idx]
                    # Stamp soft brush onto reveal_mask
                    y0 = max(0, ty - brush_r)
                    y1 = min(ill_h, ty + brush_r + 1)
                    x0 = max(0, tx - brush_r)
                    x1 = min(ill_w, tx + brush_r + 1)
                    by0 = y0 - (ty - brush_r)
                    by1 = by0 + (y1 - y0)
                    bx0 = x0 - (tx - brush_r)
                    bx1 = bx0 + (x1 - x0)
                    reveal_mask[y0:y1, x0:x1] = np.maximum(
                        reveal_mask[y0:y1, x0:x1],
                        brush_stamp[by0:by1, bx0:bx1],
                    )
                    revealed_idx += 1

                cur_pt = stroke_tiles[max(0, revealed_idx - 1)]
                target_x = float(ix + cur_pt[0])
                target_y = float(iy + cur_pt[1])
                # Smooth EMA hand tracking + subtle organic artist wrist scribble motion
                smooth_x = smooth_x * 0.58 + target_x * 0.42
                smooth_y = smooth_y * 0.58 + target_y * 0.42
                wobble_x = math.sin(f_idx * 1.15) * 4.0
                wobble_y = math.cos(f_idx * 1.45) * 3.2
                hand_tip_x = smooth_x + wobble_x
                hand_tip_y = smooth_y + wobble_y
                last_draw_x, last_draw_y = smooth_x, smooth_y
                show_hand = True
            else:
                # Reveal 100% cleanly & glide hand smoothly off-screen toward bottom-right
                if revealed_idx < total_tiles:
                    reveal_mask[:, :] = 1.0
                    revealed_idx = total_tiles
                u = min(1.0, (f_idx - draw_end_frame) / float(exit_frames))
                ease = u * u * u
                hand_tip_x = last_draw_x + (width + 180 - last_draw_x) * ease
                hand_tip_y = last_draw_y + (iy + ill_h + 240 - last_draw_y) * ease
                show_hand = u < 0.98

            # Compose current frame
            frame = base_arr.copy()
            eff_alpha = (reveal_mask * corner_mask)[:, :, None]
            blended = np.clip(ill_f * eff_alpha + base_patch * (1.0 - eff_alpha), 0, 255).astype(np.uint8)
            frame[iy : iy + ill_h, ix : ix + ill_w] = blended

            if show_hand:
                _composite_rgba_onto_rgb(
                    frame,
                    hand_arr,
                    int(round(hand_tip_x - tip_x)),
                    int(round(hand_tip_y - tip_y)),
                )

            # Burn PNG captions (when libass is unavailable)
            for st, en, cap_rgba in preloaded_caps:
                if st <= t_sec <= en:
                    _composite_rgba_onto_rgb(frame, cap_rgba, 0, 1428)

            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()

    stderr_bytes = proc.stderr.read() if proc.stderr else b""
    ret = proc.wait(timeout=180)
    if ret != 0:
        raise RuntimeError(f"Whiteboard hand render failed: {stderr_bytes.decode('utf-8', 'ignore')[-400:]}")
    return output_path
