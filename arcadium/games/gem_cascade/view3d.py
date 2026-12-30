"""Gem Cascade drawn by the engine: the salsabil, the stones on it, and the water that carries them.

The view only reads the game's state; the rules stay in ``game.py`` and are the same in both windows. Moments worth showing arrive
through ``fx``. The place is made on a background thread the first time, and the game waits for it (``loaded``).
"""

from __future__ import annotations

import math
import time

import numpy as np

from ...engine import fx3d
from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Renderer3D
from . import art3d
from . import board as B
from . import game as rules
from .hud3d import Hud, Pictures

RING = 0.45                                         # seconds the wave of a burst lasts


def renderer(ctx, size=(1280, 720)) -> Renderer3D:
    r = Renderer3D(ctx, size, shadow_size=2048, cascades=1)
    r.reflection_plane, r.reflection_scale = 0.0, 0.35
    r.shadow_distance, r.ssao_radius = 9.0, 0.10
    return r


class Kit:
    """What every run shares for as long as the window is open."""

    def __init__(self, host):
        self.ctx = ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.r = renderer(ctx)
        self.skies: dict = {}
        self._sent = False
        self.ahead.ask("fountain", lambda: art3d.Fountain(ctx))

    @property
    def fountain(self) -> art3d.Fountain:
        return self.ahead.get("fountain")

    def want(self, key: str) -> None:
        if key not in self.skies:
            self.ahead.ask(key, lambda: art3d.surroundings(art3d.HOURS[key]))

    def ready(self, key: str, seconds: float) -> bool:
        """True once this hour can be drawn; until then, send about ``seconds``' worth of it to the graphics card."""
        if self._sent and key in self.skies:
            return True
        if not (self.ahead.ready("fountain") and (key in self.skies or self.ahead.ready(key))):
            return False
        threaded = self.ahead.threaded
        end = time.perf_counter() + seconds if threaded else math.inf
        for piece in [*self.fountain.made, self.fountain.stones]:
            while not piece.uploaded:
                if threaded and hasattr(piece, "upload_part"):
                    piece.upload_part()
                else:
                    piece.upload()
                if time.perf_counter() > end:
                    return False
        self._sent = True
        if key not in self.skies:                   # the light can't be cut into slices: it has a frame to itself
            self.skies[key] = art3d.environment(self.ctx, art3d.HOURS[key], self.ahead.get(key))
            self.ahead.drop(key)
            return not threaded
        return True

    def release(self) -> None:
        if not self.ahead.cancel("fountain"):
            self.fountain.release()
        for env in self.skies.values():
            env.release()
        self.r.release()


def pieces(g, t: float, waves=()) -> list:
    """Every stone as ``Fountain.jewels`` takes them: how the rules' moves look on the wall. ``waves``: the rings of ``Water``."""
    out, calm, idle = [], g.reduced_motion, g.phase == "idle"
    pushes = [] if calm else [(q[0], q[1], q[3] * (1 - (1 - q[2] / RING) ** 2), 1 - q[2] / RING) for q in waves if q[3] > 2]
    held = give = None
    if g.pull is not None and g.phase in ("idle", "back"):
        (row, col), dx, dy = g.pull
        there = row + (dy > 0) - (dy < 0), col + (dx > 0) - (dx < 0)
        held, give = (row, col), there if B.in_board(*there) else None
    for p in (p for row in g.grid for p in row):
        if p is None or p.y < -0.95:
            continue
        x, y, sx, away, shine, turn = p.x, p.y, 1.0, 0.0, 0.0, 0.0
        if p.y < 0:                                  # out of the spout
            sx, away = 1 + 0.55 * p.y, -0.05 * p.y
        if p.born < 1:
            sx = max(0.05, rules.out_back(p.born))
            shine = 1.2 * (1 - p.born)
        m = p.mv
        if m is not None and m[6] == "ease" and m[7] <= 0:      # two that change places: one passes in front of the other
            k = min(1.0, m[4] / m[5])
            away = 0.10 * math.sin(k * math.pi) * (1 if m[2] + m[3] > m[0] + m[1] else 0.15)
        if p.pop >= 0:
            k = min(1.0, p.pop / rules.POP_TIME)
            sx = (1 + 0.14 * k / 0.3) if k < 0.3 else 1.14 * max(0.02, 1 - (k - 0.3) / 0.7) ** 0.7
            shine, away = 0.9 * math.sin(min(1.0, k * 1.6) * math.pi / 2), 0.05 * k
            if p.pop_to is not None:                 # drawn into the stone they make together
                x, y = x + (p.pop_to[1] - x) * k * k, y + (p.pop_to[0] - y) * k * k
        elif p.land >= 0 and not calm:
            hard = min(1.0, 0.45 + 0.08 * p.far)     # it knocks against its seat and comes to rest
            turn = 0.05 * hard * math.exp(-7 * p.land) * math.sin(26 * p.land)
            away = 0.045 * hard * math.exp(-9 * p.land) * abs(math.sin(17 * p.land))
        if p.wiggle > 0 and not calm:
            turn += 0.16 * math.sin(p.wiggle * 60) * p.wiggle / 0.3
        cell = round(p.y), round(p.x)
        if g.selected == cell and idle:
            away, shine = 0.045 + (0 if calm else 0.008 * math.sin(t * 5)), 0.25
            turn += 0 if calm else 0.06 * math.sin(t * 3.1)
        if idle and g.hint and cell in g.hint:       # a hint: the two lean towards each other
            other = g.hint[1 - g.hint.index(cell)]
            k = 0.5 - 0.5 * math.cos(t * 5)
            shine += 0.30 * (0.5 if calm else k)
            if not calm:
                x, y, away = x + (other[1] - cell[1]) * 0.15 * k, y + (other[0] - cell[0]) * 0.15 * k, away + 0.03 * k
        if cell == held:                             # it goes where the finger goes, and the other one makes room
            stiff = 1.0 if give else 0.3
            x, y, away = x + dx * stiff, y + dy * stiff, max(away, 0.05)
        elif cell == give:
            x, y = x - dx * 0.4, y - dy * 0.4
        for col, row, far, k in pushes:              # the ring of a bomb shoves what it passes
            off = math.hypot(x - col, y - row)
            shove = 0.22 * k * math.exp(-((off - far) / 0.55) ** 2)
            if off > 0.3 and shove > 0.004:
                x, y, away = x + (x - col) / off * shove, y + (y - row) / off * shove, away + 0.12 * shove
        if p.special:
            shine += 0.22 + (0 if calm else 0.10 * math.sin(t * 3 + p.x))
        if p.kind < 0:
            shine -= 0.22
            turn += 0 if calm else t * 0.35
        out.append((p.kind, p.special, x, y, sx, sx, away, shine, turn))
    return out


class Water:
    """What flies about and what glows for a moment."""

    def __init__(self, amount: float = 1.0):
        self.much = amount
        self.drops = fx3d.Pool(1500, gravity=3.2, drag=0.5)
        self.rng = np.random.default_rng(2)
        self.rings: list = []                       # [column, row, age, how far, colour]

    def splash(self, col: float, row: float, colour, n: int, speed: float) -> None:
        n = int(n * self.much)
        v = self.rng.normal(0, 1, (n, 3)) * (speed, speed, speed * 0.5) + (0, speed * 0.7, speed * 0.6)
        c = np.append(np.asarray(colour, float) * 2.2 + 0.25, 1.0)
        self.drops.spawn(art3d.wall(*art3d.cell(col, row), 0.09) + self.rng.normal(0, 0.03, (n, 3)), v, self.rng.uniform(0.35, 0.9, n), self.rng.uniform(0.005, 0.015, n), c)

    def fx(self, kind: str, *, cell=(0, 0), stone=-1, special=0, far=0.0) -> None:
        colour = art3d.COLOURS[stone] if stone >= 0 else art3d.DIAMOND
        row, col = cell
        if kind == "land":                          # a stone knocks a little water out of its seat
            self.splash(col, row + 0.42, (0.6, 0.85, 1.0), 1 + int(far), 0.10 + 0.03 * min(far, 7.0))
        elif kind == "pop":
            self.splash(col, row, colour, 16, 0.42)
        elif kind == "made":
            self.rings.append([col, row, 0.0, 0.85, colour])
            self.splash(col, row, colour, 14, 0.6)
        elif kind == "fire" and special == B.BOMB:
            self.rings.append([col, row, 0.0, 2.3, (1.0, 0.80, 0.45)])
            self.splash(col, row, art3d.DIAMOND, 46, 0.95)
        elif kind == "fire" and special == B.PRISM:
            self.rings.append([col, row, 0.0, 1.4, art3d.DIAMOND])
        elif kind == "level":
            for x in np.linspace(0, B.N - 1, 10):
                self.splash(x, -0.6, (0.6, 0.85, 1.0), 12, 0.45)

    def update(self, dt: float) -> None:
        self.drops.update(dt)
        for q in self.rings:
            q[2] += dt
        self.rings = [q for q in self.rings if q[2] < RING]

    def draw(self, r, f, g) -> None:
        for b in g.beams:
            f.jet(r, b["h"], b["i"], min(1.0, b["t"] / 0.4))
        for col, row, age, far, colour in self.rings:
            f.wave(r, col, row, far, age / RING, colour)
        for way, age, _c in g.bolts:                # a prism lets light go to every stone it takes, in that stone's colour
            ends = [((x - rules.BX) / rules.CELL - 0.5, (y - rules.BY) / rules.CELL - 0.5) for x, y in (way[0], way[-1])]
            p = g.piece_at(*ends[1])
            f.ray(r, *ends, age / 0.4, art3d.COLOURS[p.kind] if p is not None and p.kind >= 0 else art3d.DIAMOND)
        idx = self.drops.alive
        if len(idx):
            m = np.tile(np.eye(4, dtype=np.float32), (len(idx), 1, 1))
            size = self.drops.scale[idx] * (0.4 + 0.6 * self.drops.fade(idx))
            m[:, 0, 0], m[:, 1, 1], m[:, 2, 2] = size, size * 1.25, size
            m[:, :3, 3] = self.drops.pos[idx]
            r.draw_instanced(f.bead, f.mat["drop"], m, self.drops.color[idx])


def compose(r, f, env, hour, g, water: Water, cam, t: float, full: float, left: float, low: float = 0.0) -> None:
    """The game as it stands, on its wall: everything the renderer has to draw. ``full`` and ``left``: the two glass columns."""
    r.begin(cam, env, lights=f.lights(hour, t), fog=art3d.fog(hour), time=t)
    f.scene(r, hour, t, full, left, surge=g.flow, low=low)
    f.jewels(r, hour, pieces(g, t, water.rings), t)
    water.draw(r, f, g)


def levels(g) -> tuple[float, float]:
    """How full the two glass columns are: the way to the next level, and the time or the swaps that are left."""
    base = rules.goal(g.level - 1) if g.level > 1 else 0
    left = g.time_left / rules.TIMED_START if g.mode == "Timed" else g.moves_left / rules.MOVES_START if g.mode == "Moves" else 0.0
    return min(1.0, max(0.0, (g.shown - base) / (rules.goal(g.level) - base))), min(1.0, left)


def cell_under(cam, size, pos) -> tuple[float, float]:
    """The place on the wall under a point of the window, in cells: (0.5, 0.5) is the middle of the first one."""
    w, h = size
    inv = np.linalg.inv(art3d.WALL) @ np.linalg.inv(cam.projection(w / h) @ cam.view())
    a, b = (inv @ np.array((2 * pos[0] / w - 1, 1 - 2 * pos[1] / h, z, 1.0)) for z in (-1.0, 1.0))
    a, b = a / a[3], b / b[3]
    p = a + (b - a) * ((0.05 - a[2]) / (b[2] - a[2]))
    return (p[0] + art3d.HALF) / art3d.CELL, B.N - p[1] / art3d.CELL


class CascadeView:
    """Draws one run."""

    HOUR = {"Timed": "afternoon", "Moves": "morning", "Zen": "night"}

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("gem_cascade.kit", lambda _ctx: Kit(host))
        self.hour = art3d.HOURS[self.HOUR[game.mode]]
        self.kit.want(self.hour.key)
        self.ui_size = host.gfx.ui_size
        self.water = Water(float(game.app.settings["particles"]))
        self.last_t = None
        self.full, self.left = levels(game)         # the columns, which follow the numbers a little later
        self.show_hud = True
        self.hud = Hud(self, host.gfx.icons, host.shared("gem_cascade.pictures", Pictures))
        self.loaded = self.kit.ready(self.hour.key, 0.0)       # False while the place is still being made: the game waits

    def fx(self, kind: str, **kw) -> None:
        """A moment worth showing: ``land``, ``pop``, ``fire``, ``made`` or ``level``."""
        self.water.fx(kind, **kw)

    # ------------------------------------------------------------------ where things are
    def camera(self, still: bool = False):
        """``still``: without its sway and shake, for pointing at things."""
        g, t = self.game, self.game.time
        sway = (0.0, 0.0)
        if not still and not g.reduced_motion:
            ox, oy = g.shake.offset
            sway = 0.03 * math.sin(t * 0.35) + ox * 0.0012, 0.018 * math.sin(t * 0.27) + oy * 0.0012
        return art3d.camera(self.ui_size[0] / self.ui_size[1], sway)

    def on_board(self, pos) -> tuple[float, float]:
        return cell_under(self.camera(still=True), self.ui_size, pos)

    def project(self, p) -> tuple[float, float]:
        """Where a place in the world is on the screen, in UI pixels."""
        cam, (w, h) = self.camera(still=True), self.ui_size
        q = cam.projection(w / h) @ cam.view() @ np.append(p, 1.0)
        return (q[0] / q[3] * 0.5 + 0.5) * w, (0.5 - q[1] / q[3] * 0.5) * h

    # ------------------------------------------------------------------ the picture
    def draw(self, gfx) -> None:
        g, kit, hour = self.game, self.kit, self.hour
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last_t is None else max(0.0, min(0.1, g.time - self.last_t))
        self.last_t = g.time
        if not self.loaded:
            self.loaded = kit.ready(hour.key, 0.012)
            if not self.loaded:
                self.hud.loading(gfx, dt)
                return
        self.water.update(dt)
        full, left = levels(g)
        k = 1 - math.exp(-dt * 6)
        self.full, self.left = self.full + (full - self.full) * k, self.left + (left - self.left) * k
        frame = gfx.frame(4)
        kit.fountain.stones.rays = 1 if frame.quality.lines < 1000 else 2
        t = 0.0 if g.reduced_motion else g.time
        compose(kit.r, kit.fountain, kit.skies[hour.key], hour, g, self.water, self.camera(), t, self.full, self.left, low=self.hud.low)
        self._marks(kit.r, kit.fountain)
        frame.post = {**DEFAULT_POST, **art3d.POST, "exposure": hour.exposure}
        frame.begin()
        kit.r.render(frame)
        frame.end(gfx.screen)
        if self.show_hud:
            self.hud.draw(gfx, dt)

    def _marks(self, r, f) -> None:
        """Rings round the cell that is pointed at or picked up, and round those it can go to."""
        g = self.game
        if g.lesson is not None and g.lesson[1].mv is None:
            f.rings(r, [(g.lesson[1].x, g.lesson[1].y, 2.0 if g.reduced_motion else 1.6 + 0.8 * math.sin(g.time * 5))])
        if g.phase != "idle" or g.over:
            return
        beat = 1.0 if g.reduced_motion else 0.8 + 0.2 * math.sin(g.time * 7)
        rings = [(c, r, 1.3 * beat) for r, c in g.hint or ()]
        if g.selected is not None:
            r0, c0 = g.selected
            rings = [(c0, r0, 2.4)] + [(c0 + dc, r0 + dr, 0.40) for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0)) if B.in_board(r0 + dr, c0 + dc)]
        if g.input.last_device in ("keyboard", "gamepad"):
            x, y = g.cursor_pos
            rings.append(((x - rules.BX) / rules.CELL - 0.5, (y - rules.BY) / rules.CELL - 0.5, 2.0 * beat))
        elif g.input.last_device == "mouse" and (over := g.cell_at(g.input.mouse_pos)) is not None:
            rings.append((over[1], over[0], 0.75))
        f.rings(r, rings)

    def release(self) -> None:
        self.water.drops.clear()
