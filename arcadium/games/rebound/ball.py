"""The rubber ball: rolling, jumping, bouncing and floating.

Pure simulation with no drawing, stepped at a fixed rate by ``World`` so the
feel is identical at any frame rate. All speeds are pixels per second.
"""

from __future__ import annotations

import math

from ...core.tilemap import SOLID, WATER, Body

SIZE = 28                # collision box; the sprite is a little larger so it overlaps edges slightly
HALF = SIZE / 2
GRAV = 2200.0
MAX_FALL = 1050.0
RUN = 320.0
ACC_GROUND, TURN_GROUND, FRIC_GROUND = 2500.0, 4200.0, 1150.0
ACC_AIR, TURN_AIR, FRIC_AIR = 1750.0, 2300.0, 240.0
JUMP_V = 800.0           # about 3.6 tiles at full hold
JUMP_CUT = 430.0         # tapping the button gives roughly a one-tile hop
COYOTE = 0.1
BUFFER = 0.13
BOOST_K, BOOST_MAX, BOOST_MIN = 0.2, 130.0, 300.0   # held-jump bounce adds a share of the impact speed
REST, REST_MIN = 0.42, 360.0                         # passive rubber bounce
FAST_FALL = 1.7
WATER_SPEED = 0.58
SWIM_V, SURFACE_LEAP = 380.0, 720.0


def approach(v: float, target: float, step: float) -> float:
    if v < target:
        return min(v + step, target)
    return max(v - step, target)


def blocked(tm, x: float, y: float, w: float = SIZE, h: float = SIZE) -> bool:
    """True if a box at (x, y) overlaps a solid tile."""
    t = tm.tile
    for r in range(int(math.floor(y / t)), int(math.floor((y + h - 0.01) / t)) + 1):
        for c in range(int(math.floor(x / t)), int(math.floor((x + w - 0.01) / t)) + 1):
            if tm.kind_at(c, r) == SOLID:
                return True
    return False


def water_surface(tm, c: int, r: int) -> float:
    """World y of the top of the water column containing cell (c, r)."""
    while r > 0 and tm.kind_at(c, r - 1) == WATER:
        r -= 1
    return r * tm.tile


class Controls:
    """Input for one simulation step. ``jump_edge`` is consumed by the first step that sees it."""

    __slots__ = ("move", "jump_held", "jump_edge", "down")

    def __init__(self):
        self.move = 0.0
        self.jump_held = False
        self.jump_edge = False
        self.down = False


class Ball:
    def __init__(self, x: float, y: float):
        self.body = Body(x, y, SIZE, SIZE)
        self.vx = self.vy = 0.0
        self.on_ground = False
        self.in_water = False
        self.jumping = False
        self.coyote = 0.0
        self.jbuf = 0.0
        self.angle = 0.0
        self.facing = 1

    # ------------------------------------------------------------------ helpers
    @property
    def cx(self) -> float:
        return self.body.x + HALF

    @property
    def cy(self) -> float:
        return self.body.y + HALF

    def place(self, x: float, y: float) -> None:
        b = self.body
        b.x, b.y = x, y
        self.vx = self.vy = 0.0
        self.on_ground = False
        self.in_water = False
        self.jumping = False
        self.coyote = self.jbuf = 0.0

    # ------------------------------------------------------------------ step
    def step(self, tm, ctl: Controls, dt: float, ev: list) -> None:
        b = self.body
        c, r = tm.cell_at(self.cx, self.cy)
        in_water = tm.kind_at(c, r) == WATER
        if in_water != self.in_water:
            self.in_water = in_water
            ev.append(("splash", self.cx, self.cy, abs(self.vy), in_water))
            if in_water:
                self.vy *= 0.5
                self.jumping = False
        if ctl.jump_edge:
            ctl.jump_edge = False
            self.jbuf = BUFFER
        elif self.jbuf > 0:
            self.jbuf = max(0.0, self.jbuf - dt)
        self.coyote = max(0.0, self.coyote - dt)

        # ---- horizontal
        mv = ctl.move
        grounded = self.on_ground
        vmax = RUN * (WATER_SPEED if in_water else 1.0)
        if mv:
            self.facing = 1 if mv > 0 else -1
            target = mv * vmax
            if self.vx * mv < 0:
                acc = TURN_GROUND if grounded else TURN_AIR
            else:
                acc = ACC_GROUND if grounded else ACC_AIR
            if abs(self.vx) > vmax and self.vx * mv > 0:
                acc = 500.0  # keep momentum from springs and bounces instead of snapping to top speed
                target = self.vx
            self.vx = approach(self.vx, target, acc * dt)
        else:
            self.vx = approach(self.vx, 0.0, (FRIC_GROUND if grounded else FRIC_AIR) * dt)
        if in_water:
            self.vx *= math.exp(-1.1 * dt)

        # ---- vertical
        if in_water:
            surf_y = water_surface(tm, c, r)
            ay = max(-1500.0, min(1500.0, 55.0 * (surf_y + 7.0 - self.cy))) - 7.0 * self.vy
            if self.jbuf > 0:
                self.jbuf = 0.0
                if self.cy - surf_y < 18:
                    self.vy = -SURFACE_LEAP
                    ev.append(("leap", self.cx, self.cy))
                else:
                    self.vy = min(self.vy, -SWIM_V)
                    ev.append(("swim", self.cx, self.cy))
            elif ctl.jump_held:
                ay -= 900.0
            if ctl.down:
                ay = 1000.0 - 3.5 * self.vy  # hold down to dive; the float spring lets go
            self.vy = max(-640.0, min(420.0, self.vy + ay * dt))
        else:
            if self.jbuf > 0 and self.coyote > 0:
                self.vy = -JUMP_V
                self.jumping = True
                self.coyote = self.jbuf = 0.0
                ev.append(("jump", self.cx, b.y + SIZE, False))
            g = GRAV * (FAST_FALL if (ctl.down and self.vy > 0) else 1.0)
            self.vy = min(self.vy + g * dt, MAX_FALL)
            if self.jumping:
                if self.vy >= 0:
                    self.jumping = False
                elif not ctl.jump_held and self.vy < -JUMP_CUT:
                    self.vy = -JUMP_CUT
                    self.jumping = False

        # ---- move and resolve
        was_ground = self.on_ground
        vy_pre, vx_pre = self.vy, self.vx
        b.drop_through = ctl.down
        tm.move(b, self.vx * dt, self.vy * dt)
        self.angle += self.vx / HALF * dt
        self.on_ground = b.on_ground and vy_pre >= 0

        if b.hit_ceiling and vy_pre < 0:
            for dx in (4, -4, 8, -8, 12, -12):
                if not blocked(tm, b.x + dx, b.y - 4):
                    b.x += dx  # slip around a ledge corner instead of bonking it
                    break
            else:
                self.vy = 40.0
                self.jumping = False
                ev.append(("bonk", self.cx, b.y, abs(vy_pre)))
        if b.hit_left or b.hit_right:
            self._wall(tm, ctl, vx_pre, ev)

        if self.on_ground:
            self.coyote = COYOTE
            impact = vy_pre
            if not was_ground and impact > 120:
                ev.append(("land", self.cx, b.y + SIZE, impact))
            if not in_water and (self.jbuf > 0 or ctl.jump_held):
                boosted = impact > BOOST_MIN
                boost = min(impact * BOOST_K, BOOST_MAX) if boosted else 0.0
                self.vy = -(JUMP_V + boost)
                self.jumping = True
                self.jbuf = 0.0
                self.on_ground = False
                ev.append(("jump", self.cx, b.y + SIZE, boosted))
            elif impact > REST_MIN and not in_water:
                self.vy = -impact * REST
                self.on_ground = False
                ev.append(("bounce", self.cx, b.y + SIZE, impact))
            else:
                self.vy = 0.0

    def _wall(self, tm, ctl, vx_pre, ev):
        b = self.body
        d = 1 if b.hit_right else -1
        if ctl.move * d > 0 and self.vy > -120:
            # climb onto a block whose top is just above the ball's feet
            for up in (6, 12):
                if not blocked(tm, b.x + d * 2, b.y - up):
                    b.y -= up
                    b.x += d * 2
                    return
        if abs(vx_pre) > 230 and not self.on_ground:
            self.vx = -vx_pre * 0.4
            ev.append(("wall", self.cx, self.cy, abs(vx_pre)))
        else:
            self.vx = 0.0
            if abs(vx_pre) > 230:
                ev.append(("wall", self.cx, self.cy, abs(vx_pre)))
