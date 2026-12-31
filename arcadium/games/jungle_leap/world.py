"""Jungle Leap simulation: the explorer, enemies, platforms, pickups and the follow camera."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tilemap import HAZARD, LADDER, PLATFORM, SOLID, WATER, Body, Camera2D
from ...core.tween import approach, clamp, damp
from ...gfx import draw, theme
from . import art
from .defs import TILE

T = TILE

# ---- movement tuning (pixels and seconds) -------------------------------------------------------
RUN = 268.0
ACCEL = 2800.0
TURN_ACCEL = 5400.0
FRICTION = 3400.0
AIR_ACCEL = 2100.0
AIR_DRAG = 520.0
GRAV_UP = 2300.0
GRAV_DOWN = 3000.0
GRAV_CUT = 7200.0        # extra pull when the jump button is released early (short hop)
MAX_FALL = 920.0
JUMP_V = 880.0
COYOTE = 0.10
BUFFER = 0.12
SLIDE = 105.0
WALL_JUMP_X = 330.0
WALL_JUMP_Y = 800.0
WALL_LOCK = 0.16
CLIMB = 150.0
SWIM_SPEED = 135.0
STOMP_V = 660.0
INVULN = 1.6


class Ctl:
    """One frame of player intent, whatever device it came from."""

    __slots__ = ("move", "jump_pressed", "jump_held", "up_pressed", "up_held", "down_held")

    def __init__(self):
        self.move = 0.0
        self.jump_pressed = False
        self.jump_held = False
        self.up_pressed = False
        self.up_held = False
        self.down_held = False

    def any(self) -> bool:
        return bool(abs(self.move) > 0.2 or self.jump_pressed or self.jump_held or self.up_held or self.down_held)


# ---------------------------------------------------------------------------- moving parts


class Mover:
    """One-way wooden platform that glides between two points."""

    W, H = 2 * T, 16

    def __init__(self, c, r, vertical, limit_tiles):
        self.vertical = vertical
        self.x0 = c * T
        self.y0 = r * T + T - self.H
        self.span = limit_tiles * T
        self.x, self.y = float(self.x0), float(self.y0)
        self.dx = self.dy = 0.0
        self.period = max(2.6, 2 * self.span / 80.0 + 0.8)
        # neighbouring platforms in odd columns run half a cycle apart so chains of them are never in step
        self.phase = self.period * 0.5 if c % 2 else 0.0
        self.update(0.0)
        self.dx = self.dy = 0.0

    def update(self, t):
        k = (1 - math.cos((t + self.phase) / self.period * math.tau)) * 0.5 * self.span
        nx = self.x0 + (0 if self.vertical else k)
        ny = self.y0 - (k if self.vertical else 0)
        self.dx, self.dy = nx - self.x, ny - self.y
        self.x, self.y = nx, ny

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), self.W, self.H)


class Crumble:
    """Solid block that shakes when stood on, falls away, then grows back."""

    def __init__(self, c, r):
        self.x, self.y0 = c * T, r * T
        self.y = float(self.y0)
        self.state = "solid"       # solid | shaking | falling | gone
        self.timer = 0.0
        self.vy = 0.0

    @property
    def solid(self):
        return self.state in ("solid", "shaking")

    def touch(self, world):
        if self.state == "solid":
            self.state, self.timer = "shaking", 0.5
            world.sound("jl_crumble", 0.6)

    def update(self, dt, world):
        if self.state == "shaking":
            self.timer -= dt
            if self.timer <= 0:
                self.state, self.timer, self.vy = "falling", 0.7, 0.0
                world.puff(self.x + T / 2, self.y + T / 2, 8, spread=T / 2)
                world.sound("jl_crumble", 0.7, pitch=0.8)
        elif self.state == "falling":
            self.timer -= dt
            self.vy += 1800 * dt
            self.y += self.vy * dt
            if self.timer <= 0:
                self.state, self.timer = "gone", 2.4
        elif self.state == "gone":
            self.timer -= dt
            if self.timer <= 0 and not world.player_overlaps(pygame.Rect(self.x, self.y0, T, T)):
                self.state, self.y, self.timer = "solid", float(self.y0), 0.0
                world.puff(self.x + T / 2, self.y0 + T / 2, 6, spread=T / 2)

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), T, T)


class Pickup:
    __slots__ = ("kind", "x", "y", "taken", "phase", "var", "pull")

    def __init__(self, kind, x, y, var=0):
        self.kind, self.x, self.y, self.var = kind, x, y, var
        self.taken = False
        self.phase = random.random() * 6.28
        self.pull = False


class LampPost:
    def __init__(self, x, y):
        self.x, self.y = x, y      # midbottom
        self.lit = False
        self.flash = 0.0

    @property
    def rect(self):
        return pygame.Rect(int(self.x - 20), int(self.y - 84), 40, 84)


# ---------------------------------------------------------------------------- enemies


class Beetle:
    W, H = 30, 22
    SPEED = 58.0

    def __init__(self, world, x, y):
        self.b = Body(x - self.W / 2, y - self.H, self.W, self.H)
        self.dir = -1
        self.t = random.random() * 3
        self.dead = 0.0       # >0 while squashed
        self.gone = False
        self.world = world

    def update(self, dt):
        m = self.world.m
        b = self.b
        self.t += dt
        if self.dead:
            self.dead += dt
            self.gone = self.dead > 0.5
            return
        b.vy = min(b.vy + 2600 * dt, 900)
        b.vx = self.dir * self.SPEED
        m.move(b, b.vx * dt, b.vy * dt)
        if b.on_ground:
            b.vy = 0
            ahead_x = b.x + (b.w + 4 if self.dir > 0 else -4)
            c, r = m.cell_at(ahead_x, b.y + b.h + 4)
            k = m.kind_at(c, r)
            if k not in (SOLID, PLATFORM) or m.kind_at(c, r - 1) in (HAZARD,):
                self.dir = -self.dir
        if b.hit_left or b.hit_right:
            self.dir = -self.dir
            b.x += self.dir * 1.5
        if b.y > m.height + 120:
            self.gone = True

    @property
    def rect(self):
        return pygame.Rect(int(self.b.x + 1), int(self.b.y), int(self.b.w - 2), int(self.b.h))

    def draw(self, surf, ox, oy, th):
        k = int(self.t * 7) % 4
        img = art.beetle_frame(th, k, self.dead > 0)
        if self.dir < 0:
            img = pygame.transform.flip(img, True, False)
        r = img.get_rect(midbottom=(int(self.b.x + self.b.w / 2) + ox, int(self.b.y + self.b.h) + 3 + oy))
        surf.blit(img, r)


class Frog:
    W, H = 28, 24

    def __init__(self, world, x, y):
        self.b = Body(x - self.W / 2, y - self.H, self.W, self.H)
        self.world = world
        self.state = "idle"
        self.timer = random.uniform(0.5, 1.4)
        self.dir = random.choice((-1, 1))
        self.dead = 0.0
        self.gone = False
        self.t = 0.0

    def _landing_ok(self, d):
        m = self.world.m
        x = self.b.x + self.b.w / 2 + d * 118
        c = int(x // T)
        r0 = int((self.b.y + self.b.h) // T)
        for r in range(r0, r0 + 6):
            k = m.kind_at(c, r)
            if k in (SOLID, PLATFORM):
                return True
            if k == HAZARD:
                return False
        return False

    def update(self, dt):
        m = self.world.m
        b = self.b
        self.t += dt
        if self.dead:
            self.dead += dt
            self.gone = self.dead > 0.5
            return
        b.vy = min(b.vy + 2300 * dt, 900)
        if self.state == "idle":
            b.vx = 0
            self.timer -= dt
            if self.timer <= 0:
                self.state, self.timer = "crouch", 0.24
                p = self.world.player.b
                near = abs(p.x - b.x) < 380 and abs(p.y - b.y) < 220
                self.dir = (1 if p.x > b.x else -1) if near else self.dir
                if not self._landing_ok(self.dir):
                    self.dir = -self.dir
        elif self.state == "crouch":
            self.timer -= dt
            if self.timer <= 0:
                ok = self._landing_ok(self.dir)
                b.vx = self.dir * 150 if ok else 0
                b.vy = -580
                self.state = "air"
        m.move(b, b.vx * dt, b.vy * dt)
        if b.on_ground:
            b.vy = 0
            if self.state == "air":
                self.state, self.timer = "idle", random.uniform(0.9, 1.7)
                b.vx = 0
        elif b.hit_left or b.hit_right:
            b.vx = 0
        if b.y > m.height + 120:
            self.gone = True

    @property
    def rect(self):
        return pygame.Rect(int(self.b.x + 1), int(self.b.y), int(self.b.w - 2), int(self.b.h))

    def draw(self, surf, ox, oy, th):
        if self.dead:
            img = art.frog_frame(th, "crouch")
            img = pygame.transform.scale(img, (img.get_width(), max(4, int(img.get_height() * 0.35))))
        else:
            state = self.state if self.state != "air" else ("air" if self.b.vy < 0 else "fall")
            img = art.frog_frame(th, state)
        if self.dir < 0:
            img = pygame.transform.flip(img, True, False)
        r = img.get_rect(midbottom=(int(self.b.x + self.b.w / 2) + ox, int(self.b.y + self.b.h) + 2 + oy))
        surf.blit(img, r)


# ---------------------------------------------------------------------------- the explorer


class Player:
    W, H = 24, 34

    def __init__(self, world, x, y):
        self.w = world
        self.b = Body(x - self.W / 2, y - self.H, self.W, self.H)
        self.facing = 1
        self.coyote = 0.0
        self.buffer = 0.0
        self.wall_dir = 0
        self.wall_coyote = 0.0
        self.wall_mem = 0
        self.wall_lock = 0.0
        self.jumping = False
        self.climbing = False
        self.climb_x = 0.0
        self.climb_off = 0.0
        self.no_grab = 0.0
        self.drop_t = 0.0
        self.ride: Mover | None = None
        self.on_crumble = None
        self.in_water = False
        self.sliding = False
        self.was_grounded = False
        self.hurt_t = 0.0
        self.invuln = 0.0
        self.hearts = 3
        self.dead = False
        self.dead_t = 0.0
        self.exiting = False
        self.exit_t = 0.0
        self.exit_target = (0.0, 0.0)
        self.sx = self.sy = 1.0
        self.t = 0.0
        self.run_phase = 0.0
        self.step_dust = 0.0
        self.turn_cd = 0.0
        self.wall_dust = 0.0
        self.anim = "idle"
        self.air_time = 0.0
        self.last_safe = (x, y)

    # -- helpers --------------------------------------------------------------------------------
    @property
    def cx(self):
        return self.b.x + self.b.w / 2

    @property
    def rect(self):
        return self.b.rect

    def _kind(self, x, y):
        c, r = self.w.m.cell_at(x, y)
        return self.w.m.kind_at(c, r)

    def _ladder_col(self, extra_below=0):
        """Column of a vine overlapping the body (or just below the feet), else None."""
        m, b = self.w.m, self.b
        c = int((b.x + b.w / 2) // T)
        r0 = int((b.y + 4) // T)
        r1 = int((b.y + b.h - 4 + extra_below) // T)
        for r in range(r0, r1 + 1):
            if m.kind_at(c, r) == LADDER:
                return c
        return None

    def _probe_wall(self):
        m, b = self.w.m, self.b
        rows = range(int((b.y + 4) // T), int((b.y + b.h - 4) // T) + 1)
        left = int((b.x - 1.5) // T)
        right = int((b.x + b.w + 1.5) // T)
        if any(m.kind_at(left, r) == SOLID for r in rows):
            return -1
        if any(m.kind_at(right, r) == SOLID for r in rows):
            return 1
        return 0

    def _on_oneway(self):
        if self.ride is not None:
            return True
        m, b = self.w.m, self.b
        r = int((b.y + b.h + 2) // T)
        for c in range(int(b.x // T), int((b.x + b.w - 0.01) // T) + 1):
            if m.kind_at(c, r) == PLATFORM:
                return True
        return False

    # -- state changes --------------------------------------------------------------------------
    def jump(self, power=1.0):
        b = self.b
        b.vy = -JUMP_V * power
        self.jumping = True
        self.coyote = 0.0
        self.buffer = 0.0
        self.ride = None
        self.sx, self.sy = 0.82, 1.22
        self.w.puff(self.cx, b.y + b.h, 4, spread=6)
        self.w.sound("jump", 0.55)

    def bounce(self, power):
        self.b.vy = -power
        self.jumping = True
        self.sx, self.sy = 0.85, 1.2
        self.ride = None

    def spawn_at(self, x, y):
        b = self.b
        b.x, b.y = x - b.w / 2, y - b.h
        b.vx = b.vy = 0.0
        self.climbing = False
        self.ride = None
        self.jumping = False
        self.dead = False
        self.invuln = 1.4
        self.hurt_t = 0.0
        self.sx = self.sy = 1.0

    def hurt(self, from_x, dmg=1):
        if self.invuln > 0 or self.dead or self.exiting:
            return False
        w = self.w
        self.hearts -= dmg
        w.hits += 1
        self.invuln = INVULN
        self.hurt_t = 0.3
        self.climbing = False
        self.ride = None
        self.jumping = False
        d = 1 if self.cx >= from_x else -1
        self.b.vx = d * 300
        self.b.vy = -430
        self.sx, self.sy = 1.2, 0.85
        w.on_hurt(self)
        if self.hearts <= 0:
            self.die()
        return True

    def die(self):
        self.dead = True
        self.dead_t = 0.0
        self.b.vx = 0
        self.b.vy = -640
        self.climbing = False
        self.w.on_death(self)

    def enter_goal(self, goal_x, goal_y):
        self.exiting = True
        self.exit_t = 0.0
        self.exit_target = (goal_x, goal_y)
        self.climbing = False
        self.b.vx = self.b.vy = 0.0

    # -- per-frame update -----------------------------------------------------------------------
    def update(self, dt, ctl):
        w = self.w
        self.t += dt
        self.invuln = max(0.0, self.invuln - dt)
        self.hurt_t = max(0.0, self.hurt_t - dt)
        self.coyote -= dt
        self.buffer -= dt
        self.wall_coyote -= dt
        self.wall_lock -= dt
        self.no_grab -= dt
        self.drop_t -= dt
        self.turn_cd -= dt
        self.sx = damp(self.sx, 1.0, 16, dt)
        self.sy = damp(self.sy, 1.0, 16, dt)
        if self.dead:
            self.dead_t += dt
            self.b.vy += 2200 * dt
            self.b.y += self.b.vy * dt
            self.b.x += self.b.vx * dt
            return
        if self.exiting:
            self._update_exit(dt)
            return
        if ctl.jump_pressed or (ctl.up_pressed and self._ladder_col() is None and not self.climbing):
            self.buffer = BUFFER
        if self.ride is not None:
            mv = self.ride
            b = self.b
            if b.x + b.w - 2 > mv.x and b.x + 2 < mv.x + mv.W and abs(b.y + b.h - mv.y) < 8:
                w.m.move(b, mv.dx, mv.dy)
                if mv.dy:
                    b.y = mv.y - b.h
            else:
                self.ride = None
        steps = max(1, math.ceil(dt * 90))
        h = dt / steps
        for _ in range(steps):
            self._step(h, ctl)
        self._finish(dt, ctl)

    def _update_exit(self, dt):
        self.exit_t += dt
        tx, ty = self.exit_target
        k = min(1.0, self.exit_t / 0.9)
        b = self.b
        b.x += (tx - b.w / 2 - b.x) * min(1.0, 6 * dt)
        b.y += (ty - b.h - b.y) * min(1.0, 4 * dt)
        self.sx = self.sy = max(0.05, 1.0 - k * k)

    def _step(self, h, ctl):
        w, b = self.w, self.b
        # water detection uses the chest so wading at the shore does not count as swimming
        in_water = self._kind(b.x + b.w / 2, b.y + b.h * 0.55) == WATER
        if in_water != self.in_water:
            self.in_water = in_water
            w.splash(self.cx, b.y + b.h * (0.5 if in_water else 0.4), abs(b.vy))
            if in_water:
                b.vy *= 0.4
                self.jumping = False
        if self.climbing:
            self._climb_step(h, ctl)
            return
        if self.no_grab <= 0 and self.hurt_t <= 0 and (ctl.up_held or ctl.down_held) and self._try_grab(ctl):
            self._climb_step(h, ctl)
            return

        # --- horizontal control
        locked = self.wall_lock > 0 or self.hurt_t > 0
        move = ctl.move
        if not locked:
            top = SWIM_SPEED if in_water else RUN
            target = move * top
            if b.on_ground:
                if move == 0:
                    rate = FRICTION
                elif b.vx * move < 0:
                    rate = TURN_ACCEL
                    if self.turn_cd <= 0 and abs(b.vx) > 140:
                        self.turn_cd = 0.25
                        w.puff(self.cx, b.y + b.h, 4, spread=4, direction=-1 if b.vx > 0 else 1)
                else:
                    rate = ACCEL
            else:
                rate = (1500 if in_water else AIR_ACCEL) if move else (1200 if in_water else AIR_DRAG)
            b.vx = approach(b.vx, target, rate * h)
            if abs(move) > 0.2:
                self.facing = 1 if move > 0 else -1

        # --- walls
        wall = self._probe_wall() if not b.on_ground and not in_water else 0
        self.wall_dir = wall
        if wall:
            self.wall_coyote = 0.1
            self.wall_mem = wall
        self.sliding = bool(wall) and b.vy > 0 and move * wall > 0.2 and not locked

        # --- jumping
        if self.buffer > 0:
            if in_water:
                surface = self._kind(b.x + b.w / 2, b.y - 8) != WATER
                b.vy = -760 if surface else -340
                self.buffer = 0
                self.jumping = surface
                w.sound("splash", 0.3, pitch=1.4)
            elif b.on_ground or self.coyote > 0:
                if ctl.down_held and self._on_oneway() and b.on_ground:
                    self.drop_t = 0.28
                    self.buffer = 0
                    self.ride = None
                    b.vy = 80
                    b.y += 2
                else:
                    self.jump()
            elif self.wall_coyote > 0 and self.wall_mem:
                d = -self.wall_mem
                b.vx = d * WALL_JUMP_X
                b.vy = -WALL_JUMP_Y
                self.facing = d
                self.wall_lock = WALL_LOCK
                self.jumping = True
                self.buffer = 0
                self.wall_coyote = 0
                self.sx, self.sy = 0.85, 1.2
                w.puff(self.cx - self.wall_mem * 8, b.y + b.h * 0.6, 5, spread=5)
                w.sound("jump", 0.5, pitch=1.2)

        # --- vertical
        if in_water:
            b.vy += 520 * h
            b.vy = min(b.vy, 95.0)
            if ctl.up_held:
                b.vy = max(b.vy - 1500 * h, -175.0)
            elif ctl.down_held:
                b.vy = min(b.vy + 900 * h, 170.0)
            if b.vy < -200:
                b.vy = approach(b.vy, -200, 2000 * h)
        else:
            if b.vy < 0:
                g = GRAV_UP
                if self.jumping and not ctl.jump_held and not ctl.up_held:
                    g = GRAV_CUT
                elif self.jumping and abs(b.vy) < 150:
                    g = GRAV_UP * 0.6
            else:
                g = GRAV_DOWN
            b.vy = min(b.vy + g * h, MAX_FALL)
            if self.sliding:
                b.vy = min(b.vy, SLIDE)

        # --- move and collide
        prev_vy = b.vy
        b.drop_through = self.drop_t > 0
        w.m.move(b, b.vx * h, 0)
        hl, hr = b.hit_left, b.hit_right
        self._dyn_x(b.vx * h)
        w.m.move(b, 0, b.vy * h)
        self._dyn_y(b.vy * h, prev_bottom=b.y + b.h - b.vy * h)
        b.hit_left, b.hit_right = b.hit_left or hl, b.hit_right or hr
        if b.hit_left and b.vx < 0 or b.hit_right and b.vx > 0:
            b.vx = 0
        if b.hit_ceiling and b.vy < 0:
            b.vy = 0
            self.jumping = False
        if b.on_ground:
            if b.vy > 0:
                b.vy = 0
            if not self.was_grounded and prev_vy > 220:
                amt = min(1.0, prev_vy / 800)
                self.sx, self.sy = 1 + 0.28 * amt, 1 - 0.26 * amt
                w.puff(self.cx, b.y + b.h, 4 + int(5 * amt), spread=8)
                w.sound("land", 0.25 + 0.4 * amt)
            self.coyote = COYOTE
            self.jumping = False
            if self.ride is None and not self.on_crumble:
                self.last_safe = (self.cx, b.y + b.h)
        self.was_grounded = b.on_ground
        if self.on_crumble is not None:
            self.on_crumble.touch(w)
            self.on_crumble = None

    # -- dynamic solids (moving platforms and crumbling blocks) ----------------------------------
    def _dyn_x(self, dx):
        b = self.b
        if not dx:
            return
        rect = b.rect
        for cr in self.w.crumbles:
            if cr.solid and rect.colliderect(cr.rect):
                r = cr.rect
                if dx > 0:
                    b.x = r.left - b.w
                    b.hit_right = True
                else:
                    b.x = r.right
                    b.hit_left = True
                rect = b.rect

    def _dyn_y(self, dy, prev_bottom):
        b = self.b
        rect = b.rect
        for cr in self.w.crumbles:
            if cr.solid and rect.colliderect(cr.rect):
                r = cr.rect
                if dy >= 0:
                    b.y = r.top - b.h
                    b.on_ground = True
                    self.on_crumble = cr
                else:
                    b.y = r.bottom
                    b.hit_ceiling = True
                rect = b.rect
        if dy >= 0 and self.drop_t <= 0:
            for mv in self.w.movers:
                tol = 6 + abs(mv.dy)
                if (b.x + b.w - 2 > mv.x and b.x + 2 < mv.x + mv.W and prev_bottom <= mv.y + tol
                        and b.y + b.h >= mv.y):
                    b.y = mv.y - b.h
                    b.on_ground = True
                    self.ride = mv
                    return
        if dy < 0 and self.ride is not None:
            self.ride = None
        if b.on_ground and self.ride is not None:
            mv = self.ride
            if not (b.x + b.w - 2 > mv.x and b.x + 2 < mv.x + mv.W and abs(b.y + b.h - mv.y) < 3):
                self.ride = None

    # -- vines ----------------------------------------------------------------------------------
    def _try_grab(self, ctl):
        b = self.b
        col = self._ladder_col(extra_below=6 if (ctl.down_held and b.on_ground) else 0)
        if col is None:
            return False
        self.climbing = True
        self.climb_x = col * T + T / 2
        self.climb_off = 0.0
        b.vx = 0
        b.vy = 0
        self.jumping = False
        self.ride = None
        if ctl.down_held and b.on_ground:
            self.drop_t = 0.2
            b.y += 2
        return True

    def _climb_step(self, h, ctl):
        w, b = self.w, self.b
        vy = (ctl.down_held - ctl.up_held) * CLIMB
        if ctl.jump_pressed or (self.buffer > 0 and not ctl.up_held):
            self.buffer = 0
            self.climbing = False
            self.no_grab = 0.3
            b.vy = -JUMP_V * 0.78
            b.vx = ctl.move * 230
            self.jumping = True
            if ctl.move:
                self.facing = 1 if ctl.move > 0 else -1
            w.sound("jump", 0.4, pitch=1.1)
            return
        if abs(ctl.move) > 0.5 and vy == 0:
            self.climb_off += h
            if self.climb_off > 0.14:
                self.climbing = False
                self.no_grab = 0.25
                b.vx = ctl.move * 140
                self.facing = 1 if ctl.move > 0 else -1
                return
        else:
            self.climb_off = 0.0
        target_x = self.climb_x - b.w / 2
        b.x += (target_x - b.x) * min(1.0, 20 * h)
        b.vy = vy
        b.drop_through = self.drop_t > 0
        w.m.move(b, 0, vy * h)
        self.run_phase += abs(vy) * h * 0.06
        if b.on_ground and vy > 0:
            self.climbing = False
            self.no_grab = 0.2
            return
        if self._ladder_col() is None:
            self.climbing = False
            self.no_grab = 0.2
            if vy < 0:
                b.vy = -520
                self.jumping = False
                self.sx, self.sy = 0.9, 1.12

    # -- end of frame ---------------------------------------------------------------------------
    def _finish(self, dt, ctl):
        b = self.b
        if not self.climbing:
            self.run_phase += abs(b.vx) * dt * 0.09 if b.on_ground else 0.0
        if b.on_ground and abs(b.vx) > 200 and not self.in_water:
            self.step_dust -= dt
            if self.step_dust <= 0:
                self.step_dust = 0.17
                self.w.puff(self.cx - self.facing * 6, b.y + b.h, 1, spread=2, direction=-self.facing, small=True)
        if self.sliding:
            self.wall_dust -= dt
            if self.wall_dust <= 0:
                self.wall_dust = 0.07
                self.w.puff(self.cx + self.wall_dir * 9, b.y + b.h * 0.4, 1, spread=2, small=True)
        if self.hurt_t > 0:
            self.anim = "hurt"
        elif self.climbing:
            self.anim = "climb"
        elif self.in_water:
            self.anim = "swim"
        elif self.sliding or (self.wall_dir and not b.on_ground and ctl.move * self.wall_dir > 0.2):
            self.anim = "wall"
            self.facing = self.wall_dir
        elif not b.on_ground:
            self.anim = "air"
        elif abs(b.vx) > 25 and abs(ctl.move) > 0.1:
            self.anim = "run"
        else:
            self.anim = "idle"

    # -- drawing --------------------------------------------------------------------------------
    def draw(self, surf, ox, oy):
        if self.invuln > 0 and not self.dead and self.hurt_t <= 0 and int(self.t * 16) % 2 == 0:
            return
        b = self.b
        a = self.anim
        if self.dead:
            a = "hurt"
        if a == "idle":
            img = art.explorer_frame("idle", int(self.t * 2.6) % 4)
        elif a == "run":
            img = art.explorer_frame("run", int(self.run_phase) % 8)
        elif a == "air":
            img = art.explorer_frame("jump" if b.vy < -40 else "fall")
        elif a == "climb":
            img = art.explorer_frame("climb", int(self.run_phase) % 2)
        elif a == "swim":
            img = art.explorer_frame("swim", int(self.t * 7) % 4)
        else:
            img = art.explorer_frame(a)
        if self.facing < 0:
            img = pygame.transform.flip(img, True, False)
        sx, sy = self.sx, self.sy
        if self.exiting:
            img = pygame.transform.rotate(img, self.exit_t * 540)
            sx = sy = self.sx
        if abs(sx - 1) > 0.02 or abs(sy - 1) > 0.02:
            img = pygame.transform.scale(img, (max(2, int(img.get_width() * sx)), max(2, int(img.get_height() * sy))))
        fx, fy = art.FEET
        px = b.x + b.w / 2 + ox
        py = b.y + b.h + oy + (3 if self.anim != "swim" else 6)
        if self.exiting:
            surf.blit(img, img.get_rect(center=(int(px), int(py - 20))))
            return
        if self.facing < 0:
            fx = art.FRAME_W - fx
        # feet sit a few pixels below the hitbox so boots visually touch the ground
        surf.blit(img, (int(px - fx * sx), int(py - fy * sy)))


# ---------------------------------------------------------------------------- camera


class FollowCam(Camera2D):
    """Look-ahead camera with a vertical dead zone: it only climbs or drops when the player leaves the band."""

    def __init__(self, view, world):
        super().__init__(view, world)
        self.lead = 0.0
        self.fy = None

    def snap_to(self, x, y):
        self.fy = y
        self.lead = 0.0
        self.snap(x, y - 70)

    def track(self, p: Player, dt):
        cy = p.b.y + p.b.h / 2
        if self.fy is None:
            self.fy = cy
        top, bot = self.fy - 70, self.fy + 60
        if cy < top:
            self.fy = cy + 70
        elif cy > bot:
            self.fy = cy - 60
        if p.b.on_ground or p.climbing:
            self.fy += (cy - self.fy) * min(1.0, 1.6 * dt)
        goal_lead = p.facing * 110 * min(1.0, abs(p.b.vx) / 200) if not p.climbing else 0.0
        self.lead += (goal_lead - self.lead) * (1 - math.exp(-2.4 * dt))
        look = clamp((p.b.vy - 380) * 0.16, 0, 90) if p.b.vy > 380 else 0.0
        gx, gy = self._clamp(p.cx + self.lead - self.vw / 2, self.fy - 70 + look - self.vh / 2)
        self.x += (gx - self.x) * (1 - math.exp(-7.0 * dt))
        self.y += (gy - self.y) * (1 - math.exp(-5.5 * dt))


# ---------------------------------------------------------------------------- world


class World:
    """One running level: owns the entities and advances them."""

    def __init__(self, scene, tmap, theme_name="canopy"):
        self.scene = scene
        self.m = tmap
        self.theme = theme_name
        self.time = 0.0
        self.hits = 0
        self.finished = False
        self.failed = False
        self.movers: list[Mover] = []
        self.crumbles: list[Crumble] = []
        self.pickups: list[Pickup] = []
        self.posts: list[LampPost] = []
        self.enemies: list = []
        self.goal = None
        self.start = (T * 2, T * 2)
        self.fruit_total = 0
        self.fruit = 0
        self.gem_total = 0
        self.gem_found = False
        self.combo_t = 0.0
        self.combo = 0
        self.check = None
        self.banner = None
        self.ctl = Ctl()
        self.goal_t = 0.0
        self._build()
        self.player = Player(self, *self.start)
        self.cam = FollowCam((WIDTH, HEIGHT), (tmap.width, tmap.height))
        self.cam.snap_to(self.player.cx, self.player.b.y + self.player.b.h / 2)
        self.bg = art.Background(theme_name, tmap.height, seed=tmap.cols * 31 + tmap.rows)
        self._water = self._water_bodies()
        self.player.last_safe = self.start
        self.shadow = draw.cached(("jl-shadow",), lambda: _shadow())

    # -- construction ---------------------------------------------------------------------------
    def _free_run(self, c, r, limit):
        """Tiles a two-wide platform can slide right from (c, r) before its leading edge meets a wall."""
        m = self.m
        n = 0
        while n < limit and c + n + 2 < m.cols and m.kind_at(c + n + 2, r) != SOLID:
            n += 1
        return n

    def _build(self):
        m = self.m
        for e in m.entities:
            kind, c, r = e["type"], e["c"], e["r"]
            x, y = m.entity_pos(e)
            if kind == "start":
                self.start = (x, y)
            elif kind == "goal":
                self.goal = (x, y)
            elif kind == "fruit":
                self.pickups.append(Pickup("fruit", x, y - T / 2, (c * 3 + r) % 3))
                self.fruit_total += 1
            elif kind == "gem":
                self.pickups.append(Pickup("gem", x, y - T / 2))
                self.gem_total += 1
            elif kind == "heart":
                self.pickups.append(Pickup("heart", x, y - T / 2))
            elif kind == "checkpoint":
                self.posts.append(LampPost(x, y))
            elif kind == "beetle":
                self.enemies.append(Beetle(self, x, y))
            elif kind == "frog":
                self.enemies.append(Frog(self, x, y))
            elif kind == "mover_h":
                n = self._free_run(c, r, 5) or 3
                self.movers.append(Mover(c, r, False, n))
            elif kind == "mover_v":
                n = self._free_run_v(c, r, 5) or 3
                self.movers.append(Mover(c, r, True, n))
            elif kind == "crumble":
                self.crumbles.append(Crumble(c, r))
        if self.goal is None:
            self.goal = (m.width - T * 2, m.height - T * 2)
        m.front_water = True
        m.invalidate()

    def _free_run_v(self, c, r, limit):
        m = self.m
        n = 0
        while n < limit:
            rr = r - (n + 1)
            if rr < 0 or m.kind_at(c, rr) == SOLID or m.kind_at(c + 1, rr) == SOLID:
                break
            n += 1
        return n

    def _water_bodies(self):
        m = self.m
        runs = []
        for r in range(m.rows):
            c = 0
            while c < m.cols:
                if m.get(c, r) == 6:
                    c0 = c
                    while c < m.cols and m.get(c, r) == 6:
                        c += 1
                    runs.append([c0, c, r, r + 1])
                else:
                    c += 1
        merged = []
        for run in runs:
            for other in merged:
                if other[0] == run[0] and other[1] == run[1] and other[3] == run[2]:
                    other[3] = run[3]
                    break
            else:
                merged.append(run)
        return [pygame.Rect(c0 * T, r0 * T, (c1 - c0) * T, (r1 - r0) * T) for c0, c1, r0, r1 in merged]

    # -- services for the player and enemies ------------------------------------------------------
    def sound(self, name, vol=1.0, pitch=1.0):
        self.scene.audio.play(name, vol, pitch, cooldown=0.04)

    def puff(self, x, y, n, spread=6, direction=0, small=False):
        p = art.pal(self.theme)
        col = _dust(p)
        a = (200, 340) if not direction else ((-35, 10) if direction > 0 else (170, 215))
        size = (1.6, 3.0) if small else (2.5, 5.2)
        self.scene.particles.emit(x, y - 1, n, col, speed=(25, 85), angle=a, life=(0.25, 0.5), size=size, gravity=-60,
                                  drag=3.0, spread=spread)

    def splash(self, x, y, speed):
        if speed < 60:
            return
        n = int(6 + min(10, speed / 60))
        p = art.pal(self.theme)
        self.scene.particles.emit(x, y, n, p["water_light"], speed=(60, 220), angle=(215, 325), life=(0.3, 0.7),
                                  size=(2, 4.5), gravity=700, drag=0.8, spread=10)
        self.sound("splash", min(1.0, 0.3 + speed / 800))

    def player_overlaps(self, rect):
        return self.player.rect.colliderect(rect)

    def on_hurt(self, p):
        s = self.scene
        s.shake.add(0.45)
        s.hitstop(0.07)
        s.flash.trigger((255, 70, 70), 0.25)
        s.particles.sparks(p.cx, p.b.y + p.b.h / 2, (255, 120, 100), 12, direction=270, spread=180)
        s.particles.burst(p.cx, p.b.y + p.b.h / 2, (255, 90, 90), 10, 0.6)
        self.sound("hurt", 0.7)
        s.on_hit(p.hearts)

    def on_death(self, p):
        s = self.scene
        s.shake.add(0.7)
        s.flash.trigger((255, 60, 60), 0.35)
        self.sound("lose", 0.5)

    # -- frame ----------------------------------------------------------------------------------
    def update(self, dt, ctl):
        s = self.scene
        self.time += dt
        p = self.player
        self.combo_t = max(0.0, self.combo_t - dt)
        if self.combo_t == 0:
            self.combo = 0
        for mv in self.movers:
            mv.update(self.time)
        for cr in self.crumbles:
            cr.update(dt, self)
        self.ctl = ctl
        p.update(dt, ctl)
        if p.dead:
            if p.dead_t > 1.1 and not self.failed:
                self.failed = True
            return
        if p.exiting:
            if p.exit_t > 1.0 and not self.finished:
                self.finished = True
            self._ambient(dt)
            return
        b = p.b
        # falling out of the world costs a heart and returns to the last checkpoint
        if b.y > self.m.height + 60:
            self._fall_out()
            return
        # thorns
        if p.invuln <= 0:
            rect = b.rect.inflate(-8, -8)
            for c, r in self.m.query(rect, HAZARD):
                if self._thorn_rect(c, r).colliderect(rect):
                    p.hurt(c * T + T / 2)
                    break
        self._pickups(dt)
        self._enemies(dt)
        self._posts(dt)
        if self.goal and not p.exiting and not p.dead:
            gx, gy = self.goal
            if abs(p.cx - gx) < 30 and abs((b.y + b.h) - gy) < 52:
                p.enter_goal(gx, gy - 8)
                s.on_goal()
        self._ambient(dt)

    def _thorn_rect(self, c, r):
        return pygame.Rect(c * T + 5, r * T + 10, T - 10, T - 12)

    def _ambient(self, dt):
        p = art.pal(self.theme)
        s = self.scene
        if self.theme == "ruins" and random.random() < dt * 5 and not s.reduced_motion:
            cx, cy = self.cam.x, self.cam.y
            s.particles.emit(cx + random.uniform(0, WIDTH), cy + random.uniform(120, HEIGHT), 1, p["glow"],
                             speed=(5, 18), angle=(0, 360), life=(1.5, 3), size=(1.4, 2.4), drag=0.2, glow=True)

    def _fall_out(self):
        p = self.player
        s = self.scene
        p.hearts -= 1
        self.hits += 1
        s.on_hit(p.hearts)
        s.shake.add(0.4)
        s.flash.trigger((10, 10, 30), 0.3)
        self.sound("hurt", 0.6)
        if p.hearts <= 0:
            p.b.y = self.m.height + 60
            p.die()
            return
        x, y = self.check if self.check else self.start
        p.spawn_at(x, y)
        self.cam.snap_to(p.cx, p.b.y + p.b.h / 2)
        s.particles.burst(x, y - 20, (255, 255, 255), 14, 0.6)
        self.sound("pop", 0.6)

    def _pickups(self, dt):
        p = self.player
        s = self.scene
        px, py = p.cx, p.b.y + p.b.h * 0.5
        th = art.pal(self.theme)
        for it in self.pickups:
            if it.taken:
                continue
            dx, dy = px - it.x, py - it.y
            d2 = dx * dx + dy * dy
            if it.kind == "fruit" and d2 < 90 * 90 and d2 > 1:
                d = math.sqrt(d2)
                sp = 420 * dt
                it.x += dx / d * min(sp, d)
                it.y += dy / d * min(sp, d)
                dx, dy = px - it.x, py - it.y
                d2 = dx * dx + dy * dy
            if d2 < (24 if it.kind == "fruit" else 30) ** 2:
                it.taken = True
                if it.kind == "fruit":
                    self.fruit += 1
                    self.combo = self.combo + 1 if self.combo_t > 0 else 1
                    self.combo_t = 1.3
                    s.particles.burst(it.x, it.y, (255, 190, 80), 10, 0.5, colors=[(255, 190, 80), (255, 240, 170), th["leaf_light"]])
                    s.floaters.add(it.x, it.y - 16, "+10", (255, 240, 190), 18, 0.7, 40)
                    self.sound("coin", 0.55, pitch=1.0 + min(self.combo, 8) * 0.06)
                elif it.kind == "gem":
                    self.gem_found = True
                    s.particles.burst(it.x, it.y, (120, 240, 255), 22, 1.0, colors=[(120, 240, 255), (255, 255, 255), (180, 150, 255)])
                    s.floaters.add(it.x, it.y - 24, "Hidden gem!", (170, 245, 255), 22, 1.4, 50)
                    s.flash.trigger((140, 240, 255), 0.25)
                    s.shake.add(0.2)
                    self.sound("powerup", 0.7)
                elif it.kind == "heart":
                    if p.hearts < 3:
                        p.hearts += 1
                        s.on_heal(p.hearts)
                    s.particles.burst(it.x, it.y, (255, 90, 120), 16, 0.8)
                    s.floaters.add(it.x, it.y - 20, "+1 heart", (255, 170, 190), 18, 1.0, 40)
                    self.sound("pickup", 0.7, pitch=1.2)

    def _enemies(self, dt):
        p = self.player
        s = self.scene
        px = p.cx
        alive = []
        for e in self.enemies:
            if abs(e.b.x - px) > 1100 and not e.dead:
                alive.append(e)
                continue
            e.update(dt)
            if e.gone:
                continue
            alive.append(e)
            if e.dead or p.dead or p.exiting:
                continue
            pr = p.b.rect
            er = e.rect
            if not pr.colliderect(er.inflate(2, 2)):
                continue
            feet = p.b.y + p.b.h
            if p.b.vy > 60 and feet - er.y < 20 + p.b.vy * 0.02:
                e.dead = 0.001
                if s.kind == "adventure":
                    s.unlock("first_stomp")
                p.bounce(STOMP_V + 180 if self.ctl.jump_held else STOMP_V)
                p.b.y = er.y - p.b.h - 1
                s.hitstop(0.05)
                s.shake.add(0.2)
                col = (255, 214, 96)
                s.particles.burst(e.b.x + e.b.w / 2, e.b.y + e.b.h / 2, col, 16, 0.8,
                                  colors=[col, (255, 255, 255), art.pal(self.theme)["frog" if isinstance(e, Frog) else "beetle"]])
                s.floaters.add(e.b.x + e.b.w / 2, e.b.y - 6, "Stomp", (255, 255, 255), 16, 0.6, 36)
                self.sound("bounce", 0.7)
                self.sound("hit", 0.35, pitch=1.4)
            else:
                p.hurt(e.b.x + e.b.w / 2)
        self.enemies = alive

    def _posts(self, dt):
        p = self.player
        s = self.scene
        for t in self.posts:
            t.flash = max(0.0, t.flash - dt)
            if not t.lit and p.b.rect.colliderect(t.rect.inflate(30, 0)):
                for o in self.posts:
                    o.lit = o is t if o.lit or o is t else False
                t.lit = True
                t.flash = 1.0
                self.check = (t.x, t.y)
                th = art.pal(self.theme)
                s.particles.burst(t.x, t.y - 70, (255, 214, 100), 14, 0.8, colors=[(255, 214, 100), th["glow"], (255, 255, 255)])
                s.floaters.add(t.x, t.y - 96, "Checkpoint", (255, 232, 160), 18, 1.2, 40)
                self.sound("bell", 0.6)
                s.flash.trigger((255, 230, 150), 0.12)

    # -- drawing --------------------------------------------------------------------------------
    def draw(self, surf, shake=(0, 0)):
        cam = self.cam
        ox, oy = cam.offset
        ox += shake[0]
        oy += shake[1]
        t = self.time
        th = self.theme
        self.bg.draw_back(surf, cam.x, cam.y, t, max(0, self.m.height - HEIGHT))
        self.m.draw(surf, (ox, oy))
        view = pygame.Rect(-ox - 80, -oy - 80, WIDTH + 160, HEIGHT + 160)
        self._draw_goal(surf, ox, oy, t, back=True)
        for tt in self.posts:
            if view.colliderect(tt.rect):
                self._draw_post(surf, tt, ox, oy, t)
        for cr in self.crumbles:
            if cr.state != "gone" and view.colliderect(cr.rect):
                self._draw_crumble(surf, cr, ox, oy)
        for mv in self.movers:
            if view.colliderect(mv.rect):
                surf.blit(art.mover_sprite(th), (int(mv.x) + ox, int(mv.y) + oy - 2))
        for it in self.pickups:
            if not it.taken and view.collidepoint(it.x, it.y):
                self._draw_pickup(surf, it, ox, oy, t)
        for e in self.enemies:
            if view.colliderect(e.rect):
                e.draw(surf, ox, oy, th)
        p = self.player
        if p.b.on_ground and not p.dead and not p.exiting:
            sh = self.shadow
            surf.blit(sh, (int(p.cx) - sh.get_width() // 2 + ox, int(p.b.y + p.b.h) - 3 + oy))
        p.draw(surf, ox, oy)
        self._draw_goal(surf, ox, oy, t, back=False)
        self._draw_water(surf, ox, oy, t, view)
        return ox, oy

    def draw_front(self, surf):
        self.bg.draw_front(surf, self.cam.x, self.time)

    def _draw_pickup(self, surf, it, ox, oy, t):
        th = self.theme
        bob = math.sin(t * 3 + it.phase) * 3
        x, y = int(it.x) + ox, int(it.y + bob) + oy
        if it.kind == "fruit":
            img = art.fruit_sprite(th, it.var)
            surf.blit(img, (x - 15, y - 15))
        elif it.kind == "gem":
            near = abs(self.player.cx - it.x) < 260 and abs(self.player.b.y - it.y) < 260
            g = draw.glow_surface(34 if near else 22, (140, 240, 255), round((0.55 + 0.3 * math.sin(t * 4)) * 6) / 6)
            surf.blit(g, (x - g.get_width() // 2, y - g.get_height() // 2), special_flags=pygame.BLEND_ADD)
            img = art.gem_sprite(th)
            surf.blit(img, (x - 18, y - 18))
            if int(t * 3 + it.phase) % 3 == 0:
                pygame.draw.line(surf, (255, 255, 255), (x + 10, y - 12), (x + 10, y - 4), 1)
                pygame.draw.line(surf, (255, 255, 255), (x + 6, y - 8), (x + 14, y - 8), 1)
        else:
            img = art.heart_sprite()
            sc = 1 + 0.06 * math.sin(t * 6)
            img = pygame.transform.scale(img, (int(30 * sc), int(30 * sc)))
            surf.blit(img, (x - img.get_width() // 2, y - img.get_height() // 2))

    def _draw_post(self, surf, tt, ox, oy, t):
        img = art.lamp_post_sprite(self.theme, tt.lit)
        x, y = int(tt.x) + ox, int(tt.y) + oy
        surf.blit(img, (x - img.get_width() // 2, y - img.get_height() + 4))
        if tt.lit:
            g = draw.glow_surface(30 + int(6 * math.sin(t * 5)) + int(30 * tt.flash) // 2 * 2, (255, 190, 80), 0.8)
            surf.blit(g, (x + 13 - g.get_width() // 2, y - 59 - g.get_height() // 2), special_flags=pygame.BLEND_ADD)

    def _draw_crumble(self, surf, cr, ox, oy):
        img = art.crumble_sprite(self.theme, cr.state != "solid")
        x, y = int(cr.x) + ox, int(cr.y) + oy
        if cr.state == "shaking":
            x += int(math.sin(self.time * 70) * 2)
            y += int(math.cos(self.time * 55))
        elif cr.state == "falling":
            img = img.copy()
            img.set_alpha(int(255 * clamp(cr.timer / 0.5)))
        surf.blit(img, (x, y))

    def _draw_goal(self, surf, ox, oy, t, back):
        if not self.goal:
            return
        gx, gy = self.goal
        x, y = int(gx) + ox, int(gy) + oy
        if x < -120 or x > WIDTH + 120:
            return
        th = self.theme
        if back:
            sw = art.portal_swirl(th)
            rot = pygame.transform.rotate(sw, -t * 90)
            clip = pygame.Rect(x - 26, y - 96, 52, 92)
            old = surf.get_clip()
            surf.set_clip(clip)
            surf.fill(art.pal(th)["canopy"] if th == "canopy" else (30, 20, 60), clip)
            surf.blit(rot, rot.get_rect(center=(x, y - 50)))
            surf.set_clip(old)
            g = draw.glow_surface(64, (150, 255, 220) if th == "canopy" else (200, 150, 255), round((0.5 + 0.2 * math.sin(t * 3)) * 8) / 8)
            surf.blit(g, (x - g.get_width() // 2, y - 50 - g.get_height() // 2), special_flags=pygame.BLEND_ADD)
        else:
            arch = art.goal_frame(th)
            surf.blit(arch, (x - arch.get_width() // 2, y - arch.get_height() + 2))
            compass = art.compass_sprite()
            bob = math.sin(t * 2.2) * 4
            gl = draw.glow_surface(30, (255, 220, 120), 0.5)
            surf.blit(gl, (x - gl.get_width() // 2, y - 150 + bob - gl.get_height() // 2), special_flags=pygame.BLEND_ADD)
            surf.blit(compass, (x - compass.get_width() // 2, y - 170 + bob))

    def _draw_water(self, surf, ox, oy, t, view):
        if not self._water:
            return
        p = art.pal(self.theme)
        for rect in self._water:
            if not view.colliderect(rect):
                continue
            r = rect.move(ox, oy).clip(surf.get_rect())
            body = draw.cached(("jl-water", rect.w, rect.h, self.theme), lambda rw=rect.w, rh=rect.h: _water_surface(rw, rh, p))
            surf.blit(body, (rect.x + ox, rect.y + oy))
            # animated surface line
            pts = [(rect.x + ox + x, rect.y + oy + 2 + 2.2 * math.sin(t * 2.4 + (rect.x + x) * 0.05))
                   for x in range(0, rect.w + 1, 8)]
            if len(pts) > 1 and r.w > 0:
                pygame.draw.lines(surf, p["water_light"], False, pts, 3)
        return


def _water_surface(w, h, p):
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(0, h, 4):
        k = min(1.0, y / 160)
        col = art._mixc(p["water_light"], p["water"], 0.3 + 0.7 * k)
        s.fill((*col, int(118 + 46 * k)), (0, y, w, 4))
    return s


def _shadow():
    s = pygame.Surface((30, 8), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (0, 0, 0, 60), (0, 0, 30, 8))
    return s


def _dust(p):
    return theme.mix(p["dirt_light"], (255, 255, 255), 0.45)
