"""Procedural sound synthesis.

Every sound effect and music track in Arcadium is generated here at runtime,
so the project ships zero audio files. Sound effects are described by a small
parameter set (oscillator, pitch slide, envelope, filter...) in the spirit of
classic retro sound generators. Music is rendered from note patterns.

NumPy is used when available (fast, sample-accurate music). Without it the
pure-Python path still renders every sound effect, and music is skipped.
"""

from __future__ import annotations

import math
import random
from array import array
from dataclasses import dataclass, field, replace

try:  # optional accelerator
    import numpy as np
except Exception:  # pragma: no cover - exercised on the web build
    np = None


@dataclass(frozen=True)
class Sfx:
    wave: str = "square"        # sine | square | saw | triangle | noise | pluck | bell
    freq: float = 440.0
    freq_end: float | None = None  # exponential slide target
    duration: float = 0.2
    attack: float = 0.005
    decay: float = 0.08
    sustain: float = 0.6         # level after decay
    release: float = 0.06
    volume: float = 0.5
    duty: float = 0.5
    vibrato: float = 0.0         # depth in semitones
    vibrato_rate: float = 6.0
    arp: tuple = ()              # ((time, frequency multiplier), ...)
    lowpass: float = 1.0         # 0..1 one-pole coefficient (1 = off)
    noise_mix: float = 0.0       # blend white noise into tonal waves
    harmonics: tuple = ()        # additive partial amplitudes for sine
    seed: int = 1


def midi_to_freq(m: float) -> float:
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


# --------------------------------------------------------------------------- presets

PRESETS: dict[str, Sfx] = {
    # interface
    "hover": Sfx("sine", 1320, None, 0.045, 0.002, 0.03, 0.2, 0.01, 0.16),
    "click": Sfx("square", 660, 990, 0.07, 0.002, 0.04, 0.3, 0.02, 0.22, duty=0.25),
    "back": Sfx("square", 620, 360, 0.09, 0.002, 0.05, 0.3, 0.03, 0.2, duty=0.25),
    "toggle": Sfx("triangle", 880, 1180, 0.06, 0.002, 0.03, 0.4, 0.02, 0.3),
    "tick": Sfx("sine", 1800, None, 0.02, 0.001, 0.015, 0.0, 0.005, 0.18),
    "open": Sfx("triangle", 440, 880, 0.14, 0.004, 0.08, 0.4, 0.04, 0.3),
    "error": Sfx("square", 150, 110, 0.16, 0.002, 0.05, 0.6, 0.05, 0.22, duty=0.4),
    # gameplay
    "coin": Sfx("square", 988, None, 0.16, 0.002, 0.06, 0.5, 0.06, 0.25, duty=0.5, arp=((0.05, 1.335),)),
    "pickup": Sfx("triangle", 660, 1320, 0.12, 0.003, 0.05, 0.5, 0.04, 0.4),
    "score": Sfx("triangle", 880, None, 0.18, 0.002, 0.06, 0.4, 0.08, 0.38, arp=((0.06, 1.5),)),
    "jump": Sfx("square", 260, 620, 0.16, 0.003, 0.08, 0.5, 0.05, 0.2, duty=0.3),
    "flap": Sfx("triangle", 380, 720, 0.1, 0.002, 0.05, 0.4, 0.04, 0.35, noise_mix=0.15),
    "land": Sfx("noise", 220, 120, 0.08, 0.001, 0.05, 0.1, 0.02, 0.3, lowpass=0.18),
    "shoot": Sfx("square", 1250, 300, 0.13, 0.001, 0.08, 0.2, 0.03, 0.16, duty=0.2),
    "laser": Sfx("saw", 1600, 220, 0.18, 0.001, 0.1, 0.3, 0.05, 0.16),
    "hit": Sfx("square", 220, 70, 0.14, 0.001, 0.07, 0.3, 0.05, 0.3, noise_mix=0.5),
    "hurt": Sfx("saw", 320, 90, 0.25, 0.002, 0.1, 0.4, 0.08, 0.3, vibrato=1.5, vibrato_rate=22),
    "explode": Sfx("noise", 160, 40, 0.6, 0.002, 0.25, 0.3, 0.3, 0.5, lowpass=0.12),
    "boom": Sfx("noise", 90, 30, 0.9, 0.002, 0.35, 0.25, 0.45, 0.55, lowpass=0.06),
    "powerup": Sfx("square", 440, None, 0.36, 0.003, 0.1, 0.6, 0.08, 0.22, duty=0.25,
                   arp=((0.07, 1.26), (0.14, 1.5), (0.21, 2.0))),
    "lose": Sfx("saw", 440, 110, 0.7, 0.005, 0.3, 0.5, 0.25, 0.25, vibrato=0.6, vibrato_rate=7, lowpass=0.35),
    "win": Sfx("square", 523, None, 0.62, 0.003, 0.1, 0.6, 0.18, 0.22, duty=0.25,
               arp=((0.1, 1.26), (0.2, 1.5), (0.32, 2.0))),
    "whoosh": Sfx("noise", 900, 3000, 0.22, 0.06, 0.1, 0.4, 0.08, 0.18, lowpass=0.25),
    "pop": Sfx("sine", 520, 1250, 0.07, 0.001, 0.05, 0.2, 0.02, 0.45),
    "blip": Sfx("square", 1046, None, 0.05, 0.001, 0.03, 0.3, 0.01, 0.16, duty=0.5),
    "swap": Sfx("triangle", 600, 900, 0.08, 0.002, 0.05, 0.4, 0.02, 0.35),
    "match": Sfx("triangle", 784, 1568, 0.2, 0.002, 0.08, 0.4, 0.08, 0.35, arp=((0.08, 1.25),)),
    "clear": Sfx("square", 523, 1046, 0.32, 0.003, 0.12, 0.5, 0.12, 0.2, duty=0.125),
    "drop": Sfx("triangle", 180, 90, 0.09, 0.001, 0.05, 0.2, 0.03, 0.45),
    "rotate": Sfx("square", 880, 980, 0.04, 0.001, 0.02, 0.3, 0.01, 0.12, duty=0.25),
    "step": Sfx("noise", 1800, None, 0.035, 0.001, 0.02, 0.1, 0.01, 0.12, lowpass=0.4),
    "bounce": Sfx("sine", 300, 520, 0.1, 0.001, 0.06, 0.3, 0.03, 0.45),
    "zap": Sfx("saw", 2400, 600, 0.09, 0.001, 0.05, 0.2, 0.02, 0.14, vibrato=3, vibrato_rate=40),
    "charge": Sfx("triangle", 200, 900, 0.4, 0.05, 0.2, 0.6, 0.1, 0.25, vibrato=0.5, vibrato_rate=12),
    "heartbeat": Sfx("sine", 70, 50, 0.12, 0.003, 0.08, 0.2, 0.03, 0.6),
    "slice": Sfx("noise", 3000, 6000, 0.12, 0.002, 0.06, 0.2, 0.04, 0.22, lowpass=0.6),
    "splash": Sfx("noise", 600, 200, 0.35, 0.005, 0.15, 0.3, 0.15, 0.3, lowpass=0.2),
    "engine": Sfx("saw", 90, 110, 0.3, 0.02, 0.1, 0.8, 0.05, 0.15, lowpass=0.2),
    "horn": Sfx("square", 392, None, 0.35, 0.01, 0.1, 0.8, 0.08, 0.2, duty=0.4, harmonics=()),
    "bell": Sfx("bell", 1046, None, 0.6, 0.002, 0.5, 0.0, 0.1, 0.35),
}


# --------------------------------------------------------------------------- rendering


def _osc_value(wave: str, phase: float, duty: float, rnd: random.Random, held: list) -> float:
    p = phase - math.floor(phase)
    if wave == "sine":
        return math.sin(p * math.tau)
    if wave == "square":
        return 1.0 if p < duty else -1.0
    if wave == "saw":
        return 2.0 * p - 1.0
    if wave == "triangle":
        return 4.0 * p - 1.0 if p < 0.5 else 3.0 - 4.0 * p
    return 0.0


def render_py(s: Sfx, rate: int) -> list[float]:
    """Pure-Python renderer used when NumPy is unavailable."""
    n = max(1, int(s.duration * rate))
    rnd = random.Random(s.seed)
    out = [0.0] * n
    f0 = s.freq
    f1 = s.freq_end if s.freq_end else s.freq
    ratio = f1 / f0
    phase = 0.0
    noise_val = 0.0
    noise_phase = 0.0
    lp = 0.0
    release_start = max(0.0, s.duration - s.release)
    arp = sorted(s.arp)
    tau = math.tau
    held: list = []
    for i in range(n):
        t = i / rate
        k = t / s.duration
        f = f0 * ratio**k
        for at, mult in arp:
            if t >= at:
                f = f0 * mult * ratio**k
        if s.vibrato:
            f *= 2.0 ** (s.vibrato * math.sin(tau * s.vibrato_rate * t) / 12.0)
        phase += f / rate
        if s.wave == "noise":
            noise_phase += f / rate * 8
            if noise_phase >= 1.0:
                noise_phase -= math.floor(noise_phase)
                noise_val = rnd.uniform(-1.0, 1.0)
            v = noise_val
        elif s.wave in ("pluck", "bell"):
            v = math.sin(tau * phase)
            v += 0.5 * math.sin(tau * phase * (2.0 if s.wave == "pluck" else 2.76))
            v += 0.25 * math.sin(tau * phase * (3.0 if s.wave == "pluck" else 5.4))
            v *= 0.6
        elif s.harmonics:
            v = 0.0
            for h, amp in enumerate(s.harmonics, start=1):
                v += amp * math.sin(tau * phase * h)
        else:
            v = _osc_value(s.wave, phase, s.duty, rnd, held)
        if s.noise_mix:
            v = v * (1 - s.noise_mix) + rnd.uniform(-1, 1) * s.noise_mix
        if s.lowpass < 1.0:
            lp += s.lowpass * (v - lp)
            v = lp * (1.0 + (1.0 - s.lowpass) * 1.5)
        # envelope
        if t < s.attack:
            env = t / s.attack
        elif t < s.attack + s.decay:
            env = 1.0 - (1.0 - s.sustain) * ((t - s.attack) / s.decay)
        else:
            env = s.sustain
        if s.wave in ("pluck", "bell"):
            env = math.exp(-t * (6.0 if s.wave == "pluck" else 4.0)) * min(1.0, t / max(s.attack, 1e-4))
        if t > release_start:
            env *= max(0.0, 1.0 - (t - release_start) / max(s.release, 1e-4))
        out[i] = v * env * s.volume
    return out


def render_np(s: Sfx, rate: int):
    n = max(1, int(s.duration * rate))
    t = np.arange(n, dtype=np.float64) / rate
    f0 = s.freq
    f1 = s.freq_end if s.freq_end else s.freq
    k = t / s.duration
    f = f0 * (f1 / f0) ** k
    for at, mult in sorted(s.arp):
        f = np.where(t >= at, f0 * mult * (f1 / f0) ** k, f)
    if s.vibrato:
        f = f * 2.0 ** (s.vibrato * np.sin(np.pi * 2 * s.vibrato_rate * t) / 12.0)
    phase = np.cumsum(f / rate)
    frac = phase - np.floor(phase)
    rng = np.random.default_rng(s.seed)
    w = s.wave
    if w == "sine":
        v = np.sin(2 * np.pi * phase)
        if s.harmonics:
            v = sum(a * np.sin(2 * np.pi * phase * h) for h, a in enumerate(s.harmonics, start=1))
    elif w == "square":
        v = np.where(frac < s.duty, 1.0, -1.0)
    elif w == "saw":
        v = 2.0 * frac - 1.0
    elif w == "triangle":
        v = np.where(frac < 0.5, 4.0 * frac - 1.0, 3.0 - 4.0 * frac)
    elif w == "noise":
        idx = np.floor(phase * 8).astype(np.int64)
        table = rng.uniform(-1, 1, int(idx[-1]) + 2)
        v = table[idx]
    elif w in ("pluck", "bell"):
        r2, r3 = (2.0, 3.0) if w == "pluck" else (2.76, 5.4)
        v = 0.6 * (np.sin(2 * np.pi * phase) + 0.5 * np.sin(2 * np.pi * phase * r2) + 0.25 * np.sin(2 * np.pi * phase * r3))
    else:
        v = np.zeros(n)
    if s.noise_mix:
        v = v * (1 - s.noise_mix) + rng.uniform(-1, 1, n) * s.noise_mix
    if s.lowpass < 1.0:
        v = _one_pole_np(v, s.lowpass) * (1.0 + (1.0 - s.lowpass) * 1.5)
    env = np.full(n, s.sustain)
    a = t < s.attack
    env[a] = t[a] / max(s.attack, 1e-6)
    d = (t >= s.attack) & (t < s.attack + s.decay)
    env[d] = 1.0 - (1.0 - s.sustain) * ((t[d] - s.attack) / max(s.decay, 1e-6))
    if w in ("pluck", "bell"):
        env = np.exp(-t * (6.0 if w == "pluck" else 4.0)) * np.minimum(1.0, t / max(s.attack, 1e-4))
    rs = max(0.0, s.duration - s.release)
    r = t > rs
    env[r] *= np.maximum(0.0, 1.0 - (t[r] - rs) / max(s.release, 1e-4))
    return v * env * s.volume


def _one_pole_np(x, a: float):
    """One-pole low-pass approximated with an exponential FIR kernel."""
    length = int(min(4000, max(8, 6.0 / max(a, 1e-3))))
    kernel = a * (1 - a) ** np.arange(length)
    return np.convolve(x, kernel)[: len(x)]


def to_int16(samples, channels: int):
    """Float samples (-1..1) -> raw 16-bit buffer matching the mixer layout."""
    if np is not None and not isinstance(samples, list):
        data = np.clip(samples, -1.0, 1.0)
        data = (data * 32000).astype(np.int16)
        if channels > 1:
            data = np.repeat(data, channels)
        return data.tobytes()
    buf = array("h")
    for v in samples:
        iv = int((v if -1.0 <= v <= 1.0 else (1.0 if v > 0 else -1.0)) * 32000)
        for _ in range(channels):
            buf.append(iv)
    return buf.tobytes()


def render(s: Sfx, rate: int):
    return render_np(s, rate) if np is not None else render_py(s, rate)


def pitched(s: Sfx, factor: float) -> Sfx:
    return replace(
        s,
        freq=s.freq * factor,
        freq_end=(s.freq_end * factor) if s.freq_end else None,
    )


# --------------------------------------------------------------------------- music

SCALES = {
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "major": (0, 2, 4, 5, 7, 9, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "penta": (0, 2, 4, 7, 9),
    "minpenta": (0, 3, 5, 7, 10),
}


@dataclass
class Track:
    name: str
    bpm: float
    root: int                       # midi note of the key root (bass octave)
    scale: str
    progression: tuple              # scale degrees, one chord per bar
    arp_wave: str = "square"
    lead_wave: str = "triangle"
    bass_wave: str = "saw"
    drums: str = "four"             # four | half | none | break
    arp_pattern: tuple = (0, 1, 2, 1)
    lead_density: float = 0.4
    pad: bool = True
    swing: float = 0.0
    volumes: dict = field(default_factory=lambda: {"bass": 0.32, "arp": 0.12, "lead": 0.16, "pad": 0.07, "drums": 0.38})
    seed: int = 7


TRACKS: dict[str, Track] = {
    "menu": Track("menu", 96, 45, "minor", (0, 5, 2, 6, 0, 5, 3, 4), arp_wave="pluck", lead_wave="sine",
                  bass_wave="triangle", drums="half", arp_pattern=(0, 2, 1, 2, 0, 2, 1, 3), lead_density=0.25, seed=11),
    "arcade": Track("arcade", 128, 43, "minor", (0, 5, 6, 4, 0, 5, 6, 4), arp_wave="square", lead_wave="square",
                    bass_wave="saw", drums="four", arp_pattern=(0, 1, 2, 3), lead_density=0.45, seed=3),
    "calm": Track("calm", 84, 48, "major", (0, 4, 5, 3, 0, 4, 3, 4), arp_wave="pluck", lead_wave="sine",
                  bass_wave="triangle", drums="none", arp_pattern=(0, 1, 2, 1, 2, 3, 2, 1), lead_density=0.2,
                  pad=True, seed=21),
    "action": Track("action", 140, 40, "dorian", (0, 0, 5, 6, 0, 0, 3, 4), arp_wave="saw", lead_wave="square",
                    bass_wave="square", drums="break", arp_pattern=(0, 2, 1, 3, 0, 3, 1, 2), lead_density=0.5, seed=5),
    "retro": Track("retro", 118, 50, "major", (0, 3, 4, 0, 5, 3, 4, 4), arp_wave="square", lead_wave="square",
                   bass_wave="triangle", drums="four", arp_pattern=(0, 1, 2, 1), lead_density=0.5, pad=False, seed=8),
    "space": Track("space", 108, 38, "minor", (0, 6, 5, 6, 0, 3, 5, 4), arp_wave="sine", lead_wave="triangle",
                   bass_wave="saw", drums="half", arp_pattern=(0, 2, 3, 2, 1, 2, 3, 2), lead_density=0.3, seed=17),
}


def _voice_np(wave: str, freq: float, n: int, rate: int, duty: float = 0.5):
    t = np.arange(n) / rate
    ph = freq * t
    frac = ph - np.floor(ph)
    if wave == "sine":
        return np.sin(2 * np.pi * ph)
    if wave == "square":
        return np.where(frac < duty, 0.8, -0.8)
    if wave == "saw":
        # two detuned saws for warmth
        ph2 = freq * 1.006 * t
        return (2 * frac - 1) * 0.5 + (2 * (ph2 - np.floor(ph2)) - 1) * 0.5
    if wave == "triangle":
        return np.where(frac < 0.5, 4 * frac - 1, 3 - 4 * frac)
    if wave == "pluck":
        return (np.sin(2 * np.pi * ph) + 0.4 * np.sin(4 * np.pi * ph) + 0.15 * np.sin(6 * np.pi * ph)) * np.exp(-t * 7)
    return np.zeros(n)


def render_track(track: Track, rate: int, bars: int | None = None):
    """Render a seamless loop for ``track``. Requires NumPy."""
    if np is None:
        return None
    rng = random.Random(track.seed)
    beat = 60.0 / track.bpm
    step = beat / 4  # 16th note
    bars = bars or len(track.progression)
    total = int(bars * 16 * step * rate)
    mix = np.zeros(total + rate)  # tail room, folded back for a seamless loop
    scale = SCALES[track.scale]
    vol = track.volumes

    def degree_to_midi(deg: int, octave: int = 0) -> int:
        o, d = divmod(deg, len(scale))
        return track.root + scale[d] + 12 * (o + octave)

    def add(buf, start_s: float):
        i = int(start_s * rate)
        j = min(len(mix), i + len(buf))
        if i < len(mix):
            mix[i:j] += buf[: j - i]

    def env(n: int, a: float, r: float):
        e = np.ones(n)
        na = min(n, max(1, int(a * rate)))
        e[:na] = np.linspace(0, 1, na)
        nr = min(n, max(1, int(r * rate)))
        e[-nr:] *= np.linspace(1, 0, nr)
        return e

    melody_deg = 7
    for bar in range(bars):
        chord_root = track.progression[bar % len(track.progression)]
        chord = [chord_root, chord_root + 2, chord_root + 4, chord_root + 7]
        bar_t = bar * 16 * step
        # bass: root on beats with an octave bounce
        for s16 in range(0, 16, 2):
            if track.drums == "none" and s16 % 4:
                continue
            octave = 0 if s16 % 4 == 0 else 1
            f = midi_to_freq(degree_to_midi(chord_root, octave - 1) + 12)
            n = int(step * 2 * rate * 0.9)
            add(_voice_np(track.bass_wave, f, n, rate, 0.5) * env(n, 0.005, 0.05) * vol["bass"], bar_t + s16 * step)
        # pad: sustained chord
        if track.pad:
            n = int(16 * step * rate)
            pad = np.zeros(n)
            for d in chord[:3]:
                f = midi_to_freq(degree_to_midi(d, 1) + 12)
                pad += _voice_np("saw" if track.bass_wave != "saw" else "triangle", f, n, rate)
            add(pad * env(n, 0.4, 0.4) * vol["pad"] / 3, bar_t)
        # arpeggio: 16ths
        for s16 in range(16):
            idx = track.arp_pattern[s16 % len(track.arp_pattern)]
            m = degree_to_midi(chord[idx % len(chord)], 2) + 12 * (idx // len(chord))
            n = int(step * rate * 0.95)
            sw = track.swing * step if s16 % 2 else 0.0
            add(_voice_np(track.arp_wave, midi_to_freq(m), n, rate, 0.25) * env(n, 0.003, 0.04) * vol["arp"],
                bar_t + s16 * step + sw)
        # lead: seeded random walk on the scale, quantised to 8ths
        s16 = 0
        while s16 < 16:
            length = rng.choice((2, 2, 4, 4, 6, 8))
            if rng.random() < track.lead_density:
                melody_deg += rng.choice((-2, -1, -1, 1, 1, 2, 0))
                melody_deg = max(4, min(12, melody_deg))
                if s16 == 0:  # land on chord tones on the downbeat
                    melody_deg = chord_root + 7 + rng.choice((0, 2, 4))
                m = degree_to_midi(melody_deg, 2)
                n = int(min(length, 16 - s16) * step * rate)
                tone = _voice_np(track.lead_wave, midi_to_freq(m), n, rate, 0.5)
                vib = 1 + 0.003 * np.sin(2 * np.pi * 5.5 * np.arange(n) / rate)
                add(tone * vib * env(n, 0.01, 0.12) * vol["lead"], bar_t + s16 * step)
            s16 += length
        # drums
        if track.drums != "none":
            kick_n = int(0.18 * rate)
            kt = np.arange(kick_n) / rate
            kick = np.sin(2 * np.pi * np.cumsum(50 + 110 * np.exp(-kt * 30)) / rate) * np.exp(-kt * 16)
            hat_n = int(0.04 * rate)
            nrng = np.random.default_rng(bar)
            hat = nrng.uniform(-1, 1, hat_n)
            hat = (hat - np.concatenate(([0], hat[:-1]))) * np.exp(-np.arange(hat_n) / rate * 90) * 0.5
            sn_n = int(0.16 * rate)
            st = np.arange(sn_n) / rate
            snare = (nrng.uniform(-1, 1, sn_n) * 0.7 + np.sin(2 * np.pi * 190 * st) * 0.5) * np.exp(-st * 22)
            pattern = {
                "four": ([0, 4, 8, 12], [4, 12], range(2, 16, 4)),
                "half": ([0, 10], [8], range(0, 16, 2)),
                "break": ([0, 6, 10], [4, 12], range(0, 16, 2)),
            }[track.drums]
            for s in pattern[0]:
                add(kick * vol["drums"], bar_t + s * step)
            for s in pattern[1]:
                add(snare * vol["drums"] * 0.6, bar_t + s * step)
            for s in pattern[2]:
                add(hat * vol["drums"] * 0.5, bar_t + s * step)

    # fold the tail back to the start so the loop is seamless
    tail = mix[total:]
    mix = mix[:total]
    mix[: len(tail)] += tail
    # light feedback echo for space
    d = int(beat * 0.75 * rate)
    wet = np.zeros_like(mix)
    for tap, g in ((1, 0.28), (2, 0.12)):
        wet += np.roll(mix, d * tap) * g
    mix = mix + wet
    mix = np.tanh(mix * 1.2) * 0.85
    return mix
