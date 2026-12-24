"""The studio Arcadium's music and recorded effects are made in: a sampler, a few synthesizers, and a mixer.

Only for building: the game plays the finished files in ``arcadium/assets/audio``. The recordings are CC0 and are
read from ``~/.cache/arcadium-audio-src`` (or ``ARCADIUM_AUDIO_SRC``); ``CREDITS.md`` says where they come from.

A song is a circle: every note, echo and reverb tail that runs past the end carries on at the start, so it repeats
without a seam.
"""

from __future__ import annotations

import math
import os
import re
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

SR = 44100
TAU = math.tau
SRC = Path(os.environ.get("ARCADIUM_AUDIO_SRC", Path.home() / ".cache/arcadium-audio-src"))
PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def midi(name: str) -> int:
    m = re.fullmatch(r"([A-G])([#b]?)(-?\d)", name)
    return 12 * (int(m[3]) + 1) + PC[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]]


def hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def db(x: float) -> float:
    return 10 ** (x / 20)


# ---------------------------------------------------------------------------- reading and writing
@lru_cache(maxsize=None)
def read(path: Path) -> np.ndarray:
    """Any sound file as float stereo at ``SR``, trimmed to where the sound starts."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],  # noqa: S603, S607
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
    level = np.abs(x).max(axis=1)
    start = int(np.argmax(level > 0.02 * level.max()))
    x = x[max(0, start - int(0.002 * SR)):].copy()
    k = min(len(x), int(0.0015 * SR))
    x[:k] *= np.linspace(0, 1, k)[:, None]
    return x


def write(path: Path, x: np.ndarray, quality: float = 4) -> None:
    """An Ogg Vorbis file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-i", "-",  # noqa: S603, S607
                    "-c:a", "libvorbis", "-q:a", str(quality), "-map_metadata", "-1", str(path)],
                   input=np.clip(x, -1, 1).astype(np.float32).tobytes(), check=True)


def write_looped(path: Path, x: np.ndarray, quality: float = 4) -> None:
    """A song or a loop: one Ogg file made of three-second pieces, one after another, each running ``recorded.OVERLAP``
    samples into the next and the last into the first. The game decodes them one at a time (see ``recorded.read``)."""
    from arcadium.core.recorded import OVERLAP

    count = max(1, round(len(x) / SR / 3))
    cuts = np.linspace(0, len(x), count + 1).astype(int)
    pieces = []
    for a, b in zip(cuts[:-1], cuts[1:], strict=True):
        write(path, x[np.arange(a, b + OVERLAP) % len(x)], quality)
        pieces.append(path.read_bytes())
    path.write_bytes(b"".join(pieces))


def write_wav(path: Path, x: np.ndarray) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


# ---------------------------------------------------------------------------- shaping
def varispeed(x: np.ndarray, ratio: float) -> np.ndarray:
    """Played faster or slower, like a tape (cubic interpolation)."""
    if abs(ratio - 1) < 1e-6:
        return x
    pos = np.arange(int((len(x) - 3) / ratio)) * ratio
    i = pos.astype(int)
    f = (pos - i)[:, None]
    a, b, c, d = x[np.maximum(i - 1, 0)], x[i], x[i + 1], x[i + 2]
    return b + 0.5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a)))


def fade(x: np.ndarray, attack: float = 0.0, release: float = 0.01) -> np.ndarray:
    x = x.copy()
    a, r = min(len(x), int(attack * SR)), min(len(x), int(release * SR))
    if a:
        x[:a] *= (np.sin(np.linspace(0, math.pi / 2, a)) ** 2)[:, None]
    if r:
        x[-r:] *= (np.cos(np.linspace(0, math.pi / 2, r)) ** 2)[:, None]
    return x


def stereo(x: np.ndarray) -> np.ndarray:
    return x if x.ndim == 2 else np.stack([x, x], axis=1)


def pan(x: np.ndarray, p: float) -> np.ndarray:
    a = (p + 1) * math.pi / 4
    return stereo(x) * np.array([math.cos(a), math.sin(a)]) * math.sqrt(2)


def fast(n: int) -> int:
    """The next length up that a Fourier transform is quick at."""
    while True:
        k = n
        for p in (2, 3, 5, 7):
            while k % p == 0:
                k //= p
        if k == 1:
            return n
        n += 1


def band(x: np.ndarray, low: float = 0.0, high: float = 0.0, order: int = 2, tilt: float = 0.0) -> np.ndarray:
    """Keep what is above ``low`` and below ``high`` Hz; ``tilt`` lifts the top by that many dB per octave above 1 kHz."""
    pad = fast(len(x) + 2048) - len(x) if len(x) < 30 * SR else 0
    y = np.fft.rfft(np.concatenate([x, np.zeros((pad,) + x.shape[1:])]) if pad else x, axis=0)
    f = np.fft.rfftfreq(len(x) + pad, 1 / SR)
    g = np.ones_like(f)
    if low:
        g /= np.sqrt(1 + (low / np.maximum(f, 1e-3)) ** (2 * order))
    if high:
        g /= np.sqrt(1 + (f / high) ** (2 * order))
    if tilt:
        g *= 10 ** (tilt * np.log2(np.maximum(f, 1000) / 1000) / 20)
    return np.fft.irfft(y * (g[:, None] if x.ndim == 2 else g), len(x) + pad, axis=0)[:len(x)]


def sweep(x: np.ndarray, cutoff: np.ndarray, res: float = 0.3) -> np.ndarray:
    """A four-pole low-pass whose cutoff moves (``cutoff``: Hz per sample), a frame at a time."""
    n, hop = 1024, 256
    win = np.sin(np.pi * (np.arange(n) + 0.5) / n)
    y = np.concatenate([np.zeros(n), x, np.zeros(n)])
    out = np.zeros_like(y)
    f = np.fft.rfftfreq(n, 1 / SR)
    at = np.arange(0, len(y) - n, hop)
    cutoff = np.broadcast_to(cutoff, len(x)) if np.ndim(cutoff) == 0 else cutoff
    c = cutoff[np.clip(at - n // 2, 0, len(cutoff) - 1)]
    s = 1j * f[None, :] / c[:, None]
    k = 4 * res * 0.9
    h = (1 + k) ** 0.5 / ((1 + s) ** 4 + k)
    frames = np.fft.irfft(np.fft.rfft(y[at[:, None] + np.arange(n)] * win, axis=1) * h, n, axis=1) * win
    for i, a in enumerate(at):
        out[a:a + n] += frames[i]
    return out[n:n + len(x)] * (2 * hop / n)


def drive(x: np.ndarray, amount: float) -> np.ndarray:
    return np.tanh(x * amount) / math.tanh(amount)


# ---------------------------------------------------------------------------- recorded instruments
class Sampler:
    """Notes from a folder of recordings. ``pattern`` finds the note (group 1) and, if there is one, the loudness layer
    (group 2) in a file name; ``shift`` corrects libraries that count octaves another way."""

    def __init__(self, folder: str, pattern: str, shift: int = 0, release: float = 0.25, attack: float = 0.0):
        self.notes: dict = {}
        self.release, self.attack, self._turn = release, attack, {}
        for p in sorted((SRC / folder).iterdir()):
            m = re.search(pattern, p.name)
            if m:
                layer = {"L": 1, "H": 2}.get(m[2]) or int(m[2]) if m.re.groups > 1 else 1
                self.notes.setdefault(midi(m[1]) + shift, {}).setdefault(layer, []).append(p)
        if not self.notes:
            raise FileNotFoundError(SRC / folder)

    def __call__(self, m: float, dur: float, vel: float = 0.8) -> np.ndarray:
        near = min(self.notes, key=lambda k: abs(k - m) + 0.1 * (k > m))
        layers = self.notes[near]
        keys = sorted(layers)
        takes = layers[keys[min(len(keys) - 1, int(vel * len(keys)))]]
        self._turn[near] = t = self._turn.get(near, -1) + 1
        x = read(takes[t % len(takes)])
        ref = _loud(takes[t % len(takes)])
        ratio, n = 2 ** ((m - near) / 12), int((dur + self.release) * SR)
        x = varispeed(x[: int(n * ratio) + 8], ratio)[:n]
        return fade(x, self.attack, min(self.release, len(x) / SR * 0.6)) * (0.12 / ref) * vel ** 1.5


@lru_cache(maxsize=None)
def _loud(p: Path) -> float:
    """The level of a take's loudest quarter second."""
    x = read(p).mean(axis=1)[: 3 * SR]
    n = min(len(x), SR // 4)
    c = np.cumsum(np.concatenate([[0], x * x]))
    return float(np.sqrt((c[n:] - c[:-n]).max() / n)) + 1e-6


# ---------------------------------------------------------------------------- synthesizers
def saw(f, n: int, start: float = 0.0) -> np.ndarray:
    """A saw wave with its corners rounded off, so it does not alias."""
    dt = np.broadcast_to(np.asarray(f, dtype=float) / SR, n)
    ph = (start + np.cumsum(dt) - dt[0]) % 1.0
    y = 2 * ph - 1
    a, b = ph < dt, ph > 1 - dt
    t = ph[a] / dt[a]
    y[a] -= 2 * t - t * t - 1
    t = (ph[b] - 1) / dt[b]
    y[b] -= t * t + 2 * t + 1
    return y


def square(f, n: int, width: float = 0.5, start: float = 0.0) -> np.ndarray:
    return (saw(f, n, start) - saw(f, n, start + width)) * 0.7


def adsr(n: int, a: float, d: float, s: float, r: float) -> np.ndarray:
    t = np.arange(n) / SR
    env = np.minimum(1, t / max(a, 1e-4)) * (s + (1 - s) * np.exp(-np.maximum(0, t - a) / max(d, 1e-4)))
    k = min(n, int(r * SR))
    env[-k:] *= np.linspace(1, 0, k) ** 1.5
    return env


def noise(n: int, seed: int = 0) -> np.ndarray:
    return np.random.default_rng(seed).uniform(-1, 1, n)


# ---------------------------------------------------------------------------- the room
@lru_cache(maxsize=None)
def room(seconds: float, bright: float = 6000, seed: int = 3, pre: float = 0.012) -> np.ndarray:
    """A reverb: a few early reflections, then a tail whose top dies away sooner than its body."""
    n = int(seconds * 1.4 * SR)
    rng = np.random.default_rng(seed)
    t = np.arange(n) / SR
    out = np.zeros((n, 2))
    edges = [120, 300, 700, 1500, 3200, 6500, 12000]
    for lo, hi in zip(edges, edges[1:], strict=False):
        mid = math.sqrt(lo * hi)
        rt = seconds / (1 + (mid / bright) ** 1.2) * (0.85 if mid < 250 else 1)
        out += band(rng.normal(size=(n, 2)), lo, hi) * np.exp(-6.9 * t / rt)[:, None] / (1 + (mid / bright) ** 2) ** 0.5
    out *= np.minimum(1, t / 0.02)[:, None]
    out = np.roll(out, int(pre * SR), axis=0)
    out[: int(pre * SR)] = 0
    for _ in range(9):
        out[int(rng.uniform(0.006, 0.06) * SR), int(rng.integers(2))] += rng.uniform(2, 5) * rng.choice((-1, 1))
    return out / np.sqrt((out ** 2).sum(axis=0)).mean()


# ---------------------------------------------------------------------------- the mixer
class Mix:
    """A circular song of ``bars`` bars with ``steps`` sixteenths in each. Parts are grouped in stems, which the game can
    turn up and down as it plays."""

    def __init__(self, bpm: float, bars: int, steps: int = 16, swing: float = 0.0, seed: int = 1):
        self.n = fast(round(bars * steps * 60 / bpm / 4 * SR))          # which moves the tempo by a hair
        self.step = self.n / SR / bars / steps
        self.steps, self.bars, self.swing = steps, bars, swing
        self.rng = np.random.default_rng(seed)
        self.parts: dict = {}
        self.kicks: list = []

    def part(self, name: str, stem: str, gain: float = 0.0, reverb: float = -99, echo: float = -99, duck: float = 0.0,
             low: float = 0, high: float = 0, pan: float = 0.0, tilt: float = 0.0) -> None:
        self.parts[name] = dict(stem=stem, gain=gain, reverb=reverb, echo=echo, duck=duck, low=low, high=high, pan=pan,
                                tilt=tilt, buf=np.zeros((self.n, 2)))

    def when(self, bar: float, step: float) -> float:
        late = self.swing * self.step if int(step) % 2 else 0.0
        return (bar * self.steps + step) * self.step + late

    def put(self, part: str, t: float, x: np.ndarray, gain: float = 1.0, p: float = 0.0, loose: float = 0.004) -> None:
        """Add a sound ``t`` seconds in, a hair early or late as a player would be."""
        at = int((t + float(self.rng.normal(0, loose))) * SR) % self.n
        x = pan(x, p) * gain
        buf = self.parts[part]["buf"]
        while len(x):
            k = min(len(x), self.n - at)
            buf[at:at + k] += x[:k]
            x, at = x[k:], 0

    def finish(self, tail: np.ndarray, echo_steps: float = 3, loud: float = -17.0, usual: tuple = (), tilt: float = 2.5) -> dict:
        """The stems, mixed and levelled together: played all at once they are the song.

        Each part is first brought to the same measured loudness, so its ``gain`` is its place in the mix. ``usual``
        names the stems heard in ordinary play, when that is not all of them: it is they who are ``loud``."""
        ir = np.zeros((self.n, 2))
        ir[: min(len(tail), self.n)] = tail[: self.n]
        ir = np.fft.rfft(ir, axis=0)
        dt = int(echo_steps * self.step * SR)
        gate = np.ones(self.n)
        for t in self.kicks:
            k = int(0.34 * SR)
            i = (int(t * SR) + np.arange(k)) % self.n
            gate[i] = np.minimum(gate[i], np.minimum(1, np.linspace(0, 1, k) ** 1.6 + 0.0))
        stems: dict = {}
        for p in self.parts.values():
            x = band(p["buf"], p["low"], p["high"], tilt=p["tilt"]) if p["low"] or p["high"] or p["tilt"] else p["buf"]
            x = pan(x, p["pan"]) * db(p["gain"] - 20 - loudness(x))
            if p["duck"]:
                x = x * (1 - p["duck"] * (1 - gate))[:, None]
            wet = np.zeros_like(x)
            if p["echo"] > -90:
                e = band(x, 250, 4500)
                for k in range(1, 6):
                    wet += np.roll(e[:, ::-1] if k % 2 else e, dt * k, axis=0) * db(p["echo"]) * 0.52 ** (k - 1)
            if p["reverb"] > -90:
                wet += np.fft.irfft(np.fft.rfft(x + wet * 0.5, axis=0) * ir, self.n, axis=0) * db(p["reverb"])
            stems[p["stem"]] = stems.get(p["stem"], 0) + x + wet
        stems = {k: band(v, 28, tilt=tilt) for k, v in stems.items()}
        whole = sum(stems.values())
        g = db(loud - loudness(sum(stems[k] for k in usual or stems)))
        peak = np.abs(whole).max(axis=1) * g
        need = np.minimum(1, 0.84 / np.maximum(peak, 1e-6))          # a limiter that sees the peaks coming
        w = int(0.006 * SR)
        reach = 1
        while reach < 2 * w:                                         # the lowest gain needed within w either side
            k = min(reach, 2 * w - reach)
            need = np.minimum(need, np.roll(need, k))
            reach += k
        need = np.roll(need, -w)
        kern = np.hanning(2 * w)
        spec = np.zeros(self.n)
        spec[:w], spec[-w:] = kern[w:], kern[:w]
        need = np.fft.irfft(np.fft.rfft(need) * np.fft.rfft(spec / kern.sum()), self.n)
        return {k: v * (g * need)[:, None] for k, v in stems.items()}


def loudness(x: np.ndarray) -> float:
    """Roughly LUFS: level after a high-pass and a lift of the top, quiet passages left out."""
    y = band(x, 60, 0, 1, tilt=1.2)
    n = int(0.4 * SR)
    if len(y) < n:
        y = np.concatenate([y, np.zeros((n - len(y), 2))])
    p = (y[: len(y) // n * n] ** 2).sum(axis=1).reshape(-1, n).mean(axis=1)
    keep = p[p > p.max() * 1e-2]
    return -0.7 + 10 * math.log10(float(keep.mean()) + 1e-12)
