"""Neon Highway's continuous sounds: the engine, wind, tyres and rain, made in code as seamless loops.

Each loop is built in the frequency domain, so every part of it repeats a whole
number of times in the buffer and the loop has no seam. The engine is a stack
of layers an octave-and-a-bit apart; the game crossfades the two nearest its
speed, the way arcade racers have always done it.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.loopsynth import crossfade
from ...core.loopsynth import finish as _finish
from ...core.loopsynth import noise_band as _noise_band
from ...core.loopsynth import spectrum as _spectrum

ENGINE_HZ = (38.0, 52.0, 70.0, 95.0, 128.0, 172.0)      # firing frequency of each layer, idle to top speed
LOOP_SECONDS = 0.8


def engine_layer(rate: int, hz: float, seed: int = 0) -> np.ndarray:
    """One engine layer: firing pulses at ``hz`` with an uneven beat below it, plus intake noise."""
    n = int(rate * LOOP_SECONDS)
    rng = np.random.default_rng(seed)
    spec = _spectrum(n)
    step = max(1, round(hz / 4 * LOOP_SECONDS))          # a quarter of the firing rate, in whole bins
    base = step * 4 / LOOP_SECONDS
    m = 1
    while m * step < len(spec) and m * step / LOOP_SECONDS < 7000:
        f = m * step / LOOP_SECONDS
        weight = 1.0 if m % 4 == 0 else (0.42 if m % 2 == 0 else 0.2)
        body = 1.0 / (1.0 + (f / (3.2 * base)) ** 2.2)           # the exhaust's resonance rolls the top off
        low = f / (f + 0.35 * base)
        spec[m * step] = weight * body * low * np.exp(1j * rng.uniform(0, math.tau))
        m += 1
    _noise_band(spec, n, rate, 0.8 * base, 5 * base + 900, 0.006, rng, tilt=1.3)
    return _finish(spec, n, 0.62, 9, seed)


def wind(rate: int, seed: int = 5) -> np.ndarray:
    """Air rushing past: broad noise, strongest in the low mids."""
    n = int(rate * 1.6)
    rng = np.random.default_rng(seed)
    spec = _spectrum(n)
    _noise_band(spec, n, rate, 180, 5000, 1.0, rng, tilt=0.8)
    return _finish(spec, n, 0.5, 37, seed)


def tyres(rate: int, seed: int = 9) -> np.ndarray:
    """Tyres at their limit: a narrow, wavering squeal."""
    n = int(rate * LOOP_SECONDS)
    rng = np.random.default_rng(seed)
    spec = _spectrum(n)
    for centre, level in ((1350, 1.0), (2050, 0.55), (2900, 0.25)):
        _noise_band(spec, n, rate, centre * 0.93, centre * 1.07, level, rng, tilt=0.0)
    return _finish(spec, n, 0.5, 21, seed)


def rain(rate: int, seed: int = 13) -> np.ndarray:
    """Rain on a road: soft hiss with scattered drops."""
    n = int(rate * 2.0)
    rng = np.random.default_rng(seed)
    spec = _spectrum(n)
    _noise_band(spec, n, rate, 400, 12000, 1.0, rng, tilt=0.6)
    x = np.fft.irfft(spec, n)
    drops = np.zeros(n)
    for at in rng.integers(0, n, 260):                          # each drop a tiny decaying click
        k = np.arange(min(220, n - at))
        drops[at:at + len(k)] += rng.uniform(0.3, 1.0) * np.exp(-k / 30.0) * np.sin(k * rng.uniform(0.6, 1.4))
    x = x / max(1e-9, np.abs(x).max()) * 0.6 + drops * 0.35
    x *= 0.45 / max(1e-9, float(np.abs(x).max()))
    return np.stack([x, np.roll(x, 53)], axis=1).astype(np.float32)


def engine_mix(sp: float) -> list[tuple[int, float]]:
    """The two engine layers to play at speed ``sp`` (0..1) and their weights (equal-power crossfade)."""
    return crossfade(max(0.0, min(1.0, sp)) ** 0.8, len(ENGINE_HZ))
