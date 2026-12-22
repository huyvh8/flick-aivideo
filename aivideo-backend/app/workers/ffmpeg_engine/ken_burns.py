import logging
import os
import subprocess
from typing import Optional

logger = logging.getLogger(__name__)


class KenBurnsEngine:
    """FFmpeg-based Ken Burns Animation Engine (REQ-RND-01).

    Applies alternating motion:
    - Odd scenes (1, 3, 5...): Smooth Zoom In from 1.0x to 1.15x
    - Even scenes (2, 4, 6...): Smooth Zoom Out from 1.15x to 1.0x or Horizontal Pan
    """

    DEFAULT_FPS = 30
    DEFAULT_WIDTH = 1080
    DEFAULT_HEIGHT = 1920

    @classmethod
    def get_zoom_filter(
        cls,
        scene_order: int,
        duration: float,
        fps: int = DEFAULT_FPS,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
    ) -> str:
        """Constructs an FFmpeg filter_complex string with zoompan.

        Note: We scale first to high resolution to eliminate pixel jittering during subpixel interpolation.
        """
        total_frames = max(1, int(round(duration * fps)))
        zoom_speed = 0.15 / max(1, total_frames)

        if scene_order % 2 == 1:
            # Odd scene: Zoom In (1.0 -> 1.15), centered
            zoom_expr = f"min(zoom+{zoom_speed:.6f},1.15)"
            x_expr = "iw/2-(iw/zoom/2)"
            y_expr = "ih/2-(ih/zoom/2)"
        else:
            # Even scene: Start at 1.15 on frame 0, smoothly Zoom Out to 1.0
            zoom_expr = f"if(eq(on,0),1.15,max(1.0,zoom-{zoom_speed:.6f}))"
            x_expr = "iw/2-(iw/zoom/2)"
            y_expr = "ih/2-(ih/zoom/2)"

        fade_out_start = max(0.1, duration - 0.25)

        # 1. Scale input to cover target dimension with margin for zoom
        # 2. Apply zoompan filter
        # 3. Apply cinematic color grade, subtle vignette, and smooth fade transitions
        # 4. Format output pixel format to yuv420p
        filter_str = (
            f"scale={width*2}:-1:force_original_aspect_ratio=increase,"
            f"crop={width*2}:{height*2},"
            f"zoompan=z='{zoom_expr}':d={total_frames}:x='{x_expr}':y='{y_expr}':s={width}x{height}:fps={fps},"
            f"eq=contrast=1.08:saturation=1.18:brightness=-0.02,"
            f"vignette=PI/5,"
            f"fade=t=in:st=0:d=0.25,"
            f"fade=t=out:st={fade_out_start:.3f}:d=0.25,"
            f"format=yuv420p"
        )
        return filter_str

    @classmethod
    def render_scene(
        cls,
        image_path: str,
        output_path: str,
        scene_order: int,
        duration: float,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        fps: int = DEFAULT_FPS,
        timeout: int = 60,
    ) -> str:
        """Renders a single image into an animated MP4 video clip using FFmpeg."""
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Input image not found: {image_path}")

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        vf_filter = cls.get_zoom_filter(
            scene_order=scene_order,
            duration=duration,
            fps=fps,
            width=width,
            height=height,
        )

        cmd = [
            "ffmpeg",
            "-y",  # Overwrite output
            "-loop", "1",  # Loop image
            "-t", f"{duration:.3f}",  # Limit input duration
            "-i", image_path,
            "-vf", vf_filter,
            "-c:v", "libx264",
            "-preset", "veryfast",  # Fast render
            "-tune", "stillimage",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-t", f"{duration:.3f}",  # Output duration guarantee
            output_path,
        ]

        logger.info(f"Rendering Ken Burns clip for scene #{scene_order} ({duration}s) -> {output_path}")
        try:
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout,
                check=True,
            )
        except subprocess.TimeoutExpired as exc:
            logger.error(f"FFmpeg Ken Burns timeout after {timeout}s for scene #{scene_order}")
            raise TimeoutError(f"Ken Burns rendering timed out on scene {scene_order}") from exc
        except subprocess.CalledProcessError as exc:
            logger.error(f"FFmpeg Ken Burns error (code {exc.returncode}): {exc.stderr}")
            raise RuntimeError(f"FFmpeg Ken Burns failed: {exc.stderr}") from exc

        if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
            raise RuntimeError(f"Output file was not created or empty: {output_path}")

        return output_path
