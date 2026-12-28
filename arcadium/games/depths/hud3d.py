"""Ember Depths' interface over the dungeon in the engine window, in UI pixels (1080 tall).

Top left what keeps you going: health, oil, and whatever has got into you. Top right where you are, and the way so far as a small
plan. Along the bottom the pack, what has just happened, and for the mouse and for fingers the four things to press. Over
somebody's head stands how much of them is left. The pack and the big plan open over all of it.

It only reads the game's state, and it says where its buttons are (``slot``, ``buttons``, ``rows``, ``pack_buttons``), so that
the game asks the same questions of the pointer in both windows. Everything finds its place in any shape of window, down to one
that stands upright.
"""

from __future__ import annotations

import math

import numpy as np
import pygame

from ...engine.text import font_data
from ...shell import kit
from . import art3d, data, dungeon
from .art import T

RED, AMBER, GREEN, VIOLET, CYAN = (255, 92, 92), (255, 186, 84), (126, 230, 130), (184, 156, 255), (120, 220, 255)
BAR = (255, 255, 255, 34)
BUTTON = 30.0                          # a round button's radius
SLOTS = data.INV_SLOTS
LINES = 3                              # of what has just happened
BUTTONS = {"wait": ("Wait", "Space", "Pass a turn. The lantern still burns."), "get": ("Pick up", "G", "Take what you stand on."),
           "bag": ("Pack", "I", "See everything you carry."), "map": ("Map", "M", "Small, large or none.")}
KEYS = {"keyboard": (("Arrows", "Walk and strike"), ("Space", "Wait"), ("G", "Pick up"), ("I", "Pack"), ("M", "Map")),
        "gamepad": (("Stick", "Walk and strike"), ("A", "Pick up or wait"), ("X", "Pack"), ("Y", "Map"))}
TAPS = {"mouse": "Click where you want to go, or somebody beside you to strike", "touch": "Tap where you want to go, or somebody beside you to strike"}
PACK_KEYS = {"keyboard": (("Enter", "{use}"), ("X", "Drop"), ("I", "Close")), "gamepad": (("A", "{use}"), ("X", "Drop"), ("B", "Close"))}
SUBS = {1: "The lantern flickers. Find the stairs.", 5: "Something huge sleeps near the exit. The way back up is behind you.", 10: "Something huge sleeps near the exit. The way back up is behind you."}
HINT_TURNS = 4                         # the keys are named until you have taken so many turns


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def _rect(x, y, w, h) -> pygame.Rect:
    return pygame.Rect(round(x), round(y), round(w), round(h))


def wide(text: str, size: float, weight: str = "semibold", tracking: float = 0.0) -> float:
    return font_data(weight).measure(text, size, tracking)


def verb(it: dict) -> str:
    return {"weapon": "Wield", "armour": "Wear", "potion": "Drink"}.get(it["k"], "Read")


class Hud:
    def __init__(self, view, host):
        self.view, self.game, self.host = view, view.game, host
        self.icons = host.gfx.icons
        self.t = 0.0
        self.waited = 0.0                                  # seconds a floor has kept the player waiting
        self.hp, self.oil = 1.0, 1.0                       # how full the bars are drawn
        self.quiet = 0.0                                   # seconds since something was last said
        self.said = None
        self.point_a = 0.0                                 # how much there is of the buttons for the mouse and for fingers
        self.pack_a = self.map_a = 0.0
        self.drawn = None                                  # what the plan was last painted from

    # ------------------------------------------------------------------ where things are, for the pointer
    @property
    def size(self) -> tuple:
        return self.view.ui_size

    @property
    def upright(self) -> bool:
        return self.size[0] < 1000

    def _edges(self) -> tuple:
        W = self.size[0]
        half = min(W / 2, 960.0) - (24.0 if self.upright else 44.0)          # a very wide screen keeps it all near the middle
        return W / 2 - half, W / 2 + half

    def _slots(self) -> tuple:
        """The first slot's corner, how wide each is, and the gap between them."""
        (left, right), (W, H) = self._edges(), self.size
        gap = 6.0 if self.upright else 10.0
        size = min(74.0, (right - left - (SLOTS - 1) * gap) / SLOTS)
        return W / 2 - (SLOTS * size + (SLOTS - 1) * gap) / 2, H - (24.0 if self.upright else 44.0) - size, size, gap

    def slot(self, i: int) -> pygame.Rect:
        x, y, size, gap = self._slots()
        return _rect(x + i * (size + gap), y, size, size)

    @property
    def _stacked(self) -> bool:
        """Whether the buttons have no room beside the pack, and stand over it."""
        x, _y, size, gap = self._slots()
        return self._edges()[1] - 4 * 2 * BUTTON - 3 * 16 < x + SLOTS * (size + gap) + 20

    def buttons(self) -> dict:
        """What can be pressed while the game goes on. The plan itself is a button as well."""
        right, H = self._edges()[1], self.size[1]
        y = self._slots()[1] - 62 if self._stacked else H - 88
        out = {name: _rect(right - BUTTON - (3 - i) * (2 * BUTTON + 16) - BUTTON, y - BUTTON, 2 * BUTTON, 2 * BUTTON) for i, name in enumerate(BUTTONS)}
        if self.game.map_mode == 0:
            out["plan"] = _rect(*self._plan_at()[:2], *self._plan_at()[2:])
        return out

    def _plan_at(self) -> tuple:
        s = 3.0 if self.upright else 5.0
        return self._edges()[1] - dungeon.W * s, 156.0, dungeon.W * s, dungeon.H * s

    def _pause(self) -> tuple:
        """The pause button a touch screen gets: its middle and radius."""
        return self._edges()[1] - BUTTON, 64.0, BUTTON

    def on_pause(self, at) -> bool:
        x, y, r = self._pause()
        return self.game.input.last_device == "touch" and math.dist(at, (x, y)) <= r + 8

    def panel(self) -> pygame.Rect:
        """The open pack."""
        W, H = self.size
        w, h = (W - 32, 980) if self.upright else (1040, 700)
        return _rect((W - w) / 2, (H - h) / 2, w, h)

    def rows(self) -> list:
        p = self.panel()
        high = 52 if self.upright else 60
        return [_rect(p.x + 28, p.y + 138 + i * (high + 6), p.w - 56 if self.upright else 470, high) for i in range(SLOTS)]

    def _detail(self) -> pygame.Rect:
        p, last = self.panel(), self.rows()[-1]
        if self.upright:
            return _rect(p.x + 28, last.bottom + 16, p.w - 56, p.bottom - 100 - last.bottom - 16)
        return _rect(p.x + 526, p.y + 28, p.w - 554, p.h - 138)

    def pack_buttons(self) -> dict:
        d, p = self._detail(), self.panel()
        w = (d.w - 2 * 12) / 3
        return {name: _rect(d.x + i * (w + 12), p.bottom - 88, w, 60) for i, name in enumerate(("use", "drop", "close"))}

    def notices(self) -> float:
        """How far over the lower edge there is room for the app's own notices."""
        return self.size[1] - self._over() + 14

    def _over(self) -> float:
        """How low a line may stand over the pack, the buttons and what was last said."""
        y = self._slots()[1] - 34
        if self._stacked and self.point_a > 0.01 or self._slots()[0] - self._edges()[0] - 36 < 460:
            y -= 200 if self.upright else 118
        return y

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **_kw) -> None:
        if kind == "floor":
            self.drawn = None

    # ------------------------------------------------------------------ frame
    def draw(self, gfx, dt: float) -> None:
        g, w = self.game, self.game.w
        self.t += dt
        self.waited = 0.0
        quick = 1.0 if self.view.calm else 1 - math.exp(-14 * dt)
        self.hp += (max(0.0, g.health() / w.max_hp) - self.hp) * quick
        self.oil += (w.oil / data.OIL_MAX - self.oil) * quick
        log = g.told[0]
        said = (w.turn, log[-1][0], log[-1][2]) if log else None
        self.quiet = self.quiet + dt if said == self.said else 0.0
        self.said = said
        for name, on in (("point_a", g.input.last_device in ("mouse", "touch") and not g.over), ("pack_a", g.inv_open), ("map_a", g.map_mode == 1)):
            setattr(self, name, float(on) if self.view.calm else max(0.0, min(1.0, getattr(self, name) + (dt if on else -dt) * 7)))
        c = gfx.begin_ui()
        if g.hurt_flash > 0:
            self._edge(c, (255, 30, 24), 64 * min(1.0, g.hurt_flash) ** 1.5)
        self._heads(c)
        self._pops(c)
        self._vitals(c)
        self._place(c)
        self._boss(c)
        self._pack_row(c)
        self._log(c)
        self._press(c)
        if not g.over:
            if not (g.inv_open or g.map_mode == 1):
                self._words(c)
                self._tip(c)
            if self.map_a > 0.01:
                self._big_map(c, ease(self.map_a))
            if self.pack_a > 0.01:
                self._pack(c, ease(self.pack_a))
        c.end()

    def loading(self, gfx, dt: float) -> None:
        """A floor that isn't ready yet: the flame, and nothing to be seen by it."""
        self.waited += dt
        W, H = self.size
        a = 1.0 if self.view.calm else ease((self.waited - 0.15) / 0.4)
        beat = 1.0 if self.view.calm else 1.0 + 0.06 * math.sin(self.waited * 9) + 0.04 * math.sin(self.waited * 15.7)
        depth = self.game.w.depth
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, (3, 3, 5))
        c.glow(W / 2, H * 0.44, 210 * beat, (255, 150, 70, int(44 * a)))
        self.icons.draw(c, "flame", W / 2, H * 0.44, 84 * (0.96 + 0.04 * beat), kit.alpha(AMBER, a))
        c.text(art3d.realm_for(depth).name, W / 2, H * 0.44 + 110, 36, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        c.text(f"Down to floor {depth}", W / 2, H * 0.44 + 158, 24, kit.alpha(kit.DIM, a), weight="semibold", align="center", anchor="middle")
        c.end()

    def _edge(self, c, colour, a: float) -> None:
        W, H = self.size
        on, off, k = (*colour, int(a)), (*colour, 0), 0.14 * min(W, H)
        c.gradient(0, 0, W, k, on, off)
        c.gradient(0, H - k, W, k, off, on)
        c.gradient(0, 0, k, H, on, off, angle=0.0)
        c.gradient(W - k, 0, k, H, off, on, angle=0.0)

    # ------------------------------------------------------------------ top left: body and light
    def _bar(self, c, x, y, w, k, colour, icon) -> None:
        self.icons.draw(c, icon, x + 13, y, 30, colour)
        c.rect(x + 42, y - 7, w, 14, BAR, radius=7)
        if k > 0.001:
            c.rect(x + 42, y - 7, max(14.0, w * min(1.0, k)), 14, colour, radius=7, intensity=1.15)

    def _vitals(self, c) -> None:
        w, health = self.game.w, self.game.health()
        left, long = self._edges()[0], 130.0 if self.upright else 250.0
        x = left + 42 + long + 14
        beat = 1.0 if self.view.calm or health > 0.3 * w.max_hp else 0.75 + 0.25 * math.sin(self.t * 8)
        self._bar(c, left, 62, long, self.hp, kit.mix((120, 30, 30), RED, beat), "heart")
        hp = f"{max(0, health)}"
        c.text(hp, x, 72, 30, kit.TEXT, weight="bold")
        c.text(f"/ {w.max_hp}", x + 6 + c.measure(hp, 30, "bold"), 72, 20, kit.DIM, weight="semibold")
        low = w.oil <= data.WARN_OIL
        self._bar(c, left, 108, long, self.oil, RED if low else AMBER, "flame")
        c.text(f"{int(w.oil)}", x, 118, 30, RED if low else kit.TEXT, weight="bold")
        lo, hi = w.atk_range
        c.text(f"Attack {lo}\u2013{hi}", left + 42, 158, 20, kit.DIM, weight="semibold")
        c.text(f"Defence {w.defence}", left + 42 + c.measure(f"Attack {lo}\u2013{hi}", 20, "semibold") + 26, 158, 20, kit.DIM, weight="semibold")
        y = 176.0
        if low:                                                               # neither the light's end nor the dark's sting is a surprise
            text = f"The lantern dies in {w.light_turns} turns" if w.oil > 0 else f"The dark bites in {w.dark_in} turns"
            kit.chip(c, left + 42, y, text, RED if int(self.t * 3) % 2 and not self.view.calm else AMBER, fill=(60, 14, 10, 170))
            y += 46
        at, end = left + 42, self._plan_at()[0] - 12
        for name, n, colour in (("Poison", w.poison, GREEN), ("Murk", w.murk, VIOLET), ("Clarity", w.clarity, CYAN)):
            if n > 0:
                if at > left + 42 and at + c.measure(f"{name} {n}", 19, "semibold") + 48 > end:
                    at, y = left + 42, y + 44                                 # (the next goes under it, not into the plan)
                at += kit.chip(c, at, y, f"{name} {n}", colour, fill=(14, 14, 22, 170)) + 8

    # ------------------------------------------------------------------ top right: where you are
    def _place(self, c) -> None:
        g, w = self.game, self.game.w
        right = self._edges()[1]
        touch = g.input.last_device == "touch"
        x = right - (2 * BUTTON + 18 if touch else 0)
        c.text(art3d.realm_for(w.depth).name.upper(), x, 48, 16, kit.DIM, weight="semibold", tracking=0.14, align="right")
        c.text(f"Floor {w.depth}", x, 94, 42, kit.TEXT, weight="bold", align="right")
        score = f"{g.told[1]:,}"
        c.text(score, x, 130, 24, AMBER, weight="bold", align="right")
        if g.daily_run:
            c.text("DAILY", x - c.measure(score, 24, "bold") - 14, 130, 15, kit.DIM, weight="semibold", tracking=0.12, align="right")
        if touch:
            px, py, r = self._pause()
            kit.round_button(c, self.icons, px, py, r, "pause")
        if g.map_mode == 0:
            self._plan(c, *self._plan_at()[:2], self._plan_at()[2] / dungeon.W)

    def _plan(self, c, x, y, s, a: float = 1.0) -> None:
        """The way so far: floors, the stairs, oil you have seen, and who is near."""
        w = self.game.w
        now = (w.depth, id(w.visible), sum(w.explored))
        if now != self.drawn:
            self.drawn = now
            tiles = np.frombuffer(bytes(w.floor.tiles), np.uint8).reshape(dungeon.H, dungeon.W)
            known = np.frombuffer(bytes(w.explored), np.uint8).reshape(dungeon.H, dungeon.W) > 0
            img = np.zeros((dungeon.H, dungeon.W, 4), np.uint8)
            img[known & (tiles != dungeon.WALL)] = (186, 194, 214, 96)
            for vx, vy in w.visible:
                if tiles[vy, vx] != dungeon.WALL:
                    img[vy, vx] = (255, 222, 170, 190)
            self.view.kit.plan.write(img.tobytes())
        c.image(self.view.kit.plan, x, y, dungeon.W * s, dungeon.H * s, color=(255, 255, 255, int(255 * a)))
        k = s / 5.0

        def spot(tx, ty, r, colour):
            c.circle(x + (tx + 0.5) * s, y + (ty + 0.5) * s, r * max(0.75, k), kit.alpha(colour, a))

        for (tx, ty), it in w.items.items():
            if it.k == "oil" and w.explored[ty * dungeon.W + tx]:
                spot(tx, ty, 3.4, (255, 178, 70))
        for kind, tx, ty in self.view.halls.stairs:
            if w.explored[ty * dungeon.W + tx] and kind != "landing":
                c.rect(x + tx * s - 2 * k, y + ty * s - 2 * k, s + 4 * k, s + 4 * k, (255, 255, 255, int(255 * a)), radius=2 * k)
        for m in w.mons:
            if m.alive and w.monster_visible(m) and not m.disguised:
                spot(m.x, m.y, 3.4, (255, 84, 84))
        spot(w.px, w.py, 4.6, (110, 176, 255))

    def _boss(self, c) -> None:
        w = self.game.w
        boss = next((m for m in (*w.mons, *self.game.doomed) if m.kind.startswith("boss") and m.awake and (m.alive or m in self.game.doomed) and w.monster_visible(m)), None)
        a = 1.0 - ease(max(self.map_a, self.pack_a))
        if self.upright:                                                      # (what is said in the middle of the window goes first)
            a *= 1.0 - self._saying()
        if boss is None or a <= 0.0:
            return
        (left, right), W = self._edges(), self.size[0]
        room = min(460.0, (right - left - 2 * 380) if W > 1240 else right - left)
        y = 62.0 if W > 1240 else 372.0
        c.text(data.MONSTERS[boss.kind]["name"], W / 2, y, 28, kit.alpha(kit.TEXT, a), weight="bold", align="center", shadow=(0, 2, 6, (0, 0, 0, int(170 * a))))
        c.rect(W / 2 - room / 2, y + 16, room, 9, (255, 255, 255, int(40 * a)), radius=4.5)
        c.rect(W / 2 - room / 2, y + 16, max(9.0, room * self.game.health(boss) / boss.max_hp), 9, kit.alpha(RED, a), radius=4.5, intensity=1.2)

    # ------------------------------------------------------------------ over their heads
    def _heads(self, c) -> None:
        g, w, view = self.game, self.game.w, self.view
        W, H = self.size
        for m in (*w.mons, *g.doomed):
            if not (m.alive or m in g.doomed) or m.disguised or not w.monster_visible(m):
                continue
            x, y = view.screen(m.rx, m.ry, view.height(m))
            if not (-40 < x < W + 40 and -40 < y < H + 40):
                continue
            if not m.awake:
                up = 0.0 if view.calm else 3 * math.sin(self.t * 2 + m.uid)
                c.text("z", x + 6, y + 2 + up, 26, (200, 212, 255, 210), weight="bold")
                c.text("z", x + 22, y - 14 + up, 18, (200, 212, 255, 150), weight="bold")
                continue
            if g.health(m) < m.max_hp and not m.kind.startswith("boss"):
                c.rect(x - 27, y - 4, 54, 7, (0, 0, 0, 150), radius=3.5)
                c.rect(x - 26, y - 3, max(5.0, 52 * g.health(m) / m.max_hp), 5, RED, radius=2.5)
            if (m.wind or m.rear or (m.kind == "bloat" and m.fuse)) and not g.over:
                c.text("!", x, y - 12, 38, (*RED, 255), weight="bold", align="center", shadow=(0, 2, 5, (0, 0, 0, 200)), intensity=1.3)

    def _pops(self, c) -> None:
        """Numbers that rise from whoever they are about. One that would lie on another goes over it."""
        g, W = self.game, self.size[0]
        put: list = []
        for px, py, text, colour, size, left, life, rise in reversed(g.pops):
            risen = rise * (life - left)
            x, y = self.view.screen(px / T - 0.5, (py - 6 + risen) / T, 1.5 + risen / 45.0)
            size *= 1.45
            half = wide(text, size, "bold") / 2
            x = min(max(x, half + 8), W - half - 8)
            for _ in range(6):
                other = next((o for o in put if abs(o[0] - x) < o[2] + half and abs(o[1] - y) < (o[3] + size) * 0.42), None)
                if other is None:
                    break
                y = other[1] - (other[3] + size) * 0.43
            put.append((x, y, half, size))
            c.text(text, x, y, size, (*colour[:3], int(255 * min(1.0, left / life * 2.2))), weight="bold", align="center", shadow=(0, 2, 5, (0, 0, 0, 170)))

    # ------------------------------------------------------------------ along the bottom
    def _pack_row(self, c) -> None:
        g, w = self.game, self.game.w
        for i in range(SLOTS):
            r = self.slot(i)
            hover = g.hover_slot == i and i < len(w.inv) and g.input.last_device == "mouse"
            c.rect(r.x, r.y, r.w, r.h, (40, 42, 54, 200) if hover else (6, 7, 11, 150), radius=r.w * 0.22, border=1.5, border_color=(255, 255, 255, 90 if hover else 26))
            if i < len(w.inv):
                self._thing(c, w.inv[i], r.x + r.w * 0.12, r.y + r.w * 0.15, r.w * 0.78)
                if w.inv[i] is w.weapon or w.inv[i] is w.armour:
                    c.circle(r.right - r.w * 0.18, r.y + r.w * 0.18, 4.5, AMBER)
            c.text(str(i + 1), r.x + r.w * 0.12, r.y + r.w * 0.27, 15, (255, 255, 255, 170), weight="semibold")

    def _thing(self, c, it: dict, x, y, size, a: float = 1.0) -> None:
        picture = self.view.kit.picture(it, self.game.w.look.get(it.get("id")), may_make=False)
        if picture is not None:
            c.image(picture, x, y, size, size, radius=size * 0.12, color=(255, 255, 255, int(255 * a)))

    def _log(self, c) -> None:
        """The newest of it stands lowest, and it all steps back when nothing more is said."""
        left, right = self._edges()
        x, y, _size, _gap = self._slots()
        room = x - left - 36
        base = self.size[1] - 58.0
        if room < 460:                                                        # no room beside the pack: over it
            room, base = min(right - left, 640.0), y - 28
            if self._stacked and self.point_a > 0.01:
                room, base = (room, base - 84) if self.upright else (min(room, right - left - 340), base)
        rows = []
        for age, (text, colour, times) in enumerate(reversed(self.game.told[0][-LINES:])):
            for line in reversed(kit.wrap(c, text + (f"  \u00d7{times}" if times > 1 else ""), room, 22, "semibold", 2)):
                rows.append((line, colour, age))
        old = 1.0 - 0.45 * ease((self.quiet - 5.0) / 2.0)
        for i, (line, colour, age) in enumerate(rows[:LINES + 1]):
            c.text(line, left, base - i * 31, 22, (*kit.mix(colour, (255, 255, 255), 0.35)[:3], int((255, 180, 105)[age] * old)), weight="semibold", shadow=(0, 2, 5, (0, 0, 0, 150)))

    def _press(self, c) -> None:
        a = self.point_a
        if a <= 0.01:
            return
        for name, r in self.buttons().items():
            if name == "plan":
                continue
            hover = self.game.hover_btn == name and self.game.input.last_device == "mouse"
            c.circle(r.centerx, r.centery, r.w / 2, (255, 255, 255, int((58 if hover else 26) * a)), border=1.4, border_color=(255, 255, 255, int((150 if hover else 56) * a)))
            self._glyph(c, name, r.centerx, r.centery, kit.alpha(kit.TEXT, a))
            c.text(BUTTONS[name][0], r.centerx, r.bottom + 16, 15, kit.alpha(kit.DIM, a), weight="semibold", align="center", anchor="middle")

    def _glyph(self, c, name: str, x, y, ink) -> None:
        if name == "wait":
            self.icons.draw(c, "timer", x, y, 30, ink)
        elif name == "get":                                                   # down into the hand
            c.line(x, y - 13, x, y + 3, 3, ink)
            c.line(x - 7, y - 3, x, y + 4, 3, ink)
            c.line(x + 7, y - 3, x, y + 4, 3, ink)
            c.line(x - 12, y + 12, x + 12, y + 12, 3, ink)
        elif name == "bag":
            c.rect(x - 11, y - 7, 22, 20, (0, 0, 0, 0), radius=6, border=3, border_color=ink)
            c.arc(x, y - 7, 7, 3, math.pi, math.tau, ink)
            c.line(x - 5, y + 3, x + 5, y + 3, 3, ink)
        else:                                                                 # a sheet folded twice
            for k, (a, b) in enumerate(((-12, -4), (-4, 4), (4, 12))):
                lift = 3 if k % 2 else -3
                c.line(x + a, y - 9 - lift / 2, x + b, y - 9 + lift / 2, 2.6, ink)
                c.line(x + a, y + 9 - lift / 2, x + b, y + 9 + lift / 2, 2.6, ink)
            for k, px in enumerate((-12, -4, 4, 12)):
                d = 1.5 if k in (0, 2) else -1.5
                c.line(x + px, y - 9 + d, x + px, y + 9 + d, 2.6, ink)

    # ------------------------------------------------------------------ words in the middle
    def _saying(self) -> float:
        """How much there is to be seen of a floor's name or of a notice."""
        g = self.game
        if not g.floor_banner and not g.notice:
            return 0.0
        left, total = (g.floor_banner or g.notice)[-2:]
        return 1.0 if self.view.calm else ease(min((total - left) * 5, left * 2.5, 1.0))

    def _words(self, c) -> None:
        g, w, W, H = self.game, self.game.w, *self.size
        room, a = min(W - 48, 1100.0), self._saying()
        y = H * (0.36 if self.upright else 0.31)                              # (under the bars, and whatever ails you)
        if g.floor_banner:
            text = g.floor_banner[0]
            c.text(art3d.realm_for(w.depth).name.upper(), W / 2, y - 62, 20, kit.alpha(kit.TEXT, a * 0.85), weight="semibold", tracking=0.2, align="center", shadow=(0, 2, 8, (0, 0, 0, int(180 * a))))
            c.text(text, W / 2, y, 72, kit.alpha(kit.TEXT, a), weight="bold", align="center", shadow=(0, 4, 14, (0, 0, 0, int(200 * a))))
            self._lines(c, g.floor_sub or SUBS.get(w.depth, ""), y + 40, room, a)
        elif g.notice:
            title, sub = g.notice[:2]
            size = kit.fit_text(c, title, room, 52)
            c.text(title, W / 2, y, size, kit.alpha(kit.TEXT, a), weight="bold", align="center", shadow=(0, 4, 14, (0, 0, 0, int(200 * a))))
            self._lines(c, sub, y + 40, room, a)
        self._hint(c)

    def _lines(self, c, text: str, y, room, a: float) -> None:
        for i, line in enumerate(kit.wrap(c, text, room, 24, "semibold", 3)):
            c.text(line, self.size[0] / 2, y + i * 32, 24, kit.alpha(kit.TEXT, a * 0.9), weight="semibold", align="center", shadow=(0, 2, 8, (0, 0, 0, int(190 * a))))

    def _hint(self, c) -> None:
        """What lies under your feet and how to take it; and in the first turns, how to do anything at all."""
        g, w = self.game, self.game.w
        device = g.input.last_device
        under = w.items.get((w.px, w.py))
        if under is not None and under.k not in ("gold", "oil", "chest"):
            name = w._floor_item_name(under)
            how = {"mouse": f"Click yourself to pick up: {name}", "touch": f"Tap yourself to pick up: {name}"}.get(device)
            self._row(c, () if how else (("A" if device == "gamepad" else "G", f"Pick up: {name}"),), how)
        elif w.turn < HINT_TURNS and w.depth == 1:
            self._row(c, KEYS.get(device, KEYS["keyboard"]) if device not in TAPS else (), TAPS.get(device))

    def _row(self, c, keys, text: str | None = None) -> None:
        """Keys and what they do (or just words), on glass over the pack, in as many rows as they need."""
        W, y = self.size[0], self._over()
        room, size = W - 72, 20
        if text:
            lines = kit.wrap(c, text, room, 22, "semibold", 2)
            w = max(c.measure(line, 22, "semibold") for line in lines) + 48
            h = 30 * len(lines) + 20
            kit.glass(c, W / 2 - w / 2, y - h, w, h, radius=22, fill=(10, 11, 16, 190), shadow=0.0)
            for i, line in enumerate(lines):
                c.text(line, W / 2, y - h + 25 + 30 * i, 22, kit.TEXT, weight="semibold", align="center", anchor="middle")
            return
        rows, x = [[]], 0.0
        for key, label in keys:
            long = max(c.measure(key, size - 2, "semibold") + 18, size + 12) + 36 + c.measure(label, size)
            if rows[-1] and x + long > room:
                rows.append([])
                x = 0.0
            rows[-1].append((key, label, long))
            x += long
        w, h = max(sum(k[2] for k in row) for row in rows) + 22, 46 * len(rows) + 12
        kit.glass(c, W / 2 - w / 2, y - h, w, h, radius=22, fill=(10, 11, 16, 190), shadow=0.0)
        for i, row in enumerate(rows):
            at = W / 2 - (sum(k[2] for k in row) - 26) / 2
            for key, label, _long in row:
                at += kit.keycap(c, at, y - h + 12 + 46 * i, key, label, size)

    # ------------------------------------------------------------------ what the pointer lies on
    def tip(self) -> tuple:
        """What to say about it: a title and, for some, a few words more."""
        g, w = self.game, self.game.w
        if g.input.last_device != "mouse":
            return "", ""
        if 0 <= g.hover_slot < len(w.inv):
            it = w.inv[g.hover_slot]
            return w.item_name(it), w.item_info(it)
        if g.hover_btn:
            name, key, about = BUTTONS["map" if g.hover_btn == "plan" else g.hover_btn]
            return f"{name}  ({key})", about
        if g.hover_tile is None:
            return "", ""
        x, y = g.hover_tile
        if not (0 <= x < dungeon.W and 0 <= y < dungeon.H):
            return "", ""
        m, it = w.mon_at.get((x, y)), w.items.get((x, y))
        if m is not None and m.alive and not m.disguised and w.monster_visible(m):
            return f"{m.name}   {m.hp} / {m.max_hp}", data.MONSTERS[m.kind]["blurb"]
        if not w.explored[y * dungeon.W + x]:
            return "", ""
        if it is not None and it.k == "chest" or m is not None and m.alive and m.disguised:       # (nothing gives away which it is)
            return "Chest", "A treasure chest. Probably."
        if it is not None:
            name = w._floor_item_name(it)
            return name[0].upper() + name[1:], ""
        if (x, y) == w.floor.exit:
            return ("The way out", "Daylight.") if w.depth == data.MAX_DEPTH else ("Stairs", f"Down to floor {w.depth + 1}.")
        return "", ""

    def _tip(self, c) -> None:
        title, body = self.tip()
        if not title:
            return
        W, H = self.size
        lines = kit.wrap(c, body, 340, 19, lines=4) if body else []
        w = max([c.measure(title, 22, "bold")] + [c.measure(line, 19) for line in lines]) + 40
        h = 46 + 26 * len(lines) + (6 if lines else 0)
        mx, my = self.game.input.mouse_pos
        x = min(W - w - 12, mx + 26)
        y = my - h - 16 if my > H - 240 else my + 30
        kit.glass(c, x, y, w, h, radius=16, fill=(16, 17, 24, 236), shadow=0.5)
        c.text(title, x + 20, y + 23, 22, kit.TEXT, weight="bold", anchor="middle")
        for i, line in enumerate(lines):
            c.text(line, x + 20, y + 56 + 26 * i, 19, kit.DIM, anchor="middle")

    # ------------------------------------------------------------------ the big plan
    def _big_map(self, c, a: float) -> None:
        g, w, W, H = self.game, self.game.w, *self.size
        c.rect(0, 0, W, H, (4, 5, 9, int(205 * a)))
        s = min((W - 72) / dungeon.W, (H - 250) / dungeon.H)
        x, y = W / 2 - dungeon.W * s / 2, H / 2 - dungeon.H * s / 2 + 20
        c.text(f"{art3d.realm_for(w.depth).name}, floor {w.depth}", W / 2, y - 52, 34, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        self._plan(c, x, y, s, a)
        names = {"down": "Stairs", "out": "The way out", "back": "Back up"}
        for kind, tx, ty in self.view.halls.stairs:
            if kind in names and w.explored[ty * dungeon.W + tx]:
                c.text(names[kind], x + (tx + 0.5) * s, y + ty * s - 16, 22, kit.alpha(kit.TEXT, a), weight="semibold", align="center", shadow=(0, 2, 6, (0, 0, 0, int(220 * a))))
        device = g.input.last_device
        how = {"mouse": "Click anywhere to close", "touch": "Tap anywhere to close", "gamepad": "Y closes the map"}.get(device, "M closes the map")
        c.text(how, W / 2, min(H - 40, y + dungeon.H * s + 44), 22, kit.alpha(kit.DIM, a), weight="semibold", align="center", anchor="middle")

    # ------------------------------------------------------------------ the open pack
    def _pack(self, c, a: float) -> None:
        g, w, W, H = self.game, self.game.w, *self.size
        fade = lambda colour, k=1.0: kit.alpha(colour, a * k)  # noqa: E731
        c.rect(0, 0, W, H, (4, 5, 9, int(150 * a)))
        p, d = self.panel(), self._detail()
        kit.glass(c, *p, radius=28, fill=fade((18, 19, 27)), border=fade(kit.LINE), shadow=0.8 * a)
        x = p.x + 32
        c.text("Pack", x, p.y + 52, 38, fade(kit.TEXT), weight="bold", anchor="middle")
        c.text(f"{len(w.inv)} / {SLOTS}", x + c.measure("Pack", 38, "bold") + 18, p.y + 55, 22, fade(kit.DIM), weight="semibold", anchor="middle")
        name, lo, hi = data.WEAPONS[w.weapon["tier"]]
        coat, guard = data.ARMOURS[w.armour["tier"]]
        about = f"{name}, {lo + w.might}\u2013{hi + w.might}   \u00b7   {coat}, +{guard}"
        c.text(about, x, p.y + 100, kit.fit_text(c, about, (p.w if self.upright else 498) - 60, 21, "semibold", 15), fade(kit.DIM), weight="semibold", anchor="middle")
        sel = max(0, min(g.inv_sel, len(w.inv) - 1))
        mouse = g.input.mouse_pos if g.input.last_device == "mouse" else (-1, -1)
        for i, r in enumerate(self.rows()):
            full = i < len(w.inv)
            on = full and i == sel
            c.rect(*r, fade((255, 255, 255, 34 if on else 18 if full and r.collidepoint(mouse) else 9)), radius=14)
            if on:
                c.rect(r.x + 7, r.y + 13, 4, r.h - 26, fade(AMBER), radius=2)
            c.text(str(i + 1), r.x + 24, r.centery, 17, fade(kit.FAINT), weight="semibold", anchor="middle")
            if not full:
                continue
            it = w.inv[i]
            self._thing(c, it, r.x + 46, r.y + 3, r.h - 6, a)
            worn = it is w.weapon or it is w.armour
            room = r.w - 46 - r.h - 24 - (74 if worn else 0)
            c.text(w.item_name(it), r.x + 46 + r.h + 6, r.centery, kit.fit_text(c, w.item_name(it), room, 23, "semibold", 15), fade(kit.TEXT), weight="semibold", anchor="middle")
            if worn:
                c.text("In use", r.right - 18, r.centery, 17, fade(AMBER), weight="semibold", align="right", anchor="middle")
        c.rect(*d, fade((255, 255, 255, 10)), radius=20)
        if w.inv:
            self._about(c, w.inv[sel], d, a)
        else:
            c.text("Your pack is empty", d.centerx, d.centery, 24, fade(kit.DIM), weight="semibold", align="center", anchor="middle")
        labels = {"use": verb(w.inv[sel]) if w.inv else "Use", "drop": "Drop", "close": "Close"}
        for name, r in self.pack_buttons().items():
            on = name == "close" or bool(w.inv)
            hover = float(on and r.collidepoint(mouse))
            if name == "use" and on:
                c.rect(*r, fade((255, 255, 255) if hover else (232, 232, 240)), radius=r.h / 2)
                c.text(labels[name], r.centerx, r.centery, 23, fade(kit.INK), weight="bold", align="center", anchor="middle")
            else:
                c.rect(*r, fade((255, 255, 255, 26 + 26 * hover)), radius=r.h / 2, border=1.2, border_color=fade((255, 255, 255, 44)))
                c.text(labels[name], r.centerx, r.centery, 23, fade(kit.TEXT if on else kit.FAINT), weight="bold", align="center", anchor="middle")
        keys = PACK_KEYS.get(g.input.last_device)
        if keys and not self.upright:
            at = p.x + 32
            for key, label in keys:
                at += kit.keycap(c, at, p.bottom + 18, key, label.format(use=labels["use"]), 20)

    def _about(self, c, it: dict, d: pygame.Rect, a: float) -> None:
        """What is known of a thing: its picture, its name and what it does."""
        w = self.game.w
        size = 116 if self.upright else 220
        ink, dim = kit.alpha(kit.TEXT, a), kit.alpha(kit.DIM, a)
        name, about = w.item_name(it), w.item_info(it)
        if self.upright:                                                      # beside the picture
            self._thing(c, it, d.x + 14, d.centery - size / 2, size, a)
            x, room = d.x + 14 + size + 16, d.w - size - 46
            c.text(name, x, d.y + 30, kit.fit_text(c, name, room, 26, "bold", 17), ink, weight="bold", anchor="middle")
            for i, line in enumerate(kit.wrap(c, about, room, 20, lines=4)):
                c.text(line, x, d.y + 66 + 27 * i, 20, dim, anchor="middle")
            return
        c.glow(d.centerx, d.y + 28 + size / 2, 150, (255, 180, 100, int(20 * a)))
        self._thing(c, it, d.centerx - size / 2, d.y + 28, size, a)
        c.text(name, d.centerx, d.y + 292, kit.fit_text(c, name, d.w - 40, 30, "bold", 18), ink, weight="bold", align="center", anchor="middle")
        for i, line in enumerate(kit.wrap(c, about, d.w - 64, 22, lines=5)):
            c.text(line, d.centerx, d.y + 340 + 31 * i, 22, dim, align="center", anchor="middle")
        if it["k"] == "potion" and it["id"] in w.known:
            colour, shape = w.look[it["id"]]
            look = data.appearance_name(colour, shape)
            c.text(look[0].upper() + look[1:], d.centerx, d.bottom - 32, 19, kit.alpha(kit.FAINT, a), weight="semibold", align="center", anchor="middle")
