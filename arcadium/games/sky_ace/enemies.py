"""Enemy behaviours for Sky Ace. Coordinates are field-local (0..480 x 0..720)."""

from __future__ import annotations

import math
import random

from ...core.tween import clamp, damp, lerp, out_cubic

FW, FH = 480, 720
GROUND_SPEED = 80.0       # how fast the sea scrolls; ground turrets ride with it


class Enemy:
    kind = "weaver"
    r = 15.0
    base_hp = 1
    score = 100
    drop = 0.07
    ground = False
    big = False

    def __init__(self, g, x, y, hp=None):
        self.x, self.y = float(x), float(y)
        self.hp = self.max_hp = hp if hp is not None else self.base_hp
        self.t = 0.0
        self.flash = 0.0
        self.dead = False
        self.silent = False        # left the screen: no score, no drop
        self.bombed = -1
        self.fire_t = random.uniform(1.0, 2.4)
        self.angle = math.pi / 2   # aiming angle for turrets (screen space, down = pi/2)

    def update(self, g, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)

    def leave_if_offscreen(self, margin=60):
        if self.y > FH + margin or self.y < -400 or self.x < -margin * 2 or self.x > FW + margin * 2:
            self.dead = True
            self.silent = True


class Weaver(Enemy):
    kind = "weaver"
    r = 15
    base_hp = 1
    score = 100
    drop = 0.07

    def __init__(self, g, base_x, phase, amp=110.0, speed=130.0, freq=2.0, hp=None, shoots=False):
        super().__init__(g, base_x, -30, hp)
        self.base_x, self.phase, self.amp, self.speed, self.freq = base_x, phase, amp, speed, freq
        self.shoots = shoots

    def update(self, g, dt):
        super().update(g, dt)
        self.y = -30 + self.speed * self.t
        self.x = self.base_x + self.amp * math.sin(self.freq * self.t + self.phase)
        if self.shoots and 30 < self.y < 480:
            self.fire_t -= dt
            if self.fire_t <= 0:
                self.fire_t = random.uniform(2.4, 3.8) / g.fire_mul
                g.shoot_at(self.x, self.y + 12, 190, "orb")
        self.leave_if_offscreen()


class Diver(Enemy):
    kind = "diver"
    r = 16
    base_hp = 2
    score = 150
    drop = 0.12

    def __init__(self, g, x, target_y, hp=None):
        super().__init__(g, x, -40, hp)
        self.target_y = target_y
        self.state = 0
        self.hover = max(0.55, 1.0 - g.wave * 0.03)
        self.vx = self.vy = 0.0

    def update(self, g, dt):
        super().update(g, dt)
        if self.state == 0:
            self.y += 280 * dt
            if self.y >= self.target_y:
                self.state, self.t = 1, 0.0
        elif self.state == 1:
            self.x += math.sin(self.t * 30) * 24 * dt                # shiver to telegraph the dive
            self.y += (self.target_y - self.y) * min(1.0, dt * 6)
            if self.t >= self.hover:
                a = math.atan2(g.py - self.y, g.px - self.x)
                a = clamp(a, math.pi * 0.25, math.pi * 0.75)           # always dives downwards
                sp = 520 + g.wave * 8
                self.vx, self.vy = math.cos(a) * sp, math.sin(a) * sp
                self.state = 2
                g.audio.play("whoosh", 0.25, cooldown=0.1)
        else:
            self.x += self.vx * dt
            self.y += self.vy * dt
        self.leave_if_offscreen()

    @property
    def warning(self) -> bool:
        return self.state == 1 and int(self.t * 14) % 2 == 0


class Fighter(Enemy):
    kind = "fighter"
    r = 16
    base_hp = 2
    score = 150
    drop = 0.09

    def __init__(self, g, dx, dy, phase=0.0, hp=None, shoots=True, stay=14.0, index=0):
        super().__init__(g, FW / 2 + dx, -80, hp)
        self.dx, self.dy, self.phase, self.stay = dx, dy, phase, stay
        self.shoots = shoots
        self.fire_t = 2.2 + index * 0.25
        self.vy = 0.0

    def update(self, g, dt):
        super().update(g, dt)
        prog = min(1.0, self.t / 2.2)
        base_y = lerp(-90, 160, out_cubic(prog))
        if self.t < self.stay:
            cx = FW / 2 + 90 * math.sin(0.7 * self.t + self.phase)
            self.x = cx + self.dx
            self.y = base_y + self.dy
        else:
            self.vy += 520 * dt
            self.y += self.vy * dt
        if self.shoots and self.t > 2.0 and self.t < self.stay:
            self.fire_t -= dt
            if self.fire_t <= 0:
                self.fire_t = random.uniform(2.6, 3.6) / g.fire_mul
                g.shoot_at(self.x, self.y + 14, 210, "orb")
        self.leave_if_offscreen()


class Turret(Enemy):
    kind = "turret"
    r = 20
    base_hp = 4
    score = 200
    drop = 0.25
    ground = True

    def __init__(self, g, x, hp=None):
        super().__init__(g, x, -40, hp)
        self.fire_t = random.uniform(1.2, 2.2)

    def update(self, g, dt):
        super().update(g, dt)
        self.y += GROUND_SPEED * dt
        want = math.atan2(g.py - self.y, g.px - self.x)
        diff = (want - self.angle + math.pi) % math.tau - math.pi
        self.angle += clamp(diff, -3.5 * dt, 3.5 * dt)
        if 40 < self.y < 560:
            self.fire_t -= dt
            if self.fire_t <= 0:
                self.fire_t = random.uniform(1.8, 2.6) / g.fire_mul
                g.shoot(self.x + math.cos(self.angle) * 26, self.y + math.sin(self.angle) * 26, self.angle, 220, "orb")
                if g.wave >= 9 and random.random() < 0.5:
                    g.shoot(self.x, self.y, self.angle + 0.22, 220, "orb")
                    g.shoot(self.x, self.y, self.angle - 0.22, 220, "orb")
        self.leave_if_offscreen()


class Gunship(Enemy):
    kind = "gunship"
    r = 34
    base_hp = 14
    score = 500
    drop = 1.0
    big = True

    def __init__(self, g, x, hp=None):
        super().__init__(g, x, -70, hp)
        self.cx = x
        self.fire_t = 2.4
        self.volley = 0

    def update(self, g, dt):
        super().update(g, dt)
        ty = 130 + 20 * math.sin(self.t * 0.8)
        self.y = lerp(self.y, ty, min(1.0, dt * 2.0)) if self.t > 0.5 else self.y + 110 * dt
        self.x = self.cx + 120 * math.sin(self.t * 0.55)
        if self.t > 2.0:
            self.fire_t -= dt
            if self.fire_t <= 0:
                self.fire_t = 1.9 / g.fire_mul
                self.volley += 1
                a = math.atan2(g.py - self.y, g.px - self.x)
                if self.volley % 3 == 0:
                    for k in (-1, 0, 1):
                        g.shoot(self.x, self.y + 30, a + k * 0.12, 300, "needle")
                else:
                    for k in (-1, 0, 1):
                        g.shoot(self.x, self.y + 30, a + k * 0.28, 195, "orb")


class Boss(Enemy):
    kind = "boss"
    r = 54
    score = 5000
    drop = 1.0
    big = True

    def __init__(self, g, index):
        hp = int((150 + 70 * index) * (1.3 if g.hard else 1.0))
        super().__init__(g, FW / 2, -140, hp)
        self.index = index
        self.variant = index % 2
        self.phase = 0
        self.invuln = 0.0
        self.entered = False
        self.attack_t = 1.5
        self.attack_t2 = 3.0
        self.spiral = random.uniform(0, math.tau)
        self.cx = FW / 2
        self.dying = 0.0
        self.name = ("DREADNOUGHT", "BEHEMOTH")[self.variant]

    def damage_phase(self) -> int:
        f = self.hp / self.max_hp
        return 0 if f > 0.66 else (1 if f > 0.33 else 2)

    def update(self, g, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.invuln = max(0.0, self.invuln - dt)
        if self.dying > 0:
            self.dying += dt
            self.y += 12 * dt
            return
        if not self.entered:
            k = min(1.0, self.t / 2.6)
            self.y = lerp(-140, 150, out_cubic(k))
            if k >= 1.0:
                self.entered = True
                self.t = 0.0
            return
        new_phase = self.damage_phase()
        if new_phase != self.phase:
            self.phase = new_phase
            self.invuln = 1.1
            self.attack_t = 1.4
            self.attack_t2 = 2.4
            g.boss_phase_change(self)
        speed = 0.45 + 0.18 * self.phase
        self.x = self.cx + 120 * math.sin(self.t * speed)
        self.y = damp(self.y, 150 + 12 * math.sin(self.t * 1.1) + 20 * self.phase, 3, dt)
        if self.invuln > 0.6:
            return
        k = g.fire_mul
        if self.phase == 0:
            self.attack_t -= dt
            if self.attack_t <= 0:
                self.attack_t = 1.55 / k
                a = math.atan2(g.py - self.y, g.px - self.x)
                for i in range(-2, 3):
                    g.shoot(self.x, self.y + 40, a + i * 0.2, 190, "orb")
            self.attack_t2 -= dt
            if self.attack_t2 <= 0:
                self.attack_t2 = 3.4 / k
                a = math.atan2(g.py - self.y, g.px - self.x)
                for sx in (-70, 70):
                    for j in range(3):
                        g.shoot(self.x + sx, self.y + 50, a + (j - 1) * 0.05, 280 + j * 20, "needle")
        elif self.phase == 1:
            self.attack_t -= dt
            if self.attack_t <= 0:
                self.attack_t = 1.9 / k
                n = 16 if not g.hard else 20
                self.spiral += 0.19
                for i in range(n):
                    g.shoot(self.x, self.y + 20, self.spiral + i * math.tau / n, 150, "orb")
            self.attack_t2 -= dt
            if self.attack_t2 <= 0:
                self.attack_t2 = 1.15 / k
                a = math.atan2(g.py - self.y, g.px - self.x)
                for j in (-1, 0, 1):
                    g.shoot(self.x, self.y + 40, a + j * 0.1, 300, "needle")
        else:
            self.attack_t -= dt
            if self.attack_t <= 0:
                self.attack_t = 0.11 / k
                self.spiral += 0.42
                g.shoot(self.x, self.y + 10, self.spiral, 175, "orb")
                g.shoot(self.x, self.y + 10, self.spiral + math.pi, 175, "orb")
            self.attack_t2 -= dt
            if self.attack_t2 <= 0:
                self.attack_t2 = 2.3 / k
                a = math.atan2(g.py - self.y, g.px - self.x)
                for i in range(-3, 4):
                    g.shoot(self.x, self.y + 40, a + i * 0.15, 230, "big" if i == 0 else "orb")
