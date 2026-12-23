"""Lantern Maze's HUD in the engine window, in UI pixels (1080 tall): the oil and the seconds of light it gives, the
score, the floor, and a map drawn in ink on parchment as you go.

The HUD only reads the game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

import numpy as np
import pygame

from ...core.tween import clamp
from ...engine import procedural, textures
from ...engine.canvas import Strokes
from ...shell import kit
from .game import CLEAR_FOR, EDGE_SHARE, GLOW_RANGE, HUM_RANGE, SWAP_AT

AMBER, RED, CYAN = (255, 196, 112), (255, 92, 92), (112, 224, 255)
GAIN = (CYAN, AMBER)                                    # what a small and a large crystal bring
INK, PAINT, ROUTE = (62, 38, 22), ((0, 118, 150), (190, 104, 0)), (186, 34, 18)
PORTAL_INK = (26, 74, 190)
MARGIN = 70.0                                           # from the edge of a 16:9 picture
MAP = 270.0                                             # the map's side
MAP_Y = 122.0
BAR = 118.0                                             # from "100%" to the oil's bar
NIGHT = (9, 8, 13)


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def veil(t: float) -> float:
    """How much of the portal's light covers the picture, ``t`` seconds after stepping in: all of it while the floors
    change."""
    return ease((t - 0.3) / 0.45) if t < SWAP_AT else 1.0 - ease((t - SWAP_AT) / (CLEAR_FOR - SWAP_AT))


def parchment(size: int = 256) -> np.ndarray:
    """Old paper: mottled, and burnt a little along the edges."""
    a, b = procedural.fbm(size, size, 4, 5, 0.55, 2), procedural.fbm(size, size, 40, 3, 0.6, 3)
    y, x = np.mgrid[0:size, 0:size] / (size - 1)
    edge = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    k = np.clip(0.45 + 0.6 * a + 0.18 * (b - 0.5) - 0.55 * np.exp(-edge * 17) * (0.6 + 0.8 * a), 0, 1)
    out = np.full((size, size, 4), 255, np.uint8)
    out[..., :3] = procedural.colorize(k, [(0.0, (92, 58, 30)), (0.4, (176, 134, 84)), (0.75, (214, 180, 128)), (1.0, (232, 206, 160))])[..., :3]
    return out


class Map:
    """The explorer's own map: brown ink on parchment, only as far as the lantern has shown.

    The ink is kept from frame to frame (``Strokes``) and each newly seen cell only adds to it.
    """

    def __init__(self, paper):
        self.paper = paper
        self.ink, self.wash = Strokes(), Strokes()
        self._for = None                                # what the ink was drawn for: the level, and where on the screen
        self._done = np.zeros(0, bool)

    def _start(self, c, level, x: float, y: float, size: float) -> None:
        now = (id(level), x, y, size, c.scale, c.offset)
        if self._for == now:
            return
        self._for = now
        self.ink, self.wash = Strokes(), Strokes()
        self._done = np.zeros(level.gw * level.gh, bool)
        self.cell = (size - 44) / max(level.gw, level.gh)
        self.ox, self.oy = x + (size - self.cell * level.gw) / 2, y + (size - self.cell * level.gh) / 2
        rnd = np.random.default_rng(7)                  # an unsteady hand: every corner is a little off
        self.jog = rnd.uniform(-0.09, 0.09, (level.gh + 1, level.gw + 1, 2)) * self.cell

    def _corner(self, i: int, j: int) -> tuple:
        dx, dy = self.jog[j, i]
        return self.ox + i * self.cell + dx, self.oy + j * self.cell + dy

    def _add(self, c, level, explored) -> None:
        """Ink in what has been seen since the last time."""
        seen = np.frombuffer(explored, np.uint8) != 0
        new = np.nonzero(seen & ~self._done)[0]
        if not len(new):
            return
        gw, k = level.gw, self.cell
        wide = max(1.6, k * 0.17)
        for at in new.tolist():
            i, j = at % gw, at // gw
            open_here = level.open(i, j)
            if open_here:
                with c.record(self.wash):
                    c.rect(self.ox + i * k, self.oy + j * k, k + 0.4, k + 0.4, (120, 84, 44, 46))
            self._done[at] = True
            # a line between air and stone, once both have been seen
            for di, dj, a, b in ((1, 0, (1, 0), (1, 1)), (-1, 0, (0, 0), (0, 1)), (0, 1, (0, 1), (1, 1)), (0, -1, (0, 0), (1, 0))):
                ni, nj = i + di, j + dj
                if 0 <= ni < gw and 0 <= nj < level.gh and self._done[nj * gw + ni] and level.open(ni, nj) != open_here:
                    with c.record(self.ink):
                        c.line(*self._corner(i + a[0], j + a[1]), *self._corner(i + b[0], j + b[1]), wide, INK)

    def draw(self, c, x: float, y: float, size: float, level, explored, crystals, at, ang: float, t: float = 0.0, a: float = 1.0) -> None:
        self._start(c, level, x, y, size)
        self._add(c, level, explored)
        k, gw = self.cell, level.gw
        c.shadow(x, y, size, size, radius=6, blur=26, color=(0, 0, 0, int(170 * a)))
        c.image(self.paper, x, y, size, size, radius=5)
        c.replay(self.wash)
        c.replay(self.ink)
        for qx, qy, kind in crystals:
            if explored[int(qy) * gw + int(qx)]:
                s = k * (0.6 + 0.16 * kind)
                c.rect(self.ox + qx * k - s / 2, self.oy + qy * k - s / 2, s, s, PAINT[kind], rotation=math.pi / 4)
        ex, ey = level.exit_pos()
        if explored[int(ey) * gw + int(ex)]:
            px, py = self.ox + ex * k, self.oy + ey * k
            c.ring(px, py, k * (0.8 + 0.12 * math.sin(t * 5)), max(1.8, k * 0.17), PORTAL_INK)
            c.circle(px, py, k * 0.24, PORTAL_INK)
        px, py = self.ox + at[0] * k, self.oy + at[1] * k
        r = max(8.0, k * 0.8)
        ca, sa = math.cos(ang), math.sin(ang)
        tip = (px + ca * r, py + sa * r)
        for s in (-1, 1):
            c.line(*tip, px + math.cos(ang + s * 2.5) * r * 0.8, py + math.sin(ang + s * 2.5) * r * 0.8, 3.6, ROUTE)
        c.line(px - ca * r * 0.25, py - sa * r * 0.25, *tip, 3.6, ROUTE)


class Hud:
    def __init__(self, view, host):
        self.view = view
        self.game = view.game
        self.icons = host.shared("icons")
        self.map = Map(host.shared("lantern_maze.paper", lambda ctx: textures.from_array(ctx, parchment(), srgb=True, name="parchment")))
        self.t = 0.0
        self.score = 0.0
        self.pop = kit.Spring(0.0, 260.0)
        self.map_a = 1.0 if self.game.show_map else 0.0
        self.start_a = 1.0
        self.touch_a = 0.0
        self.gain = [0, 0, 9.0]                         # the last crystal: its kind, the oil in it, seconds since
        self.notes: list = []                           # [text, colour, size, age, life]
        self.glow_a = 0.0

    # ------------------------------------------------------------------ where things are, for the pointer
    def _edges(self) -> tuple:
        cx = self.view.ui_size[0] / 2
        half = min(cx, 960.0) - MARGIN                  # a wide screen keeps it all near the middle
        return cx - half, cx + half

    def map_rect(self) -> pygame.Rect:
        """The map, or the button that brings it back."""
        right = self._edges()[1]
        if self.game.show_map:
            return pygame.Rect(round(right - MAP), round(MAP_Y), round(MAP), round(MAP) + 46)
        return pygame.Rect(round(right - 150), round(MAP_Y), 150, 46)

    def turn_rect(self) -> pygame.Rect:
        return pygame.Rect(round(self._edges()[0]), 134, 226, 52)

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        if kind == "crystal":
            big = kw["at"][2]
            self.gain = [big, kw["oil"], 0.0]
            self.notes = [*self.notes[-3:], [f"+{kw['points']}", GAIN[big], 40, 0.0, 1.1]]
            self.pop.velocity += 6.0
        elif kind == "portal":
            self.pop.velocity += 9.0

    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        self.score = kit.damp(self.score, g.score, 8, dt)
        self.pop.update(dt)
        self.gain[2] += dt
        self.map_a = kit.damp(self.map_a, 1.0 if g.show_map else 0.0, 14, dt)
        self.start_a = kit.damp(self.start_a, 0.0 if g.started else 1.0, 7, dt)
        self.touch_a = kit.damp(self.touch_a, 1.0 if self._pointer() else 0.0, 8, dt)
        for n in self.notes:
            n[3] += dt
        self.notes = [n for n in self.notes if n[3] < n[4]]

    def _pointer(self) -> bool:
        return self.game.input.last_device in ("mouse", "touch") and self.game.state == "play"

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g, v = self.game, self.view
        W, H = v.ui_size
        c = gfx.begin_ui()
        cover = veil(g.state_t) if g.state == "cleared" else 0.0
        self._glow(c, W, H, dt)
        if g.state == "dying" and g.dim > 0:
            c.rect(0, 0, W, H, (0, 0, 0, int(255 * g.dim)))
        if cover > 0:                                   # the portal's light closing over you: blue, never a white flash
            c.rect(0, 0, W, H, (34, 74, 176, int(255 * cover)))
            c.glow(W / 2, H / 2, H * 0.95, (150, 200, 255, int(170 * cover)), softness=H * 0.95)
        if v.show_hud:
            shown = 1.0 if g.state != "cleared" else clamp(1.0 - g.state_t / 0.35) if g.state_t < SWAP_AT else 1.0 - cover
            if shown > 0.0:                             # the strip makes way for the portal's light, and is back with the floor
                self._strip(c, W, shown)
            self._notes(c, W, H)
            self._banners(c, W, H)
            if self.start_a > 0.02:
                self._first(c, W, H)
            if self.touch_a > 0.02:
                self._touch(c, W, H)
        c.end()

    def _glow(self, c, W: float, H: float, dt: float) -> None:
        """Explorer only: a blue breath at the side the portal is on, once it is near and out of sight."""
        g = self.game
        k = 0.0
        if not g.hard and g.state == "play" and g.started:
            k = max(0.0, 1.0 - (1.0 - g.exit_close) * HUM_RANGE / GLOW_RANGE)
            if k > 0.0 and self.view.portal_in_sight():
                k = 0.0                                 # its own light says it better
        self.glow_a = kit.damp(self.glow_a, k, 5, dt)
        if self.glow_a < 0.01:
            return
        b = g.exit_bearing
        # ahead, it is where the portal is; behind you, it keeps to the nearer side
        x = W / 2 + 0.5 * W * (math.sin(b) if math.cos(b) > 0 else math.copysign(1.0, math.sin(b)))
        beat = 1.0 if self.view.calm else 0.85 + 0.15 * math.sin(g.time * 3)
        tint = (96, 158, 255, int(120 * self.glow_a * beat))
        wide = 190.0
        c.gradient(x - wide, 0, wide, H, (*tint[:3], 0), tint, angle=0.0)
        c.gradient(x, 0, wide, H, tint, (*tint[:3], 0), angle=0.0)

    def _strip(self, c, W: float, a: float) -> None:
        g = self.game
        dim, text = kit.alpha(kit.DIM, a), kit.alpha(kit.TEXT, a)
        c.gradient(0, 0, W, 190, (6, 5, 8, int(200 * a)), (6, 5, 8, 0))
        left, right = self._edges()
        cx = W / 2

        def stat(label, value, x, align="left", colour=None):
            c.text(label, x, 40, 15, dim, weight="semibold", align=align, tracking=0.12)
            c.text(value, x, 82, 38, colour or text, weight="bold", align=align)

        # left: the oil, as a share and as the seconds it will last; the crystals so far
        f = min(1.0, max(0.0, g.fuel / 100.0))
        low = g.fuel < 22
        beat = 0.5 + 0.5 * math.sin(g.time * 8) if low and not self.view.calm else 0.0
        colour = kit.mix(RED, (255, 214, 206), 0.5 * beat) if low else AMBER
        stat("OIL", f"{int(g.fuel)}%", left, colour=kit.alpha(colour, a))
        c.rect(left + BAR, 60, 200, 14, (255, 255, 255, int(34 * a)), radius=7)
        kind, oil, age = self.gain
        fresh = max(0.0, 1.0 - age / 1.2)
        if f > 0.0:
            c.rect(left + BAR, 60, max(14.0, 200 * f), 14, kit.alpha(kit.mix(colour, GAIN[kind], fresh * 0.8), a), radius=7, intensity=1.1)
        c.text(f"{int(g.fuel / g.drain)} s of light", left + BAR, 98, 17, dim, weight="semibold")
        if fresh > 0:
            c.text(f"+{int(oil)}", left + BAR + 200, 98, 19, kit.alpha(GAIN[kind], a * min(1.0, fresh * 2)), weight="bold", align="right")
        stat("CRYSTALS", str(g.crystals_got), left + BAR + 250)
        # middle: the score, the best to beat, and a run of crystals
        best = g.best
        c.text("SCORE" if not best else f"SCORE   ·   BEST {best:,}", cx, 34, 15, dim, weight="semibold", align="center", tracking=0.14)
        c.text(f"{int(round(self.score)):,}", cx, 88, 52 * (1.0 + 0.16 * max(0.0, min(1.0, self.pop.value))), text, weight="bold",
               align="center", shadow=(0, 5, 16, (0, 0, 0, int(150 * a))))
        if g.combo >= 2:
            c.text(f"Chain x{g.combo}", cx, 124, 24, kit.alpha(AMBER, a), weight="bold", align="center")
        # right: the floor and its place, and the map
        c.text(f"FLOOR {g.floor}" + ("   ·   HARDCORE" if g.hard else ""), right, 40, 15, kit.alpha(RED, a) if g.hard else dim, weight="semibold",
               align="right", tracking=0.12)
        c.text(self.view.place.name, right, 82, 38, text, weight="bold", align="right")
        if not g.hard:
            self._map(c, right, a)

    def _map(self, c, right: float, a: float) -> None:
        g = self.game
        key = "Tap" if g.input.last_device == "touch" else "Tab"
        here = self.map_a * a
        if here > 0.02:                                 # it comes and goes from above, under the floor's name
            lift = (1.0 - here) * -(MAP + 40)
            with c.clip(right - MAP - 40, MAP_Y - 14, MAP + 80, MAP + 110), c.transform((0.0, lift)):
                self.map.draw(c, right - MAP, MAP_Y, MAP, g.level, g.explored, g.crystals, (g.px, g.py), g.ang, 0.0 if self.view.calm else g.time)
                self._key(c, right, MAP_Y + MAP + 12, key, "Hide map", 0.8)
        if self.map_a < 0.5:
            self._key(c, right, MAP_Y + 8, key, "Map", (1.0 - 2 * self.map_a) * a)

    def _key(self, c, right: float, y: float, key: str, label: str, a: float) -> None:
        """A small key and what it does, up against the right edge."""
        w = c.measure(label, 17, "semibold")
        kw = c.measure(key, 15, "semibold") + 16
        x = right - w - kw - 28
        c.rect(x, y, right - x, 34, (12, 11, 17, int(190 * a)), radius=9)               # its own plate: pale stone may be behind it
        c.text(label, right - 12, y + 17, 17, kit.alpha(kit.TEXT, 0.85 * a), weight="semibold", align="right", anchor="middle")
        c.rect(x + 4, y + 4, kw, 26, (255, 255, 255, int(30 * a)), radius=6, border=1, border_color=(255, 255, 255, int(50 * a)))
        c.text(key, x + 4 + kw / 2, y + 17, 15, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")

    def _notes(self, c, W: float, H: float) -> None:
        for text, colour, size, age, life in self.notes:
            a = max(0.0, min(1.0, (life - age) * 2.5 / life, age / 0.08))
            y = H * 0.6 - 46 * (1.0 - (1.0 - age / life) ** 2)
            size *= 1.0 + 0.3 * max(0.0, 1.0 - age / 0.16)
            w, h = c.measure(text, size, "bold") + 40, size * 1.35
            c.rect(W / 2 - w / 2, y - h / 2, w, h, (12, 11, 17, int(176 * a)), radius=h / 2)       # pale stone may be behind it
            c.text(text, W / 2, y, size, kit.alpha(colour, a), weight="bold", align="center", anchor="middle")

    def _plate(self, c, x: float, y: float, w: float, h: float, a: float) -> None:
        c.shadow(x - w / 2, y, w, h, radius=min(24, h / 2), blur=30, color=(0, 0, 0, int(110 * a)))
        c.rect(x - w / 2, y, w, h, (12, 11, 17, int(198 * a)), radius=min(24, h / 2))

    def _banners(self, c, W: float, H: float) -> None:
        g = self.game
        cx = W / 2
        if g.state == "cleared":
            t = g.state_t
            a = max(0.0, min(1.0, (t - 0.5) / 0.2, (1.55 - t) / 0.3))      # once the light is behind it
            if a > 0:
                title, sub = g.clear_info
                self._title(c, cx, H * 0.44, title, sub, a, False)
        elif g.banner_t > 0 and g.state == "play":
            t = g.banner_t
            a = max(0.0, min(1.0, t / 0.5, (2.4 - t) / 0.25 + 0.2))
            self._title(c, cx, 236, self.view.place.name, "   ·   ".join(s for s in (f"Floor {g.floor}", g.banner_sub) if s), a, True)
        if g.hint_t > 0 and g.state == "play":
            a = max(0.0, min(1.0, g.hint_t / 0.4, (6.0 - g.hint_t) / 0.3)) * (1.0 - self.start_a)
            w = c.measure(g.hint, 25, "semibold") + 64
            self._plate(c, cx, H - 236, w, 56, a)
            c.text(g.hint, cx, H - 208, 25, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")

    def _title(self, c, cx: float, y: float, title: str, sub: str, a: float, plate: bool) -> None:
        if plate:
            w = max(c.measure(title, 52, "bold"), c.measure(sub, 24, "semibold") if sub else 0.0) + 96
            self._plate(c, cx, y - 58, w, 132 if sub else 96, a)
        c.text(title, cx, y - 10, 52, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle",
               shadow=(0, 4, 18, (0, 0, 0, int(120 * a))))
        if sub:
            c.text(sub, cx, y + 40, 24, kit.alpha((226, 232, 246), a), weight="semibold", align="center", anchor="middle")

    def _first(self, c, W: float, H: float) -> None:
        """Until the first step: how to take it."""
        a = self.start_a
        device = self.game.input.last_device
        text = {"gamepad": "Push the left stick to start", "mouse": "Hold the button to walk, drag to steer",
                "touch": "Hold the screen to walk, drag to steer"}.get(device, "Press a movement key to start")
        keys = {"gamepad": (("Left stick", "Walk"), ("Right stick", "Turn"), ("A", "Turn around"))}.get(
            device, (("W A S D", "Walk"), ("Left  Right", "Turn"), ("Space", "Turn around")) if device == "keyboard" else ())
        w = c.measure(text, 27, "semibold") + 72
        y = H - 118
        self._plate(c, W / 2, y, w, 60, a)
        beat = 1.0 if self.view.calm else 0.8 + 0.2 * math.sin(self.t * 3.2)
        c.text(text, W / 2, y + 30, 27, kit.alpha(kit.TEXT, a * beat), weight="semibold", align="center", anchor="middle")
        if keys and a > 0.5:
            total = sum(max(c.measure(k, 17, "semibold") + 18, 31) + 10 + c.measure(label, 19) + 26 for k, label in keys) - 26
            x = W / 2 - total / 2
            self._plate(c, W / 2, y - 70, total + 48, 53, a)
            for k, label in keys:
                x += kit.keycap(c, x, y - 60, k, label, 19)

    def _touch(self, c, W: float, H: float) -> None:
        """For mouse and touch: what each part of the screen does, and a button to turn round."""
        g, a = self.game, self.touch_a
        band = W * EDGE_SHARE
        if g.started:
            r = self.turn_rect()
            c.rect(r.x, r.y, r.w, r.h, (12, 11, 17, int(170 * a)), radius=r.h / 2, border=1, border_color=(255, 255, 255, int(44 * a)))
            self.icons.draw(c, "undo", r.x + 32, r.centery, 24, kit.alpha(kit.TEXT, a))
            c.text("Turn around", r.x + 56, r.centery, 21, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
        for name, x, way in (("left", band / 2, -1), ("right", W - band / 2, 1)):
            on = g.ptr_zone == name
            k = a * (1.0 if on else 0.75 if not g.started else 0.34)
            y = H * 0.56
            c.circle(x, y, 42, (12, 11, 17, int(150 * k)), border=1.5, border_color=(255, 255, 255, int((190 if on else 60) * k)))
            kit.chevron(c, x, y, 17, way, kit.alpha(kit.TEXT, k), 4.0)
            if self.start_a > 0.02:
                self._plate(c, x, y + 54, 76, 32, a * self.start_a)
                c.text("Turn", x, y + 70, 19, kit.alpha(kit.TEXT, a * self.start_a), weight="semibold", align="center", anchor="middle")

    def loading(self, gfx, dt: float) -> None:
        """Only when the game is opened in the first moments: the stones of the first floor are still being cut."""
        self.t += dt
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        c.gradient(0, 0, W, H, (24, 18, 18), NIGHT)
        k = 1.0 if self.view.calm else 1.0 + 0.05 * math.sin(self.t * 9.1) + 0.03 * math.sin(self.t * 23.7)
        c.glow(W / 2, H / 2 - 10, 420 * k, (255, 170, 84, 46), softness=420 * k)
        c.text("LANTERN MAZE", W / 2, H / 2 - 74, 22, AMBER, weight="semibold", align="center", anchor="middle", tracking=0.2)
        c.text("Lighting the lantern", W / 2, H / 2 - 16, 64, kit.TEXT, weight="bold", align="center", anchor="middle")
        for i in range(3):
            q = 0.35 + 0.65 * max(0.0, math.sin(self.t * 5 - i * 0.8))
            c.circle(W / 2 + (i - 1) * 34, H / 2 + 74, 7, kit.alpha(AMBER, q))
        c.end()
