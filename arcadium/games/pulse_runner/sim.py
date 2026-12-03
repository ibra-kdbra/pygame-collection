"""Pulse Runner physics. Everything is a pure function of music time, so audio and obstacles never drift.

The runner's world x is ``t * speed`` where ``t`` is the music clock. Heights are measured
from the surface the runner is currently standing on (floor or ceiling), which makes gravity
flips a simple change of frame.
"""

from __future__ import annotations

TOP, BOT = 150.0, 570.0          # ceiling and floor surfaces (screen y)
SPAN = BOT - TOP
PX = 300.0                       # screen x of the runner
HW = 14.0                        # half width of the hitbox
RUN_H, SLIDE_H = 40.0, 22.0      # hitbox heights standing and sliding
CLEAR = 30.0                     # gap under a gate: fits a slide, not a stand
SPIKE_H, SPIKE_INSET = 24.0, 11.0
WALL_H = 150.0
UNIT = 40.0                      # width of one spike
BUF, COYOTE = 0.13, 0.07         # jump buffer and ground grace, seconds
FALL_DEATH = -90.0


class Hz:
    """One obstacle in world pixels. ``lane`` is the surface it belongs to (+1 floor, -1 ceiling)."""

    __slots__ = ("kind", "x0", "x1", "lane")

    def __init__(self, kind: str, x0: float, x1: float, lane: int):
        self.kind, self.x0, self.x1, self.lane = kind, x0, x1, lane


class Track:
    """A built level: obstacle lists sorted by x plus the physics constants for its tempo."""

    def __init__(self):
        self.bpm = 120.0
        self.speed = 420.0
        self.beat_s = 0.5
        self.bpx = 210.0
        self.air = 0.45
        self.jump_h = 120.0
        self.g = 0.0
        self.v0 = 0.0
        self.vpad = 0.0
        self.hazards: list[Hz] = []      # spikes, walls, gates (lethal)
        self.gaps: list[Hz] = []
        self.pads: list[Hz] = []
        self.portals: list[tuple[float, int]] = []   # (x, lane after the flip)
        self.cues: list[tuple[float, str]] = []      # (time a press is ideal, "jump" | "slide")
        self.end_x = 0.0
        self.end_beat = 0.0
        self.bars = 0
        self.flavors: list[str] = []

    def finalize(self) -> None:
        self.hazards.sort(key=lambda h: h.x0)
        self.gaps.sort(key=lambda h: h.x0)
        self.pads.sort(key=lambda h: h.x0)
        self.portals.sort()
        self.cues.sort()

    def lane_at(self, x: float) -> int:
        lane = 1
        for px, new in self.portals:
            if px <= x:
                lane = new
        return lane


class Run:
    """The runner. ``step`` advances physics; ``events`` collects short strings for sound and juice."""

    def __init__(self, tr: Track, start_t: float = 0.0):
        self.tr = tr
        self.t = start_t
        x = start_t * tr.speed
        self.lane = tr.lane_at(x)
        self.h = 0.0
        self.vh = 0.0
        self.sliding = False
        self.grounded = True
        self.jumping = False
        self.cut = False
        self.buf = 0.0
        self.coyote = COYOTE
        self.alive = True
        self.won = False
        self.cause = ""
        self.pit = False           # fell through a gap and has not climbed out
        self.air_t = 0.0
        self.spin = 0.0            # visual only: rotation progress of the current jump
        self.events: list[str] = []
        self._pi = 0               # next portal
        while self._pi < len(tr.portals) and tr.portals[self._pi][0] <= x:
            self._pi += 1
        self._hi = 0
        self._used: set[int] = set()

    # ---------------------------------------------------------------- geometry
    @property
    def x(self) -> float:
        return self.t * self.tr.speed

    @property
    def height(self) -> float:
        return SLIDE_H if self.sliding else RUN_H

    def screen_rect(self) -> tuple[float, float]:
        """Top and bottom of the hitbox in screen y."""
        hh = self.height
        if self.lane > 0:
            bottom = BOT - self.h
            return bottom - hh, bottom
        top = TOP + self.h
        return top, top + hh

    def _supported(self, x: float) -> bool:
        for g in self.tr.gaps:
            if g.lane != self.lane or g.x1 < x - 80:
                continue
            if g.x0 > x + 80:
                break
            if g.x0 <= x - HW and x + HW <= g.x1:
                return False
        return True

    # ---------------------------------------------------------------- step
    def step(self, dt: float, jump_held: bool, slide_held: bool, pressed: bool = False) -> None:
        if not self.alive or self.won:
            return
        tr = self.tr
        if pressed:
            self.buf = BUF
        self.buf = max(0.0, self.buf - dt)
        self.t += dt
        x = self.t * tr.speed
        supported = self._supported(x)

        # ground contact
        was_grounded = self.grounded
        if self.h <= 0.0 and self.vh <= 0.0:
            if supported and not self.pit:
                self.h = 0.0
                self.vh = 0.0
                self.grounded = True
                self.jumping = False
                self.air_t = 0.0
                self.coyote = COYOTE
                if not was_grounded:
                    self.events.append("land")
            elif supported:
                self._die("pit")
                return
            else:
                self.grounded = False
                self.pit = True
        else:
            self.grounded = False
        if not self.grounded:
            self.coyote = max(0.0, self.coyote - dt)
            self.air_t += dt

        # jump
        if self.buf > 0.0 and (self.grounded or (self.coyote > 0.0 and not self.jumping and self.h > -14.0)):
            self.vh = tr.v0
            self.h = max(self.h, 0.001)
            self.grounded = False
            self.jumping = True
            self.cut = False
            self.buf = 0.0
            self.coyote = 0.0
            self.air_t = 0.0
            self.events.append("jump")
        self.sliding = self.grounded and slide_held

        # integrate
        if not self.grounded:
            grav = tr.g
            if slide_held and self.vh <= 0:
                grav *= 2.0                      # dive: hold slide while falling for a fast drop
            if self.jumping and not jump_held and not self.cut and self.vh > 0:
                self.vh *= 0.5
                self.cut = True
            self.vh -= grav * dt
            self.h += self.vh * dt
            if self.h <= 0.0 and self.vh < 0.0 and supported and not self.pit:
                self.h = 0.0
                self.vh = 0.0
                self.grounded = True
                self.jumping = False
                self.events.append("land")
            top_room = SPAN - self.height
            if self.h > top_room:
                self.h = top_room
                if self.vh > 0:
                    self.vh = 0.0
            if self.h < FALL_DEATH:
                self._die("fell")
                return

        # pads
        hw = HW
        for i, pad in enumerate(tr.pads):
            if pad.x0 > x + 60:
                break
            if i in self._used or pad.lane != self.lane or pad.x1 < x - 60:
                continue
            if x + hw > pad.x0 and x - hw < pad.x1 and self.h < 14.0 and self.h >= 0.0:
                self._used.add(i)
                self.vh = tr.vpad
                self.h = max(self.h, 0.5)
                self.grounded = False
                self.jumping = False
                self.cut = True
                self.events.append("pad")

        # portals
        while self._pi < len(tr.portals) and x >= tr.portals[self._pi][0]:
            self.lane = tr.portals[self._pi][1]
            self.h = SPAN - self.height - self.h
            self.vh = -self.vh
            self.grounded = False
            self.jumping = False
            self.cut = True
            self.pit = False
            self._pi += 1
            self.events.append("flip")

        # lethal obstacles
        top, bottom = self.screen_rect()
        hz = tr.hazards
        while self._hi < len(hz) and hz[self._hi].x1 < x - 80:
            self._hi += 1
        i = self._hi
        xa, xb = x - HW, x + HW
        while i < len(hz) and hz[i].x0 < x + 60:
            z = hz[i]
            i += 1
            if z.x1 < xa:
                continue
            if z.kind == "spike":
                if not (z.x0 + SPIKE_INSET < xb and z.x1 - SPIKE_INSET > xa):
                    continue
                if z.lane > 0:
                    y0, y1 = BOT - SPIKE_H, BOT
                else:
                    y0, y1 = TOP, TOP + SPIKE_H
            elif z.kind == "wall":
                if not (z.x0 < xb and z.x1 > xa):
                    continue
                y0, y1 = (BOT - WALL_H, BOT) if z.lane > 0 else (TOP, TOP + WALL_H)
            else:   # gate
                if not (z.x0 < xb and z.x1 > xa):
                    continue
                y0, y1 = (TOP, BOT - CLEAR) if z.lane > 0 else (TOP + CLEAR, BOT)
            if top < y1 - 1.0 and bottom > y0 + 1.0:
                self._die(z.kind)
                return

        if x >= tr.end_x:
            self.won = True
            self.events.append("win")

    def _die(self, cause: str) -> None:
        self.alive = False
        self.cause = cause
        self.events.append("die")
