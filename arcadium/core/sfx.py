"""Sound effects.

Two kinds of sound live here:

* **Recipes** - the shared library (``RECIPES``). Each one is a small function
  that layers synthesis models from :mod:`arcadium.core.dsp`: struck wood and
  glass for the interface, plucked strings and mallets for rewards, shaped
  noise and pitched bodies for impacts.
* **Specs** - a compact parameter set (:class:`Sfx`) that games use to define
  their own sounds. The renderer turns any spec into a finished sound with
  band-limited oscillators, a warm filter, natural envelopes and room tone, so
  even a quick one-line definition sounds clean.

Every sound passes through the same finishing chain (stereo image, a little
room, loudness matching, click-free edges), which is what makes the whole
collection sound like one product.
"""

from __future__ import annotations

import math

import numpy as np

from . import dsp

from .soundspec import Sfx, pitched  # noqa: F401 - re-exported for convenience


def _old_lowpass_hz(a: float) -> float:
    """The original one-pole coefficient (at 22.05 kHz) expressed as a cutoff frequency."""
    a = min(0.999, max(1e-3, a))
    return -math.log(1.0 - a) * 22050 / (2 * math.pi)


def render_spec(s: Sfx, sr: int, rng) -> tuple[np.ndarray, float]:
    """Render a spec to a dry mono signal. Returns (signal, reverb send)."""
    n = dsp.samples(s.duration, sr)
    f0 = max(20.0, s.freq)
    f1 = max(20.0, s.freq_end) if s.freq_end else f0
    k = np.linspace(0.0, 1.0, n)
    f = f0 * (f1 / f0) ** k
    for at, mult in sorted(s.arp):
        f = np.where(np.arange(n) >= int(at * sr), f * mult, f)
    if s.vibrato:
        t = dsp.tvec(n, sr)
        depth = s.vibrato * np.minimum(1.0, t / 0.04)
        f = f * 2.0 ** (depth * np.sin(dsp.TAU * s.vibrato_rate * t) / 12.0)
    w = s.wave
    send = 0.10
    if w == "sine":
        if s.harmonics:
            v = dsp.additive(f, n, sr, list(enumerate(s.harmonics, start=1)))
        else:
            v = dsp.sine(dsp.phase(f, n, sr)) + 0.08 * dsp.sine(2 * dsp.phase(f, n, sr))
        bright = 9000.0
    elif w == "triangle":
        v = dsp.triangle(f, n, sr)
        bright = 8000.0
    elif w == "square":
        v = dsp.pulse(f, n, sr, duty=min(0.5, max(0.1, s.duty))) * 0.7
        bright = float(np.clip(f0 * 4.5, 1400, 5200))
    elif w == "saw":
        v = (dsp.saw(f * 1.003, n, sr) + dsp.saw(f * 0.997, n, sr, start=0.37)) * 0.45
        bright = float(np.clip(f0 * 4.0, 1200, 4800))
    elif w == "noise":
        v = dsp.noise(n, rng, "white") * 2.4
        bright = None
        send = 0.14
    elif w == "pluck":
        v = dsp.pluck(f0, n, sr, brightness=0.55, decay=max(0.2, s.duration), rng=rng)
        bright = 7000.0
        send = 0.14
    elif w == "bell":
        v = dsp.mallet(f0, n, sr, dsp.GLASS, decay=max(0.3, s.duration * 1.4), rng=rng)
        bright = 9000.0
        send = 0.18
    else:
        v = np.zeros(n)
        bright = 6000.0
    if s.noise_mix and w != "noise":
        hiss = dsp.lowpass(dsp.noise(n, rng, "white") * 2.0, float(np.clip(f0 * 3, 600, 6000)), sr, 1)
        v = v * (1.0 - s.noise_mix) + hiss * s.noise_mix
    # filtering: noise follows the pitch contour, tones get a gentle top-end roll-off
    cut = _old_lowpass_hz(s.lowpass) if s.lowpass < 1.0 else None
    if w == "noise":
        contour = np.clip(f * 3.2, 150.0, 6500.0)
        if cut is not None:
            contour = np.minimum(contour, max(120.0, cut * 1.4))
        v = dsp.lowpass(v, contour, sr, 2)
        v = dsp.highpass(v, 40.0, sr)
    else:
        top = bright if cut is None else min(bright, max(200.0, cut * 1.6))
        v = dsp.lowpass(v, top, sr, 2 if w in ("square", "saw") else 1)
    # envelope
    if w in ("pluck", "bell"):
        env = np.minimum(1.0, dsp.tvec(n, sr) / max(s.attack, 0.0015))
    else:
        env = dsp.adsr(n, sr, max(s.attack, 0.0015), max(s.decay, 0.01), s.sustain, max(s.release, 0.02))
    return v * env, send


# --------------------------------------------------------------------------- recipe helpers

def _n(sec: float, sr: int) -> int:
    return dsp.samples(sec, sr)


def _place(out: np.ndarray, x: np.ndarray, at: float, sr: int, gain: float = 1.0) -> None:
    i = int(at * sr)
    if i >= len(out):
        return
    j = min(len(out), i + len(x))
    out[i:j] += x[: j - i] * gain


def _tone(f, n, sr, env, harm=0.0):
    ph = dsp.phase(f, n, sr)
    v = np.sin(dsp.TAU * ph)
    if harm:
        v += harm * np.sin(2 * dsp.TAU * ph)
    return v * env


def _click(sr, rng, center=3000.0, length=0.008, q=1.5):
    n = _n(length, sr)
    burst = dsp.noise(n, rng) * np.exp(-np.arange(n) / (n / 5))
    return dsp.bandpass(burst, center, sr, q) * 2.0


def _swoosh(sr, rng, sec, f0, f1, q=1.4, color="pink"):
    n = _n(sec, sr)
    x = dsp.noise(n, rng, color) * 2.5
    env = np.sin(np.linspace(0, math.pi, n)) ** 1.6
    return dsp.bandpass(x, dsp.glide(f0, f1, n), sr, q) * env


def _notes(freqs, gap, sr, rng, kind=dsp.GLASS, decay=0.5, tail=0.35, gains=None):
    total = gap * (len(freqs) - 1) + tail
    out = np.zeros(_n(total, sr))
    for i, fq in enumerate(freqs):
        g = gains[i] if gains else 1.0
        _place(out, dsp.mallet(fq, _n(tail, sr), sr, kind, decay, rng), i * gap, sr, g)
    return out


# --------------------------------------------------------------------------- recipes
# Each recipe: (sr, rng, pitch) -> (mono or stereo signal, loudness target dBFS, reverb send)

def r_hover(sr, rng, p):
    v = dsp.mallet(1568 * p, _n(0.07, sr), sr, dsp.GLASS, 0.05, rng)
    return dsp.lowpass(v, 5000, sr, 2), -34, 0.06


def r_tick(sr, rng, p):
    v = dsp.mallet(1400 * p, _n(0.045, sr), sr, dsp.WOOD, 0.35, rng)
    c = _click(sr, rng, 2400 * p, 0.006)
    v[: len(c)] += c * 0.4
    return dsp.lowpass(v, 5500, sr, 2), -30, 0.04


def r_click(sr, rng, p):
    v = dsp.mallet(1046.5 * p, _n(0.32, sr), sr, dsp.MARIMBA, 0.28, rng)
    c = _click(sr, rng, 2600, 0.006)
    v[: len(c)] += c * 0.35
    return v, -24, 0.08


def r_back(sr, rng, p):
    return _notes([880 * p, 659.3 * p], 0.05, sr, rng, dsp.MARIMBA, 0.25, 0.28, [0.8, 1.0]), -25, 0.08


def r_toggle(sr, rng, p):
    return _notes([784 * p, 1046.5 * p], 0.045, sr, rng, dsp.MARIMBA, 0.22, 0.26, [0.8, 1.0]), -25, 0.08


def r_open(sr, rng, p):
    out = np.zeros(_n(0.5, sr))
    _place(out, _swoosh(sr, rng, 0.2, 500, 2400) * 0.5, 0.0, sr)
    _place(out, dsp.mallet(1568 * p, _n(0.42, sr), sr, dsp.GLASS, 0.35, rng), 0.09, sr, 0.8)
    return out, -24, 0.14


def r_error(sr, rng, p):
    out = np.zeros(_n(0.3, sr))
    knock = dsp.lowpass(dsp.mallet(233 * p, _n(0.16, sr), sr, dsp.WOOD, 1.4, rng), 1400, sr, 1)
    _place(out, knock, 0.0, sr)
    _place(out, knock, 0.095, sr, 0.7)
    return out, -24, 0.06


def r_coin(sr, rng, p):
    v = _notes([987.8 * p, 1318.5 * p], 0.065, sr, rng, dsp.GLASS, 0.45, 0.45, [0.75, 1.0])
    sparkle = dsp.mallet(2637 * p, len(v), sr, dsp.GLASS, 0.18, rng) * 0.12
    return v + sparkle, -23, 0.14


def r_pickup(sr, rng, p):
    out = np.zeros(_n(0.42, sr))
    _place(out, dsp.pluck(1046.5 * p, _n(0.4, sr), sr, 0.55, 0.45, rng), 0.0, sr, 0.8)
    _place(out, dsp.pluck(1568 * p, _n(0.36, sr), sr, 0.6, 0.4, rng), 0.05, sr, 1.0)
    return out, -23, 0.14


def r_score(sr, rng, p):
    n = _n(0.5, sr)
    v = dsp.mallet(1046.5 * p, n, sr, dsp.GLASS, 0.5, rng) + dsp.mallet(1568 * p, n, sr, dsp.GLASS, 0.45, rng) * 0.7
    return v, -23, 0.15


def r_jump(sr, rng, p):
    n = _n(0.16, sr)
    env = dsp.perc(n, sr, 0.004, 0.16)
    v = _tone(dsp.glide(300 * p, 640 * p, n, 1.8), n, sr, env, 0.15)
    breath = dsp.lowpass(dsp.noise(n, rng), 2200, sr, 1) * dsp.perc(n, sr, 0.002, 0.05)
    return v + breath * 0.4, -23, 0.06


def r_flap(sr, rng, p):
    v = _swoosh(sr, rng, 0.12, 650 * p, 1500 * p, 1.1)
    n = len(v)
    v += _tone(dsp.glide(210 * p, 260 * p, n), n, sr, dsp.perc(n, sr, 0.003, 0.08)) * 0.25
    return v, -25, 0.06


def r_land(sr, rng, p):
    n = _n(0.16, sr)
    v = _tone(dsp.glide(150 * p, 55 * p, n, 2.0), n, sr, dsp.perc(n, sr, 0.002, 0.14))
    dust = dsp.lowpass(dsp.noise(n, rng), 900, sr, 2) * dsp.perc(n, sr, 0.001, 0.06) * 2.0
    return v + dust, -22, 0.05


def r_shoot(sr, rng, p):
    n = _n(0.13, sr)
    env = dsp.perc(n, sr, 0.0015, 0.12)
    f = dsp.glide(1250 * p, 380 * p, n, 1.6)
    v = dsp.triangle(f, n, sr) * 0.6 + dsp.sine(dsp.phase(f, n, sr)) * 0.5
    v = v * env
    c = _click(sr, rng, 4200, 0.01)
    v[: len(c)] += c * 0.3
    return dsp.lowpass(v, 6500, sr, 1), -24, 0.08


def r_laser(sr, rng, p):
    n = _n(0.2, sr)
    f = dsp.glide(1500 * p, 280 * p, n, 1.4)
    v = dsp.fm(f, n, sr, 0.5, 2.6 * dsp.perc(n, sr, 0.001, 0.12) + 0.3) * dsp.perc(n, sr, 0.002, 0.2)
    return dsp.lowpass(v, 5200, sr, 2), -24, 0.1


def r_hit(sr, rng, p):
    n = _n(0.2, sr)
    body = _tone(dsp.glide(180 * p, 58 * p, n, 2.2), n, sr, dsp.perc(n, sr, 0.001, 0.17))
    crack = dsp.lowpass(dsp.noise(n, rng), 2600, sr, 2) * dsp.perc(n, sr, 0.0008, 0.045) * 3.0
    snap = dsp.bandpass(dsp.noise(n, rng), 1300, sr, 2.0) * dsp.perc(n, sr, 0.0005, 0.03) * 2.0
    return body + crack + snap, -20, 0.08


def r_hurt(sr, rng, p):
    n = _n(0.34, sr)
    v, _, _ = r_hit(sr, rng, p * 0.85)
    out = np.zeros(n)
    out[: len(v)] += v * 0.8
    t = dsp.tvec(n, sr)
    f = dsp.glide(430 * p, 205 * p, n) * (1 + 0.012 * np.sin(dsp.TAU * 9 * t))
    out += dsp.lowpass(dsp.triangle(f, n, sr), 2000, sr, 1) * dsp.perc(n, sr, 0.01, 0.32) * 0.45
    return out, -21, 0.1


def _explosion(sr, rng, p, sec, sub0, sub1, cut0, cut1, crackle):
    n = _n(sec, sr)
    sub = _tone(dsp.glide(sub0 * p, sub1 * p, n, 1.5), n, sr, dsp.perc(n, sr, 0.003, sec * 0.7))
    body = dsp.noise(n, rng, "pink") * 3.0
    body = dsp.lowpass(body, dsp.glide(cut0, cut1, n, 1.6), sr, 2) * dsp.perc(n, sr, 0.004, sec)
    left = sub * 0.9 + body
    right = sub * 0.9 + np.roll(body, int(0.0007 * sr))
    out = np.stack([left, right], axis=1)
    for _ in range(crackle):
        at = rng.uniform(0.02, sec * 0.55)
        c = _click(sr, rng, rng.uniform(1200, 2600), 0.012, 2.5) * rng.uniform(0.15, 0.35)
        pan = rng.uniform(-0.8, 0.8)
        st = dsp.to_stereo(c, pan)
        i = int(at * sr)
        j = min(n, i + len(st))
        out[i:j] += st[: j - i]
    return out


def r_explode(sr, rng, p):
    return _explosion(sr, rng, p, 0.9, 85, 34, 3800, 260, 9), -18, 0.2


def r_boom(sr, rng, p):
    return _explosion(sr, rng, p, 1.4, 62, 28, 2600, 150, 14), -16, 0.26


def r_powerup(sr, rng, p):
    freqs = [523.3, 659.3, 784.0, 1046.5, 1318.5]
    out = np.zeros(_n(0.75, sr))
    for i, fq in enumerate(freqs):
        note = dsp.pluck(fq * p, _n(0.5, sr), sr, 0.55, 0.5, rng) * 0.6
        note += dsp.mallet(fq * p * 2, _n(0.5, sr), sr, dsp.GLASS, 0.3, rng) * 0.25
        _place(out, note, i * 0.055, sr, 0.7 + 0.08 * i)
    swell = _swoosh(sr, rng, 0.4, 400, 3000, 1.0) * 0.25
    _place(out, swell, 0.0, sr)
    return out, -21, 0.18


def r_lose(sr, rng, p):
    out = np.zeros(_n(1.1, sr))
    for i, (fq, length) in enumerate(((329.6, 0.3), (261.6, 0.3), (220.0, 0.7))):
        n = _n(length, sr)
        t = dsp.tvec(n, sr)
        f = fq * p * (1 + (0.006 * np.sin(dsp.TAU * 5 * t) * np.minimum(1, t / 0.2) if i == 2 else 0))
        v = dsp.triangle(f, n, sr) * 0.7 + dsp.sine(dsp.phase(f, n, sr)) * 0.4
        v = dsp.lowpass(v, 1600, sr, 2) * dsp.adsr(n, sr, 0.015, 0.2, 0.55, 0.18 if i < 2 else 0.45)
        _place(out, v, i * 0.24, sr)
    return out, -22, 0.2


def r_win(sr, rng, p):
    out = np.zeros(_n(1.3, sr))
    chord = [523.3, 659.3, 784.0]
    for i, fq in enumerate(chord + [1046.5]):
        held = 0.9 if i == 3 else 0.45
        n = _n(held, sr)
        f = fq * p
        brass = (dsp.saw(f * 1.002, n, sr) + dsp.saw(f * 0.998, n, sr, start=0.4)) * 0.4
        cut = 900 + 2600 * dsp.perc(n, sr, 0.03, 0.4)
        brass = dsp.lowpass(brass, cut, sr, 2) * dsp.adsr(n, sr, 0.02, 0.25, 0.6, 0.25)
        _place(out, brass, i * 0.09, sr, 0.8)
    bell = dsp.mallet(2093 * p, _n(0.9, sr), sr, dsp.GLASS, 0.7, rng)
    _place(out, bell, 0.27, sr, 0.35)
    return out, -20, 0.22


def r_whoosh(sr, rng, p):
    v = _swoosh(sr, rng, 0.3, 350 * p, 1900 * p, 1.3)
    n = len(v)
    pan = np.linspace(-0.6, 0.6, n)
    a = (pan + 1) * math.pi / 4
    return np.stack([v * np.cos(a), v * np.sin(a)], axis=1) * math.sqrt(2), -25, 0.1


def r_pop(sr, rng, p):
    n = _n(0.09, sr)
    f = dsp.glide(360 * p, 1150 * p, _n(0.028, sr), 1.5)
    f = np.concatenate([f, np.full(n - len(f), f[-1])])
    v = _tone(f, n, sr, dsp.perc(n, sr, 0.0015, 0.07))
    c = _click(sr, rng, 2200, 0.004)
    v[: len(c)] += c * 0.25
    return v, -23, 0.06


def r_blip(sr, rng, p):
    n = _n(0.07, sr)
    v = dsp.fm(1318.5 * p, n, sr, 2.0, 0.6 * dsp.perc(n, sr, 0.001, 0.03)) * dsp.perc(n, sr, 0.002, 0.06)
    return v, -28, 0.05


def r_swap(sr, rng, p):
    v = _swoosh(sr, rng, 0.08, 1400 * p, 2600 * p, 1.6) * 0.6
    tick = dsp.mallet(1200 * p, _n(0.06, sr), sr, dsp.WOOD, 0.3, rng)
    out = np.zeros(max(len(v), len(tick) + _n(0.03, sr)))
    _place(out, v, 0, sr)
    _place(out, tick, 0.03, sr, 0.6)
    return out, -25, 0.06


def r_match(sr, rng, p):
    return _notes([1318.5 * p, 1760 * p], 0.055, sr, rng, dsp.GLASS, 0.6, 0.55, [0.8, 1.0]), -23, 0.16


def r_clear(sr, rng, p):
    freqs = [1046.5, 1174.7, 1318.5, 1568.0, 1760.0, 2093.0]
    v = _notes([f * p for f in freqs], 0.038, sr, rng, dsp.GLASS, 0.5, 0.5, [0.6, 0.65, 0.7, 0.75, 0.8, 0.9])
    swell = _swoosh(sr, rng, 0.35, 600, 3500, 1.0) * 0.3
    _place(v, swell, 0, sr)
    return v, -21, 0.18


def r_drop(sr, rng, p):
    n = _n(0.16, sr)
    v = dsp.lowpass(dsp.mallet(150 * p, n, sr, dsp.WOOD, 1.2, rng), 1600, sr, 1)
    v += _tone(dsp.glide(120 * p, 70 * p, n), n, sr, dsp.perc(n, sr, 0.001, 0.1)) * 0.5
    return v, -22, 0.05


def r_rotate(sr, rng, p):
    v = dsp.mallet(1800 * p, _n(0.04, sr), sr, dsp.WOOD, 0.25, rng)
    return dsp.lowpass(v, 6000, sr, 2), -30, 0.04


def r_step(sr, rng, p):
    n = _n(0.06, sr)
    v = dsp.lowpass(dsp.noise(n, rng), 1300 * p, sr, 2) * dsp.perc(n, sr, 0.001, 0.035) * 2.5
    v += _tone(95 * p, n, sr, dsp.perc(n, sr, 0.001, 0.04)) * 0.4
    return v, -29, 0.03


def r_bounce(sr, rng, p):
    n = _n(0.16, sr)
    rise = _n(0.03, sr)
    f = np.concatenate([dsp.glide(240 * p, 470 * p, rise), np.full(n - rise, 470 * p)])
    return _tone(f, n, sr, dsp.perc(n, sr, 0.002, 0.14), 0.12), -24, 0.06


def r_zap(sr, rng, p):
    n = _n(0.14, sr)
    t = dsp.tvec(n, sr)
    buzz = dsp.bandpass(dsp.noise(n, rng), 2400 * p, sr, 1.5) * (0.6 + 0.4 * np.sign(np.sin(dsp.TAU * 70 * t)))
    tone = dsp.sine(dsp.phase(dsp.glide(1900 * p, 520 * p, n), n, sr)) * 0.5
    v = (buzz * 1.6 + tone) * dsp.perc(n, sr, 0.001, 0.12)
    return dsp.lowpass(v, 7000, sr, 1), -25, 0.08


def r_charge(sr, rng, p):
    n = _n(0.48, sr)
    f = dsp.glide(170 * p, 700 * p, n)
    v = (dsp.saw(f * 1.004, n, sr) + dsp.saw(f * 0.996, n, sr, start=0.3)) * 0.4
    v = dsp.lowpass(v, dsp.glide(350, 3400, n), sr, 2)
    env = np.linspace(0.15, 1.0, n) ** 1.5
    env[-_n(0.04, sr):] *= np.linspace(1, 0, _n(0.04, sr))
    return v * env, -24, 0.12


def r_heartbeat(sr, rng, p):
    out = np.zeros(_n(0.42, sr))
    for at, f, g in ((0.0, 64, 1.0), (0.17, 56, 0.7)):
        n = _n(0.15, sr)
        beat = _tone(dsp.glide(f * 1.4 * p, f * p, n, 2.0), n, sr, dsp.perc(n, sr, 0.004, 0.13), 0.3)
        _place(out, beat, at, sr, g)
    return dsp.lowpass(out, 380, sr, 1), -21, 0.04


def r_slice(sr, rng, p):
    n = _n(0.14, sr)
    v = dsp.bandpass(dsp.noise(n, rng), dsp.glide(2600 * p, 6000 * p, n), sr, 2.0) * dsp.perc(n, sr, 0.004, 0.1) * 2
    ring = dsp.mallet(3100 * p, n, sr, dsp.GLASS, 0.12, rng) * 0.25
    return dsp.lowpass(v + ring, 9000, sr, 1), -25, 0.1


def r_splash(sr, rng, p):
    n = _n(0.5, sr)
    v = dsp.bandpass(dsp.noise(n, rng, "pink") * 3, 900 * p, sr, 0.9) * dsp.perc(n, sr, 0.006, 0.38)
    for _ in range(7):
        bn = _n(0.03, sr)
        blip = _tone(dsp.glide(rng.uniform(450, 700) * p, rng.uniform(1000, 1500) * p, bn), bn, sr,
                     dsp.perc(bn, sr, 0.001, 0.025))
        _place(v, blip, rng.uniform(0.03, 0.3), sr, rng.uniform(0.15, 0.3))
    return v, -22, 0.14


def r_engine(sr, rng, p):
    n = _n(0.36, sr)
    t = dsp.tvec(n, sr)
    f = dsp.glide(82 * p, 136 * p, n)
    v = dsp.saw(f, n, sr) * 0.6 + dsp.pulse(f * 0.5, n, sr, 0.3) * 0.4
    v *= 0.75 + 0.25 * np.sin(dsp.TAU * 28 * t)
    v = dsp.lowpass(v, 700, sr, 2) * dsp.adsr(n, sr, 0.02, 0.1, 0.8, 0.08)
    return v, -23, 0.05


def r_horn(sr, rng, p):
    n = _n(0.38, sr)
    droop = 1 - 0.03 * np.exp(-dsp.tvec(n, sr) / 0.03)
    v = dsp.pulse(370 * p * droop, n, sr, 0.42) + dsp.pulse(466 * p * droop, n, sr, 0.4)
    v = dsp.lowpass(v * 0.4, 1500, sr, 2) * dsp.adsr(n, sr, 0.01, 0.1, 0.85, 0.07)
    return v, -22, 0.08


def r_bell(sr, rng, p):
    return dsp.mallet(1046.5 * p, _n(1.4, sr), sr, dsp.BELL, 0.9, rng), -22, 0.2


RECIPES = {
    "hover": r_hover, "tick": r_tick, "click": r_click, "back": r_back, "toggle": r_toggle, "open": r_open,
    "error": r_error, "coin": r_coin, "pickup": r_pickup, "score": r_score, "jump": r_jump, "flap": r_flap,
    "land": r_land, "shoot": r_shoot, "laser": r_laser, "hit": r_hit, "hurt": r_hurt, "explode": r_explode,
    "boom": r_boom, "powerup": r_powerup, "lose": r_lose, "win": r_win, "whoosh": r_whoosh, "pop": r_pop,
    "blip": r_blip, "swap": r_swap, "match": r_match, "clear": r_clear, "drop": r_drop, "rotate": r_rotate,
    "step": r_step, "bounce": r_bounce, "zap": r_zap, "charge": r_charge, "heartbeat": r_heartbeat,
    "slice": r_slice, "splash": r_splash, "engine": r_engine, "horn": r_horn, "bell": r_bell,
}

# Long, musical cues get no random variation (they should sound the same each time).
NO_VARIANTS = {"win", "lose", "powerup", "clear", "boom", "explode", "bell"}
_VARIANT_PITCH = (1.0, 1.007, 0.993)

# --------------------------------------------------------------------------- finishing

_IR_CACHE: dict = {}


def room_ir(sr: int) -> np.ndarray:
    ir = _IR_CACHE.get(sr)
    if ir is None:
        ir = _IR_CACHE[sr] = dsp.make_ir(sr, 0.55, 0.008, 0.6, seed=29)
    return ir


def _spec_target(s: Sfx) -> float:
    """Loudness target for a game-defined spec: its volume shifts the level by half as many dB."""
    return -22.0 + 10.0 * math.log10(max(0.02, s.volume) / 0.3)


def render(source, sr: int, pitch: float = 1.0, variant: int = 0, name: str = "") -> np.ndarray:
    """Finished stereo float32 buffer for a recipe callable or an :class:`Sfx` spec."""
    rng = np.random.default_rng(1009 * variant + 17)
    vp = 1.0 if name in NO_VARIANTS else _VARIANT_PITCH[variant % len(_VARIANT_PITCH)]
    if isinstance(source, Sfx):
        spec = pitched(source, pitch * vp) if pitch * vp != 1.0 else source
        rng = np.random.default_rng(spec.seed * 31 + variant)
        dry, send = render_spec(spec, sr, rng)
        target = _spec_target(spec)
    else:
        dry, target, send = source(sr, rng, pitch * vp)
    dry = np.asarray(dry, dtype=np.float64)
    if dry.ndim == 1:
        dry = dsp.fade_edges(dry, sr)
        stereo = dsp.to_stereo(dry, 0.0, width=0.6, sr=sr)
    else:
        stereo = dsp.fade_edges(dry, sr)
    dry_level = dsp.loudness(stereo, sr)
    wet = dsp.convolve(stereo.mean(axis=1), room_ir(sr))
    out = np.zeros_like(wet)
    out[: len(stereo)] += stereo
    out += wet * send * 10 ** ((dry_level - dsp.loudness(wet, sr)) / 20) if send else 0.0
    # trim the inaudible end of the reverb tail
    level = np.max(np.abs(out), axis=1)
    above = np.nonzero(level > 10 ** (-62 / 20) * (np.max(level) + 1e-9))[0]
    end = min(len(out), (above[-1] + 1) if len(above) else len(stereo))
    out = out[: max(end, len(stereo))]
    out = dsp.fade_edges(out, sr, 0.0005, 0.02)
    return dsp.normalize(out, sr, target).astype(np.float32)
