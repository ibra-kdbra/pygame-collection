"""Signal processing building blocks for Arcadium's synthesised audio.

Everything here works on NumPy arrays of floats in the range -1..1 and is
vectorised: per-sample Python loops are avoided, so a sound effect renders in
about a millisecond and music can be rendered while a game is running.

Mono signals are 1-D arrays; stereo signals have shape ``(n, 2)``.
"""

from __future__ import annotations

import math

import numpy as np

TAU = 2.0 * math.pi
_BLOCK = 64  # block length for the recursive filters


# --------------------------------------------------------------------------- basics

def samples(seconds: float, sr: int) -> int:
    return max(1, int(round(seconds * sr)))


def tvec(n: int, sr: int) -> np.ndarray:
    return np.arange(n, dtype=np.float64) / sr


def glide(f0: float, f1: float, n: int, curve: float = 1.0) -> np.ndarray:
    """Exponential pitch glide from ``f0`` to ``f1`` over ``n`` samples (``curve`` > 1 front-loads it)."""
    k = np.linspace(0.0, 1.0, n) ** (1.0 / curve) if curve != 1.0 else np.linspace(0.0, 1.0, n)
    return f0 * (f1 / f0) ** k


def phase(freq, n: int, sr: int, start: float = 0.0) -> np.ndarray:
    """Running phase in cycles for a constant or per-sample frequency."""
    if np.isscalar(freq):
        return start + np.arange(n, dtype=np.float64) * (float(freq) / sr)
    return start + np.cumsum(np.asarray(freq, dtype=np.float64)) / sr


# --------------------------------------------------------------------------- oscillators

def sine(ph) -> np.ndarray:
    return np.sin(TAU * ph)


def _blep(frac: np.ndarray, dt: np.ndarray) -> np.ndarray:
    """Polynomial band-limited step correction (removes most aliasing from hard edges)."""
    out = np.zeros_like(frac)
    dt = np.broadcast_to(dt, frac.shape)
    lo = frac < dt
    t = frac[lo] / dt[lo]
    out[lo] = t + t - t * t - 1.0
    hi = frac > 1.0 - dt
    t = (frac[hi] - 1.0) / dt[hi]
    out[hi] = t * t + t + t + 1.0
    return out


def saw(freq, n: int, sr: int, start: float = 0.0) -> np.ndarray:
    ph = phase(freq, n, sr, start)
    frac = ph - np.floor(ph)
    dt = np.clip(np.asarray(freq, dtype=np.float64) / sr, 1e-6, 0.5)
    return 2.0 * frac - 1.0 - _blep(frac, dt)


def pulse(freq, n: int, sr: int, duty: float = 0.5, start: float = 0.0) -> np.ndarray:
    ph = phase(freq, n, sr, start)
    frac = ph - np.floor(ph)
    dt = np.clip(np.asarray(freq, dtype=np.float64) / sr, 1e-6, 0.5)
    v = np.where(frac < duty, 1.0, -1.0)
    v += _blep(frac, dt)
    shifted = frac - duty
    shifted -= np.floor(shifted)
    v -= _blep(shifted, dt)
    return v


def triangle(freq, n: int, sr: int, start: float = 0.0) -> np.ndarray:
    """Additive triangle: odd harmonics with alternating sign, stopped below Nyquist."""
    ph = phase(freq, n, sr, start)
    top = float(np.max(freq)) if not np.isscalar(freq) else float(freq)
    v = np.zeros(n)
    k = 1
    while k * top < sr * 0.45 and k <= 31:
        v += ((-1) ** ((k - 1) // 2)) / (k * k) * np.sin(TAU * k * ph)
        k += 2
    return v * (8.0 / (math.pi ** 2))


def additive(freq, n: int, sr: int, partials, start: float = 0.0) -> np.ndarray:
    """Sum of harmonics: ``partials`` is a list of (harmonic number, amplitude)."""
    ph = phase(freq, n, sr, start)
    top = float(np.max(freq)) if not np.isscalar(freq) else float(freq)
    v = np.zeros(n)
    for h, a in partials:
        if h * top < sr * 0.45:
            v += a * np.sin(TAU * h * ph)
    return v


def supersaw(freq, n: int, sr: int, voices: int = 5, detune: float = 0.12, rng=None) -> tuple:
    """Detuned saw stack, returned as a stereo pair (left, right)."""
    rng = rng or np.random.default_rng(1)
    left = np.zeros(n)
    right = np.zeros(n)
    for i in range(voices):
        d = (i - (voices - 1) / 2) / max(1, (voices - 1) / 2)
        cents = d * detune * 100
        f = np.asarray(freq, dtype=np.float64) * 2 ** (cents / 1200)
        v = saw(f, n, sr, start=rng.random())
        pan = 0.5 + 0.45 * d
        left += v * math.cos(pan * math.pi / 2)
        right += v * math.sin(pan * math.pi / 2)
    g = 1.0 / math.sqrt(voices)
    return left * g, right * g


def noise(n: int, rng, color: str = "white") -> np.ndarray:
    """White, pink or brown noise (pink and brown are shaped in the frequency domain)."""
    x = rng.standard_normal(n)
    if color == "white" or n < 8:
        return x * 0.35
    spec = np.fft.rfft(x)
    f = np.arange(len(spec), dtype=np.float64)
    f[0] = 1.0
    spec /= np.sqrt(f) if color == "pink" else f
    y = np.fft.irfft(spec, n)
    return y / (np.max(np.abs(y)) + 1e-9) * 0.9


# --------------------------------------------------------------------------- envelopes

def ramp(n: int) -> np.ndarray:
    return np.linspace(0.0, 1.0, n)


def perc(n: int, sr: int, attack: float = 0.002, decay: float = 0.3) -> np.ndarray:
    """Linear attack, then exponential decay reaching -60 dB after ``decay`` seconds."""
    t = tvec(n, sr)
    env = np.exp(-6.9078 * np.maximum(0.0, t - attack) / max(decay, 1e-4))
    na = min(n, max(1, int(attack * sr)))
    env[:na] *= np.linspace(0.0, 1.0, na) ** 0.7
    return env


def adsr(n: int, sr: int, attack: float, decay: float, sustain: float, release: float,
         hold: float | None = None) -> np.ndarray:
    """ADSR with exponential decay and release. ``hold`` is when release starts (default: n - release)."""
    t = tvec(n, sr)
    rel_start = (n / sr - release) if hold is None else hold
    rel_start = max(attack, rel_start)
    env = sustain + (1.0 - sustain) * np.exp(-6.9078 * np.maximum(0.0, t - attack) / max(decay, 1e-4))
    na = min(n, max(1, int(attack * sr)))
    env[:na] = np.linspace(0.0, 1.0, na) ** 0.8 * env[na - 1 if na < n else n - 1]
    level = env[min(n - 1, int(rel_start * sr))]
    rel = t >= rel_start
    env[rel] = level * np.exp(-6.9078 * (t[rel] - rel_start) / max(release, 1e-4))
    return env


def fade_edges(x: np.ndarray, sr: int, fade_in: float = 0.0015, fade_out: float = 0.006) -> np.ndarray:
    """Short fades so a buffer never starts or ends with a click."""
    n = len(x)
    a = min(n // 2, max(1, int(fade_in * sr)))
    b = min(n // 2, max(1, int(fade_out * sr)))
    shape = (slice(None),) if x.ndim == 1 else (slice(None), None)
    x[:a] *= np.linspace(0.0, 1.0, a)[shape]
    x[n - b:] *= np.linspace(1.0, 0.0, b)[shape]
    return x


# --------------------------------------------------------------------------- filters

def _coef_blocks(cutoff, n: int, sr: int) -> np.ndarray:
    """One pole coefficient per block for a constant or per-sample cutoff."""
    nb = (n + _BLOCK - 1) // _BLOCK
    if np.isscalar(cutoff):
        c = np.full(nb, float(cutoff))
    else:
        c = np.asarray(cutoff, dtype=np.float64)[::_BLOCK][:nb]
        if len(c) < nb:
            c = np.pad(c, (0, nb - len(c)), mode="edge")
    c = np.clip(c, 10.0, sr * 0.45)
    return np.clip(np.exp(-TAU * c / sr), 0.05, 0.99995)


def _one_pole(x: np.ndarray, poles: np.ndarray, gain: np.ndarray, zi: float = 0.0) -> np.ndarray:
    """y[n] = g*x[n] + p*y[n-1] with p, g constant within each block.

    Every block is solved at once with a scaled cumulative sum; a short scalar
    pass then carries the state from block to block. ``zi`` is y[-1].
    """
    n = len(x)
    nb = len(poles)
    pad = nb * _BLOCK - n
    xb = (np.pad(x, (0, pad)) if pad else x).reshape(nb, _BLOCK)
    pk = poles[:, None] ** np.arange(_BLOCK, dtype=np.float64)[None, :]
    y = np.cumsum(xb / pk, axis=1) * (pk * gain[:, None])
    ends = y[:, -1].tolist()
    step = (poles ** _BLOCK).tolist()
    carry = [0.0] * nb
    s = float(zi)
    for b in range(nb):
        carry[b] = s
        s = ends[b] + step[b] * s
    y += np.asarray(carry)[:, None] * (pk * poles[:, None])
    return y.reshape(-1)[:n]


def one_pole(x: np.ndarray, cutoff: float, sr: int, zi: float = 0.0) -> np.ndarray:
    """6 dB/octave low-pass with a fixed cutoff that starts from state ``zi`` (for streaming)."""
    poles = _coef_blocks(cutoff, len(x), sr)
    return _one_pole(x, poles, 1.0 - poles, zi)


def lowpass(x: np.ndarray, cutoff, sr: int, order: int = 2) -> np.ndarray:
    """Cascade of one-pole low-passes (6 dB/octave each). ``cutoff`` may vary per sample."""
    if x.ndim == 2:
        return np.stack([lowpass(x[:, c], cutoff, sr, order) for c in range(2)], axis=1)
    poles = _coef_blocks(cutoff, len(x), sr)
    gain = 1.0 - poles
    y = x
    for _ in range(order):
        y = _one_pole(y, poles, gain)
    return y


def highpass(x: np.ndarray, cutoff, sr: int, order: int = 1) -> np.ndarray:
    y = x
    for _ in range(order):
        y = y - lowpass(y, cutoff, sr, 1)
    return y


def bandpass(x: np.ndarray, center, sr: int, q: float = 2.0) -> np.ndarray:
    """Two-pole resonator peaking at ``center`` with zeros at DC and Nyquist; unity gain at the peak."""
    if x.ndim == 2:
        return np.stack([bandpass(x[:, c], center, sr, q) for c in range(2)], axis=1)
    n = len(x)
    nb = (n + _BLOCK - 1) // _BLOCK
    if np.isscalar(center):
        f = np.full(nb, float(center))
    else:
        f = np.asarray(center, dtype=np.float64)[::_BLOCK][:nb]
        if len(f) < nb:
            f = np.pad(f, (0, nb - len(f)), mode="edge")
    f = np.clip(f, 40.0, sr * 0.45)
    theta = TAU * f / sr
    r = np.exp(-math.pi * (f / max(q, 0.1)) / sr)
    pole = r * np.exp(1j * theta)
    # (1 - z^-2) puts zeros at DC and Nyquist
    xd = x.astype(np.float64).copy()
    xd[2:] -= x[:-2]
    # 1/((1 - p z^-1)(1 - conj(p) z^-1)) applied to a real input equals Im(p * a) / Im(p),
    # where a is the output of the single complex one-pole 1/(1 - p z^-1)
    a = _one_pole(xd.astype(np.complex128), pole, np.ones(nb, dtype=np.complex128))
    ez = np.exp(-1j * theta)
    peak = np.abs((1 - ez * ez) / ((1 - pole * ez) * (1 - np.conj(pole) * ez)))
    scale = np.repeat(1.0 / (pole.imag * np.maximum(peak, 1e-9)), _BLOCK)[:n]
    pk = np.repeat(pole, _BLOCK)[:n]
    return (pk * a).imag * scale


def tilt(x: np.ndarray, sr: int, pivot: float = 1200.0, amount: float = -0.3) -> np.ndarray:
    """Gentle spectral tilt: negative ``amount`` darkens, positive brightens."""
    low = lowpass(x, pivot, sr, 1)
    high = x - low
    return low * (1.0 - amount) + high * (1.0 + amount)


def fft_filter(x: np.ndarray, sr: int, low: float | None = None, high: float | None = None,
               order: int = 2, pad: int = 4096) -> np.ndarray:
    """Zero-phase Butterworth-shaped low/high-pass in the frequency domain (fast on long buffers).

    The result is ``pad`` samples longer than the input so the filter's ringing is kept.
    """
    if x.ndim == 2:
        return np.stack([fft_filter(x[:, c], sr, low, high, order, pad) for c in range(x.shape[1])], axis=1)
    n = len(x) + pad
    size = 1 << (n - 1).bit_length()
    spec = np.fft.rfft(x, size)
    f = np.fft.rfftfreq(size, 1.0 / sr)
    resp = np.ones_like(f)
    if low:
        resp /= np.sqrt(1.0 + (f / low) ** (2 * order))
    if high:
        resp *= 1.0 / np.sqrt(1.0 + (high / np.maximum(f, 1e-3)) ** (2 * order))
    return np.fft.irfft(spec * resp, size)[:n]


def soft_clip(x: np.ndarray, drive: float = 1.0) -> np.ndarray:
    if drive <= 0:
        return x
    return np.tanh(x * drive) / math.tanh(drive)


# --------------------------------------------------------------------------- synthesis models

def modal(freq: float, n: int, sr: int, ratios, amps, decays, rng=None, attack: float = 0.0012) -> np.ndarray:
    """Struck-object model: damped sine partials (wood, glass, metal, mallet bars)."""
    t = tvec(n, sr)
    rng = rng or np.random.default_rng(3)
    v = np.zeros(n)
    for r, a, d in zip(ratios, amps, decays, strict=False):
        f = freq * r
        if f >= sr * 0.42:
            continue
        # upper partials roll off near the top of the audible range
        a *= 1.0 / (1.0 + (f / 9000.0) ** 2)
        v += a * np.sin(TAU * f * t + rng.random() * 0.4) * np.exp(-6.9078 * t / max(d, 1e-4))
    na = min(n, max(2, int(attack * sr)))
    v[:na] *= np.sin(np.linspace(0, math.pi / 2, na)) ** 2
    return v


MARIMBA = ((1.0, 3.93, 9.24), (1.0, 0.32, 0.08), (1.0, 0.18, 0.06))
WOOD = ((1.0, 2.57, 4.21, 6.43), (1.0, 0.5, 0.25, 0.1), (0.09, 0.05, 0.03, 0.02))
GLASS = ((1.0, 2.32, 4.25, 6.63), (1.0, 0.45, 0.22, 0.12), (1.0, 0.5, 0.3, 0.2))
BELL = ((0.56, 0.92, 1.19, 1.71, 2.0, 2.74, 3.0), (0.5, 0.6, 1.0, 0.6, 0.45, 0.35, 0.25),
        (2.4, 1.6, 1.3, 0.9, 0.8, 0.6, 0.5))


def mallet(freq: float, n: int, sr: int, kind=MARIMBA, decay: float = 1.0, rng=None) -> np.ndarray:
    ratios, amps, decays = kind
    v = modal(freq, n, sr, ratios, amps, [d * decay for d in decays], rng)
    # the strike: a few milliseconds of soft, dark noise
    hit = min(n, int(0.005 * sr))
    if hit > 4:
        rng = rng or np.random.default_rng(5)
        burst = rng.standard_normal(hit) * np.sin(np.linspace(0, math.pi, hit)) * 0.09
        v[:hit] += lowpass(burst, min(freq * 3.5, 6000.0), sr, 2)
    return v


def fm(freq, n: int, sr: int, ratio: float, index, feedback: float = 0.0) -> np.ndarray:
    """Two-operator FM; ``index`` may be a per-sample envelope."""
    ph = phase(freq, n, sr)
    mod = np.sin(TAU * ph * ratio)
    if feedback:
        mod = np.sin(TAU * ph * ratio + feedback * mod)
    return np.sin(TAU * ph + np.asarray(index) * mod)


def pluck(freq: float, n: int, sr: int, brightness: float = 0.6, decay: float = 1.5, rng=None) -> np.ndarray:
    """Plucked string (Karplus-Strong), computed one period at a time."""
    rng = rng or np.random.default_rng(7)
    period = max(2, int(round(sr / freq)))
    y = np.zeros(n + period + 1)
    burst = rng.uniform(-1.0, 1.0, period)
    burst = lowpass(burst, 300 + brightness * 9000, sr, 2)
    burst -= burst.mean()
    y[:period] = burst / (np.max(np.abs(burst)) + 1e-9)
    loss = 10 ** (-3.0 * period / (sr * max(decay, 0.05)))  # -60 dB after `decay` seconds
    y[period] = loss * 0.5 * y[0]
    i = period + 1
    total = n + period + 1
    while i < total:
        j = min(total, i + period)
        y[i:j] = loss * 0.5 * (y[i - period:j - period] + y[i - period - 1:j - period - 1])
        i = j
    return y[:n]


# --------------------------------------------------------------------------- space

def make_ir(sr: int, length: float = 1.2, predelay: float = 0.012, damping: float = 0.5,
            seed: int = 11) -> np.ndarray:
    """Synthetic stereo room response: early reflections, then a diffuse tail that darkens as it decays."""
    rng = np.random.default_rng(seed)
    n = samples(length, sr)
    t = tvec(n, sr)
    ir = np.zeros((n, 2))
    for c in range(2):
        raw = rng.standard_normal(n)
        low = lowpass(raw, 1800, sr, 1)
        high = raw - low
        decay_hi = length * (1.0 - 0.7 * damping)
        tail = low * np.exp(-6.9 * t / length) + high * 0.6 * np.exp(-6.9 * t / max(decay_hi, 0.05))
        tail *= np.minimum(1.0, t / 0.03)  # diffuse build-up
        ir[:, c] = tail
        for _ in range(7):
            d = rng.uniform(0.004, 0.045)
            k = int(d * sr)
            if k < n:
                ir[k, c] += rng.uniform(0.3, 0.7) * (1 if rng.random() < 0.5 else -1) * 4.0
    pd = int(predelay * sr)
    ir = np.concatenate([np.zeros((pd, 2)), ir])[:n]
    ir /= np.sqrt(np.sum(ir ** 2, axis=0, keepdims=True)) + 1e-9
    return ir


def convolve(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    """FFT convolution of a mono or stereo signal with a stereo impulse response (returns stereo, full length)."""
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    n = len(x) + len(ir) - 1
    size = 1 << (n - 1).bit_length()
    out = np.empty((n, 2))
    for c in range(2):
        out[:, c] = np.fft.irfft(np.fft.rfft(x[:, c], size) * np.fft.rfft(ir[:, c], size), size)[:n]
    return out


def to_stereo(x: np.ndarray, pan: float = 0.0, width: float = 0.0, sr: int = 44100) -> np.ndarray:
    """Constant-power pan; ``width`` adds a tiny inter-channel delay for a sense of space."""
    a = (pan + 1.0) * math.pi / 4
    left, right = x * math.cos(a) * math.sqrt(2), x * math.sin(a) * math.sqrt(2)
    if width:
        d = max(1, int(width * 0.0006 * sr))
        right = np.concatenate([np.zeros(d), right[:-d]]) * 0.9 + right * 0.1
    return np.stack([left, right], axis=1)


# --------------------------------------------------------------------------- level

def loudness(x: np.ndarray, sr: int, window: float = 0.05) -> float:
    """Loudest short-term RMS (dBFS) - a simple stand-in for perceived peak loudness."""
    m = x if x.ndim == 1 else x.mean(axis=1)
    m = m - lowpass(m, 60, sr, 1)  # ignore sub rumble the ear barely hears
    w = max(1, int(window * sr))
    if len(m) <= w:
        rms = math.sqrt(float(np.mean(m * m)) + 1e-12)
    else:
        c = np.cumsum(np.concatenate([[0.0], m * m]))
        rms = math.sqrt(max(1e-12, float(np.max(c[w:] - c[:-w])) / w))
    return 20 * math.log10(rms + 1e-12)


def normalize(x: np.ndarray, sr: int, target_db: float = -20.0, ceiling: float = 0.89) -> np.ndarray:
    gain = 10 ** ((target_db - loudness(x, sr)) / 20)
    y = x * gain
    peak = float(np.max(np.abs(y))) + 1e-12
    if peak > ceiling:
        y = soft_clip(y / peak * 1.15, 1.1) * ceiling
    return y


def to_pcm16(x: np.ndarray, channels: int) -> bytes:
    """Float signal -> interleaved 16-bit PCM laid out for a mixer with ``channels`` outputs."""
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    if channels == 1:
        x = x.mean(axis=1, keepdims=True)
    elif channels > 2:
        x = np.concatenate([x] + [x[:, :1] * 0] * (channels - 2), axis=1)
    data = np.clip(x, -1.0, 1.0) * 32767.0
    return data.astype("<i2").tobytes()
