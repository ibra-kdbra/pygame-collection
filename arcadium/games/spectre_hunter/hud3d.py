"""Spectre Hunter's HUD and stage select in the engine window, in the launcher's style and in UI pixels (1080 tall).

In play: hearts and the lantern top left, the score over the line of checkpoint lanterns top centre, motes and time
(or distance and best) top right, a boss's health along the bottom. The game's sparks and floating words are placed
by the view's ``project``, so they land where the classic window has them. The stage select is six cards with a map
of each stage. Everything here only reads the game's state; where the cards and the on-screen buttons are is worked
out by ``card_rect`` and ``buttons``, which the game uses for the pointer too.
"""

from __future__ import annotations

import math

import pygame

from ...engine import textures
from ...shell import kit
from . import levels as L

MARGIN = 48.0
AMBER, GOLD, RED, GREEN = (255, 184, 92), (255, 230, 150), (255, 92, 112), (120, 222, 140)
CARD_GAP = 36.0
CARD_TOP, CARD_H = 222.0, 350.0
MAP_H = 144.0
# on-screen buttons: name -> (centre x from the left edge, or from the right one if negative, y, radius, icon)
BUTTONS = {
    "left": (138, 942, 81, "left"),
    "right": (333, 942, 81, "right"),
    "up": (510, 879, 51, "up"),
    "down": (510, 1002, 51, "down"),
    "jump": (-360, 960, 81, "up"),
    "fire": (-147, 870, 99, "bolt"),
}
LABELS = {"jump": "Jump", "fire": "Fire"}


def buttons(ui_size) -> dict:
    """Where the on-screen buttons are: name -> (x, y, radius, icon)."""
    return {name: (x if x > 0 else ui_size[0] + x, y, r, icon) for name, (x, y, r, icon) in BUTTONS.items()}


def card_rect(i: int, ui_size) -> tuple[float, float, float, float]:
    """Stage ``i``'s card on the stage select: three across, as wide as the screen has room for."""
    w = min(558.0, (ui_size[0] - 2 * MARGIN - 2 * CARD_GAP) / 3)
    x0 = (ui_size[0] - 3 * w - 2 * CARD_GAP) / 2
    return x0 + (i % 3) * (w + CARD_GAP), CARD_TOP + (i // 3) * (CARD_H + CARD_GAP), w, CARD_H


def clock(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 60}:{s % 60:02d}"


def control_hints(device: str) -> tuple[list, str]:
    """The keys to show for the device in use, and the line that invites the start."""
    if device == "gamepad":
        return [("Stick", "Run"), ("A", "Fire"), ("X", "Jump")], "Press any button to start"
    if device in ("touch", "mouse"):
        return [], "Tap anywhere to start"
    return [("Arrows", "Run"), ("Up", "Jump"), ("Space", "Fire")], "Press any key to start"


def arrow(c, x: float, y: float, size: float, way: str, colour, width: float = 5.0) -> None:
    """An arrowhead pointing left, right, up or down."""
    d = size * 0.28
    if way in ("left", "right"):
        kit.chevron(c, x, y, size, 1 if way == "right" else -1, colour, width)
    else:
        s = d if way == "up" else -d
        c.line(x - size * 0.5, y + s, x, y - s, width, colour)
        c.line(x, y - s, x + size * 0.5, y + s, width, colour)


class Maps:
    """A picture of each stage's map for its card, made once per window."""

    def __init__(self, ctx):
        self.ctx = ctx
        self._maps: dict = {}

    def get(self, i: int, paint):
        if i not in self._maps:
            self._maps[i] = textures.from_surface(self.ctx, paint(i, (1068, 288)), mipmaps=True, name=f"stage_map_{i}")
        return self._maps[i]

    def release(self) -> None:
        for t in self._maps.values():
            t.release()
        self._maps.clear()


class Hud:
    def __init__(self, view, host):
        self.view = view
        self.game = view.game
        self.maps = host.shared("spectre_hunter.maps", Maps)
        self.icons = host.gfx.icons
        self.t = 0.0

    def release(self) -> None:
        """Nothing of its own: the maps and icons belong to the window."""

    # ------------------------------------------------------------------ playing
    def draw(self, gfx, dt: float) -> None:
        g = self.game
        self.t += dt
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        self._wall(c, H)
        self._effects(c)
        if g.fade > 0.01:
            c.rect(0, 0, W, H, (4, 5, 12, int(255 * min(1.0, g.fade))))
        self._lives(c)
        self._score(c, W)
        self._right(c, W)
        if g.boss is not None and g.boss.engaged and not g.boss.dead:
            self._boss(c, W, H, g.boss)
        if g.show_buttons:
            self._buttons(c)
        if not g.started and not g.over:
            self._start(c, W, H)
        elif g.banner_t < 2.6 and g.spec:
            self._banner(c, W)
        if g.flash.alpha >= 2:
            c.rect(0, 0, W, H, (*g.flash.color, int(g.flash.alpha * 0.8)))
        c.end()

    def _wall(self, c, H: float) -> None:
        """Endless only goes forward: on a screen wider than the classic one, the night closes in up to the edge you
        can't go back past."""
        g = self.game
        if not g.endless:
            return
        x = self.view.project(g.cam.x, 0)[0]
        if x > 2:
            c.gradient(0, 0, x, H, (4, 5, 12, 255), (4, 5, 12, 0), angle=0.0)

    def _effects(self, c) -> None:
        """The game's sparks, bursts and floating words, where they happen."""
        from ...gfx.particles import COLOR, END, GLOW, KIND, LIFE, MAX, SIZE, VX, VY, X, Y

        g, v = self.game, self.view
        W = v.ui_size[0]
        scale = v.project(40, 0)[0] - v.project(0, 0)[0]            # UI pixels to a tile
        scale /= 40
        for p in g.particles.items:
            k = p[LIFE] / p[MAX]
            size = (p[END] + (p[SIZE] - p[END]) * k) * scale
            x, y = v.project(p[X], p[Y])
            if size < 0.8 or not -40 < x < W + 40:
                continue
            col = p[COLOR]
            if p[GLOW]:
                c.glow(x, y, size * 3.2, (*col[:3], int(110 * k)))
            if p[KIND] == "spark":
                ln = math.hypot(p[VX], p[VY]) or 1.0
                tail = (min(1.0, ln / 300) * 14 * k + 2) * scale
                c.line(x, y, x - p[VX] / ln * tail, y - p[VY] / ln * tail, max(1.5, size), (*col[:3], int(255 * k)))
            else:
                c.circle(x, y, size, (*col[:3], int(230 * min(1.0, k * 1.6))))
        for x, y, txt, col, size, life, max_life, _ in g.floaters.items:
            a = int(255 * min(1.0, life / max_life * 2.5))
            x, y = v.project(x, y)
            half = c.measure(txt, size * 1.6, "bold") / 2 + 16
            c.text(txt, min(max(x, half), W - half), max(y, 40), size * 1.6, (*col[:3], a), weight="bold", align="center",
                   anchor="middle", shadow=(0, 3, 10, (0, 0, 0, int(a * 0.6))))

    def _lives(self, c) -> None:
        """Top left: five hearts, and the lantern's oil (or how long you stay radiant)."""
        from .game import MAX_HP, RADIANT_TIME

        g, p = self.game, self.game.player
        x, y = MARGIN, 40.0
        kit.glass(c, x, y, 330, 122)
        for i in range(MAX_HP):
            lost = p.inv > 1.2 and i == p.hp                         # the one just lost flashes
            self.icons.draw(c, "heart" if i < p.hp else "heart_outline", x + 42 + i * 52, y + 42, 34,
                            RED if i < p.hp else kit.TEXT if lost else kit.FAINT)
        radiant = g.radiant > 0
        k = g.radiant / RADIANT_TIME if radiant else min(1.0, g.oil / 100)
        colour = GOLD if radiant else AMBER
        c.text("RADIANT" if radiant else "LANTERN", x + 28, y + 90, 15, GOLD if radiant else kit.DIM, weight="semibold",
               tracking=0.12)
        bx, bw = x + 122, 180.0
        c.rect(bx, y + 80, bw, 10, (255, 255, 255, 36), radius=5)
        if k > 0.01:
            c.glow(bx + bw * k, y + 85, 34, (*colour, 120))
            c.rect(bx, y + 80, max(10.0, bw * k), 10, colour, radius=5)

    def _score(self, c, W: float) -> None:
        """Top centre: the score, over how far there is to go with the checkpoint lanterns on the way."""
        g = self.game
        c.text(g.info.score_label.upper(), W / 2, 62, 17, kit.DIM, weight="semibold", align="center", tracking=0.14)
        c.text(g.info.fmt(g.score, g.mode), W / 2, 122, 62, kit.TEXT, weight="bold", align="center",
               shadow=(0, 6, 18, (0, 0, 0, 150)))
        if g.endless or not g.exit_pos or (g.arena_sealed and not g.boss_done):
            return
        start, end = g.start_x, max(g.exit_pos[0], g.start_x + 1)
        along = lambda px: min(1.0, max(0.0, (px - start) / (end - start)))            # noqa: E731
        x0, tw, u = W / 2 - 190, 380.0, along(g.player.cx)
        c.rect(x0, 148, tw, 6, (255, 255, 255, 46), radius=3)
        c.rect(x0, 148, max(6.0, tw * u), 6, kit.TEXT, radius=3)
        for ln in g.lanterns:
            x = x0 + tw * along(ln["x"])
            if ln["lit"]:
                c.glow(x, 151, 20, (*AMBER, 130))
            c.circle(x, 151, 6, AMBER if ln["lit"] else (120, 128, 156))
        c.circle(x0 + tw * u, 151, 8, kit.TEXT, border=3, border_color=(20, 22, 34))

    def _right(self, c, W: float) -> None:
        """Top right: motes and the clock in Story; in Endless how far you have run, and the furthest."""
        g = self.game
        if g.endless:
            best = g.best
            pairs = [("DISTANCE", f"{int(g.distance)} m"), ("BEST", g.info.fmt(best, g.mode) if best else "-")]
        else:
            pairs = [("MOTES", f"{g.motes_got}"), ("TIME", clock(g.stage_time))]
        kit.glass(c, W - MARGIN - 330, 40, 330, 92)
        for (label, value), x in zip(pairs, (W - MARGIN - 302, W - MARGIN - 136), strict=True):
            c.text(label, x, 74, 15, kit.DIM, weight="semibold", tracking=0.12)
            c.text(value, x, 114, kit.fit_text(c, value, 142, 34), kit.TEXT, weight="bold")

    def _boss(self, c, W: float, H: float, b) -> None:
        """Bottom centre: whose arena this is and how much of it is left, marked where the fight changes."""
        bw = min(760.0, W - 1100) if self.game.show_buttons else 760.0       # between the on-screen buttons
        bw = max(420.0, bw)
        x0, y0 = W / 2 - bw / 2, H - 114.0
        col = b.spec["col"]
        kit.glass(c, x0 - 28, y0 - 24, bw + 56, 100)
        c.text(b.spec["name"].upper(), W / 2, y0 + 12, 22, kit.TEXT, weight="bold", align="center", tracking=0.12)
        k = max(0.0, min(1.0, b.hp / b.max_hp))
        c.rect(x0, y0 + 34, bw, 14, (255, 255, 255, 34), radius=7)
        if k > 0:
            c.rect(x0, y0 + 34, max(14.0, bw * k), 14, kit.TEXT if b.flash > 0 else col, radius=7)
        for j in (0.33, 0.66):
            c.rect(x0 + bw * j - 2, y0 + 32, 4, 18, (20, 20, 30), radius=2)

    def _buttons(self, c) -> None:
        g = self.game
        climb = g._near_ladder()
        for name, (x, y, r, icon) in buttons(self.view.ui_size).items():
            held = name in g.btn_held
            a = 0.45 if name in ("up", "down") and not climb else 1.0
            c.circle(x, y, r, (28, 31, 44, int((190 if held else 120) * a)), border=1.6,
                     border_color=(255, 255, 255, int((150 if held else 60) * a)))
            colour = kit.alpha(kit.TEXT, a)
            lift = r * 0.14 if name in LABELS else 0.0
            if icon == "bolt":
                self.icons.draw(c, "bolt", x, y - lift, r * 0.85, colour)
            else:
                arrow(c, x, y - lift, r * 0.62, icon, colour)
            if name in LABELS:
                c.text(LABELS[name], x, y + r * 0.56, 19, kit.alpha(kit.DIM, a), weight="semibold", align="center",
                       anchor="middle")

    def _start(self, c, W: float, H: float) -> None:
        """Before the first move: the stage's name, and how to begin."""
        g = self.game
        hints, line = control_hints(g.input.last_device)
        name = "Endless" if g.endless else g.spec["name"]
        sub = "RUN UNTIL THE NIGHT TAKES YOU" if g.endless else f"STAGE {g.stage_idx + 1}"
        self._title(c, W, 330, sub, name, 1.0)
        y = H - 190
        a = 0.72 + 0.28 * math.sin(self.t * 3.4)
        tw = c.measure(line, 30, "semibold")
        c.rect(W / 2 - tw / 2 - 36, y - 34, tw + 72, 68, (14, 16, 26, 200), radius=34)
        c.text(line, W / 2, y, 30, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        if hints:
            self._keys(c, hints, W / 2, y + 66, plate=True)

    def _banner(self, c, W: float) -> None:
        """The stage's name again as the run begins, then out of the way."""
        g, t = self.game, self.game.banner_t
        self._title(c, W, 330, f"STAGE {g.stage_idx + 1}", g.spec["name"], max(0.0, min(1.0, (1.6 - t) / 0.6)))

    @staticmethod
    def _title(c, W: float, y: float, sub: str, name: str, k: float) -> None:
        if k <= 0.01:
            return
        a = int(255 * k)
        shade = (0, 4, 20, (0, 0, 0, int(a * 0.7)))
        c.text(sub, W / 2, y - 58, 22, (*AMBER, a), weight="semibold", align="center", anchor="middle", tracking=0.2,
               shadow=shade)
        c.text(name, W / 2, y, 76, (*kit.TEXT, a), weight="bold", align="center", anchor="middle", shadow=shade)

    @staticmethod
    def _keys(c, hints, x: float, y: float, plate: bool = False) -> None:
        """A centred row of key hints, on a dark plate where there is a scene behind it."""
        width = 0.0
        for key, label in hints:
            width += max(c.measure(key, 18, "semibold") + 18, 32) + 10 + c.measure(label, 20) + 26
        x -= (width - 26) / 2
        if plate:
            c.rect(x - 24, y - 12, width + 22, 58, (14, 16, 26, 200), radius=20)
        for key, label in hints:
            x += kit.keycap(c, x, y, key, label, size=20)

    # ------------------------------------------------------------------ before the stage is there
    def loading(self, gfx, dt: float) -> None:
        """A stage still being made (only when one is chosen in the first moments): its name on the dark."""
        self.t += dt
        g = self.game
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, (4, 5, 12))
        self._title(c, W, 330, "ENDLESS" if g.endless else f"STAGE {g.stage_idx + 1}",
                    "Into the night" if g.endless else g.spec["name"], 1.0)
        for i in range(3):
            k = 0.35 + 0.65 * max(0.0, math.sin(self.t * 5 - i * 0.8))
            c.circle(W / 2 + (i - 1) * 34, 460, 7, kit.alpha(AMBER, k))
        c.end()

    # ------------------------------------------------------------------ the stage select
    def select(self, gfx, dt: float) -> None:
        g = self.game
        self.t += dt
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        c.gradient(0, 0, W, H, (10, 12, 34), (46, 34, 76))
        for k in range(3):                                          # slow lantern glows give the night some life
            x = (k * 720 + self.t * 18 * (1 + k % 2)) % (W + 300) - 150
            c.glow(x, 165 + 60 * math.sin(self.t * 0.6 + k), 340, (255, 190, 100, 34))
        c.text("Choose a stage", W / 2, 100, 52, kit.TEXT, weight="bold", align="center", anchor="middle")
        c.text("Clear a stage to light the way to the next one.", W / 2, 158, 25, kit.DIM, align="center", anchor="middle")
        pointer = g.input.last_device in ("mouse", "touch")
        for i, spec in enumerate(L.STAGES):
            self._card(c, i, spec, i == g.cursor)
        if pointer:
            c.text("Click a stage to play", W / 2, H - 46, 22, kit.DIM, align="center", anchor="middle")
        else:
            pad = g.input.last_device == "gamepad"
            keys = [("D-pad", "Choose"), ("A", "Play"), ("B", "Leave")] if pad else [("Arrows", "Choose"), ("Enter", "Play"),
                                                                                   ("Esc", "Leave")]
            self._keys(c, keys, W / 2, H - 64)
        c.end()

    def _card(self, c, i: int, spec: dict, chosen: bool) -> None:
        from .game import STAGE_COLORS

        g = self.game
        x, y, w, h = card_rect(i, self.view.ui_size)
        shut = i >= g.unlocked
        y -= 6 if chosen else 0
        kit.glass(c, x, y, w, h, fill=(36, 38, 54, 236) if chosen else (24, 26, 38, 224), shadow=1.0 if chosen else 0.6)
        if chosen:
            kit.focus_ring(c, x, y, w, h, kit.RADIUS, 1.0)
        pad = 22.0
        dim = 0.42 if shut else 1.0
        colour = STAGE_COLORS[i]
        c.rect(x + pad, y + 20, 46, 40, kit.alpha(colour, dim), radius=11)
        c.text(f"{i + 1}", x + pad + 23, y + 40, 23, kit.INK, weight="bold", align="center", anchor="middle")
        room = w - pad * 2 - 62 - (40 if spec["boss"] else 0)
        c.text(spec["name"], x + pad + 62, y + 40, kit.fit_text(c, spec["name"], room, 27, min_size=18.0),
               kit.alpha(kit.TEXT, dim), weight="bold", anchor="middle")
        if spec["boss"]:
            self.icons.draw(c, "sword", x + w - pad - 13, y + 40, 26, kit.alpha(kit.DIM, dim))
        shade = int(255 * (0.3 if shut else 1.0))
        c.image(self.maps.get(i, g._minimap), x + pad, y + 76, w - pad * 2, MAP_H, color=(shade, shade, shade), radius=12)
        if shut:
            self.icons.draw(c, "lock", x + w / 2, y + 76 + MAP_H / 2, 48, kit.DIM)
            c.text(f"Clear stage {i} to unlock", x + w / 2, y + 268, 21, kit.DIM, weight="semibold", align="center",
                   anchor="middle")
            return
        for k, row in enumerate(kit.wrap(c, spec["blurb"], w - pad * 2, 21, lines=2)):
            c.text(row, x + pad, y + 252 + k * 27, 21, kit.DIM)
        best = g.stage_best(i)
        if best:
            c.text(f"Best {best:,}", x + pad, y + h - 28, 20, kit.TEXT, weight="semibold", anchor="middle")
            self.icons.draw(c, "check", x + w - pad - 12, y + h - 28, 26, GREEN)
        else:
            c.text("Not cleared yet", x + pad, y + h - 28, 20, kit.FAINT, weight="semibold", anchor="middle")
        if chosen:
            c.text("Play", x + w - pad - (40 if best else 0), y + h - 28, 20,
                   kit.alpha(kit.TEXT, 0.7 + 0.3 * math.sin(self.t * 5)), weight="bold", align="right", anchor="middle")


def press_rect(i: int, ui_size) -> pygame.Rect:
    """A card's place as the pointer sees it."""
    x, y, w, h = card_rect(i, ui_size)
    return pygame.Rect(round(x), round(y), round(w), round(h))
