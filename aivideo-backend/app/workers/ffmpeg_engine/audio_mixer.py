import logging
import os
import subprocess
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class AudioMixer:
    """Broadcast Audio Mixing Engine: Dynamic Cold->Warm BGM Crossfade, Ambient/Twist SFX, Sidechain Ducking, -17 LUFS Norm."""

    DEFAULT_DUCKING_DB = -20.0

    @classmethod
    def mix_audio(
        cls,
        voiceover_path: str,
        output_path: str,
        bgm_path: Optional[str] = None,
        bgm_warm_path: Optional[str] = None,
        twist_timestamp: Optional[float] = None,
        ambient_path: Optional[str] = None,
        ambient_duration: Optional[float] = None,
        ambient_volume: float = 0.14,
        sfx_items: Optional[List[Dict[str, Any]]] = None,
        total_duration: Optional[float] = None,
        bgm_volume: float = 0.58,
        target_lufs: float = -17.0,
        timeout: int = 75,
    ) -> str:
        """Mixes voiceover, dynamic crossfaded BGM, ambient bed, SFX, sidechain auto-ducking, and LUFS normalization."""
        if not os.path.exists(voiceover_path):
            raise FileNotFoundError(f"Voiceover audio not found: {voiceover_path}")

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

        inputs = ["-i", voiceover_path]
        filter_complex_parts: List[str] = []
        mix_inputs = ["[0:a]"]

        # 1. Dynamic BGM (Cold half -> Warm Piano/Violin half crossfade at twist_timestamp) or Single BGM
        has_bgm = bool(bgm_path and os.path.exists(bgm_path))
        has_warm = bool(bgm_warm_path and os.path.exists(bgm_warm_path))
        eff_dur = float(total_duration or 60.0)
        can_crossfade = (
            has_bgm
            and has_warm
            and twist_timestamp is not None
            and 2.5 < float(twist_timestamp) < (eff_dur - 2.0)
        )

        if can_crossfade:
            cold_idx = inputs.count("-i")
            inputs.extend(["-stream_loop", "-1", "-i", bgm_path])  # type: ignore[arg-type]
            warm_idx = inputs.count("-i")
            inputs.extend(["-stream_loop", "-1", "-i", bgm_warm_path])  # type: ignore[arg-type]

            xfade_d = min(1.8, max(0.8, float(twist_timestamp) * 0.35))
            cold_end = float(twist_timestamp) + (xfade_d * 0.5)
            warm_dur = max(3.0, eff_dur - float(twist_timestamp) + xfade_d + 2.0)
            filter_complex_parts.append(
                f"[{cold_idx}:a]atrim=0:{cold_end:.3f},asetpts=PTS-STARTPTS[bgm_c];"
                f"[{warm_idx}:a]atrim=0:{warm_dur:.3f},asetpts=PTS-STARTPTS[bgm_w];"
                f"[bgm_c][bgm_w]acrossfade=d={xfade_d:.2f}:c1=tri:c2=tri,"
                f"volume={bgm_volume:.2f},equalizer=f=1800:width_type=o:width=1.6:g=-3.5[bgm_base];"
                "[bgm_base][0:a]sidechaincompress=threshold=0.09:ratio=2.6:attack=25:release=260[ducked_bgm]"
            )
            mix_inputs.append("[ducked_bgm]")
        elif has_bgm:
            bgm_idx = inputs.count("-i")
            inputs.extend(["-stream_loop", "-1", "-i", bgm_path])  # type: ignore[arg-type]
            filter_complex_parts.append(
                f"[{bgm_idx}:a]volume={bgm_volume:.2f},equalizer=f=1800:width_type=o:width=1.6:g=-3.5[bgm_base];"
                "[bgm_base][0:a]sidechaincompress=threshold=0.09:ratio=2.6:attack=25:release=260[ducked_bgm]"
            )
            mix_inputs.append("[ducked_bgm]")

        # 2. Ambient Bed (rain / city / train station during Hook & Setup, fading smoothly before Twist)
        if ambient_path and os.path.exists(ambient_path):
            amb_dur = float(ambient_duration or (twist_timestamp if twist_timestamp and twist_timestamp > 2.0 else eff_dur))
            amb_dur = max(1.5, min(eff_dur, amb_dur))
            fade_out_st = max(0.3, amb_dur - 1.2)
            amb_idx = inputs.count("-i")
            inputs.extend(["-stream_loop", "-1", "-i", ambient_path])
            filter_complex_parts.append(
                f"[{amb_idx}:a]atrim=0:{amb_dur:.3f},asetpts=PTS-STARTPTS,"
                f"volume={ambient_volume:.2f},afade=t=in:st=0:d=0.7,afade=t=out:st={fade_out_st:.3f}:d=1.1[amb_bed]"
            )
            mix_inputs.append("[amb_bed]")

        # 3. Point SFX (Twist Riser/Hit, Transitions)
        valid_sfx = []
        if sfx_items:
            for sfx in sfx_items:
                path = sfx.get("file_path")
                ts = sfx.get("timestamp", 0.0)
                vol = float(sfx.get("volume", 0.50))
                if path and os.path.exists(path):
                    valid_sfx.append({"path": path, "timestamp": max(0.0, float(ts)), "volume": vol})

        for idx, sfx in enumerate(valid_sfx):
            input_idx = inputs.count("-i")
            inputs.extend(["-i", sfx["path"]])
            delay_ms = int(round(sfx["timestamp"] * 1000))
            stream_name = f"sfx_{idx}"
            filter_complex_parts.append(
                f"[{input_idx}:a]volume={sfx['volume']:.2f},adelay={delay_ms}|{delay_ms}[{stream_name}]"
            )
            mix_inputs.append(f"[{stream_name}]")

        cmd = ["ffmpeg", "-y"] + inputs
        lufs_val = max(-20.0, min(-14.0, float(target_lufs)))

        if len(mix_inputs) == 1:
            cmd.extend([
                "-af", f"loudnorm=I={lufs_val:.1f}:TP=-1.5:LRA=8",
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            ])
            if total_duration:
                cmd.extend(["-t", f"{total_duration:.3f}"])
            cmd.append(output_path)
        else:
            total_streams = len(mix_inputs)
            filter_complex_parts.append(
                f"{''.join(mix_inputs)}amix=inputs={total_streams}:duration=first:dropout_transition=2:normalize=0,"
                f"loudnorm=I={lufs_val:.1f}:TP=-1.5:LRA=8[aout]"
            )
            full_filter = ";".join(filter_complex_parts)
            cmd.extend([
                "-filter_complex", full_filter,
                "-map", "[aout]",
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            ])
            if total_duration:
                cmd.extend(["-t", f"{total_duration:.3f}"])
            cmd.append(output_path)

        logger.info(
            f"Mixing audio track (xfade={can_crossfade}, amb={bool(ambient_path)}, sfx={len(valid_sfx)}, target={lufs_val} LUFS) -> {output_path}"
        )
        try:
            subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout,
                check=True,
            )
        except subprocess.TimeoutExpired as exc:
            logger.error(f"FFmpeg audio mixing timed out after {timeout}s")
            raise TimeoutError("Audio mixing timed out") from exc
        except subprocess.CalledProcessError as exc:
            logger.error(f"FFmpeg audio mixing failed: {exc.stderr}")
            raise RuntimeError(f"FFmpeg audio mixing failed: {exc.stderr}") from exc

        if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
            raise RuntimeError(f"Mixed audio output empty or missing: {output_path}")

        return output_path
