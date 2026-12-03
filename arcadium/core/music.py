"""Music: composed songs played by a small built-in synthesizer.

Each song is written out as chord charts, drum and bass patterns and
melodies (see ``SONGS`` at the bottom). The renderer works one bar at a time,
so music starts within a moment and plays indefinitely without a short loop
repeating. :func:`stream` yields after every small unit of work, which lets
the caller spread rendering over frames and never stall the game.

Instruments are vectorised: an FM electric piano, wavetable pads, bass and
leads, plucked strings, mallets and bells, and a synthesised drum kit. The mix
has per-part panning and sends, a hall reverb (uniformly partitioned
convolution), a tempo-synced ping-pong delay and kick-driven ducking.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np

from . import dsp

# --------------------------------------------------------------------------- notes and chords

_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_NOTE = re.compile(r"^([A-G])([#b]?)(-?\d)$")
_CHORD = re.compile(r"^([A-G][#b]?)(maj9|maj7|m7b5|m9|m7|m6|69|7sus4|9sus4|sus4|sus2|add9|dim|m|6|7|9)?(?:/([A-G][#b]?))?$")
_QUALITY = {
    None: (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "m7": (0, 3, 7, 10),
    "m9": (0, 3, 7, 10, 14), "maj9": (0, 4, 7, 11, 14), "9": (0, 4, 7, 10, 14), "6": (0, 4, 7, 9),
    "m6": (0, 3, 7, 9), "69": (0, 4, 7, 9, 14), "sus4": (0, 5, 7), "sus2": (0, 2, 7), "7sus4": (0, 5, 7, 10),
    "9sus4": (0, 5, 7, 10, 14), "add9": (0, 4, 7, 14), "dim": (0, 3, 6), "m7b5": (0, 3, 6, 10),
}


def _pc(name: str) -> int:
    pc = _PC[name[0]]
    if len(name) > 1:
        pc += 1 if name[1] == "#" else -1
    return pc % 12


def note_to_midi(token: str) -> int:
    m = _NOTE.match(token)
    if not m:
        raise ValueError(f"bad note {token!r}")
    letter, acc, octave = m.groups()
    return 12 * (int(octave) + 1) + _pc(letter + acc)


def midi_freq(m: float) -> float:
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def parse_chord(symbol: str) -> tuple[int, tuple, int]:
    """'Am7' -> (root pitch class, intervals, bass pitch class)."""
    m = _CHORD.match(symbol)
    if not m:
        raise ValueError(f"bad chord {symbol!r}")
    root, quality, bass = m.groups()
    r = _pc(root)
    return r, _QUALITY[quality], _pc(bass) if bass else r


def voicing(symbol: str, center: int, prev: list | None = None, max_notes: int = 4) -> list:
    """Close voicing of ``symbol`` near ``center``, moving as little as possible from ``prev``."""
    root, ints, _ = parse_chord(symbol)
    ints = list(ints)
    while len(ints) > max_notes and 7 in ints:
        ints.remove(7)  # the fifth is the first note to drop
    ints = ints[:max_notes]
    pcs = [(root + i) % 12 for i in ints]
    best, best_cost = None, 1e9
    for rot in range(len(pcs)):
        order = pcs[rot:] + pcs[:rot]
        for base in range(center - 14, center + 2):
            if base % 12 != order[0]:
                continue
            notes = [base]
            for pc in order[1:]:
                m = notes[-1] + 1
                while m % 12 != pc:
                    m += 1
                notes.append(m)
            mean = sum(notes) / len(notes)
            if prev:
                cost = sum(abs(a - b) for a, b in zip(notes, sorted(prev), strict=False)) + abs(mean - center) * 0.3
            else:
                cost = abs(mean - center)
            if cost < best_cost:
                best, best_cost = notes, cost
    return best


# --------------------------------------------------------------------------- wavetables

TABLE = 2048
_TABLES: dict = {}


def table(shape: str, harmonics: int, rolloff: float = 0.0) -> np.ndarray:
    """One band-limited cycle built from ``harmonics`` partials (``rolloff`` darkens the upper ones)."""
    key = (shape, harmonics, round(rolloff, 3))
    tab = _TABLES.get(key)
    if tab is not None:
        return tab
    h = np.arange(1, max(1, harmonics) + 1, dtype=np.float64)
    if shape == "saw":
        amps = 1.0 / h
    elif shape == "square":
        amps = np.where(h % 2 == 1, 1.0 / h, 0.0)
    elif shape == "tri":
        amps = np.where(h % 2 == 1, ((-1) ** ((h - 1) // 2)) / (h * h), 0.0)
    elif shape == "pulse":
        amps = np.abs(np.sin(math.pi * h * 0.25)) / h
    elif shape == "organ":
        amps = np.where(np.isin(h, (1, 2, 3, 4, 6, 8)), 1.0 / np.sqrt(h), 0.0)
    else:
        amps = np.where(h == 1, 1.0, 0.0)
    amps = amps * np.exp(-rolloff * (h - 1))
    k = np.arange(TABLE) / TABLE
    tab = np.sin(dsp.TAU * np.outer(k, h)) @ amps
    tab /= np.max(np.abs(tab)) + 1e-9
    _TABLES[key] = tab
    return tab


def harmonics_below(freq: float, top: float, cap: int = 48) -> int:
    return max(1, min(cap, int(top / max(freq, 1.0))))


def wt(tab: np.ndarray, freq, n: int, sr: int, start: float = 0.0) -> np.ndarray:
    """Read a wavetable at ``freq`` (constant or per sample) with linear interpolation."""
    ph = dsp.phase(freq, n, sr, start)
    idx = (ph - np.floor(ph)) * TABLE
    i0 = idx.astype(np.int64)
    frac = idx - i0
    i0 %= TABLE
    nxt = tab[(i0 + 1) % TABLE]
    cur = tab[i0]
    return cur + frac * (nxt - cur)


# --------------------------------------------------------------------------- instruments
# Each returns a mono note that may ring past ``dur`` (its release). Pads are
# built by the renderer from cached loops (see _Renderer._pad).

def _release(env: np.ndarray, dur: float, sr: int, rel: float) -> np.ndarray:
    i = int(dur * sr)
    if i < len(env):
        t = np.arange(len(env) - i) / sr
        env[i:] *= np.exp(-6.9 * t / max(rel, 1e-3))
    return env


def _attack(env: np.ndarray, sr: int, a: float) -> np.ndarray:
    na = min(len(env), max(2, int(a * sr)))
    env[:na] *= np.sin(np.linspace(0, math.pi / 2, na)) ** 2
    return env


def i_keys(f, dur, vel, sr, rng, p):
    """FM electric piano: a soft bell-like attack that mellows as it rings."""
    n = dsp.samples(dur + 0.5, sr)
    t = dsp.tvec(n, sr)
    index = (1.7 * vel + 0.35) * np.exp(-t / 0.32) + 0.18
    body = np.sin(dsp.TAU * f * t + index * np.sin(dsp.TAU * f * t))
    if f * 13 < sr * 0.4:
        body += 0.16 * vel * np.sin(dsp.TAU * f * 13 * t) * np.exp(-t / 0.022)
    ring = 1.4 * (261.6 / f) ** 0.35
    env = np.exp(-t / ring)
    env = _attack(_release(env, dur, sr, 0.18), sr, 0.002)
    return body * env * vel


def i_bass(f, dur, vel, sr, rng, p):
    """Round bass: a sine sub under a saw whose brightness falls like a closing filter."""
    n = dsp.samples(dur + 0.06, sr)
    t = dsp.tvec(n, sr)
    bright = wt(table("saw", harmonics_below(f, p.get("top", 1600.0), 30), 0.05), f, n, sr)
    dark = wt(table("saw", 3, 0.2), f, n, sr)
    k = np.exp(-t / p.get("snap", 0.08)) * (0.5 + 0.5 * vel)
    tone = dark + (bright - dark) * k
    sub = np.sin(dsp.TAU * f * t)
    env = 0.75 + 0.25 * np.exp(-t / 0.25)
    env = _attack(_release(env, dur, sr, 0.05), sr, 0.003)
    return (0.62 * tone + 0.48 * sub) * env * vel


def i_lead(f, dur, vel, sr, rng, p):
    """Soft lead: two detuned voices with delayed vibrato."""
    n = dsp.samples(dur + p.get("release", 0.16) + 0.04, sr)
    t = dsp.tvec(n, sr)
    vib = 2 ** (p.get("vibrato", 14) / 1200 * np.sin(dsp.TAU * 5.2 * t) * np.clip((t - 0.18) / 0.25, 0, 1))
    tab = table(p.get("shape", "saw"), harmonics_below(f, p.get("top", 3200.0), 24), p.get("rolloff", 0.12))
    v = wt(tab, f * vib * 1.0025, n, sr) + wt(tab, f * vib * 0.9975, n, sr, 0.5)
    env = 0.72 + 0.28 * np.exp(-t / 0.25)
    env = _attack(_release(env, dur, sr, p.get("release", 0.16)), sr, 0.012)
    return v * env * vel * 0.5


def i_chip(f, dur, vel, sr, rng, p):
    """Band-limited pulse with a short pluck and a little late vibrato."""
    n = dsp.samples(dur + 0.05, sr)
    t = dsp.tvec(n, sr)
    vib = 2 ** (10 / 1200 * np.sin(dsp.TAU * 6 * t) * np.clip((t - 0.2) / 0.2, 0, 1))
    tab = table(p.get("shape", "pulse"), harmonics_below(f, p.get("top", 4500.0), 32), 0.05)
    env = 0.6 + 0.4 * np.exp(-t / 0.12)
    env = _attack(_release(env, dur, sr, 0.04), sr, 0.002)
    return wt(tab, f * vib, n, sr) * env * vel * 0.5


def i_tri(f, dur, vel, sr, rng, p):
    n = dsp.samples(dur + 0.04, sr)
    env = _attack(_release(np.ones(n), dur, sr, 0.03), sr, 0.002)
    return wt(table("tri", 9), f, n, sr) * env * vel


def i_pluck(f, dur, vel, sr, rng, p):
    ring = p.get("ring", 0.9)
    n = dsp.samples(min(dur * 2 + 0.25, ring + 0.1), sr)
    v = dsp.pluck(f, n, sr, p.get("bright", 0.45) * (0.6 + 0.4 * vel), ring, rng)
    env = _release(np.ones(n), max(dur * 1.5, 0.12), sr, 0.12)
    return v * env * vel * 0.8


def i_mallet(f, dur, vel, sr, rng, p):
    kind = {"marimba": dsp.MARIMBA, "glass": dsp.GLASS, "bell": dsp.BELL, "wood": dsp.WOOD}[p.get("kind", "marimba")]
    decay = p.get("decay", 0.8)
    n = dsp.samples(min(4.0, max(dur, 0.2) + decay * 1.2), sr)
    return dsp.mallet(f, n, sr, kind, decay, rng) * vel * 0.8


def i_riser(f, dur, vel, sr, rng, p):
    """Noise that rises in pitch and level over ``dur`` and stops dead (into a drop)."""
    n = dsp.samples(dur, sr)
    k = np.linspace(0.0, 1.0, n)
    v = dsp.bandpass(rng.standard_normal(n), 500.0 * 14.0 ** k, sr, 1.4)
    return v * (k ** 2.2) * vel * 0.9


INSTRUMENTS = {"keys": i_keys, "bass": i_bass, "lead": i_lead, "chip": i_chip, "tri": i_tri,
               "pluck": i_pluck, "mallet": i_mallet, "riser": i_riser}


# --------------------------------------------------------------------------- drums

def _drum_makers(style: str, sr: int) -> dict:
    """Recipes for one synthesised kit; each takes a random generator and returns a one-shot."""

    def kick(r):
        n = dsp.samples(0.5, sr)
        t = dsp.tvec(n, sr)
        top = {"punch": 165, "soft": 120, "deep": 110}.get(style, 140)
        f = 46 + top * np.exp(-t / (0.045 if style == "deep" else 0.03))
        body = np.sin(dsp.TAU * np.cumsum(f) / sr) * np.exp(-t / (0.3 if style == "deep" else 0.16))
        click = dsp.lowpass(r.standard_normal(n), 2500, sr, 2) * np.exp(-t / 0.003) * 0.5
        return _attack(dsp.soft_clip(body + click, 1.4), sr, 0.0008)

    def snare(r):
        n = dsp.samples(0.35, sr)
        t = dsp.tvec(n, sr)
        body = np.sin(dsp.TAU * 190 * t) * np.exp(-t / 0.05) + 0.5 * np.sin(dsp.TAU * 330 * t) * np.exp(-t / 0.03)
        hiss = dsp.bandpass(r.standard_normal(n), 2300, sr, 0.7) * np.exp(-t / (0.09 if style == "soft" else 0.13))
        return dsp.lowpass(0.55 * body + 1.4 * hiss, 5000 if style == "soft" else 8000, sr, 1)

    def clap(r):
        n = dsp.samples(0.35, sr)
        t = dsp.tvec(n, sr)
        env = np.zeros(n)
        for d in (0.0, 0.009, 0.019):
            k = t >= d
            env[k] += np.exp(-(t[k] - d) / 0.007)
        env += 0.5 * np.exp(-np.maximum(0, t - 0.02) / 0.09) * (t >= 0.02)
        return dsp.bandpass(r.standard_normal(n), 1500, sr, 0.9) * env * 1.6

    def rim(r):
        return dsp.mallet(1650, dsp.samples(0.12, sr), sr, dsp.WOOD, 0.6, r) * 0.8

    def hat(r, decay=0.035):
        n = dsp.samples(decay * 7 + 0.02, sr)
        t = dsp.tvec(n, sr)
        metal = sum(np.sign(np.sin(dsp.TAU * fr * t + r.random())) for fr in (3150, 4120, 5280, 6830, 8410))
        v = dsp.highpass(metal * 0.15 + r.standard_normal(n) * 0.5, 6500, sr, 2)
        v = dsp.lowpass(v, 8000 if style == "soft" else 12000, sr, 1)
        return v * np.exp(-t / decay) * 1.2

    def shaker(r):
        n = dsp.samples(0.14, sr)
        t = dsp.tvec(n, sr)
        env = np.minimum(1, t / 0.012) * np.exp(-t / 0.05)
        return dsp.bandpass(r.standard_normal(n), 5600, sr, 1.0) * env * 1.4

    def tom(r):
        n = dsp.samples(0.45, sr)
        t = dsp.tvec(n, sr)
        f = 92 + 60 * np.exp(-t / 0.06)
        return np.sin(dsp.TAU * np.cumsum(f) / sr) * np.exp(-t / 0.25)

    def crash(r):
        n = dsp.samples(2.2, sr)
        t = dsp.tvec(n, sr)
        v = dsp.bandpass(r.standard_normal(n), 6200, sr, 0.5) * np.exp(-t / 0.45)
        return dsp.lowpass(v, 9000, sr, 1) * np.minimum(1, t / 0.002) * 0.8

    def chip_kick(r):
        n = dsp.samples(0.16, sr)
        t = dsp.tvec(n, sr)
        f = 50 + 180 * np.exp(-t / 0.02)
        return dsp.lowpass(wt(table("square", 9, 0.1), f, n, sr) * np.exp(-t / 0.06), 2000, sr, 1)

    def chip_snare(r):
        n = dsp.samples(0.16, sr)
        t = dsp.tvec(n, sr)
        return (dsp.lowpass(r.standard_normal(n), 6000, sr, 1) * np.exp(-t / 0.06)
                + 0.4 * np.sin(dsp.TAU * 220 * t) * np.exp(-t / 0.03))

    chip = style == "chip"
    return {"kick": chip_kick if chip else kick, "snare": chip_snare if chip else snare, "clap": clap,
            "rim": rim, "hat": hat, "ohat": lambda r: hat(r, 0.16), "shaker": shaker, "tom": tom, "crash": crash}


def make_kit(style: str, sr: int, seed: int = 5, low: float | None = None, high: float | None = None):
    """Generator building a kit (three slight variations of every drum); returns the kit."""
    kit: dict[str, list] = {}
    for name, fn in _drum_makers(style, sr).items():
        hits = []
        for i in range(3):
            x = fn(np.random.default_rng(seed * 7 + i))
            if low:
                x = dsp.lowpass(x, low, sr, 1)
            if high:
                x = dsp.highpass(x, high, sr, 1)
            hits.append(x.astype(np.float32))
            yield None
        kit[name] = hits
    return kit


DRUM_LEVEL = {"kick": 0.85, "snare": 0.55, "clap": 0.45, "rim": 0.35, "hat": 0.22, "ohat": 0.18, "shaker": 0.2,
              "tom": 0.5, "crash": 0.16}
DRUM_PAN = {"hat": 0.25, "ohat": 0.25, "shaker": -0.3, "rim": -0.15, "tom": -0.2, "crash": 0.2}
_VEL = {"X": 1.0, "x": 0.8, "o": 0.55, "-": 0.32}


# --------------------------------------------------------------------------- song data

@dataclass
class Part:
    role: str                       # drums | bass | comp | pad | arp | melody
    inst: str = "keys"
    gain: float = 1.0
    pan: float = 0.0
    reverb: float = 0.15
    delay: float = 0.0
    duck: float = 0.0               # how far each kick pushes this part down (0..1)
    center: int = 60                # voicing centre (MIDI) for comp / pad / arp
    octave: int = 0                 # transposition in octaves (bass, melody, arp)
    low: float | None = None        # low-pass applied to every note (Hz)
    high: float | None = None       # high-pass applied to every note (Hz)
    params: dict = field(default_factory=dict)


@dataclass
class Section:
    bars: int
    chords: list                    # one entry per bar; "Em7 A7" splits the bar in half
    play: dict                      # part -> pattern
    fill: dict | None = None        # drum pattern for the final bar
    crash: bool = False


@dataclass
class Song:
    bpm: float
    parts: dict
    sections: dict
    intro: list
    loop: list                      # repeated forever; empty for a song that ends
    swing: float = 0.0
    kit: str = "soft"
    room: float = 1.8
    gain: float = 1.0               # master level, set so every song sits at about the same loudness


def _expand(chords: str) -> list:
    return [c.strip() for c in chords.split("|")]


def _bars(text: str) -> list:
    return [b.split() for b in text.split("|")]


# --------------------------------------------------------------------------- rendering

_SQRT2 = math.sqrt(2.0)
NOTE_CACHE_BYTES = 24_000_000
STEP_WORK = 300_000  # roughly how many sample operations one step of the generator may take


class _Renderer:
    """Renders a song bar by bar onto a sliding timeline.

    Three buffers run ahead of the output: the dry mix, the reverb send and the
    delay send. Notes are added as their bar comes up (they may ring into later
    bars); then the delay taps and reverb are brought up to the end of the bar,
    and every sample that can no longer change is handed out. Buffer row 0 is
    song sample ``base``; the buffers slide forward every couple of bars.
    """

    BLOCK = 8192  # reverb partition (samples)
    PAD_LOOP = 2.0  # seconds

    def __init__(self, song: Song, sr: int, seed: int):
        self.song = song
        self.sr = sr
        self.rng = np.random.default_rng(seed)
        self.step = 60.0 / song.bpm / 4
        self.bar = 16 * self.step
        self.cache: dict = {}
        self.cache_bytes = 0
        self.work = 0
        self.pad_loops: dict = {}
        self.prev_voicing: dict = {}
        self.kit: dict = {}
        self.delay_d = int(round(self.step * 3 * sr))  # dotted eighth
        self.echo = np.zeros((self.delay_d * 4, 2), np.float32)  # recent filtered delay send
        bar = int(self.bar * sr) + 1
        self.reach = bar + int(5.5 * sr) + 3 * self.BLOCK  # furthest a write can land past the output point
        self.cap = self.reach + 2 * bar
        self.base = 0
        self.top = 0  # rows in use
        self.dry = np.zeros((self.cap, 2), np.float32)
        self.rev = np.zeros_like(self.dry)
        self.dly = np.zeros_like(self.dry)
        self.dly_state = np.zeros((2, 2))
        self.out_pos = self.rev_done = self.dly_done = 0
        self.has_delay = any(p.delay for p in song.parts.values())
        self.duck_env = None
        self.duck_start = 0

    # ---------------------------------------------------------------- notes
    def _pad(self, part: Part, midi: float, dur: float, vel: float) -> np.ndarray:
        """Three detuned voices spread across the stereo field, from a seamless cached loop."""
        sr = self.sr
        p = part.params
        top = p.get("top", 2400.0)
        key = (round(midi, 2), top)
        loop = self.pad_loops.get(key)
        if loop is None:
            f = midi_freq(midi)
            n = int(self.PAD_LOOP * sr)
            tab = table("saw", harmonics_below(f, top, 28), 0.06)
            loop = np.zeros((n, 2), np.float32)
            centre = round(f * self.PAD_LOOP)
            for cents, pan in ((-8, -0.75), (0, 0.0), (8, 0.75)):
                cycles = round(f * 2 ** (cents / 1200) * self.PAD_LOOP)
                if cents and cycles == centre:
                    cycles += 1 if cents > 0 else -1  # whole cycles keep the loop seamless
                v = wt(tab, cycles / self.PAD_LOOP, n, sr, self.rng.random())
                a = (pan + 1) * math.pi / 4
                loop[:, 0] += v * math.cos(a)
                loop[:, 1] += v * math.sin(a)
            self.pad_loops[key] = loop
            self.work += n * 12
        rel = p.get("release", 1.1)
        n = dsp.samples(dur + rel, sr)
        self.work += n * 6
        idx = (int(self.rng.integers(len(loop))) + np.arange(n)) % len(loop)
        env = _attack(_release(np.ones(n), dur, sr, rel), sr, p.get("attack", 0.45))
        return loop[idx] * (env * (vel * 0.45)).astype(np.float32)[:, None]

    def _note(self, part: Part, midi: float, dur: float, vel: float) -> np.ndarray:
        if part.inst == "pad":
            return self._pad(part, midi, dur, vel)
        vel = round(vel, 1)
        key = (id(part), round(midi, 2), round(dur, 3), vel, int(self.rng.integers(2)))
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        rng = np.random.default_rng(int(midi * 31) + key[4] * 1000)
        x = INSTRUMENTS[part.inst](midi_freq(midi), dur, vel, self.sr, rng, part.params)
        if part.low:
            x = dsp.lowpass(x, part.low, self.sr, 2)
        if part.high:
            x = dsp.highpass(x, part.high, self.sr, 1)
        x = x.astype(np.float32)
        self.work += len(x) * 10
        if self.cache_bytes + x.nbytes <= NOTE_CACHE_BYTES:
            self.cache[key] = x
            self.cache_bytes += x.nbytes
        return x

    def _put(self, x: np.ndarray, start: int, part: Part, gain: float, pan: float) -> None:
        i = start - self.base
        if i < 0:
            x = x[-i:]
            i = 0
        j = min(self.cap, i + len(x))
        if j <= i:
            return
        x = x[: j - i]
        at = self.base + i
        self.top = max(self.top, j)
        if x.ndim == 1:
            a = (max(-1.0, min(1.0, pan)) + 1) * math.pi / 4
            st = np.empty((len(x), 2), np.float32)
            st[:, 0] = x * (math.cos(a) * _SQRT2 * gain)
            st[:, 1] = x * (math.sin(a) * _SQRT2 * gain)
        else:
            st = x * np.float32(gain)
        if part.duck and self.duck_env is not None:
            st *= (1.0 - np.float32(part.duck) * self._duck_slice(at, len(x)))[:, None]
        self.work += len(x) * (2 + bool(part.reverb) + bool(part.delay))
        self.dry[i:j] += st
        if part.reverb:
            self.rev[i:j] += st * np.float32(part.reverb)
        if part.delay:
            self.dly[i:j] += st * np.float32(part.delay)

    def _duck_slice(self, start: int, n: int) -> np.ndarray:
        """How far the kicks pull the level down (0 = not at all, 1 = fully) over ``n`` samples."""
        out = np.zeros(n, np.float32)
        lo = start - self.duck_start
        a, b = max(0, lo), min(len(self.duck_env), lo + n)
        if b > a:
            out[a - lo:b - lo] = self.duck_env[a:b]
        return out

    def _make_duck(self, kicks: list, start: int, length: int) -> None:
        if not kicks or not any(p.duck for p in self.song.parts.values()):
            self.duck_env = None
            return
        rel = 0.16
        span = int(rel * 4 * self.sr)
        shape = np.exp(-np.arange(span) / (rel * self.sr)).astype(np.float32)
        attack = min(span, int(0.004 * self.sr))  # a few ms into the dip so the kick itself is not clicked
        shape[:attack] *= np.linspace(0.0, 1.0, attack, dtype=np.float32)
        env = np.zeros(length + span, np.float32)
        for k in kicks:
            i = k - start
            if 0 <= i < length:
                env[i:i + span] = np.maximum(env[i:i + span], shape)
        self.duck_env = env
        self.duck_start = start

    def _play(self, ev) -> None:
        """Add one note or drum hit to the timeline."""
        start, name, payload, dur, vel, spread = ev
        part = self.song.parts[name]
        if part.role == "drums":
            hits = self.kit[payload]
            self._put(hits[int(self.rng.integers(len(hits)))], start, part,
                      part.gain * DRUM_LEVEL[payload] * vel, DRUM_PAN.get(payload, 0.0))
            return
        self._put(self._note(part, payload, dur, vel), start, part, part.gain, part.pan + spread)

    # ---------------------------------------------------------------- events
    def _when(self, bar: int, step: int) -> float:
        t = (bar * 16 + step) * self.step
        if self.song.swing and step % 4 == 2:
            t += self.song.swing * self.step * 2
        return t

    def _chord_at(self, section: Section, bar: int, step: int) -> str:
        chords = section.chords[bar % len(section.chords)].split()
        return chords[0] if len(chords) == 1 or step < 8 else chords[1]

    def _events(self, section: Section) -> list:
        """(time, part name, note or drum, duration, velocity, pan offset) for every note and hit,
        with chords split into their notes."""
        out = self._chord_events(section)
        out.sort(key=lambda e: e[0])
        flat = []
        for t, name, payload, dur, vel in out:
            if isinstance(payload, list):
                mid = (len(payload) - 1) / 2
                flat.extend((t, name, m, dur, vel, (k - mid) * 0.12) for k, m in enumerate(payload))
            else:
                flat.append((t, name, payload, dur, vel, 0.0))
        return flat

    def _chord_events(self, section: Section) -> list:
        out = []
        rng = self.rng
        for name, pattern in section.play.items():
            part = self.song.parts[name]
            if part.role == "drums":
                for bar in range(section.bars):
                    pat = section.fill if (section.fill and bar == section.bars - 1) else pattern
                    for drum, seq in pat.items():
                        for s, ch in enumerate(seq[:16]):
                            if ch in _VEL:
                                jitter = rng.normal(0, 0.002) if drum in ("hat", "shaker", "ohat") else 0.0
                                out.append((self._when(bar, s) + jitter, name, drum, 0.0,
                                            _VEL[ch] * (1 + rng.normal(0, 0.05))))
                if section.crash:
                    out.append((0.0, name, "crash", 0.0, 0.9))
                continue
            if part.role == "melody":
                for bar in range(section.bars):
                    toks = pattern[bar % len(pattern)]
                    for s, tok in enumerate(toks[:16]):
                        if tok in ("-", "."):
                            continue
                        hold = 1
                        while s + hold < len(toks) and toks[s + hold] == "-":
                            hold += 1
                        midi = note_to_midi(tok) + 12 * part.octave
                        out.append((self._when(bar, s) + rng.normal(0, 0.003), name, midi,
                                    hold * self.step * 0.96, 0.85 + rng.normal(0, 0.05)))
                continue
            seqs = pattern if isinstance(pattern, list) else [pattern]
            for bar in range(section.bars):
                seq = seqs[bar % len(seqs)]
                if part.role == "pad" and seq == "whole":
                    chords = section.chords[bar % len(section.chords)].split()
                    span = 16 // len(chords)
                    for ci, sym in enumerate(chords):
                        notes = voicing(sym, part.center, self.prev_voicing.get(name), 4)
                        self.prev_voicing[name] = notes
                        out.append((self._when(bar, ci * span), name, notes, span * self.step, 0.8))
                    continue
                for s, ch in enumerate(seq[:16]):
                    if ch in "-.":
                        continue
                    hold = 1
                    while s + hold < 16 and seq[s + hold] == "-":
                        hold += 1
                    sym = self._chord_at(section, bar, s)
                    t = self._when(bar, s) + rng.normal(0, 0.0025)
                    vel = 0.8 + rng.normal(0, 0.06) + (0.12 if s % 4 == 0 else 0.0)
                    dur = hold * self.step * 0.95
                    if part.role == "bass":
                        _root, ints, bass_pc = parse_chord(sym)
                        base = 36 + bass_pc + 12 * part.octave
                        third = ints[1] if len(ints) > 1 else 4
                        seventh = next((i for i in ints if i in (10, 11)), 12)
                        offset = {"R": 0, "5": 7, "O": 12, "3": third, "7": seventh, "L": -5}.get(ch, 0)
                        out.append((t, name, base + offset, dur, vel))
                    elif part.role == "comp":
                        notes = voicing(sym, part.center, self.prev_voicing.get(name), 4)
                        self.prev_voicing[name] = notes
                        out.append((t, name, notes, dur, vel * 0.85))
                    elif part.role == "arp":
                        notes = voicing(sym, part.center, None, 4)
                        idx = int(ch)
                        midi = notes[idx % len(notes)] + 12 * (idx // len(notes) + part.octave)
                        out.append((t, name, midi, dur, vel))
        return out

    # ---------------------------------------------------------------- effects
    def _filter_delay(self, x: np.ndarray, out: np.ndarray, c: int) -> None:
        """Darken and thin the echoes (low-pass 3.5 kHz, high-pass 180 Hz), carrying state across bars."""
        st = self.dly_state
        lp = dsp.one_pole(x[:, c].astype(np.float64), 3500.0, self.sr, st[0, c])
        low = dsp.one_pole(lp, 180.0, self.sr, st[1, c])
        st[0, c], st[1, c] = lp[-1], low[-1]
        out[:, c] = lp - low

    def _delay_until(self, end: int):
        if not self.has_delay:
            self.dly_done = end
            return
        i, j = self.dly_done - self.base, end - self.base
        if j <= i:
            return
        h, d = len(self.echo), self.delay_d
        filtered = np.concatenate([self.echo, np.zeros((j - i, 2), np.float32)])
        for c in range(2):
            self._filter_delay(self.dly[i:j], filtered[h:], c)
            yield None
        for k in range(1, 5):
            src = filtered[h - k * d:h - k * d + (j - i)]
            g = np.float32(0.42 ** (k - 1))
            ch = (k + 1) % 2
            self.dry[i:j, ch] += (src[:, 0] * 0.6 + src[:, 1] * 0.4) * g
            self.rev[i:j] += src * (g * np.float32(0.3))
        self.echo = filtered[-h:]
        self.top = max(self.top, j)
        self.dly_done = end
        yield None

    def _prepare_reverb(self, ir: np.ndarray) -> None:
        n = self.BLOCK
        parts = max(1, math.ceil(len(ir) / n))
        ir = np.pad(ir, ((0, parts * n - len(ir)), (0, 0)))
        self.ir_parts = np.fft.rfft(ir.reshape(parts, n, 2), 2 * n, axis=1).astype(np.complex64)
        self.fdl = np.zeros((2 * parts, n + 1, 2), np.complex64)
        self.n_parts = parts

    def _reverb_until(self, end: int):
        n = self.BLOCK
        parts = self.n_parts
        while self.rev_done + n <= end:
            a = self.rev_done - self.base
            spec = np.fft.rfft(self.rev[a:a + n], 2 * n, axis=0)
            pos = (-(self.rev_done // n)) % parts
            self.fdl[pos] = spec
            self.fdl[pos + parts] = spec
            acc = np.einsum("pfc,pfc->fc", self.fdl[pos:pos + parts], self.ir_parts)
            self.dry[a:a + 2 * n] += np.fft.irfft(acc, 2 * n, axis=0).astype(np.float32) * np.float32(0.9)
            self.top = max(self.top, a + 2 * n)
            self.rev_done += n
            yield None

    def _take(self) -> np.ndarray:
        """Hand out every finished sample."""
        a, b = self.out_pos - self.base, self.rev_done - self.base
        self.out_pos = self.rev_done
        return np.tanh(self.dry[a:b] * np.float32(self.song.gain))

    def _slide(self) -> None:
        """Drop rows that have been handed out once they take up room the next bar may need."""
        k = self.out_pos - self.base
        if k <= self.cap - self.reach:
            return
        live = self.top - k
        for buf in (self.dry, self.rev, self.dly):
            if live > 0:
                buf[:live] = buf[k:self.top]
            buf[max(0, live):self.top] = 0
        self.base += k
        self.top = max(0, live)

    # ---------------------------------------------------------------- driver
    def run(self):
        song, sr = self.song, self.sr
        drums = next((p for p in song.parts.values() if p.role == "drums"), None)
        self.kit = yield from make_kit(song.kit, sr, seed=len(song.parts) + int(song.bpm),
                                       low=drums.low if drums else None, high=drums.high if drums else None)
        self._prepare_reverb(dsp.make_ir(sr, song.room, 0.02, 0.55, seed=int(song.bpm) + 3))
        yield None
        order = list(song.intro)
        t0 = 0.0
        while True:
            if not order:
                if not song.loop:
                    return
                order = list(song.loop)
            sec = song.sections[order.pop(0)]
            events = [(int(round((t0 + max(0.0, t)) * sr)), *rest) for t, *rest in self._events(sec)]
            sec_start = int(round(t0 * sr))
            sec_len = int(round((t0 + sec.bars * self.bar) * sr)) - sec_start
            self._make_duck([e[0] for e in events if e[2] == "kick"], sec_start, sec_len)
            yield None
            ei = 0
            for bar in range(sec.bars):
                end = int(round((t0 + (bar + 1) * self.bar) * sr))
                while ei < len(events) and events[ei][0] < end:
                    self._play(events[ei])
                    ei += 1
                    if self.work >= STEP_WORK:
                        self.work = 0
                        yield None
                yield from self._delay_until(end)
                yield from self._reverb_until(end)
                yield self._take()
                self._slide()
                yield None
            for ev in events[ei:]:
                self._play(ev)
            t0 += sec.bars * self.bar


def stream(name: str, sr: int, seed: int = 1):
    """Endless generator for song ``name``: yields ``None`` after each small unit of work and a
    float32 stereo array (one bar or so) whenever more music is finished."""
    return _Renderer(SONGS[name], sr, seed).run()


def preview(name: str, sr: int, seconds: float = 20.0) -> np.ndarray:
    """Render the first ``seconds`` of a song in one go (for tools and tests)."""
    chunks = []
    got = 0
    for item in stream(name, sr):
        if item is None:
            continue
        chunks.append(item)
        got += len(item)
        if got >= seconds * sr:
            break
    return np.concatenate(chunks)[: int(seconds * sr)]


# --------------------------------------------------------------------------- the songs

_SOFT_DRUMS = dict(kick="X.....x...X.....", snare="....x.......x...", hat="x.o.x.o.x.o.x.o.", rim="..........-.....")

SONGS: dict[str, Song] = {}

# Menu: an unhurried electric-piano groove in F major.
SONGS["menu"] = Song(
    bpm=86, swing=0.16, kit="soft", room=2.0, gain=0.32,
    parts={
        "drums": Part("drums", reverb=0.08, low=7000),
        "bass": Part("bass", "bass", gain=0.45, reverb=0.0, params={"top": 1300}),
        "keys": Part("comp", "keys", gain=0.42, center=62, reverb=0.22, pan=-0.1),
        "pad": Part("pad", "pad", gain=0.16, center=60, reverb=0.35, params={"top": 2800}),
        "vibes": Part("melody", "mallet", gain=0.34, reverb=0.3, delay=0.18, pan=0.15,
                      params={"kind": "glass", "decay": 1.1}),
        "lead": Part("melody", "lead", gain=0.2, reverb=0.3, delay=0.14, pan=-0.12,
                     params={"shape": "saw", "top": 3600, "rolloff": 0.25, "vibrato": 12, "release": 0.3}),
    },
    sections={
        "intro": Section(4, _expand("Fmaj7|Em7 A7|Dm9|C9sus4"), {"keys": "x-----x---..x---", "pad": "whole"}),
        "a": Section(8, _expand("Fmaj7|Em7 A7|Dm9|Cmaj7|Bbmaj7|Am7|Gm9|C9sus4"),
                     {"drums": _SOFT_DRUMS, "bass": "R-----5.R-----3.", "keys": "x-----x---..x---",
                      "lead": _bars("C5 - - - A4 - C5 - E5 - - - - - . . | D5 - - - E5 - - - C#5 - - - A4 - - - |"
                                    "F5 - - - E5 - D5 - A4 - - - - - . . | E5 - - - D5 - - - B4 - - - G4 - - - |"
                                    "D5 - - - F5 - - - A5 - - - - - G5 - | E5 - - - - - - - C5 - - - D5 - E5 - |"
                                    "F5 - - - D5 - - - Bb4 - - - A4 - - - | G4 - - - - - - - - - - - . . . .")},
                     fill=dict(kick="X.....x...X.....", snare="....x.......x.xx", hat="x.o.x.o.x.o.....")),
        "b": Section(8, _expand("Bbmaj7|Am7|Gm7|Fmaj7|Bbmaj7|Am7 D7|Gm9|C9sus4"),
                     {"drums": _SOFT_DRUMS, "bass": "R-----5.R-----3.", "keys": "x---..x---..x---", "pad": "whole",
                      "vibes": _bars(". . D5 - F5 - A5 - - - G5 - F5 - D5 - | E5 - - - - - C5 - D5 - E5 - - - . . |"
                                     ". . Bb4 - D5 - F5 - - - E5 - D5 - Bb4 - | C5 - - - - - - - A4 - - - . . . . |"
                                     ". . D5 - F5 - A5 - - - C6 - Bb5 - A5 - | G5 - - - E5 - - - F#5 - - - A5 - - - |"
                                     "Bb5 - - - A5 - G5 - F5 - - - D5 - - - | F5 - - - - - - - - - - - . . . .")},
                     crash=True),
        "break": Section(4, _expand("Bbmaj7|Am7|Gm9|C9sus4"),
                         {"keys": "x-------x-------", "pad": "whole",
                          "vibes": _bars("D6 - - - - - - - A5 - - - - - - - | C6 - - - - - - - G5 - - - - - - - |"
                                         "Bb5 - - - - - - - F5 - - - - - - - | G5 - - - - - - - . . . . . . . .")}),
    },
    intro=["intro"], loop=["a", "b", "a", "b", "break"],
)

# Calm: a slow, open D major for the puzzle games - marimba and plucked arpeggios over a warm pad.
SONGS["calm"] = Song(
    bpm=74, kit="soft", room=2.6, gain=0.6,
    parts={
        "pad": Part("pad", "pad", gain=0.2, center=59, reverb=0.4, params={"top": 3000, "attack": 0.9}),
        "marimba": Part("arp", "mallet", gain=0.36, center=69, reverb=0.3, pan=0.2, params={"kind": "marimba", "decay": 0.7}),
        "pluck": Part("arp", "pluck", gain=0.4, center=67, reverb=0.3, delay=0.2, pan=-0.2,
                      params={"bright": 0.55, "ring": 1.2}),
        "bass": Part("bass", "bass", gain=0.36, reverb=0.1, params={"top": 1000, "snap": 0.2}),
        "bell": Part("melody", "mallet", gain=0.3, reverb=0.45, delay=0.15, params={"kind": "glass", "decay": 1.6}),
        "drums": Part("drums", reverb=0.15, low=6000, gain=0.6),
    },
    sections={
        "intro": Section(4, _expand("Dmaj7|F#m7|Gmaj7|A6"), {"pad": "whole", "marimba": "0.1.2.3.4.3.2.1."}),
        "a": Section(8, _expand("Dmaj7|F#m7|Gmaj7|A6|Bm7|Gmaj9|Em7|A7sus4"),
                     {"pad": "whole", "marimba": "0123432101234321", "bass": "R---------------",
                      "drums": dict(shaker="....x.......x...")}),
        "a2": Section(8, _expand("Dmaj7|F#m7|Gmaj7|A6|Bm7|Gmaj9|Em7|A7sus4"),
                      {"pad": "whole", "marimba": "0.2.1.3.2.4.3.1.", "bass": "R-------5-------",
                       "bell": _bars("F#5 - - - - - - - A5 - - - - - - - | E5 - - - - - - - C#5 - - - - - - - |"
                                     "D5 - - - B4 - - - F#5 - - - - - - - | E5 - - - - - - - . . . . . . . . |"
                                     "D5 - - - F#5 - - - B5 - - - A5 - - - | F#5 - - - - - - - A5 - - - - - - - |"
                                     "G5 - - - - - - - E5 - - - D5 - - - | E5 - - - - - - - - - - - . . . ."),
                       "drums": dict(shaker="..x...x...x...x.", rim="........-.......")}),
        "b": Section(8, _expand("Gmaj7|A6|F#m7|Bm7|Gmaj7|A6|Bm7|Asus4"),
                     {"pad": "whole", "pluck": "0.1.2.3.4.3.2.1.", "bass": "R-------R---5---",
                      "drums": dict(shaker="..x...x...x...x.", kick="X...............")}),
        "c": Section(8, _expand("Dmaj7|Em7/D|Dmaj7|Em7/D|Bm7|Gmaj9|Em7|A7sus4"),
                     {"pad": "whole", "pluck": "0...2...1...3...", "bass": "R---------------",
                      "bell": _bars("A5 - - - - - - - - - - - . . . . | B5 - - - - - - - G5 - - - . . . . |"
                                    "A5 - - - - - - - F#5 - - - E5 - - - | D5 - - - - - - - . . . . . . . . |"
                                    "B5 - - - - - - - A5 - - - F#5 - - - | D6 - - - - - - - C#6 - - - A5 - - - |"
                                    "B5 - - - - - - - G5 - - - E5 - - - | E5 - - - - - - - - - - - . . . .")}),
    },
    intro=["intro"], loop=["a", "a2", "b", "c", "a2"],
)

# Arcade: bright synth-pop in A minor with a sung-along hook.
SONGS["arcade"] = Song(
    bpm=118, kit="punch", room=1.6, gain=0.44,
    parts={
        "drums": Part("drums", reverb=0.06),
        "bass": Part("bass", "bass", gain=0.42, reverb=0.0, duck=0.35, params={"top": 1800, "snap": 0.06}),
        "pluck": Part("arp", "pluck", gain=0.34, center=69, reverb=0.18, delay=0.22, pan=0.25,
                      params={"bright": 0.6, "ring": 0.5}),
        "pad": Part("pad", "pad", gain=0.18, center=60, reverb=0.3, duck=0.5, params={"top": 3200}),
        "lead": Part("melody", "lead", gain=0.3, reverb=0.2, delay=0.16, pan=-0.05,
                     params={"shape": "saw", "top": 3400, "rolloff": 0.1}),
        "keys": Part("comp", "keys", gain=0.32, center=64, reverb=0.2, pan=-0.25),
    },
    sections={
        "intro": Section(4, _expand("Am|F|C|G"), {"pluck": "0.2.1.2.0.2.1.3.", "pad": "whole"}),
        "verse": Section(8, _expand("Am|F|C|G|Am|F|C|E7"),
                         {"drums": dict(kick="X...x.....x.x...", snare="....X.......X...", hat="x.x.x.x.x.x.x.x.",
                                        ohat="..............o."),
                          "bass": "R.RR.RO.R.RR.R5.", "pluck": "0.2.1.2.0.2.1.3."},
                         fill=dict(kick="X...x.....x.x...", snare="....X.......XxXx", hat="x.x.x.x.x.x.....")),
        "chorus": Section(8, _expand("F|G|Am|Am|F|G|E7|E7"),
                          {"drums": dict(kick="X...X...X...X...", snare="....X.......X...", clap="....x.......x...",
                                         hat="xoxoxoxoxoxoxoxo"),
                           "bass": "R.RO.RR.R.RO.RR.", "pluck": "0121012101213210", "pad": "whole",
                           "lead": _bars("A5 - - . A5 - G5 - F5 - - - E5 - C5 - | D5 - - - - - B4 - D5 - - - G5 - - - |"
                                         "E5 - - . E5 - D5 - C5 - - - D5 - E5 - | A4 - - - - - - - . . . . E5 - G5 - |"
                                         "A5 - - . A5 - G5 - F5 - - - E5 - F5 - | G5 - - - - - D5 - G5 - - - B5 - - - |"
                                         "G#5 - - - - - E5 - D5 - - - B4 - - - | E5 - - - - - - - - - - - . . . .")},
                          crash=True),
        "verse2": Section(8, _expand("Am|F|C|G|Am|F|C|E7"),
                          {"drums": dict(kick="X...x.....x.x...", snare="....X.......X...", hat="xoxoxoxoxoxoxoxo"),
                           "bass": "R.RR.RO.R.RR.R5.", "pluck": "0.2.1.2.0.2.1.3.", "keys": "..x-..x-..x-..x-"}),
        "break": Section(4, _expand("F|G|Am|E7"), {"pluck": "0121012101213210", "pad": "whole",
                                                   "drums": dict(hat="x.x.x.x.x.x.x.x.")}),
    },
    intro=["intro"], loop=["verse", "chorus", "verse2", "chorus", "break"],
)

# Action: a driving D minor with pulsing bass and a heroic theme.
SONGS["action"] = Song(
    bpm=134, kit="punch", room=1.5, gain=0.37,
    parts={
        "drums": Part("drums", reverb=0.07),
        "bass": Part("bass", "bass", gain=0.42, reverb=0.0, duck=0.5, params={"top": 2200, "snap": 0.05}),
        "arp": Part("arp", "lead", gain=0.18, center=62, reverb=0.15, delay=0.2, pan=0.3, low=4000,
                    params={"shape": "saw", "top": 4000, "release": 0.05, "vibrato": 0}),
        "pad": Part("pad", "pad", gain=0.18, center=57, reverb=0.3, duck=0.6, params={"top": 3000}),
        "lead": Part("melody", "lead", gain=0.3, reverb=0.22, delay=0.14,
                     params={"shape": "square", "top": 3600, "rolloff": 0.08}),
    },
    sections={
        "intro": Section(4, _expand("Dm|Dm|Bb|C"), {"bass": "R-R-R-R-R-R-O-R-", "drums": dict(hat="xoxoxoxoxoxoxoxo")}),
        "a": Section(8, _expand("Dm|Dm|Bb|C|Dm|Dm|Gm|A"),
                     {"drums": dict(kick="X...X...X...X..x", snare="....X.......X...", hat="xoxoxoxoxoxoxoxo"),
                      "bass": "R-R-R-R-R-R-O-R-", "arp": "0123012301230123", "pad": "whole"},
                     fill=dict(kick="X...X...X.......", snare="....X.......X...", tom="........x.x.x.xx")),
        "b": Section(8, _expand("Bb|C|Dm|Dm|Bb|C|A|A7"),
                     {"drums": dict(kick="X...X...X...X..x", snare="....X.......X...", clap="....x.......x...",
                                    hat="xoxoxoxoxoxoxoxo"),
                      "bass": "R-R-R-R-R-R-O-R-", "arp": "0123012301230123", "pad": "whole",
                      "lead": _bars("F5 - - - D5 - - - F5 - G5 - A5 - - - | G5 - - - E5 - - - C5 - - - E5 - G5 - |"
                                    "A5 - - - - - - - F5 - - - D5 - - - | A5 - - - - - - - - - - - . . . . |"
                                    "Bb5 - - - A5 - - - F5 - - - D5 - F5 - | G5 - - - - - E5 - G5 - - - C6 - - - |"
                                    "C#6 - - - - - A5 - E5 - - - C#5 - - - | E5 - - - - - - - G5 - - - - - - -")},
                     crash=True),
        "break": Section(4, _expand("Gm|Bb|C|A"), {"pad": "whole", "arp": "0.1.2.3.0.1.2.3.",
                                                    "drums": dict(tom="x.....x.....x.x.")}),
    },
    intro=["intro"], loop=["a", "b", "a", "b", "break"],
)

# Retro: a cheerful C major in the spirit of old consoles, but band-limited and softened.
SONGS["retro"] = Song(
    bpm=140, kit="chip", room=1.0, gain=0.53,
    parts={
        "drums": Part("drums", reverb=0.04, low=7000),
        "bass": Part("bass", "tri", gain=0.42, reverb=0.0),
        "arp": Part("arp", "chip", gain=0.16, center=64, reverb=0.08, pan=-0.3, params={"shape": "square", "top": 3800}),
        "lead": Part("melody", "chip", gain=0.3, reverb=0.12, delay=0.12, pan=0.1, params={"shape": "pulse", "top": 4500}),
    },
    sections={
        "intro": Section(2, _expand("C|G"), {"drums": dict(kick="X.......X.......", snare="....X.......X.xx",
                                                           hat="x.x.x.x.x.x.x.x."), "bass": "R.O.R.O.R.O.R.O."}),
        "a": Section(8, _expand("C|Am|F|G|C|Am|Dm|G"),
                     {"drums": dict(kick="X.......X.......", snare="....X.......X...", hat="x.x.x.x.x.x.x.x."),
                      "bass": "R.O.R.O.R.O.R.O.", "arp": "0.1.2.1.0.1.2.1.",
                      "lead": _bars("E5 - G5 - C6 - - - B5 - G5 - E5 - - - | A5 - - - E5 - - - C5 - E5 - A5 - - - |"
                                    "F5 - A5 - C6 - - - A5 - F5 - C5 - - - | D5 - - - G5 - - - B5 - - - D6 - - - |"
                                    "E5 - G5 - C6 - - - B5 - G5 - E5 - - - | A5 - - - C6 - - - B5 - A5 - G5 - - - |"
                                    "F5 - - - A5 - - - D6 - C6 - A5 - - - | G5 - - - - - - - D5 - - - G4 - - -")}),
        "b": Section(8, _expand("F|G|Em|Am|Dm|G|C|C"),
                     {"drums": dict(kick="X...X...X...X...", snare="....X.......X...", hat="xxxxxxxxxxxxxxxx"),
                      "bass": "R.O.R.O.R.O.R.O.", "arp": "0121012101210121",
                      "lead": _bars("A5 - - - C6 - - - A5 - - - F5 - - - | B5 - - - D6 - - - B5 - - - G5 - - - |"
                                    "G5 - - - B5 - - - E6 - - - D6 - - - | C6 - - - - - - - A5 - - - - - - - |"
                                    "D6 - - - C6 - - - A5 - - - F5 - - - | G5 - - - B5 - - - D6 - - - F6 - - - |"
                                    "E6 - - - - - - - - - - - - - - - | . . . . . . . . C6 - B5 - A5 - G5 -")}),
    },
    intro=["intro"], loop=["a", "b", "a", "b"],
)

# Space: slow, wide E minor with a bell melody drifting over arpeggios and echoes.
SONGS["space"] = Song(
    bpm=96, kit="deep", room=3.0, gain=0.49,
    parts={
        "pad": Part("pad", "pad", gain=0.2, center=59, reverb=0.45, params={"top": 3000, "attack": 1.0,
                                                                                       "release": 1.6}),
        "arp": Part("arp", "pluck", gain=0.3, center=64, reverb=0.3, delay=0.35, pan=0.2,
                    params={"bright": 0.4, "ring": 0.8}),
        "bass": Part("bass", "bass", gain=0.36, reverb=0.05, params={"top": 1100, "snap": 0.3}),
        "drums": Part("drums", reverb=0.2, low=8000),
        "bell": Part("melody", "mallet", gain=0.3, reverb=0.5, delay=0.25, params={"kind": "glass", "decay": 2.0}),
    },
    sections={
        "intro": Section(4, _expand("Em|Cmaj7|G|D"), {"pad": "whole", "arp": "0.1.2.3.4.3.2.1."}),
        "a": Section(8, _expand("Em|Cmaj7|G|D|Em|Am7|Cmaj7|B7sus4 B7"),
                     {"pad": "whole", "arp": "0.1.2.3.4.3.2.1.", "bass": "R-------R---5---",
                      "drums": dict(kick="X.........x.....", snare="........X.......", hat="..x...x...x...x.")}),
        "b": Section(8, _expand("Em|Cmaj7|G|D|Em|Am7|Cmaj7|B7sus4 B7"),
                     {"pad": "whole", "arp": "0.1.2.3.4.3.2.1.", "bass": "R-------R---5---",
                      "drums": dict(kick="X.........x.....", snare="........X.......", hat="..x...x...x...x.",
                                    shaker="x.x.x.x.x.x.x.x."),
                      "bell": _bars("B5 - - - - - - - G5 - - - - - - - | E5 - - - - - - - B5 - - - - - - - |"
                                    "D6 - - - - - B5 - - - - - G5 - - - | A5 - - - - - - - F#5 - - - - - - - |"
                                    "G5 - - - - - - - E5 - - - B5 - - - | C6 - - - - - - - A5 - - - G5 - - - |"
                                    "E5 - - - - - - - G5 - - - B5 - - - | E5 - - - - - - - D#5 - - - - - - -")},
                     crash=True),
        "break": Section(4, _expand("Am7|Cmaj7|Em|B7sus4"), {"pad": "whole", "arp": "0...1...2...3..."}),
    },
    intro=["intro"], loop=["a", "b", "a", "b", "break"],
)
