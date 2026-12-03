"""Pulse Runner levels: beat-indexed charts, palettes and music settings.

A chart is a list of bars. Each bar is 16 characters (four per beat), and a token sits on the
beat where the player should *press*, so playing on the beat is always the perfect line.

    s S T   one, two, three spikes (jump)       g G   short / wide gap in the floor (jump)
    d       laser gate (slide)                  p     jump pad followed by a wall (run onto the pad)
    f       gravity portal (flips the lane)     .     nothing

Tokens that follow a flip are relative to the new lane, so a chart never has to spell out
ceiling versus floor.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .sim import HW, PX, UNIT, Hz, Track

GAP_SHORT, GAP_WIDE = 96.0, 124.0
GATE_W = 70.0
PAD_W = 56.0
WALL_W = 50.0
PAD_AIR = 1.5               # pad flight time in jump lengths
JUMP_H = 120.0

# minimum number of 16th slots between a token and the next one
MIN_AFTER = {"s": 4, "S": 4, "T": 4, "g": 4, "G": 4, "d": 3, "p": 8, "f": 6}

PHRASES = {
    "R": "................",
    # --- single hops
    "a": "........s.......",
    "b": "....s.......s...",
    "c": "s.......s.......",
    "d": "........S.......",
    "e": "....s...s...s...",
    "f": "....g.......s...",
    "g": "........G.......",
    "h": "s...s...S.......",
    "i": "s...g...s...s...",
    "j": "....s.......G...",
    # --- gates and pads
    "k": "....d.......s...",
    "l": "....d...s.......",
    "m": "s.......d.......",
    "n": "....s...d...s...",
    "o": "........p.......",
    "q": "....p...........",
    "r": "....d...d.......",
    "t": "d.......s...d...",
    "u": "....g...d.......",
    "v": "....p.......d...",
    # --- portals
    "F": "....f...........",
    "G": "........f.......",
    "w": "..........s.....",
    "x": ".......s.......s",
    "y": "............s...",
    "z": "......g.........",
    # --- dense
    "A": "s...s...s...s...",
    "B": "s...d...s...d...",
    "C": "s...s...g...s...",
    "D": "d...s...d...s...",
    "E": "s...S...s...S...",
    "H": "s...s...d...d...",
    "I": "s...G...s...s...",
    "J": "s...s...p.......",
    "K": "d...d...s...s...",
    "L": "S...s...S...s...",

}


@dataclass
class Part:
    flavor: str
    bars: str                    # phrase keys, one character per bar


@dataclass
class Level:
    id: str
    name: str
    blurb: str
    bpm: float
    speed: float
    diff: int
    palette: dict
    music: dict
    parts: list[Part] = field(default_factory=list)


def _p(top, bot, acc, acc2, sun, ground):
    return dict(top=top, bot=bot, acc=acc, acc2=acc2, sun=sun, ground=ground)


LEVELS: list[Level] = [
    Level("1", "First Light", "Spikes and gaps. Jump on every beat the lane asks for.", 110, 400, 1,
          _p((16, 22, 56), (58, 36, 96), (90, 230, 255), (255, 120, 190), (255, 170, 120), (14, 18, 42)),
          dict(root=45, scale=(0, 2, 3, 5, 7, 8, 10), prog=(0, 5, 3, 4), kick="four", hat="eighth", lead=0.7,
               bass=(0, 3, 6, 8, 11, 14), wave="soft"),
          [Part("intro", "Ra"), Part("verse", "bacbdabc"), Part("drop", "ebfaecgaefbc"),
           Part("break", "Ra"), Part("drop", "hefgcdba"), Part("outro", "R")]),
    Level("2", "Neon Alley", "Laser gates demand a slide. Pads launch you over walls.", 124, 440, 2,
          _p((12, 30, 40), (20, 70, 80), (110, 255, 190), (255, 210, 90), (255, 235, 150), (8, 24, 30)),
          dict(root=43, scale=(0, 2, 3, 5, 7, 9, 10), prog=(0, 3, 4, 3), kick="four", hat="sixteenth", lead=0.8,
               bass=(0, 2, 6, 8, 10, 14), wave="saw"),
          [Part("intro", "Rk"), Part("verse", "kloebmkq"), Part("drop", "nkmqlufkoekn"),
           Part("break", "Rl"), Part("drop", "tknvmoklb"), Part("drop", "ekqnuoml"), Part("outro", "R")]),
    Level("3", "Static Bloom", "Portals flip gravity. The ceiling is just another floor.", 136, 470, 3,
          _p((30, 14, 50), (86, 30, 90), (255, 110, 200), (120, 230, 255), (255, 140, 230), (22, 10, 36)),
          dict(root=41, scale=(0, 1, 3, 5, 7, 8, 10), prog=(0, 0, 5, 4), kick="four", hat="eighth", lead=0.9,
               bass=(0, 3, 4, 8, 11, 12), wave="saw"),
          [Part("intro", "Rb"), Part("verse", "bacdFwxyzGbdca"), Part("drop", "ebFlwyxzGejF"),
           Part("break", "Ra"), Part("drop", "kFwxyzGlnFwyxzG"), Part("drop", "eFnwxyzG"),
           Part("outro", "R")]),
    Level("4", "Overclock Drift", "Everything at once, and the tempo keeps climbing.", 148, 500, 4,
          _p((36, 20, 12), (96, 46, 24), (255, 170, 70), (110, 220, 255), (255, 210, 120), (26, 12, 8)),
          dict(root=40, scale=(0, 2, 3, 5, 7, 8, 11), prog=(0, 5, 3, 6), kick="four", hat="sixteenth", lead=1.0,
               bass=(0, 2, 3, 6, 8, 11, 14), wave="saw"),
          [Part("intro", "Rb"), Part("verse", "AbCkDlnI"), Part("drop", "AEBHIJvCKDLnH"),
           Part("break", "Rb"), Part("drop", "FwAxyzGBKwxFyzGDEHJ"), Part("drop", "ICAHKvBLEJDGIA"),
           Part("outro", "R")]),
    Level("5", "Zero Hour", "The final run. No rests, no mercy, no slack.", 160, 530, 5,
          _p((10, 10, 22), (40, 14, 54), (255, 70, 110), (90, 255, 220), (255, 90, 150), (8, 6, 16)),
          dict(root=38, scale=(0, 1, 4, 5, 7, 8, 11), prog=(0, 0, 3, 5), kick="four", hat="sixteenth", lead=1.0,
               bass=(0, 2, 3, 6, 7, 10, 11, 14), wave="saw"),
          [Part("intro", "Rb"), Part("verse", "AEBCDHKI"), Part("drop", "LAEBJHKDCIvBL"),
           Part("break", "Rb"), Part("drop", "FwAxyzGKBFwDxyzGHEJ"),            Part("drop", "FwLxyzGBFwKxyzGDEHJ"), Part("outro", "R")]),
]


def by_id(lid: str) -> Level | None:
    for lv in LEVELS:
        if lv.id == lid:
            return lv
    return None


def chart(level: Level) -> tuple[list[str], list[str]]:
    """Bars and per-bar music flavour."""
    bars, flavors = [], []
    for part in level.parts:
        for key in part.bars:
            bars.append(PHRASES[key])
            flavors.append(part.flavor)
    return bars, flavors


def build(level: Level) -> Track:
    tr = Track()
    tr.bpm = level.bpm
    tr.speed = level.speed
    tr.beat_s = 60.0 / level.bpm
    tr.bpx = tr.speed * tr.beat_s
    tr.air = max(0.31, min(0.50, 0.85 * tr.beat_s))
    tr.jump_h = JUMP_H
    tr.v0 = 4 * JUMP_H / tr.air
    tr.g = 8 * JUMP_H / (tr.air * tr.air)
    tr.vpad = tr.g * (PAD_AIR * tr.air) / 2
    bars, flavors = chart(level)
    tr.bars = len(bars)
    tr.flavors = flavors
    lane = 1
    spd = tr.speed
    for bi, bar in enumerate(bars):
        for k, ch in enumerate(bar):
            if ch == ".":
                continue
            beat = bi * 4 + k / 4.0
            t = beat * tr.beat_s
            px = t * spd
            mid = px + 0.5 * tr.air * spd
            if ch in "sST":
                n = "sST".index(ch) + 1
                x0 = mid - n * UNIT / 2
                for i in range(n):
                    tr.hazards.append(Hz("spike", x0 + i * UNIT, x0 + (i + 1) * UNIT, lane))
                tr.cues.append((t, "jump"))
            elif ch in "gG":
                w = GAP_SHORT if ch == "g" else GAP_WIDE
                tr.gaps.append(Hz("gap", mid - w / 2, mid + w / 2, lane))
                tr.cues.append((t, "jump"))
            elif ch == "d":
                c = px + 0.45 * tr.bpx
                tr.hazards.append(Hz("gate", c - GATE_W / 2, c + GATE_W / 2, lane))
                tr.cues.append((t, "slide"))
            elif ch == "p":
                tr.pads.append(Hz("pad", px, px + PAD_W, lane))
                c = px - HW + (tr.vpad / tr.g) * spd      # the wall sits under the apex of the pad arc
                tr.hazards.append(Hz("wall", c - WALL_W / 2, c + WALL_W / 2, lane))
            elif ch == "f":
                lane = -lane
                tr.portals.append((px, lane))
    tr.end_beat = tr.bars * 4 + 2.0
    tr.end_x = tr.end_beat * tr.bpx
    tr.finalize()
    return tr


def validate(level: Level) -> list[str]:
    """Spacing problems: tokens closer together than a human can react to."""
    problems = []
    bars, _ = chart(level)
    slots = []
    for bi, bar in enumerate(bars):
        if len(bar) != 16:
            problems.append(f"bar {bi} has {len(bar)} slots")
        for k, ch in enumerate(bar):
            if ch != ".":
                slots.append((bi * 16 + k, ch))
    if slots and slots[0][0] < 16:
        problems.append("first token before beat 4")
    for (a, ca), (b, _cb) in zip(slots, slots[1:], strict=False):
        if b - a < MIN_AFTER[ca]:
            problems.append(f"slot {a} '{ca}' then slot {b} is too close")
    return problems


def screen_x(x_world: float, t: float, speed: float) -> float:
    return PX + x_world - t * speed
