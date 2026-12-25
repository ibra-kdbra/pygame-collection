"""Tumble Block's HUD in the engine window, in UI pixels (1080 tall): the level on the left, the moves on their way to two
stars in the middle, help on the right, and below a dial that shows which side you look from.

The HUD only reads the game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

import pygame

from ...shell import kit
from . import art3d, rules
from .levels import PARS

MARGIN = 44.0
GOLD, DUSK = (255, 210, 104), (150, 150, 162)
GLASS = (12, 18, 24, 176)
BUTTON = 30.0                                           # the round buttons' radius
DIAL = 40.0                                             # the dial's
KEY = 42.0                                              # the arrows' on the screen, and how far they stand from their middle
REACH = 78.0
VEIL = 0.5                                              # seconds for the haze to clear from a new level
TOP = ("levels", "hint", "undo", "restart")             # the buttons at the top, from the right
ARROWS = {"up": rules.UP, "down": rules.DOWN, "left": rules.LEFT, "right": rules.RIGHT}
NAMES = ("A", "B")


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.icons = host.gfx.icons
        self.t = 0.0
        self.notes: list = []                           # [text, colour, size, age, life, where in the engine's world]
        self.beat = 9.0                                 # seconds since the last move was made
        self.key_a = 0.0                                # how much of the keys' names shows, and of the arrows for a finger
        self.pad_a = 0.0
        self.tip_a = 0.0
        self.twin_a = 0.0
        self.waited = 0.0                               # seconds a level has kept the player waiting

    # ------------------------------------------------------------------ where things are, for the pointer
    def _edges(self) -> tuple:
        cx = self.view.ui_size[0] / 2
        half = min(cx, 960.0) - MARGIN                  # a wide screen keeps it all near the middle
        return cx - half, cx + half

    def _button(self, key: str) -> tuple:
        """A button's middle and its radius."""
        (left, right), h = self._edges(), self.view.ui_size[1]
        if key in TOP:
            return right - BUTTON - TOP.index(key) * (2 * BUTTON + 16), 74.0, BUTTON
        y = h - 78.0
        if key in ("rot_l", "rot_r"):
            return left + BUTTON + (0.0 if key == "rot_l" else 2 * (BUTTON + DIAL + 14)), y, BUTTON
        mx, my = right - REACH - KEY - 10, h - REACH - KEY - 34
        if key == "swap":
            return mx - REACH - 2 * KEY - 26, my, KEY
        a = self._way(key)
        return mx + math.cos(a) * REACH, my + math.sin(a) * REACH, KEY

    @staticmethod
    def _way(key: str) -> float:
        """The way an arrow key rolls the block over the screen: the view is always turned a little off the floors' rows."""
        return {"up": -math.pi / 2, "down": math.pi / 2, "left": math.pi, "right": 0.0}[key] - art3d.YAW

    def button_rect(self, key: str) -> pygame.Rect:
        x, y, r = self._button(key)
        return pygame.Rect(round(x - r), round(y - r), round(2 * r), round(2 * r))

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "roll":
            self.beat = 0.0
        elif kind == "start":
            self.notes = []
        elif kind == "toggled":
            for cell in kw["cells"]:
                k, group = g.level.tiles[cell]
                if k in (rules.SOFT, rules.HARD) and group in kw["groups"]:
                    x, _y, z = self.view.spot(cell, 0.0)
                    up = g.state[-1] >> group & 1
                    self._note(f"Bridge {'up' if up else 'down'}", kit.mix(art3d.GROUPS[group], (255, 255, 255), 0.35), 27, 1.2, (x, 1.7, z))

    def _note(self, text: str, colour, size: float, life: float, where) -> None:
        self.notes = [*self.notes[-3:], [text, colour, size, 0.0, life, where]]

    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        self.beat += dt
        for n in self.notes:
            n[3] += dt
        self.notes = [n for n in self.notes if n[3] < n[4]]
        device = g.input.last_device
        for name, on in (("key_a", device == "keyboard"), ("pad_a", device in ("mouse", "touch")), ("twin_a", g.state[0] == 1),
                         ("tip_a", not g.first_move and g.phase in ("idle", "intro", "drop") and not g.over and g.toast_t <= 0)):
            setattr(self, name, kit.damp(getattr(self, name), float(on), 9, dt))

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        v = self.view
        W, H = v.ui_size
        c = gfx.begin_ui()
        a = 1.0 - ease(v.risen / VEIL)                  # the haze a new level comes out of
        if a > 0.004:
            c.rect(0, 0, W, H, (*v.haze(self.game.idx), int(255 * a)))
        if v.show_hud:
            left, right = self._edges()
            self._tags(c)
            self._level(c, left)
            self._moves(c, W / 2)
            self._buttons(c)
            self._dial(c)
            self._keys(c, left)
            self._pad(c)
            self._notes(c)
            self._words(c, W, H)
        c.end()

    @staticmethod
    def plate(c, x: float, y: float, w: float, h: float, a: float = 1.0) -> None:
        radius = min(36.0, h / 2.6)
        c.shadow(x, y, w, h, radius=radius, blur=26, color=(0, 0, 0, int(90 * a)))
        c.rect(x, y, w, h, kit.alpha(GLASS, a), radius=radius, border=1.5, border_color=(255, 255, 255, int(34 * a)))

    def stars(self, c, x: float, y: float, n: int, size: float, step: float, dim: float = 1.0) -> None:
        for i in range(3):
            self.icons.draw(c, "star", x + i * step, y, size, kit.alpha(GOLD, dim) if i < n else (255, 255, 255, int(56 * dim)))

    def _level(self, c, x: float) -> None:
        """Which level, the place it is in, and your best there."""
        g = self.game
        label = f"{art3d.LOOKS[art3d.PLACES[g.level.world]].name.upper()}   ·   LEVEL {g.idx + 1}"
        best = g._best_moves(g.idx)
        low = f"Best {best}" if best is not None else "Not cleared yet"
        w = max(c.measure(g.level.name, 34, "bold"), c.measure(label, 15, "semibold", 0.12), 92 + c.measure(low, 20, "semibold"), 190) + 56
        self.plate(c, x, 30, w, 126)
        c.text(label, x + 28, 60, 15, kit.DIM, weight="semibold", tracking=0.12)
        c.text(g.level.name, x + 28, 101, 34, kit.TEXT, weight="bold")
        self.stars(c, x + 39, 130, g._stars(g.idx), 22, 27)
        c.text(low, x + 120, 131, 20, kit.DIM, weight="semibold", anchor="middle")

    def _moves(self, c, cx: float) -> None:
        """The moves made, over a bar with two stars on it: up to the first you get three, up to the second two."""
        g = self.game
        par = PARS[g.idx]
        two = par + max(2, par // 2)                    # the last move that still gives two stars
        w = 340.0
        self.plate(c, cx - w / 2, 26, w, 108)
        n, word = str(g.moves), "move" if g.moves == 1 else "moves"
        size = 56 * (1.0 if self.view.calm else 1.0 + 0.14 * max(0.0, 1.0 - self.beat / 0.2) ** 2)
        a, d = c.measure(n, 56, "bold"), c.measure(word, 24, "semibold")
        at = cx - (a + d + 12) / 2
        c.text(n, at + a / 2, 86, size, kit.TEXT, weight="bold", align="center")
        c.text(word, at + a + 12, 86, 24, kit.DIM, weight="semibold")
        bw, x, y = w - 68, cx - (w - 68) / 2, 108.0
        c.rect(x, y - 4, bw, 8, (255, 255, 255, 40), radius=4)
        if g.moves:
            c.rect(x, y - 4, max(8.0, bw * min(1.0, g.moves / (two + 1))), 8, GOLD if g.moves <= two else DUSK, radius=4, intensity=1.1)
        for mark in (par, two):
            self.icons.draw(c, "star", x + bw * mark / (two + 1), y, 21, GOLD if g.moves <= mark else DUSK)

    def _round(self, c, b, icon: str, a: float = 1.0) -> None:
        g = self.game
        x, y, r = self._button(b.key)
        over = g.input.last_device == "mouse" and self.button_rect(b.key).collidepoint(g.input.mouse_pos)
        r *= 1.0 - 0.1 * b.press
        c.shadow(x - r, y - r, 2 * r, 2 * r, radius=r, blur=22, color=(0, 0, 0, int(90 * a)))
        c.circle(x, y, r, kit.alpha(GLASS, a))
        kit.round_button(c, self.icons, x, y, r, icon, hover=float(over))

    def _buttons(self, c) -> None:
        g = self.game
        for b in g.buttons:
            if b.key in TOP:
                self._round(c, b, b.icon)
                x, y, r = self._button(b.key)
                if self.key_a > 0.02:
                    c.text(b.label or "L", x, y + r + 22, 17, kit.alpha(kit.TEXT, 0.9 * self.key_a), weight="bold", align="center", anchor="middle", shadow=(0, 1, 8, (0, 0, 0, int(200 * self.key_a))))
            elif b.key in ("rot_l", "rot_r"):
                self._round(c, b, b.icon)

    def _dial(self, c) -> None:
        """How the view stands: a mark for each side of the floors, the golden one where the up arrow goes at first."""
        x = self._button("rot_l")[0] + BUTTON + DIAL + 14
        y, r = self._button("rot_l")[1], DIAL
        c.shadow(x - r, y - r, 2 * r, 2 * r, radius=r, blur=22, color=(0, 0, 0, 110))
        c.circle(x, y, r, GLASS, border=1.5, border_color=(255, 255, 255, 40))
        for k in range(4):
            a = k * math.pi / 2 - self.game.cam_yaw - math.pi / 2
            ca, sa = math.cos(a), math.sin(a)
            c.line(x + ca * r * 0.5, y + sa * r * 0.5, x + ca * r * 0.8, y + sa * r * 0.8, 2.5 if k else 4.5, (255, 255, 255, 110) if k else GOLD)

    def _keys(self, c, left: float) -> None:
        """The keys that matter now, beside the dial."""
        if self.key_a < 0.02:
            return
        keys = [("Q E", "Turn"), *((("Tab", "Other cube"),) if self.game.state[0] == 1 else ())]
        x, y = self._button("rot_r")[0] + BUTTON + 16, self._button("rot_l")[1]
        w = 20 + sum(max(c.measure(k, 16, "semibold") + 18, 30) + 36 + c.measure(n, 18) for k, n in keys)
        if self.key_a > 0.5:
            self.plate(c, x, y - 28, w, 56)
            x += 20
            for key, label in keys:
                x += kit.keycap(c, x, y - 16, key, label)

    def _pad(self, c) -> None:
        """Arrows for a finger or the mouse, each pointing the way it rolls the block."""
        g, a = self.game, self.pad_a
        if a < 0.02:
            return
        for b in g.buttons:
            if b.key in ARROWS:
                x, y, r = self._button(b.key)
                over = g.input.last_device == "mouse" and self.button_rect(b.key).collidepoint(g.input.mouse_pos)
                r *= 1.0 - 0.1 * b.press
                c.shadow(x - r, y - r, 2 * r, 2 * r, radius=r, blur=22, color=(0, 0, 0, int(80 * a)))
                c.circle(x, y, r, kit.alpha(GLASS, a), border=1.5, border_color=(255, 255, 255, int((150 if over else 44) * a)))
                way = self._way(b.key)
                ca, sa = math.cos(way), math.sin(way)
                tip = (x + ca * 11, y + sa * 11)
                for s in (-1, 1):
                    c.line(tip[0], tip[1], x - ca * 7 - s * sa * 16, y - sa * 7 + s * ca * 16, 5, kit.alpha(kit.TEXT, a))
            elif b.key == "swap" and self.twin_a > 0.02:
                x, y, r = self._button(b.key)
                r *= 1.0 - 0.1 * b.press
                k = a * self.twin_a
                c.shadow(x - r, y - r, 2 * r, 2 * r, radius=r, blur=22, color=(0, 0, 0, int(80 * k)))
                c.circle(x, y, r, kit.alpha(GLASS, k), border=1.5, border_color=(255, 255, 255, int(44 * k)))
                self.icons.draw(c, "shuffle", x, y, r * 0.9, kit.alpha(kit.TEXT, k))

    def _tags(self, c) -> None:
        """A and B over the two cubes: the one you move stands out."""
        g = self.game
        if g.state[0] != 1 or g.phase in ("fall", "win") or g.over:
            return
        for i, body in enumerate(g.cubes):
            at = self.view.over(body, 0.62) if body.vis and body.off_y < 9.0 else None
            if at is None:
                continue
            on = i == g.active
            x, y = at[0], at[1] - (8 if self.view.calm or not on else 8 + 5 * math.sin(self.t * 5))
            r = 21.0 if on else 15.0
            colour = kit.mix(art3d.TWINS[i], (255, 255, 255), 0.1)
            c.shadow(x - r, y - 2 * r, 2 * r, 2 * r, radius=r, blur=14, color=(0, 0, 0, 110 if on else 60))
            if on:
                for s in (-1, 1):                       # a point under it, down to the cube
                    c.line(x + s * r * 0.5, y - r * 0.62, x, y + r * 0.36, 7, colour)
            c.circle(x, y - r, r, colour if on else (*GLASS[:3], 200), border=2.0, border_color=(255, 255, 255) if on else kit.alpha(colour, 0.7))
            c.text(NAMES[i], x, y - r + 1, r * 1.15, kit.INK if on else kit.alpha(colour, 0.9), weight="bold", align="center", anchor="middle")

    def _notes(self, c) -> None:
        for text, colour, size, age, life, where in self.notes:
            at = self.view.screen(*where)
            if at is None:
                continue
            a = max(0.0, min(1.0, (life - age) * 3.0 / life, age / 0.07))
            up = 0.0 if self.view.calm else 40 * (1.0 - (1.0 - age / life) ** 2)
            size *= 1.0 + (0.0 if self.view.calm else 0.25 * max(0.0, 1.0 - age / 0.16))
            w, h = c.measure(text, size, "bold") + size, size * 1.4
            x, y = at[0], at[1] - up
            c.rect(x - w / 2, y - h / 2, w, h, (12, 18, 24, int(170 * a)), radius=h / 2)
            c.text(text, x, y, size, kit.alpha(colour, a), weight="bold", align="center", anchor="middle")

    # ------------------------------------------------------------------ words
    def _pill(self, c, text: str, cx: float, y: float, a: float, room: float, strong: bool = False) -> None:
        if a <= 0.01:
            return
        size = kit.fit_text(c, text, room - 60, 25.0, "semibold", 15.0)
        w, h = c.measure(text, size, "semibold") + 60, 55.0
        self.plate(c, cx - w / 2, y - h / 2, w, h, a)
        c.text(text, cx, y, size, kit.alpha(kit.TEXT if strong else (214, 220, 226), a), weight="semibold", align="center", anchor="middle")

    def _words(self, c, W: float, H: float) -> None:
        """What is new in this level, until the first move, and what the game has to say."""
        g = self.game
        left = self._button("rot_r")[0] + BUTTON + 30 + 150 * self.key_a       # between the dial and the arrows
        room = 2 * min(W / 2 - left, self._button("swap")[0] - KEY - 20 - W / 2 if self.pad_a > 0.5 else W)
        if g.toast_t > 0 and not g.over:
            self._pill(c, g.toast, W / 2, H - 62, min(1.0, g.toast_t / 0.4), room, strong=True)
        elif g.tip():
            self._pill(c, g.tip(), W / 2, H - 62, self.tip_a, room)

    # ------------------------------------------------------------------ a level still being made
    def loading(self, gfx, dt: float) -> None:
        """Only when a level is opened in the first moments: its picture, its name, and three lights taking turns."""
        g = self.game
        self.t += dt
        self.waited += dt
        a = ease((self.waited - 0.12) / 0.25)           # a wait of a few frames is no reason for words
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, self.view.haze(g.idx))
        self.view.menu.picture(c, g.idx, W, H, 1.0 - 0.45 * a)
        cx = W * 0.27
        c.text(f"LEVEL {g.idx + 1}", cx, H * 0.42, 22, kit.alpha(GOLD, a), weight="semibold", align="center", anchor="middle", tracking=0.2)
        c.text(g.level.name, cx, H * 0.42 + 58, kit.fit_text(c, g.level.name, W * 0.46, 72), kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        for i in range(3):
            k = 0.35 + 0.65 * max(0.0, math.sin(self.t * 5 - i * 0.8))
            c.circle(cx + (i - 1) * 34, H * 0.42 + 140, 7, kit.alpha((art3d.TWINS[0], GOLD, art3d.TWINS[1])[i], k * a))
        c.end()
