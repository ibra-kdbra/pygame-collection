"""Tumble Block's level select in the engine window: twenty-four cards with pictures of the levels, a row for each place, and
the chosen level standing beside them in its lake.

The pictures are rendered from the game itself (``tools/tumble_block_shots.py --pictures``), seen exactly as the level select
sees the level, so one can give way to the other. They stand in for a level that is still being made, and for one that isn't
open yet. Everything is in UI pixels (1080 tall).
"""

from __future__ import annotations

import math

import pygame

from ...engine import textures
from ...engine.assets import PACKAGE_ROOT
from ...shell import kit
from . import art3d
from .game import NLEVELS, features
from .hud3d import GOLD
from .levels import LEVELS, PARS

FOLDER = PACKAGE_ROOT / "places" / "block_roll"
COLS = 6
MARGIN, GAP = 60.0, 14.0
TOP, STEP = 208.0, 203.0                  # where the first row of cards begins, and how far apart rows are at most
WORDS = 54.0                              # the part of a card under its picture
SHAPE = 0.66                              # how tall a card's picture is for its width
NIGHT = (8, 12, 18)
PANEL_H = 196.0
SETTLE = 0.12                             # seconds on a level before it is asked for: a sweep over the cards makes nothing


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


# ---------------------------------------------------------------------------- where things are
def _edges(ui_size) -> tuple:
    """Left and right: a wide screen keeps it all near the middle."""
    half = min(ui_size[0] / 2, 960.0) - MARGIN
    return ui_size[0] / 2 - half, ui_size[0] / 2 + half


def card_rect(i: int, ui_size) -> tuple[float, float, float, float]:
    """Level ``i``'s card: six across on the left, a row for each place."""
    left, right = _edges(ui_size)
    w = min(162.0, ((right - left) * 0.575 - (COLS - 1) * GAP) / COLS)
    row, col = divmod(i, COLS)
    return left + col * (w + GAP), TOP + row * STEP, w, w * SHAPE + WORDS


def panel_rect(ui_size) -> tuple[float, float, float, float]:
    """What there is to know about the chosen level, under it."""
    x, _y, w, _h = card_rect(COLS - 1, ui_size)
    left, right = x + w + 48, _edges(ui_size)[1]
    _x, y, _w, h = card_rect(NLEVELS - 1, ui_size)
    return left, y + h - PANEL_H, right - left, PANEL_H


def play_rect(ui_size) -> tuple[float, float, float, float]:
    x, y, w, h = panel_rect(ui_size)
    return x + w - 28 - 168, y + h - 28 - 70, 168.0, 70.0


def stage(ui_size) -> tuple[float, float, float, float]:
    """The part of the window where the level stands, for ``art3d.staged``: over the panel, as large as there is room."""
    (x, y, w, _h), (W, H) = panel_rect(ui_size), ui_size
    top, low = 150.0, y - 34
    return round((x + w / 2) / W, 4), round((top + low) / 2 / H, 4), round(w * 1.04 / W, 4), round((low - top) / H, 4)


STAGE = stage((1920.0, 1080.0))           # where the pictures show the level


def as_rect(rect) -> pygame.Rect:
    return pygame.Rect(*(round(v) for v in rect))


# ---------------------------------------------------------------------------- pictures
class Pictures:
    """The pictures of the levels, read and sent to the GPU the first time each is wanted: a few a frame at most."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.left = math.inf                 # how many may still be read in this frame
        self._all: dict = {}

    def get(self, i: int):
        """The picture of a level; None if its file is missing, or until its turn comes."""
        if i not in self._all:
            if self.left <= 0:
                return None
            self.left -= 1
            file = FOLDER / f"{i + 1:02d}.jpg"
            self._all[i] = textures.load(self.ctx, file, name=f"level_{i + 1}") if file.exists() else None
        return self._all[i]

    def release(self) -> None:
        for t in self._all.values():
            if t is not None:
                t.release()
        self._all.clear()


class Menu:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.pictures = host.shared("block_roll.pictures", Pictures)
        self.icons = host.gfx.icons
        self.t = 0.0
        self.focus = [kit.Spring(0.0, 260.0) for _ in LEVELS]
        self.shown = None                    # the level that stands there
        self.live = 0.0                      # how far its picture has given way to the level itself
        self.gone = (0, 1.0)                 # the level before it, and how far that has faded
        self.still = 0.0                     # seconds on the chosen level
        self.refused = (0, 9.0)              # a locked card that was asked for, and how long ago

    # ------------------------------------------------------------------ for the view and the pointer
    def stage(self) -> tuple:
        return stage(self.view.ui_size)

    def press_rect(self, i: int) -> pygame.Rect:
        return as_rect(card_rect(i, self.view.ui_size))

    def play_rect(self) -> pygame.Rect:
        return as_rect(play_rect(self.view.ui_size))

    def refuse(self, i: int) -> None:
        """A locked level was asked for: its card shakes its head."""
        self.refused = (i, 0.0)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        self.pictures.left = 2 if self.view.kit.ahead.threaded else math.inf
        self.refused = (self.refused[0], self.refused[1] + dt)
        for i, spring in enumerate(self.focus):
            spring.target = float(i == g.sel)
            spring.update(dt)
        if g.sel != self.shown:
            if self.shown is not None:
                self.gone = (self.shown, 0.0)
            self.shown, self.live, self.still = g.sel, 0.0, 0.0
        self.gone = (self.gone[0], min(1.0, self.gone[1] + dt / 0.3))
        self.still += dt
        if g._unlocked(self.shown):
            if self.still > SETTLE:
                self.view.browse()
            if self.view.live(self.shown):
                self.live = 1.0 if self.view.calm else min(1.0, self.live + dt / 0.45)

    def draw(self, gfx, dt: float) -> None:
        g = self.game
        self.update(dt)
        W, H = self.view.ui_size
        if self.live > 0:
            self.view.preview(gfx, self.shown, dt)
        c = gfx.begin_ui()
        if self.live < 1.0:
            shut = not g._unlocked(self.shown)
            if self.gone[1] < 1.0 and self.live <= 0.0:
                self.picture(c, self.gone[0], W, H, 1.0 if g._unlocked(self.gone[0]) else 0.45)
            self.picture(c, self.shown, W, H, 0.45 if shut else 1.0, (1.0 - ease(self.live)) * (self.gone[1] if self.live <= 0.0 else 1.0))
        c.gradient(0, 0, W * 0.72, H, (*NIGHT, 224), (*NIGHT, 0), angle=0.0)            # dark enough to read on, over a day at the lake
        c.gradient(0, 0, W, 200, (*NIGHT, 170), (*NIGHT, 0))
        c.gradient(0, H - 200, W, 200, (*NIGHT, 0), (*NIGHT, 190))
        self._heading(c)
        for i in range(NLEVELS):
            self._card(c, i)
        self._panel(c, self.shown)
        self._foot(c, W, H)
        c.end()

    def picture(self, c, i: int, W: float, H: float, light: float = 1.0, a: float = 1.0) -> None:
        """The picture of a level over the whole window, the level where the level select has it."""
        art = self.pictures.get(i)
        if art is None:
            c.rect(0, 0, W, H, kit.alpha(kit.mix(NIGHT, self.view.haze(i), light), a))
            return
        tw, th = art.size
        k = max(W / tw, H / th)
        du, dv = W / (tw * k), H / (th * k)
        x, y, _w, _h = self.stage()
        edge = STAGE[0] + STAGE[2] * 0.52                               # where the level ends, which a narrow window must not cut off
        u = min(1 - du, max(0.0, STAGE[0] - x * du, edge - du))
        v = min(1 - dv, max(0.0, STAGE[1] - y * dv))
        shade = int(255 * light)
        c.image(art, 0, 0, W, H, color=(shade, shade, shade, int(255 * a)), src=(u, v, u + du, v + dv))

    def _heading(self, c) -> None:
        g = self.game
        left = card_rect(0, self.view.ui_size)[0]
        x, _y, w, _h = card_rect(COLS - 1, self.view.ui_size)
        right = x + w
        c.text("Choose a level", left, 96, 50, kit.TEXT, weight="bold")
        c.text("Clear one to open the next.", left, 132, 23, kit.DIM)
        line = f"{g._total_stars()} of {3 * NLEVELS}"
        tw = c.measure(line, 28, "bold")
        self.icons.draw(c, "star", right - tw - 26, 86, 32, GOLD)
        c.text(line, right, 86, 28, kit.TEXT, weight="bold", align="right", anchor="middle")
        cleared = sum(1 for i in range(NLEVELS) if g._stars(i))
        c.text(f"{cleared} of {NLEVELS} cleared", right, 132, 20, kit.DIM, align="right")
        for world, key in enumerate(art3d.PLACES):
            y = card_rect(world * COLS, self.view.ui_size)[1] - 18
            name = art3d.LOOKS[key].name.upper()
            c.text(name, left, y, 16, kit.TEXT, weight="semibold", anchor="middle", tracking=0.18)
            got = sum(g._stars(i) for i in range(world * COLS, world * COLS + COLS))
            text = f"{got} of {3 * COLS}"
            nw, tw = c.measure(name, 16, "semibold", 0.18), c.measure(text, 16, "semibold")
            c.text(text, left + nw + 18, y, 16, kit.DIM, weight="semibold", anchor="middle")
            c.line(left + nw + tw + 34, y, right, y, 1.2, (255, 255, 255, 44))

    def _card(self, c, i: int) -> None:
        g = self.game
        x, y, w, h = card_rect(i, self.view.ui_size)
        k = max(0.0, min(1.0, self.focus[i].value))
        shut = not g._unlocked(i)
        if not self.view.calm:
            y += 36 * (1 - ease((self.t - 0.014 * i) / 0.4)) - 4 * k
            who, ago = self.refused
            if who == i and ago < 0.4:
                x += 8 * math.sin(ago * 48) * (1 - ago / 0.4)
        radius, ph = 16.0, w * SHAPE
        c.shadow(x, y, w, h, radius=radius, blur=22, color=(0, 0, 0, int(80 + 70 * k)), offset=(0, 8))
        c.rect(x, y, w, h, (20, 27, 34, 236), radius=radius)
        art = self.pictures.get(i)
        shade = int(255 * (0.4 if shut else 0.86 + 0.14 * k))
        with c.clip(x, y, w, ph):                                          # round at the top, straight where the words begin
            if art is None:
                c.rect(x, y, w, ph + radius, kit.mix(NIGHT, self.view.haze(i), shade / 255), radius=radius)
            else:
                c.image(art, x, y, w, ph + radius, color=(shade, shade, shade), radius=radius, src=self._crop(k, (ph + radius) / ph))
        if shut:
            self.icons.draw(c, "lock", x + w / 2, y + ph / 2, 28, (206, 212, 220))
        c.circle(x + 21, y + 21, 14, (*NIGHT, 200))
        c.text(f"{i + 1}", x + 21, y + 22, 16, kit.alpha(kit.TEXT, 0.6 if shut else 1.0), weight="bold", align="center", anchor="middle")
        if not shut and not g._stars(i) and i:
            c.rect(x + w - 50, y + 10, 42, 22, GOLD, radius=11)
            c.text("NEW", x + w - 29, y + 22, 12, kit.INK, weight="bold", align="center", anchor="middle", tracking=0.06)
        name = LEVELS[i].name
        c.text(name, x + 11, y + ph + 18, kit.fit_text(c, name, w - 20, 17, min_size=10.0), kit.alpha(kit.TEXT, 0.55 if shut else 1.0), weight="bold", anchor="middle")
        low = y + ph + 39
        if shut:
            c.text(f"Clear level {i}", x + 11, low, 14, kit.FAINT, weight="semibold", anchor="middle")
        else:
            self.view.hud.stars(c, x + 18, low, g._stars(i), 15, 18)
            best = g._best_moves(i)
            if best is not None and w > 130:
                c.text(f"{best} moves" if best != 1 else "1 move", x + w - 11, low, 14, kit.DIM, weight="semibold", align="right", anchor="middle")
        c.rect(x, y, w, h, (0, 0, 0, 0), radius=radius, border=1.2, border_color=(255, 255, 255, 40))
        kit.focus_ring(c, x, y, w, h, radius, k)

    @staticmethod
    def _crop(k: float, taller: float) -> tuple:
        """The part of a picture with the level in it, a little nearer when chosen (``taller`` than a card's picture at the bottom)."""
        x, y, w, h = STAGE
        wide = max(w, h / SHAPE * 9 / 16) * (1.0 - 0.05 * k)
        high = wide * SHAPE * 16 / 9
        u, v = min(x - wide / 2, 1 - wide), max(0.0, y - high / 2)
        return u, v, u + wide, v + high * taller

    def _panel(self, c, i: int) -> None:
        """The chosen level: its place, what is on its floors, how few moves it takes, your best, and Play."""
        g = self.game
        level = LEVELS[i]
        x, y, w, h = panel_rect(self.view.ui_size)
        shut = not g._unlocked(i)
        kit.glass(c, x, y, w, h, fill=(18, 25, 32, 222))
        px, py, pw, ph = play_rect(self.view.ui_size)
        c.text(f"LEVEL {i + 1}   ·   {art3d.LOOKS[art3d.PLACES[level.world]].name.upper()}", x + 28, y + 42, 17, GOLD, weight="semibold", tracking=0.14)
        c.text(level.name, x + 28, y + 88, kit.fit_text(c, level.name, w * 0.58, 42, min_size=24.0), kit.TEXT, weight="bold")
        on_it = features(level)
        c.text(on_it, x + 28, y + 121, kit.fit_text(c, on_it, px - x - 44, 21, "regular", 12.0), kit.DIM)
        at, base = x + 28, y + h - 36
        best = g._best_moves(i)
        for text in (f"3 stars in {PARS[i]}", f"Your best {best}" if best is not None else ""):
            icon = "star" if text.startswith("3") else "trophy"
            if text and at + 32 + c.measure(text, 21, "semibold") < px - 12:
                self.icons.draw(c, icon, at + 11, base, 23, GOLD if icon == "star" else kit.DIM)
                c.text(text, at + 32, base, 21, kit.TEXT, weight="semibold", anchor="middle")
                at += 32 + c.measure(text, 21, "semibold") + 26
        self.view.hud.stars(c, x + w - 28 - 74, y + 42, 0 if shut else g._stars(i), 28, 32)
        if shut:
            c.rect(px, py, pw, ph, (255, 255, 255, 16), radius=ph / 2, border=1.2, border_color=(255, 255, 255, 30))
            self.icons.draw(c, "lock", px + pw / 2, py + ph / 2, 30, kit.DIM)
        else:
            beat = 1.0 if self.view.calm else 0.6 + 0.4 * math.sin(self.t * 3.6)
            kit.pill(c, self.icons, px, py, pw, ph, "Play", icon="play", primary=True, focus=beat, size=27)

    def _foot(self, c, W: float, H: float) -> None:
        g = self.game
        left = card_rect(0, self.view.ui_size)[0]
        y = H - 48
        if g.toast_t > 0:
            c.text(g.toast, left, y, 25, kit.alpha(GOLD, min(1.0, g.toast_t / 0.4)), weight="semibold", anchor="middle")
            return
        device = g.input.last_device
        if device in ("mouse", "touch"):
            c.text(f"{'Tap' if device == 'touch' else 'Click'} a level to play it", left, y, 22, kit.DIM, anchor="middle")
            return
        keys = [("D-pad", "Choose"), ("A", "Play"), ("B", "Leave")] if device == "gamepad" else [("Arrows", "Choose"), ("Enter", "Play"), ("Esc", "Leave")]
        for key, label in keys:
            left += kit.keycap(c, left, y - 17, key, label, size=20)
