"""RVC 性别因子/声线粗细 (formant) parameter and DSP tests."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from domain import InferenceParams
from infrastructure import rvc_engine
from infrastructure.formant_shift import shift_formants

SAMPLE_RATE = 44100


def _formant_noise(seed: int = 3, formants=((500.0, 70.0), (1500.0, 110.0), (2500.0, 170.0))):
    """Band-limited noise whose long-term spectrum has three formant humps."""
    length = SAMPLE_RATE * 2
    rng = np.random.default_rng(seed)
    frequencies = np.fft.rfftfreq(length, 1 / SAMPLE_RATE)
    envelope = np.full(frequencies.size, 0.015)
    for center, width in formants:
        envelope += np.exp(-0.5 * ((frequencies - center) / width) ** 2)
    spectrum = (
        rng.standard_normal(frequencies.size) + 1j * rng.standard_normal(frequencies.size)
    ) * envelope
    signal = np.fft.irfft(spectrum, n=length)
    return signal * (0.5 / np.max(np.abs(signal)))


def _envelope(signal: np.ndarray) -> np.ndarray:
    size = 4096
    frames = np.lib.stride_tricks.sliding_window_view(signal, size)[::2048]
    magnitude = np.abs(np.fft.rfft(frames * np.hanning(size), axis=-1))
    log_magnitude = np.log(magnitude + 1e-12).mean(0)
    return np.convolve(log_magnitude, np.ones(41) / 41, mode="same")


def _peak_near(signal: np.ndarray, frequency: float, tolerance: float = 250.0) -> float:
    frequencies = np.fft.rfftfreq(4096, 1 / SAMPLE_RATE)
    envelope = _envelope(signal)
    mask = (frequencies >= frequency - tolerance) & (frequencies <= frequency + tolerance)
    return float(frequencies[mask][np.argmax(envelope[mask])])


def test_inference_params_clamp_rvc_formant() -> None:
    assert InferenceParams.from_dict({}).rvc_formant == 0.0
    assert InferenceParams.from_dict({"rvc_formant": 1.25}).rvc_formant == 1.25
    assert InferenceParams.from_dict({"rvcFormant": 0.4}).rvc_formant == 0.4
    assert InferenceParams.from_dict({"rvc_formant": 9}).rvc_formant == 2.0
    assert InferenceParams.from_dict({"rvc_formant": -9}).rvc_formant == -2.0


def test_realtime_rvc_session_passes_formant(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    python = tmp_path / "python.exe"
    worker = tmp_path / "rvc_worker.py"
    model = tmp_path / "voice.pth"
    for path in (python, worker, model):
        path.write_bytes(b"test")
    captured: dict = {}

    class Session:
        def __init__(self, command, **kwargs):  # noqa: ANN001
            captured["command"] = command

    monkeypatch.setattr(rvc_engine.config, "RVC_PYTHON", python)
    monkeypatch.setattr(rvc_engine.config, "RVC_WORKER", worker)
    monkeypatch.setattr(rvc_engine.config, "rvc_engine_ready", lambda: True)
    monkeypatch.setattr(rvc_engine, "PersistentInferenceSession", Session)

    params = InferenceParams.from_dict({"device": "cpu", "rvc_formant": 0.75})
    rvc_engine.RvcEngine().open_realtime_session(
        {"main_model_path": str(model)}, params, low_latency=True
    )

    command = captured["command"]
    assert command[command.index("--formant") + 1] == "0.75"


def test_formant_shift_is_noop_for_zero_and_keeps_length() -> None:
    signal = _formant_noise()
    assert np.array_equal(shift_formants(signal, SAMPLE_RATE, 0.0), signal)

    shifted = shift_formants(signal, SAMPLE_RATE, 1.0)
    assert shifted.shape == signal.shape
    assert np.isfinite(shifted).all()
    assert float(np.max(np.abs(shifted))) <= 1.0


def test_formant_shift_moves_envelope_but_not_pitch() -> None:
    signal = _formant_noise()
    rest = [_peak_near(signal, center) for center in (500.0, 1500.0, 2500.0)]

    for semitones, tolerance in ((1.0, 0.04), (-1.0, 0.04), (2.0, 0.09), (-2.0, 0.09)):
        ratio = 2 ** (semitones / 12)
        shifted = shift_formants(signal, SAMPLE_RATE, semitones)
        for source in rest:
            expected = source * ratio
            actual = _peak_near(shifted, expected)
            assert abs(actual - expected) / expected <= tolerance, (
                semitones,
                source,
                expected,
                actual,
            )


def test_worker_keeps_render_when_formant_dsp_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    from infrastructure import rvc_worker

    class Vc:
        tgt_sr = SAMPLE_RATE

    class Rvc:
        vc = Vc()
        formant = 1.0

    def explode(*_args, **_kwargs):
        raise RuntimeError("dsp failure")

    monkeypatch.setattr(rvc_worker, "shift_formants", explode)
    audio = np.zeros(256, dtype=np.int16)
    assert rvc_worker._apply_formant_shift(Rvc(), audio) is audio


def test_worker_skips_formant_when_helper_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    from infrastructure import rvc_worker

    class Vc:
        tgt_sr = SAMPLE_RATE

    class Rvc:
        vc = Vc()
        formant = 1.0

    monkeypatch.setattr(rvc_worker, "shift_formants", None)
    monkeypatch.setattr(rvc_worker, "_formant_missing_warned", False)
    audio = np.zeros(256, dtype=np.int16)
    # 旧安装包缺少 formant_shift.py 时只关闭共振峰处理，不能抛出异常。
    assert rvc_worker._apply_formant_shift(Rvc(), audio) is audio


def test_worker_applies_formant_at_model_sample_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    from infrastructure import rvc_worker

    calls: list[tuple[int, float]] = []

    def fake(audio, sample_rate, semitones):
        calls.append((sample_rate, semitones))
        return audio

    class Vc:
        tgt_sr = 40000

    class Rvc:
        vc = Vc()
        formant = -0.65

    monkeypatch.setattr(rvc_worker, "shift_formants", fake)
    audio = np.zeros(256, dtype=np.int16)
    rvc_worker._apply_formant_shift(Rvc(), audio)
    assert calls == [(40000, -0.65)]


def test_formant_shift_keeps_the_sung_pitch() -> None:
    t = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    tone = np.zeros_like(t)
    for harmonic in range(1, 40):
        frequency = 200.0 * harmonic
        if frequency >= SAMPLE_RATE / 2:
            break
        tone += np.sin(2 * math.pi * frequency * t + harmonic) / harmonic
    tone *= 0.5 / np.max(np.abs(tone))

    for semitones in (2.0, 1.0, -1.0, -2.0):
        shifted = shift_formants(tone, SAMPLE_RATE, semitones)
        assert _pitch(shifted) == pytest.approx(_pitch(tone), rel=0.002)


def test_formant_shift_accepts_int16_pcm() -> None:
    signal = _formant_noise()
    pcm = np.rint(signal * 32767.0).astype(np.int16)
    shifted = shift_formants(pcm, SAMPLE_RATE, 1.5)
    assert shifted.dtype == np.int16
    assert shifted.shape == pcm.shape
    assert int(np.max(np.abs(shifted.astype(np.int32)))) < 32768


def test_formant_shift_keeps_block_loudness() -> None:
    signal = _formant_noise()
    source_rms = float(np.sqrt(np.mean(signal * signal)))
    for semitones in (2.0, -2.0):
        shifted = shift_formants(signal, SAMPLE_RATE, semitones)
        shifted_rms = float(np.sqrt(np.mean(shifted * shifted)))
        assert shifted_rms == pytest.approx(source_rms, rel=0.02)


def test_formant_shift_handles_stereo_and_too_short_blocks() -> None:
    signal = _formant_noise()
    stereo = np.stack((signal, signal * 0.5), axis=1)
    shifted = shift_formants(stereo, SAMPLE_RATE, 1.0)
    assert shifted.shape == stereo.shape

    tiny = np.arange(32, dtype=np.int16)
    assert np.array_equal(shift_formants(tiny, SAMPLE_RATE, 1.0), tiny)


def _pitch(signal: np.ndarray) -> float:
    """Estimate F0 from the strongest autocorrelation lag of one steady frame."""
    frame = signal[SAMPLE_RATE // 3 : SAMPLE_RATE // 3 + 8192]
    windowed = frame * np.hanning(frame.size)
    correlation = np.correlate(windowed, windowed, "full")[frame.size - 1 :]
    low = int(SAMPLE_RATE / 600)
    high = int(SAMPLE_RATE / 80)
    lag = low + int(np.argmax(correlation[low:high]))
    return SAMPLE_RATE / lag


def test_pitch_of_synthetic_signal_is_stable() -> None:
    """Guard the helper used by the formant test: a 220 Hz tone stays 220 Hz."""
    t = np.arange(SAMPLE_RATE) / SAMPLE_RATE
    tone = 0.5 * np.sin(2 * math.pi * 220.0 * t)
    assert _pitch(tone) == pytest.approx(220.0, rel=0.01)
