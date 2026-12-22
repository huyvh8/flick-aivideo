import logging
import os
import re
from typing import Any, Dict, List, Set

logger = logging.getLogger(__name__)

VN_STOPWORDS = {
    "và", "của", "là", "cho", "với", "trong", "những", "một", "các", "để",
    "mà", "thì", "khi", "đã", "đang", "sẽ", "tôi", "ông", "bà", "cô", "anh",
    "em", "họ", "này", "kia", "đó", "từ", "về", "ra", "vào", "lên", "xuống",
    "lại", "rồi", "như", "chỉ", "cũng", "nhưng", "vì", "nên", "hay", "hoặc",
    "bị", "được", "có", "ở", "tại", "qua", "bằng", "cả", "mọi", "vẫn", "đều",
}


class SubtitleBuilder:
    """Advanced SubStation Alpha (.ass) Subtitle Generator with 9:16 Safe-Zone & Hook/Kim-Cú Keyword Highlighting."""

    # ASS Color format is &HAABBGGRR&
    COLOR_WHITE = "&H00FFFFFF&"
    COLOR_YELLOW = "&H0000D7FF&"      # #FFD700 -> B=00, G=D7, R=FF
    COLOR_NEON_GREEN = "&H0066FF00&"  # #00FF66
    COLOR_CYAN = "&H00F8BD38&"        # #38BDF8 (Male Character)
    COLOR_ROSE = "&H008571FB&"        # #FB7185 (Female Character / Hook Accent)
    COLOR_AMBER_GOLD = "&H004FD7FF&"  # #FFD74F (Golden Quote / Kim Cú Accent)
    COLOR_CREAM_GOLD = "&H00A8E6FF&"  # #FFE6A8
    COLOR_AUTHORITY_CREAM = "&H00A3E6F5&"  # #F5E6A3 (@jaxautomates pale cream-yellow)
    COLOR_SOFT_WHITE = "&H00F8FAFC&"
    COLOR_OUTLINE = "&H00080D1A&"
    COLOR_SHADOW = "&H90000000&"

    # Strict 9:16 TikTok / Reels / YT Shorts Safe-Zone constants (avoids right-side icon rail & bottom caption HUD)
    SAFE_ZONE_MARGIN_V = 385
    SAFE_ZONE_MARGIN_L = 76
    SAFE_ZONE_MARGIN_R = 172

    @classmethod
    def _format_ass_time(cls, seconds: float) -> str:
        seconds = max(0.0, seconds)
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        centis = int(round((seconds - int(seconds)) * 100))
        if centis >= 100:
            centis = 99
        return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"

    @staticmethod
    def _pick_keyword_indices(chunk_words: List[str], beat_type: str) -> Set[int]:
        """Selects 1-2 high-impact content words to highlight on Hook and Golden Quote beats."""
        if beat_type not in ("hook", "golden_quote") or not chunk_words:
            return set()
        scored = []
        for idx, raw_w in enumerate(chunk_words):
            clean = re.sub(r"[^\wÀ-ỹ]", "", raw_w, flags=re.UNICODE).lower()
            if len(clean) >= 3 and clean not in VN_STOPWORDS:
                bonus = 4 if any(ch.isdigit() for ch in clean) else 0
                scored.append((len(clean) + bonus, idx))
        if not scored:
            return set()
        scored.sort(reverse=True)
        max_picks = 2 if len(chunk_words) >= 4 else 1
        return {idx for _, idx in scored[:max_picks]}

    @classmethod
    def generate_header(
        cls,
        width: int = 1080,
        height: int = 1920,
        font_name: str = "Be Vietnam Pro",
        font_size: int = 64,
        highlight_color: str = COLOR_YELLOW,
        cinema_mode: bool = False,
        dark_authority: bool = False,
    ) -> str:
        """Constructs the ASS script header adhering to 9:16 Safe-Zone or Dark-Room Authority right-column layout."""
        if dark_authority:
            eff_size = 46 if height > width else 36
            margin_v = 0
            margin_l = int(width * 0.56) if height > width else int(width * 0.52)
            margin_r = 54
            outline_w = 1.6
            shadow_w = 1.2
            primary_col = cls.COLOR_AUTHORITY_CREAM
            alignment = 5  # Center-middle within the right-hand negative-space column
            bold_flag = -1
        elif cinema_mode:
            eff_size = 46 if height > width else 38
            margin_v = cls.SAFE_ZONE_MARGIN_V if height > width else 86
            margin_l = cls.SAFE_ZONE_MARGIN_L if height > width else 64
            margin_r = cls.SAFE_ZONE_MARGIN_R if height > width else 64
            outline_w = 3.2
            shadow_w = 1.6
            primary_col = cls.COLOR_SOFT_WHITE
            alignment = 2
            bold_flag = -1
        else:
            eff_size = font_size
            margin_v = 260 if height > width else 90
            margin_l = 48
            margin_r = 120 if height > width else 48
            outline_w = 4.8
            shadow_w = 2.2
            primary_col = cls.COLOR_WHITE
            alignment = 2
            bold_flag = -1

        header = f"""[Script Info]
Title: AIVideo-Auto Safe-Zone Kinetic Subtitles
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.601
PlayResX: {width}
PlayResY: {height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{eff_size},{primary_col},{highlight_color},{cls.COLOR_OUTLINE},{cls.COLOR_SHADOW},{bold_flag},0,0,0,100,100,0.4,0,1,{outline_w},{shadow_w},{alignment},{margin_l},{margin_r},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        return header

    @classmethod
    def build_ass_content(
        cls,
        words_data: List[Dict[str, Any]],
        width: int = 1080,
        height: int = 1920,
        highlight_color: str = "yellow",
        words_per_chunk: int = 3,
        cinema_mode: bool = False,
        beat_type: str = "setup",
        dark_authority: bool = False,
        font_name: str = "Be Vietnam Pro",
    ) -> str:
        """Generates .ass subtitle content: Safe-Zone steady lines or Dark-Room Authority right-column 1-3 word beats."""
        c_key = highlight_color.lower().strip()
        if dark_authority:
            selected_color = cls.COLOR_AUTHORITY_CREAM
            eff_chunk = 3
        elif cinema_mode:
            selected_color = cls.COLOR_AMBER_GOLD if beat_type == "golden_quote" else (
                cls.COLOR_ROSE if beat_type == "hook" else cls.COLOR_CREAM_GOLD
            )
            eff_chunk = 5
        elif c_key in ("green", "neon_green"):
            selected_color = cls.COLOR_NEON_GREEN
            eff_chunk = words_per_chunk
        elif c_key == "cyan":
            selected_color = cls.COLOR_CYAN
            eff_chunk = words_per_chunk
        elif c_key == "rose":
            selected_color = cls.COLOR_ROSE
            eff_chunk = words_per_chunk
        else:
            selected_color = cls.COLOR_YELLOW
            eff_chunk = words_per_chunk

        header = cls.generate_header(
            width=width,
            height=height,
            font_name=font_name,
            highlight_color=selected_color,
            cinema_mode=cinema_mode,
            dark_authority=dark_authority,
        )

        if not words_data:
            return header

        valid_words = []
        for w in words_data:
            word_text = str(w.get("word", "")).strip()
            start = float(w.get("start", 0.0))
            end = float(w.get("end", start + 0.3))
            if word_text and end > start:
                valid_words.append({"word": word_text, "start": start, "end": end})

        if not valid_words:
            return header

        dialogue_lines: List[str] = []

        i = 0
        while i < len(valid_words):
            step = eff_chunk
            if cinema_mode and len(valid_words) - (i + eff_chunk) == 1:
                step = eff_chunk + 1
            chunk = valid_words[i : i + step]
            if dark_authority:
                c_start = cls._format_ass_time(chunk[0]["start"])
                c_end = cls._format_ass_time(chunk[-1]["end"])
                raw_words = [w["word"] for w in chunk]
                # Keep casual lowercase rhythm while preserving uppercase acronyms/currencies (AI, MCP, USD)
                styled = [w if (w.isupper() and len(w) >= 2) or "$" in w else w.lower() for w in raw_words]
                if len(styled) == 3 and len(" ".join(styled)) > 13:
                    phrase_txt = f"{styled[0]} {styled[1]}\\N{styled[2]}"
                elif len(styled) == 2 and len(" ".join(styled)) > 14:
                    phrase_txt = f"{styled[0]}\\N{styled[1]}"
                else:
                    phrase_txt = " ".join(styled)
                dialogue_lines.append(
                    f"Dialogue: 0,{c_start},{c_end},Default,,0,0,0,,{{\\fad(40,40)}}{phrase_txt}"
                )
            elif cinema_mode:
                c_start = cls._format_ass_time(chunk[0]["start"])
                c_end = cls._format_ass_time(chunk[-1]["end"])
                hi_idxs = cls._pick_keyword_indices([w["word"] for w in chunk], beat_type)
                parts = []
                for j, w in enumerate(chunk):
                    if j in hi_idxs:
                        parts.append(f"{{\\c{selected_color}\\b1}}{w['word']}{{\\c{cls.COLOR_SOFT_WHITE}\\b0}}")
                    else:
                        parts.append(w["word"])
                phrase_txt = "{\\fad(90,90)}" + " ".join(parts)
                dialogue_lines.append(
                    f"Dialogue: 0,{c_start},{c_end},Default,,0,0,0,,{phrase_txt}"
                )
            else:
                for idx, active_word in enumerate(chunk):
                    w_start = active_word["start"]
                    w_end = active_word["end"]
                    rendered_parts = []
                    for j, w in enumerate(chunk):
                        if j == idx:
                            rendered_parts.append(
                                f"{{\\c{selected_color}\\fscx112\\fscy112}}{w['word']}{{\\c{cls.COLOR_WHITE}\\fscx100\\fscy100}}"
                            )
                        else:
                            rendered_parts.append(w["word"])
                    text_line = " ".join(rendered_parts)
                    start_str = cls._format_ass_time(w_start)
                    end_str = cls._format_ass_time(w_end)
                    dialogue_lines.append(
                        f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{text_line}"
                    )

            i += step

        return header + "\n".join(dialogue_lines) + "\n"

    @classmethod
    def export_ass_file(
        cls,
        words_data: List[Dict[str, Any]],
        output_file_path: str,
        width: int = 1080,
        height: int = 1920,
        highlight_color: str = "yellow",
        cinema_mode: bool = False,
        beat_type: str = "setup",
        dark_authority: bool = False,
        font_name: str = "Be Vietnam Pro",
    ) -> str:
        """Writes .ass subtitle string to a specified file path."""
        content = cls.build_ass_content(
            words_data=words_data,
            width=width,
            height=height,
            highlight_color=highlight_color,
            cinema_mode=cinema_mode,
            beat_type=beat_type,
            dark_authority=dark_authority,
            font_name=font_name,
        )
        os.makedirs(os.path.dirname(os.path.abspath(output_file_path)), exist_ok=True)
        with open(output_file_path, "w", encoding="utf-8") as f:
            f.write(content)
        logger.info(f"Generated Safe-Zone ASS subtitles ({len(words_data)} words, beat={beat_type}) -> {output_file_path}")
        return output_file_path
