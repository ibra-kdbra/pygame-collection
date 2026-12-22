"""Soundtrack for Pulse Runner.

Each level becomes a song for the shared music engine
(:mod:`arcadium.core.music`), one section per bar of the chart, so every drum
hit lands exactly on a beat the player jumps to. The chords come from the
level's scale and progression; drums, bass, arpeggios and pads follow the
level's sections (intro, verse, drop, break, outro); a riser leads into every
drop. The lead is a motif: stated, repeated on the next chord, varied, and
resolved every four bars.

The track renders while it plays. Rendered bars are kept, so practice
restarts and replays can start from any point straight away.
"""

from __future__ import annotations

import random
import time

try:
    import numpy as np

    from ...core import music as core
except ImportError:      # the game still plays, just without its music
    np = None
    core = None

NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_CACHE: dict = {}
_KEEP = 2   # tracks kept in memory

# One-bar rhythms for the lead: (start step, length in steps).
RHYTHMS = (
    ((0, 3), (3, 1), (4, 2), (6, 2), (8, 4), (12, 2), (14, 2)),
    ((0, 2), (2, 2), (4, 4), (8, 2), (10, 2), (12, 4)),
    ((0, 4), (4, 2), (6, 2), (8, 6), (14, 2)),
    ((0, 1), (2, 1), (3, 3), (6, 2), (8, 3), (11, 1), (12, 4)),
    ((0, 3), (3, 3), (6, 2), (8, 3), (11, 3), (14, 2)),
    ((0, 2), (2, 1), (3, 1), (4, 4), (8, 2), (10, 2), (12, 2), (14, 2)),
)
CADENCE = ((0, 4), (4, 4), (8, 8))


def available() -> bool:
    return core is not None


def _note_name(midi: int) -> str:
    return f"{NAMES[midi % 12]}{midi // 12 - 1}"


class _Theory:
    def __init__(self, m: dict):
        self.root = m["root"]
        self.scale = m["scale"]
        self.n = len(self.scale)

    def midi(self, degree: int, base: int = 0) -> int:
        o, d = divmod(degree, self.n)
        return self.root + base + self.scale[d] + 12 * o

    def chord(self, degree: int) -> str:
        n, sc = self.n, self.scale
        d = degree % n
        third = (sc[(d + 2) % n] - sc[d]) % 12
        fifth = (sc[(d + 4) % n] - sc[d]) % 12
        quality = "dim" if fifth == 6 else ("m" if third == 3 else "")
        return NAMES[(self.root + sc[d]) % 12] + quality


def _contour(rnd: random.Random, rhythm) -> list:
    """Scale-degree offsets (from the chord root) for one bar: chord tones on the strong steps."""
    out = []
    cur = rnd.choice((2, 4, 4, 7))
    for step, _length in rhythm:
        if not out:
            out.append(cur)
            continue
        if step % 4 == 0:
            options = [t for t in (0, 2, 4, 7, 9) if abs(t - cur) <= 4] or [4]
            cur = rnd.choice(options)
        else:
            cur += rnd.choice((-1, -1, 1, 1, 2, -2))
        cur = max(-1, min(9, cur))
        out.append(cur)
    return out


def _melody(level, tr, th: _Theory) -> dict:
    """Lead bars (token lists) for the bars that have a lead."""
    rnd = random.Random(int(level.id) * 7919)
    prog = level.music["prog"]
    density = level.music["lead"]
    motif_r = rnd.choice(RHYTHMS)
    answer_r = rnd.choice([r for r in RHYTHMS if r is not motif_r])
    motif = _contour(rnd, motif_r)
    answer = _contour(rnd, answer_r)
    # every other phrase answers with a different ending
    answer2 = answer[:-2] + [rnd.choice((2, 4, 7)), rnd.choice((0, 4, 7))] if len(answer) > 2 else answer
    base = 24 if th.root < 44 else 12
    bars = {}
    for bi, flavor in enumerate(tr.flavors):
        phrase_pos = bi % 4
        if flavor == "drop" or (flavor == "verse" and phrase_pos >= 2 and density >= 0.8) or (
                flavor == "verse" and phrase_pos == 3):
            deg = prog[bi % len(prog)]
            if phrase_pos in (0, 1):
                rhythm, shape = motif_r, motif
            elif phrase_pos == 2:
                rhythm, shape = answer_r, (answer2 if (bi // 4) % 2 else answer)
            else:
                rhythm, shape = CADENCE, ([4, 2, 0] if (bi // 4) % 2 == 0 else [2, 1, 0])
            toks = ["."] * 16
            for (step, length), off in zip(rhythm, shape, strict=False):
                toks[step] = _note_name(th.midi(deg + off, base))
                for k in range(1, length):
                    if step + k < 16:
                        toks[step + k] = "-"
            bars[bi] = toks
    return bars


def _steps(on, char: str = "x") -> str:
    seq = ["."] * 16
    for s in on:
        seq[s] = char
    return "".join(seq)


def build_song(level, tr):
    """The level as a :class:`arcadium.core.music.Song`: one section per bar, then two bars of tail."""
    m = level.music
    th = _Theory(m)
    prog = m["prog"]
    lead = _melody(level, tr, th)
    soft = m.get("wave") == "soft"
    parts = {
        "drums": core.Part("drums", reverb=0.06, gain=0.9),
        "bass": core.Part("bass", "bass", gain=0.4, reverb=0.0, duck=0.45, octave=-1 if th.root >= 40 else 0,
                          params={"top": 1800, "snap": 0.06}),
        "pad": core.Part("pad", "pad", gain=0.16, center=th.root + 15, reverb=0.32, duck=0.55, params={"top": 3000}),
        "arp": core.Part("arp", "pluck", gain=0.3, center=th.root + 27, reverb=0.2, delay=0.22, pan=0.25,
                         params={"bright": 0.6, "ring": 0.45}),
        "lead": core.Part("melody", "lead", gain=0.28, reverb=0.22, delay=0.16, pan=-0.05,
                          params={"shape": "pulse" if soft else "saw", "top": 3600, "rolloff": 0.16 if soft else 0.1}),
        "riser": core.Part("melody", "riser", gain=0.22, reverb=0.25),
    }
    bass_steps = list(m["bass"])
    sections = {}
    names = []
    for bi, flavor in enumerate(tr.flavors):
        chord = th.chord(prog[bi % len(prog)])
        play: dict = {}
        drums: dict = {}
        crash = flavor == "drop" and (bi == 0 or tr.flavors[bi - 1] != "drop")
        if flavor != "intro" or bi % 2 == 0:
            play["pad"] = "whole"
        if flavor in ("verse", "drop"):
            drums["kick"] = "X...X...X...X..." if m["kick"] == "four" else "X.....X...X....."
            drums["snare"] = "....X.......X..."
            if flavor == "drop":
                drums["clap"] = "....x.......x..."
                drums["hat"] = "xoxoxoxoxoxoxoxo" if m["hat"] == "sixteenth" else "x.x.x.x.x.x.x.x."
            else:
                drums["hat"] = "..x...x...x...x."
            drums["ohat"] = "..............o."
            bass = ["."] * 16
            for s in bass_steps:
                bass[s] = "O" if (flavor == "drop" and s % 8 == 6) else "R"
                if s + 1 < 16 and bass[s + 1] == ".":
                    bass[s + 1] = "-"
            play["bass"] = "".join(bass)
        elif flavor == "intro":
            drums["kick"] = "X.......X......."
            drums["hat"] = "....x.......x..."
        elif flavor == "break":
            drums["hat"] = "..o...o...o...o."
        elif flavor == "outro":
            if bi == len(tr.flavors) - 1 or tr.flavors[bi - 1] != "outro":
                drums["kick"] = "X..............."
            play["bass"] = "R---------------"
        if drums:
            play["drums"] = drums
        if flavor in ("break", "intro"):
            play["arp"] = "0121012101210121"
        elif flavor == "drop" and bi % 2 == 0:
            play["arp"] = "0.1.2.1.0.1.2.1."
        if bi in lead:
            play["lead"] = [lead[bi]]
        nxt = tr.flavors[bi + 1] if bi + 1 < len(tr.flavors) else "outro"
        if flavor == "break" and nxt == "drop":
            play["riser"] = [["C5"] + ["-"] * 15]
        key = f"b{bi}"
        sections[key] = core.Section(1, [chord], play, crash=crash)
        names.append(key)
    sections["tail"] = core.Section(2, [th.chord(prog[0])], {})
    names.append("tail")
    return core.Song(bpm=level.bpm, parts=parts, sections=sections, intro=names, loop=[], kit="punch",
                     room=1.6, gain=0.42)


class Track:
    """A level's soundtrack: rendered while it plays, kept for restarts."""

    AHEAD = 3  # chunks rendered beyond the one queued

    def __init__(self, level, tr, audio):
        self.audio = audio
        self.rate = audio.rate
        self.gen = core._Renderer(build_song(level, tr), self.rate, seed=int(level.id)).run()
        self.sounds: list = []     # one Sound per finished chunk, in order
        self.starts: list = []     # sample offset of each chunk
        self.length = 0
        self.done = False
        self.channel = None
        self.next = 0              # index of the next chunk to queue

    def _step(self) -> None:
        try:
            item = next(self.gen)
        except StopIteration:
            self.done = True
            return
        if item is not None:
            self.starts.append(self.length)
            self.sounds.append(self.audio.make_sound(item))
            self.length += len(item)

    def render_until(self, seconds: float) -> None:
        need = int(seconds * self.rate)
        while not self.done and self.length < need:
            self._step()

    def start(self, t: float, channel) -> bool:
        """Play from ``t`` seconds on ``channel`` (rendering the start now if needed)."""
        self.render_until(t + 1.0)
        i = int(t * self.rate)
        k = len(self.starts) - 1
        while k > 0 and self.starts[k] > i:
            k -= 1
        if k < 0 or i >= self.length:
            return False
        off = i - self.starts[k]
        first = self.sounds[k]
        if off:
            import pygame

            first = pygame.sndarray.make_sound(np.ascontiguousarray(pygame.sndarray.array(first)[off:]))
        self.audio.start(channel, first, volume=self.audio.music_volume)
        self.channel = channel
        self.next = k + 1
        return True

    def stop(self, fade_ms: int = 0) -> None:
        if self.channel is not None:
            self.audio.halt(self.channel, fade_ms)
        self.channel = None

    def update(self) -> None:
        if not self.done and len(self.sounds) - self.next < self.AHEAD:
            end = time.perf_counter() + (0.012 if len(self.sounds) <= self.next else 0.004)
            while not self.done and time.perf_counter() < end and len(self.sounds) - self.next < self.AHEAD:
                self._step()
        ch = self.channel
        if ch is not None and self.next < len(self.sounds) and ch.get_queue() is None and ch.get_busy():
            ch.queue(self.sounds[self.next])
            self.next += 1


def track(level, tr, audio) -> Track | None:
    """The (cached) soundtrack for ``level``, or None when audio is unavailable."""
    if core is None or not audio.enabled:
        return None
    key = (level.id, audio.rate)
    hit = _CACHE.pop(key, None)
    if hit is None:
        hit = Track(level, tr, audio)
    _CACHE[key] = hit
    while len(_CACHE) > _KEEP:
        _CACHE.pop(next(iter(_CACHE)))
    return hit


def clear() -> None:
    _CACHE.clear()
