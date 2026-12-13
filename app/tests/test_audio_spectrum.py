"""频谱摘要的数值与紧凑性测试（真实 WAV，不访问网络/ffmpeg）。"""

from __future__ import annotations

import json
import math
import struct
import sys
import tempfile
import wave
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from application.audio_spectrum import analyze_wav_spectrum  # noqa: E402

RATE = 44100


def write_wav(path: Path, samples: list[float], *, rate: int = RATE) -> Path:
    """把 -1..1 的浮点采样写成 16-bit 单声道 WAV。"""
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(
            b"".join(
                struct.pack("<h", int(max(-1.0, min(1.0, value)) * 32767))
                for value in samples
            )
        )
    return path


def tone(frequency: float, seconds: float, amplitude: float = 0.5) -> list[float]:
    count = int(RATE * seconds)
    return [
        amplitude * math.sin(2.0 * math.pi * frequency * index / RATE)
        for index in range(count)
    ]


def silence(seconds: float) -> list[float]:
    return [0.0] * int(RATE * seconds)


def test_silence_is_flagged_and_has_no_fake_energy(tmp_path: Path) -> None:
    source = write_wav(tmp_path / "silence.wav", silence(1.0))
    result = analyze_wav_spectrum(source)

    assert result["ok"] is True, result
    assert result["silent"] is True
    assert result["peaks"]["peak_hz"] == 0
    assert "静音" in result["summary"]
    # 每个频段都落到功率下限，相对频谱全为 0（没有伪造峰值）。
    assert {band["relative_db"] for band in result["bands"]} == {0.0}


def test_sine_tone_peak_and_balance(tmp_path: Path) -> None:
    source = write_wav(tmp_path / "tone.wav", tone(440.0, 2.0))
    result = analyze_wav_spectrum(source, bands=24)

    assert result["ok"] is True, result
    assert result["silent"] is False
    assert abs(result["peaks"]["peak_hz"] - 440.0) <= 15.0, result["peaks"]
    assert abs(result["peaks"]["centroid_hz"] - 440.0) <= 120.0
    assert result["balance"]["mid_share"] > 0.9
    bands = result["bands"]
    assert len(bands) == 24
    # 440 Hz 所在频段的相对能量应为全场最高（0）。
    hottest = max(bands, key=lambda band: band["relative_db"])
    assert hottest["low_hz"] <= 440.0 <= hottest["high_hz"]
    assert hottest["relative_db"] == 0.0


def test_window_selects_only_the_requested_part(tmp_path: Path) -> None:
    samples = silence(1.0) + tone(1000.0, 1.0) + silence(1.0)
    source = write_wav(tmp_path / "window.wav", samples)

    in_window = analyze_wav_spectrum(source, start=1.0, end=2.0)
    assert in_window["silent"] is False
    assert abs(in_window["peaks"]["peak_hz"] - 1000.0) <= 20.0
    assert in_window["window"]["start"] == pytest.approx(1.0, abs=0.01)

    before = analyze_wav_spectrum(source, start=0.0, end=0.5)
    assert before["silent"] is True


def test_timeline_shows_high_band_arriving_later(tmp_path: Path) -> None:
    samples = silence(2.0) + tone(8000.0, 2.0, amplitude=0.4)
    source = write_wav(tmp_path / "timeline.wav", samples)
    result = analyze_wav_spectrum(source)

    assert result["ok"] is True, result
    assert result["silent"] is False
    assert result["timeline"]["slices"] >= 4
    timeline = result["timeline"]["relative_db"]
    first = max(timeline[0])
    last = max(timeline[-1])
    # 前半段静音、后半段有 8 kHz 能量：首片应明显低于末片。
    assert last > first + 10


def test_result_stays_compact_for_long_audio(tmp_path: Path) -> None:
    source = write_wav(tmp_path / "long.wav", tone(220.0, 4.0))
    result = analyze_wav_spectrum(source, bands=48)

    assert result["fft_size"] <= 16384
    assert result["frames"] <= 48
    assert len(result["bands"]) == 48
    payload = json.dumps(result, ensure_ascii=False)
    # 默认 24 段时更小；48 段 + 8 片时间轴也必须远小于工具结果上限。
    assert len(payload) < 16000, len(payload)


def test_rejects_non_wav(tmp_path: Path) -> None:
    source = tmp_path / "broken.wav"
    source.write_bytes(b"not a wave file")
    result = analyze_wav_spectrum(source)
    assert result["ok"] is False
    assert "无法读取" in result["error"]


def test_short_clip_uses_smaller_fft_and_still_returns_bands(tmp_path: Path) -> None:
    source = write_wav(tmp_path / "short.wav", tone(300.0, 0.05))
    result = analyze_wav_spectrum(source, bands=12, fft_size=8192)
    assert result["ok"] is True, result
    assert result["fft_size"] < 8192
    assert len(result["bands"]) == 12
