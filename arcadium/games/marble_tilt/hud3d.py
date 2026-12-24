"""Marble Garden's HUD in the engine window, in UI pixels (1080 tall): the course and your best on the left, the clock in
the middle, the gems on the right, and below a brass level that leans with the garden.

The HUD only reads the game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

import pygame

from ...shell import kit
from . import physics
from .cast3d import CUP, GEM
from .game import NCOURSES, STAR2_LEFT, fmt_time

MARGIN = 44.0
GOLD, CYAN, RED, GREEN = (255, 210, 104), (98, 228, 248), (255, 112, 92), (150, 244, 180)
GLASS = (12, 18, 22, 172)
BUTTON = 32.0                                           # the round buttons' radius
LEVEL = 48.0                                            # the brass level's
VEIL = 0.55                                             # seconds for the clouds to clear from a new course


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def pop(k: float) -> float:
    """0 to 1, a little too far on the way."""
    k = max(0.0, min(1.0, k)) - 1.0
    return 1.0 + 2.2 * k ** 3 + 1.2 * k ** 2


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.icons = host.gfx.icons
        self.t = 0.0
        self.notes: list = []                           # [text, colour, size, age, life, where]: where on the course, or None by the clock
        self.gems = 0                                   # how many are lit, and how long ago the last one was
        self.gem_t = 9.0
        self.ready_a = 0.0
        self.key_a = 0.0
        self.waited = 0.0                               # seconds a course has kept the player waiting

    # ------------------------------------------------------------------ where things are, for the pointer
    def _edges(self) -> tuple:
        cx = self.view.ui_size[0] / 2
        half = min(cx, 960.0) - MARGIN                  # a wide screen keeps it all near the middle
        return cx - half, cx + half

    def _button(self, key: str) -> tuple:
        right, h = self._edges()[1], self.view.ui_size[1]
        return right - BUTTON - (0.0 if key == "restart" else 2 * BUTTON + 20), h - 78.0

    def button_rect(self, key: str) -> pygame.Rect:
        x, y = self._button(key)
        return pygame.Rect(round(x - BUTTON), round(y - BUTTON), round(2 * BUTTON), round(2 * BUTTON))

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        if kind == "gem":
            self.gem_t = 0.0
            self._note(f"+{physics.GEM_BONUS:g}s", CYAN, 36, 1.0, (*physics.centre(kw["cell"]), 0.75))
        elif kind == "flag":
            self._note("Checkpoint", GREEN, 28, 1.3, (*physics.centre(kw["cell"]), 0.95))
        elif kind == "fall":
            self._note(f"-{physics.FALL_PENALTY:g}s", RED, 40, 1.3, None)

    def _note(self, text: str, colour, size: float, life: float, where) -> None:
        self.notes = [*self.notes[-5:], [text, colour, size, 0.0, life, where]]

    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        self.gem_t += dt
        for n in self.notes:
            n[3] += dt
        self.notes = [n for n in self.notes if n[3] < n[4]]
        self.ready_a = kit.damp(self.ready_a, 1.0 if g.phase == "ready" else 0.0, 9, dt)
        self.key_a = kit.damp(self.key_a, 1.0 if g.input.last_device == "keyboard" else 0.0, 9, dt)

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        v = self.view
        W, H = v.ui_size
        c = gfx.begin_ui()
        self._veil(c, W, H)
        if v.show_hud:
            left, right = self._edges()
            self._course(c, left)
            self._clock(c, W / 2)
            self._gems(c, right)
            self._level(c, left + LEVEL, H - 72)
            self._buttons(c)
            self._notes(c, W)
            self._drag(c)
            self._prompts(c, W, H)
            self._banner(c, W, H)
        c.end()

    def _veil(self, c, W: float, H: float) -> None:
        """The haze a new course comes up through, and the last one goes away in."""
        g = self.game
        a = 1.0 - ease(self.view.risen / VEIL)
        if g.phase == "next":
            a = max(a, ease((g.phase_t - 1.05) / 0.4))
        if a > 0.004:
            c.rect(0, 0, W, H, (*self.view.haze(g.idx), int(255 * a)))

    @staticmethod
    def plate(c, x: float, y: float, w: float, h: float, a: float = 1.0) -> None:
        radius = min(36.0, h / 2.6)
        c.shadow(x, y, w, h, radius=radius, blur=26, color=(0, 0, 0, int(90 * a)))
        c.rect(x, y, w, h, kit.alpha(GLASS, a), radius=radius, border=1.5, border_color=(255, 255, 255, int(34 * a)))

    def _course(self, c, x: float) -> None:
        """Which course, and what there is to beat."""
        g = self.game
        label = f"COURSE {g.idx + 1} OF {NCOURSES}" if g.ta else f"COURSE {g.idx + 1}"
        name = g.course.name
        if g.ta:
            low = f"Total {fmt_time((g.ta_ms + g.run_time * 1000) / 1000.0)}"
        else:
            best = g._best_time(g.idx)
            low = f"Best {fmt_time(best)}s" if best is not None else "Not cleared yet"
        room = c.measure(low, 20, "semibold") + (0 if g.ta else 92)
        w = max(c.measure(name, 34, "bold"), c.measure(label, 15, "semibold", 0.12), room, 190) + 56
        self.plate(c, x, 30, w, 126)
        c.text(label, x + 28, 60, 15, kit.DIM, weight="semibold", tracking=0.12)
        c.text(name, x + 28, 101, 34, kit.TEXT, weight="bold")
        at = x + 28
        if not g.ta:
            self.stars(c, at + 11, 130, g._stars(g.idx), 22, 27)
            at += 92
        c.text(low, at, 131, 20, kit.DIM, weight="semibold", anchor="middle")

    def stars(self, c, x: float, y: float, n: int, size: float, step: float, dim: float = 1.0) -> None:
        for i in range(3):
            self.icons.draw(c, "star", x + i * step, y, size, kit.alpha(GOLD, dim) if i < n else (255, 255, 255, int(56 * dim)))

    def _clock(self, c, cx: float) -> None:
        """The seconds left, over how much of the time that is and where the second star is lost."""
        g = self.game
        left = max(0.0, g.time_left)
        frac = min(1.0, left / g.limit)
        low = left < 10 and g.phase in ("run", "ready", "fall")
        beat = 0.0 if self.view.calm else min(1.0, g.low_pulse / 0.3)
        colour = kit.mix(kit.TEXT, RED, 0.65 + 0.35 * beat) if low else kit.TEXT
        colour = kit.mix(colour, CYAN, g.gem_pulse)
        pw = 320.0
        self.plate(c, cx - pw / 2, 26, pw, 104)
        whole, part = f"{left:.1f}".split(".")
        big = 58 * (1.0 + (0.1 * beat if low else 0.0) + (0.0 if self.view.calm else 0.08 * g.gem_pulse))
        a, d = c.measure(whole, big, "bold"), c.measure("." + part, 36, "bold")
        c.text(whole, cx - (a + d) / 2, 90, big, colour, weight="bold")
        c.text("." + part, cx - (a + d) / 2 + a, 90, 36, kit.alpha(colour, 0.66), weight="bold")
        bw = pw - 64
        c.rect(cx - bw / 2, 106, bw, 8, (255, 255, 255, 40), radius=4)
        if frac > 0:
            c.rect(cx - bw / 2, 106, max(8.0, bw * frac), 8, GOLD if frac >= STAR2_LEFT else RED, radius=4, intensity=1.1)
        self.icons.draw(c, "star", cx - bw / 2 + bw * STAR2_LEFT, 110, 20, kit.TEXT if frac >= STAR2_LEFT else (150, 150, 158))

    def _gems(self, c, right: float) -> None:
        g = self.game
        n, got = g.total_gems, g.marble.collected
        if not n:
            return
        step = 34.0
        w = max(170.0, n * step + 44)
        self.plate(c, right - w, 30, w, 92)
        c.text(f"{got} OF {n} GEM{'S' if n != 1 else ''}", right - w / 2, 58, 15, kit.DIM, weight="semibold", align="center", tracking=0.12)
        for i in range(n):
            x, y = right - w / 2 + (i - (n - 1) / 2) * step, 92
            k = 1.0
            if i == got - 1 and self.gem_t < 0.4 and not self.view.calm:
                k = 1.0 + 0.7 * math.sin(math.pi * self.gem_t / 0.4)
            self.gem(c, x, y, 20 * k, i < got)

    @staticmethod
    def gem(c, x: float, y: float, s: float, lit: bool, a: float = 1.0) -> None:
        c.rect(x - s / 2, y - s / 2, s, s, kit.alpha(CYAN if lit else (255, 255, 255, 46), a), radius=s * 0.2, rotation=math.pi / 4, intensity=1.15 if lit else 1.0)
        if lit:
            c.rect(x - s * 0.2, y - s * 0.35, s * 0.3, s * 0.3, kit.alpha((232, 254, 255), a), radius=s * 0.07, rotation=math.pi / 4)

    def _level(self, c, x: float, y: float) -> None:
        """A round level: its red bead rolls the way the garden leans."""
        r = LEVEL
        tx, tz = self.view.tilt
        c.shadow(x - r, y - r, 2 * r, 2 * r, radius=r, blur=24, color=(0, 0, 0, 110))
        c.circle(x, y, r, GLASS)
        c.ring(x, y, r, 5, (222, 176, 96))
        c.ring(x, y, r * 0.36, 1.6, (255, 255, 255, 84))
        for k in range(4):
            ca, sa = math.cos(k * math.pi / 2), math.sin(k * math.pi / 2)
            c.line(x + ca * r * 0.62, y + sa * r * 0.62, x + ca * r * 0.82, y + sa * r * 0.82, 2, (255, 255, 255, 84))
        dx, dy = tx * r * 0.62, tz * r * 0.62
        c.circle(x + dx, y + dy, 10, (226, 36, 66))
        c.circle(x + dx - 3.4, y + dy - 3.4, 3, (255, 214, 214))

    def _buttons(self, c) -> None:
        g = self.game
        inp = g.input
        for b in g._active_buttons():
            x, y = self._button(b.key)
            over = inp.last_device == "mouse" and self.button_rect(b.key).collidepoint(inp.mouse_pos)
            r = BUTTON * (1.0 - 0.1 * b.press)
            c.circle(x, y, r, GLASS)
            kit.round_button(c, self.icons, x, y, r, b.icon, hover=float(over))
            if self.key_a > 0.02:
                c.text(b.label, x, y + BUTTON + 24, 17, kit.alpha(kit.TEXT, 0.9 * self.key_a), weight="bold", align="center", anchor="middle", shadow=(0, 1, 8, (0, 0, 0, int(200 * self.key_a))))

    def _notes(self, c, W: float) -> None:
        for text, colour, size, age, life, where in self.notes:
            a = max(0.0, min(1.0, (life - age) * 3.0 / life, age / 0.07))
            up = 0.0 if self.view.calm else 44 * (1.0 - (1.0 - age / life) ** 2)
            size *= 1.0 + (0.0 if self.view.calm else 0.3 * max(0.0, 1.0 - age / 0.16))
            if where is None:                           # beside the clock, for what the clock lost
                x, y = W / 2 + 236, 78 + up * 0.5
            else:
                at = self.view.screen(*where)
                if at is None:
                    continue
                x, y = at[0], at[1] - up
            w, h = c.measure(text, size, "bold") + size, size * 1.35
            c.rect(x - w / 2, y - h / 2, w, h, (12, 18, 22, int(150 * a)), radius=h / 2)
            c.text(text, x, y, size, kit.alpha(colour, a), weight="bold", align="center", anchor="middle")

    def _drag(self, c) -> None:
        """Where a finger or the mouse went down, and how far it leans the garden."""
        g = self.game
        if g.drag is None or g.over:
            return
        (x, y), r = g.drag
        c.circle(x, y, r, (12, 18, 22, 60))
        c.ring(x, y, r, 3, (255, 255, 255, 110))
        c.ring(x, y, r * 0.1, 2, (255, 255, 255, 110))
        kx, ky = x + g.want[0] * r, y + g.want[1] * r
        c.line(x, y, kx, ky, 5, (255, 255, 255, 70))
        c.circle(kx, ky, 27, (255, 255, 255, 190))

    # ------------------------------------------------------------------ words
    def _pill(self, c, text: str, cx: float, y: float, a: float, size: float = 25.0, strong: bool = False) -> None:
        if a <= 0.01:
            return
        w = c.measure(text, size, "semibold") + 60
        h = size + 30
        self.plate(c, cx - w / 2, y - h / 2, w, h, a)
        c.text(text, cx, y, size, kit.alpha(kit.TEXT if strong else (214, 220, 226), a), weight="semibold", align="center", anchor="middle")

    def _prompts(self, c, W: float, H: float) -> None:
        g = self.game
        how = {"touch": "Drag to tilt the garden", "gamepad": "Tilt with the left stick"}.get(g.input.last_device, "Tilt with the arrows or WASD, or drag the mouse")
        beat = 1.0 if self.view.calm else 0.86 + 0.14 * math.sin(self.t * 4)
        self._pill(c, how, W / 2, H - 58, self.ready_a * beat, strong=True)
        tip = g._tip()
        if tip:
            self._pill(c, tip, W / 2, H - 126, self.ready_a)
        if g.toast_t > 0:
            self._pill(c, g.toast, W / 2, H - 194, min(1.0, g.toast_t / 0.4), strong=True)

    def _banner(self, c, W: float, H: float) -> None:
        g = self.game
        if g.over:
            return
        title, sub, colour, age = "", "", kit.TEXT, g.phase_t
        if g.phase == "win":
            title, colour, age = "Nice roll", CUP, g.win_t
        elif g.phase == "lose":
            title, colour = "Time's up", RED
        elif g.phase == "next" and g.banner:
            name, used = g.banner
            title, sub, colour = f"{name} clear", f"{fmt_time(used)}s   ·   Total {fmt_time(g.ta_ms / 1000.0)}", CUP
        if not title:
            return
        a = min(1.0, age / 0.16)
        k = 1.0 if self.view.calm else pop(age / 0.35)
        size = 64 * k
        w = max(c.measure(title, 64, "bold"), c.measure(sub, 27, "semibold") if sub else 0.0) + 120
        h = 156.0 if sub else 122.0
        y = H * 0.44
        self.plate(c, W / 2 - w / 2, y - 61, w, h, a)
        c.text(title, W / 2, y, size, kit.alpha(kit.mix(colour, (255, 255, 255), 0.25), a), weight="bold", align="center", anchor="middle")
        if sub:
            c.text(sub, W / 2, y + 60, 27, kit.alpha(kit.DIM, a), weight="semibold", align="center", anchor="middle")

    # ------------------------------------------------------------------ a course still being made
    def loading(self, gfx, dt: float) -> None:
        """Only when a course is opened in the first moments: its picture, its name, and three lights taking turns."""
        g = self.game
        self.t += dt
        self.waited += dt
        a = ease((self.waited - 0.12) / 0.25)           # a wait of a few frames is no reason for words
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, self.view.haze(g.idx))
        self.view.menu.picture(c, g.idx, W, H, 1.0 - 0.4 * a)
        cx = W * 0.27
        c.text(f"COURSE {g.idx + 1}", cx, H * 0.42, 22, kit.alpha(CUP, a), weight="semibold", align="center", anchor="middle", tracking=0.2)
        c.text(g.course.name, cx, H * 0.42 + 58, kit.fit_text(c, g.course.name, W * 0.46, 72), kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        for i in range(3):
            k = 0.35 + 0.65 * max(0.0, math.sin(self.t * 5 - i * 0.8))
            c.circle(cx + (i - 1) * 34, H * 0.42 + 140, 7, kit.alpha(GEM, k * a))
        c.end()
