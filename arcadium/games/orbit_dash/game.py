"""Orbit Dash gameplay.

An aim line sweeps round the hub. Tap while it passes through a target and the
rider dashes out to it, then snaps back. Every ring of hazards between the hub
and a target has to be crossed twice, so near targets are safe and cheap and
far targets are dangerous and pay more. Grazing a hazard on the way earns a
thread bonus that is only banked once the rider is home again.

Fairness rules the rest of the code relies on:

* the world is fully visible and deterministic while the rider is in flight;
* the only things that change at landing (ring reversals, level-ups) are
  shown at once and the next dash is blocked briefly after a level-up;
* the rings run from the first frame, so the first dash is a real choice.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import CENTER, HEIGHT, WIDTH
from ...core.tween import clamp, damp, lerp_color
from ...gfx import draw, theme
from ...gfx.text import draw_text, draw_vtext
from ...ui import hud
from ..base import GameScene

RING_STEP = 72
RINGS = 4                       # three hazard lanes plus the outer ring that only joins in later
OUTER = RING_STEP * RINGS
PLAYER_R = 11
HAZARD_R = 13
HIT_DIST = PLAYER_R + HAZARD_R - 3       # centre distance that kills
GRAZE_DIST = PLAYER_R + HAZARD_R + 14    # centre distance that counts as a thread
DASH_OUT = 1050.0
DASH_BACK = 820.0
AIM_SPEED = 1.6                 # rad/s, constant so the sweep can be learned
LOCK_PX = 42                    # how close the aim line must pass to a target to lock on
LOCK_GRACE = 0.12               # a tap this soon after the line leaves a target still counts
LEVEL_EVERY = 4                 # targets per level
SETTLE = 0.6                    # seconds the dash is blocked after a level-up
THREAD_CAP = 3                  # thread bonus per dash
GATE_GAP = 58                   # px between the two hazards of a gate: tight, but passable

# Target lanes: radius and value. Farther means more rings to cross and a narrower lock.
LANES = ((108, 1), (180, 2), (OUTER, 3))
STAGE_COLORS = [theme.PINK, theme.CYAN, theme.AMBER, theme.GREEN, theme.VIOLET, theme.ORANGE]
HAZARD_COL = theme.mix(theme.RED, theme.PINK, 0.4)


def plan(level: int, hard: bool):
    """Hazard plan per ring for a level: (count, gate, flip_every). Hard starts two levels in.

    The first level has a single hazard so the first dashes teach the idea; each level after that adds a
    hazard, a gate, a reversing ring or the outer-ring hazard, one new thing at a time.
    """
    lv = level + (2 if hard else 0)
    counts = (1 + (lv >= 4), (lv >= 1) + (lv >= 3) + (lv >= 6), (lv >= 2) + (lv >= 5) + (lv >= 8), int(lv >= 9))
    gates = (False, lv >= 5, lv >= 10, False)
    flips = (5 if lv >= 7 else 0, 4 if lv >= 5 else 0, 3 if lv >= 3 else 0, 0)
    return [(c, g and c >= 2, f) for c, g, f in zip(counts, gates, flips, strict=True)]


def ring_speed(level: int, hard: bool, index: int) -> float:
    """Unsigned angular speed of a ring: inner rings turn faster, everything creeps up with level."""
    base = 0.8 + 0.055 * min(level + (2 if hard else 0), 20) + (0.2 if hard else 0.0)
    return base * (1.25 - index * 0.18)


class Ring:
    """One ring of hazards. Offsets slide and new hazards fade in when a level-up changes the plan."""

    def __init__(self, index: int):
        self.index = index
        self.radius = RING_STEP * (index + 1)
        self.phase = random.uniform(0, math.tau)
        self.dirn = 1 if index % 2 == 0 else -1
        self.speed = 0.0
        self.goal_speed = 0.0
        self.flip_every = 0
        self.gate = False
        self.offs: list[float] = []
        self.goal: list[float] = []
        self.appear: list[float] = []

    def set_plan(self, count: int, gate: bool, flip_every: int, instant: bool = False):
        self.flip_every = flip_every
        self.gate = gate
        goal = [k * math.tau / count for k in range(count)]
        if gate:
            # a tight pair, the others spread over the rest of the ring
            goal[1] = goal[0] + GATE_GAP / self.radius
            rest = count - 2
            for j in range(rest):
                goal[2 + j] = goal[1] + (j + 1) * (math.tau - GATE_GAP / self.radius) / (rest + 1)
        self.goal = goal
        if instant:
            self.offs = list(goal)
            self.appear = [1.0] * count
        else:
            while len(self.offs) < count:
                self.offs.append(goal[len(self.offs)])
                self.appear.append(0.0)

    def step(self, dt: float):
        self.speed = damp(self.speed, self.goal_speed, 9, dt)
        self.phase += self.speed * dt
        for k, g in enumerate(self.goal):
            self.offs[k] += (g - self.offs[k]) * min(1.0, dt * 9)
            self.appear[k] = min(1.0, self.appear[k] + dt * 2.2)

    def hazards(self):
        """Yield (k, x, y, armed) for each hazard; one still fading in cannot hurt."""
        cx, cy = CENTER
        for k, off in enumerate(self.offs):
            a = self.phase + off
            yield k, cx + math.cos(a) * self.radius, cy + math.sin(a) * self.radius, self.appear[k] >= 1.0


class Target:
    __slots__ = ("angle", "lane", "age", "life", "pop")

    def __init__(self, angle: float, lane: int, life: float):
        self.angle = angle
        self.lane = lane
        self.age = 0.0
        self.life = life
        self.pop = 0.0

    @property
    def radius(self) -> int:
        return LANES[self.lane][0]

    @property
    def value(self) -> int:
        return LANES[self.lane][1]

    @property
    def pos(self):
        return CENTER[0] + math.cos(self.angle) * self.radius, CENTER[1] + math.sin(self.angle) * self.radius


def adiff(a: float, b: float) -> float:
    return (a - b + math.pi) % math.tau - math.pi


class OrbitDash(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.hard = mode == "Hard"
        self.started = False
        self.state = "home"      # home | out | back | dead
        self.dist = 0.0
        self.angle = 0.0         # direction of the current dash
        self.limit = OUTER       # how far this dash goes
        self.goal: Target | None = None
        self.aim = -math.pi / 2
        self.landings = 0
        self.taps = 0
        self.collected = 0
        self.level = 0
        self.settle = 0.0
        self.streak = 0
        self.best_streak = 0
        self.home_time = 0.0
        self.misses = 0
        self.max_misses = 2 if self.hard else 3
        self.buffered = 0.0
        self.pending = 0         # thread bonus waiting for the rider to get home
        self.threads = 0
        self.grazed: set[tuple[int, int]] = set()
        self.lock: Target | None = None
        self.lapsed: Target | None = None     # the last target the line left, still valid for a moment
        self.lapsed_for = 0.0
        self.color = STAGE_COLORS[0]
        self.ring_pulse = [0.0] * RINGS
        self.trail: list[tuple[float, float]] = []
        self.rings = [Ring(i) for i in range(RINGS)]
        self._apply_plan(instant=True)
        self.targets: list[Target] = []
        for _ in range(self._slots()):
            self._spawn_target()
        self._static = None
        self.app.audio.warm("coin", "hit", "whoosh", "boom", "tick")

    # ------------------------------------------------------------------ setup
    def _slots(self) -> int:
        return 2 if self.level + (2 if self.hard else 0) < 2 else 3

    def _apply_plan(self, instant: bool = False):
        for ring, (count, gate, flip) in zip(self.rings, plan(self.level, self.hard), strict=True):
            ring.set_plan(count, gate, flip, instant)
            ring.goal_speed = ring.dirn * ring_speed(self.level, self.hard, ring.index)
            if instant:
                ring.speed = ring.goal_speed

    def _spawn_target(self):
        """Add a target in a lane nobody uses, away from the others and from the aim line."""
        used = {t.lane for t in self.targets}
        lanes = [i for i in range(len(LANES)) if i not in used]
        weights = [(1.0, 1.0, 1.0 + 0.15 * min(self.level, 6))[i] for i in lanes]
        lane = random.choices(lanes, weights)[0]
        best, best_gap = self.aim + 2.0, -1.0
        for _ in range(12):
            a = random.uniform(0, math.tau)
            gap = min([abs(adiff(a, t.angle)) for t in self.targets] + [abs(adiff(a, self.aim)) * 0.8 + 0.4])
            if gap > best_gap:
                best, best_gap = a, gap
            if gap > 1.0:
                break
        life = max(7.0, 11.0 - 0.3 * self.level - (1.0 if self.hard else 0.0))
        t = Target(best, lane, life)
        self.targets.append(t)
        self.tweens.to(t, "pop", 1.0, 0.35)

    # ------------------------------------------------------------------ helpers
    @property
    def player_pos(self):
        return (CENTER[0] + math.cos(self.angle) * self.dist, CENTER[1] + math.sin(self.angle) * self.dist)

    def _lock_dist(self, t: Target) -> float:
        """How far the aim line passes from a target (infinite when it is behind the hub)."""
        da = adiff(t.angle, self.aim)
        return math.inf if abs(da) > math.pi / 2 else abs(math.sin(da)) * t.radius

    def _find_lock(self) -> Target | None:
        """The target the aim line passes closest to, if it is near enough to lock on.

        A target that is already locked stays locked while the line is still inside its halo, so two targets
        close together in angle cannot flicker between each other under the player's finger.
        """
        held = self.lock
        if held in self.targets and self._lock_dist(held) < LOCK_PX:
            return held
        best, best_d = None, LOCK_PX
        for t in self.targets:
            d = self._lock_dist(t)
            if d < best_d:
                best, best_d = t, d
        return best

    def streak_window(self) -> float:
        return max(2.4, 3.8 - 0.15 * self.level)

    def dash(self):
        self.started = True
        self.state = "out"
        self.dist = 0.0
        self.taps += 1
        self.grazed.clear()
        self.pending = 0
        goal = self.lock or self.lapsed
        self.goal = goal if goal in self.targets else None      # it may have just run out of time
        if self.goal:
            self.angle, self.limit = self.goal.angle, self.goal.radius
        else:
            self.angle, self.limit = self.aim, OUTER
        self.app.audio.play("whoosh", 0.5)

    def die(self, pos):
        self.state = "dead"
        self.hitstop(0.09)
        self.shake.add(0.6)
        self.shockwave(pos[0], pos[1], 1.2)
        self.flash.trigger(theme.RED, 0.3)
        self.particles.burst(pos[0], pos[1], theme.WHITE, 22, 1.2, colors=[theme.WHITE, self.color, theme.RED])
        self.app.audio.play("boom")
        self.game_over(stats=[("Targets", self.collected), ("Level", self.level + 1),
                              ("Best streak", self.best_streak), ("Threads", self.threads)])

    def strike(self, x: float, y: float):
        """A target ran out of time: that is a miss, and too many end the run."""
        self.misses += 1
        self.streak = 0
        self.particles.burst(x, y, theme.TEXT_FAINT, 8, 0.5)
        self.floaters.add(x, y - 22, "Missed", theme.RED, 16, 0.9)
        self.app.audio.play("error", 0.5)
        self.shake.add(0.1)
        if self.misses >= self.max_misses:
            self.die((x, y))

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        self.color = lerp_color(self.color, STAGE_COLORS[self.level % len(STAGE_COLORS)], min(1.0, dt * 2))
        for i in range(RINGS):
            self.ring_pulse[i] = damp(self.ring_pulse[i], 0.0, 5, dt)
        if self.state == "dead":
            return
        tapped = self.input.tap()
        if tapped:
            self.buffered = 0.1
        self.buffered = max(0.0, self.buffered - dt)
        self.settle = max(0.0, self.settle - dt)
        for ring in self.rings:
            ring.step(dt)
        self.aim = (self.aim + AIM_SPEED * dt) % math.tau
        self._update_lock(dt)
        if self.started:
            self._update_targets(dt)
            if self.state == "dead":
                return
        if self.state == "home":
            if self.started and self.streak:
                # the streak rewards rhythm: wait too long on the hub and it resets
                self.home_time += dt
                if self.home_time > self.streak_window():
                    self._lose_streak()
            if self.buffered > 0 and self.settle <= 0:
                self.buffered = 0.0
                self.dash()
        elif self.state == "out":
            self.dist += DASH_OUT * dt
            if self.dist >= self.limit:
                self.dist = self.limit
                self.arrive()
        elif self.state == "back":
            self.dist -= DASH_BACK * dt
            if self.dist <= 0:
                self.dist = 0
                self.land()
        px, py = self.player_pos
        if self.state != "home":
            self.trail.append((px, py))
        if len(self.trail) > 10 or (self.trail and self.state == "home"):
            self.trail.pop(0)
        if self.state in ("out", "back"):
            self._check_hazards(px, py)

    def _update_lock(self, dt):
        """Tick and pulse the moment the aim line locks onto a target."""
        lock = self._find_lock()
        if lock is not None and lock is not self.lock and self.state == "home":
            self.app.audio.play("tick", 0.4, pitch=1.0 + 0.1 * lock.lane, cooldown=0.1)
            self.particles.emit(*lock.pos, 1, theme.AMBER, speed=(0, 0), life=(0.25, 0.25), size=(14, 14), kind="ring")
        if lock is None and self.lock is not None:
            self.lapsed, self.lapsed_for = self.lock, 0.0
        self.lock = lock
        self.lapsed_for += dt
        if self.lapsed_for > LOCK_GRACE or self.lapsed not in self.targets:
            self.lapsed = None

    def _update_targets(self, dt):
        for t in self.targets[:]:
            t.age += dt
            if t.age >= t.life and t is not self.goal:
                x, y = t.pos
                self.targets.remove(t)
                self.strike(x, y)
                if self.state == "dead":
                    return
                self._spawn_target()

    def _lose_streak(self):
        if self.streak >= 3:
            self.floaters.add(CENTER[0], CENTER[1] - 50, "Streak lost", theme.TEXT_DIM, 14, 0.8)
        self.streak = 0
        self.home_time = 0.0

    def _check_hazards(self, px, py):
        for ring in self.rings:
            for k, hx, hy, armed in ring.hazards():
                if not armed:
                    continue
                d = math.hypot(hx - px, hy - py)
                if d < HIT_DIST:
                    self.die((px, py))
                    return
                if d < GRAZE_DIST and (ring.index, k) not in self.grazed:
                    self.grazed.add((ring.index, k))
                    self.unlock("close_call")
                    if self.pending < THREAD_CAP:
                        self.pending += 1
                        self.floaters.add(px, py - 30, f"Thread +{self.pending}", theme.AMBER, 16, 0.8)
                        self.app.audio.play("zap", 0.5, pitch=1.0 + 0.12 * self.pending)
                        self.particles.sparks(px, py, theme.AMBER, 8)

    def arrive(self):
        """The rider reached the end of its dash: collect the locked target or whiff."""
        t, self.goal = self.goal, None
        self.state = "back"
        self.ring_pulse[RINGS - 1] = 1.0
        if t is None:
            self._lose_streak()
            self.floaters.add(*self.player_pos, "No target", theme.TEXT_DIM, 14, 0.7)
            self.app.audio.play("error", 0.3)
            return
        self.targets.remove(t)
        self.streak += 1
        self.home_time = 0.0
        self.best_streak = max(self.best_streak, self.streak)
        self.collected += 1
        gain = t.value + (self.streak >= 5) + (self.streak >= 10)
        self.score += gain
        self.unlock("first_contact")
        if self.streak >= 10:
            self.unlock("in_rhythm")
        self._score_trophies()
        tx, ty = t.pos
        self.particles.burst(tx, ty, theme.AMBER, 10 + 4 * t.lane, 0.9, colors=[theme.AMBER, theme.WHITE, self.color])
        self.floaters.add(tx, ty - 28, f"+{gain}", theme.WHITE, 22)
        self.app.audio.play("coin", 0.8, pitch=1.0 + min(self.streak, 12) * 0.04)
        self.shake.add(0.05)
        self._spawn_target()

    def land(self):
        """Back on the hub: bank the thread bonus, then reverse rings and level up."""
        self.state = "home"
        self.landings += 1
        if self.pending:
            self.score += self.pending
            self.threads += self.pending
            self.floaters.add(CENTER[0], CENTER[1] - 54, f"Thread bonus +{self.pending}", theme.AMBER, 18, 1.0)
            self.app.audio.play("pickup", 0.6, pitch=1.0 + 0.1 * self.pending)
            if self.pending >= THREAD_CAP:
                self.unlock("needle")
            self.pending = 0
            self._score_trophies()
        flipped = False
        for ring in self.rings:
            if ring.flip_every and self.landings % ring.flip_every == 0:
                ring.dirn = -ring.dirn
                ring.goal_speed = -ring.goal_speed
                ring.speed = -ring.speed
                self.ring_pulse[ring.index] = 1.0
                flipped = True
        if flipped:
            self.app.audio.play("swap", 0.4, pitch=0.9)
        level = self.collected // LEVEL_EVERY
        if level > self.level:
            self._level_up(level)

    def _level_up(self, level: int):
        self.level = level
        self.settle = SETTLE
        self.buffered = 0.0
        self._apply_plan()
        while len(self.targets) < self._slots():
            self._spawn_target()
        if self.misses:
            self.misses -= 1
        self.app.audio.play("powerup", 0.7)
        self.floaters.add(CENTER[0], CENTER[1] - OUTER - 30, f"Level {level + 1}", theme.WHITE, 22, 1.4, 30)
        self.flash.trigger(STAGE_COLORS[level % len(STAGE_COLORS)], 0.2)

    def _score_trophies(self):
        if self.hard and self.score >= 60:
            self.unlock("hard_nerves")

    # ------------------------------------------------------------------ drawing
    def _static_layer(self):
        """Rings and angle ticks never move: render them once per stage colour."""
        key = tuple(STAGE_COLORS[self.level % len(STAGE_COLORS)])
        if self._static is None or self._static[0] != key:
            s = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            for k in range(24):
                a = k * math.tau / 24
                r0 = OUTER + 14
                draw.line(s, (255, 255, 255, 40 if k % 6 == 0 else 20),
                          (CENTER[0] + math.cos(a) * r0, CENTER[1] + math.sin(a) * r0),
                          (CENTER[0] + math.cos(a) * (r0 + 10), CENTER[1] + math.sin(a) * (r0 + 10)), 2)
            for i in range(RINGS):
                draw.circle(s, (*theme.mix(key, theme.WHITE, 0.25), 150), CENTER, RING_STEP * (i + 1), 3)
            self._static = (key, s)
        return self._static[1]

    def _draw_flow(self, surf, ox, oy):
        """Chevrons drifting along each ring show its direction and speed."""
        for ring in self.rings:
            if not ring.offs:
                continue
            sgn = 1 if ring.speed >= 0 else -1
            n = 4 + 2 * ring.index
            for j in range(n):
                a = ring.phase * 0.8 + j * math.tau / n
                p = (CENTER[0] + ox + math.cos(a) * ring.radius, CENTER[1] + oy + math.sin(a) * ring.radius)
                tx, ty = -math.sin(a) * sgn, math.cos(a) * sgn
                nx, ny = math.cos(a), math.sin(a)
                tip = (p[0] + tx * 6, p[1] + ty * 6)
                pygame.draw.lines(surf, theme.mix(theme.BG, self.color, 0.55), False,
                                  [(p[0] - tx * 3 + nx * 5, p[1] - ty * 3 + ny * 5), tip,
                                   (p[0] - tx * 3 - nx * 5, p[1] - ty * 3 - ny * 5)], 2)

    def _draw_target(self, surf, t, ox, oy, locked):
        x, y = t.pos
        x, y = x + ox, y + oy
        left = t.life - t.age
        if left < 2.0 and int(left * 8) % 2 == 0 and t is not self.goal:
            return
        pop = clamp(t.pop)
        r = (8 + 2 * t.lane) * (0.6 + 0.4 * pop) + 1.2 * math.sin(self.time * 7 + t.lane)
        halo = theme.mix(theme.BG, theme.AMBER, 0.9 if locked else 0.28)
        draw.circle(surf, halo, (x, y), LOCK_PX, 2 if locked else 1)
        # time left, as an arc around the target
        frac = clamp(left / t.life)
        if frac > 0.02:
            pygame.draw.arc(surf, theme.mix(theme.BG, theme.AMBER, 0.8 if frac > 0.3 else 1.0),
                            (x - r - 6, y - r - 6, 2 * r + 12, 2 * r + 12), math.pi / 2, math.pi / 2 + math.tau * frac, 3)
        draw.glow(surf, (x, y), int(30 * pop) + 4, theme.AMBER, 0.6 if locked else 0.4)
        draw.circle(surf, theme.AMBER, (x, y), r)
        draw_vtext(surf, str(t.value), (x, y), 7 + t.lane, theme.TEXT_DARK, anchor="center", weight=1.25)

    def _draw_aim(self, surf, ox, oy, lock):
        cx, cy = CENTER[0] + ox, CENTER[1] + oy
        c, s = math.cos(self.aim), math.sin(self.aim)
        ready = self.state == "home" and self.settle <= 0
        if lock is not None and ready:
            end = lock.radius
            col, a = theme.AMBER, 200
        else:
            end = OUTER + 8
            col, a = theme.CYAN, 70 if ready else 28
        draw.line(surf, (*col, a), (cx + c * 30, cy + s * 30), (cx + c * end, cy + s * end), 2)
        # a slim arrowhead on the hub so the heading reads even where the line is faint
        nx, ny = -s, c
        base = (cx + c * 30, cy + s * 30)
        pygame.draw.polygon(surf, theme.mix(theme.BG, col, 0.9 if ready else 0.4),
                            [(cx + c * 47, cy + s * 47), (base[0] + nx * 7, base[1] + ny * 7),
                             (base[0] - nx * 7, base[1] - ny * 7)])

    def draw(self, surf):
        ox, oy = self.shake.offset
        surf.blit(draw.vgradient((WIDTH, HEIGHT), theme.mix(theme.BG_2, self.color, 0.05), theme.BG), (0, 0))
        draw.glow(surf, (CENTER[0] + ox, CENTER[1] + oy), OUTER + 60, self.color, 0.09)
        surf.blit(self._static_layer(), (ox, oy))
        for i, p in enumerate(self.ring_pulse):
            if p > 0.02:
                draw.circle(surf, (*theme.WHITE, int(160 * p)), (CENTER[0] + ox, CENTER[1] + oy),
                            RING_STEP * (i + 1) + 10 * (1 - p), 2)
        self._draw_flow(surf, ox, oy)
        lock = self.lock if self.state == "home" and self.settle <= 0 else None
        for t in self.targets:
            self._draw_target(surf, t, ox, oy, t is lock)
        self._draw_gates(surf, ox, oy)
        for ring in self.rings:
            for _, hx, hy, armed in ring.hazards():
                self._draw_hazard(surf, hx + ox, hy + oy, armed)
        # hub, streak timer, aim
        hub = (CENTER[0] + ox, CENTER[1] + oy)
        draw.circle(surf, theme.SURFACE_2, hub, 22)
        draw.circle(surf, theme.mix(self.color, theme.WHITE, 0.3), hub, 22, 2)
        if self.state == "home" and self.streak and self.started:
            k = clamp(1 - self.home_time / self.streak_window())
            pygame.draw.arc(surf, theme.AMBER, (hub[0] - 29, hub[1] - 29, 58, 58), math.pi / 2,
                            math.pi / 2 + math.tau * k, 3)
        self._draw_aim(surf, ox, oy, lock)
        if self.state != "dead":
            for i, (x, y) in enumerate(self.trail):
                k = (i + 1) / (len(self.trail) + 1)
                draw.circle(surf, theme.mix(theme.BG, theme.CYAN, k), (x + ox, y + oy), PLAYER_R * k)
            px, py = self.player_pos
            draw.glow(surf, (px + ox, py + oy), 28, theme.CYAN, 0.45)
            draw.circle(surf, theme.WHITE, (px + ox, py + oy), PLAYER_R)
        self.draw_fx(surf, (0, 0))
        self._draw_hud(surf)

    def _draw_hazard(self, surf, x, y, armed):
        if armed:
            draw.glow(surf, (x, y), 24, HAZARD_COL, 0.3)
            draw.circle(surf, HAZARD_COL, (x, y), HAZARD_R)
            draw.circle(surf, theme.mix(HAZARD_COL, theme.WHITE, 0.6), (x - 4, y - 4), 4)
        else:
            # still fading in: a hollow ring that cannot hurt yet
            draw.circle(surf, theme.mix(theme.BG, HAZARD_COL, 0.6), (x, y), HAZARD_R, 2)

    def _draw_gates(self, surf, ox, oy):
        """A thin amber bar between the two hazards of a gate marks the thread bonus."""
        for ring in self.rings:
            if ring.gate and len(ring.offs) >= 2:
                a0, a1 = ring.phase + ring.offs[0], ring.phase + ring.offs[1]
                r = ring.radius
                pygame.draw.arc(surf, theme.mix(theme.BG, theme.AMBER, 0.8),
                                (CENTER[0] + ox - r, CENTER[1] + oy - r, 2 * r, 2 * r), -a1, -a0, 3)

    def _draw_hud(self, surf):
        hud.stat(surf, pygame.Rect(32, 28, 140, 72), "Score", self.info.fmt(self.score, self.mode), size=30)
        best = self.best
        if best is not None:
            hud.stat(surf, pygame.Rect(32, 108, 140, 64), "Best", self.info.fmt(best, self.mode), size=22)
        hud.stat(surf, pygame.Rect(WIDTH - 32 - 140, 28, 140, 72), "Level", self.level + 1, size=30)
        tile = hud.tile(surf, pygame.Rect(WIDTH - 32 - 140, 108, 140, 64))
        draw_vtext(surf, "MISSES", (tile.centerx, tile.y + 18), 10, theme.TEXT_FAINT, anchor="center", weight=1.05)
        for i in range(self.max_misses):
            x = tile.centerx + (i - (self.max_misses - 1) / 2) * 26
            used = i < self.misses
            draw.circle(surf, theme.RED if used else theme.SURFACE_3, (x, tile.y + 42), 8, 0 if used else 2)
        if self.streak >= 3:
            hud.stat(surf, pygame.Rect(WIDTH - 32 - 140, 180, 140, 64), "Streak", f"x{self.streak}", size=22)
        if self.pending:
            draw_text(surf, f"Thread +{self.pending} when home", (CENTER[0], 28), 16, theme.AMBER, anchor="midtop")
        if not self.started:
            draw_text(surf, "Tap when the line lights up a target. Far targets pay more.",
                      (CENTER[0], 20), 14, theme.TEXT, anchor="midtop")
            draw_text(surf, "Squeeze past a hazard for a bonus. Missing targets ends the run.",
                      (CENTER[0], 40), 14, theme.TEXT_DIM, anchor="midtop")
            self.draw_prompt(surf, "Tap or press Space to dash", y=HEIGHT - 44)
