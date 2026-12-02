"""Circuit Siege simulation: lanes, enemies, towers, projectiles and waves.

No drawing happens here. The scene reads ``Battle.events`` each frame to add
sound and particles, and draws entities straight from the lists below. All
coordinates are in board pixels (the board's top-left is 0, 0).
"""

from __future__ import annotations

import bisect
import math
import random

from . import data
from .data import CELL, ENEMIES, MAX_WAVES, MODES, TOWERS

TICK = 0.1


class Lane:
    """A polyline that enemies walk along, addressed by distance travelled."""

    def __init__(self, pts):
        self.pts = list(pts)
        self.cum = [0.0]
        for a, b in zip(self.pts, self.pts[1:], strict=False):
            self.cum.append(self.cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
        self.length = self.cum[-1]

    def at(self, d: float):
        """Return (x, y, dx, dy) at distance d (clamped to the lane)."""
        d = max(0.0, min(self.length, d))
        i = min(len(self.pts) - 2, max(0, bisect.bisect_right(self.cum, d) - 1))
        a, b = self.pts[i], self.pts[i + 1]
        seg = self.cum[i + 1] - self.cum[i] or 1.0
        t = (d - self.cum[i]) / seg
        return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, (b[0] - a[0]) / seg, (b[1] - a[1]) / seg


class Enemy:
    __slots__ = ("kind", "hp", "max_hp", "shield", "max_shield", "speed", "armor", "d", "lane", "x", "y", "dx", "dy",
                 "slow", "slow_t", "flash", "reward", "leak", "radius", "alive", "shield_t", "heal_t", "phase",
                 "uid", "wob", "healed")

    def __init__(self, kind, lane, lane_idx, d, hp_mult, rew_mult, uid):
        st = ENEMIES[kind]
        self.kind = kind
        self.max_hp = self.hp = st["hp"] * hp_mult
        self.max_shield = self.shield = st["shield"] * hp_mult
        self.speed = st["speed"]
        self.armor = st["armor"]
        self.d = d
        self.lane = lane_idx
        self.x, self.y, self.dx, self.dy = lane.at(d)
        self.slow = 0.0
        self.slow_t = 0.0
        self.flash = 0.0
        self.reward = max(1, round(st["reward"] * rew_mult))
        self.leak = st["leak"]
        self.radius = st["radius"]
        self.alive = True
        self.shield_t = 0.0
        self.heal_t = random.random() * 0.5
        self.phase = 0
        self.uid = uid
        self.wob = random.random() * 6.28
        self.healed = 0.0


class Tower:
    __slots__ = ("kind", "col", "row", "x", "y", "level", "mode", "cd", "angle", "invested", "kills", "tick",
                 "recoil", "pulse", "target_uid")

    def __init__(self, kind, col, row):
        self.kind = kind
        self.col, self.row = col, row
        self.x = col * CELL + CELL / 2
        self.y = row * CELL + CELL / 2
        self.level = 0
        self.mode = "first"
        self.cd = 0.3
        self.angle = -math.pi / 2
        self.invested = TOWERS[kind]["cost"]
        self.kills = 0
        self.tick = random.random() * TICK
        self.recoil = 0.0
        self.pulse = 0.0
        self.target_uid = -1

    @property
    def stats(self) -> dict:
        return TOWERS[self.kind]["levels"][self.level]

    @property
    def range_px(self) -> float:
        return self.stats["range"] * CELL

    @property
    def upgrade_cost(self):
        ups = TOWERS[self.kind]["upgrades"]
        return ups[self.level] if self.level < len(ups) else None

    @property
    def sell_value(self) -> int:
        return int(self.invested * data.SELL_RATIO)


class Shell:
    __slots__ = ("sx", "sy", "tx", "ty", "t", "total", "dmg", "radius", "src")

    def __init__(self, sx, sy, tx, ty, total, dmg, radius, src=None):
        self.src = src
        self.sx, self.sy, self.tx, self.ty = sx, sy, tx, ty
        self.t = 0.0
        self.total = total
        self.dmg = dmg
        self.radius = radius


class Battle:
    def __init__(self, map_def: dict, endless: bool = False):
        self.map = map_def
        self.endless = endless
        self.lanes = [Lane(p) for p in map_def["lane_px"]]
        self.lives = data.START_LIVES
        self.money = map_def["money"]
        self.wave = 0               # last wave launched
        self.max_waves = MAX_WAVES
        self.enemies: list[Enemy] = []
        self.towers: dict[tuple[int, int], Tower] = {}
        self.shells: list[Shell] = []
        self.beams: list[list] = []      # [kind, points, life, max_life, color, width]
        self.queue: list[list] = []      # [time, kind, lane_idx, hp_mult, rew_mult]
        self.clock = 0.0
        self.countdown: float | None = None
        self.wave_open = False
        self.kills = 0
        self.earned = 0
        self.leaked = 0
        self.events: list[tuple] = []
        self._uid = 0
        self._lane_rr = 0
        self.won = False
        self.lost = False
        self.heal_tick = 0.0

    # ------------------------------------------------------------------ board queries
    def buildable(self, col: int, row: int) -> bool:
        if not (0 <= col < data.COLS and 0 <= row < data.ROWS):
            return False
        cell = (col, row)
        return cell not in self.map["path"] and cell not in self.map["blocked"] and cell not in self.towers

    def why_not(self, col: int, row: int) -> str:
        if not (0 <= col < data.COLS and 0 <= row < data.ROWS):
            return ""
        cell = (col, row)
        if cell in self.map["path"]:
            return "Enemy lane"
        if cell in self.map["blocked"]:
            return "Blocked by a chip"
        if cell in self.towers:
            return "Occupied"
        return ""

    # ------------------------------------------------------------------ player actions
    def place(self, kind: str, col: int, row: int):
        if not self.buildable(col, row) or self.money < TOWERS[kind]["cost"]:
            return None
        self.money -= TOWERS[kind]["cost"]
        t = Tower(kind, col, row)
        self.towers[(col, row)] = t
        self.events.append(("build", t))
        return t

    def upgrade(self, t: Tower) -> bool:
        cost = t.upgrade_cost
        if cost is None or self.money < cost:
            return False
        self.money -= cost
        t.invested += cost
        t.level += 1
        t.pulse = 1.0
        self.events.append(("upgrade", t))
        return True

    def sell(self, t: Tower) -> int:
        value = t.sell_value
        self.money += value
        self.towers.pop((t.col, t.row), None)
        self.events.append(("sell", t, value))
        return value

    def cycle_mode(self, t: Tower, step: int = 1) -> str:
        t.mode = MODES[(MODES.index(t.mode) + step) % len(MODES)]
        return t.mode

    # ------------------------------------------------------------------ waves
    @property
    def can_call(self) -> bool:
        return not self.won and not self.lost and (self.endless or self.wave < self.max_waves)

    def call_wave(self) -> int:
        """Launch the next wave. Returns the early-call bonus paid."""
        if not self.can_call:
            return 0
        bonus = 0
        if self.countdown is not None and self.countdown > 0:
            bonus = int(self.countdown * 2)
            self.money += bonus
            self.earned += bonus
        self.countdown = None
        self.wave += 1
        n = self.wave
        hp_mult = data.hp_scale(n, self.endless) * self.map.get("hp", 1.0)
        rew_mult = data.reward_scale(n)
        lanes = len(self.lanes)
        for kind, count, gap, delay in data.wave_groups(n, self.endless):
            for i in range(count):
                lane = (self._lane_rr + i) % lanes if kind != "boss" else 0
                self.queue.append([self.clock + delay + i * gap, kind, lane, hp_mult, rew_mult])
            self._lane_rr += count
        self.queue.sort(key=lambda q: q[0])
        self.wave_open = True
        self.events.append(("wave_start", n, bonus))
        return bonus

    def preview(self, n: int | None = None) -> dict:
        n = n if n is not None else self.wave + 1
        return data.wave_summary(n, self.endless)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        """Advance the simulation by dt seconds (callers keep dt small)."""
        if self.won or self.lost:
            return
        self.clock += dt
        self._spawn()
        self._move_enemies(dt)
        if self.lives <= 0:
            self.lives = 0
            self.lost = True
            return
        self._heal_and_regen(dt)
        for t in self.towers.values():
            self._tower(t, dt)
        self._shells(dt)
        for b in self.beams:
            b[2] -= dt
        if self.beams:
            self.beams = [b for b in self.beams if b[2] > 0]
        if self.enemies:
            self.enemies = [e for e in self.enemies if e.alive]
        self._waves(dt)

    def _spawn(self) -> None:
        q = self.queue
        while q and q[0][0] <= self.clock:
            _, kind, lane_idx, hp_mult, rew_mult = q.pop(0)
            self._uid += 1
            e = Enemy(kind, self.lanes[lane_idx], lane_idx, 0.0, hp_mult, rew_mult, self._uid)
            self.enemies.append(e)
            self.events.append(("spawn", e))

    def _move_enemies(self, dt: float) -> None:
        lanes = self.lanes
        for e in self.enemies:
            if not e.alive:
                continue
            if e.slow_t > 0:
                e.slow_t -= dt
                sp = e.speed * (1 - e.slow)
            else:
                sp = e.speed
            if e.flash > 0:
                e.flash -= dt
            e.d += sp * dt
            lane = lanes[e.lane]
            if e.d >= lane.length:
                e.alive = False
                self.lives -= e.leak
                self.leaked += e.leak
                self.events.append(("leak", e))
                continue
            e.x, e.y, e.dx, e.dy = lane.at(e.d)
        # shared-tail lanes make "first" ambiguous only visually; remaining distance handles it

    def _heal_and_regen(self, dt: float) -> None:
        for e in self.enemies:
            if e.max_shield and e.shield < e.max_shield:
                e.shield_t += dt
                if e.shield_t > 2.5:
                    e.shield = min(e.max_shield, e.shield + e.max_shield * 0.15 * dt)
            if e.kind == "healer" and e.alive:
                e.heal_t -= dt
                if e.heal_t <= 0:
                    e.heal_t = 0.5
                    healed = False
                    r2 = 90 * 90
                    for o in self.enemies:
                        if o is not e and o.alive and o.hp < o.max_hp and (o.x - e.x) ** 2 + (o.y - e.y) ** 2 < r2:
                            o.hp = min(o.max_hp, o.hp + o.max_hp * 0.03)
                            o.healed = 0.4
                            healed = True
                    if healed:
                        self.events.append(("heal", e))
            if e.healed > 0:
                e.healed -= dt

    # ------------------------------------------------------------------ targeting
    def _pick(self, t: Tower, rng: float, exclude=None):
        r2 = rng * rng
        tx, ty = t.x, t.y
        best = None
        best_key = None
        mode = t.mode
        lanes = self.lanes
        for e in self.enemies:
            if not e.alive:
                continue
            dx, dy = e.x - tx, e.y - ty
            d2 = dx * dx + dy * dy
            if d2 > r2 or (exclude and e in exclude):
                continue
            if mode == "first":
                key = lanes[e.lane].length - e.d
            elif mode == "last":
                key = -(lanes[e.lane].length - e.d)
            elif mode == "strong":
                key = -(e.hp + e.shield)
            else:
                key = d2
            if best_key is None or key < best_key:
                best, best_key = e, key
        return best

    # ------------------------------------------------------------------ damage
    def hurt(self, e: Enemy, dmg: float, pierce: bool = False, shield_mult: float = 1.0, src: Tower | None = None):
        if not e.alive:
            return
        if e.armor and not pierce:
            dmg = max(dmg * 0.25, dmg - e.armor)
        e.flash = 0.08
        if e.shield > 0:
            e.shield_t = 0.0
            absorbed = min(e.shield, dmg * shield_mult)
            e.shield -= absorbed
            dmg -= absorbed / shield_mult
            if e.shield <= 0:
                self.events.append(("shield_break", e))
            if dmg <= 0:
                return
        e.hp -= dmg
        if e.kind == "boss" and e.phase == 0 and e.hp < e.max_hp * 0.5:
            e.phase = 1
            e.speed *= 1.3
            self.events.append(("boss_phase", e))
            for i in range(4):
                self.queue.append([self.clock + 0.15 * i, "runner", e.lane, data.hp_scale(self.wave, self.endless) * self.map.get("hp", 1.0), 0.0])
            self.queue.sort(key=lambda q: q[0])
        if e.hp <= 0:
            self._kill(e, src)

    def _kill(self, e: Enemy, src: Tower | None) -> None:
        if not e.alive:
            return
        e.alive = False
        self.kills += 1
        self.money += e.reward
        self.earned += e.reward
        if src is not None:
            src.kills += 1
        self.events.append(("kill", e))
        if e.kind == "splitter":
            lane = self.lanes[e.lane]
            for off in (-10, 0, 10):
                self._uid += 1
                child = Enemy("shard", lane, e.lane, max(0.0, e.d + off), data.hp_scale(self.wave, self.endless) * self.map.get("hp", 1.0) * 0.6,
                              0.5, self._uid)
                self.enemies.append(child)
            self.events.append(("split", e))

    # ------------------------------------------------------------------ towers
    def _tower(self, t: Tower, dt: float) -> None:
        if t.recoil > 0:
            t.recoil = max(0.0, t.recoil - dt * 6)
        if t.pulse > 0:
            t.pulse = max(0.0, t.pulse - dt * 2.5)
        st = t.stats
        if t.kind == "field":
            t.tick -= dt
            if t.tick <= 0:
                t.tick += TICK
                r2 = t.range_px ** 2
                slow, zap = st["slow"], st["dmg"] * TICK
                for e in self.enemies:
                    if e.alive and (e.x - t.x) ** 2 + (e.y - t.y) ** 2 <= r2:
                        if slow >= e.slow or e.slow_t <= 0:
                            e.slow = slow
                        e.slow_t = 0.3
                        if zap:
                            self.hurt(e, zap, pierce=True, src=t)
            t.angle += dt * 1.4
            return
        t.cd -= dt
        if t.cd > 0:
            # keep aiming at the current target while reloading so the barrel looks alive
            return
        tgt = self._pick(t, t.range_px)
        if tgt is None:
            t.cd = 0.0
            return
        t.angle = math.atan2(tgt.y - t.y, tgt.x - t.x)
        t.cd += 1.0 / st["rate"]
        if t.cd < 0:
            t.cd = 0.0
        t.recoil = 1.0
        t.target_uid = tgt.uid
        if t.kind == "pulse":
            self.hurt(tgt, st["dmg"], src=t)
            self.beams.append(["tracer", [(t.x, t.y), (tgt.x, tgt.y)], 0.07, 0.07, TOWERS["pulse"]["color"], 2])
        elif t.kind == "rail":
            self._rail(t, tgt, st)
        elif t.kind == "mortar":
            flight = 0.8
            lane = self.lanes[tgt.lane]
            sp = tgt.speed * (1 - tgt.slow if tgt.slow_t > 0 else 1)
            px, py, _, _ = lane.at(tgt.d + sp * flight)
            self.shells.append(Shell(t.x, t.y, px, py, flight, st["dmg"], st["radius"], t))
        elif t.kind == "arc":
            self._arc(t, tgt, st)
        self.events.append(("fire", t))

    def _rail(self, t: Tower, tgt: Enemy, st: dict) -> None:
        ax, ay = t.x, t.y
        dx, dy = tgt.x - ax, tgt.y - ay
        ln = math.hypot(dx, dy) or 1.0
        ux, uy = dx / ln, dy / ln
        reach = t.range_px
        hits = []
        for e in self.enemies:
            if not e.alive:
                continue
            ex, ey = e.x - ax, e.y - ay
            along = ex * ux + ey * uy
            if along < 0 or along > reach:
                continue
            if abs(ex * uy - ey * ux) <= e.radius + 5:
                hits.append((along, e))
        hits.sort(key=lambda h: h[0])
        n = 0
        for _, e in hits:
            if e is tgt or n < st["pierce"]:
                self.hurt(e, st["dmg"], pierce=True, src=t)
                n += 1
            if n >= st["pierce"]:
                break
        self.beams.append(["rail", [(ax + ux * 14, ay + uy * 14), (ax + ux * reach, ay + uy * reach)], 0.28, 0.28,
                           TOWERS["rail"]["color"], 4])

    def _arc(self, t: Tower, tgt: Enemy, st: dict) -> None:
        hit = [tgt]
        pts = [(t.x, t.y), (tgt.x, tgt.y)]
        cur = tgt
        dmg = st["dmg"]
        self.hurt(tgt, dmg, shield_mult=2.0, src=t)
        for _ in range(st["jumps"] - 1):
            nxt = None
            nd = 70 * 70
            for e in self.enemies:
                if e.alive and e not in hit:
                    d2 = (e.x - cur.x) ** 2 + (e.y - cur.y) ** 2
                    if d2 < nd:
                        nxt, nd = e, d2
            if nxt is None:
                break
            dmg *= 0.82
            hit.append(nxt)
            pts.append((nxt.x, nxt.y))
            self.hurt(nxt, dmg, shield_mult=2.0, src=t)
            cur = nxt
        self.beams.append(["arc", pts, 0.14, 0.14, TOWERS["arc"]["color"], 2])

    def _shells(self, dt: float) -> None:
        if not self.shells:
            return
        keep = []
        for s in self.shells:
            s.t += dt
            if s.t < s.total:
                keep.append(s)
                continue
            r2 = s.radius * s.radius
            for e in self.enemies:
                if e.alive and (e.x - s.tx) ** 2 + (e.y - s.ty) ** 2 <= r2:
                    # nearer to the centre hurts more, but never less than 60%
                    k = 1.0 - 0.4 * math.hypot(e.x - s.tx, e.y - s.ty) / s.radius
                    self.hurt(e, s.dmg * k, src=s.src)
            self.events.append(("splash", s.tx, s.ty, s.radius))
        self.shells = keep

    # ------------------------------------------------------------------ wave flow
    def _waves(self, dt: float) -> None:
        if self.countdown is not None:
            self.countdown -= dt
            if self.countdown <= 0:
                self.call_wave()
                return
        if self.wave_open and not self.queue and not self.enemies:
            self.wave_open = False
            bonus = 20 + 4 * self.wave
            self.money += bonus
            self.earned += bonus
            self.events.append(("wave_clear", self.wave, bonus))
            if not self.endless and self.wave >= self.max_waves:
                self.won = True
                return
        if self.wave > 0 and not self.queue and self.countdown is None and self.can_call:
            self.countdown = 16.0
