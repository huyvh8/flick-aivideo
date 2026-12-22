#!/usr/bin/env python3
"""Smoke & geometry tests for Whiteboard Hand-with-Pen Drawing Animator."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.workers.ffmpeg_engine.whiteboard_hand_animator import (  # noqa: E402
    _extract_ordered_stroke_tiles,
    load_hand_pen_asset,
    render_whiteboard_hand_clip,
)


class TestWhiteboardHandAnimator(unittest.TestCase):
    def test_hand_asset_loads_with_valid_tip(self):
        hand, (tx, ty) = load_hand_pen_asset(target_w=330)
        self.assertEqual(hand.mode, "RGBA")
        self.assertEqual(hand.size[0], 330)
        self.assertGreaterEqual(tx, 0)
        self.assertLess(tx, hand.size[0] // 2)
        self.assertLess(ty, hand.size[1] // 2)

    def test_two_object_split_draws_left_before_right(self):
        arr = np.full((200, 300, 3), 15, dtype=np.uint8)
        arr[40:140, 30:100] = 240  # left character
        arr[40:140, 200:270] = 240  # right character
        pts, _ = _extract_ordered_stroke_tiles(arr, tile_size=10)
        self.assertGreater(len(pts), 20)
        first_quarter_avg_x = float(np.mean([p[0] for p in pts[: len(pts) // 4]]))
        last_quarter_avg_x = float(np.mean([p[0] for p in pts[-len(pts) // 4 :]]))
        self.assertLess(first_quarter_avg_x, 120.0)
        self.assertGreater(last_quarter_avg_x, 180.0)

    def test_render_short_clip_produces_valid_mp4(self):
        with tempfile.TemporaryDirectory() as tmp:
            board_p = os.path.join(tmp, "board.png")
            art_p = os.path.join(tmp, "art.png")
            out_p = os.path.join(tmp, "out.mp4")
            Image.new("RGB", (540, 960), (15, 17, 19)).save(board_p)
            art = Image.new("RGB", (220, 240), (15, 17, 19))
            ImageDraw.Draw(art).ellipse((40, 40, 180, 180), fill=(245, 245, 245), outline=(0, 0, 0), width=4)
            art.save(art_p)
            render_whiteboard_hand_clip(
                board_without_art_png=board_p,
                illustration_path=art_p,
                output_path=out_p,
                duration=1.2,
                width=540,
                height=960,
                ill_box=(280, 360, 220, 240),
                render_fps=15,
                output_fps=30,
            )
            self.assertTrue(os.path.exists(out_p))
            self.assertGreater(os.path.getsize(out_p), 5000)


if __name__ == "__main__":
    unittest.main()
