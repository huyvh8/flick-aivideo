import logging
import os
import re
import subprocess
import tempfile
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)


class VideoRenderer:
    """Orchestrates video concatenation, audio merging, and subtitle burning with progress tracking."""

    TIME_REGEX = re.compile(r"time=(\d+):(\d+):(\d+\.\d+)")

    def __init__(
        self,
        output_width: int = 1080,
        output_height: int = 1920,
        fps: int = 30,
    ):
        self.output_width = output_width
        self.output_height = output_height
        self.fps = fps

    @classmethod
    def _parse_time_to_seconds(cls, line: str) -> Optional[float]:
        """Extracts current encoded video timestamp in seconds from FFmpeg log line."""
        match = cls.TIME_REGEX.search(line)
        if match:
            hours = float(match.group(1))
            minutes = float(match.group(2))
            seconds = float(match.group(3))
            return hours * 3600 + minutes * 60 + seconds
        return None

    def concatenate_clips(
        self,
        clip_paths: List[str],
        output_concat_path: str,
        timeout: int = 120,
    ) -> str:
        """Concatenates multiple scene MP4 video clips using the FFmpeg concat demuxer (zero OOM risk)."""
        if not clip_paths:
            raise ValueError("No video clips provided for concatenation")

        concat_list_path = f"{output_concat_path}.txt"
        with open(concat_list_path, "w", encoding="utf-8") as f:
            for p in clip_paths:
                abs_path = os.path.abspath(p).replace("'", "'\\''")
                f.write(f"file '{abs_path}'\n")

        cmd = [
            "ffmpeg",
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", concat_list_path,
            "-c", "copy",  # Direct stream copy: instant and zero memory overhead
            output_concat_path,
        ]

        logger.info(f"Concatenating {len(clip_paths)} scene clips -> {output_concat_path}")
        try:
            subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout,
                check=True,
            )
        finally:
            if os.path.exists(concat_list_path):
                os.remove(concat_list_path)

        if not os.path.exists(output_concat_path) or os.path.getsize(output_concat_path) == 0:
            raise RuntimeError(f"Concatenated video file missing or empty: {output_concat_path}")

        return output_concat_path

    def assemble_final_video(
        self,
        raw_video_path: str,
        audio_path: str,
        subtitle_path: Optional[str],
        final_output_path: str,
        total_duration: float,
        progress_callback: Optional[Callable[[int], None]] = None,
        timeout: int = 300,
    ) -> str:
        """Merges video, audio, and burns .ass subtitles with real-time percentage progress."""
        if not os.path.exists(raw_video_path):
            raise FileNotFoundError(f"Raw video file missing: {raw_video_path}")
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"Audio file missing: {audio_path}")

        os.makedirs(os.path.dirname(os.path.abspath(final_output_path)), exist_ok=True)

        cmd = [
            "ffmpeg",
            "-y",
            "-i", raw_video_path,
            "-i", audio_path,
        ]

        # Configure video filters (subtitles burn-in) or stream-copy when pre-rendered (Fintech slides)
        has_subs = bool(subtitle_path and os.path.exists(subtitle_path))
        if has_subs:
            # Escape path for FFmpeg filter parser
            escaped_sub_path = (
                os.path.abspath(subtitle_path)
                .replace("\\", "/")
                .replace(":", "\\:")
                .replace("'", "'\\''")
            )
            # Use ass filter with font fallback
            cmd.extend([
                "-vf", f"ass='{escaped_sub_path}'",
                "-c:v", "libx264",
                "-preset", "faster",
                "-crf", "21",
                "-pix_fmt", "yuv420p",
            ])
        else:
            cmd.extend(["-c:v", "copy"])

        cmd.extend([
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",  # Ensure video terminates when shortest stream ends
            "-movflags", "+faststart",  # Enable web/mobile streaming without buffering entire file
            "-progress", "pipe:1",  # Output progress to stdout
            final_output_path,
        ])

        logger.info(f"Rendering final MP4 with subtitles -> {final_output_path}")

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True,
        )

        last_reported_pct = 0
        try:
            if process.stdout:
                for line in process.stdout:
                    encoded_sec = self._parse_time_to_seconds(line)
                    if encoded_sec is not None and total_duration > 0:
                        pct = int(min(99, max(0, (encoded_sec / total_duration) * 100)))
                        if pct > last_reported_pct:
                            last_reported_pct = pct
                            if progress_callback:
                                progress_callback(pct)

            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            raise TimeoutError(f"Final video assembly timed out after {timeout}s")

        if process.returncode != 0:
            raise RuntimeError(f"Final video rendering failed with code {process.returncode}")

        if progress_callback:
            progress_callback(100)

        if not os.path.exists(final_output_path) or os.path.getsize(final_output_path) == 0:
            raise RuntimeError(f"Final MP4 video output is missing or empty: {final_output_path}")

        return final_output_path
