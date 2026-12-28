"""What opens over Ember Depths in the engine window: before the first step, the pack, the big plan, and how a run went.

``Panels`` is the part of the interface (``hud3d.Hud``) that draws them. Before the first step there are three small moving
pictures of what there is to know in your first runs, later just what there is to beat. In the pack things are compared with what you
have on, and a potion you don't know says what it may still be. On the big plan you can walk to wherever you have been. And in
the end you see the way down floor by floor, how your health and the light held, whom you felled and who hurt you.
"""

from __future__ import annotations

import math

import numpy as np
import pygame

from ...shell import kit
from . import art3d, data, dungeon, plan3d

RED, AMBER, OIL, BRASS = (255, 92, 92), (255, 186, 84), (255, 170, 60), (214, 164, 92)
SLOTS = data.INV_SLOTS
BAR = (255, 255, 255, 34)
SEE = 1.25                              # seconds to see how it ended before the panel comes
DRAWS = 1.5                             # and the panel to draw itself
FELLED = [k for k in data.MONSTERS]
CAUSES = {"poison": ("Poison", "poison"), "the dark": ("The dark", "dark"), "an exploding Powder Keg": ("Powder Keg", "bloat")}
GOOD = {"heal", "vigor", "might", "clarity"}
PACK_KEYS = {"keyboard": (("Enter", "{use}"), ("X", "Drop"), ("I", "Close")), "gamepad": (("A", "{use}"), ("X", "Drop"), ("B", "Close"))}
START_KEYS = {"keyboard": (("Arrows", "Walk and strike"), ("Q E Z C", "Slantwise"), ("Space", "Wait"), ("G", "Pick up"), ("I", "Pack"), ("M", "Map")),
              "mouse": (("Click", "Walk there"), ("Click somebody", "Strike"), ("Click yourself", "Wait or pick up")),
              "gamepad": (("Stick", "Walk and strike"), ("A", "Pick up or wait"), ("X", "Pack"), ("Y", "Map"))}


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def count(n: int, one: str, more: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def lantern(c, icons, x: float, y: float, k: float, level: float, tilt: float = 0.0, a: float = 1.0, t: float = 0.0, warn: bool = False, new: float = 0.0) -> None:
    """Your lantern, hanging from (x, y), with ``level`` (0 to 1) of its oil: it stays level however the lantern hangs."""
    s, co = math.sin(tilt), math.cos(tilt)
    at = lambda u, v: (x + k * (u * co - v * s), y + k * (u * s + v * co))  # noqa: E731
    ink = lambda rgb, b=1.0: (*rgb[:3], int(255 * a * b))  # noqa: E731

    def box(u, v, w, h, colour, radius=0.0, **more):
        cx, cy = at(u + w / 2, v + h / 2)
        c.rect(cx - w * k / 2, cy - h * k / 2, w * k, h * k, colour, radius=radius * k, rotation=tilt, **more)

    level = max(0.0, min(1.0, level))
    burning = level > 0.0
    flick = 1.0 if t == 0.0 else 1.0 + 0.05 * math.sin(t * 9) + 0.04 * math.sin(t * 15.7)
    if warn and burning:
        flick *= 0.8 + 0.2 * math.sin(t * 7)
    top = 93.0 - 44.0 * level
    if burning:
        c.glow(*at(0, 62), (58 + 16 * level + 20 * new) * k * flick, (*OIL, int((52 + 60 * new) * a)))
    c.ring(*at(0, 8), 8 * k, 2.6 * k, ink(BRASS))
    box(-20, 32, 40, 65, (255, 236, 206, int(26 * a)), 9.0, border=1.8 * k, border_color=ink(BRASS, 0.75))
    if burning:
        for i in range(7):                                                    # (the oil, in narrow strips, so that its surface can lie level)
            u = -17 + i * 34 / 7
            up = min(max(top - (u + 2.4) * math.tan(tilt), 36.0), 93.0)
            box(u, up, 34 / 7 + 0.35, 94 - up, ink(kit.mix(OIL, (255, 236, 190), 0.5 * new) if not warn else kit.mix(OIL, RED, 0.6)), intensity=1.05)
        icons.draw(c, "flame", *at(0, top - 9), 23 * k * flick, ink((255, 226, 150)))
    mark = 93.0 - 44.0 * data.WARN_OIL / data.OIL_MAX
    box(-20, mark - 1, 8, 2, ink(RED))
    box(-12, 17, 24, 8, ink(BRASS), 3.0)
    box(-22, 25, 44, 8, ink(BRASS, 0.92), 3.0)
    box(-25, 96, 50, 10, ink(BRASS), 4.0)


def odds(w) -> list:
    """What a potion you don't know may still be, the likeliest first: (which, how likely)."""
    left = {p: d["weight"] for p, d in data.POTIONS.items() if p not in w.known}
    total = sum(left.values()) or 1
    return sorted(((p, n / total) for p, n in left.items()), key=lambda o: -o[1])


class Panels:
    def _panels(self) -> None:
        """What they remember: nothing yet."""
        self.painted = None                                # what the plan was last painted from
        self.ended = None                                  # all there is to say about the run, worked out once
        self.gone = 0.0                                    # seconds since the results came over it
        self.counted = False                               # whether this run's first step has been counted

    # ------------------------------------------------------------------ before the first step
    def _goal(self) -> str:
        g = self.game
        if g.daily is not None:
            return f"The same ten floors for everybody today. {g.before:,} to beat" if g.before else "The same ten floors for everybody today"
        if g.before and g.deepest < data.MAX_DEPTH:
            return f"{g.before:,} to beat. The deepest you have been is floor {max(1, g.deepest)} of ten"
        return f"{g.before:,} to beat" if g.before else "Ten floors down there is a way out"

    def _start_low(self) -> float:
        """How low that panel may reach: down to the pack, or to the buttons over it."""
        return self.slot(0).y - 34 - (86 if self._stacked and self.point_a > 0.01 else 0)

    def _before(self, c) -> None:
        if self.start_a < 1.0 and not self.counted:
            self.counted = True
            self._count("shown", self.mode)
        a = ease(self.start_a) * (1.0 if self.view.calm else ease((self.view.clock - 0.5) / 0.4))
        if a <= 0.01:
            return
        W = self.size[0]
        left, right = self._edges()
        device = self.game.input.last_device
        keys = START_KEYS.get(device, () if device == "touch" else START_KEYS["keyboard"])
        small = self.upright
        w = min(1180.0 if self.cards else 900.0, right - left)
        size = 17.0 if small else 19.0
        rows = self._key_rows(c, keys, w - 48, size)
        know = ((188.0 if small else 146.0) if self.cards else 0.0)
        goal = self._goal()
        lines = [] if self.cards else kit.wrap(c, goal, w - 56, 23, "semibold", 2)
        head = 26 if self.cards else 40
        h = head + know + 32 * len(lines) + (44 * len(rows) + 6 if rows else 0) + 18
        if not self.cards:
            w = min(w, max([c.measure(line, 23, "semibold") for line in lines] + [sum(k[2] for k in row) for row in rows]) + 72)
        x, y = W / 2 - w / 2, self._start_low() - h + (0.0 if self.view.calm else 24 * (1 - a))
        kit.glass(c, x, y, w, h, radius=26, fill=(10, 11, 16, int(222 * a)), border=kit.alpha(kit.LINE, a), shadow=0.5 * a)
        at = y + head
        if self.cards:
            col = w / 3
            for i, (draw, words) in enumerate(((self._draw_turns, "Nothing moves until you do"), (self._draw_oil, "Every turn burns oil. The dark takes your health"), (self._draw_strike, "Walk into somebody to strike"))):
                px = x + i * col
                if i:
                    c.rect(px, at + 4, 1.4, know - 24, (255, 255, 255, int(34 * a)))
                if small:
                    draw(c, px + col / 2 - 66, at - 2, a)
                    for n, line in enumerate(kit.wrap(c, words, col - 18, 16, "semibold", lines=4)):
                        c.text(line, px + col / 2, at + 108 + 21 * n, 16, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
                else:
                    draw(c, px + 18, at + 8, a)
                    text = kit.wrap(c, words, col - 186, 20, "semibold", lines=4)
                    for n, line in enumerate(text):
                        c.text(line, px + 172, at + 60 + (n - (len(text) - 1) / 2) * 26, 20, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
            at += know
        for i, line in enumerate(lines):
            c.text(line, W / 2, at + 12 + 32 * i, 23, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        at += 32 * len(lines)
        for row in rows:
            px = W / 2 - (sum(k[2] for k in row) - 26) / 2
            for key, label, long in row:
                self._key(c, px, at + 2, key, label, size, a)
                px += long
            at += 44
        self._pill(c, {"touch": "Tap where you want to go", "mouse": "Click where you want to go"}.get(device, "Take a step to begin"), W / 2, y, a, 22)

    @staticmethod
    def _key_rows(c, keys, room: float, size: float) -> list:
        """Keys and what they do, in as many rows as they need."""
        rows, x = [[]], 0.0
        for key, label in keys:
            long = max(c.measure(key, size - 2, "semibold") + 18, size + 12) + 36 + c.measure(label, size)
            if rows[-1] and x + long - 26 > room:
                rows.append([])
                x = 0.0
            rows[-1].append((key, label, long))
            x += long
        return [row for row in rows if row]

    @staticmethod
    def _key(c, x, y, key: str, label: str, size: float, a: float) -> None:
        kw, h = max(c.measure(key, size - 2, "semibold") + 18, size + 12), size + 14
        c.rect(x, y, kw, h, (255, 255, 255, int(30 * a)), radius=8, border=1, border_color=(255, 255, 255, int(44 * a)))
        c.text(key, x + kw / 2, y + h / 2, size - 2, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        c.text(label, x + kw + 10, y + h / 2, size, kit.alpha(kit.DIM, a), anchor="middle")

    def _pill(self, c, words: str, x: float, y: float, a: float, size: float) -> None:
        """What to press, solid, on the edge of a panel."""
        beat = 1.0 if self.view.calm else 1.0 + 0.015 * math.sin(self.t * 4.2)
        w, h = (c.measure(words, size, "bold") + 56) * beat, (size + 24) * beat
        c.shadow(x - w / 2, y - h / 2, w, h, radius=h / 2, blur=22, color=(0, 0, 0, int(130 * a)))
        c.rect(x - w / 2, y - h / 2, w, h, kit.alpha(kit.TEXT, a), radius=h / 2)
        c.text(words, x, y, size * beat, kit.alpha(kit.INK, a), weight="bold", align="center", anchor="middle")

    def _beat(self, i: int, still: float, life: float = 3.0) -> float:
        """Where in its three seconds a picture is; the three take turns."""
        return still if self.view.calm else (self.t + life - 0.35 * i) % life

    def _tiles(self, c, x, y, a: float, n: int = 4) -> None:
        for i in range(n):
            c.rect(x + i * 35, y + 66, 32, 12, (214, 196, 164, int(56 * a)), radius=4)

    def _draw_turns(self, c, x, y, a: float) -> None:
        """You take a step, and then so do they. Between the steps nothing moves."""
        t = self._beat(0, 0.4)
        fade = a if self.view.calm else a * min(1.0, t / 0.25, (3.0 - t) / 0.3)
        self._tiles(c, x, y, a)
        mine, theirs = ease((t - 1.1) / 0.18), ease((t - 1.34) / 0.18)
        up = lambda k: -9 * math.sin(k * math.pi)  # noqa: E731
        self._face(c, "player", x - 14 + 37 * mine, y + 4 + up(mine), 66, fade)
        self._face(c, "grunt", x + 106 - 32 * theirs, y + 34 + up(theirs), 36, fade)
        if 0.0 < mine < 1.0:
            c.line(x + 10, y + 86, x + 10 + 30 * mine, y + 86, 3, kit.alpha(AMBER, fade))
        elif 0.0 < theirs < 1.0:
            c.line(x + 122, y + 86, x + 122 - 30 * theirs, y + 86, 3, kit.alpha(RED, fade))

    def _draw_oil(self, c, x, y, a: float) -> None:
        """The oil goes down step by step, until a flask fills it again."""
        t = self._beat(1, 0.9)
        level = 0.75 - 0.09 * min(6, int(t / 0.3)) + 0.55 * ease((t - 2.15) / 0.3)
        lantern(c, self.icons, x + 56, y - 14, 1.0, level, 0.0 if self.view.calm else 0.08 * math.sin(self.t * 3), a, 0.0 if self.view.calm else self.t, level < 0.25)

    def _draw_strike(self, c, x, y, a: float) -> None:
        """You go for them, and it does them so much harm."""
        t = self._beat(2, 1.18)
        fade = a if self.view.calm else a * min(1.0, t / 0.25, (3.0 - t) / 0.3)
        self._tiles(c, x, y, a)
        lunge = math.sin(max(0.0, min(1.0, (t - 0.9) / 0.32)) * math.pi)
        back = 10 * math.sin(max(0.0, min(1.0, (t - 1.05) / 0.4)) * math.pi)
        self._face(c, "player", x + 14 + 18 * lunge, y + 4, 66, fade)
        self._face(c, "grunt", x + 72 + back, y + 34, 36, fade)
        if 1.05 < t < 1.9:
            c.text("4", x + 96, y + 26 - 16 * (t - 1.05), 26, kit.alpha(kit.TEXT, fade * min(1.0, (1.9 - t) * 3)), weight="bold", align="center", shadow=(0, 2, 5, (0, 0, 0, int(170 * fade))))

    # ------------------------------------------------------------------ the way so far
    def _plan(self, c, x, y, s, a: float = 1.0) -> None:
        """The way so far: floors, the stairs, what lies where you have been, and who is near."""
        w = self.game.w
        now = (w.depth, id(w.visible), sum(w.explored))
        if now != self.painted:
            self.painted = now
            tint = plan3d.TINTS[art3d.realm_for(w.depth).key]
            self.view.kit.plan.write(plan3d.paint(w.floor, w.explored, tint, w.visible).tobytes())
        c.image(self.view.kit.plan, x, y, dungeon.W * s, dungeon.H * s, color=(255, 255, 255, int(255 * a)))
        for kind, tx, ty in plan3d.things(w, self.view.halls.stairs):
            plan3d.mark(c, kind, x + (tx + 0.5) * s, y + (ty + 0.5) * s, s / 5.0, a)

    def _map_at(self) -> tuple:
        """The big plan: its corner, and how large a tile is on it."""
        W, H = self.size
        s = min((W - 72) / dungeon.W, (H - 290) / dungeon.H)
        return W / 2 - dungeon.W * s / 2, H / 2 - dungeon.H * s / 2 - 4, s

    def map_tile(self, pos) -> tuple | None:
        """The tile under a point of the big plan."""
        x, y, s = self._map_at()
        at = int((pos[0] - x) // s), int((pos[1] - y) // s)
        return at if 0 <= at[0] < dungeon.W and 0 <= at[1] < dungeon.H else None

    def _big_map(self, c, a: float) -> None:
        g, w, W, H = self.game, self.game.w, *self.size
        c.rect(0, 0, W, H, (4, 5, 9, int(216 * a)))
        x, y, s = self._map_at()
        c.text(f"{art3d.realm_for(w.depth).name}, floor {w.depth}", W / 2, y - 46, 34, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        self._plan(c, x, y, s, a)
        names = {"down": "Stairs", "out": "The way out", "back": "Back up"}
        for kind, tx, ty in self.view.halls.stairs:
            if kind in names and w.explored[ty * dungeon.W + tx]:
                c.text(names[kind], x + (tx + 0.5) * s, y + ty * s - 14, 22, kit.alpha(kit.TEXT, a), weight="semibold", align="center", shadow=(0, 2, 6, (0, 0, 0, int(220 * a))))
        device = g.input.last_device
        if device == "mouse":                                                 # where you would go
            at = self.map_tile(g.input.mouse_pos)
            if at is not None and w.explored[at[1] * dungeon.W + at[0]] and w.floor.walkable(*at):
                c.rect(x + at[0] * s - 2, y + at[1] * s - 2, s + 4, s + 4, (0, 0, 0, 0), radius=4, border=2.4, border_color=kit.alpha(AMBER, a))
        # what the marks mean
        size, at_y = 18.0, y + dungeon.H * s + 34
        there = {kind for kind, _x, _y in plan3d.things(w, self.view.halls.stairs)} | {"more"}
        rows, long = [[]], 0.0
        for kind, label in plan3d.LEGEND:
            if kind not in there:
                continue
            wide_ = c.measure(label, size, "semibold") + 50
            if rows[-1] and long + wide_ > W - 60:
                rows.append([])
                long = 0.0
            rows[-1].append((kind, label, wide_))
            long += wide_
        for row in rows:
            px = W / 2 - (sum(k[2] for k in row) - 28) / 2
            for kind, label, wide_ in row:
                plan3d.mark(c, kind, px + 6, at_y, 1.5, a)
                c.text(label, px + 20, at_y, size, kit.alpha(kit.DIM, a), weight="semibold", anchor="middle")
                px += wide_
            at_y += 32
        keys = {"mouse": [("Click", "Walk there"), ("M", "Close")], "touch": [], "gamepad": [("A", "To the stairs"), ("Y", "Close")]}.get(device, [("Enter", "To the stairs"), ("M", "Close")])
        if not w.stairs_known():
            keys = [k for k in keys if k[1] != "To the stairs"]
        if keys:
            px = W / 2 - (sum(k[2] for k in self._key_rows(c, keys, W, 20)[0]) - 26) / 2
            for key, label, long in self._key_rows(c, keys, W, 20)[0]:
                self._key(c, px, at_y + 2, key, label, 20, a)
                px += long
        else:
            c.text("Tap where you want to go, or beside the map to close it", W / 2, at_y + 18, kit.fit_text(c, "Tap where you want to go, or beside the map to close it", W - 40, 21, "semibold", 14), kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")

    # ------------------------------------------------------------------ the open pack
    def _pack(self, c, a: float) -> None:
        g, w, W, H = self.game, self.game.w, *self.size
        fade = lambda colour, k=1.0: kit.alpha(colour, a * k)  # noqa: E731
        c.rect(0, 0, W, H, (4, 5, 9, int(150 * a)))
        p, d = self.panel(), self._detail()
        kit.glass(c, *p, radius=28, fill=fade((18, 19, 27)), border=fade(kit.LINE), shadow=0.8 * a)
        x = p.x + 32
        c.text("Pack", x, p.y + 48, 38, fade(kit.TEXT), weight="bold", anchor="middle")
        c.text(f"{len(w.inv)} / {SLOTS}", x + c.measure("Pack", 38, "bold") + 18, p.y + 51, 22, fade(kit.DIM), weight="semibold", anchor="middle")
        # what you have on
        name, _lo, _hi = data.WEAPONS[w.weapon["tier"]]
        (lo, hi), (coat, _n) = w.atk_range, data.ARMOURS[w.armour["tier"]]
        col = ((p.w if self.upright else 498) - 56) / 2
        for i, (it, text, does) in enumerate(((w.weapon, name, f"{lo}\u2013{hi}"), (w.armour, coat, f"+{w.defence}"))):
            px, py = p.x + 28 + i * col, p.y + 100
            self._thing(c, it, px, py - 22, 44, a)
            size = kit.fit_text(c, f"{text}  {does}", col - 58, 20, "semibold", 13)
            c.text(text, px + 50, py, size, fade(kit.DIM), weight="semibold", anchor="middle")
            c.text(does, px + 50 + c.measure(text + "  ", size, "semibold"), py, size, fade(kit.TEXT), weight="bold", anchor="middle")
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
            note = "In use" if worn else self._better(it)
            room = r.w - 46 - r.h - 24 - (c.measure(note, 17, "semibold") + 18 if note else 0)
            c.text(w.item_name(it), r.x + 46 + r.h + 6, r.centery, kit.fit_text(c, w.item_name(it), room, 23, "semibold", 15), fade(kit.TEXT), weight="semibold", anchor="middle")
            if note:
                c.text(note, r.right - 18, r.centery, 17, fade(AMBER if worn or note == "Better" else kit.FAINT), weight="semibold", align="right", anchor="middle")
        c.rect(*d, fade((255, 255, 255, 10)), radius=20)
        if w.inv:
            self._about(c, w.inv[sel], d, a)
        else:
            c.text("Your pack is empty", d.centerx, d.centery, 24, fade(kit.DIM), weight="semibold", align="center", anchor="middle")
        labels = {"use": self._verb(w.inv[sel]) if w.inv else "Use", "drop": "Drop", "close": "Close"}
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

    @staticmethod
    def _verb(it: dict) -> str:
        return {"weapon": "Wield", "armour": "Wear", "potion": "Drink"}.get(it["k"], "Read")

    def _better(self, it: dict) -> str:
        """How a blade or a coat compares with the one you have on."""
        w = self.game.w
        now = {"weapon": w.weapon, "armour": w.armour}.get(it["k"])
        if now is None:
            return ""
        return "Better" if it["tier"] > now["tier"] else "Weaker" if it["tier"] < now["tier"] else "The same"

    def _about(self, c, it: dict, d: pygame.Rect, a: float) -> None:
        """What is known of a thing: its picture, its name and what it does."""
        w = self.game.w
        small = self.upright
        size = 116 if small else 200
        ink, dim = kit.alpha(kit.TEXT, a), kit.alpha(kit.DIM, a)
        name, about = w.item_name(it), w.item_info(it)
        strange = it["k"] == "potion" and it["id"] not in w.known
        gear = it["k"] in ("weapon", "armour") and it is not w.weapon and it is not w.armour
        if gear:
            now = w.weapon if it["k"] == "weapon" else w.armour
            about = ("Wield" if it["k"] == "weapon" else "Wear") + (f" it instead of the {w.item_name(now).split(' (')[0]}." if now else " it.")
        if small:                                                             # beside the picture
            self._thing(c, it, d.x + 14, d.y + 14 if strange or gear else d.centery - size / 2, size, a)
            x, room = d.x + 14 + size + 16, d.w - size - 46
            c.text(name, x, d.y + 30, kit.fit_text(c, name, room, 26, "bold", 17), ink, weight="bold", anchor="middle")
            lines = kit.wrap(c, about, room, 20, lines=2 if strange or gear else 4)
            for i, line in enumerate(lines):
                c.text(line, x, d.y + 62 + 26 * i, 20, dim, anchor="middle")
            box = (x, d.y + 62 + 26 * len(lines), room, d.bottom - 10)
        else:
            c.glow(d.centerx, d.y + 20 + size / 2, 140, (255, 180, 100, int(20 * a)))
            self._thing(c, it, d.centerx - size / 2, d.y + 20, size, a)
            c.text(name, d.centerx, d.y + 256, kit.fit_text(c, name, d.w - 40, 30, "bold", 18), ink, weight="bold", align="center", anchor="middle")
            lines = kit.wrap(c, about, d.w - 64, 22, lines=4)
            for i, line in enumerate(lines):
                c.text(line, d.centerx, d.y + 298 + 30 * i, 22, dim, align="center", anchor="middle")
            box = (d.x + 32, d.y + 304 + 30 * len(lines), d.w - 64, d.bottom - 16)
        if strange:
            self._odds(c, *box, a)
        elif gear:
            self._compare(c, it, *box, a)
        elif it["k"] == "potion" and not small:
            colour, shape = w.look[it["id"]]
            look = data.appearance_name(colour, shape)
            c.text(look[0].upper() + look[1:], d.centerx, d.bottom - 32, 19, kit.alpha(kit.FAINT, a), weight="semibold", align="center", anchor="middle")

    def _odds(self, c, x, y, w, bottom, a: float) -> None:
        """What it may be, and how likely each is: from the ones you have met already it can't be any more."""
        rows = odds(self.game.w)
        step = min(30.0, (bottom - y) / max(1, len(rows)))
        size = min(20.0, step * 0.72)
        name, most = max(c.measure(data.POTIONS[p]["name"], size, "semibold") for p, _k in rows) + 34, max(k for _p, k in rows)
        for i, (p, k) in enumerate(rows):
            cy = y + (i + 0.5) * step
            self.icons.draw(c, "plus" if p in GOOD else "minus", x + 8, cy, size * 0.8, kit.alpha((126, 230, 130) if p in GOOD else RED, a))
            c.text(data.POTIONS[p]["name"], x + 24, cy, size, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
            long = w - name - 52
            c.rect(x + name, cy - 3.5, max(7.0, long * k / most), 7, kit.alpha((206, 210, 226), a * 0.8), radius=3.5)
            c.text(f"{round(100 * k)}%", x + w, cy, size, kit.alpha(kit.DIM, a), weight="semibold", align="right", anchor="middle")

    def _compare(self, c, it: dict, x, y, w, bottom, a: float) -> None:
        """This one and the one you have on, on one scale: what a blow does, or how much less one does to you."""
        me, blade = self.game.w, it["k"] == "weapon"
        now = me.weapon if blade else me.armour
        most = data.WEAPONS[-1][2] + me.might if blade else data.ARMOURS[-1][1]
        step = min(62.0, (bottom - y) / 2)
        c_y = y + 8
        for label, one, colour in (("This one", it, AMBER), ("What you have", now, (190, 194, 210))):
            lo, hi = (data.WEAPONS[one["tier"]][1] + me.might, data.WEAPONS[one["tier"]][2] + me.might) if blade else (0, data.ARMOURS[one["tier"]][1])
            size = 19.0 if step > 50 else 17.0
            c.text(label, x, c_y + 10, size, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
            c.text(f"{lo}\u2013{hi}" if blade else f"+{hi}", x + w, c_y + 10, size + 2, kit.alpha(kit.TEXT, a), weight="bold", align="right", anchor="middle")
            c.rect(x, c_y + step * 0.52, w, 8, kit.alpha(BAR, a), radius=4)
            x0, x1 = x + w * lo / most, x + w * hi / most
            if x1 > x0:
                c.rect(x0, c_y + step * 0.52, max(8.0, x1 - x0), 8, kit.alpha(colour, a), radius=4)
            c_y += step

    # ------------------------------------------------------------------ when a run is over
    def over_a(self) -> float:
        """How much there is of the panel at the end."""
        g = self.game
        if not g.over:
            return 0.0
        return float(g.over_t > SEE) if self.view.calm else ease((g.over_t - SEE) / 0.35)

    def _look_back(self) -> dict:
        """All there is to say about the run, and the plans of its floors."""
        g, w = self.game, self.game.w
        floors = plan3d.all_floors(w)
        img = np.zeros((dungeon.H * 2, dungeon.W * 5, 4), np.uint8)
        for i, known in enumerate(floors):
            if known is not None:
                x, y = i % 5 * dungeon.W, i // 5 * dungeon.H
                img[y:y + dungeon.H, x:x + dungeon.W] = self._over_dark(plan3d.paint(*known, plan3d.TINTS[art3d.realm_for(i + 1).key], more=False))
        self.view.kit.plans.write(img.tobytes())
        by: dict = {}
        for source, n in w.hurt_by.items():
            kind = next((k for k in data.MONSTERS if data.some(k) == source), None)
            name, face = (data.the(kind), kind) if kind else CAUSES.get(source, (source, "dark"))
            old = by.get(name, (0, face))[0]
            by[name] = (old + n, face)
        hurt = sorted(((n, name, face) for name, (n, face) in by.items()), key=lambda h: (-h[0], h[1]))
        story = list(g.story) or [(w.depth, w.hp, w.max_hp, w.oil)]
        reached = {}                                       # the turn each floor was first come to
        for turn, (depth, *_rest) in enumerate(story):
            reached.setdefault(depth, turn)
        return {"floors": floors, "hurt": hurt, "story": story, "reached": reached, "killer": g.killer, "words": g.ending(), "best": g.before, "beaten": g.beaten or bool(g.before) and g.score > g.before,
                "felled": [(k, w.kills_by[k]) for k in FELLED if w.kills_by.get(k)]}

    @staticmethod
    def _over_dark(img: np.ndarray) -> np.ndarray:
        """These are small: stronger than on a plan that has the dungeon behind it."""
        img = img.copy()
        img[..., 3] = np.minimum(255, img[..., 3].astype(np.int32) * 2)
        return img

    def _over_box(self) -> tuple:
        W, H = self.size
        if W >= 1240:
            w, h = min(1500.0, W - 48), 820.0
        else:
            w, h = min(W - 24, 680.0), 1000.0
        return W / 2 - w / 2, (H - h) / 2 - 14, w, h

    def _run_over(self, c) -> None:
        a = self.over_a() * ease(1.0 - self.gone / 0.12)
        if a <= 0.004:
            return
        if self.ended is None:
            self.ended = self._look_back()
        g, calm, (W, H) = self.game, self.view.calm, self.size
        t = 9.0 if calm else g.over_t - SEE
        c.rect(0, 0, W, H, (4, 5, 9, int(120 * a)))
        x, y, w, h = self._over_box()
        y += 0.0 if calm else 26 * (1 - a)
        kit.glass(c, x, y, w, h, radius=30, fill=(15, 16, 23, int(246 * a)), border=kit.alpha(kit.LINE, a), shadow=0.9 * a)
        if w >= 1100:
            left, room = x + 44, min(500.0, w * 0.36)
            self._words_of(c, left, y, room, a, t)
            self._hurts(c, left, y + 506, room, 6, 43.0, a, t)
            right = left + room + 56
            wide_ = x + w - 44 - right
            self._ways(c, right, y + 46, wide_, a, t)
            low = y + 82 + 2 * (((wide_ - 4 * 14) / 5) * dungeon.H / dungeon.W + 34)
            graph = min(82.0, (y + 610 - low - 92) / 2)
            self._graphs(c, right, low + 22, wide_, graph, a, t)
            self._whom(c, right, y + 672, wide_, 64.0, a, t)
        else:
            left, room = x + 24, w - 48
            self._words_of(c, left, y, room, a, t)
            self._ways(c, left, y + 334, room, a, t)
            low = y + 362 + 2 * (((room - 4 * 8) / 5) * dungeon.H / dungeon.W + 26)
            self._graphs(c, left, low + 16, room, 46.0, a, t)
            self._hurts(c, left, y + 748, room, 3, 34.0, a, t)
            self._whom(c, left, y + 890, room, 44.0, a, t)
        if g.over_t > g.skip_after:
            device = g.input.last_device
            words = {"touch": "Tap to go on", "gamepad": "Press A to go on", "mouse": "Click to go on"}.get(device, "Press a key to go on")
            again = {"gamepad": ", View to play again", "touch": ""}.get(device, ", R to play again")
            self._pill(c, words + again, W / 2, y + h, a * (1.0 if calm else ease((g.over_t - g.skip_after) / 0.25)), 21)

    def _words_of(self, c, x, y, room, a: float, t: float) -> None:
        """How it went, what it was worth and what that was made of, and what would help the next time."""
        g, w, e = self.game, self.game.w, self.ended
        small = room > 520 or self.size[0] < 1240
        ink, dim, gold = kit.alpha(kit.TEXT, a), kit.alpha(kit.DIM, a), kit.alpha(AMBER, a)
        title, tip = e["words"]
        mode = "Daily challenge" if g.daily is not None else self.mode
        c.text(f"{mode.upper()}   \u00b7   {'THE WAY OUT' if w.won else f'FLOOR {w.depth}'}", x, y + 46, 16, dim, weight="semibold", tracking=0.12, anchor="middle")
        c.text(title, x, y + 102, kit.fit_text(c, title, room, 46), gold if w.won or e["beaten"] else ink, weight="bold")
        shown = 1.0 if self.view.calm else ease(t / 0.9)
        big = 72.0 if small else 92.0
        c.text(f"{round(g.score * shown):,}", x - 2, y + (174 if small else 196), kit.fit_text(c, f"{g.score:,}", room * (0.55 if small else 1.0), big), ink, weight="bold")
        best = "best" if g.daily is None else "best of today"
        if e["beaten"]:
            under = f"New {best}. It was {e['best']:,}"
        else:
            under = f"Your {best} is {e['best']:,}" if e["best"] else "The first one to beat"
        c.text(under, x, y + (206 if small else 232), 20, gold if e["beaten"] else dim, weight="semibold", anchor="middle")
        parts = ((count(w.score_depth, "floor") if not w.won else "All ten floors", w.score_depth * 1000), *([(count(w.bosses, "boss", "bosses"), w.bosses * 1000)] if w.bosses else []),
                 ("Gold", w.gold), (count(w.kills, "creature"), w.kills * 50))
        px, wide_, py, step = (x + room * 0.58, room * 0.42, y + 128, 29) if small else (x, room, y + 278 - 4 * (len(parts) - 3), 32 - 3 * (len(parts) - 3))
        for i, (label, n) in enumerate(parts):
            c.text(label, px, py + i * step, 19, dim, weight="semibold", anchor="middle")
            c.text(f"{round(n * shown):,}", px + wide_, py + i * step, 20, ink, weight="bold", align="right", anchor="middle")
            if not small:
                c.rect(px, py + i * step + step / 2 - 1, wide_, 1.2, (255, 255, 255, int(20 * a)))
        ty, size = (y + 252, 20) if small else (y + 398, 22)
        for n, line in enumerate(kit.wrap(c, tip, room - 38, size, "semibold", lines=3)):
            if not n:
                self.icons.draw(c, "trophy" if w.won else "bulb", x + 12, ty, 25, gold)
            c.text(line, x + 38, ty + (size + 7) * n, size, ink, weight="semibold", anchor="middle")

    def _ways(self, c, x, y, w, a: float, t: float) -> None:
        """The ten floors, each as far as you have seen it. They come one after another, as you came to them."""
        e, small = self.ended, w < 700
        deep = sum(f is not None for f in e["floors"])
        c.text("THE WAY DOWN", x, y, 15, kit.alpha(kit.DIM, a), weight="semibold", tracking=0.12, anchor="middle")
        c.text(f"{count(deep, 'floor')} in {count(self.game.w.turn, 'turn')}", x + w, y, 18, kit.alpha(kit.TEXT, a), weight="semibold", align="right", anchor="middle")
        gap = 8.0 if small else 14.0
        cw = (w - 4 * gap) / 5
        ch, row = cw * dungeon.H / dungeon.W, cw * dungeon.H / dungeon.W + (26 if small else 34)
        for i, known in enumerate(e["floors"]):
            px, py = x + i % 5 * (cw + gap), y + (22 if small else 30) + i // 5 * row
            k = 1.0 if self.view.calm else ease((t - 0.15 - 0.09 * i) / 0.25)
            boss = i + 1 in (5, 10)
            c.rect(px, py, cw, ch, (255, 255, 255, int((14 if known is None else 9) * a)), radius=7)
            if known is not None and k > 0:
                c.image(self.view.kit.plans, px, py, cw, ch, color=(255, 255, 255, int(255 * a * k)), src=(i % 5 / 5, i // 5 / 2, (i % 5 + 1) / 5, (i // 5 + 1) / 2))
            here = i + 1 == self.game.w.depth
            c.text(f"{i + 1}", px + 2, py + ch + (11 if small else 14), 15 if small else 17, kit.alpha(kit.TEXT if known is not None else kit.FAINT, a), weight="bold", anchor="middle")
            if boss:
                name = "Warden" if i == 4 else "Eater" if small else "Lantern Eater"
                c.text(name, px + cw, py + ch + (11 if small else 14), 12 if small else 15, kit.alpha(kit.DIM if known is not None else kit.FAINT, a), weight="semibold", align="right", anchor="middle")
            if here and k > 0:
                w_ = self.game.w
                plan3d.mark(c, "way" if w_.won else "you", px + (w_.px + 0.5) * cw / dungeon.W, py + (w_.py + 0.5) * ch / dungeon.H, 1.25, a * k)
                c.rect(px, py, cw, ch, (0, 0, 0, 0), radius=7, border=2.0, border_color=kit.alpha(AMBER, a * k))

    def _graphs(self, c, x, y, w, h, a: float, t: float) -> None:
        """Health and light over the turns, one under the other on the same line of time, with the floors between them."""
        e, story = self.ended, self.ended["story"]
        n, small = len(story), h < 60
        gap = 32.0 if small else 40.0
        share = 1.0 if self.view.calm else ease((t - 0.35) / DRAWS)
        upto = max(1, int(share * n + 0.999)) if share > 0 else 0
        tx = lambda i: x + w * (i + 1) / n  # noqa: E731
        steps = max(1, math.ceil(n / 260))
        spots = sorted({*range(0, n, steps), n - 1})
        marks = sorted((turn, depth) for depth, turn in e["reached"].items())
        lowest = min(range(n), key=lambda i: (story[i][1] / story[i][2], i))
        for g_, (label, value, colour) in enumerate((("HEALTH", lambda s: s[1] / s[2], RED), ("LIGHT", lambda s: s[3] / data.OIL_MAX, OIL))):
            top = y + g_ * (h + gap) + 14
            c.text(label, x, top - 14, 15, kit.alpha(kit.DIM, a), weight="semibold", tracking=0.12, anchor="middle")
            for turn, _depth in marks[1:]:                                     # where a floor began
                c.rect(tx(turn) - 0.6, top, 1.2, h, (255, 255, 255, int(38 * a)))
            c.rect(x, top + h, w, 1.4, (255, 255, 255, int(70 * a)))
            last = None
            for i in spots:
                if i >= upto:
                    break
                px, py = tx(i), top + h - h * max(0.0, min(1.0, value(story[i])))
                x0, y0 = last or (x, top + h - h * max(0.0, min(1.0, value(story[0]))))
                c.rect(x0, min(y0, py), max(0.6, px - x0), top + h - min(y0, py), (*colour, int(26 * a)))
                c.line(x0, y0, px, py, 2.2, kit.alpha(colour, a), 1.05)
                last = (px, py)
            if label == "HEALTH" and share >= 1.0 and not self.game.w.alive:
                c.circle(*last, 5, kit.alpha(RED, a), border=1.6, border_color=(15, 16, 23, int(255 * a)))
            elif label == "HEALTH" and share >= 1.0:                            # how close it got
                px, py = tx(lowest), top + h - h * value(story[lowest])
                c.circle(px, py, 4.5, kit.alpha(RED, a))
                words = f"Down to {story[lowest][1]}"
                right = px + 10 + c.measure(words, 15, "semibold") < x + w
                c.text(words, px + (10 if right else -10), min(py - 10, top + h - 14), 15, kit.alpha(kit.TEXT, a), weight="semibold", align="left" if right else "right", anchor="middle", shadow=(0, 1, 4, (0, 0, 0, int(200 * a))))
        low, free = y + 2 * h + gap + 14 + (13 if small else 16), x - 9.0
        for k, (turn, depth) in enumerate(marks):                              # and which one it was, wherever its number has room
            at = x if k == 0 else tx(turn)
            words = f"Floor {depth}" if k == 0 else f"{depth}"
            wide_ = c.measure(words, 14, "semibold")
            if at >= free + 8 and at + wide_ < x + w:
                c.text(words, at, low, 14, kit.alpha(kit.DIM, a), weight="semibold", anchor="middle")
                free = at + wide_

    def _hurts(self, c, x, y, w, rows: int, step: float, a: float, t: float) -> None:
        """Who or what took how much of your health."""
        e = self.ended
        total = self.game.w.damage_taken
        c.text("WHAT TOOK YOUR HEALTH", x, y, 15, kit.alpha(kit.DIM, a), weight="semibold", tracking=0.12, anchor="middle")
        c.text(f"{total:,} in all" if total else "Nothing did", x + w, y, 18, kit.alpha(kit.TEXT, a), weight="semibold", align="right", anchor="middle")
        hurt = e["hurt"]
        if len(hurt) > rows:                                                   # the rest in one line
            hurt = [*hurt[:rows - 1], (sum(h[0] for h in hurt[rows - 1:]), f"{len(hurt) - rows + 1} others", None)]
        most = max((h[0] for h in hurt), default=1)
        size = 17.0 if step < 40 else 19.0
        name_w = 150.0 if step < 40 else 176.0
        k = 1.0 if self.view.calm else ease((t - 0.5) / 0.9)
        for i, (n, name, face) in enumerate(hurt):
            cy, r = y + 20 + (i + 0.5) * step, step - 6
            if face in data.MONSTERS:
                self._face(c, face, x - 2, cy - r / 2, r, a)
            elif face:
                self.icons.draw(c, {"poison": "bolt", "dark": "flame"}[face], x + r / 2 - 2, cy, r * 0.6, kit.alpha((126, 230, 130) if face == "poison" else (150, 140, 190), a))
            c.text(name, x + r + 8, cy, kit.fit_text(c, name, name_w - r - 14 + 34, size, "semibold", 12), kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
            bx = x + name_w + 40
            long = x + w - bx - 48
            c.rect(bx, cy - 5, max(10.0, long * n / most * k), 10, kit.alpha((214, 108, 104), a), radius=4)
            c.text(f"{n:,}", x + w, cy, size, kit.alpha(kit.TEXT, a), weight="bold", align="right", anchor="middle")

    def _whom(self, c, x, y, w, size: float, a: float, t: float) -> None:
        """Whom you felled, and how many of each."""
        e = self.ended
        run = self.game.w
        whom = [count(n, one) for n, one in ((run.kills, "creature"), (run.kills_by.get("imp", 0), "imp")) if n]        # (imps are worth nothing)
        c.text("FELLED", x, y, 15, kit.alpha(kit.DIM, a), weight="semibold", tracking=0.12, anchor="middle")
        c.text(" and ".join(whom) or "Nobody", x + w, y, 18, kit.alpha(kit.TEXT, a), weight="semibold", align="right", anchor="middle")
        col = min(w / max(1, len(e["felled"])), size * 1.75)
        for i, (kind, many) in enumerate(e["felled"]):
            k = 1.0 if self.view.calm else ease((t - 0.6 - 0.06 * i) / 0.25)
            px, one = x + i * col, min(size, col - 4)
            self._face(c, kind, px - 2, y + 16 + (size - one) / 2, one, a * k)
            c.text(f"{many}", px + one / 2, y + 16 + size + 12, 20 if size > 50 else 17, kit.alpha(kit.TEXT, a * k), weight="bold", align="center", anchor="middle")
