"""Seamless looping sounds made in the frequency domain, for engines, wind and other continuous sounds.

A loop is built as a spectrum whose every component falls on a whole number of
cycles in the buffer, so when the buffer repeats there is no seam to click. A
game keeps a few loops of one sound at different pitches and crossfades between
them by speed (``crossfade``), the way arcade racers have always done it.
"""

from __future__ import annotations

import math

import numpy as np


def spectrum(n: int) -> np.ndarray:
    """An empty spectrum for a loop of ``n`` samples."""
    return np.zeros(n // 2 + 1, np.complex128)


def finish(spec, n: int, peak: float, width: int, seed: int = 0) -> np.ndarray:
    """Turn a spectrum into a stereo loop at ``peak``: the right channel is the same sound ``width`` samples later."""
    x = np.fft.irfft(spec, n)
    x *= peak / max(1e-9, float(np.abs(x).max()))
    right = np.roll(x, width)
    return np.stack([x, right], axis=1).astype(np.float32)


def noise_band(spec, n: int, rate: int, lo: float, hi: float, level: float, rng, tilt: float = 1.0) -> None:
    """Add noise between ``lo`` and ``hi`` Hz to ``spec``, falling off with frequency by ``tilt``."""
    f = np.fft.rfftfreq(n, 1 / rate)
    band = (f > lo) & (f < hi)
    edge = np.clip(np.minimum((f - lo) / (lo * 0.5 + 1), (hi - f) / (hi * 0.3 + 1)), 0, 1)
    amp = level * edge * band / np.maximum(f / lo, 1.0) ** tilt
    phase = rng.uniform(0, math.tau, len(f))
    spec += amp * rng.rayleigh(1.0, len(f)) * np.exp(1j * phase)


def crossfade(k: float, count: int) -> list[tuple[int, float]]:
    """The two neighbouring layers (of ``count``) to play at ``k`` (0..1), with equal-power weights."""
    pos = max(0.0, min(1.0, k)) * (count - 1)
    a = min(int(pos), count - 2)
    t = pos - a
    return [(a, math.cos(t * math.pi / 2)), (a + 1, math.sin(t * math.pi / 2))]
