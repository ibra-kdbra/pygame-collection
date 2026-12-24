"""Arcadium's recorded music: one theme for each place, written here and played by ``kit``.

    python tools/audio/songs.py                      # every song, into arcadium/assets/audio/music
    python tools/audio/songs.py neon_highway --wav OUT   # one song, and a WAV of it to listen to

Melodies are written a bar at a time, sixteenth by sixteenth: a note name starts a note, ``-`` holds it, ``.`` rests.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import kit  # noqa: E402
from kit import SR, Mix, Sampler, adsr, band, drive, hz, midi, noise, room, saw, square, stereo, sweep  # noqa: E402

from arcadium.core.music import parse_chord, voicing  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "arcadium/assets/audio/music"


# ---------------------------------------------------------------------------- the band
@lru_cache(maxsize=None)
def player(name: str) -> Sampler:
    s, v = "vsco/Strings", r"_([A-G]#?\d)_v(\d)"
    return {
        "piano": lambda: Sampler("piano/samples", r"^([A-G]#?\d)v?(\w)", release=0.18),
        "harp": lambda: Sampler(f"{s}/Harp", r"_([A-G]#?\d)_", 0, release=1.4),
        "cello_pizz": lambda: Sampler(f"{s}/Cello Section/pizzT", v, 12, release=0.6),
        "cello_spic": lambda: Sampler(f"{s}/Cello Section/spic", v, 12, release=0.35),
        "cello": lambda: Sampler(f"{s}/Cello Section/susvib", v, 12, release=0.5, attack=0.12),
        "violins": lambda: Sampler(f"{s}/Violin Section/susVib", v, 12, release=0.35, attack=0.05),
        "violins_pizz": lambda: Sampler(f"{s}/Violin Section/Pizz", v, 12, release=0.5),
        "violins_spic": lambda: Sampler(f"{s}/Violin Section/Spic", v, 12, release=0.3),
        "flute": lambda: Sampler("vsco/Woodwinds/Flute/susvib", v, 12, release=0.2, attack=0.03),
        "flute_stac": lambda: Sampler("vsco/Woodwinds/Flute/stac", v, 12, release=0.2),
        "horn": lambda: Sampler("vsco/Brass/F Horn/sus", v, 12, release=0.3, attack=0.03),
        "glock": lambda: Sampler("vsco/Percussion/Glock", r"_([A-G]\d)\.", 12, release=1.5),
        "marimba": lambda: Sampler("vsco/Percussion/Marimba", r"_([A-G]\d)_", 12, release=0.6),
        "xylo": lambda: Sampler("vsco/Percussion/Xylo", r"_([A-G]\d)_", 12, release=0.5),
    }[name]()


@lru_cache(maxsize=None)
def hits(prefix: str) -> tuple:
    found = sorted(p for p in (kit.SRC / "vsco/Percussion").iterdir() if p.name.startswith(prefix))
    if not found:
        raise FileNotFoundError(prefix)
    return tuple(found)


_turn: dict = {}


def hit(prefix: str, sec: float = 1.0, speed: float = 1.0) -> np.ndarray:
    """A struck instrument, one take after another."""
    takes = hits(prefix)
    _turn[prefix] = t = _turn.get(prefix, -1) + 1
    p = takes[t % len(takes)]
    x = kit.varispeed(kit.read(p), speed)[: int(sec * SR)]
    return kit.fade(x, 0, sec * 0.5) * (0.2 / kit._loud(p))


def melody(m: Mix, part: str, play, bar: int, text: str, vel: float = 0.8, gain: float = 1.0, up: int = 0, legato: float = 1.0) -> None:
    for b, line in enumerate(t.strip() for t in text.strip().split("|")):
        toks = line.split()
        if len(toks) != m.steps:
            raise ValueError(f"{part} bar {bar + b}: {len(toks)} steps: {line}")
        for i, tok in enumerate(toks):
            if tok in "-.":
                continue
            k = 1
            while i + k < len(toks) and toks[i + k] == "-":
                k += 1
            accent = 1.0 if i % 4 == 0 else 0.9
            m.put(part, m.when(bar + b, i), play(midi(tok) + up, k * m.step * legato, min(1, vel * accent)), gain)


def pattern(m: Mix, part: str, bar: int, text: str, make, gain: float = 1.0, p: float = 0.0) -> None:
    """A drum: ``X`` loud, ``x`` softer, ``o`` softest."""
    text = text.replace(" ", "")
    for i, c in enumerate(text):
        if c in "Xxo":
            m.put(part, m.when(bar, i), make(), gain * {"X": 1.0, "x": 0.62, "o": 0.32}[c] * float(m.rng.uniform(0.92, 1.05)), p, 0.002)


def bars(chords: str) -> list:
    return [c.strip().split() for c in chords.split("|")]


def ladder(v: list, k: int) -> int:
    """The ``k``-th note of a chord, climbing on into the next octave past its top."""
    return v[k % len(v)] + 12 * (k // len(v))


def root(sym: str, low: int = 36) -> int:
    pc = parse_chord(sym)[2]
    return low + (pc - low) % 12


# ---------------------------------------------------------------------------- synthesizers
def syn_bass(m, dur, vel=0.8, dirt=1.6, top=1500.0):
    n = int((dur + 0.03) * SR)
    f = hz(m)
    t = np.arange(n) / SR
    x = saw(f, n) * 0.6 + square(f * 1.003, n, 0.4) * 0.4
    x = sweep(x, 160 + top * vel * np.exp(-t / 0.13), 0.35)
    x = drive(x + 0.75 * np.sin(kit.TAU * f * t), dirt)
    return x * adsr(n, 0.003, 0.25, 0.65, 0.03) * 0.2 * vel


def syn_pluck(m, dur, vel=0.8):
    n = int(0.45 * SR)
    f, t = hz(m), np.arange(n) / SR
    x = square(f * 1.002, n, 0.3) * 0.5 + saw(f * 0.998, n, 0.3) * 0.5
    x = sweep(x, 350 + 5200 * vel * np.exp(-t / 0.07), 0.45)
    return x * np.exp(-t / 0.16) * np.minimum(1, (n / SR - t) / 0.05) * 0.22 * vel


def syn_pad(notes, dur, seed=0):
    n = int((dur + 1.0) * SR)
    rng = np.random.default_rng(seed)
    t = np.arange(n) / SR
    out = np.zeros((n, 2))
    for note in notes:
        for k, cents in enumerate((-11, -4, 5, 12)):
            f = hz(note + cents / 100) * (1 + 0.0009 * np.sin(kit.TAU * (0.3 + 0.13 * k) * t + k))
            out += kit.pan(saw(f, n, float(rng.uniform())), (-0.8, 0.5, -0.4, 0.8)[k])
    cut = 700 + 1100 * np.sin(math.pi * np.clip(t / (dur + 0.5), 0, 1)) ** 2
    out = np.stack([sweep(out[:, c], cut, 0.15) for c in (0, 1)], axis=1)
    return out * (adsr(n, 0.35, 1, 0.9, 1.0) * 0.035)[:, None]


def syn_lead(m, dur, vel=0.8):
    n = int((dur + 0.09) * SR)
    t = np.arange(n) / SR
    f = hz(m) * 2 ** ((-0.35 * np.exp(-t / 0.022) + 0.16 * np.clip((t - 0.18) / 0.3, 0, 1) * np.sin(kit.TAU * 5.4 * t)) / 12)
    x = np.stack([saw(f * 1.004, n) + 0.6 * square(f, n, 0.35) + 0.3 * square(f / 2, n),
                  saw(f * 0.996, n, 0.4) + 0.6 * square(f, n, 0.35) + 0.3 * square(f / 2, n)], axis=1)
    cut = 1500 + 3600 * vel * (0.45 + 0.55 * np.exp(-t / 0.3))
    x = np.stack([sweep(x[:, c], cut, 0.2) for c in (0, 1)], axis=1)
    return x * (adsr(n, 0.008, 0.4, 0.75, 0.09) * 0.1 * vel)[:, None]


def kick(deep=48.0, punch=1.0, sec=0.42):
    n = int(sec * SR)
    t = np.arange(n) / SR
    f = deep + 130 * np.exp(-t / 0.022) + 60 * np.exp(-t / 0.006)
    x = np.sin(kit.TAU * np.cumsum(f) / SR) * np.exp(-t / (sec * 0.36))
    x[: int(0.01 * SR)] += band(noise(int(0.01 * SR), 4), 1500, 9000) * np.linspace(1, 0, int(0.01 * SR)) * 0.5 * punch
    return drive(kit.fade(stereo(x), 0, 0.06), 1.8) * 0.5


def snare_gated(room_ir, sec=0.27):
    """The snare of a decade: a real drum in a huge room, and the door shut on it."""
    dry = hit("Snare2-HitSN_v9", 0.4, 0.92)
    n = int(sec * SR)
    x = np.zeros((n, 2))
    k = min(n, len(dry))
    x[:k] = dry[:k]
    wet = np.fft.irfft(np.fft.rfft(x, 2 * n, axis=0) * np.fft.rfft(room_ir[:n], 2 * n, axis=0), 2 * n, axis=0)[:n]
    t = np.arange(n) / SR
    body = np.sin(kit.TAU * (185 * t - 0.9 * np.exp(-t / 0.02))) * np.exp(-t / 0.07) * 0.35
    fizz = band(noise(n, 8), 1800, 11000) * np.exp(-t / 0.09) * 0.4
    x = x * 0.9 + wet * 0.75 + (body + fizz)[:, None] * 0.5
    return kit.fade(drive(x, 1.4), 0, 0.035) * 0.55


def hat(open_=False, seed=1):
    n = int((0.26 if open_ else 0.06) * SR)
    t = np.arange(n) / SR
    metal = sum(np.sign(np.sin(kit.TAU * f * t)) for f in (3010, 4217, 5633, 6871, 8123, 9377)) / 6
    x = band(metal * 0.6 + noise(n, seed) * 0.6, 7000, 15000, 3)
    return kit.fade(stereo(x * np.exp(-t / (0.09 if open_ else 0.016))), 0, 0.01) * 0.3


def clap(seed=2):
    n = int(0.24 * SR)
    t = np.arange(n) / SR
    env = sum(np.where(t >= a, np.exp(-(t - a) / 0.007), 0) for a in (0, 0.011, 0.023)) + np.where(t > 0.03, np.exp(-(t - 0.03) / 0.06), 0) * 0.8
    return kit.fade(np.stack([band(noise(n, seed + c), 900, 7000) for c in (0, 1)], 1) * env[:, None], 0, 0.03) * 0.3


def tom(note):
    n = int(0.4 * SR)
    t = np.arange(n) / SR
    f = hz(note) * (1 + 0.8 * np.exp(-t / 0.035))
    x = np.sin(kit.TAU * np.cumsum(f) / SR) * np.exp(-t / 0.13) + band(noise(n, note), 300, 3000) * np.exp(-t / 0.05) * 0.3
    return kit.fade(stereo(drive(x, 1.8)), 0, 0.05) * 0.4


# ---------------------------------------------------------------------------- the songs
def arcadium() -> tuple[Mix, dict]:
    """The launcher: a street band that found an arcade. Everyone in it is enjoying themselves."""
    m = Mix(108, 32, swing=0.14, seed=11)
    m.part("bass", "all", -7, duck=0.25)
    m.part("piano", "all", -7, reverb=-19, pan=-0.2, low=160)
    m.part("pizz", "all", 0, reverb=-13, pan=0.05, tilt=1)
    m.part("marimba", "all", -2, reverb=-15, pan=0.35)
    m.part("strings", "all", -2, reverb=-11, low=250)
    m.part("flute", "all", -3, reverb=-12, pan=-0.3, echo=-20)
    m.part("glock", "all", -7, reverb=-10, pan=0.3)
    m.part("drums", "all", -3, reverb=-26)
    m.part("perc", "all", -10, reverb=-18)
    a = bars("F|A7|Dm7|Bb|F|C|Bb|C7")
    b = bars("Bb|C|Am7|Dm7|Bb|C|F|F7")
    c = bars("Dm7|G7|Bb|Bbm6|Am7|Dm7|Gm7|C7")
    hook = ("C5 . A4 C5 . F5 . . C5 . A4 . G4 . A4 . | C#5 . A4 C#5 . E5 . . G5 . E5 . C#5 . A4 . |"
            "D5 . A4 D5 . F5 . . A5 . F5 . D5 . F5 . | D5 . . F5 . . D5 . Bb4 . C5 . D5 . . . |"
            "C5 . A4 C5 . F5 . . C5 . A4 . G4 . A4 . | E5 . C5 E5 . G5 . . E5 . C5 . D5 . E5 . |"
            "F5 . D5 F5 . Bb5 . . A5 . F5 . D5 . Bb4 . | C5 . . E5 . . G5 . . . C6 . . . . .")
    song = ("D5 - - - F5 - - - Bb5 - - - A5 - G5 - | G5 - - - - - E5 - C5 - - - E5 - G5 - |"
            "A5 - - - - - G5 - E5 - - - C5 - - - | F5 - - - - - - - D5 - E5 - F5 - A5 - |"
            "Bb5 - - - A5 - - - F5 - - - D5 - F5 - | G5 - - - - - - - E5 - G5 - C6 - - - |"
            "A5 - - - - - - - F5 - - - C5 - - - | Eb5 - - - - - D5 - C5 - - - A4 - - -")
    answer = (". . . . . . . . . . . . C6 . A5 . | . . . . . . . . . . . . G5 . E5 . |"
              ". . . . . . . . . . . . A5 . D6 . | . . . . . . . . . . . . F5 . D5 . |"
              ". . . . . . . . . . . . C6 . A5 . | . . . . . . . . . . . . G5 . C6 . |"
              ". . . . . . . . . . . . D6 . Bb5 . | . . . . . . . . . . C6 D6 E6 . G6 .")
    talk = ("D5 . F5 . A5 . . G5 . F5 . . D5 . . . | . . . . B4 . D5 . F5 . . D5 . . . . |"
            "D5 . F5 . Bb5 . . A5 . F5 . . D5 . . . | . . . . Bb4 . Db5 . F5 . . G5 . . . . |"
            "E5 . G5 . C6 . . B5 . G5 . . E5 . . . | . . . . A4 . D5 . F5 . . A5 . . . . |"
            "Bb5 . A5 . G5 . . F5 . D5 . . Bb4 . . . | C5 . E5 . G5 . Bb5 . C6 . . . . . . .")
    prev = None
    for bar in range(32):
        part, i = "ABAC"[bar // 8] if bar // 8 != 2 else "A", bar % 8
        sec = bar // 8
        chord = {"A": a, "B": b, "C": c}[part][i][0]
        r = root(chord, 29)
        line = "R...R.O.R..5R.O." if part != "C" else "R.....R...5.O..."
        fifth = 6 if "m7b5" in chord else 7
        for s, ch in enumerate(line):
            if ch in "RO5":
                m.put("bass", m.when(bar, s), syn_bass(r + {"R": 0, "O": 12, "5": fifth}[ch], m.step * 1.5, 0.85 if s % 4 == 0 else 0.68, 1.3, 900), 1.0, 0, 0.002)
        prev = v = voicing(chord, 63, prev)
        for s in ((2, 6, 10, 14) if part != "C" else (0, 3, 6, 11)):              # the piano sits on the off-beats
            for k, note in enumerate(v):
                m.put("piano", m.when(bar, s) + 0.004 * k, player("piano")(note, m.step * (1.1 if part != "C" else 2), 0.62))
        fill = i == 7
        drums = "drums"
        if part == "C" and i < 6:
            pattern(m, drums, bar, "X.......x.......", kick, 0.9)
            pattern(m, "perc", bar, "....X.......X.x.", lambda: hit("Claves1_Hit_v2", 0.3), 0.8, 0.4)
        else:
            pattern(m, drums, bar, "X...X...X...X..." if part == "B" else "X.....x.X.......", kick, 1.0)
            pattern(m, drums, bar, "....X.......X.xx" if fill else "....X.......X...", lambda: hit("Snare2-HitSN_v7", 0.35), 0.75)
            pattern(m, drums, bar, "....x.......x...", clap, 0.8)
            m.kicks += [m.when(bar, s) for s in ((0, 4, 8, 12) if part == "B" else (0, 6, 8))]
        pattern(m, drums, bar, "x.o.x.o.x.o.x.X." if not fill else "x.o.x.o.x...x...", hat, 0.6, 0.15)
        pattern(m, "perc", bar, "o.xoo.x.o.xoo.x.", lambda: hit("Tamb1-Shake_v1", 0.18), 0.5, -0.4)
        pattern(m, "perc", bar, "..x...x..xx...x.", lambda: hit("Conga-HitN_v2", 0.4), 0.7, 0.5)
        pattern(m, "perc", bar, "......x........x", lambda: hit("Quinto-HitN_v2", 0.4), 0.7, 0.6)
        if i == 0 and sec in (1, 2):
            m.put(drums, m.when(bar, 0), hit("cymbal-crash1_mf", 2.2), 0.3, -0.3)
        if part in "BC":                                                           # marimba runs underneath
            for s, k in enumerate("0.1.2.3.4.3.2.1." if part == "B" else "0..1..2..3..4.2."):
                if k != ".":
                    m.put("marimba", m.when(bar, s), player("marimba")(ladder(v, int(k)), 0.25, 0.6))
    for bar in (0, 16):
        melody(m, "pizz", player("violins_pizz"), bar, hook, 0.95)
        melody(m, "marimba", player("marimba"), bar, hook, 0.8)
    melody(m, "flute", player("flute_stac"), 16, answer, 0.8)
    melody(m, "glock", player("glock"), 16, hook, 0.6, 1.0, 12)
    melody(m, "strings", player("violins"), 8, song, 0.8)
    melody(m, "glock", player("glock"), 8, song, 0.5, 0.8, 12)
    melody(m, "pizz", player("cello_pizz"), 8, song, 0.7, 0.5, -12)
    melody(m, "flute", player("flute_stac"), 24, talk, 0.85, 1.1)
    melody(m, "pizz", player("violins_pizz"), 24, talk, 0.8, 0.8, -12)
    return m, m.finish(room(1.3, 7000), 3, -17.5)


def neon_highway() -> tuple[Mix, dict]:
    """Night, wet road, and somewhere to be. The faster the car goes, the more of the band joins in."""
    m = Mix(116, 40, seed=21)
    big = room(2.4, 5200, 9)
    m.part("bass", "road", -6, duck=0.6)
    m.part("pad", "road", -9, reverb=-13, duck=0.7, low=180)
    m.part("kick", "road", -8)
    m.part("tick", "road", -18, reverb=-24)
    m.part("arp", "drive", -6, reverb=-15, echo=-9, duck=0.35, low=250)
    m.part("snare", "drive", -4, reverb=-22)
    m.part("hats", "drive", -16, reverb=-26)
    m.part("toms", "drive", -6, reverb=-15)
    m.part("lead", "flat out", 0, reverb=-13, echo=-11, duck=0.2, low=250)
    m.part("strings", "flat out", -8, reverb=-9, low=300, duck=0.3)
    m.part("crash", "flat out", -9, reverb=-14)
    verse, chorus, bridge = bars("Am|Am|F|F|Dm|Dm|Em|E7"), bars("F|G|Em|Am|F|G|C|E7"), bars("Dm|Em|F|G|Dm|Em|F|E7")
    hook = ("C5 - - C5 - - B4 - A4 - - - C5 - E5 - | D5 - - D5 - - C5 - B4 - - - D5 - G5 - |"
            "B5 - - - - - G5 - E5 - - - G5 - B5 - | A5 - - - - - - - - - - - E5 - G5 - |"
            "A5 - - A5 - - G5 - F5 - - - C5 - F5 - | G5 - - G5 - - F5 - D5 - - - B4 - D5 - |"
            "E5 - - - - - C5 - G5 - - - - - E5 - | G#5 - - - - - - - B5 - - - G#5 - E5 -")
    call = ("A4 - - . C5 - - . E5 - - - D5 - C5 - | E5 - - - - - - - . . . . . . . . |"
            "A4 - - . C5 - - . F5 - - - E5 - C5 - | C5 - - - - - - - . . . . A4 - C5 - |"
            "D5 - - . F5 - - . A5 - - - G5 - F5 - | D5 - - - - - - - . . . . D5 - F5 - |"
            "G5 - - . E5 - - . B4 - - - D5 - E5 - | G#4 - - - B4 - - - D5 - - - E5 - - -")
    form = [verse, verse, chorus, bridge, chorus]
    prev = None
    for bar in range(40):
        sec, i = bar // 8, bar % 8
        chord = form[sec][i][0]
        half = sec == 3
        r = root(chord, 33)
        prev = v = voicing(chord, 60, prev)
        for s in range(16):                                                        # the engine of it: a bass that never lifts
            o = 12 if s in (3, 6, 11, 14) else 0
            m.put("bass", m.when(bar, s), syn_bass(r + o, m.step * 0.8, 0.95 if s % 4 == 0 else 0.72, 2.0, 1300 + 900 * (sec in (2, 4))), 1.0, 0, 0)
        m.put("pad", m.when(bar, 0), syn_pad(v, m.step * 16, bar))
        beats = (0, 8) if half else (0, 4, 8, 12)
        for s in beats:
            m.put("kick", m.when(bar, s), kick(46), 1.0, 0, 0)
            m.kicks.append(m.when(bar, s))
        pattern(m, "tick", bar, "..x...x...x...x.", lambda: hat(True), 0.8, 0.1)
        for s in range(16):                                                        # three against four, so it keeps turning over
            m.put("arp", m.when(bar, s), syn_pluck(ladder(v, (0, 2, 4, 1, 3, 5)[(s + i * 4) % 6]) + 12, 0.1, 0.85 if s % 3 == 0 else 0.6), 0.9, 0.45 * math.sin(s * 0.9), 0)
        pattern(m, "snare", bar, "........X......." if half else ("....X.......X..x" if i == 3 else "....X.......X..."), lambda: snare_gated(big), 1.0)
        pattern(m, "hats", bar, "xoooxoooxoooxooo", hat, 0.7, -0.2)
        if i == 7:
            for s, note in ((8, 57), (9, 57), (10, 53), (11, 53), (12, 50), (13, 50), (14, 45), (15, 45)):
                m.put("toms", m.when(bar, s), tom(note), 0.9, (note - 51) / 9, 0)
        if i == 0:
            m.put("crash", m.when(bar, 0), hit("cymbal-crash1_ff", 2.8), 0.8, 0.2)
        if sec in (2, 4) or half:
            for note in v[-2:]:
                m.put("strings", m.when(bar, 0), player("violins")(note + 12, m.step * 15.5, 0.8))
    for bar in (16, 32):
        melody(m, "lead", syn_lead, bar, hook, 0.95)
    melody(m, "lead", syn_lead, 32, hook, 0.6, 0.45, 12)
    for bar in (0, 8):
        melody(m, "lead", syn_lead, bar, call, 0.72, 0.85)
    melody(m, "lead", syn_lead, 24, "A5 - - - - - - - F5 - - - - - - - | B5 - - - - - - - G5 - - - - - - - |"
           "C6 - - - - - - - A5 - - - - - - - | D6 - - - - - - - B5 - - - - - - - | A5 - - - F5 - - - D5 - - - F5 - - - |"
           "B5 - - - G5 - - - E5 - - - G5 - - - | C6 - - - A5 - - - F5 - - - A5 - - - | B5 - - - - - - - G#5 - - - B5 - D6 -", 0.7, 0.8)
    return m, m.finish(big, 3, -16.5, tilt=1.8)


def lantern_maze() -> tuple[Mix, dict]:
    """Tiptoeing through somewhere you were told not to go, and rather enjoying it. When the oil runs low the tune
    loses its nerve and the drum of your own heart comes up underneath."""
    m = Mix(88, 40, steps=12, seed=31)
    m.part("harp", "steps", -4, reverb=-12, pan=-0.25)
    m.part("bass", "steps", -5, reverb=-16, pan=0.15)
    m.part("tiptoe", "steps", -2, reverb=-13, pan=0.35)
    m.part("clock", "steps", -12, reverb=-14, pan=0.5)
    m.part("tune", "tune", 0, reverb=-10, echo=-20, pan=-0.05)
    m.part("strings", "tune", -9, reverb=-8, low=130)
    m.part("bells", "tune", -8, reverb=-7, echo=-14, pan=0.3)
    m.part("dread", "dread", -3, reverb=-9, high=1600)
    m.part("heart", "dread", -4, reverb=-13)
    a = bars("D|E7/D|D|Gm6/D|Bm|F#m|G|A7sus4")
    b = bars("Bm|E7|G|D|Bm|E7|Gm6|A7")
    form = [a, a, b, a, b]
    tune = ("F#5 - . A5 - . G#5 - F#5 E5 - . | G#5 - - - - . E5 - D5 B4 - . |"
            "F#5 - . A5 - . D6 - C#6 A5 - . | Bb5 - - - - . G5 - . E5 - . |"
            "D5 - . F#5 - . B5 - A5 F#5 - . | A5 - - - - . C#5 - . E5 - . |"
            "B5 - A5 G5 - . D5 - . G5 - . | E5 - - - - - - - . . . .")
    wide = ("D6 - - - - . B5 - . F#5 - . | G#5 - - - - - E5 - . . . . |"
            "B5 - - - - . G5 - . D5 - . | A5 - - - - - F#5 - . . . . |"
            "D6 - - - - . C#6 - . B5 - . | G#5 - - B5 - - E6 - - - - . |"
            "D6 - . Bb5 - . G5 - . E5 - . | C#5 - - E5 - - A5 - - - - -")
    sneak = (". . D5 . . . . . F#5 . D5 . | . . E5 . . . . . G#5 . E5 . | . . F#5 . . . . . A5 . F#5 . | . . D5 . . . . . Bb4 . G4 . |"
             ". . D5 . . . . . F#5 . D5 . | . . C#5 . . . . . F#5 . C#5 . | . . D5 . . . . . G5 . D5 . | . . E5 . D5 . E5 . G5 . A5 .")
    prev = None
    for bar in range(40):
        sec, i = bar // 8, bar % 8
        chord = form[sec][i][0]
        prev = v = voicing(chord, 62, prev)
        r = root(chord, 38)
        order = (0, 1, 2, 3, 4, 2) if sec in (0, 1, 3) else (0, 2, 3, 4, 5, 3)
        for s, k in enumerate(order):
            m.put("harp", m.when(bar, s * 2), player("harp")(ladder(v, k - 1) if k else r + 12, 0.5, 0.75 if s in (0, 3) else 0.55), 1.0, 0, 0.007)
        line = "R.....5..R.." if sec % 2 == 0 else "R..5..R..O.5"                    # feet, being careful
        for s, c in enumerate(line):
            if c in "R5O":
                m.put("bass", m.when(bar, s), player("cello_pizz")(r + {"R": 0, "5": 7, "O": 12}[c] - (12 if r > 43 else 0), 0.4, 0.8 if s == 0 else 0.6))
        pattern(m, "clock", bar, "x..o..x..o..", lambda: hit("LogDrumHi_MedM_v2", 0.3), 0.8)
        if sec in (1, 3):
            pattern(m, "clock", bar, "....o.....x.", lambda: hit("Triangle6-HitM_v1", 0.5), 0.5)
        if sec in (2, 4):
            for note in v:
                m.put("strings", m.when(bar, 0), player("violins")(note, m.step * 11.5, 0.6))
            m.put("strings", m.when(bar, 0), player("cello")(r, m.step * 11.5, 0.6), 1.2)
        # the dread: the same few notes whatever the tune is doing
        for note in (38, 45, 50):
            m.put("dread", m.when(bar, 0), player("cello")(note, m.step * 12.5, 0.9))
        if i % 2:
            m.put("dread", m.when(bar, 6), player("cello")(51, m.step * 5, 0.9), 0.55)
        for s, g in ((0, 1.0), (2, 0.6), (6, 1.0), (8, 0.6)):
            m.put("heart", m.when(bar, s), hit("BDrumNewhit_v4", 0.5, 0.85), g)
    for bar in (0, 8, 24):
        melody(m, "tiptoe", player("marimba"), bar, sneak, 0.75)
    melody(m, "tiptoe", player("violins_pizz"), 8, sneak, 0.7, 0.8)
    melody(m, "tune", player("flute"), 8, tune, 0.75, legato=0.95)
    melody(m, "tune", player("flute"), 24, tune, 0.75, legato=0.95)
    melody(m, "bells", player("glock"), 24, tune, 0.6, 1.0, 12)
    melody(m, "tune", player("violins"), 16, wide, 0.75, 0.9)
    melody(m, "tune", player("flute"), 32, wide, 0.8, 0.9)
    melody(m, "tune", player("cello"), 32, wide, 0.8, 0.7, -12)
    return m, m.finish(room(2.8, 4500, 7), 4, -20, ("steps", "tune"))


def _themes() -> dict:
    from themes import THEMES, perform

    return {name: (lambda t=t: perform(t)) for name, t in THEMES.items()}


SONGS = {f.__name__: f for f in (arcadium, neon_highway, lantern_maze)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("songs", nargs="*")
    ap.add_argument("--wav", type=Path, help="also write each stem and the whole mix here, as WAV")
    args = ap.parse_args()
    songs = {**SONGS, **_themes()}
    for name in args.songs or songs:
        m, stems = songs[name]()
        for stem, x in stems.items():
            kit.write_looped(OUT / name / f"{stem.replace(' ', '_')}.ogg", x, 0 if stem == "lift" else 1)
        if args.wav:
            args.wav.mkdir(parents=True, exist_ok=True)
            kit.write_wav(args.wav / f"{name}.wav", sum(stems.values()))
            for stem, x in stems.items():
                kit.write_wav(args.wav / f"{name}__{stem.replace(' ', '_')}.wav", x)
        print(json.dumps({"song": name, "seconds": round(m.n / SR, 2), "loudness": round(kit.loudness(sum(stems.values())), 1),
                          "stems": {k: round(kit.loudness(v), 1) for k, v in stems.items()}}))


if __name__ == "__main__":
    main()
