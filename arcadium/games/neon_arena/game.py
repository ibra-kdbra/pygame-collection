"""Neon Arena gameplay: twin-stick arena shooter with a warping grid.

The rules live here and in ``waves``, and are the same in both windows. The classic window draws itself below; the engine
window's scene (``view3d``) reads the same state and is told of moments through ``_tell``.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.tween import clamp, out_cubic
from ...gfx import draw, icons, theme
from ...gfx.text import draw_text, draw_vtext
from ...ui import hud
from ..base import GameScene
from . import art
from .grid import WarpGrid
from .waves import WAVES

ARENA = pygame.Rect(40, 90, 1200, 600)
PLAYER_R = 9.0
MOVE_SPEED = 400.0
FIRE_CD = 0.085
BULLET_SPEED = 1000.0
BOMB_BTN = pygame.Rect(1136, 392, 84, 84)
STICK_HINT = {"L": (220, 570), "R": (1060, 570)}
STICK_RADIUS = 70.0
CELL = 80
SCORE_BASE = {"c": 50, "w": 60, "s": 100, "m": 40, "n": 400, "h": 500}
SPAWN_TIME = {"c": 1.0, "w": 1.0, "s": 1.1, "n": 1.3, "h": 1.5}
BOMB_TIME = 0.7
BOMB_RADIUS = 820.0
START_BOMBS = 2
GEOMS_PER_MULT = 10
MAX_MULT = 40
BOMB_EVERY = 25000
LIFE_EVERY = 75000


class Enemy:
    __slots__ = ("kind", "x", "y", "vx", "vy", "r", "hp", "ang", "t", "born", "flash", "a", "b", "segs", "life",
                 "dead", "grace", "mini")

    def __init__(self, kind, x, y):
        self.kind = kind
        self.x, self.y = x, y
        self.vx = self.vy = 0.0
        self.r = {"c": 13.0, "w": 14.0, "s": 19.0, "n": 14.0, "h": 26.0}[kind]
        self.hp = {"c": 1, "w": 1, "s": 3, "n": 3, "h": 14}[kind]
        self.ang = random.uniform(0, math.tau)
        self.t = 0.0
        self.born = 0.0
        self.flash = 0.0
        self.a = random.uniform(0, 6.28)     # per-kind scratch values
        self.b = 0.0
        self.segs: list[list[float]] = []
        self.life = 18.0
        self.dead = False
        self.grace = 0.0
        self.mini = False


class NeonArena(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.waves_mode = mode == "Waves"
        self.view = None                    # the engine window's 3D scene (view3d)
        self.px, self.py = ARENA.centerx, ARENA.centery
        self.pvx = self.pvy = 0.0
        self.aim = -math.pi / 2
        self.lives = 3
        self.bombs = START_BOMBS
        self.alive = True
        self.dead_t = 0.0
        self.invuln = 2.0
        self.fire_cd = 0.0
        self.started = False
        self.kb_used = False
        self.mouse_seen = False
        self.moving = False
        self.firing = False
        self.sticks = {"L": None, "R": None}
        self.fingers: dict = {}             # where fingers are in the engine window, which has no bars at its sides
        self.bomb_req = False
        self.bomb_buf = 0.0
        self.btn_ids: set = set()
        self.bullets: list[list] = []
        self.enemies: list[Enemy] = []
        self.spawns: list[list] = []        # x, y, kind, time left, total, grace flag
        self.queue: list[list] = []         # time, kind, pattern, idx, count, what decides its place
        self.geoms: list[list] = []
        self.delayed: list[list] = []       # time, x, y, colour, radius (snake chain pops)
        self.geom_count = 0
        self.best_mult = 1
        self.kills = 0
        self.bomb_t = -1.0
        self.bomb_hit: set = set()
        self.next_bomb_score = BOMB_EVERY
        self.next_life_score = LIFE_EVERY
        self.play_t = 0.0
        self.dir_t = 1.5
        self.wave = 0
        self.wave_state = "intro"
        self.wave_t = 0.0
        self.banner_t = 0.0
        self.border_pulse = 0.0
        self.hole_hum = 0.0
        self.grid_buckets: dict = {}
        self.dice = random.Random(random.random())       # what comes and where: the same for all who play the same day, however they play
        host = getattr(app, "engine", None)
        if host is None:
            self.grid = WarpGrid(ARENA, 40)
            self.bg = art.make_background((WIDTH, HEIGHT))
        else:
            from .view3d import ArenaView

            self.native = True
            self.view = ArenaView(host, self)
            self.grid = self.view.net
            self.particles.limit = 0        # sparks and splinters are in the 3D scene instead
        self.define_sounds()
        if self.waves_mode:
            self._start_wave(1)
        else:
            self._send(1.2, "c", 3, "edge", 0.3, self.dice)

    # ------------------------------------------------------------------ the engine window
    def draw_gpu(self, gfx) -> None:
        """The engine window: the yard, everything on it, and the HUD (``view3d``)."""
        self.view.draw(gfx)

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    def handle(self, e) -> None:
        if self.view is not None and e.type in (pygame.FINGERDOWN, pygame.FINGERMOTION):
            w, h = self.view.ui_size
            self.fingers[e.finger_id] = (e.x * w, e.y * h)

    def _tell(self, kind: str, **kw) -> bool:
        """Let the engine window's scene react to a moment; False in the classic window, which shows its own."""
        if self.view is None:
            return False
        self.view.event(kind, **kw)
        return True

    # ------------------------------------------------------------------ audio
    def define_sounds(self):
        a = self.audio
        a.define("ne_shot", wave="square", freq=1500, freq_end=700, duration=0.05, attack=0.001, decay=0.03,
                 sustain=0.0, release=0.015, volume=0.05, duty=0.2)
        a.define("ne_pop", wave="noise", freq=1300, freq_end=300, duration=0.1, attack=0.001, decay=0.06,
                 sustain=0.0, release=0.03, volume=0.22, lowpass=0.4)
        a.define("ne_hit", wave="square", freq=700, freq_end=500, duration=0.04, attack=0.001, decay=0.025,
                 sustain=0.0, release=0.01, volume=0.08, duty=0.4)
        a.define("ne_spawn", wave="sine", freq=500, freq_end=900, duration=0.1, attack=0.002, decay=0.06,
                 sustain=0.1, release=0.03, volume=0.1)
        a.define("ne_geom", wave="triangle", freq=1000, duration=0.06, attack=0.001, decay=0.04, sustain=0.0,
                 release=0.015, volume=0.12)
        a.define("ne_bomb", wave="noise", freq=500, freq_end=60, duration=0.7, attack=0.005, decay=0.4,
                 sustain=0.2, release=0.2, volume=0.5, lowpass=0.1)
        a.define("ne_hum", wave="sine", freq=70, freq_end=55, duration=0.4, attack=0.05, decay=0.2, sustain=0.5,
                 release=0.1, volume=0.18, vibrato=1.0, vibrato_rate=9)
        a.warm("ne_shot", "ne_pop", "ne_geom", "ne_hit", "ne_spawn", "explode")

    # ------------------------------------------------------------------ difficulty
    @property
    def level(self) -> float:
        return float(self.wave) if self.waves_mode else 1.0 + self.play_t / 45.0

    @property
    def mult(self) -> int:
        return min(MAX_MULT, 1 + self.geom_count // GEOMS_PER_MULT)

    # ------------------------------------------------------------------ input
    def _read_input(self):
        """Gather move vector, aim angle, fire and bomb from keys, mouse, pad and touch."""
        inp = self.input
        mx = my = 0.0
        keys = inp.key_held
        if keys(pygame.K_a):
            mx -= 1
        if keys(pygame.K_d):
            mx += 1
        if keys(pygame.K_w):
            my -= 1
        if keys(pygame.K_s):
            my += 1
        ax = (1 if keys(pygame.K_RIGHT) else 0) - (1 if keys(pygame.K_LEFT) else 0)
        ay = (1 if keys(pygame.K_DOWN) else 0) - (1 if keys(pygame.K_UP) else 0)
        if mx or my or ax or ay:
            self.kb_used = True
        lx, ly = inp.axes[0], inp.axes[1]
        if math.hypot(lx, ly) > 0.28:
            mx, my = lx, ly
        aim_vec = None
        fire = False
        if ax or ay:
            aim_vec = (ax, ay)
            fire = True
        else:
            rx, ry = inp.right_axis()
            if rx or ry:
                aim_vec = (rx, ry)
                fire = True
        bomb = inp.pressed("action") or inp.pressed("action2") or inp.clicked(3) or self.bomb_req
        self.bomb_req = False
        self._sticks(inp)
        sl, sr = self.sticks["L"], self.sticks["R"]
        unit = 1.0 if self.view is None else 1.5         # pixels of a stick in one of the classic window's
        if sl:
            vx, vy = (sl[2][0] - sl[1][0]) / unit, (sl[2][1] - sl[1][1]) / unit
            d = math.hypot(vx, vy)
            if d > 10:
                k = min(1.0, d / STICK_RADIUS)
                mx, my = vx / d * k, vy / d * k
        if sr and aim_vec is None:
            vx, vy = (sr[2][0] - sr[1][0]) / unit, (sr[2][1] - sr[1][1]) / unit
            if math.hypot(vx, vy) > 16:
                aim_vec = (vx, vy)
                fire = True
        if aim_vec is None and not (sl or sr):
            if inp.mouse_moved or inp.mouse_down(1):
                self.mouse_seen = True
            # (the classic window, which runs on phones too, takes a mouse for a finger until a key is used)
            if self.mouse_seen and (self.kb_used if self.view is None else inp.last_device in ("mouse", "keyboard")):
                at = inp.mouse_pos if self.view is None else self.view.aim(inp.mouse_pos)
                aim_vec = (at[0] - self.px, at[1] - self.py)
                fire = inp.mouse_down(1)
        length = math.hypot(mx, my)
        if length > 1:
            mx, my = mx / length, my / length
        return mx, my, aim_vec, fire, bomb

    def _sticks(self, inp):
        """Floating virtual sticks, driven by fingers or (when no keyboard is used) the mouse."""
        self.fingers = {f: at for f, at in self.fingers.items() if f in inp.touches}
        ptrs = {**inp.touches, **self.fingers}
        started = {f: ptrs.get(f, at) for f, at in inp.touches_started.items()}
        bomb, middle = BOMB_BTN.collidepoint, WIDTH / 2
        if self.view is not None:
            bomb, middle = self.view.hud.bomb_at, self.view.ui_size[0] / 2
        if self.view is None and not inp.touches and not self.kb_used and inp.last_device != "gamepad":
            if inp.mouse_down(1):
                ptrs["m"] = inp.mouse_pos
            if inp.clicked(1):
                started["m"] = inp.mouse_pos
        for side in ("L", "R"):
            st = self.sticks[side]
            if st and st[0] not in ptrs:
                self.sticks[side] = None
        for fid, pos in started.items():
            if bomb(pos):
                self.bomb_req = True
                self.btn_ids.add(fid)
                continue
            side = "L" if pos[0] < middle else "R"
            if self.sticks[side] is None:
                self.sticks[side] = [fid, pos, pos]
        for st in self.sticks.values():
            if st and st[0] in ptrs:
                st[2] = ptrs[st[0]]
        self.btn_ids &= set(ptrs)

    # ------------------------------------------------------------------ main loop
    def update(self, dt):
        super().update(dt)
        if self.view is not None and not self.view.loaded:
            self.play_time = 0.0
            return                          # the yard is still being made: nothing moves until it shows
        self.grid.update(dt)
        self.border_pulse = max(0.0, self.border_pulse - dt * 2.5)
        mx, my, aim_vec, fire, bomb = self._read_input()
        # a press made during a hitstop freeze is kept for a moment instead of being lost
        self.bomb_buf = max(0.0, self.bomb_buf - dt)
        if bomb:
            self.bomb_buf = 0.2
        if self.frozen:
            return
        bomb = self.bomb_buf > 0
        if not self.started and (mx or my or (aim_vec and fire) or bomb or self.input.any_pressed() or self.sticks["L"]
                                 or self.sticks["R"]):
            self.started = True
            self.bomb_buf = 0.0          # the key that starts the run must not also spend a smart bomb
            bomb = False
            self._tell("go")
        if self.over:
            self._update_world(dt)
            return
        if self.started:
            self.play_t += dt
            if self.play_t >= 300 and not self.waves_mode:
                self.unlock("long_stand")
        if self.alive:
            self._update_player(dt, mx, my, aim_vec, fire)
            if bomb and self.bombs > 0 and self.started:
                self.bomb_buf = 0.0
                self._bomb()
        else:
            self.dead_t -= dt
            if self.dead_t <= 0:
                self._respawn()
        if self.started:
            self._update_spawner(dt)
        self._update_world(dt)
        if self.alive and self.invuln <= 0:
            self._player_contacts()
        self._update_wave_state(dt)

    def _update_world(self, dt):
        self.invuln = max(0.0, self.invuln - dt)
        self._build_buckets()
        self._update_enemies(dt)
        self._update_bullets(dt)
        self._update_geoms(dt)
        self._update_bomb(dt)
        self._update_delayed(dt)
        if any(e.dead for e in self.enemies):
            self.enemies = [e for e in self.enemies if not e.dead]
        # the grid reacts to the ship and to every gravity well
        if self.alive:
            self.grid.well(self.px, self.py, 7.0, 70.0)
        for e in self.enemies:
            if e.kind == "h":
                self.grid.well(e.x, e.y, -34.0, 230.0)

    # ------------------------------------------------------------------ player
    def _update_player(self, dt, mx, my, aim_vec, fire):
        tx, ty = mx * MOVE_SPEED, my * MOVE_SPEED
        k = min(1.0, dt * 14.0)
        self.pvx += (tx - self.pvx) * k
        self.pvy += (ty - self.pvy) * k
        for e in self.enemies:
            if e.kind == "h":
                dx, dy = e.x - self.px, e.y - self.py
                d = math.hypot(dx, dy)
                if 1 < d < 300:
                    pull = 340.0 * (1 - d / 300) ** 1.5
                    self.pvx += dx / d * pull * dt
                    self.pvy += dy / d * pull * dt
        self.px += self.pvx * dt
        self.py += self.pvy * dt
        self.px = clamp(self.px, ARENA.x + PLAYER_R, ARENA.right - PLAYER_R)
        self.py = clamp(self.py, ARENA.y + PLAYER_R, ARENA.bottom - PLAYER_R)
        self.moving = math.hypot(self.pvx, self.pvy) > 60
        if aim_vec is not None and (aim_vec[0] or aim_vec[1]):
            want = math.atan2(aim_vec[1], aim_vec[0])
            diff = (want - self.aim + math.pi) % math.tau - math.pi
            self.aim += diff * min(1.0, dt * 30)
        elif self.moving and not self.firing:
            want = math.atan2(self.pvy, self.pvx)
            diff = (want - self.aim + math.pi) % math.tau - math.pi
            self.aim += diff * min(1.0, dt * 6)
        self.firing = bool(fire) and self.started
        self.fire_cd -= dt
        if self.firing and self.fire_cd <= 0:
            self._shoot()

    def _shoot(self):
        self.fire_cd = FIRE_CD
        ca, sa = math.cos(self.aim), math.sin(self.aim)
        for side in (-1, 1):
            a = self.aim + random.uniform(-0.035, 0.035)
            self.bullets.append([self.px + ca * 16 - sa * 6 * side, self.py + sa * 16 + ca * 6 * side,
                                 math.cos(a) * BULLET_SPEED, math.sin(a) * BULLET_SPEED, 1.1])
        self.audio.play("ne_shot", 0.8, pitch=random.choice((0.95, 1.0, 1.06)), cooldown=0.04)
        self.pvx -= ca * 6
        self.pvy -= sa * 6

    def _kill_player(self):
        if not self.alive:
            return
        self.alive = False
        x, y = self.px, self.py
        self.lives -= 1
        self._tell("lost")
        self.shake.add(0.9)
        self.shockwave(x, y, 1.4)
        self.hitstop(0.1)
        self.flash.trigger(theme.WHITE, 0.3)
        self.grid.ring(x, y, 60, 900, 90)
        self.border_pulse = 1.0
        self.audio.play("explode", 1.0)
        self.audio.play("hurt", 0.5)
        self.particles.emit(x, y, 46, theme.WHITE, speed=(80, 520), life=(0.4, 1.1), size=(1.5, 3.4), drag=2.2,
                            kind="spark", colors=[art.PLAYER, theme.CYAN, theme.AMBER])
        self.particles.emit(x, y, 1, theme.WHITE, kind="ring", size=(150, 150), end_size=0.15, life=(0.55, 0.55),
                            speed=(0, 0), drag=0)
        self.geom_count //= 2
        self.dead_t = 1.7
        self.firing = False
        self.sticks = {"L": None, "R": None}
        if self.lives <= 0:
            mins, secs = divmod(int(self.play_t), 60)
            lab = ("Wave", self.wave) if self.waves_mode else ("Level", int(self.level))
            self.game_over(delay=1.6, stats=[lab, ("Enemies", self.kills), ("Best multiplier", f"x{self.best_mult}"),
                                              ("Time", f"{mins}:{secs:02d}")])

    def _respawn(self):
        self.alive = True
        self.px, self.py = ARENA.centerx, ARENA.centery
        self.pvx = self.pvy = 0.0
        self.invuln = 2.6
        self.bombs = START_BOMBS
        x, y = self.px, self.py
        # a soft clear so a new ship never appears inside a swarm
        for e in self.enemies:
            if not e.dead and math.hypot(e.x - x, e.y - y) < 230 and e.kind != "h":
                self._kill_enemy(e, score=False, geoms=False)
        self.spawns = [s for s in self.spawns if math.hypot(s[0] - x, s[1] - y) > 200]
        self._tell("back")
        self.grid.ring(x, y, 34, 700, 80)
        self.particles.emit(x, y, 1, theme.WHITE, kind="ring", size=(120, 120), end_size=0.2, life=(0.5, 0.5),
                            speed=(0, 0), drag=0)
        self.audio.play("pickup", 0.6)

    def _player_contacts(self):
        px, py = self.px, self.py
        rr = PLAYER_R * 0.85
        for e in self.enemies:
            if e.dead or e.born < 0.4 or e.grace > 0:
                continue
            reach = e.r * (0.7 if e.kind in ("c", "w") else 0.85) + rr
            if (e.x - px) ** 2 + (e.y - py) ** 2 <= reach * reach:
                self._kill_player()
                return
            if e.kind == "n":
                for sx, sy in e.segs:
                    if (sx - px) ** 2 + (sy - py) ** 2 <= (7 + rr) ** 2:
                        self._kill_player()
                        return

    # ------------------------------------------------------------------ spawning
    def _send(self, delay, kind, count, pattern, gap, dice):
        """A group of one kind. Where each of them comes is settled now, so nothing that happens before then changes it."""
        for i in range(count):
            self.queue.append([delay + i * gap, kind, pattern, i, count, dice.random()])

    def _pattern_pos(self, pattern, idx, count, seed):
        a, dice = ARENA, random.Random(seed)
        for _ in range(10):
            if pattern == "corners":
                cx = a.x + 50 if idx % 2 == 0 else a.right - 50
                cy = a.y + 50 if (idx // 2) % 2 == 0 else a.bottom - 50
                x, y = cx + dice.uniform(-30, 30), cy + dice.uniform(-30, 30)
            elif pattern == "ring":
                ang = idx / max(1, count) * math.tau
                x = a.centerx + math.cos(ang) * a.w * 0.44
                y = a.centery + math.sin(ang) * a.h * 0.42
            elif pattern == "edge":
                side = dice.randrange(4)
                if side == 0:
                    x, y = dice.uniform(a.x + 40, a.right - 40), a.y + 36
                elif side == 1:
                    x, y = dice.uniform(a.x + 40, a.right - 40), a.bottom - 36
                elif side == 2:
                    x, y = a.x + 36, dice.uniform(a.y + 40, a.bottom - 40)
                else:
                    x, y = a.right - 36, dice.uniform(a.y + 40, a.bottom - 40)
            else:
                x, y = dice.uniform(a.x + 70, a.right - 70), dice.uniform(a.y + 70, a.bottom - 70)
            if not self.alive or math.hypot(x - self.px, y - self.py) > 240:
                break
        return clamp(x, a.x + 24, a.right - 24), clamp(y, a.y + 24, a.bottom - 24)

    def _announce(self, kind, x, y):
        grace = 0.0
        if self.alive and math.hypot(x - self.px, y - self.py) < 120:
            grace = 0.6
        self.spawns.append([x, y, kind, SPAWN_TIME[kind], SPAWN_TIME[kind], grace])

    def _update_spawner(self, dt):
        for q in self.queue:
            q[0] -= dt
        due = [q for q in self.queue if q[0] <= 0]
        if due:
            self.queue = [q for q in self.queue if q[0] > 0]
            for q in due:
                x, y = self._pattern_pos(*q[2:])
                self._announce(q[1], x, y)
        keep = []
        for s in self.spawns:
            s[3] -= dt
            if s[3] <= 0:
                e = Enemy(s[2], s[0], s[1])
                e.grace = s[5]
                self._init_enemy(e)
                self.enemies.append(e)
                self._tell("born", enemy=e)
                self.grid.bump(e.x, e.y, 10)
                self.audio.play("ne_spawn", 0.4, pitch=random.uniform(0.9, 1.2), cooldown=0.05)
                self.particles.emit(e.x, e.y, 8, art.COLORS[e.kind], speed=(40, 160), life=(0.2, 0.4), size=(1.5, 2.5),
                                    drag=3)
            else:
                keep.append(s)
        self.spawns = keep
        if not self.waves_mode:
            self._director(dt)

    def _init_enemy(self, e: Enemy):
        if e.kind == "n":
            n = 9 + min(6, int(self.level))
            e.ang = math.atan2(ARENA.centery - e.y, ARENA.centerx - e.x)
            e.segs = [[e.x - math.cos(e.ang) * 14 * (i + 1), e.y - math.sin(e.ang) * 14 * (i + 1)] for i in range(n)]
        elif e.kind == "h":
            e.life = 16.0
            e.b = float(e.hp)
        elif e.kind == "w":
            a = random.uniform(0, math.tau)
            e.vx, e.vy = math.cos(a) * 120, math.sin(a) * 120
            e.b = random.uniform(1.0, 2.4)

    def _director(self, dt):
        lvl = self.level
        self.dir_t -= dt
        alive = len(self.enemies) + len(self.spawns) + len(self.queue)
        if self.dir_t > 0 or alive >= min(70, 8 + 3 * lvl):
            return
        dice = random.Random(self.dice.random())
        holes = sum(1 for e in self.enemies if e.kind == "h")
        pool = [("c", 5.0)]
        if lvl >= 1.5:
            pool.append(("w", 3.0))
        if lvl >= 2.0:
            pool.append(("s", 2.0))
        if lvl >= 3.0:
            pool.append(("n", 1.5))
        if lvl >= 4.0 and holes < 1 + int(lvl) // 6:
            pool.append(("h", 1.0))
        kind = dice.choices([k for k, _ in pool], [w for _, w in pool])[0]
        count = {"c": 3 + int(lvl * 1.3), "w": 3 + int(lvl), "s": 1 + int(lvl) // 3, "n": 1 + int(lvl) // 6,
                 "h": 1}[kind]
        pattern = dice.choice(("edge", "corners", "ring", "rand")) if kind in ("c", "w") else dice.choice(("edge", "rand"))
        gap = 0.3 if kind in ("c", "w") else 1.0
        self._send(0.0, kind, count, pattern, gap, dice)
        self.dir_t = max(1.5, 4.4 - 0.4 * (lvl - 1)) * dice.uniform(0.8, 1.2)

    # ------------------------------------------------------------------ enemies
    def _build_buckets(self):
        b: dict = {}
        for e in self.enemies:
            if e.dead:
                continue
            b.setdefault((int(e.x) // CELL, int(e.y) // CELL), []).append((e.x, e.y, e.r, e, True))
            if e.kind == "n":
                for sx, sy in e.segs:
                    b.setdefault((int(sx) // CELL, int(sy) // CELL), []).append((sx, sy, 7.0, e, False))
        self.grid_buckets = b

    def _update_enemies(self, dt):
        holes = [e for e in self.enemies if e.kind == "h" and not e.dead]
        speed_up = min(1.6, 1.0 + 0.045 * (self.level - 1))
        px, py = self.px, self.py
        for e in self.enemies:
            if e.dead:
                continue
            e.t += dt
            e.born += dt
            e.grace = max(0.0, e.grace - dt)
            if e.flash > 0:
                e.flash = max(0.0, e.flash - dt)
            k = e.kind
            if k == "c":
                dx, dy = px - e.x, py - e.y
                d = math.hypot(dx, dy) or 1
                sp = 150 * speed_up
                tx, ty = dx / d * sp, dy / d * sp
                # soft separation keeps chasers from stacking into one dot
                cx, cy = int(e.x) // CELL, int(e.y) // CELL
                for ix in (cx - 1, cx, cx + 1):
                    for iy in (cy - 1, cy, cy + 1):
                        for ox_, oy_, _r, other, _h in self.grid_buckets.get((ix, iy), ()):
                            if other is e or other.kind != "c":
                                continue
                            ddx, ddy = e.x - ox_, e.y - oy_
                            dd = ddx * ddx + ddy * ddy
                            if 0 < dd < 700:
                                dist = math.sqrt(dd)
                                tx += ddx / dist * 90
                                ty += ddy / dist * 90
                kk = min(1.0, dt * 2.4)
                e.vx += (tx - e.vx) * kk
                e.vy += (ty - e.vy) * kk
                e.ang = math.atan2(e.vy, e.vx)
            elif k == "w":
                e.b -= dt
                if e.b <= 0:
                    e.b = random.uniform(1.4, 3.0)
                    a = math.atan2(e.vy, e.vx) + random.uniform(-1.2, 1.2)
                    sp = random.uniform(100, 150) * speed_up
                    e.vx, e.vy = math.cos(a) * sp, math.sin(a) * sp
                e.ang += dt * 3.5
                if e.x < ARENA.x + e.r or e.x > ARENA.right - e.r:
                    e.vx = -e.vx
                if e.y < ARENA.y + e.r or e.y > ARENA.bottom - e.r:
                    e.vy = -e.vy
            elif k == "s":
                dx, dy = px - e.x, py - e.y
                d = math.hypot(dx, dy) or 1
                sp = (190 if e.mini else 95) * speed_up
                kk = min(1.0, dt * (3.0 if e.mini else 1.6))
                e.vx += (dx / d * sp - e.vx) * kk
                e.vy += (dy / d * sp - e.vy) * kk
                e.ang += dt * (2.5 if not e.mini else 5.0)
            elif k == "n":
                self._update_snake(e, dt, speed_up)
                continue
            elif k == "h":
                e.life -= dt
                e.ang += dt
                if e.life <= 0:
                    self._kill_enemy(e, score=False, geoms=True)
                continue
            for h in holes:
                if h is e:
                    continue
                dx, dy = h.x - e.x, h.y - e.y
                d = math.hypot(dx, dy)
                if d < 260 and d > 1:
                    pull = 260.0 * (1 - d / 260) ** 1.4
                    e.vx += dx / d * pull * dt
                    e.vy += dy / d * pull * dt
                if d < h.r + e.r * 0.6 and e.born > 0.3 and not e.dead:
                    self._absorb(h, e)
            e.x += e.vx * dt
            e.y += e.vy * dt
            e.x = clamp(e.x, ARENA.x + e.r * 0.6, ARENA.right - e.r * 0.6)
            e.y = clamp(e.y, ARENA.y + e.r * 0.6, ARENA.bottom - e.r * 0.6)

    def _absorb(self, hole: Enemy, e: Enemy):
        e.dead = True
        hole.hp = min(int(hole.b), hole.hp + 1)
        hole.flash = 0.12
        self._tell("swallow", hole=hole, enemy=e)
        self.particles.emit(hole.x, hole.y, 8, art.COLORS[e.kind], speed=(40, 200), life=(0.2, 0.45), size=(1.5, 2.8),
                            drag=3)
        self.audio.play("ne_hit", 0.4, pitch=0.6, cooldown=0.05)

    def _update_snake(self, e: Enemy, dt, speed_up):
        if self.alive:
            want = math.atan2(self.py - e.y, self.px - e.x)
        else:
            want = e.ang
        want += math.sin(e.t * 2.6 + e.a) * 0.8
        diff = (want - e.ang + math.pi) % math.tau - math.pi
        e.ang += clamp(diff, -2.4 * dt, 2.4 * dt)
        sp = 150 * speed_up
        e.x += math.cos(e.ang) * sp * dt
        e.y += math.sin(e.ang) * sp * dt
        # bounce softly off the walls by turning, never by teleporting
        if e.x < ARENA.x + 14 or e.x > ARENA.right - 14 or e.y < ARENA.y + 14 or e.y > ARENA.bottom - 14:
            e.ang = math.atan2(ARENA.centery - e.y, ARENA.centerx - e.x)
        e.x = clamp(e.x, ARENA.x + 8, ARENA.right - 8)
        e.y = clamp(e.y, ARENA.y + 8, ARENA.bottom - 8)
        px, py = e.x, e.y
        for s in e.segs:
            dx, dy = px - s[0], py - s[1]
            d = math.hypot(dx, dy)
            if d > 13:
                s[0] += dx / d * (d - 13)
                s[1] += dy / d * (d - 13)
            px, py = s[0], s[1]

    # ------------------------------------------------------------------ bullets
    def _update_bullets(self, dt):
        holes = [e for e in self.enemies if e.kind == "h" and not e.dead]
        alive = []
        for b in self.bullets:
            for h in holes:
                dx, dy = h.x - b[0], h.y - b[1]
                d = math.hypot(dx, dy)
                if 1 < d < 240:
                    pull = 3200.0 * (1 - d / 240) ** 1.3
                    b[2] += dx / d * pull * dt
                    b[3] += dy / d * pull * dt
                    sp = math.hypot(b[2], b[3])
                    if sp > BULLET_SPEED * 1.2:
                        b[2] *= BULLET_SPEED * 1.2 / sp
                        b[3] *= BULLET_SPEED * 1.2 / sp
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[4] -= dt
            if b[4] <= 0:
                continue
            if not (ARENA.x < b[0] < ARENA.right and ARENA.y < b[1] < ARENA.bottom):
                self._tell("wall", x=clamp(b[0], ARENA.x, ARENA.right), y=clamp(b[1], ARENA.y, ARENA.bottom), way=math.atan2(b[3], b[2]))
                self.particles.emit(clamp(b[0], ARENA.x, ARENA.right), clamp(b[1], ARENA.y, ARENA.bottom), 3,
                                    art.BULLET, speed=(40, 160), life=(0.1, 0.25), size=(1.5, 2.2), drag=4)
                self.grid.bump(clamp(b[0], ARENA.x, ARENA.right), clamp(b[1], ARENA.y, ARENA.bottom), 6)
                self.border_pulse = min(1.0, self.border_pulse + 0.05)
                continue
            if self._bullet_hit(b):
                continue
            alive.append(b)
        self.bullets = alive

    def _bullet_hit(self, b) -> bool:
        cx, cy = int(b[0]) // CELL, int(b[1]) // CELL
        for ix in (cx - 1, cx, cx + 1):
            for iy in (cy - 1, cy, cy + 1):
                for x, y, r, e, vulnerable in self.grid_buckets.get((ix, iy), ()):
                    if e.dead or e.born < 0.2:
                        continue
                    rr = r + 3
                    if (x - b[0]) ** 2 + (y - b[1]) ** 2 <= rr * rr:
                        if vulnerable:
                            self._damage(e, b)
                        else:
                            self._tell("clink", x=b[0], y=b[1], way=math.atan2(b[3], b[2]))
                            self.particles.emit(b[0], b[1], 3, art.COLORS["n"], speed=(60, 200), life=(0.1, 0.25),
                                                size=(1.5, 2.2), kind="spark", drag=4)
                            self.audio.play("ne_hit", 0.3, pitch=0.5, cooldown=0.05)
                        return True
        return False

    def _damage(self, e: Enemy, b):
        e.hp -= 1
        e.flash = 0.1
        col = art.COLORS[e.kind]
        self._tell("hit", enemy=e, x=b[0], y=b[1], way=math.atan2(b[3], b[2]))
        self.particles.emit(b[0], b[1], 4, col, speed=(60, 260), life=(0.12, 0.3), size=(1.5, 2.5), kind="spark",
                            drag=4)
        if e.hp > 0:
            self.grid.bump(e.x, e.y, 8)
            self.audio.play("ne_hit", 0.6, pitch=1.0 + 0.1 * (3 - min(3, e.hp)), cooldown=0.03)
            if e.kind == "s":
                e.vx += b[2] * 0.03
                e.vy += b[3] * 0.03
            return
        if e.kind == "h":
            self.unlock("well_breaker")
        self._kill_enemy(e)

    def _kill_enemy(self, e: Enemy, score=True, geoms=True):
        if e.dead:
            return
        e.dead = True
        self.kills += 1 if score else 0
        if score:
            self.unlock("first_blast")
        col = art.COLORS[e.kind]
        key = "m" if (e.kind == "s" and e.mini) else e.kind
        big = key in ("s", "n", "h")
        self._tell("kill", enemy=e, key=key)
        if score:
            pts = SCORE_BASE[key] * self.mult
            self._add_score(pts, e.x, e.y, col)
        n_drop = {"c": 1, "w": 1, "s": 2, "m": 1, "n": 5, "h": 10}[key]
        if geoms:
            for _ in range(n_drop):
                a = random.uniform(0, math.tau)
                sp = random.uniform(40, 200)
                self.geoms.append([e.x, e.y, math.cos(a) * sp, math.sin(a) * sp, 6.0, random.uniform(0, 6.28)])
        cnt = {"c": 9, "w": 10, "s": 14, "m": 6, "n": 22, "h": 40}[key]
        self.particles.emit(e.x, e.y, cnt, col, speed=(60, 380 if big else 300), life=(0.3, 0.9), size=(1.5, 3.2),
                            drag=2.6, kind="spark", colors=[col, theme.mix(col, theme.WHITE, 0.6), col])
        self.particles.emit(e.x, e.y, 1, col, kind="ring", size=(e.r * 4,) * 2, end_size=0.15, life=(0.3, 0.3),
                            speed=(0, 0), drag=0)
        self.grid.ring(e.x, e.y, {"h": 52, "n": 34, "s": 28}.get(key, 18), 560 if big else 460, 60)
        self.audio.play("ne_pop", 0.7 if not big else 0.9, pitch={"c": 1.0, "w": 0.85, "s": 0.7, "m": 1.3, "n": 0.6,
                                                                  "h": 0.4}[key], cooldown=0.02)
        self.shake.add({"c": 0.0, "w": 0.0, "s": 0.06, "m": 0.0, "n": 0.2, "h": 0.5}[key])
        if big:
            self.hitstop(0.03 if key != "h" else 0.07)
        if e.kind == "s" and not e.mini:
            for i in range(3):
                m = Enemy("s", e.x, e.y)
                m.mini = True
                m.r, m.hp = 10.0, 1
                a = e.ang + i * math.tau / 3 + 0.4
                m.vx, m.vy = math.cos(a) * 260, math.sin(a) * 260
                m.born = 0.25
                m.grace = 0.0
                self.enemies.append(m)
        elif e.kind == "n":
            for i, s in enumerate(e.segs):
                self.delayed.append([0.045 * (i + 1), s[0], s[1], col, 8.0])
            e.segs = []
        elif e.kind == "h":
            self.flash.trigger(art.COLORS["h"], 0.2)
            for o in self.enemies:
                if not o.dead and o is not e and o.kind != "h" and math.hypot(o.x - e.x, o.y - e.y) < 170:
                    self._kill_enemy(o)

    def _update_delayed(self, dt):
        if not self.delayed:
            return
        keep = []
        for d in self.delayed:
            d[0] -= dt
            if d[0] <= 0:
                self._tell("link", x=d[1], y=d[2])
                self.particles.emit(d[1], d[2], 8, d[3], speed=(50, 220), life=(0.2, 0.5), size=(1.5, 2.8), kind="spark",
                                    drag=3)
                self._add_score(25 * self.mult, d[1], d[2], d[3], quiet=True)
                self.audio.play("ne_pop", 0.35, pitch=1.2 + random.uniform(0, 0.4), cooldown=0.03)
                self.grid.bump(d[1], d[2], 8)
            else:
                keep.append(d)
        self.delayed = keep

    # ------------------------------------------------------------------ score, geoms
    def _add_score(self, pts, x, y, col=theme.WHITE, quiet=False):
        self.score += pts
        shown = not quiet and (pts >= 200 or random.random() < 0.45)
        # (the engine window's HUD adds together what belongs together, and shows it all)
        if not self._tell("points", points=pts, x=x, y=y, colour=col) and shown:
            self.floaters.add(x, y - 12, f"+{pts:,}", col, 14 if pts < 500 else 20, 0.7, 36)
        if self.score >= self.next_bomb_score:
            self.next_bomb_score += BOMB_EVERY
            self.bombs = min(5, self.bombs + 1)
            if not self._tell("bonus", what="bomb"):
                self.floaters.add(WIDTH / 2, 130, "Bonus bomb", theme.AMBER, 20, 1.5, 24)
            self.audio.play("powerup", 0.6)
        if self.score >= self.next_life_score:
            self.next_life_score += LIFE_EVERY
            self.lives = min(6, self.lives + 1)
            if not self._tell("bonus", what="ship"):
                self.floaters.add(WIDTH / 2, 160, "Extra ship", theme.LIME, 22, 1.6, 24)
            self.audio.play("win", 0.5)

    def _update_geoms(self, dt):
        keep = []
        for g in self.geoms:
            g[4] -= dt
            if g[4] <= 0:
                continue
            k = math.exp(-2.5 * dt)
            g[2] *= k
            g[3] *= k
            if self.alive:
                dx, dy = self.px - g[0], self.py - g[1]
                d = math.hypot(dx, dy)
                if d < 26:
                    self._collect(g)
                    continue
                if d < 190:
                    pull = 1500.0 * (1 - d / 190) * dt
                    g[2] += dx / d * pull
                    g[3] += dy / d * pull
            g[0] = clamp(g[0] + g[2] * dt, ARENA.x + 4, ARENA.right - 4)
            g[1] = clamp(g[1] + g[3] * dt, ARENA.y + 4, ARENA.bottom - 4)
            keep.append(g)
        self.geoms = keep

    def _collect(self, g):
        old = self.mult
        self.geom_count += 1
        self.audio.play("ne_geom", 0.7, pitch=1.0 + 0.05 * (self.geom_count % 8), cooldown=0.03)
        self._tell("gem", x=g[0], y=g[1])
        self.particles.emit(g[0], g[1], 3, art.GEOM, speed=(30, 120), life=(0.15, 0.3), size=(1.5, 2.2), drag=3)
        if self.mult > old:
            self.best_mult = max(self.best_mult, self.mult)
            if self.mult >= 8:
                self.unlock("multiplier_x8")
            if not self._tell("mult"):
                self.floaters.add(self.px, self.py - 34, f"x{self.mult}", art.GEOM, 20, 0.9, 40)
            self.audio.play("pickup", 0.5, pitch=1.0 + min(0.6, self.mult * 0.03))
        self.best_mult = max(self.best_mult, self.mult)

    # ------------------------------------------------------------------ smart bomb
    def _bomb(self):
        self.bombs -= 1
        self.bomb_t = 0.0
        self.bomb_hit = set()
        self._tell("bomb")
        self.invuln = max(self.invuln, 0.8)
        self.audio.play("ne_bomb", 1.0)
        self.audio.play("explode", 0.6, pitch=0.8)
        self.flash.trigger(theme.WHITE, 0.35, 3.0)
        self.shake.add(0.7)
        self.shockwave(self.px, self.py, 2.0)
        self.hitstop(0.05)
        self.grid.ring(self.px, self.py, 70, 1100, 110)
        self.border_pulse = 1.0

    def _update_bomb(self, dt):
        if self.bomb_t < 0:
            return
        self.bomb_t += dt
        t = self.bomb_t / BOMB_TIME
        if t >= 1.0:
            self.bomb_t = -1.0
            return
        radius = BOMB_RADIUS * out_cubic(t)
        for e in self.enemies:
            if e.dead or id(e) in self.bomb_hit or e.born < 0.1:
                continue
            if math.hypot(e.x - self.px, e.y - self.py) <= radius + e.r:
                self.bomb_hit.add(id(e))
                self._kill_enemy(e)
        self.spawns = [s for s in self.spawns if math.hypot(s[0] - self.px, s[1] - self.py) > radius]

    # ------------------------------------------------------------------ waves mode flow
    def _start_wave(self, n):
        self.wave = n
        self.wave_state = "active"
        self.banner_t = 2.4
        self._tell("wave")
        script = WAVES[n - 1]
        self.queue, dice = [], random.Random(self.dice.random())
        for delay, kind, count, pattern, interval in script:
            self._send(delay + 1.2, kind, count, pattern, interval, dice)
        self.audio.play("pickup", 0.5, pitch=0.9)

    def _update_wave_state(self, dt):
        self.banner_t = max(0.0, self.banner_t - dt)
        if not self.waves_mode or not self.started or self.over:
            return
        if self.wave_state == "active":
            if not self.queue and not self.spawns and not self.enemies:
                self.wave_state = "break"
                self.wave_t = 2.6
                bonus = 250 * self.wave
                self.score += bonus
                if not self._tell("clear", wave=self.wave, bonus=bonus):
                    self.floaters.add(WIDTH / 2, HEIGHT / 2 - 80, f"Wave clear  +{bonus}", theme.LIME, 24, 2.0, 20)
                self.audio.play("win", 0.5)
                self.flash.trigger(theme.LIME, 0.12)
                if self.wave >= 10:
                    self.unlock("wave_ten")
                if self.wave >= len(WAVES):
                    mins, secs = divmod(int(self.play_t), 60)
                    self.game_over(won=True, title="Arena cleared", subtitle="All 20 waves survived", delay=1.4,
                                   stats=[("Waves", self.wave), ("Enemies", self.kills),
                                          ("Best multiplier", f"x{self.best_mult}"), ("Time", f"{mins}:{secs:02d}")])
        elif self.wave_state == "break":
            self.wave_t -= dt
            if self.wave_t <= 0 and not self.over:
                self._start_wave(self.wave + 1)

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        surf.blit(self.bg, (0, 0))
        ox, oy = self.shake.offset
        emphasis = 0.12 * self.border_pulse
        self.grid.draw(surf, ox, oy, emphasis)
        self._draw_border(surf, ox, oy)
        t = self.time
        surf.set_clip(ARENA.inflate(24, 24))
        for g in self.geoms:
            art.draw_geom(surf, g, ox, oy, t)
        for s in self.spawns:
            art.draw_spawn(surf, s, ox, oy, t)
        for e in self.enemies:
            if e.kind == "h":
                art.draw_enemy(surf, e, ox, oy, t)
        for e in self.enemies:
            if e.kind != "h":
                art.draw_enemy(surf, e, ox, oy, t)
        for b in self.bullets:
            art.draw_bullet(surf, b, ox, oy)
        if self.alive:
            blink = self.invuln > 0 and int(t * 14) % 2 == 0
            art.draw_player(surf, self.px, self.py, self.aim, ox, oy, blink, self.moving, t)
            if self.invuln > 0.9:
                pygame.draw.circle(surf, theme.mix(art.BG, theme.CYAN, 0.5), (self.px + ox, self.py + oy), 22, 1)
        if self.bomb_t >= 0:
            self._draw_bomb(surf, ox, oy)
        self.draw_fx(surf, (ox, oy))
        surf.set_clip(None)
        self._draw_hud(surf)
        self._draw_touch(surf)

    def _draw_border(self, surf, ox, oy):
        r = ARENA.move(ox, oy)
        p = self.border_pulse
        col = theme.mix((70, 120, 255), theme.WHITE, p * 0.7)
        pygame.draw.rect(surf, theme.mix(art.BG, col, 0.35), r.inflate(10, 10), 6, border_radius=6)
        pygame.draw.rect(surf, col, r.inflate(4, 4), 2, border_radius=4)

    def _draw_bomb(self, surf, ox, oy):
        t = self.bomb_t / BOMB_TIME
        radius = BOMB_RADIUS * out_cubic(t)
        a = 1.0 - t
        c = theme.mix(art.BG, theme.WHITE, a)
        pygame.draw.circle(surf, c, (self.px + ox, self.py + oy), radius, max(2, int(16 * a)))
        pygame.draw.circle(surf, theme.mix(art.BG, theme.CYAN, a * 0.6), (self.px + ox, self.py + oy), radius * 0.85, 2)

    def _draw_hud(self, surf):
        for i in range(max(0, self.lives)):
            pts = art.xform(art.PLAYER_SHAPE, 58 + i * 34, 34, -math.pi / 2, 0.95)
            pygame.draw.lines(surf, art.PLAYER, True, pts, 2)
        for i in range(self.bombs):
            icons.draw_icon(surf, "bomb", (58 + i * 30, 66), 20, theme.AMBER, 2.2)
        self.draw_score(surf, center=(WIDTH // 2, 36), size=32)
        m = self.mult
        draw_vtext(surf, f"x{m}", (WIDTH // 2 - 6, 72), 17, art.GEOM if m > 1 else theme.TEXT_DIM, anchor="midright",
                   weight=1.1)
        frac = (self.geom_count % GEOMS_PER_MULT) / GEOMS_PER_MULT if m < MAX_MULT else 1.0
        hud.bar(surf, (WIDTH // 2 + 2, 68, 86, 8), frac, art.GEOM)
        if self.waves_mode:
            draw_vtext(surf, f"Wave {max(1, self.wave)} / {len(WAVES)}", (WIDTH - 40, 28), 18, theme.TEXT,
                       anchor="topright", weight=1.15)
            left = len(self.enemies) + len(self.spawns) + len(self.queue)
            draw_vtext(surf, f"{left} left", (WIDTH - 40, 56), 13, theme.TEXT_DIM, anchor="topright")
        else:
            mins, secs = divmod(int(self.play_t), 60)
            draw_vtext(surf, f"Level {int(self.level)}", (WIDTH - 40, 28), 18, theme.TEXT, anchor="topright", weight=1.15)
            draw_vtext(surf, f"{mins}:{secs:02d}", (WIDTH - 40, 56), 13, theme.TEXT_DIM, anchor="topright")
        self.draw_best(surf, (WIDTH - 40, 74), anchor="topright")
        if self.banner_t > 0 and self.waves_mode and self.started:
            a = clamp(self.banner_t / 0.5)
            hud.banner(surf, f"Wave {self.wave}", (WIDTH / 2, HEIGHT / 2 - 120), 26, alpha=int(255 * a))
        if not self.started:
            touch = self.input.last_device == "touch"
            txt = "Touch a stick to start" if touch else "Press a key or click to start"
            self.draw_prompt(surf, txt, y=HEIGHT - 150)
            # one quiet hint row while waiting to start; the How to play panel has the full list
            if touch or not self.kb_used and self.input.last_device == "mouse":
                draw_text(surf, "Left stick moves, right stick aims and fires", (WIDTH / 2, HEIGHT - 108), 13,
                          theme.TEXT_FAINT, anchor="center")
            else:
                hints = [("WASD", "Move"), ("Mouse / arrows", "Aim and fire"), ("Space", "Bomb")]
                hud.keycaps(surf, hints, (WIDTH // 2 - hud.keycaps_width(hints) // 2, HEIGHT - 108))

    def _draw_touch(self, surf):
        inp = self.input
        show = inp.last_device == "touch" or (inp.last_device == "mouse" and not self.kb_used)
        if not show:
            return
        art.draw_stick(surf, self.sticks["L"], "Move", STICK_HINT["L"], theme.CYAN)
        art.draw_stick(surf, self.sticks["R"], "Aim", STICK_HINT["R"], theme.PINK)
        r = BOMB_BTN
        hot = r.collidepoint(inp.mouse_pos) and inp.mouse_down(1)
        draw.circle(surf, (*theme.SURFACE, 220 if not hot else 250), r.center, r.w // 2)
        ready = self.bombs > 0
        col = theme.AMBER if ready else theme.TEXT_FAINT
        draw.circle(surf, col, r.center, r.w // 2, 2)
        icons.draw_icon(surf, "bomb", (r.centerx, r.centery - 2), 30, col, 2.4)
        draw_text(surf, "Bomb", (r.centerx, r.bottom + 14), 13, theme.TEXT_DIM, anchor="center")
