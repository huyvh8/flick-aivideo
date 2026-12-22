import numpy as np
from app.services.tts_service import tts_service


def test_prepare_dramatic_vietnamese_text():
    raw = "Thị giá VIX xoay quanh 12.65 nghìn đồng, nhưng khối ngoại bất ngờ tung >100 tỷ mua ròng P/B."
    out = tts_service._prepare_dramatic_vietnamese_text(raw)
    assert "12 phẩy 65" in out
    assert "... nhưng" in out
    assert "hơn 100" in out
    assert "P trên B" in out
    assert out.endswith("!")


def test_sculpt_dramatic_wav_splits_at_silence_valley():
    sr = 44100
    t1 = np.linspace(0, 1.8, int(sr * 1.8), endpoint=False)
    t2 = np.linspace(0, 1.8, int(sr * 1.8), endpoint=False)
    loud1 = (np.sin(2 * np.pi * 220 * t1) * 12000).astype(np.int16)
    silence = np.zeros(int(sr * 0.15), dtype=np.int16)
    loud2 = (np.sin(2 * np.pi * 260 * t2) * 12000).astype(np.int16)
    pcm = np.concatenate([loud1, silence, loud2]).tobytes()

    b1, b2 = tts_service._sculpt_dramatic_wav(pcm, sample_rate=sr)
    assert len(b1) > 0 and len(b2) > 0
    split_sample = len(b1) // 2
    assert int(sr * 1.75) <= split_sample <= int(sr * 1.98)
