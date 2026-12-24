"""One-shot sounds put together from small parts: something struck, a click, a rush of air, a note.

A game writes a recipe ``(rate, rng, pitch) -> (signal, loudness, room)`` around a ``Shot`` and hands it to
``Audio.define``. (Sounds that go on and on are made with ``loopsynth``.)
"""

from __future__ import annotations

import math

import numpy as np

from . import dsp

TAU = math.tau


class Shot:
    """A one-shot in the making: things put one over another at their own times."""

    def __init__(self, sr: int, rng, seconds: float):
        self.sr, self.rng = sr, rng
        self.out = np.zeros(dsp.samples(seconds, sr))

    def put(self, x, at: float = 0.0, gain: float = 1.0) -> Shot:
        i = max(0, int(at * self.sr))
        j = min(len(self.out), i + len(x))
        if j > i:
            self.out[i:j] += x[: j - i] * gain
        return self

    def knock(self, hz: float, at: float = 0.0, gain: float = 1.0, kind=dsp.WOOD, ring: float = 1.0, sec: float = 0.25) -> Shot:
        """Something struck: wood, glass, brass."""
        return self.put(dsp.mallet(hz, dsp.samples(sec, self.sr), self.sr, kind, ring, self.rng), at, gain)

    def click(self, hz: float, at: float = 0.0, gain: float = 1.0, sec: float = 0.008, q: float = 1.5) -> Shot:
        n = dsp.samples(sec, self.sr)
        return self.put(dsp.bandpass(dsp.noise(n, self.rng) * np.exp(-np.arange(n) / (n / 5)), hz, self.sr, q) * 2.0, at, gain)

    def rush(self, hz0: float, hz1: float, sec: float, at: float = 0.0, gain: float = 1.0, q: float = 1.2, peak: float = 0.5) -> Shot:
        """Air or paper moving: noise that swells to its ``peak`` (0..1 of the way) and dies again."""
        n = dsp.samples(sec, self.sr)
        k = np.linspace(0.0, 1.0, n)
        env = np.where(k < peak, k / max(peak, 1e-3), (1.0 - k) / max(1.0 - peak, 1e-3)) ** 1.5
        return self.put(dsp.bandpass(dsp.noise(n, self.rng, "pink") * 2.5, dsp.glide(hz0, hz1, n), self.sr, q) * env, at, gain)

    def tone(self, hz, sec: float, at: float = 0.0, gain: float = 1.0, attack: float = 0.005, fall: float | None = None,
             partials=((1, 1.0),)) -> Shot:
        """A note at ``hz`` (a number, or an array as long as the note). It rings away over ``fall`` seconds, or is held
        and let go."""
        n = dsp.samples(sec, self.sr)
        v = dsp.additive(np.broadcast_to(hz, n) if np.ndim(hz) else np.full(n, float(hz)), n, self.sr, list(partials))
        env = dsp.perc(n, self.sr, attack, fall) if fall else dsp.adsr(n, self.sr, attack, sec * 0.3, 0.75, min(0.12, sec * 0.35))
        return self.put(v * env, at, gain)

    def bend(self, hz0: float, hz1: float, sec: float, curve: float = 1.0, waver: float = 0.0, rate: float = 6.0) -> np.ndarray:
        """A pitch sliding from one to the other, wavering by ``waver`` semitones."""
        n = dsp.samples(sec, self.sr)
        return dsp.glide(hz0, hz1, n, curve) * 2.0 ** (waver / 12.0 * np.sin(TAU * rate * dsp.tvec(n, self.sr)))

    def dark(self, hz: float, order: int = 1) -> Shot:
        self.out = dsp.lowpass(self.out, hz, self.sr, order)
        return self
