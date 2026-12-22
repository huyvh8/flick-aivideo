"""Procedural High-Adrenaline Copyright-Free BGM & Cinematic Impact Synthesizer (48 kHz Stereo).

Replaces flat single-sine FFmpeg loops with full multi-layer rhythmic beats:
1. `dark_phonk_pulse` (126 BPM): Punchy 808 pitch-drop kick, snappy trap snare, 16th-note stereo hi-hats,
   saturated dark Phrygian synth/cowbell hook, subtle stadium crowd roar, and cinematic sub-drops on scene cuts.
2. `dopamine_drive_beat` (120 BPM): Driving modern synth-pop/lo-fi groove (warm sub bassline Am-F-C-G,
   tight kick/rimshot pocket, crisp shaker hats, harmonic pluck arpeggio, and transition risers/impacts).
"""
from __future__ import annotations

import math
import wave
from typing import Iterable, List, Optional

import numpy as np

SR = 48000


def _soft_clip(x: np.ndarray, drive: float = 1.35) -> np.ndarray:
    return np.tanh(x * drive)


def _kick_808(dur: float = 0.36, f_start: float = 145.0, f_end: float = 46.0, punch: float = 1.0) -> np.ndarray:
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, endpoint=False)
    freq = f_end + (f_start - f_end) * np.exp(-28.0 * t)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    env = np.exp(-6.8 * t)
    click = 0.35 * np.exp(-180.0 * t) * np.sin(2.0 * np.pi * 1100.0 * t)
    return _soft_clip((np.sin(phase) * env + click) * punch, drive=1.55)


def _snare_trap(dur: float = 0.19, rng: Optional[np.random.Generator] = None) -> np.ndarray:
    g = rng or np.random.default_rng(42)
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, endpoint=False)
    noise = g.standard_normal(n)
    # Simple high-frequency emphasis via first difference
    bright = np.diff(noise, prepend=noise[0]) * 0.85
    body = np.sin(2.0 * np.pi * 195.0 * t) * np.exp(-26.0 * t)
    tail = bright * np.exp(-17.0 * t)
    return _soft_clip(0.55 * body + 0.65 * tail, drive=1.4)


def _hihat(dur: float = 0.055, open_hat: bool = False, rng: Optional[np.random.Generator] = None) -> np.ndarray:
    g = rng or np.random.default_rng(99)
    d = 0.16 if open_hat else dur
    n = int(SR * d)
    t = np.linspace(0.0, d, n, endpoint=False)
    noise = g.standard_normal(n)
    metallic = np.diff(np.diff(noise, prepend=0.0), prepend=0.0)
    decay = 16.0 if open_hat else 58.0
    return metallic * np.exp(-decay * t) * 0.32


def _sub_impact_boom(dur: float = 0.85) -> np.ndarray:
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, endpoint=False)
    freq = 36.0 + 95.0 * np.exp(-11.0 * t)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    sub = np.sin(phase) * np.exp(-3.2 * t)
    rng = np.random.default_rng(777)
    whoosh = np.diff(rng.standard_normal(n), prepend=0.0) * np.exp(-9.0 * t) * 0.25
    return _soft_clip(sub * 0.95 + whoosh, drive=1.6)


def _riser_whoosh(dur: float = 0.55) -> np.ndarray:
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, endpoint=False)
    rng = np.random.default_rng(314)
    env = (t / max(dur, 1e-4)) ** 2.4
    sweep_f = 260.0 + 1800.0 * (t / max(dur, 1e-4)) ** 2
    tone = np.sin(2.0 * np.pi * np.cumsum(sweep_f) / SR) * 0.22
    air = np.diff(rng.standard_normal(n), prepend=0.0) * 0.28
    return (tone + air) * env


def _place(buf: np.ndarray, start_idx: int, clip: np.ndarray, gain_l: float = 1.0, gain_r: float = 1.0) -> None:
    if start_idx >= buf.shape[0] or start_idx + len(clip) <= 0:
        return
    s0 = max(0, start_idx)
    c0 = s0 - start_idx
    length = min(buf.shape[0] - s0, len(clip) - c0)
    if length <= 0:
        return
    seg = clip[c0 : c0 + length]
    buf[s0 : s0 + length, 0] += seg * gain_l
    buf[s0 : s0 + length, 1] += seg * gain_r


def _phonk_lead_note(freq: float, dur: float) -> np.ndarray:
    """Saturated Phonk cowbell / dark synth lead (dual detuned square-triangle harmonics)."""
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, endpoint=False)
    # Phonk 808-cowbell inspired dual-oscillator ratio (1 : 1.504) + saw sub
    osc1 = np.sin(2.0 * np.pi * freq * t) + 0.35 * np.sin(2.0 * np.pi * freq * 3.0 * t)
    osc2 = np.sin(2.0 * np.pi * (freq * 1.498) * t) * 0.42
    env = np.minimum(1.0, t / 0.006) * np.exp(-6.5 * t)
    return _soft_clip((osc1 + osc2) * env, drive=1.9) * 0.36


def _pluck_synth_note(freq: float, dur: float) -> np.ndarray:
    """Crisp warm harmonic synth pluck for uplifting/curious fast storytelling."""
    n = int(SR * dur)
    t = np.linspace(0.0, dur, n, endpoint=False)
    sig = (
        0.65 * np.sin(2.0 * np.pi * freq * t)
        + 0.25 * np.sin(2.0 * np.pi * freq * 2.0 * t) * np.exp(-5.0 * t)
        + 0.12 * np.sin(2.0 * np.pi * freq * 3.0 * t) * np.exp(-9.0 * t)
    )
    env = np.minimum(1.0, t / 0.005) * np.exp(-4.2 * t)
    return sig * env * 0.34


def synthesize_viral_bgm(
    out_wav_path: str,
    duration_sec: float,
    *,
    mode: str = "dopamine_drive_beat",
    scene_starts: Optional[Iterable[float]] = None,
    include_stadium_ambience: bool = False,
) -> str:
    """Render a full-length 48 kHz stereo WAV beat tailored to duration_sec and scene cuts."""
    dur = max(2.0, float(duration_sec) + 0.35)
    total_n = int(SR * dur)
    mix = np.zeros((total_n, 2), dtype=np.float64)
    rng = np.random.default_rng(202612)

    kick = _kick_808(
        dur=0.38 if mode == "dark_phonk_pulse" else 0.30,
        f_start=155.0 if mode == "dark_phonk_pulse" else 135.0,
        f_end=45.0 if mode == "dark_phonk_pulse" else 52.0,
        punch=1.05 if mode == "dark_phonk_pulse" else 0.88,
    )
    snare = _snare_trap(rng=rng)
    hat_closed = _hihat(open_hat=False, rng=rng)
    hat_open = _hihat(open_hat=True, rng=rng)
    boom = _sub_impact_boom()
    riser = _riser_whoosh()

    if mode == "dark_phonk_pulse":
        bpm = 126.0
        beat_s = 60.0 / bpm
        step_s = beat_s / 4.0  # 16th note
        total_steps = int(dur / step_s)
        # D Phrygian dark football aura riff (frequencies in Hz around D4=293.66)
        riff_hz = [
            293.66, 0.0, 293.66, 311.13, 349.23, 0.0, 311.13, 293.66,
            440.00, 0.0, 466.16, 440.00, 349.23, 0.0, 311.13, 293.66,
        ]
        bass_hz = [73.42, 73.42, 77.78, 65.41]  # D2, D2, Eb2, C2

        for st in range(total_steps):
            idx = int(st * step_s * SR)
            step16 = st % 16
            bar_idx = (st // 16) % 4
            # Punchy Phonk syncopated kick pattern: 0, 3, 6, 10
            if step16 in (0, 3, 6, 10):
                g = 0.95 if step16 in (0, 6) else 0.72
                _place(mix, idx, kick, g, g)
            # Snare on 4 and 12 (beats 2 and 4)
            if step16 in (4, 12):
                _place(mix, idx, snare, 0.78, 0.82)
            # Driving 8th/16th stereo hi-hats with 32nd-style roll before snare
            if step16 % 2 == 0 or step16 in (11, 15):
                pan_l = 0.85 if (st % 2 == 0) else 0.55
                pan_r = 0.55 if (st % 2 == 0) else 0.85
                h_clip = hat_open if step16 == 14 else hat_closed
                _place(mix, idx, h_clip, pan_l, pan_r)
            # Dark Phonk melody hook (wide stereo)
            note_f = riff_hz[step16]
            if note_f > 0:
                lead = _phonk_lead_note(note_f, step_s * 1.6)
                _place(mix, idx, lead, 0.82, 0.64)
                # Subtle 25ms stereo slap delay on right channel
                _place(mix, idx + int(0.025 * SR), lead * 0.45, 0.15, 0.75)
            # Sustained gritty sub-bass glide on beat 0 and 8
            if step16 in (0, 8):
                bf = bass_hz[bar_idx]
                bn = int(SR * beat_s * 1.85)
                bt = np.linspace(0.0, beat_s * 1.85, bn, endpoint=False)
                b_wave = _soft_clip(np.sin(2.0 * np.pi * bf * bt) + 0.3 * np.sin(2.0 * np.pi * bf * 2.0 * bt), 1.6)
                b_env = np.minimum(1.0, bt / 0.02) * np.exp(-1.4 * bt)
                _place(mix, idx, b_wave * b_env * 0.38, 1.0, 1.0)

        if include_stadium_ambience:
            # Warm stadium crowd roar texture (band-limited filtered noise with slow swell waves)
            t_all = np.linspace(0.0, dur, total_n, endpoint=False)
            raw_crowd = rng.standard_normal(total_n)
            # Moving average low-pass (~700 Hz formant) for distant 70,000-fan stadium roar
            kernel = np.ones(64) / 64.0
            crowd_l = np.convolve(raw_crowd, kernel, mode="same")
            crowd_r = np.convolve(rng.standard_normal(total_n), kernel, mode="same")
            swell = 0.65 + 0.35 * np.sin(2.0 * np.pi * 0.18 * t_all)
            mix[:, 0] += crowd_l * swell * 0.32
            mix[:, 1] += crowd_r * swell * 0.32
    else:
        # `dopamine_drive_beat` (120 BPM): energetic head-nodding groove for psychology / book / tech reels
        bpm = 120.0
        beat_s = 60.0 / bpm
        step_s = beat_s / 4.0
        total_steps = int(dur / step_s)
        # Am - F - C - G uplifting tension chord arpeggios
        chords = [
            [220.00, 261.63, 329.63, 440.00],  # Am
            [174.61, 220.00, 261.63, 349.23],  # F
            [261.63, 329.63, 392.00, 523.25],  # C
            [196.00, 246.94, 293.66, 392.00],  # G
        ]
        bass_roots = [55.00, 43.65, 65.41, 49.00]  # A1, F1, C2, G1

        for st in range(total_steps):
            idx = int(st * step_s * SR)
            step16 = st % 16
            bar_idx = (st // 16) % 4
            chord = chords[bar_idx]
            # Modern driving 4-on-the-floor + syncopated ghost kick (0, 6, 8, 14)
            if step16 in (0, 6, 8, 14):
                g = 0.85 if step16 in (0, 8) else 0.58
                _place(mix, idx, kick, g, g)
            if step16 in (4, 12):
                _place(mix, idx, snare, 0.55, 0.58)
            if step16 % 2 == 0:
                _place(mix, idx, hat_closed, 0.62, 0.52)
            elif step16 == 15:
                _place(mix, idx, hat_open, 0.45, 0.55)
            # Driving 8th-note arpeggio pluck with stereo bounce
            if step16 % 2 == 0:
                arp_f = chord[(step16 // 2) % 4]
                pl = _pluck_synth_note(arp_f, step_s * 2.2)
                l_g = 0.80 if (step16 % 4 == 0) else 0.48
                r_g = 0.48 if (step16 % 4 == 0) else 0.80
                _place(mix, idx, pl, l_g, r_g)
            # Warm pulsing bassline on every beat
            if step16 in (0, 4, 8, 12):
                bf = bass_roots[bar_idx]
                bn = int(SR * beat_s * 0.9)
                bt = np.linspace(0.0, beat_s * 0.9, bn, endpoint=False)
                bw = _soft_clip(np.sin(2.0 * np.pi * bf * bt) + 0.35 * np.sin(2.0 * np.pi * bf * 2.0 * bt), 1.4)
                b_env = np.minimum(1.0, bt / 0.012) * np.exp(-2.8 * bt)
                _place(mix, idx, bw * b_env * 0.36, 1.0, 1.0)

    # Layer cinematic sub-drop boom at t=0.0s and riser+boom on major scene transitions
    cuts: List[float] = sorted(float(x) for x in (scene_starts or []) if float(x) >= 0.0)
    _place(mix, 0, boom * 0.72, 1.0, 1.0)
    for ci, ts in enumerate(cuts[1:], 1):
        cut_idx = int(ts * SR)
        if ci % 2 == 1:
            _place(mix, cut_idx - len(riser), riser * 0.55, 0.85, 0.95)
            _place(mix, cut_idx, boom * 0.52, 1.0, 1.0)

    # Master limiter to clean -1.5 dBFS peak
    peak = float(np.max(np.abs(mix))) if mix.size else 1.0
    if peak > 1e-6:
        mix = _soft_clip(mix / peak * 1.15, drive=1.15) * 0.82
    pcm16 = np.clip(mix * 32767.0, -32767, 32767).astype(np.int16)

    with wave.open(out_wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm16.tobytes())
    return out_wav_path
