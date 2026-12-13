"""音频频谱分析：把 WAV 压成模型可读的频段能量摘要。

AI 助手需要「频谱」来判断低频浑浊、鼻音、齿音/高频刺耳、整体明暗，但它既
不能看图，也不该收到几千个 FFT bin。本模块把任意长度的音频压成：

- 一组对数频段（默认 24 段）的 dB / 相对 dB；
- 频谱重心、85% 滚降、平坦度、峰值频率、波峰因数；
- 低/中/高频能量占比；
- 最多 8 个时间片的相对频谱（可选），用于观察齿音或低频是否只出现在某一段。

性能约束：最多读取 48 个分析帧（每帧 `fft_size` 个采样），与音频总时长无关；
重复调用由调用方按文件 stat + 参数缓存。静音返回 `silent=True`，不伪造能量。
"""

from __future__ import annotations

import math
import wave
from pathlib import Path
from typing import Any

_MIN_HZ = 20.0
_MIN_BANDS = 6
_MAX_BANDS = 48
_MIN_FFT_SIZE = 256
_MAX_FFT_SIZE = 16384
_MAX_FRAMES = 48
_MAX_TIMELINE_SLICES = 8
_POWER_FLOOR = 1e-24
_SILENT_PEAK = 1e-6


def _clamp_int(value: Any, low: int, high: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _clamp_float(value: Any, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return number


def _power_of_two_at_most(value: int) -> int:
    if value <= 1:
        return 1
    return 1 << (int(value).bit_length() - 1)


def _frame_positions(start: int, span: int, fft_size: int, max_frames: int) -> list[int]:
    """在 [start, start+span) 内均匀取不超过 max_frames 个 FFT 帧起点。"""
    if span <= fft_size:
        return [start]
    last = start + span - fft_size
    count = max(1, min(max_frames, span // max(1, fft_size // 2)))
    if count <= 1:
        return [start]
    step = (last - start) / (count - 1)
    return [int(round(start + index * step)) for index in range(count)]


def _decode_pcm(raw: bytes, width: int, channels: int, np: Any) -> Any:
    """PCM → 单声道 float32（-1..1）；多声道取平均，避免只分析左声道。"""
    if not raw:
        return np.zeros(0, dtype=np.float32)
    if width == 1:
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 2:
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    else:
        data = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    usable = (data.size // channels) * channels
    if usable <= 0:
        return np.zeros(0, dtype=np.float32)
    data = data[:usable].reshape(-1, channels)
    if channels > 1:
        data = data.mean(axis=1)
    else:
        data = data[:, 0]
    return data.astype(np.float32)


def _band_edges(high_hz: float, count: int, np: Any) -> Any:
    return np.geomspace(_MIN_HZ, max(_MIN_HZ * 1.5, high_hz), count + 1)


def _band_levels(power: Any, freqs: Any, edges: Any, np: Any) -> list[float]:
    """每个对数频段的平均功率（平方幅度），频段过窄时退回最近 bin。"""
    levels: list[float] = []
    for index in range(len(edges) - 1):
        low = float(edges[index])
        high = float(edges[index + 1])
        mask = (freqs >= low) & (freqs < high)
        if bool(np.any(mask)):
            value = float(np.mean(power[mask]))
        else:
            center = (low + high) / 2.0
            nearest = int(np.argmin(np.abs(freqs - center)))
            value = float(power[nearest])
        levels.append(max(value, _POWER_FLOOR))
    return levels


def _db(value: float) -> float:
    return 10.0 * math.log10(max(value, _POWER_FLOOR))


def _range_stats(power: Any, freqs: Any, low: float, high: float, np: Any) -> tuple[float, float]:
    """返回 (平均功率, 该频段功率占 20 Hz 以上总功率的比例)。"""
    total_mask = freqs >= _MIN_HZ
    total = float(np.sum(power[total_mask]))
    mask = (freqs >= low) & (freqs < high)
    if not bool(np.any(mask)):
        return _POWER_FLOOR, 0.0
    level = float(np.mean(power[mask]))
    share = float(np.sum(power[mask]) / total) if total > 0 else 0.0
    return max(level, _POWER_FLOOR), max(0.0, min(1.0, share))


def _timeline_slices(frames: list[Any], max_slices: int) -> list[Any]:
    """把逐帧功率平均成最多 max_slices 段（段内平均功率，不是平均 dB）。"""
    if len(frames) <= max_slices:
        return frames
    slices: list[Any] = []
    for index in range(max_slices):
        first = round(index * len(frames) / max_slices)
        last = max(first + 1, round((index + 1) * len(frames) / max_slices))
        group = frames[first:last]
        slices.append(sum(group[1:], group[0]) / len(group))
    return slices


def analyze_wav_spectrum(
    source: Path | str,
    *,
    start: float = 0.0,
    end: float | None = None,
    bands: int = 24,
    fft_size: int = 8192,
    include_timeline: bool = True,
) -> dict[str, Any]:
    """读取 WAV 并返回紧凑频谱摘要；失败时返回 ``{"ok": False, "error": ...}``。"""
    path = Path(source)
    try:
        handle = wave.open(str(path), "rb")
    except (OSError, wave.Error) as exc:
        return {"ok": False, "error": f"无法读取 WAV 文件：{exc}"}
    with handle as wf:
        total = wf.getnframes()
        channels = max(1, wf.getnchannels())
        width = wf.getsampwidth()
        rate = max(1, wf.getframerate())
        if total <= 0:
            return {"ok": False, "error": "音频为空"}
        if width not in (1, 2, 4):
            return {"ok": False, "error": f"不支持的 WAV 位深：{width * 8} bit"}
        start_seconds = max(0.0, _clamp_float(start, 0.0))
        start_frame = min(total, int(round(start_seconds * rate)))
        if end is None:
            end_frame = total
        else:
            end_seconds = max(start_seconds, _clamp_float(end, float(total) / rate))
            end_frame = min(total, int(round(end_seconds * rate)))
        span = end_frame - start_frame
        if span <= 0:
            return {"ok": False, "error": "分析时间范围为空"}
        requested_fft = _clamp_int(fft_size, _MIN_FFT_SIZE, _MAX_FFT_SIZE, 8192)
        # 短片段用更小的 FFT，避免整段都靠补零；再大也大不过片段本身。
        fft_size = max(256, min(requested_fft, _power_of_two_at_most(max(256, span))))
        band_count = _clamp_int(bands, _MIN_BANDS, _MAX_BANDS, 24)
        positions = _frame_positions(start_frame, span, fft_size, _MAX_FRAMES)
        try:
            import numpy as np
        except ImportError:  # pragma: no cover - 应用环境必带 numpy
            return {"ok": False, "error": "频谱分析需要 numpy"}
        window = np.hanning(fft_size).astype(np.float32)
        window_norm = float(window.sum()) / 2.0 or 1.0
        power_sum = np.zeros(fft_size // 2 + 1, dtype=np.float64)
        frame_powers: list[Any] = []
        sample_power_sum = 0.0
        sample_count = 0
        peak = 0.0
        for position in positions:
            try:
                wf.setpos(position)
                raw = wf.readframes(fft_size)
            except (OSError, wave.Error):
                continue
            samples = _decode_pcm(raw, width, channels, np)
            if samples.size == 0:
                continue
            peak = max(peak, float(np.max(np.abs(samples))))
            sample_power_sum += float(np.sum(samples.astype(np.float64) ** 2))
            sample_count += int(samples.size)
            if samples.size < fft_size:
                samples = np.pad(samples, (0, fft_size - samples.size))
            magnitudes = np.abs(np.fft.rfft(samples * window)) / window_norm
            frame_power = magnitudes.astype(np.float64) ** 2
            frame_powers.append(frame_power)
            power_sum += frame_power
        if not frame_powers:
            return {"ok": False, "error": "没有读到可分析的音频帧"}
        average_power = power_sum / len(frame_powers)
        freqs = np.fft.rfftfreq(fft_size, 1.0 / rate)
        max_hz = min(20000.0, rate / 2.0 * 0.98)
        edges = _band_edges(max_hz, band_count, np)
        levels = _band_levels(average_power, freqs, edges, np)
        silent = peak <= _SILENT_PEAK
        db_values = [_db(value) for value in levels]
        top_db = max(db_values)
        relative = [round(value - top_db, 1) for value in db_values]
        band_items = [
            {
                "hz": round(math.sqrt(float(edges[index]) * float(edges[index + 1])), 1),
                "low_hz": round(float(edges[index]), 1),
                "high_hz": round(float(edges[index + 1]), 1),
                "db": round(db_values[index], 1),
                "relative_db": relative[index],
            }
            for index in range(band_count)
        ]
        valid = freqs >= _MIN_HZ
        total_power = float(np.sum(average_power[valid]))
        if total_power <= _POWER_FLOOR:
            centroid = 0.0
            rolloff = 0.0
            flatness = 0.0
            peak_hz = 0.0
        else:
            centroid = float(np.sum(freqs[valid] * average_power[valid]) / total_power)
            cumulative = np.cumsum(average_power[valid])
            cumulative /= total_power
            rolloff_index = int(np.searchsorted(cumulative, 0.85))
            rolloff = float(freqs[valid][min(rolloff_index, len(freqs[valid]) - 1)])
            flatness = float(
                math.exp(float(np.mean(np.log(average_power[valid] + _POWER_FLOOR))))
                / (float(np.mean(average_power[valid])) + _POWER_FLOOR)
            )
            flatness = max(0.0, min(1.0, flatness))
            peak_hz = float(freqs[valid][int(np.argmax(average_power[valid]))])
        rms = math.sqrt(sample_power_sum / sample_count) if sample_count else 0.0
        crest_db = 20.0 * math.log10(peak / rms) if rms > 0 and peak > 0 else 0.0
        low_power, low_share = _range_stats(average_power, freqs, _MIN_HZ, 250.0, np)
        mid_power, mid_share = _range_stats(average_power, freqs, 250.0, 4000.0, np)
        high_power, high_share = _range_stats(average_power, freqs, 4000.0, max_hz, np)
        dominant = band_items[int(np.argmax(db_values))] if band_items else None
        if silent:
            summary = "近乎静音，没有可用的频谱能量。"
        else:
            summary = (
                f"频谱能量集中在 {float(dominant['hz']) if dominant else 0:.0f} Hz 附近；"
                f"重心 {centroid:.0f} Hz，85% 滚降 {rolloff:.0f} Hz。"
                f"低频/中频/高频为 {_db(low_power):.1f}/{_db(mid_power):.1f}/{_db(high_power):.1f} dB。"
            )
        result: dict[str, Any] = {
            "ok": True,
            "silent": silent,
            "sample_rate": rate,
            "channels": channels,
            "fft_size": fft_size,
            "frames": len(frame_powers),
            "window": {
                "start": round(start_frame / rate, 3),
                "end": round(end_frame / rate, 3),
                "duration": round(span / rate, 3),
            },
            "bands": band_items,
            "peaks": {
                "peak_hz": round(peak_hz, 1),
                "centroid_hz": round(centroid, 1),
                "rolloff_hz": round(rolloff, 1),
                "flatness": round(flatness, 4),
                "crest_db": round(crest_db, 1),
            },
            "balance": {
                "low_hz": [20, 250],
                "mid_hz": [250, 4000],
                "high_hz": [4000, round(max_hz, 1)],
                "low_db": round(_db(low_power), 1),
                "mid_db": round(_db(mid_power), 1),
                "high_db": round(_db(high_power), 1),
                "low_share": round(low_share, 3),
                "mid_share": round(mid_share, 3),
                "high_share": round(high_share, 3),
            },
            "summary": summary,
        }
        if include_timeline:
            slices = _timeline_slices(frame_powers, _MAX_TIMELINE_SLICES)
            timeline = []
            for frame_power in slices:
                frame_levels = _band_levels(frame_power, freqs, edges, np)
                timeline.append(
                    [round(_db(value) - top_db, 1) for value in frame_levels]
                )
            result["timeline"] = {
                "slices": len(timeline),
                "slice_seconds": round(span / rate / max(1, len(timeline)), 3),
                "relative_db": timeline,
            }
        return result
