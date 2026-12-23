"""Seamless looping sounds made in the frequency domain, for engines, wind and other continuous sounds.

A loop is built as a spectrum whose every component falls on a whole number of
cycles in the buffer, so when the buffer repeats there is no seam to click. A
game keeps a few loops of one sound at different pitches and crossfades between
them by speed (``crossfade``), the way arcade racers have always done it.

``Loop`` mixes one from tones, noise, swells and scattered specks: a place's
air, a fire, a voice.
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


class Loop:
    """A loop of ``seconds``: a clock, tones that fit it, noise that fits it, and swells that repeat with it."""

    def __init__(self, rate: int, seconds: float, seed: int):
        self.rate, self.seconds = rate, seconds
        self.n = int(rate * seconds)
        self.t = np.arange(self.n) / self.n                       # 0..1 across the loop
        self.rng = np.random.default_rng(seed)
        self.out = np.zeros((self.n, 2))

    def noise(self, lo: float, hi: float, tilt: float = 1.0) -> np.ndarray:
        spec = spectrum(self.n)
        noise_band(spec, self.n, self.rate, lo, hi, 1.0, self.rng, tilt=tilt)
        x = np.fft.irfft(spec, self.n)
        return x / max(1e-9, float(np.abs(x).max()))

    def tone(self, hz: float, vibrato: float = 0.0, beats: int = 0) -> np.ndarray:
        """A sine of about ``hz``, wavering by ``vibrato`` radians ``beats`` times a loop."""
        phase = math.tau * round(hz * self.seconds) * self.t + self.rng.uniform(0, math.tau)
        if vibrato:
            phase = phase + vibrato * np.sin(math.tau * beats * self.t + self.rng.uniform(0, math.tau))
        return np.sin(phase)

    def swell(self, times: int, depth: float = 0.5, power: float = 1.0) -> np.ndarray:
        """1 falling to 1 - ``depth`` and back, ``times`` a loop."""
        k = 0.5 + 0.5 * np.cos(math.tau * times * self.t + self.rng.uniform(0, math.tau))
        return 1.0 - depth * (1.0 - k ** power)

    def specks(self, count: int, shortest: float, longest: float, power: float = 1.0) -> np.ndarray:
        """``count`` little bursts scattered over the loop, each dying away in ``shortest`` to ``longest`` seconds; the
        higher ``power``, the fewer of them are loud. Multiply noise or a tone by it: a fire's crackle, drops, insects."""
        out = np.zeros(self.n)
        for _ in range(count):
            length = float(self.rng.uniform(shortest, longest))
            m = min(self.n, max(8, int(length * self.rate)))
            k = np.arange(m) / m
            at = int(self.rng.integers(self.n))
            out[(at + np.arange(m)) % self.n] += np.minimum(1.0, k * 24.0) * (1.0 - k) ** 4 * float(self.rng.random()) ** power
        return out / max(1e-9, float(out.max()))

    def add(self, x, level: float, wide: int = 41, pan: float = 0.0) -> None:
        """Mix ``x`` in; the right ear hears it ``wide`` samples later, which opens it out."""
        self.out[:, 0] += x * level * min(1.0, 1.0 - pan)
        self.out[:, 1] += np.roll(x, wide) * level * min(1.0, 1.0 + pan)

    def done(self, peak: float = 0.5) -> np.ndarray:
        return (self.out * (peak / max(1e-9, float(np.abs(self.out).max())))).astype(np.float32)
