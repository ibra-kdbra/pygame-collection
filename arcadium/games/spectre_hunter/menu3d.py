"""Spectre Hunter's stage select in the engine window: six pictures of the places, with the chosen one alive behind.

Each stage has a card with a picture of it. The stage under the cursor also shows behind the cards, drawn by the same
view that plays it, with the camera strolling along it; the panel underneath says what is there, has a map of it, and
your best. The pictures are rendered from the game itself (``tools/spectre_hunter_shots.py --places``) and stand in
for a stage that is still being made, and for one that isn't open yet. Everything is in UI pixels (1080 tall).
"""

from __future__ import annotations

import math

import pygame

from ...engine import textures
from ...engine.assets import PACKAGE_ROOT
from ...gfx import draw
from ...shell import kit
from . import levels as L

FOLDER = PACKAGE_ROOT / "places" / "spectre_hunter"
MARGIN, GAP = 48.0, 28.0
TOP, CARD_H = 156.0, 284.0
PANEL_H = 214.0
AMBER, GREEN = (255, 184, 92), (120, 222, 140)
NIGHT = (6, 7, 16)
MAP_SIZE = (1068, 288)


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def clock(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 60}:{s % 60:02d}"


# ---------------------------------------------------------------------------- where things are
def card_rect(i: int, ui_size) -> tuple[float, float, float, float]:
    """Stage ``i``'s card: three across, as wide as the screen has room for."""
    w = min(570.0, (ui_size[0] - 2 * MARGIN - 2 * GAP) / 3)
    x0 = (ui_size[0] - 3 * w - 2 * GAP) / 2
    return x0 + (i % 3) * (w + GAP), TOP + (i // 3) * (CARD_H + GAP), w, CARD_H


def panel_rect(ui_size) -> tuple[float, float, float, float]:
    """What there is to know about the chosen stage, under the cards."""
    x, y, w, h = card_rect(3, ui_size)
    return x, y + h + GAP, 3 * w + 2 * GAP, PANEL_H


def play_rect(ui_size) -> tuple[float, float, float, float]:
    x, y, w, h = panel_rect(ui_size)
    return x + w - 32 - 184, y + h / 2 - 38, 184.0, 76.0


def as_rect(rect) -> pygame.Rect:
    return pygame.Rect(*(round(v) for v in rect))


def press_rect(i: int, ui_size) -> pygame.Rect:
    """A card's place as the pointer sees it."""
    return as_rect(card_rect(i, ui_size))


def cover(texture, x: float, y: float, w: float, h: float, zoom: float = 1.0, aim=(0.5, 0.5)) -> tuple:
    """The part of a picture (u0, v0, u1, v1) that fills a w x h box without stretching."""
    tw, th = texture.size
    k = max(w / tw, h / th) * zoom
    du, dv = w / (tw * k), h / (th * k)
    u, v = (1 - du) * aim[0], (1 - dv) * aim[1]
    return u, v, u + du, v + dv


# ---------------------------------------------------------------------------- pictures
def chart(i: int) -> tuple:
    """Stage ``i``'s map as a drawing (a pygame surface), and what to mark on it: [(what, across, down)], 0..1. It is
    a long way across and not far up, so heights are drawn stretched."""
    from .art import THEMES

    m = L.build_stage(i)
    w, h = MAP_SIZE[0] * 2, MAP_SIZE[1] * 2                       # drawn twice as large, and smoothed down
    cw, ch = w / m.cols, h / m.rows
    sky = THEMES[L.STAGES[i]["theme"]]["sky"]
    out = draw.vgradient((w, h), *sky).copy()
    stone, edge = [tuple(int(a + (b - a) * k) for a, b in zip(sky[1], (214, 222, 255), strict=True)) for k in (0.16, 0.62)]
    loose, wood = (236, 176, 104), (206, 164, 116)

    def box(colour, c, r, x0=0.0, y0=0.0, x1=1.0, y1=1.0) -> None:
        a, b = round((c + x0) * cw), round((r + y0) * ch)
        out.fill(colour, (a, b, round((c + x1) * cw) - a, max(1, round((r + y1) * ch) - b)))

    for r in range(m.rows):
        for c in range(m.cols):
            v = m.grid[r][c]
            open_above = r > 0 and m.kind_at(c, r - 1) != "solid"
            if v == L.T_STONE:
                box(stone, c, r)
                if open_above:
                    box(edge, c, r, y1=0.2)
            elif v == L.T_CRUMBLE:
                box(loose, c, r, y1=0.3)
            elif m.kind_at(c, r) == "hazard":
                x, y = c * cw, (r + 1) * ch
                pygame.draw.polygon(out, (255, 120, 120), [(x, y), (x + cw / 2, y - ch * 0.7), (x + cw, y)])
            elif m.kind_at(c, r) == "ladder":
                box(wood, c, r, x0=0.3, x1=0.7)
            elif v:
                box(wood, c, r, y1=0.22)
    marks = [(e["type"], (e["c"] + 0.5) / m.cols, (e["r"] + 0.45) / m.rows) for e in m.entities
             if e["type"] in ("start", "lantern", "boss", "exit")]
    return pygame.transform.smoothscale(out, MAP_SIZE), marks


class Pictures:
    """The pictures of the places and the maps of the stages, sent to the GPU the first time each is wanted."""

    def __init__(self, ctx):
        self.ctx = ctx
        self._places: dict = {}
        self._maps: dict = {}

    def place(self, theme: str):
        """The picture of a place, or None if its file is missing."""
        if theme not in self._places:
            file = FOLDER / f"{theme}.jpg"
            self._places[theme] = textures.load(self.ctx, file, name=f"place_{theme}") if file.exists() else None
        return self._places[theme]

    def map(self, i: int) -> tuple:
        """A stage's map, and the marks to put on it."""
        if i not in self._maps:
            surf, marks = chart(i)
            self._maps[i] = textures.from_surface(self.ctx, surf, mipmaps=True, name=f"stage_map_{i}"), marks
        return self._maps[i]

    def release(self) -> None:
        for t in (*self._places.values(), *(texture for texture, _marks in self._maps.values())):
            if t is not None:
                t.release()
        self._places.clear()
        self._maps.clear()


class Menu:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.pictures = host.shared("spectre_hunter.pictures", Pictures)
        self.icons = host.gfx.icons
        self.t = 0.0
        self.focus = [kit.Spring(0.0, 260.0) for _ in L.STAGES]
        self.shown = None                    # the stage whose place is behind the cards
        self.veil = 0.0                      # 1: dark, while one place makes way for the next
        self.live = 0.0                      # how far its picture has given way to the place itself
        self.refused = (0, 9.0)              # a locked card that was asked for, and how long ago

    def play_rect(self) -> pygame.Rect:
        return as_rect(play_rect(self.view.ui_size))

    def refuse(self, i: int) -> None:
        """A locked stage was asked for: its card shakes its head."""
        self.refused = (i, 0.0)

    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        self.refused = (self.refused[0], self.refused[1] + dt)
        for i, spring in enumerate(self.focus):
            spring.target = float(i == g.cursor)
            spring.update(dt)
        if self.shown is None:
            self.shown = g.cursor
            self.live = float(g.cursor < g.unlocked and self.view.can_visit(g.cursor))
        if g.cursor != self.shown:
            self.veil += dt / 0.14
            if self.veil >= 1.0:
                self.shown, self.veil, self.live = g.cursor, 1.0, 0.0
        else:
            self.veil = max(0.0, self.veil - dt / 0.35)
        if self.shown < g.unlocked and self.view.can_visit(self.shown):
            self.live = 1.0 if self.veil > 0.98 else min(1.0, self.live + dt / 0.6)

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        g = self.game
        self.update(dt)
        W, H = self.view.ui_size
        if self.live > 0:
            self.view.visit(gfx, self.shown, self.t)
        c = gfx.begin_ui()
        self._behind(c, W, H)
        self._heading(c, W)
        for i, spec in enumerate(L.STAGES):
            self._card(c, i, spec)
        self._panel(c, g.cursor, L.STAGES[g.cursor])
        self._foot(c, W, H)
        c.end()

    def _behind(self, c, W: float, H: float) -> None:
        """The chosen place, or its picture until it is there, dark enough to read the cards on."""
        if self.live < 1.0:
            picture = self.pictures.place(L.STAGES[self.shown]["theme"])
            a = int(255 * (1.0 - self.live))
            if picture is None:
                c.rect(0, 0, W, H, (14, 16, 40, a))
            else:
                shade = 70 if self.shown >= self.game.unlocked else 255
                c.image(picture, 0, 0, W, H, color=(shade, shade, shade, a), src=cover(picture, 0, 0, W, H))
        c.gradient(0, 0, W, 300, (*NIGHT, 225), (*NIGHT, 110))
        c.gradient(0, 300, W, H - 300, (*NIGHT, 110), (*NIGHT, 215))
        if self.veil > 0:
            c.rect(0, 0, W, H, (*NIGHT, int(235 * min(1.0, self.veil))))

    def _heading(self, c, W: float) -> None:
        """What to do, and a lantern for each stage: lit once it is cleared."""
        g = self.game
        x0, right = panel_rect(self.view.ui_size)[0], W - panel_rect(self.view.ui_size)[0]
        c.text("Choose a stage", x0, 92, 50, kit.TEXT, weight="bold")
        c.text("Clear one to light the way to the next.", x0, 128, 23, kit.DIM)
        best = [g.stage_best(i) for i in range(len(L.STAGES))]
        for i, points in enumerate(best):
            x = right - (len(best) - 1 - i) * 42 - 12
            if points:
                flicker = 1.0 if g.reduced_motion else 1.0 + 0.08 * math.sin(self.t * 7 + i * 2.4)
                c.glow(x, 78, 19 * flicker, (*AMBER, 90))
            c.circle(x, 78, 9, AMBER if points else (58, 62, 82), border=2, border_color=(255, 255, 255, 60))
        line = f"{sum(1 for v in best if v)} of {len(best)} cleared"
        if sum(best):
            line += f"  ·  {sum(best):,} points"
        c.text(line, right, 128, 23, kit.DIM, align="right")

    def _card(self, c, i: int, spec: dict) -> None:
        from .game import STAGE_COLORS

        g = self.game
        x, y, w, h = card_rect(i, self.view.ui_size)
        k = max(0.0, min(1.0, self.focus[i].value))
        shut = i >= g.unlocked
        if not g.reduced_motion:
            y += 46 * (1 - ease((self.t - 0.05 * i) / 0.45)) - 6 * k
            who, ago = self.refused
            if who == i and ago < 0.4:
                x += 9 * math.sin(ago * 48) * (1 - ago / 0.4)
        c.shadow(x, y, w, h, radius=kit.RADIUS, blur=34, color=(0, 0, 0, int(110 + 70 * k)), offset=(0, 14))
        picture = self.pictures.place(spec["theme"])
        light = (0.26 if shut else 0.8) + 0.2 * k * (not shut)
        shade = int(255 * light)
        if picture is None:                                    # no picture: the stage's map in its colours
            picture = self.pictures.map(i)[0]
        aim = 0.5 if g.reduced_motion else 0.5 + 0.5 * math.sin(self.t * 0.35 + i * 1.3)
        c.image(picture, x, y, w, h, color=(shade, shade, shade), radius=kit.RADIUS,
                src=cover(picture, x, y, w, h, 1.05 + 0.05 * k, (aim, 0.5)))
        c.gradient(x, y + h * 0.4, w, h * 0.6, (*NIGHT, 0), (*NIGHT, 235), radius=kit.RADIUS)
        c.rect(x, y, w, h, (0, 0, 0, 0), radius=kit.RADIUS, border=1.2, border_color=(255, 255, 255, 46))
        kit.focus_ring(c, x, y, w, h, kit.RADIUS, k)
        dim = 0.5 if shut else 1.0
        c.rect(x + 18, y + 18, 46, 40, kit.alpha(STAGE_COLORS[i], dim), radius=12)
        c.text(f"{i + 1}", x + 41, y + 38, 23, kit.INK, weight="bold", align="center", anchor="middle")
        best = g.stage_best(i)
        if spec["boss"]:
            c.circle(x + w - 40, y + 38, 21, (*NIGHT, 170))
            self.icons.draw(c, "sword", x + w - 40, y + 38, 24, kit.alpha(kit.TEXT, dim))
        elif not shut and not best and i:
            c.rect(x + w - 90, y + 20, 70, 34, AMBER, radius=17)
            c.text("NEW", x + w - 55, y + 37, 17, kit.INK, weight="bold", align="center", anchor="middle", tracking=0.08)
        name_y = y + h - 60
        if shut:
            self.icons.draw(c, "lock", x + w / 2, y + h / 2 - 14, 46, kit.DIM)
        c.text(spec["name"], x + 24, name_y, kit.fit_text(c, spec["name"], w - 48, 32, min_size=20.0),
               kit.alpha(kit.TEXT, 0.7 if shut else 1.0), weight="bold", anchor="middle")
        line = f"Clear stage {i} to unlock" if shut else f"Best {best:,}" if best else "Not cleared yet"
        c.text(line, x + 24, y + h - 27, 20, kit.TEXT if best else kit.DIM, weight="semibold", anchor="middle")
        if best:
            self.icons.draw(c, "check", x + w - 38, y + h - 30, 26, GREEN)

    def _panel(self, c, i: int, spec: dict) -> None:
        """The chosen stage: what it is, your best, its map, and Play."""
        from . import actors as A
        from .game import STAGE_COLORS

        g = self.game
        x, y, w, h = panel_rect(self.view.ui_size)
        shut = i >= g.unlocked
        kit.glass(c, x, y, w, h, fill=(18, 20, 32, 214))
        map_w = min(580.0, w * 0.33)
        map_h = min(h - 44, map_w * MAP_SIZE[1] / MAP_SIZE[0])
        px, py, pw, ph = play_rect(self.view.ui_size)
        mx, my = px - 32 - map_w, y + (h - map_h) / 2
        room = mx - x - 32 - 36
        colour = STAGE_COLORS[i]
        c.text(f"STAGE {i + 1}" + ("  ·  BOSS" if spec["boss"] else ""), x + 32, y + 46, 18, colour, weight="semibold",
               tracking=0.16)
        c.text(spec["name"], x + 32, y + 92, kit.fit_text(c, spec["name"], room, 42, min_size=26.0), kit.TEXT, weight="bold")
        for k, row in enumerate(kit.wrap(c, spec["blurb"], room, 22, lines=2)):
            c.text(row, x + 32, y + 126 + k * 27, 22, kit.DIM)
        self._map(c, i, mx, my, map_w, map_h, shut)
        fx, fy = x + 32, y + h - 30
        for icon, text in self._facts(i, spec, A.BOSS):
            if fx + 34 + c.measure(text, 21, "semibold") > mx - 24:
                break
            self.icons.draw(c, icon, fx + 11, fy, 24, kit.DIM)
            c.text(text, fx + 34, fy, 21, kit.TEXT, weight="semibold", anchor="middle")
            fx += 34 + c.measure(text, 21, "semibold") + 36
        if shut:
            c.rect(px, py, pw, ph, (255, 255, 255, 16), radius=ph / 2, border=1.2, border_color=(255, 255, 255, 30))
            self.icons.draw(c, "lock", px + pw / 2, py + ph / 2, 32, kit.FAINT)
        else:
            beat = 1.0 if g.reduced_motion else 0.6 + 0.4 * math.sin(self.t * 3.6)
            kit.pill(c, self.icons, px, py, pw, ph, "Play", icon="play", primary=True, focus=beat, size=28)

    def _map(self, c, i: int, x: float, y: float, w: float, h: float, shut: bool) -> None:
        """The stage from end to end: where you start, the lanterns, the boss and the gate."""
        texture, marks = self.pictures.map(i)
        shade = 100 if shut else 255
        c.image(texture, x, y, w, h, color=(shade, shade, shade), radius=14)
        c.rect(x, y, w, h, (0, 0, 0, 0), radius=14, border=1.2, border_color=(255, 255, 255, 46))
        if shut:
            return
        for what, u, v in marks:
            mx, my = min(x + w - 14, max(x + 14, x + w * u)), y + h * v
            if what == "start":
                c.circle(mx, my, 6, kit.TEXT, border=2, border_color=NIGHT)
            elif what == "lantern":
                c.glow(mx, my, 15, (*AMBER, 90))
                c.circle(mx, my, 6, AMBER, border=1.5, border_color=NIGHT)
            elif what == "exit":
                c.rect(mx - 6, my - 6, 12, 12, (190, 236, 255), radius=2, rotation=math.pi / 4)
            else:
                c.circle(mx, y + h * 0.42, 17, (*NIGHT, 190), border=1.5, border_color=(255, 130, 170))
                self.icons.draw(c, "sword", mx, y + h * 0.42, 20, (255, 170, 200))

    def _facts(self, i: int, spec: dict, bosses: dict) -> list:
        """(icon, words) to put under a stage's name: who waits there, or your best and your fastest."""
        g = self.game
        if i >= g.unlocked:
            return [("lock", f"Clear stage {i} to unlock")]
        out = []
        best, times = g.stage_best(i), g.data.get("stage_time")
        if best:
            out.append(("trophy", f"{best:,}"))
            seconds = times[i] if isinstance(times, list) and i < len(times) else 0
            if isinstance(seconds, int | float) and seconds > 0:
                out.append(("timer", clock(seconds)))
        if spec["boss"]:
            out.append(("sword", bosses[spec["boss"]]["name"]))
        return out

    def _foot(self, c, W: float, H: float) -> None:
        device = self.game.input.last_device
        y = H - 34
        if device in ("mouse", "touch"):
            verb = "Tap" if device == "touch" else "Click"
            c.text(f"{verb} a stage to play", W / 2, y, 21, kit.DIM, align="center", anchor="middle")
            return
        keys = ([("D-pad", "Choose"), ("A", "Play"), ("B", "Leave")] if device == "gamepad"
                else [("Arrows", "Choose"), ("Enter", "Play"), ("Esc", "Leave")])
        key_row(c, keys, W / 2, y - 16)

    # ------------------------------------------------------------------ a stage still being made
    def loading(self, gfx, dt: float) -> None:
        """Only when a stage is chosen in the first moments: its picture, its name, and three lights taking turns."""
        g = self.game
        self.t += dt
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, NIGHT)
        picture = self.pictures.place(g.theme)
        if picture is not None:
            c.image(picture, 0, 0, W, H, color=(120, 120, 120), src=cover(picture, 0, 0, W, H))
            c.gradient(0, 0, W, H, (*NIGHT, 190), (*NIGHT, 90))
        sub, name = ("ENDLESS", "Into the night") if g.endless else (f"STAGE {g.stage_idx + 1}", g.spec["name"])
        c.text(sub, W / 2, 272, 22, AMBER, weight="semibold", align="center", anchor="middle", tracking=0.2)
        c.text(name, W / 2, 330, 76, kit.TEXT, weight="bold", align="center", anchor="middle")
        for i in range(3):
            k = 0.35 + 0.65 * max(0.0, math.sin(self.t * 5 - i * 0.8))
            c.circle(W / 2 + (i - 1) * 34, 460, 7, kit.alpha(AMBER, k))
        c.end()


def key_row(c, hints, x: float, y: float) -> None:
    """A centred row of key hints."""
    width = 0.0
    for key, label in hints:
        width += max(c.measure(key, 18, "semibold") + 18, 32) + 10 + c.measure(label, 20) + 26
    x -= (width - 26) / 2
    for key, label in hints:
        x += kit.keycap(c, x, y, key, label, size=20)
