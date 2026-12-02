"""Actors for Grove Quest: the warden, enemies, the boss, projectiles and pickups.

Positions are room pixels (0..1280 x 0..640) and refer to the centre of an
actor's hitbox. Actors talk to the scene through a small facade ``g`` (hurt
the player, spawn a shot, add particles) so they stay easy to reason about.
"""

from __future__ import annotations

import math
import random

import pygame

from ...core.tilemap import Body
from ...gfx import draw
from . import art
from . import world as W

DIRV = [(0, 1), (-1, 0), (1, 0), (0, -1)]       # down, left, right, up
ROOM_RECT = pygame.Rect(0, 0, W.ROOM_W, W.ROOM_H)


def face_of(dx, dy):
    if abs(dx) > abs(dy):
        return 2 if dx > 0 else 1
    return 0 if dy > 0 else 3


def norm(dx, dy):
    d = math.hypot(dx, dy)
    return (dx / d, dy / d) if d > 1e-6 else (0.0, 0.0)


def rect_blocked(tm, rect, fly=False):
    t = W.TILE
    x0, y0 = int(rect[0] // t), int(rect[1] // t)
    x1, y1 = int((rect[0] + rect[2] - 0.01) // t), int((rect[1] + rect[3] - 0.01) // t)
    for r in range(y0, y1 + 1):
        for c in range(x0, x1 + 1):
            if tm.kind_at(c, r) == "solid":
                if fly and tm.get(c, r) == W.WATER:
                    continue
                return True
    return False


def point_blocked(tm, x, y, fly=True):
    c, r = int(x // W.TILE), int(y // W.TILE)
    if tm.kind_at(c, r) != "solid":
        return False
    return not (fly and tm.get(c, r) == W.WATER)


def slide(tm, e, dx, dy, fly=False, clamp=True):
    """Move ``e`` by (dx, dy) with tile collision. Returns (hit_x, hit_y)."""
    hit_x = hit_y = False
    if fly:
        if dx:
            e.x += dx
            if rect_blocked(tm, (e.x - e.w / 2, e.y - e.h / 2, e.w, e.h), True):
                e.x -= dx
                hit_x = True
        if dy:
            e.y += dy
            if rect_blocked(tm, (e.x - e.w / 2, e.y - e.h / 2, e.w, e.h), True):
                e.y -= dy
                hit_y = True
    else:
        b = Body(e.x - e.w / 2, e.y - e.h / 2, e.w, e.h)
        tm.move(b, dx, dy)
        hit_x = b.hit_left or b.hit_right
        hit_y = b.hit_ceiling or b.on_ground
        e.x, e.y = b.x + e.w / 2, b.y + e.h / 2
    if clamp:
        m = 10
        nx = min(max(e.x, e.w / 2 + m), W.ROOM_W - e.w / 2 - m)
        ny = min(max(e.y, e.h / 2 + m), W.ROOM_H - e.h / 2 - m)
        hit_x = hit_x or nx != e.x
        hit_y = hit_y or ny != e.y
        e.x, e.y = nx, ny
    return hit_x, hit_y


def push_out(e, solid: pygame.Rect):
    """Nudge a (centre-based) actor out of a solid rectangle along the shallowest axis."""
    r = pygame.Rect(int(e.x - e.w / 2), int(e.y - e.h / 2), int(e.w), int(e.h))
    if not r.colliderect(solid):
        return
    dx1, dx2 = solid.right - r.left, r.right - solid.left
    dy1, dy2 = solid.bottom - r.top, r.bottom - solid.top
    m = min(dx1, dx2, dy1, dy2)
    if m == dx1:
        e.x += dx1
    elif m == dx2:
        e.x -= dx2
    elif m == dy1:
        e.y += dy1
    else:
        e.y -= dy2


# --------------------------------------------------------------------------- player
class Player:
    W, H = 30, 26                   # feet hitbox, so the head may overlap walls above

    def __init__(self):
        self.x, self.y = 640.0, 320.0
        self.w, self.h = self.W, self.H
        self.face = 0
        self.hp = 6
        self.maxhp = 6
        self.inv = 0.0
        self.atk = 0.0               # swing time remaining
        self.atk_cd = 0.0
        self.swing_hit: set = set()
        self.item_cd = 0.0
        self.kx = self.ky = 0.0
        self.anim = 0.0
        self.moving = False
        self.dash = 0.0              # time left in a dash
        self.dash_from = (0.0, 0.0)
        self.dash_to = (0.0, 0.0)
        self.pose = 0.0              # >0 while holding an item overhead
        self.step_t = 0.0

    @property
    def rect(self):
        return pygame.Rect(int(self.x - self.w / 2), int(self.y - self.h / 2), self.w, self.h)

    @property
    def hurtbox(self):
        """Slightly forgiving box used for enemy contact."""
        return pygame.Rect(int(self.x - 12), int(self.y - 14), 24, 22)

    def draw(self, surf, ox, oy, t):
        if self.inv > 0 and self.dash <= 0 and int(t * 18) % 2 == 0 and self.kx * self.kx + self.ky * self.ky < 1:
            return
        step = int(self.anim) % 4 if self.moving else 0
        flash = self.inv > 0.62 or self.kx * self.kx + self.ky * self.ky > 40000
        spr = art.warden(self.face, step, flash, raised=self.pose > 0)
        alpha = 150 if self.dash > 0 else 255
        if alpha != 255:
            spr = spr.copy()
            spr.set_alpha(alpha)
        surf.blit(spr, (self.x + ox - 32, self.y + oy - 46))


# --------------------------------------------------------------------------- shots, bombs, pickups
class Shot:
    """A projectile. ``hostile`` shots hurt the warden; others hurt enemies and wake crystals."""

    def __init__(self, x, y, vx, vy, hostile, dmg=1, kind="seed", life=2.2, r=8):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.hostile, self.dmg, self.kind, self.life, self.r = hostile, dmg, kind, life, r
        self.dead = False
        self.t = 0.0

    def update(self, g, dt):
        self.t += dt
        self.life -= dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        tm = g.room.tm
        if self.life <= 0 or not ROOM_RECT.inflate(40, 40).collidepoint(self.x, self.y):
            self.dead = True
            return
        c, r = int(self.x // W.TILE), int(self.y // W.TILE)
        if point_blocked(tm, self.x, self.y, fly=True):
            self.dead = True
            g.shot_hit_tile(self, c, r)
            return
        if self.hostile:
            if g.player_hurtable() and g.player.hurtbox.inflate(self.r, self.r).collidepoint(self.x, self.y):
                self.dead = True
                g.hurt_player(self.dmg, self.x - self.vx, self.y - self.vy)
                g.burst(self.x, self.y, (120, 220, 110), 8)
        else:
            for e in g.room.enemies:
                if e.dead or not e.rect.inflate(self.r, self.r).collidepoint(self.x, self.y):
                    continue
                self.dead = True
                e.hurt(g, self.dmg, self.vx, self.vy, "sling")
                return

    def draw(self, surf, ox, oy):
        if self.kind == "seed":
            s = art.orb((120, 226, 90), 8, "e")
        elif self.kind == "spore":
            s = art.orb((230, 100, 230), 9, "s")
        else:
            s = art.orb((255, 206, 90), 6, "p")
        surf.blit(s, (self.x + ox - s.get_width() / 2, self.y + oy - s.get_height() / 2))
        draw.glow(surf, (self.x + ox, self.y + oy), 20, (120, 200, 110) if self.hostile else (255, 200, 90), 0.5)


class Bomb:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.fuse = 1.25
        self.dead = False

    def update(self, g, dt):
        self.fuse -= dt
        if self.fuse <= 0:
            self.dead = True
            g.explode(self.x, self.y)

    def draw(self, surf, ox, oy):
        pulse = max(0.0, 1.25 - self.fuse) * (1 + (1.25 - self.fuse) * 2)
        s = art.bomb_seed(pulse)
        surf.blit(s, (self.x + ox - 20, self.y + oy - 28))


class Pickup:
    def __init__(self, x, y, kind, life=14.0, flag=None):
        self.x, self.y = x, y
        self.kind = kind
        self.life = life
        self.t = random.random() * 6
        self.dead = False
        self.flag = flag
        self.pop = 0.0

    def update(self, g, dt):
        self.t += dt
        self.pop = min(1.0, self.pop + dt * 4)
        if self.life < 900:
            self.life -= dt
            if self.life <= 0:
                self.dead = True
                return
        p = g.player
        d = math.hypot(p.x - self.x, p.y - self.y)
        if d < 70 and self.pop > 0.5:
            k = (1 - d / 70) * 260 * dt
            ux, uy = norm(p.x - self.x, p.y - self.y)
            self.x += ux * k
            self.y += uy * k
        if d < 30 and self.pop > 0.5 and not g.player_busy():
            self.dead = True
            g.collect(self)

    def draw(self, surf, ox, oy):
        if self.life < 3 and int(self.t * 10) % 2 == 0:
            return
        s = art.pickup_sprite(self.kind)
        bob = math.sin(self.t * 4) * 3
        pop = self.pop
        if pop < 1:
            s = pygame.transform.smoothscale(s, (max(2, int(s.get_width() * pop)), max(2, int(s.get_height() * pop))))
        sh = art.shadow_blob(22, 9)
        surf.blit(sh, (self.x + ox - 11, self.y + oy + 5))
        surf.blit(s, (self.x + ox - s.get_width() / 2, self.y + oy - s.get_height() / 2 - 8 + bob))


# --------------------------------------------------------------------------- enemies
class Enemy:
    kind = "enemy"
    w, h = 34, 30
    max_hp = 2
    dmg = 1
    fly = False
    touch = True
    heavy = 1.0                     # knockback scale (lower = harder to shove)
    shadow = True

    def __init__(self, x, y):
        self.x, self.y = float(x), float(y)
        self.hp = self.max_hp
        self.dead = False
        self.flash = 0.0
        self.stun = 0.0
        self.kx = self.ky = 0.0
        self.t = random.random() * 10
        self.face = 0
        self.spawn_grace = 0.5       # no contact damage right after a room loads

    @property
    def rect(self):
        return pygame.Rect(int(self.x - self.w / 2), int(self.y - self.h / 2), self.w, self.h)

    def update(self, g, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.spawn_grace = max(0.0, self.spawn_grace - dt)
        if self.kx or self.ky:
            slide(g.room.tm, self, self.kx * dt, self.ky * dt, self.fly)
            k = math.exp(-9 * dt)
            self.kx *= k
            self.ky *= k
            if abs(self.kx) + abs(self.ky) < 8:
                self.kx = self.ky = 0.0
        if self.stun > 0:
            self.stun -= dt
            return
        self.think(g, dt)

    def think(self, g, dt):
        pass

    def blocked_by_shield(self, dx, dy, kind):
        return False

    def hurt(self, g, dmg, dx, dy, kind="sword") -> bool:
        """Apply damage coming from direction (dx, dy). Returns True if it landed."""
        if self.dead:
            return False
        if self.blocked_by_shield(dx, dy, kind):
            g.clink(self.x, self.y, dx, dy)
            return False
        self.hp -= dmg
        self.flash = 0.16
        ux, uy = norm(dx, dy)
        power = 300 * self.heavy * (1.7 if kind == "bomb" else 1.0)
        self.kx, self.ky = ux * power, uy * power
        self.stun = 0.22 if self.heavy >= 0.8 else 0.1
        g.hit_fx(self.x, self.y, ux, uy)
        if self.hp <= 0:
            self.die(g)
        else:
            g.audio.play("hit", 0.7, pitch=1.0 + random.uniform(-0.1, 0.1), cooldown=0.04)
        return True

    def die(self, g):
        self.dead = True
        g.enemy_died(self)

    def feet(self):
        return self.y + self.h / 2

    def draw(self, surf, ox, oy, g=None):
        pass

    def _shadow(self, surf, ox, oy, w=30, lift=0.0):
        if self.shadow:
            k = max(0.5, 1 - lift / 50)
            sh = art.shadow_blob(int(w * k * 1.2), int(11 * k))
            surf.blit(sh, (self.x + ox - sh.get_width() / 2, self.feet() + oy - 6))


class Slime(Enemy):
    kind = "slime"
    w, h = 36, 28
    max_hp = 2

    def __init__(self, x, y):
        super().__init__(x, y)
        self.state = "idle"
        self.timer = random.uniform(0.3, 1.2)
        self.dir = (0.0, 0.0)
        self.hop_t = 0.0
        self.z = 0.0
        self.squash = 0.0

    def think(self, g, dt):
        if self.state == "idle":
            self.timer -= dt
            self.squash = math.sin(self.t * 5) * 0.12
            if self.timer <= 0:
                p = g.player
                if math.hypot(p.x - self.x, p.y - self.y) < 460 and random.random() < 0.8:
                    self.dir = norm(p.x - self.x + random.uniform(-40, 40), p.y - self.y + random.uniform(-40, 40))
                else:
                    a = random.uniform(0, math.tau)
                    self.dir = (math.cos(a), math.sin(a))
                self.state = "hop"
                self.hop_t = 0.0
                self.squash = 0.7
        else:
            self.hop_t += dt
            k = self.hop_t / 0.46
            self.z = math.sin(min(1.0, k) * math.pi) * 22
            self.squash = -0.55 if 0.15 < k < 0.85 else 0.5
            slide(g.room.tm, self, self.dir[0] * 150 * dt, self.dir[1] * 150 * dt)
            if k >= 1:
                self.state = "idle"
                self.z = 0.0
                self.timer = random.uniform(0.55, 1.1)
                self.squash = 0.8
                g.audio.play("land", 0.25, pitch=1.4, cooldown=0.08)

    def draw(self, surf, ox, oy, g=None):
        self._shadow(surf, ox, oy, 34, self.z)
        s = art.slime_frame(self.squash, self.flash > 0)
        surf.blit(s, (self.x + ox - 32, self.feet() + oy - 47 - self.z))


class Crawler(Enemy):
    kind = "crawler"
    w, h = 40, 28
    max_hp = 3

    def __init__(self, x, y):
        super().__init__(x, y)
        self.d = random.choice((1, 2, 0, 3))
        self.turn_cd = 0.0
        self.speed = 88.0
        self.charge = 0.0

    def think(self, g, dt):
        self.turn_cd = max(0.0, self.turn_cd - dt)
        p = g.player
        vx, vy = DIRV[self.d]
        # spot the warden down its lane and rush
        ahead = (p.x - self.x) * vx + (p.y - self.y) * vy
        side = abs((p.x - self.x) * vy) + abs((p.y - self.y) * vx)
        if 0 < ahead < 300 and side < 30:
            self.charge = 0.5
        self.charge = max(0.0, self.charge - dt)
        sp = self.speed * (1.7 if self.charge > 0 else 1.0)
        hx, hy = slide(g.room.tm, self, vx * sp * dt, vy * sp * dt)
        if (hx or hy) and self.turn_cd <= 0:
            options = [d for d in range(4) if d != self.d]
            perp = [d for d in options if DIRV[d][0] * vx + DIRV[d][1] * vy == 0]
            self.d = random.choice(perp if random.random() < 0.8 else options)
            self.turn_cd = 0.25
            self.charge = 0.0
        self.face = self.d

    def draw(self, surf, ox, oy, g=None):
        self._shadow(surf, ox, oy, 40)
        s = art.crawler_frame(self.d, int(self.t * 8) % 2, self.flash > 0)
        surf.blit(s, (self.x + ox - s.get_width() / 2, self.y + oy - s.get_height() / 2 - 2))


class Flower(Enemy):
    kind = "flower"
    w, h = 36, 36
    max_hp = 2
    touch = True
    heavy = 0.0                     # rooted

    def __init__(self, x, y):
        super().__init__(x, y)
        self.cool = random.uniform(1.0, 2.4)
        self.charge = 0.0

    def think(self, g, dt):
        p = g.player
        dist = math.hypot(p.x - self.x, p.y - self.y)
        if self.charge > 0:
            self.charge -= dt
            if self.charge <= 0:
                self.fire(g)
                self.cool = 2.3 if not g.hard else 1.8
            return
        self.cool -= dt
        if self.cool <= 0 and dist < 560 and g.clear_shot(self.x, self.y - 6, p.x, p.y):
            self.charge = 0.65
            g.audio.play("charge", 0.25, pitch=1.6, cooldown=0.3)
        elif self.cool <= 0:
            self.cool = 0.4

    def fire(self, g):
        p = g.player
        ux, uy = norm(p.x - self.x, p.y - self.y - 6)
        shots = [0.0] if not g.hard else [-0.22, 0.0, 0.22]
        for a in shots:
            ca, sa = math.cos(a), math.sin(a)
            vx, vy = ux * ca - uy * sa, ux * sa + uy * ca
            g.room.shots.append(Shot(self.x, self.y - 6, vx * 230, vy * 230, True, 1, "seed"))
        g.audio.play("shoot", 0.35, pitch=0.8, cooldown=0.1)

    def draw(self, surf, ox, oy, g=None):
        self._shadow(surf, ox, oy, 36)
        state = 0
        if self.charge > 0:
            state = 1 if self.charge > 0.28 else 2
        s = art.flower_frame(state, self.flash > 0)
        sway = math.sin(self.t * 2.2) * 1.5
        surf.blit(s, (self.x + ox - 36 + sway, self.feet() + oy - 66))


class Bat(Enemy):
    kind = "bat"
    w, h = 26, 22
    max_hp = 1
    fly = True
    shadow = False

    def __init__(self, x, y):
        super().__init__(x, y)
        self.dir = norm(random.uniform(-1, 1), random.uniform(-1, 1))
        self.turn = random.uniform(0.3, 0.8)
        self.mode = "flutter"
        self.timer = random.uniform(1.5, 3.5)
        self.alt = 0.0

    def think(self, g, dt):
        p = g.player
        self.timer -= dt
        if self.mode == "flutter":
            self.turn -= dt
            if self.turn <= 0:
                self.turn = random.uniform(0.25, 0.8)
                a = random.uniform(0, math.tau)
                self.dir = (math.cos(a), math.sin(a))
                if random.random() < 0.3:
                    self.dir = norm(p.x - self.x, p.y - self.y)
            wob = math.sin(self.t * 9) * 0.6
            vx = self.dir[0] + (-self.dir[1]) * wob
            vy = self.dir[1] + self.dir[0] * wob
            hx, hy = slide(g.room.tm, self, vx * 105 * dt, vy * 105 * dt, True)
            if hx:
                self.dir = (-self.dir[0], self.dir[1])
            if hy:
                self.dir = (self.dir[0], -self.dir[1])
            if self.timer <= 0 and math.hypot(p.x - self.x, p.y - self.y) < 420:
                self.mode = "tell"
                self.timer = 0.5
        elif self.mode == "tell":
            if self.timer <= 0:
                self.mode = "dive"
                self.timer = 0.55
                self.dir = norm(p.x - self.x, p.y - self.y)
                g.audio.play("whoosh", 0.2, pitch=1.6, cooldown=0.15)
        else:
            hx, hy = slide(g.room.tm, self, self.dir[0] * 330 * dt, self.dir[1] * 330 * dt, True)
            if self.timer <= 0 or hx or hy:
                self.mode = "flutter"
                self.timer = random.uniform(2.0, 4.0)

    def draw(self, surf, ox, oy, g=None):
        sh = art.shadow_blob(30, 9)
        surf.blit(sh, (self.x + ox - 15, self.y + oy + 24))
        f = int(self.t * (22 if self.mode == "dive" else 13)) % 2
        if self.mode == "tell":
            f = 0
        s = art.bat_frame(f, self.flash > 0 or (self.mode == "tell" and int(self.t * 20) % 2 == 0))
        jitter = math.sin(self.t * 60) * 2 if self.mode == "tell" else 0
        surf.blit(s, (self.x + ox - 32 + jitter, self.y + oy - 24 + math.sin(self.t * 6) * 2))


class Knight(Enemy):
    kind = "knight"
    w, h = 40, 34
    max_hp = 4
    dmg = 2
    heavy = 0.45

    def __init__(self, x, y):
        super().__init__(x, y)
        self.state = "walk"
        self.timer = 0.0
        self.face = 0
        self.turn_t = 0.0
        self.lunge = (0.0, 0.0)

    def blocked_by_shield(self, dx, dy, kind):
        if kind == "bomb" or self.state in ("recover",):
            return False
        # dx, dy point from the attacker towards the knight; the shield faces back along it
        fx, fy = DIRV[self.face]
        ux, uy = norm(-dx, -dy)
        return fx * ux + fy * uy > 0.5

    def think(self, g, dt):
        p = g.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy)
        if self.state == "walk":
            want = face_of(dx, dy)
            if want != self.face:
                self.turn_t += dt
                if self.turn_t > 0.45:
                    self.face = want
                    self.turn_t = 0.0
            else:
                self.turn_t = 0.0
            if dist < 480:
                ux, uy = norm(dx, dy)
                sp = 62 if not g.hard else 72
                slide(g.room.tm, self, ux * sp * dt, uy * sp * dt)
            if dist < 92 and self.face == face_of(dx, dy):
                self.state = "windup"
                self.timer = 0.55
                g.audio.play("charge", 0.3, pitch=1.2, cooldown=0.4)
        elif self.state == "windup":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "thrust"
                self.timer = 0.26
                self.lunge = DIRV[self.face]
                g.audio.play("whoosh", 0.35, pitch=0.9, cooldown=0.1)
        elif self.state == "thrust":
            self.timer -= dt
            slide(g.room.tm, self, self.lunge[0] * 210 * dt, self.lunge[1] * 210 * dt)
            ar = self.attack_rect()
            if g.player_hurtable() and ar.colliderect(p.hurtbox):
                g.hurt_player(self.dmg, self.x, self.y)
            if self.timer <= 0:
                self.state = "recover"
                self.timer = 1.0
        else:
            self.timer -= dt
            if self.timer <= 0:
                self.state = "walk"

    def attack_rect(self):
        vx, vy = DIRV[self.face]
        return pygame.Rect(int(self.x + vx * 38 - 16), int(self.y + vy * 38 - 16), 32, 32)

    def draw(self, surf, ox, oy, g=None):
        self._shadow(surf, ox, oy, 44)
        pose = {"walk": 0, "windup": 1, "thrust": 2, "recover": 3}[self.state]
        s = art.knight_frame(self.face, pose, self.flash > 0)
        bob = abs(math.sin(self.t * 5)) * 2 if self.state == "walk" else 0
        surf.blit(s, (self.x + ox - 40, self.feet() + oy - 74 - bob))
        if self.state == "windup":
            draw.glow(surf, (self.x + ox, self.y + oy - 10), 44, (255, 160, 90), 0.6 * (0.6 + 0.4 * math.sin(self.t * 30)))


# --------------------------------------------------------------------------- boss
class Boss(Enemy):
    """Blightroot, the corrupted tree guardian: three phases, telegraphed attacks, brief openings."""

    kind = "boss"
    w, h = 124, 112
    max_hp = 36
    dmg = 0
    heavy = 0.0
    touch = False
    shadow = False

    def __init__(self, x, y):
        super().__init__(x, y)
        self.base_y = y + 52                     # sprite ground line
        self.state = "sleep"
        self.timer = 0.0
        self.expose = 0.0
        self.attack = None
        self.last = None
        self.phase = 0
        self.markers: list = []                  # ground telegraphs and eruptions
        self.logs: list = []
        self.mouth = False
        self.intro_t = 0.0
        self.dying = 0.0
        self.hover = 0.0
        self.aux = 0

    def wake(self, g):
        if self.state == "sleep":
            self.state = "intro"
            self.timer = 1.8
            g.shake.add(0.5)
            g.audio.play("boom", 0.7, pitch=0.6)
            g.banner("Blightroot", "The corrupted guardian stirs")

    def phase_for(self):
        if self.hp > 24:
            return 0
        return 1 if self.hp > 12 else 2

    def blocked_by_shield(self, dx, dy, kind):
        return self.expose <= 0 or self.state in ("intro", "shift", "dying")

    def hurt(self, g, dmg, dx, dy, kind="sword"):
        if self.dead or self.state in ("sleep", "dying"):
            return False
        if self.blocked_by_shield(dx, dy, kind):
            g.clink(self.x + random.uniform(-30, 30), self.y - 20, dx, dy)
            if g.armor_hint_cd <= 0:
                g.armor_hint_cd = 3.0
                g.floater(self.x, self.y - 100, "ARMORED - wait for the glow", (255, 230, 150), 16)
            return False
        self.hp -= dmg
        self.flash = 0.12
        g.hit_fx(self.x + random.uniform(-20, 20), self.y - 30, 0, -1)
        g.audio.play("hit", 0.8, pitch=0.7, cooldown=0.05)
        if self.hp <= 0:
            self.hp = 0
            self.state = "dying"
            self.dying = 0.0
            self.markers.clear()
            self.logs.clear()
            g.boss_dying()
        elif self.phase_for() != self.phase:
            self.phase = self.phase_for()
            self.state = "shift"
            self.timer = 2.1
            self.expose = 0.0
            self.markers.clear()
            self.logs.clear()
            g.shake.add(0.7)
            g.flash.trigger((255, 140, 200), 0.4)
            g.audio.play("boom", 0.8, pitch=0.5)
            g.banner("Blightroot rages", "Its bark splits open")
            g.drop_hearts(self.x, self.y + 80, 2)
        return True

    # -- attack scripting
    def choose(self, g):
        pool = ["slam", "fan"]
        if self.phase >= 1:
            pool += ["wall", "summon"]
        if self.phase >= 2:
            pool += ["ring", "logs", "slam"]
        if self.last in pool and len(pool) > 1:
            pool.remove(self.last)
        crawlers = sum(1 for e in g.room.enemies if e.kind == "crawler" and not e.dead)
        if crawlers >= 3 and "summon" in pool:
            pool.remove("summon")
        self.attack = random.choice(pool)
        self.last = self.attack
        self.state = "tell"
        p = g.player
        tele = (1.05, 0.85, 0.7)[self.phase]
        self.timer = tele
        self.aux = 0
        if self.attack == "slam":
            n = 3 + self.phase
            pts = [(p.x, p.y)]
            tries = 0
            while len(pts) < n and tries < 60:
                tries += 1
                qx, qy = random.uniform(120, W.ROOM_W - 120), random.uniform(120, W.ROOM_H - 100)
                if all(math.hypot(qx - a, qy - b) > 130 for a, b in pts) and math.hypot(qx - self.x, qy - self.y) > 110:
                    pts.append((qx, qy))
            for i, (qx, qy) in enumerate(pts):
                self.markers.append(dict(kind="circle", x=qx, y=qy, r=62, t=-(tele + i * 0.14), life=0.0))
            g.audio.play("charge", 0.5, pitch=0.7)
        elif self.attack == "wall":
            cols = list(range(1, 19))
            gap = random.randint(2, 15)
            for c in cols:
                if c in (gap, gap + 1):
                    continue
                self.markers.append(dict(kind="lane", x=c * W.TILE + 32, y=W.ROOM_H / 2, w=W.TILE - 4, h=W.ROOM_H - 40,
                                         t=-tele - 0.1, life=0.0))
            g.audio.play("charge", 0.5, pitch=0.5)
        elif self.attack in ("fan", "ring"):
            self.mouth = True
            g.audio.play("charge", 0.5, pitch=0.9)
        elif self.attack == "summon":
            self.mouth = True
            self.timer = 0.9
            g.audio.play("charge", 0.5, pitch=0.5)
        elif self.attack == "logs":
            rows = random.sample(range(1, 9), 3)
            for k, r in enumerate(rows):
                d = 1 if (k + r) % 2 == 0 else -1
                self.logs.append(dict(y=r * W.TILE + 32, d=d, t=-(tele + 0.25 * k), x=-120 if d > 0 else W.ROOM_W + 120))
            g.audio.play("charge", 0.5, pitch=0.6)

    def fire_attack(self, g):
        p = g.player
        atk = self.attack
        if atk == "fan":
            n = 5 + self.phase * 2
            base = math.atan2(p.y - (self.y - 20), p.x - self.x)
            for i in range(n):
                a = base + (i - (n - 1) / 2) * 0.22
                g.room.shots.append(Shot(self.x, self.y - 20, math.cos(a) * 250, math.sin(a) * 250, True, 1, "spore", 4.0, 9))
            g.audio.play("shoot", 0.5, pitch=0.7)
            self.exposed(g, 1.0)
        elif atk == "ring":
            n = 14
            off = random.uniform(0, 1)
            for i in range(n):
                a = (i + off) * math.tau / n
                g.room.shots.append(Shot(self.x, self.y - 20, math.cos(a) * 230, math.sin(a) * 230, True, 1, "spore", 4.0, 9))
            g.audio.play("shoot", 0.5, pitch=0.6)
            self.aux += 1
            if self.aux < 2:
                self.state = "tell"
                self.timer = 0.55
                return
            self.exposed(g, 1.0)
        elif atk == "summon":
            for _ in range(2):
                for _try in range(20):
                    qx, qy = random.uniform(140, W.ROOM_W - 140), random.uniform(150, W.ROOM_H - 100)
                    if not rect_blocked(g.room.tm, (qx - 20, qy - 14, 40, 28)) and math.hypot(qx - p.x, qy - p.y) > 200:
                        e = Crawler(qx, qy)
                        e.spawn_grace = 1.0
                        g.room.enemies.append(e)
                        g.burst(qx, qy, (214, 70, 128), 14)
                        break
            g.audio.play("pop", 0.6, pitch=0.6)
            self.exposed(g, 0.8)
        else:
            self.state = "act"
            self.timer = 0.9
            return
        self.mouth = False

    def exposed(self, g, bonus=0.0):
        self.mouth = False
        self.state = "exposed"
        self.expose = (2.6, 2.1, 1.7)[self.phase] + bonus
        self.timer = self.expose
        g.audio.play("bell", 0.4, pitch=0.6)

    # -- per frame
    def update(self, g, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.hover += dt
        p = g.player
        st = self.state
        if st == "sleep":
            return
        if st == "intro":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "idle"
                self.timer = 0.9
            return
        if st == "shift":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "idle"
                self.timer = 0.9
            return
        if st == "dying":
            self.dying += dt
            if int(self.dying * 14) != int((self.dying - dt) * 14):
                g.burst(self.x + random.uniform(-60, 60), self.y + random.uniform(-110, 20),
                        random.choice([(255, 214, 100), (140, 230, 110), (255, 140, 220)]), 10)
                g.shake.add(0.12)
            if self.dying > 3.0:
                self.dead = True
                g.boss_defeated(self)
            return
        if st == "idle":
            self.timer -= dt
            if self.timer <= 0:
                self.choose(g)
        elif st == "tell":
            self.timer -= dt
            if self.timer <= 0 and self.attack in ("fan", "ring", "summon"):
                self.fire_attack(g)
            elif self.timer <= 0:
                self.state = "act"
                self.timer = 0.9 if self.attack != "logs" else 2.4
        elif st == "act":
            self.timer -= dt
            if self.timer <= 0:
                self.exposed(g)
        elif st == "exposed":
            self.timer -= dt
            self.expose = max(0.0, self.timer)
            if self.timer <= 0:
                self.state = "idle"
                self.timer = (0.8, 0.6, 0.45)[self.phase]
        self.update_markers(g, dt, p)
        push_out(p, self.rect)

    def update_markers(self, g, dt, p):
        keep = []
        for m in self.markers:
            m["t"] += dt
            if m["t"] >= 0:
                m["life"] += dt
                if m["life"] < 0.18 and m["t"] - dt < 0:
                    g.shake.add(0.2)
                    g.audio.play("land", 0.5, pitch=0.5, cooldown=0.1)
                    g.burst(m["x"], m["y"], (150, 80, 160), 6)
                if 0.04 < m["life"] < 0.4 and g.player_hurtable():
                    if m["kind"] == "circle":
                        hit = math.hypot(p.x - m["x"], p.y - m["y"]) < m["r"] - 6
                    else:
                        hit = abs(p.x - m["x"]) < m["w"] / 2 + 6
                    if hit:
                        g.hurt_player(2, m["x"], m["y"])
            if m["t"] < 0.6:
                keep.append(m)
        self.markers = keep
        keep = []
        for lg in self.logs:
            lg["t"] += dt
            if lg["t"] >= 0:
                lg["x"] += lg["d"] * 430 * dt
                lr = pygame.Rect(int(lg["x"] - 56), int(lg["y"] - 22), 112, 44)
                if g.player_hurtable() and lr.colliderect(p.hurtbox):
                    g.hurt_player(2, lg["x"], lg["y"])
            if -140 < lg["x"] < W.ROOM_W + 140 or lg["t"] < 0:
                keep.append(lg)
        self.logs = keep

    # -- drawing
    def draw_ground(self, surf, ox, oy):
        """Telegraphs: they must read clearly, so they sit under every actor."""
        for m in self.markers:
            if m["t"] < 0:
                k = 1 - min(1.0, -m["t"] / 1.0)
                a = int(70 + 120 * k)
                if m["kind"] == "circle":
                    s = pygame.Surface((int(m["r"] * 2 + 6),) * 2, pygame.SRCALPHA)
                    c = s.get_width() // 2
                    pygame.draw.circle(s, (255, 70, 90, int(a * 0.35)), (c, c), m["r"])
                    pygame.draw.circle(s, (255, 90, 110, a), (c, c), m["r"], 3)
                    pygame.draw.circle(s, (255, 90, 110, a), (c, c), max(2, int(m["r"] * k)), 2)
                    surf.blit(s, (m["x"] + ox - c, m["y"] + oy - c))
                else:
                    s = pygame.Surface((int(m["w"]), int(m["h"])), pygame.SRCALPHA)
                    s.fill((255, 70, 90, int(a * 0.3)))
                    pygame.draw.rect(s, (255, 90, 110, a), s.get_rect(), 2)
                    surf.blit(s, (m["x"] + ox - m["w"] / 2, m["y"] + oy - m["h"] / 2))
        for lg in self.logs:
            if lg["t"] < 0:
                a = int(60 + 90 * (0.5 + 0.5 * math.sin(self.t * 16)))
                s = pygame.Surface((W.ROOM_W, 56), pygame.SRCALPHA)
                s.fill((255, 70, 90, a // 2))
                surf.blit(s, (ox, lg["y"] + oy - 28))
                ax = 60 if lg["d"] > 0 else W.ROOM_W - 60
                pygame.draw.polygon(surf, (255, 120, 130), [(ax + ox, lg["y"] + oy - 16), (ax + ox + 30 * lg["d"], lg["y"] + oy),
                                                            (ax + ox, lg["y"] + oy + 16)])

    def draw(self, surf, ox, oy, g=None):
        flash = self.flash > 0 or (self.state == "shift" and int(self.t * 16) % 2 == 0)
        mouth = self.mouth or self.state == "intro"
        s = art.boss_sprite(self.phase, mouth, flash)
        sway = math.sin(self.hover * 1.6) * 3 if self.state != "dying" else math.sin(self.hover * 40) * 5
        x = self.x + ox
        by = self.base_y + oy
        if self.state == "dying":
            s = s.copy()
            s.set_alpha(max(40, int(255 * (1 - self.dying / 3.4))))
        surf.blit(s, (x - 130 + sway * 0.4, by - 262 - 28 * 0 + abs(sway) * 0.4 - 28))
        if self.expose > 0 and self.state in ("exposed",):
            pulse = 0.65 + 0.35 * math.sin(self.t * 12)
            draw.glow(surf, (x, by - 128), 78, (255, 190, 70), pulse)
            pygame.draw.circle(surf, (255, 236, 150), (x, by - 128), 15)
            pygame.draw.circle(surf, (255, 190, 70), (x, by - 128), 15, 3)
        if self.state == "shift":
            draw.glow(surf, (x, by - 130), 140, (255, 120, 200), 0.6)

    def draw_front(self, surf, ox, oy):
        for m in self.markers:
            if m["t"] >= 0:
                h = max(0.1, min(1.0, 1.0 - abs(m["life"] - 0.2) * 3.0)) if m["life"] < 0.5 else 0.1
                spr = art.root_spike(h)
                if m["kind"] == "circle":
                    surf.blit(spr, (m["x"] + ox - 48, m["y"] + oy - 112))
                else:
                    for yy in range(80, W.ROOM_H, 128):
                        surf.blit(spr, (m["x"] + ox - 48, yy + oy - 112 + 20))
        for lg in self.logs:
            if lg["t"] >= 0:
                s = art.log_sprite()
                if lg["d"] < 0:
                    s = pygame.transform.flip(s, True, False)
                surf.blit(s, (lg["x"] + ox - 60, lg["y"] + oy - 38))
