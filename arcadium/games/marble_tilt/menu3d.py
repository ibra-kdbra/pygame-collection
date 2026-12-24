"""Marble Garden's course select in the engine window: twelve cards with pictures of the courses, and the chosen one
standing beside them for real.

The pictures are rendered from the game itself (``tools/marble_garden_shots.py --pictures``), seen exactly as the course
select sees the garden, so one can give way to the other. They stand in for a course that is still being planted, and
for one that isn't open yet. Everything is in UI pixels (1080 tall).
"""

from __future__ import annotations

import math

import pygame

from ...engine import textures
from ...engine.assets import PACKAGE_ROOT
from ...shell import kit
from . import art3d
from .cast3d import CUP
from .game import NCOURSES, features, fmt_time
from .hud3d import CYAN, GOLD, Hud
from .levels import COURSES

FOLDER = PACKAGE_ROOT / "places" / "marble_tilt"
MARGIN, GAP = 60.0, 18.0
TOP, ROWS = 184.0, 694.0                  # where the cards begin, and how much room there is for them
COLS = 4
NIGHT = (8, 12, 18)
PANEL_H = 196.0
SETTLE = 0.12                             # seconds on a course before it is asked for: a sweep over the cards plants nothing


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


# ---------------------------------------------------------------------------- where things are
def _edges(ui_size) -> tuple:
    """Left and right: a wide screen keeps it all near the middle."""
    half = min(ui_size[0] / 2, 960.0) - MARGIN
    return ui_size[0] / 2 - half, ui_size[0] / 2 + half


def card_rect(i: int, ui_size) -> tuple[float, float, float, float]:
    """Course ``i``'s card: four across on the left, a 16:9 picture over its name."""
    left, right = _edges(ui_size)
    w = min(232.0, ((right - left) * 0.555 - 3 * GAP) / 4)
    h = w * 9 / 16 + 84
    row, col = divmod(i, COLS)
    return left + col * (w + GAP), TOP + row * (h + min(56.0, (ROWS - 3 * h) / 2)), w, h


def panel_rect(ui_size) -> tuple[float, float, float, float]:
    """What there is to know about the chosen course, under its garden."""
    x, _y, w, _h = card_rect(COLS - 1, ui_size)
    left, right = x + w + 48, _edges(ui_size)[1]
    _x, y, _w, h = card_rect(NCOURSES - 1, ui_size)
    return left, y + h - PANEL_H, right - left, PANEL_H


def play_rect(ui_size) -> tuple[float, float, float, float]:
    x, y, w, h = panel_rect(ui_size)
    return x + w - 30 - 172, y + h - 28 - 70, 172.0, 70.0


def stage(ui_size) -> tuple[float, float, float, float]:
    """Where the garden stands, for ``art3d.camera``: over the panel, as large as there is room."""
    (x, y, w, _h), (W, H) = panel_rect(ui_size), ui_size
    top, low = TOP - 40, y - 16
    return (x + w / 2) / W * 1280, (top + low) / 2 / H * 720, w / min(W, H * 16 / 9) * 1280 * 0.96, (low - top) / H * 720


STAGE = stage((1920.0, 1080.0))           # where the pictures show the garden, in 1280x720


def as_rect(rect) -> pygame.Rect:
    return pygame.Rect(*(round(v) for v in rect))


# ---------------------------------------------------------------------------- pictures
class Pictures:
    """The pictures of the courses, read and sent to the GPU the first time each is wanted: a few a frame at most."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.left = math.inf                 # how many may still be read in this frame
        self._all: dict = {}

    def get(self, i: int):
        """The picture of a course; None if its file is missing, or until its turn comes."""
        if i not in self._all:
            if self.left <= 0:
                return None
            self.left -= 1
            file = FOLDER / f"{i + 1:02d}.jpg"
            self._all[i] = textures.load(self.ctx, file, name=f"course_{i + 1}") if file.exists() else None
        return self._all[i]

    def release(self) -> None:
        for t in self._all.values():
            if t is not None:
                t.release()
        self._all.clear()


class Menu:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.pictures = host.shared("marble_tilt.pictures", Pictures)
        self.icons = host.gfx.icons
        self.t = 0.0
        self.focus = [kit.Spring(0.0, 260.0) for _ in COURSES]
        self.shown = None                    # the course whose garden stands there
        self.live = 0.0                      # how far its picture has given way to the garden itself
        self.gone = (0, 1.0)                 # the course before it, and how far that has faded
        self.still = 0.0                     # seconds on the chosen course
        self.refused = (0, 9.0)              # a locked card that was asked for, and how long ago

    # ------------------------------------------------------------------ for the view and the pointer
    def stage(self) -> tuple:
        return stage(self.view.ui_size)

    def press_rect(self, i: int) -> pygame.Rect:
        return as_rect(card_rect(i, self.view.ui_size))

    def play_rect(self) -> pygame.Rect:
        return as_rect(play_rect(self.view.ui_size))

    def refuse(self, i: int) -> None:
        """A locked course was asked for: its card shakes its head."""
        self.refused = (i, 0.0)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        self.pictures.left = 1 if self.view.kit.ahead.threaded else math.inf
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
        if self.live > 0 and g.preview is not None:
            self.view.preview(gfx, self.shown, g.preview, self.t, dt)
        c = gfx.begin_ui()
        if self.live < 1.0:
            shut = not g._unlocked(self.shown)
            if self.gone[1] < 1.0 and self.live <= 0.0:
                self.picture(c, self.gone[0], W, H, 1.0 if g._unlocked(self.gone[0]) else 0.45)
            self.picture(c, self.shown, W, H, 0.45 if shut else 1.0, (1.0 - ease(self.live)) * (self.gone[1] if self.live <= 0.0 else 1.0))
        c.gradient(0, 0, W * 0.72, H, (*NIGHT, 214), (*NIGHT, 0), angle=0.0)            # dark enough to read on, over a day in the hills
        c.gradient(0, 0, W, 210, (*NIGHT, 170), (*NIGHT, 0))
        c.gradient(0, H - 220, W, 220, (*NIGHT, 0), (*NIGHT, 190))
        self._heading(c)
        for i in range(NCOURSES):
            self._card(c, i)
        self._panel(c, self.shown)
        self._foot(c, W, H)
        c.end()

    def picture(self, c, i: int, W: float, H: float, light: float = 1.0, a: float = 1.0) -> None:
        """The picture of a course over the whole window, its garden where the course select has it."""
        art = self.pictures.get(i)
        if art is None:
            c.rect(0, 0, W, H, kit.alpha(kit.mix(NIGHT, self.view.haze(i), light), a))
            return
        tw, th = art.size
        k = max(W / tw, H / th)
        du, dv = W / (tw * k), H / (th * k)
        x, y, _w, _h = self.stage()
        edge = (STAGE[0] + STAGE[2] * 0.52) / 1280                      # where the garden ends, which a narrow window must not cut off
        u = min(1 - du, max(0.0, STAGE[0] / 1280 - x / 1280 * du, edge - du))
        v = min(1 - dv, max(0.0, STAGE[1] / 720 - y / 720 * dv))
        shade = int(255 * light)
        c.image(art, 0, 0, W, H, color=(shade, shade, shade, int(255 * a)), src=(u, v, u + du, v + dv))

    def _heading(self, c) -> None:
        g = self.game
        left = card_rect(0, self.view.ui_size)[0]
        x, _y, w, _h = card_rect(COLS - 1, self.view.ui_size)
        right = x + w
        c.text("Choose a course", left, 100, 50, kit.TEXT, weight="bold")
        c.text("Clear one to open the next.", left, 136, 23, kit.DIM)
        got, best = g._total_stars(), 3 * NCOURSES
        line = f"{got} of {best}"
        tw = c.measure(line, 28, "bold")
        self.icons.draw(c, "star", right - tw - 26, 90, 32, GOLD)
        c.text(line, right, 90, 28, kit.TEXT, weight="bold", align="right", anchor="middle")
        cleared = sum(1 for i in range(NCOURSES) if g._stars(i))
        c.text(f"{cleared} of {NCOURSES} cleared", right, 136, 20, kit.DIM, align="right")

    def _card(self, c, i: int) -> None:
        g = self.game
        x, y, w, h = card_rect(i, self.view.ui_size)
        k = max(0.0, min(1.0, self.focus[i].value))
        shut = not g._unlocked(i)
        if not self.view.calm:
            y += 40 * (1 - ease((self.t - 0.025 * i) / 0.4)) - 5 * k
            who, ago = self.refused
            if who == i and ago < 0.4:
                x += 8 * math.sin(ago * 48) * (1 - ago / 0.4)
        radius = 20.0
        ph = w * 9 / 16
        c.shadow(x, y, w, h, radius=radius, blur=26, color=(0, 0, 0, int(90 + 70 * k)), offset=(0, 10))
        c.rect(x, y, w, h, (20, 27, 34, 236), radius=radius)
        art = self.pictures.get(i)
        shade = int(255 * (0.42 if shut else 0.84 + 0.16 * k))
        with c.clip(x, y, w, ph):                                          # round at the top, straight where the words begin
            if art is None:
                c.rect(x, y, w, ph + radius, kit.mix(NIGHT, self.view.haze(i), shade / 255), radius=radius)
            else:
                c.image(art, x, y, w, ph + radius, color=(shade, shade, shade), radius=radius, src=self._crop(k, (ph + radius) / ph))
        if shut:
            self.icons.draw(c, "lock", x + w / 2, y + ph / 2, 34, (206, 212, 220))
        c.circle(x + 26, y + 26, 16, (*NIGHT, 190))
        c.text(f"{i + 1}", x + 26, y + 27, 18, kit.alpha(kit.TEXT, 0.6 if shut else 1.0), weight="bold", align="center", anchor="middle")
        if not shut and not g._stars(i) and i:
            c.rect(x + w - 64, y + 13, 52, 26, GOLD, radius=13)
            c.text("NEW", x + w - 38, y + 27, 14, kit.INK, weight="bold", align="center", anchor="middle", tracking=0.06)
        name = COURSES[i].name
        c.text(name, x + 16, y + ph + 28, kit.fit_text(c, name, w - 30, 22, min_size=13.0), kit.alpha(kit.TEXT, 0.55 if shut else 1.0), weight="bold", anchor="middle")
        if shut:
            c.text(f"Clear course {i}", x + 16, y + ph + 59, 17, kit.FAINT, weight="semibold", anchor="middle")
        else:
            self.view.hud.stars(c, x + 26, y + ph + 59, g._stars(i), 20, 24)
            best = g._best_time(i)
            if best is not None:
                c.text(f"{fmt_time(best)}s", x + w - 16, y + ph + 59, 18, kit.DIM, weight="semibold", align="right", anchor="middle")
        c.rect(x, y, w, h, (0, 0, 0, 0), radius=radius, border=1.2, border_color=(255, 255, 255, 40))
        kit.focus_ring(c, x, y, w, h, radius, k)

    @staticmethod
    def _crop(k: float, taller: float) -> tuple:
        """The part of a picture with the garden in it, a little nearer when chosen (``taller`` than 16:9 at the bottom)."""
        x, y, w, _h = STAGE
        wide = w * (1.1 - 0.06 * k) / 1280
        high = wide
        u, v = x / 1280 - wide / 2, y / 720 - high / 2
        return u, v, u + wide, v + high * taller

    def _panel(self, c, i: int) -> None:
        """The chosen course: its garden, its clock and its gems, your best, and Play."""
        g = self.game
        course = COURSES[i]
        x, y, w, h = panel_rect(self.view.ui_size)
        shut = not g._unlocked(i)
        kit.glass(c, x, y, w, h, fill=(18, 25, 32, 216))
        px, py, pw, ph = play_rect(self.view.ui_size)
        garden = art3d.LOOKS[art3d.WORLDS[course.world]].name
        c.text(f"COURSE {i + 1}   ·   {garden.upper()}", x + 30, y + 42, 17, CUP, weight="semibold", tracking=0.14)
        c.text(course.name, x + 30, y + 88, kit.fit_text(c, course.name, w * 0.58, 42, min_size=24.0), kit.TEXT, weight="bold")
        on_it = features(course)
        c.text(on_it, x + 30, y + 121, kit.fit_text(c, on_it, px - x - 50, 21, "regular", 14.0), kit.DIM)
        at, base = x + 30, y + h - 36
        for icon, text in ((("timer", f"{int(course.time_limit)} s")), ("gem", str(len(course.gems)))):
            if icon == "gem":
                Hud.gem(c, at + 11, base, 17, True)
            else:
                self.icons.draw(c, icon, at + 11, base, 25, kit.DIM)
            c.text(text, at + 32, base, 22, kit.TEXT, weight="semibold", anchor="middle")
            at += 32 + c.measure(text, 22, "semibold") + 34
        best = g._best_time(i)
        if best is not None:
            text = f"Best {fmt_time(best)} s"
            if at + 32 + c.measure(text, 22, "semibold") < px - 16:
                self.icons.draw(c, "trophy", at + 11, base, 24, kit.DIM)
                c.text(text, at + 32, base, 22, kit.TEXT, weight="semibold", anchor="middle")
        self.view.hud.stars(c, x + w - 30 - 74, y + 42, 0 if shut else g._stars(i), 28, 32)
        if shut:
            c.rect(px, py, pw, ph, (255, 255, 255, 16), radius=ph / 2, border=1.2, border_color=(255, 255, 255, 30))
            self.icons.draw(c, "lock", px + pw / 2, py + ph / 2, 30, kit.DIM)
        else:
            beat = 1.0 if self.view.calm else 0.6 + 0.4 * math.sin(self.t * 3.6)
            kit.pill(c, self.icons, px, py, pw, ph, "Play", icon="play", primary=True, focus=beat, size=27)

    def _foot(self, c, W: float, H: float) -> None:
        g = self.game
        left = card_rect(0, self.view.ui_size)[0]
        y = H - 66
        if g.toast_t > 0:
            a = min(1.0, g.toast_t / 0.4)
            c.text(g.toast, left, y, 25, kit.alpha(CYAN, a), weight="semibold", anchor="middle")
            return
        device = g.input.last_device
        if device in ("mouse", "touch"):
            c.text(f"{'Tap' if device == 'touch' else 'Click'} a course to play it", left, y, 22, kit.DIM, anchor="middle")
            return
        keys = [("D-pad", "Choose"), ("A", "Play"), ("B", "Leave")] if device == "gamepad" else [("Arrows", "Choose"), ("Enter", "Play"), ("Esc", "Leave")]
        for key, label in keys:
            left += kit.keycap(c, left, y - 17, key, label, size=20)
