"""Voice-thickness / gender factor formant shift for converted vocals.

RVC's realtime voice changer exposes one ``formant`` slider labelled
``性别因子/声线粗细``.  It moves the spectral envelope (the vocal-tract
resonances) up or down while leaving the sung pitch and the duration alone:
negative values sound deeper/masculine, positive values brighter/feminine.

The reference implementation feeds the model a pitch-compensated F0 and
resamples the synthesised block, which needs a realtime generator that can
produce a longer block than its input.  The offline pipeline used by this
application always renders exactly the input duration, so the same audible
result is produced here in the STFT domain: the smooth spectral envelope is
estimated per frame and warped by ``2 ** (semitones / 12)``, then the frame is
rebuilt with its original phase.  Harmonic spacing (pitch) and timing stay
untouched; only the resonance peaks move, so the block keeps its length and
stays sample aligned with the instrumental.

The helper accepts mono or stereo samples, either float in ``[-1, 1]`` or int16
PCM, and returns the same dtype and shape.
"""

from __future__ import annotations

import math

# The gain applied to the warped envelope is clipped so a deep spectral valley
# between two formants cannot turn into a loud artificial peak.
_MAX_GAIN_DB = 12.0


def shift_formants(
    samples,
    sample_rate: int,
    semitones: float,
    *,
    max_gain_db: float = _MAX_GAIN_DB,
):
    """Move the spectral envelope of ``samples`` by ``semitones``.

    ``semitones`` is the same unit as RVC's ``性别因子/声线粗细`` slider
    (roughly -2~2).  A value of 0 returns the input unchanged.
    """
    import numpy as np

    data = np.asarray(samples)
    if data.size == 0 or not math.isfinite(float(semitones)):
        return data
    shift = float(semitones)
    if abs(shift) < 1e-4:
        return data
    ratio = 2.0 ** (shift / 12.0)
    if abs(ratio - 1.0) < 1e-6:
        return data
    rate = int(sample_rate or 0)
    if rate <= 0:
        return data

    original_dtype = data.dtype
    is_integer = np.issubdtype(original_dtype, np.integer)
    work = data.astype(np.float64)
    if is_integer:
        work /= 32768.0
    if work.ndim == 1:
        result = _shift_channel(work, rate, ratio, float(max_gain_db))
    else:
        # Channels are processed independently so a stereo render keeps its
        # inter-channel relationship and stays perfectly aligned.
        channels = [
            _shift_channel(
                np.ascontiguousarray(work[:, index]),
                rate,
                ratio,
                float(max_gain_db),
            )
            for index in range(work.shape[1])
        ]
        result = np.stack(channels, axis=1)

    result = np.clip(result, -1.0, 1.0)
    if is_integer:
        return np.clip(np.rint(result * 32768.0), -32768.0, 32767.0).astype(original_dtype)
    return result.astype(original_dtype, copy=False)


def _shift_channel(samples, sample_rate: int, ratio: float, max_gain_db: float):
    import numpy as np

    length = int(samples.shape[0])
    # Shorter than one analysis frame: the shift is inaudible at this length,
    # and padding would dominate the result.
    if length < 64:
        return samples
    n_fft = 2048 if sample_rate >= 32000 else 1024
    if length < n_fft:
        n_fft = min(n_fft, 1 << max(6, int(math.floor(math.log2(max(64, length))))))
    hop = max(1, n_fft // 4)
    window = np.hanning(n_fft).astype(np.float64)
    pad = n_fft
    if length >= 2:
        padded = np.pad(samples, (pad, pad), mode="reflect")
    else:
        padded = np.pad(samples, (pad, pad), mode="edge")

    frames = np.lib.stride_tricks.sliding_window_view(padded, n_fft)[::hop]
    spectrum = np.fft.rfft(frames * window, axis=-1)
    magnitude = np.abs(spectrum)
    phase = np.angle(spectrum)
    log_magnitude = np.log(np.maximum(magnitude, 1e-10))

    envelope = _cepstral_envelope(log_magnitude, n_fft, sample_rate)
    source_bins = np.arange(envelope.shape[-1], dtype=np.float64) / ratio
    source_bins = np.clip(source_bins, 0.0, envelope.shape[-1] - 1.000001)
    lower = np.floor(source_bins).astype(np.int64)
    upper = np.minimum(lower + 1, envelope.shape[-1] - 1)
    fraction = source_bins - lower
    warped = envelope[..., lower] * (1.0 - fraction) + envelope[..., upper] * fraction

    gain = np.log(np.maximum(warped, 1e-10)) - np.log(np.maximum(envelope, 1e-10))
    limit = max(0.0, float(max_gain_db)) * math.log(10.0) / 20.0
    if limit > 0.0:
        np.clip(gain, -limit, limit, out=gain)
    rebuilt = np.exp(log_magnitude + gain) * np.exp(1j * phase)
    output_frames = np.fft.irfft(rebuilt, n=n_fft, axis=-1) * window

    output = np.zeros(padded.shape[0], dtype=np.float64)
    normalization = np.zeros(padded.shape[0], dtype=np.float64)
    window_squared = window * window
    for index in range(output_frames.shape[0]):
        start = index * hop
        output[start : start + n_fft] += output_frames[index]
        normalization[start : start + n_fft] += window_squared
    output /= np.maximum(normalization, 1e-8)
    shifted = output[pad : pad + length]
    # Moving the resonances must not change how loud the block is, otherwise a
    # slider move would make one chunk jump out of the mix.
    source_rms = float(np.sqrt(np.mean(samples * samples)))
    shifted_rms = float(np.sqrt(np.mean(shifted * shifted)))
    if source_rms > 1e-4 and shifted_rms > 1e-6:
        shifted *= source_rms / shifted_rms
    return shifted


def _cepstral_envelope(log_magnitude, n_fft: int, sample_rate: int):
    """Return the smooth spectral envelope of every frame.

    Low-quefrency cepstral coefficients describe the vocal-tract envelope while
    the high-quefrency part carries the harmonic excitation.  The cut-off keeps
    roughly a 200-400 Hz envelope resolution so formant peaks survive while the
    harmonic ripple is removed.
    """
    import numpy as np

    cepstrum = np.fft.irfft(log_magnitude, n=n_fft, axis=-1)
    cutoff = int(round(sample_rate / 220.0))
    cutoff = max(16, min(n_fft // 3, cutoff))
    lifter = np.zeros(n_fft, dtype=np.float64)
    # A short raised-cosine taper avoids ringing from an abrupt cut-off.
    taper = max(1, cutoff // 4)
    lifter[0 : cutoff + 1] = 1.0
    if taper:
        ramp = 0.5 + 0.5 * np.cos(np.linspace(0.0, math.pi, taper + 1))[1:]
        lifter[cutoff + 1 : cutoff + 1 + taper] = ramp
        lifter[n_fft - cutoff - taper : n_fft - cutoff] = ramp[::-1]
    lifter[n_fft - cutoff :] = 1.0
    return np.exp(np.fft.rfft(cepstrum * lifter, n=n_fft, axis=-1).real)
