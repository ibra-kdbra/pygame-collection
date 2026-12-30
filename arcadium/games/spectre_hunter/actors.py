"""Hero, enemies, boss, projectiles and pickups for Spectre Hunter.

Actors never import the scene: they receive it as ``g`` and use a small surface of it
(``g.m``, ``g.player``, ``g.enemies``, ``g.audio``, ``g.particles``, ``g.glow`` ...).
"""

from __future__ import annotations

import math
import random

import pygame

from ...core.tilemap import PLATFORM, SOLID, Body
from ...core.tween import approach, clamp
from ...gfx import draw
from . import art
from .levels import T_LADDER, T_LADDER_TOP, TILE

T = TILE
GRAV = 2300.0
RUN = 292.0
JUMP_V = 800.0
CLIMB = 150.0
CHARGE_TIME = 0.8
BOLT_SPEED = 780.0


def sign(v):
    return 1 if v >= 0 else -1


class Controls:
    """What the player asked for this frame, whatever the device."""

    __slots__ = ("move", "up", "down", "jump_pressed", "jump_held", "hop", "fire_pressed", "fire_held", "aim", "climb")

    def __init__(self):
        self.move = 0.0
        self.up = self.down = False
        self.jump_pressed = self.jump_held = False
        self.hop = False         # jump was pressed with a key of its own, not with Up (which climbs)
        self.fire_pressed = self.fire_held = False
        self.aim = None          # radians when the pointer is aiming, else None
        self.climb = 0.0


# ------------------------------------------------------------------------------------------- projectiles
class Bolt:
    __slots__ = ("x", "y", "vx", "vy", "life", "dmg", "pierce", "hit", "big")

    def __init__(self, x, y, ang, dmg=1, pierce=0, big=False):
        self.x, self.y = x, y
        self.vx, self.vy = math.cos(ang) * BOLT_SPEED, math.sin(ang) * BOLT_SPEED
        self.life = 0.85
        self.dmg = dmg
        self.pierce = pierce
        self.hit = set()
        self.big = big


class Beam:
    """Charged piercing beam: a hitscan segment that lingers for a moment."""

    def __init__(self, x, y, ang, length):
        self.x, self.y = x, y
        self.ang = ang
        self.length = length
        self.life = self.max_life = 0.32
        self.hit: set = set()
        self.done = False

    @property
    def end(self):
        return self.x + math.cos(self.ang) * self.length, self.y + math.sin(self.ang) * self.length


class EShot:
    """Enemy projectile: a glowing orb or a thrown household object."""

    def __init__(self, x, y, vx, vy, kind="orb", variant=0):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.kind = kind
        self.r = 9 if kind == "orb" else 11
        self.life = 5.0
        self.spin = random.uniform(0, 6.28)
        self.variant = variant
        self.dead = False


class Mote:
    __slots__ = ("x", "y", "vx", "vy", "t", "drop", "bob", "dead")

    def __init__(self, x, y, drop=False, vx=0.0, vy=0.0):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.t = 0.0
        self.drop = drop
        self.bob = random.uniform(0, 6.28)
        self.dead = False

    def update(self, g, dt):
        self.t += dt
        p = g.player
        dx, dy = p.cx - self.x, p.cy - self.y
        d2 = dx * dx + dy * dy
        pull = 190 if self.drop else 100
        if d2 < pull * pull and (not self.drop or self.t > 0.35) and not p.dead:
            d = math.sqrt(d2) or 1
            sp = 520 + (pull - d) * 3
            self.vx += (dx / d * sp - self.vx) * min(1.0, dt * 9)
            self.vy += (dy / d * sp - self.vy) * min(1.0, dt * 9)
        elif self.drop:
            k = math.exp(-2.5 * dt)
            self.vx *= k
            self.vy = self.vy * k + 60 * dt
        else:
            self.vx = self.vy = 0
        self.x += self.vx * dt
        self.y += self.vy * dt
        if d2 < 26 * 26 and not p.dead:
            self.dead = True
            g.collect_mote(self)


class Heart:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.t = random.uniform(0, 6)
        self.dead = False


# ---------------------------------------------------------------------------------------------- hero
class Player:
    W, H = 22, 40
    TALL = 54                # how high above its soles it can be hurt: it is drawn much taller than the body it moves

    def __init__(self, x, floor_y):
        self.b = Body(x - self.W / 2, floor_y - self.H, self.W, self.H)
        self.facing = 1
        self.hp = 5
        self.inv = 0.0
        self.lock = 0.0
        self.coyote = 0.0
        self.jump_buf = 0.0
        self.jumping = False
        self.on_ladder = False
        self.let_go = 0.0        # until it can take hold of a ladder again, after jumping off one
        self.anim = 0.0
        self.fire_cd = 0.0
        self.holding = False
        self.hold = 0.0
        self.charge = 0.0
        self.ready_ping = False
        self.kick = 0.0
        self.aim_t = 0.0
        self.aim = 0.0
        self.dead = False
        self.safe = (x, floor_y)
        self.safe_t = 0.0
        self.shots = 0
        self.land_t = 0.0
        self.fall = 0.0          # how fast it was falling when it last moved

    # geometry ---------------------------------------------------------------------------
    @property
    def cx(self):
        return self.b.x + self.b.w / 2

    @property
    def cy(self):
        return self.b.y + self.b.h / 2

    @property
    def feet(self):
        return self.b.y + self.b.h

    def rect(self):
        return pygame.Rect(int(self.b.x + 2), int(self.b.y + 3), int(self.b.w - 4), int(self.b.h - 4))

    def hurt_rect(self):
        """What a spectre or a shot has to touch: from the soles up to the shoulders."""
        return pygame.Rect(int(self.b.x + 2), int(self.b.y + self.b.h - 1 - self.TALL), int(self.b.w - 4), self.TALL)

    def teleport(self, x, floor_y):
        self.b.x, self.b.y = x - self.W / 2, floor_y - self.H
        self.b.vx = self.b.vy = 0
        self.on_ladder = False
        self.safe = (x, floor_y)

    # frame choice -----------------------------------------------------------------------
    def pose(self):
        b = self.b
        if self.dead:
            return "dead", 0
        if self.lock > 0.12 and self.inv > 0.8:
            return "hurt", 0
        if self.on_ladder:
            return "climb", int(self.anim * 0.6) % 4
        if not b.on_ground:
            return ("up" if b.vy < -180 else "fall" if b.vy > 180 else "apex"), 0
        if abs(b.vx) > 40:
            return "run", int(self.anim) % 8
        return "idle", int(self.anim * 0.12) % 4

    def shoulder_world(self):
        pose, i = self.pose()
        frames = art.hero_frames()[pose]["r" if self.facing > 0 else "l"]
        _, sh = frames[i % len(frames)]
        return (self.cx - art.HERO_CX + sh[0], self.feet - art.HERO_FEET + sh[1])

    def arm_angle(self):
        carry = 0.5 if self.facing > 0 else math.pi - 0.5
        if self.aim_t > 0 or self.holding:
            return self.aim
        return carry

    def muzzle(self, ang):
        sx, sy = self.shoulder_world()
        return sx + math.cos(ang) * 34, sy + math.sin(ang) * 34 - 2

    # update -----------------------------------------------------------------------------
    def update(self, g, dt, c):
        b, m = self.b, g.m
        if self.dead:
            b.vy = min(b.vy + GRAV * dt, 900)
            m.move(b, b.vx * dt, b.vy * dt)
            b.vx *= math.exp(-4 * dt)
            return
        self.inv = max(0.0, self.inv - dt)
        self.lock = max(0.0, self.lock - dt)
        self.fire_cd = max(0.0, self.fire_cd - dt)
        self.aim_t = max(0.0, self.aim_t - dt)
        self.kick = max(0.0, self.kick - dt * 9)
        self.land_t = max(0.0, self.land_t - dt)
        self.let_go = max(0.0, self.let_go - dt)
        control = self.lock <= 0
        mv = c.move if control else 0.0

        # facing follows the pointer while it is aiming, otherwise the move direction
        if control and c.aim is not None:
            self.facing = 1 if math.cos(c.aim) >= 0 else -1
        elif abs(mv) > 0.2:
            self.facing = sign(mv)

        was_ground = b.on_ground
        # ---- ladder
        held = self.on_ladder
        if control and not held and self.let_go <= 0:
            if (c.up or c.down) and self._ladder_here(m):
                if c.jump_pressed and b.on_ground and abs(mv) > 0.5:
                    self.let_go = 0.25           # a jump on the run, past the ladder
                else:
                    self._grab(m)
            elif c.down and b.on_ground and self._ladder_below(m):
                self._grab(m, descend=True)
        if self.on_ladder:
            self._climb(g, dt, c, mv, held)
        else:
            self._walk(g, dt, c, mv)

        if b.on_ground:
            self.coyote = 0.1
            self.jumping = False
            if not was_ground and not self.on_ladder:
                self.land_t = 0.12
                hard = clamp((self.fall - 260) / 640)             # 0 for a hop, 1 for a fall from the rooftops
                g.audio.play("land", 0.35, cooldown=0.08)
                if hard > 0.3:
                    g.audio.play("sh_thud", 0.5 * hard, cooldown=0.08)
                g.fx("land", self.cx, self.feet, force=hard)
                g.particles.emit(self.cx, self.feet, 5, (150, 160, 190), speed=(30, 90), angle=(200, 340), life=(0.2, 0.4),
                                 size=(1.5, 3), drag=3)
            self.safe_t += dt
            if self.safe_t > 0.25 and self._safe_ground(m):
                self.safe = (self.cx, self.feet)
                self.safe_t = 0.0
        else:
            self.coyote = max(0.0, self.coyote - dt)
        if self.on_ground_anim():
            self.anim += abs(b.vx) * dt * 0.046
        elif self.on_ladder:
            self.anim += abs(c.climb) * dt * 9
        else:
            self.anim += dt * 6

        # ---- weapon
        if control:
            self._weapon(g, dt, c)
        else:
            self.holding = False
            self.hold = 0.0
            self.charge = 0.0

    def on_ground_anim(self):
        return self.b.on_ground and not self.on_ladder

    def _safe_ground(self, m):
        b = self.b
        c0, c1 = int(b.x // T), int((b.x + b.w) // T)
        r = int((b.y + b.h + 2) // T)
        for c in range(c0, c1 + 1):
            if m.kind_at(c, r) != SOLID or m.get(c, r) in (4, 5):
                return False
            if m.kind_at(c, r - 1) == "hazard":
                return False
        # keep the checkpoint away from spikes next to the landing spot
        for dc in (-1, 0, 1):
            if m.kind_at(c0 + dc, r - 1) == "hazard" or m.kind_at(c1 + dc, r - 1) == "hazard":
                return False
        return True

    def _walk(self, g, dt, c, mv):
        b, m = self.b, g.m
        target = mv * RUN
        if self.lock > 0:
            acc = 900
        elif abs(target) < 1:
            acc = 3600 if b.on_ground else 1100
        elif target * b.vx < 0:
            acc = 4800 if b.on_ground else 2600
        else:
            acc = 3000 if b.on_ground else 2200
        b.vx = approach(b.vx, target, acc * dt) if self.lock <= 0 else approach(b.vx, 0, acc * dt)
        # jump with a small buffer and coyote time
        if c.jump_pressed and self.lock <= 0:
            self.jump_buf = 0.13
        self.jump_buf = max(0.0, self.jump_buf - dt)
        if self.jump_buf > 0 and self.coyote > 0:
            b.vy = -JUMP_V
            self.coyote = 0.0
            self.jump_buf = 0.0
            self.jumping = True
            b.on_ground = False
            g.audio.play("jump", 0.45, pitch=1.1, cooldown=0.05)
            g.fx("leap", self.cx, self.feet)
            g.particles.emit(self.cx, self.feet, 6, (170, 180, 210), speed=(30, 100), angle=(190, 350), life=(0.2, 0.45),
                             size=(1.5, 3.5), drag=3)
        if self.jumping and not c.jump_held and b.vy < -260:
            b.vy = -260
        b.vy = min(b.vy + GRAV * dt, 940)
        b.drop_through = bool(c.down) and self.lock <= 0
        self.fall = b.vy
        m.move(b, b.vx * dt, b.vy * dt)
        if b.hit_ceiling:
            b.vy = max(b.vy, 0)
            self.jumping = False
        if b.on_ground and b.vy > 0:
            b.vy = 0.0
        if b.hit_left or b.hit_right:
            b.vx = 0.0

    # ladders ----------------------------------------------------------------------------
    def _ladder_here(self, m):
        b = self.b
        col = int((b.x + b.w / 2) // T)
        for r in range(int((b.y + 4) // T), int((b.y + b.h - 2) // T) + 1):
            if m.get(col, r) in (T_LADDER, T_LADDER_TOP):
                return True
        return False

    def _ladder_below(self, m):
        b = self.b
        col = int((b.x + b.w / 2) // T)
        return m.get(col, int((b.y + b.h + 2) // T)) == T_LADDER_TOP

    def _grab(self, m, descend=False):
        b = self.b
        col = int((b.x + b.w / 2) // T)
        b.x = col * T + (T - b.w) / 2
        b.vx = b.vy = 0.0
        self.on_ladder = True
        self.jumping = False
        if descend:
            b.y += 6

    def _climb(self, g, dt, c, mv, held: bool = True):
        """On a ladder; ``held`` since an earlier frame. Up climbs, so on its own it is no jump: with a direction it is."""
        b, m = self.b, g.m
        climb = (1.0 if c.down else 0.0) - (1.0 if c.up else 0.0)
        c.climb = climb
        if held and c.jump_pressed and self.lock <= 0 and (c.hop or not c.up or abs(mv) > 0.2):
            self.on_ladder = False
            self.let_go = 0.25
            b.vy = -JUMP_V * 0.78
            b.vx = mv * RUN * 0.9
            self.jumping = True
            g.audio.play("jump", 0.4, pitch=1.2, cooldown=0.05)
            return
        b.vx = 0.0
        b.vy = climb * CLIMB
        b.drop_through = True
        m.move(b, 0, b.vy * dt)
        if not self._ladder_here(m):
            # stepped past the top: stand on the ladder head, or let go at the bottom
            if climb < 0:
                r = int((b.y + b.h + 3) // T)
                col = int((b.x + b.w / 2) // T)
                if m.get(col, r) == T_LADDER_TOP:
                    b.y = r * T - b.h
                    b.on_ground = True
            self.on_ladder = False
            b.drop_through = False
        elif b.on_ground and ((climb >= 0 and abs(mv) > 0.2) or climb > 0):
            self.on_ladder = False
        if self.on_ladder:
            b.on_ground = False

    # weapon -----------------------------------------------------------------------------
    def _weapon(self, g, dt, c):
        ct = CHARGE_TIME * (0.5 if g.radiant > 0 else 1.0)
        if c.fire_pressed:
            self.holding = True
            self.hold = 0.0
            self.ready_ping = False
            self._shoot(g, c)
        if self.holding:
            if c.fire_held:
                self.hold += dt
                self.charge = clamp((self.hold - 0.14) / (ct - 0.14))
                if self.charge >= 1.0 and not self.ready_ping:
                    self.ready_ping = True
                    g.audio.play("sh_full", 0.5)
                    g.fx("ready", *self.muzzle(self.aim))
                    g.particles.burst(*self.muzzle(self.aim), (210, 250, 255), 10, 0.5)
                elif self.charge > 0.1 and random.random() < dt * 30:
                    # motes spiral into the muzzle while charging
                    mx, my = self.muzzle(self.aim)
                    a = random.uniform(0, 6.28)
                    d = 36 * (1 - self.charge) + 10
                    g.particles.emit(mx + math.cos(a) * d, my + math.sin(a) * d, 1, (255, 224, 150), speed=(10, 20),
                                     life=(0.12, 0.2), size=(1.5, 2.5), drag=0, glow=True)
                self.aim_t = max(self.aim_t, 0.2)
            else:
                if self.charge >= 1.0:
                    self._beam(g)
                self.holding = False
                self.hold = 0.0
                self.charge = 0.0

    def _aim_angle(self, g, c):
        if c.aim is not None:
            ang = c.aim
        else:
            ang = 0.0 if self.facing > 0 else math.pi
        mx, my = self.muzzle(ang)
        return g.assist(mx, my, ang, soft=c.aim is None)

    def _shoot(self, g, c):
        if self.fire_cd > 0:
            return
        ang = self._aim_angle(g, c)
        self.aim = ang
        self.aim_t = 0.35
        self.kick = 1.0
        self.fire_cd = 0.12 if g.radiant > 0 else 0.19
        mx, my = self.muzzle(ang)
        g.add_bolt(mx, my, ang)
        self.shots += 1
        self.b.vx -= math.cos(ang) * 45
        g.audio.play("sh_bolt", 0.5, pitch=random.uniform(0.95, 1.1), cooldown=0.04)
        g.particles.emit(mx, my, 4, (255, 224, 150), speed=(60, 160), angle=(math.degrees(ang) - 25, math.degrees(ang) + 25),
                         life=(0.1, 0.2), size=(1.5, 2.8), drag=5, glow=True)

    def _beam(self, g):
        ang = self.aim if self.aim_t > 0 else (0.0 if self.facing > 0 else math.pi)
        self.aim = ang
        self.aim_t = 0.5
        self.kick = 1.6
        mx, my = self.muzzle(ang)
        g.add_beam(mx, my, ang)
        self.b.vx -= math.cos(ang) * 140

    # damage -----------------------------------------------------------------------------
    def hurt(self, g, dmg, src_x):
        if self.inv > 0 or self.dead:
            return False
        self.hp -= dmg
        self.inv = 1.5
        self.lock = 0.28
        self.on_ladder = False
        d = 1 if self.cx >= src_x else -1
        self.b.vx = d * 250
        self.b.vy = -330
        self.holding = False
        self.charge = 0.0
        return True

    # draw -------------------------------------------------------------------------------
    def draw(self, g, surf, off):
        if self.inv > 0 and not self.dead and int(self.inv * 14) % 2 == 0:
            return
        pose, i = self.pose()
        frames = art.hero_frames()[pose]["r" if self.facing > 0 else "l"]
        spr, _ = frames[i % len(frames)]
        x = self.cx - art.HERO_CX + off[0]
        y = self.feet - art.HERO_FEET + off[1]
        # land squash: the sprite is drawn a touch wider and shorter for a few frames
        if self.land_t > 0 and pose in ("idle", "run"):
            k = self.land_t / 0.12
            w, h = spr.get_size()
            spr = pygame.transform.scale(spr, (int(w * (1 + 0.1 * k)), int(h * (1 - 0.08 * k))))
            x -= w * 0.05 * k
            y += h * 0.08 * k
        surf.blit(spr, (x, y))
        if self.dead or pose in ("climb", "hurt"):
            return
        sx, sy = self.shoulder_world()
        ang = self.arm_angle()
        muzzle, lantern = art.draw_blaster(surf, (sx + off[0], sy + off[1]), ang, self.kick, self.charge, g.time, self.facing)
        g.glow(lantern[0] - off[0], lantern[1] - off[1], 150 + int(self.charge * 80), (255, 190, 100), 0.55)
        if self.charge > 0.05:
            r = 10 + 14 * self.charge
            draw.glow(surf, muzzle, int(r * 2.6), art.draw_mix((255, 200, 110), (200, 245, 255), self.charge), 0.5 + 0.5 * self.charge)


# --------------------------------------------------------------------------------------------- enemies
class Enemy:
    hw = hh = 16
    hp = 1
    motes = 3
    contact = True
    kind = ""

    def __init__(self, g, x, y):
        self.x, self.y = x, y
        self.rng = g.spectre_dice()          # its own, so a daily's spectres are the same whoever plays it
        self.flash = 0.0
        self.dead = False
        self.active = False
        self.face = 1
        self.t = self.rng.uniform(0, 6)
        self.armor = False
        self.hp = self.hp + (1 if g.spawn_diff >= 3.0 and self.hp > 1 else 0)

    @property
    def cx(self):
        return self.x

    @property
    def cy(self):
        return self.y

    def rect(self):
        return pygame.Rect(int(self.x - self.hw), int(self.y - self.hh), self.hw * 2, self.hh * 2)

    def touch_rect(self):
        """What hurts the hunter: a little inside what you see."""
        return self.rect().inflate(-8, -8)

    def shot_rect(self):
        """What a bolt has to reach: a little outside it."""
        return self.rect().inflate(12, 12)

    def hurt(self, g, dmg, dirx):
        if self.dead or self.armor:
            return False
        self.hp -= dmg
        self.flash = 0.1
        g.audio.play("hit", 0.35, pitch=random.uniform(1.0, 1.3), cooldown=0.03)
        g.particles.sparks(self.x, self.y, (255, 240, 190), 7, direction=0 if dirx > 0 else 180, spread=70)
        g.fx("hit", self.cx, self.cy, who=self, way=dirx)
        if self.hp <= 0:
            self.dead = True
            g.on_kill(self)
        else:
            self.on_hit(g, dirx)
        return True

    def on_hit(self, g, dirx):
        pass

    def near(self, g, dist=1000):
        return abs(self.x - g.view_cx) < dist

    def draw_flash(self, spr_set, idx):
        return spr_set["flash"][idx] if self.flash > 0 else spr_set[idx]


class Wisp(Enemy):
    hw = hh = 15
    hp = 1
    motes = 3
    kind = "wisp"

    def __init__(self, g, x, y):
        super().__init__(g, x, y)
        self.hx, self.hy = x, y
        self.home = x
        self.amp = self.rng.uniform(34, 52)
        self.rate = self.rng.uniform(1.8, 2.6) * (1 + 0.1 * (g.spawn_diff - 1))

    def update(self, g, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        p = g.player
        if abs(p.cx - self.hx) < 560:
            self.hx += clamp(p.cx - self.hx, -1, 1) * 38 * g.speed * dt
            self.hx = clamp(self.hx, self.home - 220, self.home + 220)
        self.x = self.hx + math.sin(self.t * 0.8) * 78
        self.y = self.hy + math.sin(self.t * self.rate) * self.amp
        self.face = 1 if p.cx > self.x else -1

    def draw(self, g, surf, off):
        fr = art.wisp_frames()
        d = "l" if self.face > 0 else "r"          # the tail trails behind the direction it looks
        i = int(self.t * 9) % 4
        spr = fr["flash"][d][i] if self.flash > 0 else fr[d][i]
        surf.blit(spr, (self.x - (22 if d == "r" else 30) + off[0], self.y - 38 + off[1]))
        g.glow(self.x, self.y, 72, (70, 190, 255), 0.75)


class Shade(Enemy):
    hw, hh = 14, 28
    hp = 2
    motes = 6
    kind = "shade"

    def __init__(self, g, x, floor_y):
        super().__init__(g, x, floor_y - self.hh)
        self.b = Body(x - self.hw, floor_y - 2 * self.hh, 2 * self.hw, 2 * self.hh)
        self.state = "patrol"
        self.st = 0.0
        self.dir = self.rng.choice((-1, 1))
        self.speed = 1.0 + 0.12 * (g.spawn_diff - 1)
        self.walk = 0.0

    @property
    def cx(self):
        return self.b.x + self.b.w / 2

    @property
    def cy(self):
        return self.b.y + self.b.h / 2

    def rect(self):
        return self.b.rect

    def touch_rect(self):
        if self.state != "charge":
            return super().touch_rect()
        # it dives into a charge: low, and well out in front
        left = self.cx + (-6 if self.dir > 0 else -30)
        return pygame.Rect(int(left), int(self.b.y + self.b.h - 42), 36, 38)

    def _ledge(self, g, d):
        b = self.b
        c = int((b.x + b.w / 2 + d * (b.w / 2 + 6)) // T)
        r = int((b.y + b.h + 2) // T)
        return g.m.kind_at(c, r) not in (SOLID, PLATFORM)

    def on_hit(self, g, dirx):
        if self.state in ("patrol", "stun"):
            self.b.vx = dirx * 160

    def update(self, g, dt):
        b = self.b
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.st += dt
        p = g.player
        dx, dy = p.cx - self.cx, p.cy - self.cy
        if self.state == "patrol":
            b.vx = approach(b.vx, self.dir * 52 * self.speed, 900 * dt)
            if b.hit_left or b.hit_right or (b.on_ground and self._ledge(g, self.dir)):
                self.dir = -self.dir
                b.vx = 0
            self.face = self.dir
            if abs(dx) < 380 and abs(dy) < 64 and g.m.line_of_sight((self.cx, self.cy), (p.cx, p.cy)) and not p.dead:
                self.state, self.st = "wind", 0.0
                self.face = sign(dx)
                g.hear("sh_warn", self.cx, 0.45, 1.0, 0.2)
                g.hear("sh_growl", self.cx, 0.5)
        elif self.state == "wind":
            b.vx = 0
            self.face = sign(dx) if self.st < 0.3 else self.face
            if self.st > 0.7:
                self.state, self.st = "charge", 0.0
                self.dir = self.face
                g.hear("whoosh", self.cx, 0.4, 0.8)
        elif self.state == "charge":
            b.vx = self.dir * 430 * self.speed
            if self.st > 0.85 or b.hit_left or b.hit_right or (b.on_ground and self._ledge(g, self.dir)):
                self.state, self.st = "stun", 0.0
                b.vx = 0
                if b.hit_left or b.hit_right:
                    g.shake.add(0.12)
                    g.hear("sh_slam", self.cx, 0.5)
                    g.fx("slam", self.cx, self.cy, way=self.dir)
            elif random.random() < dt * 40:
                g.particles.emit(self.cx - self.dir * 10, self.cy + 12, 1, (110, 80, 170), speed=(10, 30), life=(0.2, 0.35),
                                 size=(3, 5), drag=2, glow=True)
        elif self.state == "stun":
            b.vx = approach(b.vx, 0, 900 * dt)
            if self.st > 0.9:
                self.state, self.st = "patrol", 0.0
        b.vy = min(b.vy + GRAV * dt, 900)
        g.m.move(b, b.vx * dt, b.vy * dt)
        if b.on_ground:
            b.vy = 0
        if b.y > g.m.height + 100:
            self.dead = True
        self.walk += abs(b.vx) * dt * 0.05

    def draw(self, g, surf, off):
        fr = art.shade_frames()
        d = "r" if self.face > 0 else "l"
        pose = {"patrol": "walk", "wind": "wind", "charge": "charge", "stun": "stun"}[self.state]
        seq = fr["flash"][d][pose] if self.flash > 0 else fr[d][pose]
        i = int(self.walk) % len(seq) if pose == "walk" else int(self.t * 14) % len(seq)
        spr = seq[i]
        x = self.cx - 28 + off[0] + (random.randint(-1, 1) if self.state == "wind" else 0)
        y = self.b.y + self.b.h - 66 + off[1]
        surf.blit(spr, (x, y))
        eye = (255, 240, 120) if self.state == "wind" else (255, 100, 70)
        g.glow(self.cx + self.face * 5, self.b.y + 12, 40 if self.state != "wind" else 66, eye, 0.8)
        if self.state == "wind":
            # telegraph: warning mark and a dashed lane along the charge direction
            a = 0.6 + 0.4 * math.sin(self.t * 30)
            pygame.draw.polygon(surf, (255, int(220 * a), 80), [(self.cx + off[0] - 3, self.b.y - 28 + off[1]),
                                                              (self.cx + off[0] + 3, self.b.y - 28 + off[1]),
                                                              (self.cx + off[0] + 1.5, self.b.y - 12 + off[1]),
                                                              (self.cx + off[0] - 1.5, self.b.y - 12 + off[1])])
            pygame.draw.circle(surf, (255, int(220 * a), 80), (self.cx + off[0], self.b.y - 6 + off[1]), 3)
            y2 = self.b.y + self.b.h - 6 + off[1]
            for k in range(1, 9):
                xx = self.cx + off[0] + self.face * (30 + k * 30)
                pygame.draw.line(surf, (255, 120, 90), (xx, y2), (xx + self.face * 12, y2), 2)


class Poltergeist(Enemy):
    hw, hh = 18, 26
    hp = 3
    motes = 8
    kind = "poltergeist"

    def __init__(self, g, x, y):
        super().__init__(g, x, y)
        self.vx = self.vy = 0.0
        self.cd = self.rng.uniform(1.0, 2.0)
        self.state = "float"
        self.st = 0.0
        self.phased = False
        self.side = self.rng.choice((-1, 1))
        self.rate = 1.0 + 0.1 * (g.spawn_diff - 1)
        self.thing = 0                       # what it holds up, and then throws: a book, a bottle or a kettle

    def on_hit(self, g, dirx):
        self.vx += dirx * 120

    def hurt(self, g, dmg, dirx):
        # the poltergeist cannot be hurt while most of it is inside the masonry
        if self.phased:
            return False
        return super().hurt(g, dmg, dirx)

    def update(self, g, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        p = g.player
        m = g.m
        c, r = m.cell_at(self.x, self.y)
        self.phased = m.kind_at(c, r) == SOLID
        self.face = 1 if p.cx > self.x else -1
        if abs(self.x - p.cx) > 90:
            self.side = 1 if self.x > p.cx else -1
        tx = p.cx + self.side * 220
        ty = p.cy - 90 + math.sin(self.t * 1.7) * 36
        los = m.line_of_sight((self.x, self.y), (p.cx, p.cy))
        if not los:            # drift straight through the wall until it has a view
            tx, ty = p.cx + self.side * 90, p.cy - 40
        sp = 150 * g.speed
        ax, ay = tx - self.x, ty - self.y
        d = math.hypot(ax, ay) or 1
        k = min(1.0, d / 90)
        self.vx += (ax / d * sp * k - self.vx) * min(1.0, dt * 3)
        self.vy += (ay / d * sp * k - self.vy) * min(1.0, dt * 3)
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.cd -= dt * self.rate
        if self.state == "float":
            if self.cd <= 0 and los and not self.phased and abs(self.x - p.cx) < 520 and not p.dead:
                self.state, self.st = "wind", 0.0
                self.thing = self.rng.randint(0, 2)
                g.hear("sh_warn", self.x, 0.4, 0.7, 0.2)
        elif self.state == "wind":
            self.st += dt
            if self.st > 0.65:
                self._throw(g)
                self.state, self.st = "throw", 0.0
        elif self.state == "throw":
            self.st += dt
            if self.st > 0.3:
                self.state = "float"
                self.cd = self.rng.uniform(2.2, 3.2)

    def _throw(self, g):
        p = g.player
        sx, sy = self.x + self.face * 6, self.y - 28
        tx, ty = p.cx, p.cy
        dist = abs(tx - sx)
        tf = clamp(dist / 360, 0.5, 1.2)
        vx = (tx - sx) / tf
        vy = (ty - sy) / tf - 0.5 * 800 * tf
        g.eshots.append(EShot(sx, sy, vx, vy, "object", self.thing))
        g.hear("whoosh", self.x, 0.4, 1.1, 0.1)

    def draw(self, g, surf, off):
        fr = art.polter_frames()
        d = "r" if self.face > 0 else "l"
        pose = {"float": "float", "wind": "wind", "throw": "throw"}[self.state]
        seq = fr["flash"][d][pose] if self.flash > 0 else fr[d][pose]
        spr = seq[int(self.t * 7) % len(seq)]
        alpha = 90 if self.phased else 235
        spr.set_alpha(alpha)
        surf.blit(spr, (self.x - 32 + off[0], self.y - 34 + off[1] + math.sin(self.t * 3) * 3))
        spr.set_alpha(255)
        g.glow(self.x, self.y, 80, (170, 120, 255), 0.35 if self.phased else 0.7)
        if self.state == "wind":
            g.glow(self.x + self.face * 6, self.y - 38, 50, (255, 230, 150), 0.9)
            draw_object(surf, self.x + self.face * 6 + off[0], self.y - 40 + off[1] + math.sin(self.t * 12) * 2, self.t * 4, self.thing)


def draw_object(surf, x, y, ang, variant):
    """A hurled household thing: book, bottle or kettle (drawn with a few polygons)."""
    ca, sa = math.cos(ang), math.sin(ang)

    def rot(px, py):
        return (x + px * ca - py * sa, y + px * sa + py * ca)

    if variant % 3 == 0:
        pts = [rot(-9, -7), rot(9, -7), rot(9, 7), rot(-9, 7)]
        pygame.draw.polygon(surf, (130, 52, 60), pts)
        pygame.draw.polygon(surf, (240, 220, 180), [rot(-7, -6), rot(9, -6), rot(9, 6), rot(-7, 6)])
        pygame.draw.polygon(surf, (130, 52, 60), [rot(-9, -7), rot(-6, -7), rot(-6, 7), rot(-9, 7)])
    elif variant % 3 == 1:
        pygame.draw.polygon(surf, (80, 200, 150), [rot(-8, -4), rot(4, -4), rot(4, 4), rot(-8, 4)])
        pygame.draw.polygon(surf, (110, 230, 180), [rot(4, -2), rot(11, -2), rot(11, 2), rot(4, 2)])
        pygame.draw.polygon(surf, (240, 250, 240), [rot(-6, -2), rot(0, -2), rot(0, 1), rot(-6, 1)])
    else:
        pygame.draw.lines(surf, (70, 56, 54), False, [rot(-6, -3), rot(-4, -10), rot(3, -10), rot(5, -3)], 2)      # its handle
        pygame.draw.polygon(surf, (210, 170, 80), [rot(5, 3), rot(12, -5), rot(14, -3), rot(8, 7)])
        pygame.draw.polygon(surf, (210, 170, 80), [rot(-8, 1), rot(-5, -5), rot(5, -5), rot(8, 1), rot(7, 7), rot(-7, 7)])
        pygame.draw.circle(surf, (255, 220, 140), rot(-3, 0), 2)


class Bat(Enemy):
    hw, hh = 13, 11
    hp = 1
    motes = 2
    kind = "bat"

    def __init__(self, g, x, y):
        super().__init__(g, x, y)
        self.hx, self.hy = x, y
        self.state = "perch"
        self.st = 0.0
        self.vx = self.vy = 0.0
        self.tx = self.ty = 0.0
        self.cd = self.rng.uniform(0.2, 1.0)
        self.speed = 1.0 + 0.1 * (g.spawn_diff - 1)

    def update(self, g, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        p = g.player
        m = g.m
        if self.state == "perch":
            self.x = self.hx + math.sin(self.t * 1.3) * 10
            self.y = self.hy + math.sin(self.t * 2.4) * 8
            self.cd -= dt
            if abs(p.cx - self.x) < 420 and abs(p.cy - self.y) < 320 and self.cd <= 0 and not p.dead:
                self._dive(g)
            return
        self.st += dt
        if self.state == "dive":
            ax, ay = self.tx - self.x, self.ty - self.y
            d = math.hypot(ax, ay)
            sp = 350 * self.speed
            wob = math.sin(self.t * 14) * 50
            nx, ny = ax / (d or 1), ay / (d or 1)
            self.vx = nx * sp - ny * wob
            self.vy = ny * sp + nx * wob
            if d < 24 or self.st > 1.1:
                self.state, self.st = "rise", 0.0
        elif self.state == "rise":
            ax, ay = self.hx - self.x, self.hy - 60 - self.y
            d = math.hypot(ax, ay) or 1
            self.vx += (ax / d * 230 - self.vx) * min(1.0, dt * 4)
            self.vy += (ay / d * 230 - self.vy) * min(1.0, dt * 4)
            if d < 30 or self.st > 1.6:
                self.state, self.st = "perch", 0.0
                self.cd = self.rng.uniform(0.6, 1.6) / self.speed
        nx, ny = self.x + self.vx * dt, self.y + self.vy * dt
        if m.kind_at(*m.cell_at(nx, self.y)) == SOLID:
            self.vx = -self.vx * 0.5
            nx = self.x
        if m.kind_at(*m.cell_at(nx, ny)) == SOLID:
            self.vy = -abs(self.vy) * 0.5 if ny > self.y else abs(self.vy) * 0.5
            ny = self.y
            if self.state == "dive":
                self.state, self.st = "rise", 0.0
        self.x, self.y = nx, ny
        self.face = 1 if self.vx >= 0 else -1

    def _dive(self, g):
        p = g.player
        self.state, self.st = "dive", 0.0
        self.tx, self.ty = p.cx, p.cy - 6
        g.hear("sh_flap", self.x, 0.4, 1.0, 0.15)
        g.hear("sh_squeak", self.x, 0.2, 1.25, 0.3)

    def draw(self, g, surf, off):
        fr = art.bat_frames()
        i = int(self.t * (14 if self.state != "perch" else 9)) % 4
        spr = fr["flash"][i] if self.flash > 0 else fr["frames"][i]
        if self.face < 0 and self.state != "perch":
            spr = pygame.transform.flip(spr, True, False)
        surf.blit(spr, (self.x - 30 + off[0], self.y - 22 + off[1]))
        g.glow(self.x, self.y, 40, (255, 90, 140), 0.35)


# ----------------------------------------------------------------------------------------------- boss
BOSS = {
    "duchess": dict(name="The Mourning Duchess", hp=38, cycle=[["fan", "fan", "summon"], ["fan", "ring", "dash", "summon"],
                                                              ["ring", "dash", "fan", "dash", "summon"]],
                    col=(230, 120, 200)),
    "regent": dict(name="The Pale Regent", hp=52, cycle=[["fan", "rain", "fan"], ["rain", "ring", "dash", "fan"],
                                                         ["rain", "dash", "ring", "dash", "rain", "fan"]],
                   col=(150, 200, 255)),
}


class Boss(Enemy):
    hw, hh = 38, 70
    LOW = 52                 # the middle of its dash, above the floor: it flies flat out, low enough to jump
    DRIFT = 300.0            # the fastest it moves about between attacks
    motes = 40
    kind = "boss"

    def __init__(self, g, x, y, kind, arena):
        super().__init__(g, x, y)
        spec = BOSS[kind]
        self.spec = spec
        self.kind_name = kind
        self.max_hp = self.hp = spec["hp"]
        self.arena = arena                 # (x0, x1, floor_y)
        self.cx0 = (arena[0] + arena[1]) / 2
        self.lane = arena[2]              # what its dash runs along: the floor, or the balcony the hunter is on
        self.home_y = arena[2] - 170
        self.x, self.y = self.cx0, self.home_y
        self.phase = 0
        self.state = "idle"
        self.st = 0.0
        self.cd = 1.6
        self.queue = 0
        self.engaged = False
        self.fade = 1.0
        self.inv = 0.0
        self.dying = 0.0
        self.fell = 0.0                   # how far over it was when it was beaten
        self.attack = None
        self.side = 1
        self.volley = 0
        self.vel_x = 0.0
        self.strikes = []
        self.armor = False
        self.defeated = False

    @property
    def vulnerable(self):
        return self.engaged and self.inv <= 0 and self.state not in ("vanish", "reappear") and not self.dying

    def hurt(self, g, dmg, dirx):
        if not self.vulnerable or self.dead:
            return False
        self.hp -= dmg
        self.flash = 0.08
        g.audio.play("hit", 0.4, pitch=random.uniform(0.8, 1.0), cooldown=0.03)
        g.particles.sparks(self.x + random.uniform(-20, 20), self.y - 10, (255, 230, 200), 6, direction=0 if dirx > 0 else 180)
        g.shake.add(0.05 * dmg)
        g.fx("hit", self.x, self.y - 10, who=self, way=dirx)
        frac = self.hp / self.max_hp
        phase = 0 if frac > 0.66 else 1 if frac > 0.33 else 2
        if self.hp <= 0:
            self.hp = 0
            self.fell = self.lean
            self.dying = 0.01
            self.state = "dying"
            g.boss_dying(self)
        elif phase != self.phase:
            self.phase = phase
            self.inv = 1.3
            self.state, self.st = "recover" if self.state == "dashing" else "idle", 0.0      # it reels out of a dash
            self.cd = 1.4
            for s in g.eshots:
                s.dead = True
                g.fx("broken", s.x, s.y, thing=None)
            self.strikes.clear()
            g.fx("awaken", self.x, self.y, col=self.spec["col"])
            g.audio.play("boom", 0.6, pitch=1.4)
            g.shake.add(0.5)
            g.flash.trigger(self.spec["col"], 0.35)
            g.particles.burst(self.x, self.y, self.spec["col"], 40, 1.4)
            g.floaters.add(self.x, self.y - 100, "Enraged" if phase == 2 else "Awakened", self.spec["col"], 22)
        return True

    def update(self, g, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.inv = max(0.0, self.inv - dt)
        p = g.player
        x0, x1, floor_y = self.arena
        if self.dying:
            self.dying += dt
            self.y += math.sin(self.t * 40) * 1.2 + (self.home_y - self.y) * min(1.0, dt * 2.5)
            if int(self.dying * 9) != int((self.dying - dt) * 9):
                x, y = self.x + random.uniform(-50, 50), self.y + random.uniform(-70, 60)
                g.particles.burst(x, y, self.spec["col"], 14, 1.0)
                g.fx("crack", x, y, col=self.spec["col"])
                g.audio.play("explode", 0.3, pitch=random.uniform(0.8, 1.4), cooldown=0.05)
                g.shake.add(0.15)
            if self.dying > 2.2:
                self.dead = True
                g.on_boss_dead(self)
            return
        if not self.engaged:
            self.y = self.home_y + math.sin(self.t * 1.3) * 10
            return
        if self.lean <= 0:                                # flat out in a dash, it keeps its heading
            self.face = 1 if p.cx > self.x else -1
        speed = 1.0 + 0.25 * self.phase
        if self.state == "idle":
            tx = self.cx0 + math.sin(self.t * 0.55 * speed) * (x1 - x0) * 0.32
            self.x += clamp((tx - self.x) * min(1.0, dt * 2.2), -self.DRIFT * dt, self.DRIFT * dt)
            self.y += (self.home_y + math.sin(self.t * 1.4) * 16 - self.y) * min(1.0, dt * 3)
            self.cd -= dt * speed
            if self.cd <= 0 and self.inv <= 0 and not p.dead:
                cyc = self.spec["cycle"][self.phase]
                self.queue = (self.queue + 1) % len(cyc)
                self._begin(g, cyc[self.queue])
        else:
            self._run_attack(g, dt, speed)
        # strikes (rain) tick independently so they can overlap the next attack
        for s in self.strikes:
            s[1] += dt
        self.strikes = [s for s in self.strikes if s[1] < 1.35]

    # attacks -------------------------------------------------------------------------------
    def _begin(self, g, name):
        self.attack = name
        self.state, self.st = name, 0.0
        self.volley = 0
        p = g.player
        x0, x1, _ = self.arena
        if name == "dash":
            self.state = "vanish"
            self.side = -1 if p.cx > self.cx0 else 1      # appear on the far side from the player
            g.audio.play("whoosh", 0.5, pitch=0.6)
            g.fx("vanish", self.x, self.y, col=self.spec["col"])
        elif name == "rain":
            n = 5 if self.phase == 0 else 7
            span = 120 if self.phase == 0 else 108         # always room for the hunter between two pillars
            for k in range(n):
                px = clamp(p.cx + (k - n // 2) * span + self.rng.uniform(-12, 12), x0 + 40, x1 - 40)
                self.strikes.append([px, 0.0, False])
            g.audio.play("sh_warn", 0.6, pitch=0.5)
        elif name in ("fan", "ring", "summon"):
            g.audio.play("sh_warn", 0.5, pitch=0.8, cooldown=0.1)
            g.audio.play("sh_gather", 0.4, pitch={"fan": 1.15, "ring": 0.95, "summon": 0.75}[name])

    def _run_attack(self, g, dt, speed):
        self.st += dt
        p = g.player
        x0, x1, floor_y = self.arena
        st = self.state
        col = self.spec["col"]
        if st == "fan":
            wind = 0.55 / speed
            if self.st > wind + self.volley * 0.5 and self.volley < (1 if self.phase == 0 else 2):
                n = 3 if self.phase == 0 else 5
                base = math.atan2(p.cy - self.y, p.cx - self.x)
                for k in range(n):
                    a = base + (k - (n - 1) / 2) * 0.24
                    g.eshots.append(EShot(self.x, self.y + 10, math.cos(a) * 270 * speed, math.sin(a) * 270 * speed))
                g.audio.play("sh_orb", 0.45, pitch=random.uniform(0.8, 1.0))
                g.fx("volley", self.x, self.y + 10, col=col)
                self.volley += 1
            if self.st > wind + 0.5 * (1 if self.phase == 0 else 2) + 0.2:
                self._end()
        elif st == "ring":
            wind = 0.7 / speed
            rings = 1 if self.phase < 2 else 2
            if self.st > wind + self.volley * 0.55 and self.volley < rings:
                n = 10
                off = self.volley * 0.31
                for k in range(n):
                    a = off + k * math.tau / n
                    g.eshots.append(EShot(self.x, self.y + 10, math.cos(a) * 190, math.sin(a) * 190))
                g.audio.play("sh_orb", 0.5, pitch=0.7)
                g.fx("volley", self.x, self.y + 10, col=col)
                self.volley += 1
            if self.st > wind + 0.55 * rings + 0.3:
                self._end()
        elif st == "summon":
            if self.st > 0.9 and self.volley == 0:
                self.volley = 1
                alive = sum(1 for e in g.enemies if e.kind == "wisp" and not e.dead)
                for k in range(max(0, 3 - alive)):
                    wx = x0 + 120 + k * (x1 - x0 - 240) / 2
                    w = Wisp(g, wx, floor_y - 150 - 40 * (k % 2))
                    w.active = True
                    g.enemies.append(w)
                    g.particles.burst(wx, w.y, (140, 220, 255), 14, 0.8)
                    g.fx("summon", wx, w.y)
                g.audio.play("powerup", 0.4, pitch=0.7)
            if self.st > 1.3:
                self._end()
        elif st == "vanish":
            self.fade = max(0.0, 1.0 - self.st / 0.45)
            if self.st > 0.5:
                self.state, self.st = "reappear", 0.0
                self.x = x0 + 90 if self.side < 0 else x1 - 90
                self.lane = self._under(g, p)
                self.y = self.lane - self.LOW
                self.face = 1 if self.side < 0 else -1
                g.fx("vanish", self.x, self.y, col=col)
        elif st == "reappear":
            self.fade = min(1.0, self.st / 0.35)
            # the lane is lit while the Regent/Duchess gathers speed
            if self.st > 0.9 / speed:
                self.state, self.st = "dashing", 0.0
                self.vel_x = (1 if self.side < 0 else -1) * 700 * speed
                g.audio.play("sh_roar", 0.55)
                g.shake.add(0.3)
                g.fx("rush", self.x, self.lane, way=1 if self.side < 0 else -1)
        elif st == "dashing":
            self.x += self.vel_x * dt
            if random.random() < dt * 60:
                g.particles.emit(self.x, self.y + 30, 1, col, speed=(10, 40), life=(0.2, 0.4), size=(4, 7), drag=2, glow=True)
            if self.x < x0 + 50 or self.x > x1 - 50:
                self.x = clamp(self.x, x0 + 50, x1 - 50)
                self.state, self.st = "recover", 0.0
                g.shake.add(0.25)
                g.fx("slam", self.x, self.y, way=1 if self.side < 0 else -1)
        elif st == "recover":
            self.y += (self.home_y - self.y) * min(1.0, dt * 2.5)
            if self.st > 0.7:
                self._end()
        elif st == "rain":
            if self.st > 1.2:
                self._end()
            if self.st > 0.9:
                for s in self.strikes:
                    if not s[2]:
                        s[2] = True
                        g.audio.play("zap", 0.35, pitch=0.6, cooldown=0.04)
                        g.audio.play("sh_pillar", 0.45, cooldown=0.08)
                        g.fx("strike", s[0], floor_y)
                        g.shake.add(0.07)
        if st not in ("dashing", "vanish", "reappear", "recover"):
            self.fade = 1.0

    def _under(self, g, p) -> float:
        """What the hunter stands on, or is over: the top of a balcony (a heel on its edge is enough), or the floor."""
        b, floor = p.b, self.arena[2]
        cols = range(int(b.x // T), int((b.x + b.w - 0.01) // T) + 1)
        for r in range(max(0, int((p.feet - 1) // T) + 1), int(floor // T)):
            if any(g.m.kind_at(c, r) == PLATFORM for c in cols):
                return float(r * T)
        return floor

    def _end(self):
        self.state = "idle"
        self.st = 0.0
        self.fade = 1.0
        self.cd = max(0.55, 1.5 - 0.3 * self.phase)

    # geometry -------------------------------------------------------------------------------
    @property
    def lean(self) -> float:
        """How far it lies over into its dash: 0 upright, 1 flat out."""
        if self.dying:
            return max(0.0, self.fell - self.dying / 0.45)
        if self.state == "reappear":
            return min(1.0, self.st / 0.35)
        if self.state == "recover":
            return max(0.0, 1.0 - self.st / 0.45)
        return float(self.state == "dashing")

    def rect(self):
        """Its body: standing over you, or flat out along the floor (its robe streams behind it, harmless)."""
        if self.lean > 0.5:
            left = self.x - (36 if self.face > 0 else 64)
            return pygame.Rect(int(left), int(self.y - 32), 100, 70)
        return pygame.Rect(int(self.x - self.hw), int(self.y - self.hh + 10), self.hw * 2, self.hh * 2 - 20)

    def touch_rect(self):
        return self.rect()

    def shot_rect(self):
        """Standing, it can be shot in the face as well, which is well above its body."""
        r = self.rect()
        if self.lean <= 0.5:
            r = pygame.Rect(r.x, r.y - 46, r.w, r.h + 46)
        return r.inflate(12, 12)

    @property
    def deadly(self):
        """Whether touching it hurts: not while it fades or reels, when it can't be hurt either."""
        return self.engaged and not self.dying and self.inv <= 0 and self.fade > 0.6 and self.state != "reappear"

    def strike_rects(self):
        for s in self.strikes:
            if s[2] and s[1] < 1.25:
                yield pygame.Rect(int(s[0] - 22), 0, 44, int(self.arena[2]))

    # draw -----------------------------------------------------------------------------------
    def draw(self, g, surf, off):
        fr = art.boss_frames(self.kind_name)
        d = "r" if self.face > 0 else "l"
        i = int(self.t * 7) % 6
        spr = fr["flash"][d][i] if self.flash > 0 else fr[d][i]
        col = self.spec["col"]
        fade = self.fade * (0.55 + 0.45 * math.sin(self.t * 40)) if self.inv > 0 else self.fade
        if self.dying:
            fade = max(0.0, 1.0 - (self.dying / 2.2) ** 2)
        if fade <= 0.02:
            return
        spr.set_alpha(int(255 * clamp(fade)))
        shake = (random.uniform(-3, 3), random.uniform(-3, 3)) if self.dying else (0, 0)
        at = (self.x - 100 + off[0] + shake[0], self.y - 125 + off[1] + shake[1])
        if self.lean > 0:
            flat = pygame.transform.rotate(spr, -self.face * 78 * self.lean)
            flat.set_alpha(spr.get_alpha())
            back = -self.face * 26 * self.lean
            at = flat.get_rect(center=(self.x + back + off[0], self.y - 10 + off[1]))
            surf.blit(flat, at)
        else:
            surf.blit(spr, at)
        spr.set_alpha(255)
        g.glow(self.x, self.y - 10, 190, col, 0.55 * fade)
        wind = self.state in ("fan", "ring", "summon") and self.st < 0.7
        if wind:
            k = self.st / 0.7
            g.glow(self.x, self.y + 12, int(70 + 60 * k), (255, 255, 255), 0.7)
        if self.state == "reappear":
            # the lane it is about to take
            a = 0.4 + 0.4 * math.sin(self.t * 24)
            x0, x1, _ = self.arena
            ly = self.lane - 28 + off[1]
            pygame.draw.line(surf, (255, int(120 * a + 60), 100), (x0 + off[0], ly), (x1 + off[0], ly), 4)
            pygame.draw.polygon(surf, (255, 150, 110), [(self.x + off[0] + (-self.vel_x * 0 + (1 if self.side < 0 else -1) * 90), ly),
                                                       (self.x + off[0] + (1 if self.side < 0 else -1) * 60, ly - 14),
                                                       (self.x + off[0] + (1 if self.side < 0 else -1) * 60, ly + 14)])
        for s in self.strikes:
            sx = s[0] + off[0]
            top, bot = off[1], self.arena[2] + off[1]
            if not s[2]:
                a = s[1] / 0.9
                pygame.draw.line(surf, (255, 210, 120), (sx, top), (sx, bot), 2)
                pygame.draw.polygon(surf, (255, 190, 100), [(sx - 14, bot), (sx + 14, bot), (sx, bot - 10 - 20 * a)])
            elif s[1] < 1.25:
                k = 1 - (s[1] - 0.9) / 0.35
                w = max(4, int(44 * k))
                pygame.draw.rect(surf, (255, 250, 230), (sx - w // 2, top, w, bot - top))
                draw.glow(surf, (sx, (top + bot) / 2), 160, (255, 220, 140), 0.8 * k)
