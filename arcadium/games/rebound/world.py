"""Level state: the ball plus every entity, stepped at a fixed rate.

``World`` knows nothing about drawing or sound. It reports what happened as
tuples in ``events`` and the scene turns them into particles and audio.
"""

from __future__ import annotations

import math

import pygame

from ...core.tilemap import HAZARD, PLATFORM, SOLID
from .ball import HALF, SIZE, Ball, Controls
from .tiles import SPIKE_ZONES, T_WATER, TILE, spike_dir

STEP = 1 / 120
SPRING_V = 1090.0
MINE_SPEED = 84.0
MINE_R = 14.0
BALL_HIT_R = 11.5
RING_PICK = 24.0
GEM_PICK = 22.0
EXIT_PICK = 26.0


class Ring:
    __slots__ = ("x", "y", "got", "phase")

    def __init__(self, x, y):
        self.x, self.y, self.got, self.phase = x, y, False, (x * 0.013 + y * 0.007) % 1.0


class Gem:
    __slots__ = ("x", "y", "got", "phase", "hue")

    def __init__(self, x, y, hue):
        self.x, self.y, self.got, self.phase, self.hue = x, y, False, (x * 0.011) % 1.0, hue


class Checkpoint:
    __slots__ = ("x", "y", "lit", "t", "rect")

    def __init__(self, x, y, rect):
        self.x, self.y, self.lit, self.t, self.rect = x, y, False, 0.0, rect


class Spring:
    __slots__ = ("x", "y", "rect", "zone", "t", "cd")

    def __init__(self, rect):
        self.rect = rect
        self.x, self.y = rect.centerx, rect.bottom
        self.zone = pygame.Rect(rect.x + 4, rect.y + 17, rect.w - 8, rect.h - 17)
        self.t = 0.0   # compression animation, counts down
        self.cd = 0.0


class Mine:
    __slots__ = ("x", "y", "lo", "hi", "dir", "vertical", "rot", "speed", "home")

    def __init__(self, x, y, lo, hi, vertical):
        self.x, self.y = x, y
        self.home = (x, y)
        self.lo, self.hi, self.vertical = lo, hi, vertical
        self.dir = 1
        self.rot = 0.0
        self.speed = MINE_SPEED

    @property
    def moving(self) -> bool:
        return self.hi - self.lo > 1

    def update(self, dt):
        if not self.moving:
            self.rot += 1.2 * dt
            return
        d = self.speed * dt
        if self.vertical:
            self.y += self.dir * d
            if self.y >= self.hi:
                self.y, self.dir = self.hi, -1
            elif self.y <= self.lo:
                self.y, self.dir = self.lo, 1
        else:
            self.x += self.dir * d
            if self.x >= self.hi:
                self.x, self.dir = self.hi, -1
            elif self.x <= self.lo:
                self.x, self.dir = self.lo, 1
        self.rot += self.dir * d / 15.0


def _mine_range(tm, c, r, vertical):
    """Cells the mine can patrol: the run of empty cells it sits in, never off a ledge it started on."""
    def free(cc, rr):
        return tm.in_bounds(cc, rr) and tm.kind_at(cc, rr) not in (SOLID, HAZARD)

    if vertical:
        lo = hi = r
        while free(c, lo - 1) and r - lo < 40:
            lo -= 1
        while free(c, hi + 1) and hi - r < 40:
            hi += 1
        return lo, hi, False
    grounded = tm.kind_at(c, r + 1) in (SOLID, PLATFORM)

    def ok(cc):
        return free(cc, r) and (not grounded or tm.kind_at(cc, r + 1) in (SOLID, PLATFORM))

    lo = hi = c
    while ok(lo - 1) and c - lo < 60:
        lo -= 1
    while ok(hi + 1) and hi - c < 60:
        hi += 1
    return lo, hi, grounded


class World:
    def __init__(self, tm):
        self.tm = tm
        self.events: list = []
        self.time = 0.0
        self.rings: list[Ring] = []
        self.gems: list[Gem] = []
        self.checkpoints: list[Checkpoint] = []
        self.springs: list[Spring] = []
        self.mines: list[Mine] = []
        self.exit = None
        self.exit_rect = None
        for e in tm.entities:
            kind, c, r = e["type"], e["c"], e["r"]
            rect = tm.cell_rect(c, r)
            if kind in ("ring", "gem") and tm.get(c - 1, r) == T_WATER and tm.get(c + 1, r) == T_WATER:
                tm.set(c, r, T_WATER)   # a pickup floating in a pool should not leave a hole in the surface
            if kind == "ring":
                self.rings.append(Ring(*rect.center))
            elif kind == "gem":
                self.gems.append(Gem(*rect.center, (c * 3 + r) % 3))
            elif kind == "checkpoint":
                self.checkpoints.append(Checkpoint(rect.centerx, rect.bottom, rect))
            elif kind == "spring":
                self.springs.append(Spring(rect))
            elif kind in ("mine", "mine_v"):
                vertical = kind == "mine_v"
                lo, hi, grounded = _mine_range(tm, c, r, vertical)
                if vertical:
                    self.mines.append(Mine(rect.centerx, rect.centery, lo * TILE + TILE // 2, hi * TILE + TILE // 2, True))
                else:
                    y = rect.bottom - MINE_R - 1 if grounded else rect.centery
                    self.mines.append(Mine(rect.centerx, y, lo * TILE + TILE // 2, hi * TILE + TILE // 2, False))
            elif kind == "exit" and self.exit is None:
                self.exit = rect.center
                self.exit_rect = rect
        start = next((e for e in tm.entities if e["type"] == "start"), None)
        if start is None:
            start = {"c": 1, "r": max(0, tm.rows - 2)}
        sr = tm.cell_rect(start["c"], start["r"])
        self.spawn = (sr.centerx - HALF, sr.bottom - SIZE - 0.01)
        self.ball = Ball(*self.spawn)
        self.ctl = Controls()
        self.dead = False
        self.finished = False
        self.invuln = 0.0
        self.gate_open = not self.rings
        self.gate_t = 1.0 if self.gate_open else 0.0
        self.locked_cd = 0.0
        self.rings_left = len(self.rings)
        self.gems_got = 0

    # ------------------------------------------------------------------ queries
    @property
    def ball_rect(self) -> pygame.Rect:
        b = self.ball.body
        return pygame.Rect(int(b.x), int(b.y), SIZE, SIZE)

    def reset_pos(self):
        self.ball.place(*self.spawn)

    def respawn(self):
        self.ball.place(*self.spawn)
        self.dead = False
        self.invuln = 1.4

    # ------------------------------------------------------------------ step
    def step(self, ctl: Controls | None = None, dt: float = STEP) -> None:
        ctl = ctl or self.ctl
        self.time += dt
        for m in self.mines:
            m.update(dt)
        for sp in self.springs:
            if sp.t > 0:
                sp.t = max(0.0, sp.t - dt)
            if sp.cd > 0:
                sp.cd -= dt
        for cp in self.checkpoints:
            if cp.lit and cp.t < 1:
                cp.t = min(1.0, cp.t + dt * 3)
        if not self.gate_open:
            pass
        elif self.gate_t < 1:
            self.gate_t = min(1.0, self.gate_t + dt * 1.6)
        self.locked_cd = max(0.0, self.locked_cd - dt)
        if self.dead or self.finished:
            return
        self.invuln = max(0.0, self.invuln - dt)
        ball = self.ball
        ball.step(self.tm, ctl, dt, self.events)
        self._interact(ctl)

    def _kill(self, cause):
        if self.dead:
            return
        self.dead = True
        self.events.append(("die", cause, self.ball.cx, self.ball.cy))

    def _interact(self, ctl):
        ball = self.ball
        bx, by = ball.cx, ball.cy
        rect = self.ball_rect
        for rg in self.rings:
            if not rg.got and (rg.x - bx) ** 2 + (rg.y - by) ** 2 < RING_PICK ** 2:
                rg.got = True
                self.rings_left -= 1
                self.events.append(("ring", rg, len(self.rings) - self.rings_left))
                if self.rings_left == 0:
                    self.gate_open = True
                    self.events.append(("gate_open",))
        for g in self.gems:
            if not g.got and (g.x - bx) ** 2 + (g.y - by) ** 2 < GEM_PICK ** 2:
                g.got = True
                self.gems_got += 1
                self.events.append(("gem", g))
        for cp in self.checkpoints:
            if not cp.lit and cp.rect.inflate(10, 10).colliderect(rect):
                cp.lit = True
                self.spawn = (cp.rect.centerx - HALF, cp.rect.bottom - SIZE - 0.01)
                self.events.append(("checkpoint", cp))
        for sp in self.springs:
            if sp.cd <= 0 and sp.zone.colliderect(rect) and ball.vy >= -80:
                ball.vy = -SPRING_V - (90.0 if ctl.jump_held else 0.0)
                ball.jumping = False
                ball.on_ground = False
                ball.body.y = min(ball.body.y, sp.rect.bottom - SIZE - 8)
                sp.t, sp.cd = 0.3, 0.3
                self.events.append(("spring", sp))
        if self.exit is not None and (self.exit[0] - bx) ** 2 + (self.exit[1] - by) ** 2 < EXIT_PICK ** 2:
            if self.gate_open:
                self.finished = True
                self.events.append(("exit",))
                return
            if self.locked_cd <= 0:
                self.locked_cd = 1.5
                self.events.append(("locked",))
        if self.invuln > 0:
            return
        tm = self.tm
        small = rect.inflate(-6, -6)
        for c, r in tm.query(rect, HAZARD):
            zx, zy, zw, zh = SPIKE_ZONES[spike_dir(tm, c, r)]
            if small.colliderect((c * TILE + zx, r * TILE + zy, zw, zh)):
                self._kill("spikes")
                return
        lim = (MINE_R + BALL_HIT_R) ** 2
        for m in self.mines:
            if (m.x - bx) ** 2 + (m.y - by) ** 2 < lim:
                self._kill("mine")
                return
        if ball.body.y > tm.height + 80:
            self._kill("pit")

    # ------------------------------------------------------------------ helpers for the scene
    def drain(self) -> list:
        ev, self.events = self.events, []
        return ev

    def ground_below(self, x: float, y: float, limit: int = 7):
        """y of the first solid or platform top below (x, y), for the ball's shadow."""
        tm = self.tm
        c = int(math.floor(x / TILE))
        r = int(math.floor(y / TILE))
        for k in range(limit):
            if tm.kind_at(c, r + k) in (SOLID, PLATFORM):
                top = (r + k) * TILE
                if top >= y - 2:
                    return top
        return None
