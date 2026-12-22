import asyncio
import base64
import logging
import os
import subprocess
import tempfile
import uuid
from typing import Any, Dict, List, Optional
import httpx
from pydantic import BaseModel, Field

from app.core.config import settings

logger = logging.getLogger(__name__)


class WordTimestamp(BaseModel):
    word: str
    start: float = Field(ge=0.0, description="Start timestamp in seconds")
    end: float = Field(ge=0.0, description="End timestamp in seconds")


class VoiceoverResult(BaseModel):
    audio_bytes: Optional[bytes] = Field(default=None, exclude=True)
    audio_base64: Optional[str] = Field(default=None)
    audio_url: Optional[str] = None
    duration_seconds: float = Field(ge=0.0)
    character_count: int
    predicted_cost_usd: float
    word_timestamps: List[WordTimestamp]
    provider: str = Field(default="voicestudio")


class TTSService:
    """Asynchronous TTS Service supporting both VoiceStudio (Local / Free) and ElevenLabs."""

    ELEVENLABS_BASE_URL = "https://api.elevenlabs.io/v1/text-to-speech"
    DEFAULT_ELEVENLABS_VOICE = "21m00Tcm4TlvDq8ikWAM"
    DEFAULT_ELEVENLABS_MODEL = "eleven_multilingual_v2"
    ELEVENLABS_COST_PER_1000 = 0.20

    def __init__(self):
        self.provider = settings.TTS_PROVIDER
        self.voicestudio_url = settings.VOICESTUDIO_BASE_URL.rstrip("/")
        self.voicestudio_key = settings.VOICESTUDIO_API_KEY
        self.voicestudio_voice = settings.VOICESTUDIO_VOICE
        self.voicestudio_model = settings.VOICESTUDIO_MODEL
        self.elevenlabs_key = settings.ELEVENLABS_API_KEY
        self.gemini_key = settings.GEMINI_API_KEY
        self.timeout = httpx.Timeout(60.0, connect=10.0)
        self._voicestudio_unreachable = False
        self._edge_tts_unreachable = False
        self._gemini_tts_cooldown_until = 0.0

    def calculate_cost(self, text: str) -> Dict[str, Any]:
        """Calculates character count and predicted cost in USD."""
        char_count = len(text)
        if self.provider == "voicestudio":
            cost = 0.0  # 100% Free local execution
        else:
            cost = (char_count / 1000.0) * self.ELEVENLABS_COST_PER_1000
        return {
            "character_count": char_count,
            "predicted_cost_usd": round(cost, 6),
        }

    def _estimate_word_timestamps(self, text: str, total_duration: float) -> List[WordTimestamp]:
        """Distributes total audio duration across words proportionally to their character lengths."""
        words = text.split()
        if not words:
            return []

        total_chars = sum(len(w) for w in words)
        if total_chars == 0:
            return []

        # Reserve small inter-word gaps (~0.04s)
        total_gap = 0.04 * max(0, len(words) - 1)
        effective_duration = max(0.5, total_duration - total_gap)

        timestamps: List[WordTimestamp] = []
        current_time = 0.0

        for w in words:
            # Word duration proportional to character count
            proportion = len(w) / total_chars
            w_duration = max(0.15, proportion * effective_duration)
            start = round(current_time, 3)
            end = round(current_time + w_duration, 3)
            timestamps.append(WordTimestamp(word=w, start=start, end=end))
            current_time = end + 0.04

        return timestamps

    def _probe_audio_duration(self, audio_bytes: bytes) -> float:
        """Uses ffprobe to extract exact duration in seconds from audio bytes."""
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tf:
                tf.write(audio_bytes)
                tf_path = tf.name

            cmd = [
                "ffprobe",
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                tf_path,
            ]
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            if os.path.exists(tf_path):
                os.remove(tf_path)

            if result.returncode == 0 and result.stdout.strip():
                return round(float(result.stdout.strip()), 2)
        except Exception as exc:
            logger.debug(f"ffprobe duration probe failed: {exc}")

        # Fallback estimation: average 150 words per minute (~0.4s per word)
        return max(1.5, round(len(audio_bytes) / 16000.0, 2))

    async def _call_voicestudio(
        self,
        text: str,
        voice_id: Optional[str] = None,
        model_id: Optional[str] = None,
    ) -> Optional[VoiceoverResult]:
        """Calls VoiceStudio's OpenAI-compatible speech endpoint."""
        url = f"{self.voicestudio_url}/v1/audio/speech"
        chosen_voice = voice_id or self.voicestudio_voice or "default"
        chosen_model = model_id or self.voicestudio_model or "tts-1"

        headers = {"Content-Type": "application/json"}
        if self.voicestudio_key:
            headers["Authorization"] = f"Bearer {self.voicestudio_key}"

        payload = {
            "model": chosen_model,
            "voice": chosen_voice,
            "input": text,
            "response_format": "mp3",
            "speed": 1.0,
        }

        logger.info(f"Connecting to VoiceStudio at {url} with voice '{chosen_voice}'...")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            audio_bytes = resp.content

            if not audio_bytes or len(audio_bytes) < 100:
                raise ValueError("VoiceStudio returned empty audio payload")

            duration = self._probe_audio_duration(audio_bytes)
            timestamps = self._estimate_word_timestamps(text, duration)
            audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")

            # Save to temporary storage for browser playback
            audio_id = uuid.uuid4().hex[:12]
            storage_dir = "/tmp/aivideo_storage"
            os.makedirs(storage_dir, exist_ok=True)
            local_audio_path = os.path.join(storage_dir, f"{audio_id}.mp3")
            with open(local_audio_path, "wb") as f:
                f.write(audio_bytes)

            audio_url = settings.asset_url(f"/api/v1/assets/audio/{audio_id}.mp3")

            return VoiceoverResult(
                audio_bytes=audio_bytes,
                audio_base64=audio_b64,
                audio_url=audio_url,
                duration_seconds=duration,
                character_count=len(text),
                predicted_cost_usd=0.0,
                word_timestamps=timestamps,
                provider="voicestudio",
            )

    async def _call_elevenlabs(
        self,
        text: str,
        voice_id: Optional[str] = None,
        model_id: Optional[str] = None,
    ) -> Optional[VoiceoverResult]:
        """Calls ElevenLabs /with-timestamps API."""
        if not self.elevenlabs_key:
            return None

        cost_info = self.calculate_cost(text)
        chosen_voice = voice_id or self.DEFAULT_ELEVENLABS_VOICE
        chosen_model = model_id or self.DEFAULT_ELEVENLABS_MODEL

        url = f"{self.ELEVENLABS_BASE_URL}/{chosen_voice}/with-timestamps"
        headers = {
            "xi-api-key": self.elevenlabs_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        payload = {
            "text": text,
            "model_id": chosen_model,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
                "style": 0.0,
                "use_speaker_boost": True,
            },
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

            audio_b64 = data.get("audio_base64", "")
            audio_bytes = base64.b64decode(audio_b64) if audio_b64 else b""
            alignment = data.get("alignment", {})
            word_timestamps = self._parse_elevenlabs_alignment(alignment)
            duration = word_timestamps[-1].end if word_timestamps else round(len(text.split()) * 0.35, 2)

            return VoiceoverResult(
                audio_bytes=audio_bytes,
                audio_base64=audio_b64,
                duration_seconds=duration,
                character_count=cost_info["character_count"],
                predicted_cost_usd=cost_info["predicted_cost_usd"],
                word_timestamps=word_timestamps,
                provider="elevenlabs",
            )

    def _parse_elevenlabs_alignment(self, alignment: Dict[str, Any]) -> List[WordTimestamp]:
        characters = alignment.get("characters", [])
        start_times = alignment.get("character_start_times_seconds", [])
        end_times = alignment.get("character_end_times_seconds", [])
        if not characters or len(characters) != len(start_times):
            return []

        words: List[WordTimestamp] = []
        current_chars: List[str] = []
        word_start: Optional[float] = None
        word_end: Optional[float] = None

        for char, start, end in zip(characters, start_times, end_times):
            if char.isspace():
                if current_chars and word_start is not None and word_end is not None:
                    word_str = "".join(current_chars).strip()
                    if word_str:
                        words.append(WordTimestamp(word=word_str, start=round(word_start, 3), end=round(word_end, 3)))
                    current_chars = []
                    word_start = None
                    word_end = None
            else:
                if word_start is None:
                    word_start = start
                word_end = end
                current_chars.append(char)

        if current_chars and word_start is not None and word_end is not None:
            word_str = "".join(current_chars).strip()
            if word_str:
                words.append(WordTimestamp(word=word_str, start=round(word_start, 3), end=round(word_end, 3)))

        return words

    async def generate_voiceover(
        self,
        text: str,
        voice_id: Optional[str] = None,
        model_id: Optional[str] = None,
        speaker_role: str = "narrator",
        natural_mode: bool = True,
        style_hint: Optional[str] = None,
        beat_type: str = "setup",
    ) -> VoiceoverResult:
        """Generates expressive human-grade voiceover (Gemini 3.8 Flash TTS -> ElevenLabs -> Edge-TTS -> gTTS)."""
        # 1. Try local VoiceStudio ONLY when explicitly configured and reachable
        if self.provider == "voicestudio" and not self._voicestudio_unreachable:
            try:
                res = await asyncio.wait_for(self._call_voicestudio(text, voice_id, model_id), timeout=2.5)
                if res:
                    return res
            except Exception as exc:
                self._voicestudio_unreachable = True
                logger.info(f"Local VoiceStudio offline ({exc}); switching straight to Gemini 3.8 Flash TTS.")

        # 2. Primary Studio Engine: Gemini 3.8 Flash TTS (expressive acting, natural breath & pacing!)
        if self.gemini_key:
            try:
                res = await self._call_gemini_tts(
                    text,
                    speaker_role=speaker_role,
                    natural_mode=natural_mode,
                    style_hint=style_hint,
                    beat_type=beat_type,
                )
                if res:
                    return res
            except Exception as exc:
                logger.warning(f"Gemini 3.8 Flash TTS failed ({exc}); trying fallback...")

        # 3. Try ElevenLabs if configured
        if self.elevenlabs_key:
            try:
                res = await self._call_elevenlabs(text, voice_id, model_id)
                if res:
                    return res
            except Exception as exc:
                logger.warning(f"ElevenLabs generation failed: {exc}")

        # 4. Fallback: Microsoft Edge TTS
        try:
            res = await self._call_edge_tts(
                text, voice_id=voice_id, speaker_role=speaker_role, natural_mode=natural_mode
            )
            if res:
                return res
        except Exception as exc:
            logger.warning(f"Edge TTS failed ({exc}). Trying gTTS...")

        # 5. Fallback: Free Google Translate TTS (gTTS)
        try:
            res = await self._call_gtts(text)
            if res:
                return res
        except Exception as exc:
            logger.warning(f"gTTS fallback failed: {exc}")

        # 6. Development / Offline Fallback Generator
        cost_info = self.calculate_cost(text)
        return self._generate_simulated_voiceover(text, cost_info)

    @staticmethod
    def _gemini_voice_and_style(
        speaker_role: str = "narrator",
        natural_mode: bool = True,
        style_hint: Optional[str] = None,
        beat_type: str = "setup",
    ) -> tuple[str, str]:
        """Selects Gemini 3.8 TTS voice persona and director style instruction for expressive Vietnamese."""
        role = (speaker_role or "narrator").lower().strip()
        voice_map = {
            "narrator": "Charon",      # Deep, warm, intimate male storyteller
            "male_char": "Puck",       # Sharp, expressive, youthful conversational male
            "female_char": "Aoede",    # Warm, heartfelt, expressive female
        }
        voice = voice_map.get(role, "Charon")
        if style_hint:
            return voice, style_hint
        if not natural_mode:
            return voice, "calm, sharp, authoritative Vietnamese financial analyst, crisp natural phrasing"
        beat_styles = {
            "hook": "compelling, intimate late-night Vietnamese storyteller, slight curiosity, natural breath and crisp pacing",
            "clue": "quietly observant, subtle suspense, natural Vietnamese conversational storytelling",
            "twist": "emotionally resonant realization, warm heartfelt shift, natural Vietnamese inflection",
            "golden_quote": "deeply sincere, warm lingering conviction, gentle natural Vietnamese closing tone",
        }
        return voice, beat_styles.get(
            beat_type,
            "warm, candid, expressive Vietnamese storytelling with natural human breath and conversational rhythm",
        )

    async def _call_gemini_tts(
        self,
        text: str,
        speaker_role: str = "narrator",
        natural_mode: bool = True,
        style_hint: Optional[str] = None,
        beat_type: str = "setup",
    ) -> Optional[VoiceoverResult]:
        """Generates expressive human-grade Vietnamese speech via Gemini 3.8 Flash TTS (Interactions API)."""
        import re
        import time as _time

        if not self.gemini_key or _time.time() < self._gemini_tts_cooldown_until:
            return None

        clean_text = re.sub(r'[*_`#"\[\]]+', " ", text).strip()
        clean_text = re.sub(r"(\d),(\d)", r"\1 phẩy \2", clean_text)
        clean_text = re.sub(r"(\d)\s*%", r"\1 phần trăm", clean_text)
        clean_text = re.sub(r"\bP/E\b", "P trên E", clean_text)
        clean_text = re.sub(r"\bP/B\b", "P trên B", clean_text)
        clean_text = re.sub(r"\bVN-Index\b", "V N Index", clean_text, flags=re.IGNORECASE)
        clean_text = re.sub(r"\s+", " ", clean_text) or text

        chosen_voice, delivery_style = self._gemini_voice_and_style(
            speaker_role=speaker_role, natural_mode=natural_mode, style_hint=style_hint, beat_type=beat_type
        )
        url = "https://generativelanguage.googleapis.com/v1beta/interactions"
        headers = {
            "x-goog-api-key": self.gemini_key,
            "Content-Type": "application/json",
        }
        models = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts")

        audio_raw = b""
        used_model = models[0]
        rate_limited_all = True

        async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=10.0)) as client:
            for model_name in models:
                payload = {
                    "model": model_name,
                    "input": [
                        {
                            "type": "user_input",
                            "content": [
                                {
                                    "type": "text",
                                    "text": clean_text,
                                    "annotations": [
                                        {
                                            "type": "speech_metadata",
                                            "style": delivery_style,
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                    "response_format": {"type": "audio", "mime_type": "audio/wav"},
                    "generation_config": {
                        "speech_config": [{"voice": chosen_voice}],
                    },
                }
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code in (429, 503):
                    logger.info(f"Gemini TTS ({model_name}) HTTP {resp.status_code}; trying next Gemini TTS model...")
                    continue
                rate_limited_all = False
                if resp.status_code >= 400:
                    logger.warning(f"Gemini TTS ({model_name}) HTTP {resp.status_code}: {resp.text[:180]}")
                    continue
                data = resp.json()
                audio_blocks = [
                    item
                    for step in data.get("steps", [])
                    if step.get("type") == "model_output"
                    for item in step.get("content", [])
                    if item.get("type") == "audio" and item.get("data")
                ]
                if audio_blocks:
                    audio_raw = base64.b64decode(audio_blocks[-1]["data"])
                    used_model = model_name
                    break

        if not audio_raw or len(audio_raw) < 400:
            if rate_limited_all:
                self._gemini_tts_cooldown_until = _time.time() + 65.0
                logger.info("All Gemini 3.8 TTS models rate-limited; cooling down 65s.")
            return None

        audio_id = uuid.uuid4().hex[:12]
        storage_dir = "/tmp/aivideo_storage"
        os.makedirs(storage_dir, exist_ok=True)
        local_audio_path = os.path.join(storage_dir, f"{audio_id}.mp3")

        # Gemini 3.8 unary returns complete RIFF WAV (audio/wav); handle raw PCM fallback cleanly too
        is_riff_wav = audio_raw[:4] == b"RIFF"
        in_args = ["-i", "pipe:0"] if is_riff_wav else ["-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "pipe:0"]
        master_af = (
            "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-46dB,"
            "areverse,silenceremove=start_periods=1:start_silence=0.04:start_threshold=-46dB,areverse,"
            "highpass=f=70,equalizer=f=180:width_type=o:width=1.4:g=1.4,"
            "equalizer=f=3400:width_type=o:width=1.5:g=1.1,"
            "acompressor=threshold=-20dB:ratio=2.0:attack=15:release=180:makeup=1.5dB,"
            "loudnorm=I=-15.5:TP=-1.2:LRA=9.5"
        )
        proc = subprocess.run(
            [
                "ffmpeg", "-y", *in_args,
                "-af", master_af,
                "-c:a", "libmp3lame", "-q:a", "2", "-ar", "44100",
                local_audio_path,
            ],
            input=audio_raw,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=25,
        )
        if proc.returncode != 0 or not os.path.exists(local_audio_path):
            raise RuntimeError(f"Failed mastering Gemini 3.8 WAV to MP3: {proc.stderr.decode('utf-8', 'ignore')[-200:]}")

        with open(local_audio_path, "rb") as f:
            mp3_bytes = f.read()

        duration = self._probe_audio_duration(mp3_bytes)
        timestamps = self._estimate_word_timestamps(text, duration)
        audio_url = settings.asset_url(f"/api/v1/assets/audio/{audio_id}.mp3")
        logger.info(f"Gemini 3.8 TTS ({used_model}, voice={chosen_voice}, {duration}s) -> {audio_url}")

        return VoiceoverResult(
            audio_bytes=mp3_bytes,
            audio_base64=base64.b64encode(mp3_bytes).decode("utf-8"),
            audio_url=audio_url,
            duration_seconds=duration,
            character_count=len(text),
            predicted_cost_usd=0.0,
            word_timestamps=timestamps,
            provider=f"gemini_38_tts:{chosen_voice.lower()}",
        )

    def _prepare_dramatic_vietnamese_text(self, text: str) -> str:
        """Normalizes decimals/symbols and injects prosody cues so neural TTS speaks with dramatic cadence."""
        import re

        clean_text = re.sub(r'[*_`#"\[\]]+', " ", text).strip()
        # Decimal numbers (e.g. 12.65 -> 12 phẩy 65) so TTS never mistakes decimal dots for sentence periods!
        clean_text = re.sub(r"(\d+)\.(\d+)", r"\1 phẩy \2", clean_text)
        clean_text = re.sub(r"(?<!\w)>\s*(\d)", r"hơn \1", clean_text)
        clean_text = re.sub(r"(?<!\w)<\s*(\d)", r"dưới \1", clean_text)
        clean_text = re.sub(r"[~≈]\s*(\d)", r"khoảng \1", clean_text)
        clean_text = re.sub(r"\bP/E\b", "P trên E", clean_text)
        clean_text = re.sub(r"\bP/B\b", "P trên B", clean_text)
        clean_text = re.sub(r"\bE/P\b", "E trên P", clean_text)
        clean_text = re.sub(r"\bMA200\b", "M A 200", clean_text)
        clean_text = re.sub(r"\bMA50\b", "M A 50", clean_text)
        clean_text = re.sub(r"\bMA20\b", "M A 20", clean_text)
        clean_text = re.sub(r"\bRSI\b", "R S I", clean_text)
        clean_text = re.sub(r"\bKRX\b", "K R X", clean_text)
        clean_text = re.sub(r"\bVN-Index\b", "V N Index", clean_text, flags=re.IGNORECASE)

        # Inject suspenseful ellipsis before contrast pivots so neural pitch drops & resets dramatically
        clean_text = re.sub(
            r",\s+(nhưng|thế nhưng|trong khi|ngược lại|tuy nhiên|thực tế|bất ngờ|đặc biệt)\b",
            r"... \1",
            clean_text,
            flags=re.IGNORECASE,
        )
        clean_text = re.sub(r"\s*:\s+", "... ", clean_text)
        clean_text = re.sub(r"\s+", " ", clean_text).strip() or text

        # Add emphatic exclamation on high-impact reveals so closing intonation hits with conviction
        if not clean_text.endswith(("?", "!")) and re.search(
            r"(trái ngược|bất ngờ|đột biến|đảo chiều|tháo chạy|chiếm ưu thế|quyết định|hàng trăm tỷ|tiền lớn)",
            clean_text,
            flags=re.IGNORECASE,
        ):
            clean_text = clean_text.rstrip(".") + "!"
        return clean_text

    def _sculpt_dramatic_wav(self, raw_pcm_s16: bytes, sample_rate: int = 44100) -> tuple[bytes, bytes]:
        """Splits single-pass neural PCM at its natural mid-clip breath valley into Beat 1 (setup) & Beat 2 (punchline)."""
        import numpy as np

        samples = np.frombuffer(raw_pcm_s16, dtype=np.int16).astype(np.float32)
        min_samples_for_split = int(sample_rate * 2.8)
        if samples.size < min_samples_for_split:
            return samples.astype(np.int16).tobytes(), b""

        # Scan 30%..70% of waveform in 35ms windows to locate natural pause/comma valley
        lo = int(samples.size * 0.30)
        hi = int(samples.size * 0.70)
        win = max(256, int(sample_rate * 0.045))
        hop = max(128, int(sample_rate * 0.020))

        best_idx = (lo + hi) // 2
        best_rms = float("inf")
        for pos in range(lo, max(lo + 1, hi - win), hop):
            seg = samples[pos : pos + win]
            rms = float(np.sqrt(np.mean(seg * seg)))
            if rms < best_rms:
                best_rms = rms
                best_idx = pos + win // 2

        fade_len = min(int(sample_rate * 0.008), best_idx // 4, (samples.size - best_idx) // 4)
        beat1 = samples[:best_idx].copy() * 0.96
        beat2 = samples[best_idx:].copy()
        if fade_len > 4:
            ramp = np.linspace(1.0, 0.0, fade_len, dtype=np.float32)
            beat1[-fade_len:] *= ramp
            beat2[:fade_len] *= (1.0 - ramp)

        beat1_bytes = np.clip(beat1, -32767, 32767).astype(np.int16).tobytes()
        beat2_bytes = np.clip(beat2, -32767, 32767).astype(np.int16).tobytes()
        return beat1_bytes, beat2_bytes

    def _prepare_natural_vietnamese_text(self, text: str) -> str:
        """Cleanly normalizes numbers/symbols for natural storytelling without injecting robotic pauses or exclamations."""
        import re

        clean_text = re.sub(r"(\d),(\d)", r"\1 phẩy \2", text)
        clean_text = re.sub(r"(\d)\s*%", r"\1 phần trăm", clean_text)
        clean_text = re.sub(r"\s+", " ", clean_text).strip() or text
        return clean_text

    def _master_pcm_to_voiceover(
        self,
        raw_pcm_s16: bytes,
        orig_text: str,
        speaker_role: str = "narrator",
        natural_mode: bool = False,
    ) -> Optional[VoiceoverResult]:
        """Masters mono 44.1kHz s16le PCM: pure native condenser voice in natural_mode, or 2-beat HMK analyst in fintech."""
        if not raw_pcm_s16 or len(raw_pcm_s16) < 800:
            return None

        audio_id = uuid.uuid4().hex[:12]
        storage_dir = "/tmp/aivideo_storage"
        os.makedirs(storage_dir, exist_ok=True)
        local_audio_path = os.path.join(storage_dir, f"{audio_id}.mp3")

        with tempfile.TemporaryDirectory(prefix="tts_sculpt_") as td:
            trim = subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "s16le", "-ar", "44100", "-ac", "1", "-i", "pipe:0",
                    "-af", "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_silence=0.04:start_threshold=-45dB,areverse",
                    "-f", "s16le", "-ar", "44100", "-ac", "1", "pipe:1",
                ],
                input=raw_pcm_s16, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12,
            )
            trimmed_pcm = trim.stdout if len(trim.stdout) >= 800 else raw_pcm_s16

            if natural_mode:
                # 100% pure native vocal formants: NO mid-sentence slice, NO +22% volume shout, NO asetrate pitch warp!
                pure_wav = os.path.join(td, "pure.wav")
                subprocess.run(
                    ["ffmpeg", "-y", "-f", "s16le", "-ar", "44100", "-ac", "1", "-i", "pipe:0", pure_wav],
                    input=trimmed_pcm, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                )
                natural_af = (
                    "highpass=f=70,"
                    "equalizer=f=165:width_type=o:width=1.4:g=1.6,"
                    "equalizer=f=3200:width_type=o:width=1.5:g=1.2,"
                    "acompressor=threshold=-20dB:ratio=2.1:attack=15:release=180:makeup=1.8dB,"
                    "loudnorm=I=-15.5:TP=-1.2:LRA=9.5"
                )
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-i", pure_wav,
                        "-af", natural_af,
                        "-c:a", "libmp3lame", "-q:a", "2", local_audio_path,
                    ],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25,
                )
            else:
                beat1_pcm, beat2_pcm = self._sculpt_dramatic_wav(trimmed_pcm, sample_rate=44100)

                b1_wav = os.path.join(td, "b1.wav")
                subprocess.run(
                    ["ffmpeg", "-y", "-f", "s16le", "-ar", "44100", "-ac", "1", "-i", "pipe:0", b1_wav],
                    input=beat1_pcm, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                )
                seg_wavs = [b1_wav]

                if beat2_pcm:
                    pause_wav = os.path.join(td, "pause.wav")
                    b2_wav = os.path.join(td, "b2.wav")
                    pause_d = "0.22" if speaker_role == "narrator" else "0.14"
                    subprocess.run(
                        ["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=mono:d={pause_d}", pause_wav],
                        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                    )
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-f", "s16le", "-ar", "44100", "-ac", "1", "-i", "pipe:0",
                            "-af", "atempo=1.05,volume=1.22",
                            "-ar", "44100", "-ac", "1", b2_wav,
                        ],
                        input=beat2_pcm, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                    )
                    seg_wavs.extend([pause_wav, b2_wav])

                concat_txt = os.path.join(td, "list.txt")
                with open(concat_txt, "w", encoding="utf-8") as f:
                    for sw in seg_wavs:
                        f.write(f"file '{sw}'\n")

                if speaker_role == "female_char":
                    # Bright, emotive female/young character EQ
                    master_af = (
                        "highpass=f=85,"
                        "equalizer=f=240:width_type=o:width=1.2:g=2.2,"
                        "equalizer=f=3800:width_type=o:width=1.3:g=3.2,"
                        "acompressor=threshold=-18dB:ratio=3.0:attack=5:release=90:makeup=3.0dB,"
                        "loudnorm=I=-14.5:TP=-1.0:LRA=8"
                    )
                elif speaker_role == "male_char":
                    # Energetic younger male protagonist timbre (distinct from deep narrator!)
                    master_af = (
                        "asetrate=46200,aresample=44100,atempo=0.97,"
                        "highpass=f=85,"
                        "equalizer=f=180:width_type=o:width=1.2:g=2.5,"
                        "equalizer=f=3600:width_type=o:width=1.2:g=3.4,"
                        "acompressor=threshold=-18dB:ratio=3.2:attack=5:release=95:makeup=3.2dB,"
                        "loudnorm=I=-14.5:TP=-1.0:LRA=8"
                    )
                else:
                    # Deep Storyteller / Institutional Analyst chest resonance
                    master_af = (
                        "asetrate=42777,aresample=44100,atempo=1.031,"
                        "highpass=f=75,"
                        "equalizer=f=125:width_type=o:width=1.1:g=4.0,"
                        "equalizer=f=3400:width_type=o:width=1.2:g=3.6,"
                        "acompressor=threshold=-19dB:ratio=3.5:attack=6:release=110:makeup=3.5dB,"
                        "loudnorm=I=-14.5:TP=-1.0:LRA=8"
                    )

                subprocess.run(
                    [
                        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt,
                        "-af", master_af,
                        "-c:a", "libmp3lame", "-q:a", "2", local_audio_path,
                    ],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25,
                )

        with open(local_audio_path, "rb") as f:
            audio_bytes = f.read()
        if not audio_bytes or len(audio_bytes) < 200:
            return None

        duration = self._probe_audio_duration(audio_bytes)
        timestamps = self._estimate_word_timestamps(orig_text, duration)
        audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
        audio_url = settings.asset_url(f"/api/v1/assets/audio/{audio_id}.mp3")
        logger.info(f"Expressive mastered Edge TTS saved ({duration}s) -> {audio_url}")
        return VoiceoverResult(
            audio_bytes=audio_bytes,
            audio_base64=audio_b64,
            audio_url=audio_url,
            duration_seconds=duration,
            character_count=len(orig_text),
            predicted_cost_usd=0.0,
            word_timestamps=timestamps,
            provider="edge_tts",
        )

    async def _synth_edge_single(self, text: str, voice: str, rate: str = "+10%") -> bytes:
        import edge_tts

        backoffs = [1.2, 2.5, 4.5]
        for attempt in range(len(backoffs) + 1):
            try:
                # Omit pitch= in SSML (prevents Bing socket blackholes); pitch resonance is applied in FFmpeg
                comm = edge_tts.Communicate(
                    text, voice, rate=rate, connect_timeout=6, receive_timeout=15
                )
                chunks = [c["data"] async for c in comm.stream() if c["type"] == "audio"]
                data = b"".join(chunks)
                if data and len(data) >= 200:
                    return data
            except Exception as exc:
                if attempt < len(backoffs):
                    await asyncio.sleep(backoffs[attempt])
                    continue
                raise exc
        return b""

    async def _call_edge_tts(
        self,
        text: str,
        voice_id: Optional[str] = None,
        speaker_role: str = "narrator",
        natural_mode: bool = False,
    ) -> Optional[VoiceoverResult]:
        """Single-socket neural TTS with pure native formants in natural_mode or dramatic HMK pacing in fintech."""
        clean_text = (
            self._prepare_natural_vietnamese_text(text)
            if natural_mode
            else self._prepare_dramatic_vietnamese_text(text)
        )
        is_vietnamese = any(ord(ch) > 127 for ch in clean_text)
        if voice_id and ("Neural" in voice_id):
            chosen_voice = voice_id
        elif is_vietnamese:
            chosen_voice = "vi-VN-HoaiMyNeural" if speaker_role == "female_char" else "vi-VN-NamMinhNeural"
        else:
            chosen_voice = "en-US-AvaNeural" if speaker_role == "female_char" else "en-US-AndrewNeural"

        if natural_mode:
            rate = "+3%" if speaker_role == "female_char" else ("+4%" if speaker_role == "male_char" else "+2%")
        else:
            rate = "+8%" if speaker_role == "female_char" else ("+12%" if speaker_role == "male_char" else "+10%")
        raw_mp3 = await self._synth_edge_single(clean_text, chosen_voice, rate=rate)
        if not raw_mp3:
            return None

        dec = subprocess.run(
            ["ffmpeg", "-y", "-i", "pipe:0", "-f", "s16le", "-ar", "44100", "-ac", "1", "pipe:1"],
            input=raw_mp3, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15,
        )
        return self._master_pcm_to_voiceover(
            dec.stdout, text, speaker_role=speaker_role, natural_mode=natural_mode
        )

    async def generate_batch_voiceovers(
        self,
        texts: List[str],
        voice_id: Optional[str] = None,
        speaker_role: str = "narrator",
        natural_mode: bool = False,
    ) -> List[VoiceoverResult]:
        """Synthesizes up to 8 scenes per WebSocket using SentenceBoundary slicing (prevents Bing rate-limiting)."""
        import re
        import edge_tts
        import numpy as np

        if not texts:
            return []

        results: List[Optional[VoiceoverResult]] = [None] * len(texts)

        # Tier 1: Gemini 3.8 Flash TTS (expressive acting, natural breath — far superior to Edge-TTS!)
        if self.gemini_key:
            sem = asyncio.Semaphore(2)

            async def _gem_one(i: int, txt: str) -> None:
                beat = "hook" if i == 0 else ("golden_quote" if i == len(texts) - 1 else "setup")
                async with sem:
                    try:
                        res = await self._call_gemini_tts(
                            txt, speaker_role=speaker_role, natural_mode=natural_mode, beat_type=beat
                        )
                        if res:
                            results[i] = res
                    except Exception as exc:
                        logger.warning(f"Batch Gemini 3.8 TTS scene {i + 1} fallback ({exc})")

            await asyncio.gather(*(_gem_one(i, t) for i, t in enumerate(texts)))
            if all(r is not None for r in results):
                return [r for r in results if r is not None]

        # Tier 2 Fallback: Edge-TTS only for any scenes Gemini 3.8 TTS didn't fill
        chunk_size = 8

        for start_i in range(0, len(texts), chunk_size):
            sub_texts = texts[start_i : start_i + chunk_size]
            prepped = [
                (self._prepare_natural_vietnamese_text(t) if natural_mode else self._prepare_dramatic_vietnamese_text(t))
                for t in sub_texts
            ]
            is_vi = any(ord(ch) > 127 for t in prepped for ch in t)
            if voice_id and "Neural" in voice_id:
                chosen_voice = voice_id
            elif is_vi:
                chosen_voice = "vi-VN-HoaiMyNeural" if speaker_role == "female_char" else "vi-VN-NamMinhNeural"
            else:
                chosen_voice = "en-US-AvaNeural" if speaker_role == "female_char" else "en-US-AndrewNeural"

            if natural_mode:
                rate = "+3%" if speaker_role == "female_char" else ("+4%" if speaker_role == "male_char" else "+2%")
            else:
                rate = "+8%" if speaker_role == "female_char" else ("+12%" if speaker_role == "male_char" else "+10%")
            joined = "\n".join(prepped)

            batch_mp3 = b""
            bounds: List[tuple[float, float, int]] = []
            for attempt in range(4):
                try:
                    comm = edge_tts.Communicate(
                        joined,
                        chosen_voice,
                        rate=rate,
                        boundary="SentenceBoundary",
                        connect_timeout=6,
                        receive_timeout=16,
                    )
                    buf = bytearray()
                    tmp_b: List[tuple[float, float, int]] = []
                    async for m in comm.stream():
                        if m["type"] == "audio":
                            buf.extend(m["data"])
                        elif m["type"] == "SentenceBoundary":
                            w_cnt = max(1, len(re.findall(r"\w+", m["text"])))
                            tmp_b.append((m["offset"] / 1e7, (m["offset"] + m["duration"]) / 1e7, w_cnt))
                    if buf and len(tmp_b) >= len(sub_texts):
                        batch_mp3 = bytes(buf)
                        bounds = tmp_b
                        break
                except Exception as exc:
                    logger.warning(f"Batch Edge TTS chunk {start_i} ({speaker_role}) attempt {attempt + 1} retry ({exc})")
                    await asyncio.sleep(1.5 * (attempt + 1))

            if batch_mp3 and bounds:
                dec = subprocess.run(
                    ["ffmpeg", "-y", "-i", "pipe:0", "-f", "s16le", "-ar", "44100", "-ac", "1", "pipe:1"],
                    input=batch_mp3, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20,
                )
                samples = np.frombuffer(dec.stdout, dtype=np.int16)
                sr = 44100
                scene_word_targets = [max(1, len(re.findall(r"\w+", p))) for p in prepped]

                b_idx = 0
                scene_spans: List[tuple[float, float]] = []
                for sc_i, target_w in enumerate(scene_word_targets):
                    rem_scenes = len(sub_texts) - sc_i - 1
                    max_b_idx = len(bounds) - rem_scenes - 1
                    s_t = bounds[b_idx][0]
                    e_t = bounds[b_idx][1]
                    acc_w = bounds[b_idx][2]
                    b_idx += 1
                    while b_idx <= max_b_idx and acc_w < target_w * 0.78:
                        e_t = bounds[b_idx][1]
                        acc_w += bounds[b_idx][2]
                        b_idx += 1
                    if sc_i == len(sub_texts) - 1:
                        while b_idx < len(bounds):
                            e_t = bounds[b_idx][1]
                            b_idx += 1
                    scene_spans.append((s_t, e_t))

                def _snap_quiet(sec: float) -> int:
                    center = int(sec * sr)
                    lo = max(0, center - int(0.14 * sr))
                    hi = min(samples.size, center + int(0.14 * sr))
                    win = int(0.02 * sr)
                    if hi - lo <= win:
                        return max(0, min(samples.size, center))
                    best_p = center
                    best_e = float("inf")
                    for p in range(lo, hi - win, int(0.005 * sr)):
                        seg = samples[p : p + win].astype(np.float32)
                        e = float(np.mean(seg * seg))
                        if e < best_e:
                            best_e = e
                            best_p = p + win // 2
                    return best_p

                cut_indices = [0]
                for k in range(len(scene_spans) - 1):
                    mid_sec = 0.5 * (scene_spans[k][1] + scene_spans[k + 1][0])
                    cut_indices.append(_snap_quiet(mid_sec))
                cut_indices.append(samples.size)

                for local_i, orig_t in enumerate(sub_texts):
                    s_smp, e_smp = cut_indices[local_i], cut_indices[local_i + 1]
                    sc_pcm = samples[s_smp:e_smp].tobytes()
                    vo = self._master_pcm_to_voiceover(
                        sc_pcm, orig_t, speaker_role=speaker_role, natural_mode=natural_mode
                    )
                    if vo:
                        results[start_i + local_i] = vo

            await asyncio.sleep(0.8)

        for idx, orig_t in enumerate(texts):
            if results[idx] is None:
                res_one = None
                try:
                    res_one = await self._call_edge_tts(
                        orig_t, voice_id=voice_id, speaker_role=speaker_role, natural_mode=natural_mode
                    )
                except Exception:
                    pass
                results[idx] = res_one or await self.generate_voiceover(
                    orig_t, voice_id=voice_id, speaker_role=speaker_role, natural_mode=natural_mode
                )
                await asyncio.sleep(0.4)

        return [r for r in results if r is not None]

    async def generate_dialogue_voiceovers(
        self, dialogue_items: List[tuple[str, str]], natural_mode: bool = True
    ) -> List[VoiceoverResult]:
        """Batch-synthesizes multi-character dialogue [(text, speaker_role), ...] grouped by role (2-3 sockets total!)."""
        if not dialogue_items:
            return []

        role_buckets: Dict[str, List[tuple[int, str]]] = {}
        for idx, (txt, role) in enumerate(dialogue_items):
            norm_role = role if role in ("narrator", "male_char", "female_char") else "narrator"
            role_buckets.setdefault(norm_role, []).append((idx, txt))

        ordered_results: List[Optional[VoiceoverResult]] = [None] * len(dialogue_items)
        for role, indexed_texts in role_buckets.items():
            texts_only = [t for _, t in indexed_texts]
            vos = await self.generate_batch_voiceovers(
                texts_only, speaker_role=role, natural_mode=natural_mode
            )
            for (orig_idx, _), vo in zip(indexed_texts, vos):
                ordered_results[orig_idx] = vo

        return [
            ordered_results[i]
            or self._generate_simulated_voiceover(dialogue_items[i][0], self.calculate_cost(dialogue_items[i][0]))
            for i in range(len(dialogue_items))
        ]

    async def _call_gtts(self, text: str) -> Optional[VoiceoverResult]:
        """Generates free MP3 speech using Google Translate TTS (gTTS)."""
        import io
        from gtts import gTTS

        is_vietnamese = any(ord(ch) > 127 for ch in text)
        lang = "vi" if is_vietnamese else "en"

        def _synth() -> bytes:
            buf = io.BytesIO()
            tts = gTTS(text=text, lang=lang, slow=False)
            tts.write_to_fp(buf)
            return buf.getvalue()

        logger.info(f"Generating free voiceover via gTTS (lang={lang}, atempo=1.22)...")
        audio_bytes = await asyncio.to_thread(_synth)
        if not audio_bytes or len(audio_bytes) < 200:
            return None

        audio_id = uuid.uuid4().hex[:12]
        storage_dir = "/tmp/aivideo_storage"
        os.makedirs(storage_dir, exist_ok=True)
        raw_path = os.path.join(storage_dir, f"{audio_id}_raw.mp3")
        local_audio_path = os.path.join(storage_dir, f"{audio_id}.mp3")
        with open(raw_path, "wb") as f:
            f.write(audio_bytes)

        # Speed up gTTS by 1.22x so it sounds crisp and natural rather than slow
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-i", raw_path, "-af", "atempo=1.22", "-c:a", "libmp3lame", "-q:a", "2", local_audio_path],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15
            )
            with open(local_audio_path, "rb") as f:
                audio_bytes = f.read()
            if os.path.exists(raw_path):
                os.remove(raw_path)
        except Exception:
            os.replace(raw_path, local_audio_path)

        duration = self._probe_audio_duration(audio_bytes)
        timestamps = self._estimate_word_timestamps(text, duration)
        audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")

        audio_url = settings.asset_url(f"/api/v1/assets/audio/{audio_id}.mp3")
        logger.info(f"gTTS audio saved ({duration}s) -> {audio_url}")
        return VoiceoverResult(
            audio_bytes=audio_bytes,
            audio_base64=audio_b64,
            audio_url=audio_url,
            duration_seconds=duration,
            character_count=len(text),
            predicted_cost_usd=0.0,
            word_timestamps=timestamps,
            provider="gtts",
        )

    def _generate_simulated_voiceover(self, text: str, cost_info: Dict[str, Any]) -> VoiceoverResult:
        """Simulates realistic word timestamps for development and offline testing."""
        words = text.split()
        timestamps: List[WordTimestamp] = []
        current_time = 0.0

        for w in words:
            word_duration = max(0.2, min(0.6, len(w) * 0.065))
            start = round(current_time, 3)
            end = round(current_time + word_duration, 3)
            timestamps.append(WordTimestamp(word=w, start=start, end=end))
            current_time = end + 0.05

        total_duration = round(current_time, 2)
        return VoiceoverResult(
            audio_bytes=b"RIFFmockaudiobytescontent",
            audio_base64=base64.b64encode(b"RIFFmockaudiobytescontent").decode("utf-8"),
            audio_url="https://assets.example.com/audio/sample_voiceover.mp3",
            duration_seconds=total_duration,
            character_count=cost_info["character_count"],
            predicted_cost_usd=cost_info["predicted_cost_usd"],
            word_timestamps=timestamps,
            provider="simulated",
        )


tts_service = TTSService()
