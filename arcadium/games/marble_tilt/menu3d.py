"""Marble Garden's course select in the engine window: twelve cards with pictures of the courses, and the chosen one
standing beside them for real, over a plate that says what its three stars are for.

What you have won since you were last here arrives while you look: the new stars one by one, and the next course unlocks.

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
from .game import NCOURSES, features, goals, seconds
from .hud3d import BRASS, BRASS_HI, GOLD, Hud, pop
from .levels import COURSES

FOLDER = PACKAGE_ROOT / "places" / "marble_tilt"
MARGIN, GAP = 60.0, 18.0
TOP, ROWS = 184.0, 694.0                  # where the cards begin, and how much room there is for them
COLS = 4
NIGHT = (8, 12, 18)
PANEL_H = 196.0
NARROW = 1340.0                           # a window with less width than this has the panel under the cards
BACK = 28.0                               # the round back button's radius
STAR_IN, STAR_STEP, OPEN_IN = 0.55, 0.22, 0.35         # new stars: the first, the next; then the lock goes
SETTLE = 0.12                             # seconds on a course before it is asked for: a sweep over the cards plants nothing


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


# ---------------------------------------------------------------------------- where things are
def _edges(ui_size) -> tuple:
    """Left and right: a wide screen keeps it all near the middle."""
    half = min(ui_size[0] / 2, 479.0 if ui_size[0] < NARROW else 960.0) - MARGIN
    return ui_size[0] / 2 - half, ui_size[0] / 2 + half


def card_rect(i: int, ui_size) -> tuple[float, float, float, float]:
    """Course ``i``'s card: four across on the left, a 16:9 picture over its name."""
    left, right = _edges(ui_size)
    if ui_size[0] < NARROW:
        w, (row, col) = (right - left - 3 * GAP) / 4, divmod(i, COLS)
        return left + col * (w + GAP), 160 + row * (w * 9 / 16 + 98), w, w * 9 / 16 + 84
    w = min(232.0, ((right - left) * 0.555 - 3 * GAP) / 4)
    h = w * 9 / 16 + 84
    row, col = divmod(i, COLS)
    return left + col * (w + GAP), TOP + row * (h + min(56.0, (ROWS - 3 * h) / 2)), w, h


def panel_rect(ui_size) -> tuple[float, float, float, float]:
    """What there is to know about the chosen course, under its garden."""
    x, _y, w, _h = card_rect(COLS - 1, ui_size)
    left, right = x + w + 48, _edges(ui_size)[1]
    _x, y, _w, h = card_rect(NCOURSES - 1, ui_size)
    if ui_size[0] < NARROW:
        return _edges(ui_size)[0], y + h + 16, x + w - _edges(ui_size)[0], PANEL_H
    return left, y + h - PANEL_H, right - left, PANEL_H


def play_rect(ui_size) -> tuple[float, float, float, float]:
    x, y, w, h = panel_rect(ui_size)
    return x + w - 30 - 172, y + h - 28 - 70, 172.0, 70.0


def back_at(ui_size) -> tuple[float, float]:
    return _edges(ui_size)[0] + BACK, 88.0


def stage(ui_size) -> tuple[float, float, float, float]:
    """Where the garden stands, for ``art3d.camera``: over the panel, as large as there is room."""
    (x, y, w, _h), (W, H) = panel_rect(ui_size), ui_size
    top, low = TOP - 40, y - 16
    if W < NARROW:                        # no room of its own: it is behind the cards
        x, w = 0.0, W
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
        self.fresh: dict = {}                # stars won since the last visit: (course, which) -> when it arrives
        self.opening: dict = {}              # and the courses that opened: course -> when its lock goes

    def enter(self) -> tuple:
        """The course select comes up. Returns when each new star arrives and when each lock goes, for the ear."""
        g = self.game
        self.t = 0.0
        now = [g._stars(i) for i in range(NCOURSES)]
        seen = g.data.get("seen")
        was = seen if isinstance(seen, list) and len(seen) == NCOURSES and all(isinstance(n, int) for n in seen) else now
        self.fresh, self.opening = {}, {}
        for i in range(NCOURSES):
            for n in range(was[i], now[i]):
                self.fresh[i, n] = STAR_IN + STAR_STEP * len(self.fresh)
        last = max(self.fresh.values(), default=0.0)
        for i in range(NCOURSES - 1):
            if now[i] and not was[i] and not now[i + 1]:
                self.opening[i + 1] = last + OPEN_IN
        if now != seen:
            g.data["seen"] = now
            g.save()
        return tuple(self.fresh.values()), tuple(self.opening.values())

    def _in(self, when: float) -> float:
        """How far something that arrives at ``when`` has come: 0 before, 1 once it is there."""
        return 1.0 if self.view.calm else max(0.0, min(1.0, (self.t - when) / 0.35))

    # ------------------------------------------------------------------ for the view and the pointer
    def stage(self) -> tuple:
        return stage(self.view.ui_size)

    def press_rect(self, i: int) -> pygame.Rect:
        return as_rect(card_rect(i, self.view.ui_size))

    def play_rect(self) -> pygame.Rect:
        return as_rect(play_rect(self.view.ui_size))

    def back_rect(self) -> pygame.Rect:
        x, y = back_at(self.view.ui_size)
        return as_rect((x - BACK - 6, y - BACK - 6, 2 * BACK + 12, 2 * BACK + 12))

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
        if W < NARROW:
            c.rect(0, 0, W, H, (*NIGHT, 150))
        else:
            c.gradient(0, 0, W * 0.72, H, (*NIGHT, 214), (*NIGHT, 0), angle=0.0)        # dark enough to read on, over a day in the hills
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
        ui = self.view.ui_size
        x, y = back_at(ui)
        inp = g.input
        over = float(inp.last_device == "mouse" and self.back_rect().collidepoint(inp.mouse_pos))
        self.view.hud._round(c, x, y, BACK, "back", "", 1.0, over)
        left = x + BACK + 24
        cx, _y, cw, _h = card_rect(COLS - 1, ui)
        right = cx + cw
        got, most = g._total_stars() - sum(1 for when in self.fresh.values() if self._in(when) < 0.5), 3 * NCOURSES
        cleared = sum(1 for i in range(NCOURSES) if g._stars(i))
        c.text("Choose a course", left, 100, 50, kit.TEXT, weight="bold")
        line = "Clear one to open the next." if cleared < NCOURSES else f"{most - got} stars still to win." if most - got > 1 else "One star still to win." if got < most else "Every star is yours."
        c.text(line, left, 136, 23, kit.DIM)
        line = f"{got} of {most}"
        tw = c.measure(line, 28, "bold")
        self.icons.draw(c, "star", right - tw - 26, 90, 32, GOLD)
        c.text(line, right, 90, 28, kit.TEXT, weight="bold", align="right", anchor="middle")
        c.text(f"{cleared} of {NCOURSES} cleared", right, 136, 20, kit.DIM, align="right")

    def _card(self, c, i: int) -> None:
        g = self.game
        x, y, w, h = card_rect(i, self.view.ui_size)
        k = max(0.0, min(1.0, self.focus[i].value))
        shut = not g._unlocked(i)
        opened = self._in(self.opening[i]) if i in self.opening else float(not shut)       # 0 locked, 1 open
        shut = opened <= 0.0
        if not self.view.calm:
            y += 40 * (1 - ease((self.t - 0.025 * i) / 0.4)) - 5 * k
            who, ago = self.refused
            if who == i and ago < 0.4:
                x += 8 * math.sin(ago * 48) * (1 - ago / 0.4)
        radius = 20.0
        ph = w * 9 / 16
        c.shadow(x, y, w, h, radius=radius, blur=26, color=(0, 0, 0, int(90 + 70 * k)), offset=(0, 10))
        c.rect(x, y, w, h, (14, 25, 26, 238), radius=radius)
        art = self.pictures.get(i)
        shade = int(255 * (0.42 + (0.42 + 0.16 * k) * opened))
        with c.clip(x, y, w, ph):                                          # round at the top, straight where the words begin
            if art is None:
                c.rect(x, y, w, ph + radius, kit.mix(NIGHT, self.view.haze(i), shade / 255), radius=radius)
            else:
                c.image(art, x, y, w, ph + radius, color=(shade, shade, shade), radius=radius, src=self._crop(k, (ph + radius) / ph))
        if opened < 1.0:                                                   # the lock comes off when it is opened
            self.icons.draw(c, "lock", x + w / 2, y + ph / 2 - 26 * opened, 34 * (1 + 0.7 * opened), kit.alpha((206, 212, 220), 1.0 - opened))
        c.circle(x + 26, y + 26, 16, (*NIGHT, 190))
        c.text(f"{i + 1}", x + 26, y + 27, 18, kit.alpha(kit.TEXT, 0.6 if shut else 1.0), weight="bold", align="center", anchor="middle")
        if not shut and not g._stars(i) and i:
            s = pop(opened)
            c.rect(x + w - 38 - 26 * s, y + 26 - 13 * s, 52 * s, 26 * s, GOLD, radius=13 * s)
            c.text("NEW", x + w - 38, y + 27, 14 * s, kit.INK, weight="bold", align="center", anchor="middle", tracking=0.06)
        name = COURSES[i].name
        c.text(name, x + 16, y + ph + 28, kit.fit_text(c, name, w - 30, 22, min_size=13.0), kit.alpha(kit.TEXT, 0.55 if shut else 1.0), weight="bold", anchor="middle")
        if shut:
            words = f"Clear course {i}"
            c.text(words, x + 16, y + ph + 59, kit.fit_text(c, words, w - 30, 17, "semibold", 11.0), kit.FAINT, weight="semibold", anchor="middle")
        else:
            self._stars(c, i, x + 26, y + ph + 59, 20, 24)
            best = g._best_time(i)
            if best is not None:
                c.text(seconds(best), x + w - 16, y + ph + 59, 18, kit.DIM, weight="semibold", align="right", anchor="middle")
        c.rect(x, y, w, h, (0, 0, 0, 0), radius=radius, border=1.4, border_color=(*BRASS, 56 if shut else 104))
        kit.focus_ring(c, x, y, w, h, radius, k)

    def _stars(self, c, i: int, x: float, y: float, size: float, step: float) -> None:
        """A course's stars; the ones that are new come in with a flash."""
        hud = self.view.hud
        have = self.game._stars(i)
        for n in range(3):
            k = self._in(self.fresh[i, n]) if (i, n) in self.fresh else float(n < have)
            at = x + n * step
            hud._star(c, at, y, size, (255, 255, 255, 56))
            if k > 0.0:
                if k < 1.0:
                    c.glow(at, y, size * (0.6 + k), (*GOLD, int(190 * (1.0 - k))), softness=size)
                hud._star(c, at, y, size * pop(k), GOLD)

    @staticmethod
    def _crop(k: float, taller: float) -> tuple:
        """The part of a picture with the garden in it, a little nearer when chosen (``taller`` than 16:9 at the bottom)."""
        x, y, w, _h = STAGE
        wide = w * (1.1 - 0.06 * k) / 1280
        high = wide
        u, v = x / 1280 - wide / 2, y / 720 - high / 2
        return u, v, u + wide, v + high * taller

    def _panel(self, c, i: int) -> None:
        """The chosen course: its garden, what is on it, your best time, what each star is for, and Play."""
        g = self.game
        course = COURSES[i]
        x, y, w, h = panel_rect(self.view.ui_size)
        shut = not g._unlocked(i)
        Hud.plate(c, x, y, w, h)
        px, py, pw, ph = play_rect(self.view.ui_size)
        garden = art3d.LOOKS[art3d.WORLDS[course.world]].name
        c.text(f"COURSE {i + 1}   ·   {garden.upper()}", x + 30, y + 42, 17, BRASS_HI, weight="semibold", tracking=0.14)
        best = g._best_time(i)
        if best is not None:
            text = f"Best {seconds(best)}"
            c.text(text, x + w - 30, y + 36, 22, kit.TEXT, weight="semibold", align="right", anchor="middle")
            self.icons.draw(c, "trophy", x + w - 30 - c.measure(text, 22, "semibold") - 20, y + 36, 22, BRASS_HI)
        c.text(course.name, x + 30, y + 88, kit.fit_text(c, course.name, w * 0.58, 42, min_size=24.0), kit.TEXT, weight="bold")
        room = px - x - 50
        there = f"{features(course)}   ·   {seconds(course.time_limit)}"
        c.text(there, x + 30, y + 120, kit.fit_text(c, there, room, 21, "regular", 13.0), kit.DIM)
        if shut:
            words = f"Clear {COURSES[i - 1].name} to open it"
            c.text(words, x + 30, y + h - 36, kit.fit_text(c, words, room, 21, "semibold", 13.0), kit.alpha(kit.TEXT, 0.8), weight="semibold", anchor="middle")
            c.rect(px, py, pw, ph, (255, 255, 255, 16), radius=ph / 2, border=1.2, border_color=(255, 255, 255, 30))
            self.icons.draw(c, "lock", px + pw / 2, py + ph / 2, 30, kit.DIM)
            return
        aims, size = ("Home", *goals(course)[1:]), 21.0
        wide = sum(c.measure(what, size, "semibold") for what in aims)
        size *= min(1.0, room / (wide + 3 * 30 + 2 * 24))                  # a narrow window has less room
        at, base = x + 30, y + h - 36
        for n, what in enumerate(aims):
            have = n < g._stars(i)
            self.view.hud._star(c, at + size * 0.55, base, size * 1.2, GOLD if have else (255, 255, 255, 84))
            c.text(what, at + size * 1.36, base, size, kit.TEXT if have else kit.DIM, weight="semibold", anchor="middle")
            at += size * (1.36 + 1.14) + c.measure(what, size, "semibold")
        beat = 1.0 if self.view.calm else 0.6 + 0.4 * math.sin(self.t * 3.6)
        kit.pill(c, self.icons, px, py, pw, ph, "Play", icon="play", primary=True, focus=beat, size=27)

    def _foot(self, c, W: float, H: float) -> None:
        g = self.game
        left = card_rect(0, self.view.ui_size)[0]
        y = H - 66
        if g.toast_t > 0:
            a = min(1.0, g.toast_t / 0.4)
            c.text(g.toast, left, y, 25, kit.alpha(BRASS_HI, a), weight="semibold", anchor="middle")
            return
        device = g.input.last_device
        if device in ("mouse", "touch"):
            c.text("Tap a course to see it, and again to play it" if device == "touch" else "Click a course to play it", left, y, 22, kit.DIM, anchor="middle")
            return
        keys = [("D-pad", "Choose"), ("A", "Play"), ("B", "Leave")] if device == "gamepad" else [("Arrows", "Choose"), ("Enter", "Play"), ("Esc", "Leave")]
        for key, label in keys:
            left += kit.keycap(c, left, y - 17, key, label, size=20)
