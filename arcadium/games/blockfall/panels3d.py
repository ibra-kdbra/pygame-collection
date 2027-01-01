"""What Blockfall says before the first piece and after the last one, in UI pixels (1080 tall).

Before a run it is written on the empty field: what it is about, in three small drawings for somebody new and as records to beat for
everybody else, and what does what. After it there is a panel of smoked glass, held in lead like everything here: how it went, one
thing for the next time, the window as it was left, and every row that let its light go, in the order they went and in the light of
their hour.

``h`` is always the ``Hud``; nothing here remembers anything.
"""

from __future__ import annotations

import math

from ...shell import kit
from . import art3d, story
from . import logic as L
from .game import SKIP_AFTER

GOLD = (255, 212, 118)
VIOLET = (206, 160, 255)
LEAD = (112, 114, 128)                          # as one sees it against the light
PANEL, TALL = (1240.0, 690.0), (724.0, 936.0)   # how a run went: beside each other, or below each other in a narrow window
FROM = 1.25                                     # seconds that the hall has for itself when a run is over
NEW = 3                                         # so many runs long somebody is new to a mode
LIFE = 3.2                                      # seconds that a drawing takes
HALF = 30.0                                     # Ultra has no hours: its rows are told by the half minute


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def light_of(key: str) -> tuple:
    """The colour that an hour is known by: the light it sends through the window."""
    return art3d.LOOKS[key].sun[1]


def stone(c, x: float, y: float, s: float, kind: str, a: float, white: float = 0.0) -> None:
    """A stone as a small pane: x and y are its upper left corner, and ``s`` is what it takes with its setting."""
    tone, n = kit.mix(art3d.STONES[kind].light, (255, 250, 236), white), s - max(1.0, s * 0.10)
    c.rect(x, y, n, n, kit.alpha(kit.mix(tone, (8, 8, 20), 0.20 * (1 - white)), a), radius=s * 0.14)
    if s >= 9.0:                                # (and the light that lies in its upper half)
        c.rect(x + n * 0.18, y + n * 0.14, n * 0.64, n * 0.30, kit.alpha((*kit.mix(tone, (255, 255, 255), 0.55), 150), a), radius=s * 0.10)


def pill(h, c, words: str, x: float, y: float, a: float, size: float) -> None:
    """What to press."""
    beat = 1.0 if h.view.calm else 1.0 + 0.02 * math.sin(h.t * 4.2)
    w, tall = (c.measure(words, size, "bold") + size * 2.1) * beat, size * 2.0 * beat
    c.shadow(x - w / 2, y - tall / 2, w, tall, radius=6, blur=24, color=(0, 0, 0, int(130 * a)))
    c.rect(x - w / 2, y - tall / 2, w, tall, kit.alpha(kit.TEXT, a), radius=6)
    c.rect(x - w / 2 + 4, y - tall / 2 + 4, w - 8, tall - 8, (0, 0, 0, 0), radius=4, border=1.4, border_color=(40, 40, 52, int(120 * a)))
    c.text(words, x, y, size * beat, kit.alpha(kit.INK, a), weight="bold", align="center", anchor="middle")


# ---------------------------------------------------------------------------- before the first piece
def keys(device: str) -> list:
    """What does what, for whatever was used last."""
    if device == "touch":
        return [("Drag", "Move"), ("Tap", "Turn"), ("Flick down", "Drop"), ("Flick up", "Hold")]
    if device == "mouse":
        return [("Drag", "Move"), ("Click", "Turn"), ("Flick down", "Drop"), ("Right click", "Hold")]
    if device == "gamepad":
        return [("←  →", "Move"), ("B  Y", "Turn"), ("↓", "Faster"), ("A", "Drop"), ("X", "Hold")]
    return [("←  →", "Move"), ("↑  Z", "Turn"), ("↓", "Faster"), ("Space", "Drop"), ("C", "Hold")]


def lessons() -> list:
    """What one has to know: (its drawing, in words)."""
    return [(_row, "A row that is full lets its light go"), (_four, "Four at once are worth eight times one"), (_aside, "Keep a piece aside until it fits")]


def records(g) -> list:
    """What there is to beat: (what is drawn beside it, the number, what it is)."""
    out = []
    if g.before is not None:
        out.append(("trophy", f"{g.before:,}", "points, your best"))
    if g.far:
        far = "is as far as you came" if g.ultra else "lines, all the way" if g.far >= story.GOAL else f"lines, as far as {story.HOURS[story.hour_of(g.far)]}"
        out.append(("hours", f"{g.far}" + (" lines" if g.ultra else ""), far))
    if g.fast and not g.ultra:
        out.append(("timer", story.clock(g.fast), "from dawn to the stars"))
    return out


def before(h, c, a: float) -> None:
    g, view = h.game, h.view
    u = h.per / 159.5
    x, top = view.screen(0.0, art3d.TOP)
    left, _y = view.screen(-art3d.SIDE, art3d.TOP)
    _x, low = view.screen(0.0, art3d.SILL)
    room = 2 * (x - left)
    c.rect(left, top, room, low - top, (5, 5, 12, int(150 * a)))
    dark = (0, 2, 12, (0, 0, 0, int(200 * a)))
    c.text(g.mode or "Marathon", x, top + 92 * u, 42 * u, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle", shadow=dark)
    goal = "Two minutes for as much as you can" if g.ultra else f"{story.GOAL} lines, from dawn to the stars"
    c.text(goal, x, top + 130 * u, kit.fit_text(c, goal, room - 24, max(15.0, 20 * u), "semibold", 10.0), h.soft(a), weight="semibold", align="center", anchor="middle", shadow=dark)
    known = records(g)
    y = top + 212 * u
    if g.runs < NEW or not known:
        for i, (draw, words) in enumerate(lessons()):
            t = (h.t + LIFE - 0.45 * i) % LIFE
            draw(c, x - 118 * u, y + 108 * u * i, u, a, 1.05 if view.calm else t)
            size = max(14.0, 20 * u)
            told = kit.wrap(c, words, room / 2 + 2 * u, size, "semibold", lines=3)
            for j, line in enumerate(told):
                c.text(line, x - 24 * u, y + 108 * u * i + (j - (len(told) - 1) / 2) * size * 1.28, size, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle", shadow=dark)
    else:
        y += (3 - len(known)) * 46 * u
        for i, (what, big, words) in enumerate(known):
            line = y + 96 * u * i
            if what == "hours":
                hours(c, x - 134 * u, line, 17 * u, 40 * u, g.far / story.EACH if not g.ultra else 0.0, a)
            else:
                h.icons.draw(c, what, x - 134 * u, line, 44 * u, kit.alpha(GOLD if what == "trophy" else h.metal(), a))
            c.text(big, x - 82 * u, line - 11 * u, kit.fit_text(c, big, room / 2 + 60 * u, 36 * u, "bold", 14.0), kit.alpha(kit.TEXT, a), weight="bold", anchor="middle", shadow=dark)
            c.text(words, x - 82 * u, line + 19 * u, kit.fit_text(c, words, room / 2 + 64 * u, max(14.0, 18 * u), "semibold", 10.0), h.soft(a), weight="semibold", anchor="middle", shadow=dark)
    c.rect(x - 150 * u, top + 492 * u, 300 * u, 1.4, h.soft(0.35 * a))
    size = max(12.5, 18 * u)
    for i, (key, what) in enumerate(keys(g.input.last_device)):
        kx, line = x + (-180 if i % 2 == 0 else 14) * u, top + (526 + 43 * (i // 2)) * u
        w = max(c.measure(key, size, "semibold") + 20 * u, 34 * u)
        c.rect(kx, line - 17 * u, w, 34 * u, kit.alpha((30, 31, 42, 240), a), radius=6 * u, border=1.4, border_color=h.soft(0.65 * a))
        c.text(key, kx + w / 2, line, size, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        c.text(what, kx + w + 9 * u, line, size, kit.alpha(kit.TEXT, a), weight="medium", anchor="middle", shadow=dark)
    words = {"touch": "Touch to start", "mouse": "Click to start", "gamepad": "Press any button"}.get(g.input.last_device, "Press any key to start")
    pill(h, c, words, x, top + 684 * u, a, 25 * u)


def hours(c, x: float, y: float, w: float, tall: float, k: float, a: float) -> None:
    """The five lights of a day beside each other, around ``x``; the first ``k`` of them have been lit."""
    n, gap = len(art3d.HALLS), w * 0.22
    one = w * 3 / n
    left = x - (n * one + (n - 1) * gap) / 2
    for i, key in enumerate(art3d.HALLS):
        on = max(0.0, min(1.0, k - i))
        c.rect(left + i * (one + gap), y - tall / 2, one, tall, (255, 255, 255, int(38 * a)), radius=1.5)
        if on > 0.0:
            c.rect(left + i * (one + gap), y + tall / 2 - tall * on, one, tall * on, (*light_of(key), int(240 * a)), radius=1.5)


# ---- the drawings, each about 120 by 90 around its middle: three seconds, over and over
def _row(c, x: float, y: float, u: float, a: float, t: float) -> None:
    """An amethyst comes down into a gap: the row under it goes, and what is left of it comes down."""
    s, cols = 12.0 * u, 9
    left, floor = x - cols * s / 2, y + 40 * u
    c.rect(left - 3 * u, floor + 1, cols * s + 5 * u, 2.4 * u, (*LEAD, int(230 * a)), radius=1)
    down, flash = ease((t - 0.25) / 0.75), max(0.0, 1.0 - abs(t - 1.35) / 0.30) if t < 1.65 else 0.0
    full = t < 1.65
    if full:
        for i, kind in enumerate("ILOJ.SZTL"):
            if kind != ".":
                stone(c, left + i * s, floor - s, s, kind, a, flash)
        if down >= 1.0:
            stone(c, left + 4 * s, floor - s, s, "T", a, flash)
    end = 1.0 - ease((t - LIFE + 0.35) / 0.3)
    base = floor - s * (2 if full else 2 - ease((t - 1.7) / 0.22))
    drop = (1 - down) * 46 * u
    for i in (3, 4, 5):
        stone(c, left + i * s, base - drop, s, "T", a * end)
    if full and down < 1.0:
        stone(c, left + 4 * s, floor - s - drop, s, "T", a)


def _four(c, x: float, y: float, u: float, a: float, t: float) -> None:
    """A long one comes down where a column was kept open for it, and all four rows go."""
    s, cols = 12.0 * u, 9
    left, floor = x - cols * s / 2, y + 40 * u
    c.rect(left - 3 * u, floor + 1, cols * s + 5 * u, 2.4 * u, (*LEAD, int(230 * a)), radius=1)
    flash = max(0.0, 1.0 - abs(t - 1.35) / 0.30)
    if t < 1.65:
        for j, row in enumerate(("IOTSZJLI", "OTSZJLIO", "TSZJLIOT", "SZJLIOTS")):
            for i, kind in enumerate(row):
                stone(c, left + i * s, floor - (j + 1) * s, s, kind, a, flash)
        drop = (1 - ease((t - 0.25) / 0.75)) * 40 * u
        for j in range(4):
            stone(c, left + 8 * s, floor - (j + 1) * s - drop, s, "I", a, flash)
    k = ease((t - 1.45) / 0.25) * (1.0 - ease((t - LIFE + 0.35) / 0.3))
    if k > 0.0:
        c.text("8×", x, y + 14 * u, 44 * u * (0.8 + 0.2 * k), kit.alpha(GOLD, a * k), weight="bold", align="center", anchor="middle")


def _aside(c, x: float, y: float, u: float, a: float, t: float) -> None:
    """The piece in hand goes into the frame, and the one in there comes out."""
    s, r = 12.0 * u, 27 * u
    fx, fy, hx, hy = x - 30 * u, y + 4 * u, x + 32 * u, y - 8 * u
    c.rect(fx - r, fy - r, 2 * r, 2 * r, (20, 21, 32, int(220 * a)), radius=4 * u, border=2.0 * u, border_color=(*LEAD, int(230 * a)))
    k = ease((t - 0.7) / 0.35) * (1.0 - ease((t - LIFE + 0.4) / 0.35))
    for kind, (x0, y0), (x1, y1), way in (("S", (hx, hy), (fx, fy), -1), ("I", (fx, fy), (hx, hy), 1)):
        px, py = x0 + (x1 - x0) * k, y0 + (y1 - y0) * k + way * 26 * u * math.sin(math.pi * k)
        cells = [(i, j) for i, j in L.ROTATIONS[kind][0]]
        mx, my = sum(i for i, _j in cells) / 4 + 0.5, sum(j for _i, j in cells) / 4 + 0.5
        for i, j in cells:
            stone(c, px + (i - mx) * s, py + (j - my) * s, s, kind, a)


# ---------------------------------------------------------------------------- after the last one
def place(h) -> tuple[float, float, float, float]:
    """Where the panel is: x, y, width and height."""
    W, H = h.view.ui_size
    w, tall = PANEL if PANEL[0] + 40 <= W else TALL
    w = min(w, W - 24)
    return W / 2 - w / 2, max(24.0, (H - tall) / 2 - 30.0 - max(0.0, h.lift - 98.0)), w, tall


def board(h, c, x: float, y: float, w: float, tall: float, a: float) -> None:
    """A pane of smoked glass in lead, with a small stone in each corner."""
    metal = h.metal()
    c.shadow(x, y, w, tall, radius=8, blur=40, color=(0, 0, 0, int(160 * a)), offset=(0, 10))
    c.rect(x, y, w, tall, kit.alpha((11, 12, 20, 247), a), radius=7)
    c.rect(x, y, w, tall, (0, 0, 0, 0), radius=7, border=5.0, border_color=(*kit.mix(LEAD, (20, 20, 28), 0.45), int(255 * a)))
    c.rect(x + 9, y + 9, w - 18, tall - 18, (0, 0, 0, 0), radius=4, border=1.4, border_color=(*metal, int(150 * a)))
    for i, (cx, cy) in enumerate(((x + 9, y + 9), (x + w - 9, y + 9), (x + 9, y + tall - 9), (x + w - 9, y + tall - 9))):
        c.rect(cx - 8, cy - 8, 16, 16, kit.alpha((*LEAD, 255), a), radius=2, rotation=math.pi / 4)
        c.rect(cx - 5.5, cy - 5.5, 11, 11, kit.alpha(art3d.STONES["ITLJ"[i]].light, a), radius=1.5, rotation=math.pi / 4)


def after(h, c) -> None:
    g, calm = h.game, h.view.calm
    t = g.over_t - FROM
    a = float(t > 0) if calm else ease(t / 0.3)
    a *= ease(1.0 - h.gone / 0.12)
    if a <= 0.004:
        return
    W, H = h.view.ui_size
    c.rect(0, 0, W, H, (4, 4, 9, int(124 * a)))
    x, y, w, tall = place(h)
    y += 0.0 if calm else 30 * (1.0 - a)
    board(h, c, x, y, w, tall, a)
    now = 9.0 if calm else t
    if tall < 800:
        s = 15.0
        left_as_it_was(h, c, x + w - 50 - 10 * s, y + 46, s, a)
        words_of(h, c, x + 50, y, 540.0, a, now)
        for i, one in enumerate(facts(g)):
            fact(h, c, x + 624, y + 92 + 98 * i, one, 380.0, a)
        c.rect(x + 50, y + 382, w - 100, 1.4, (*h.metal(), int(80 * a)))
        chart(h, c, x + 50, y + 404, w - 100, 238.0, a, now)
    else:
        left, room, s = x + 38, w - 76, 12.5
        left_as_it_was(h, c, x + w - 42 - 10 * s, y + 44, s, a)
        words_of(h, c, left, y - 4, room, a, now, room - 10 * s - 30)
        for i, one in enumerate(facts(g)):
            fact(h, c, left, y + 424 + 72 * i, one, room, a)
        c.rect(left, y + 624, room, 1.4, (*h.metal(), int(80 * a)))
        chart(h, c, left, y + 646, room, 240.0, a, now)
    if g.over_t > SKIP_AFTER:
        device = g.input.last_device
        words = {"touch": "Tap to go on", "gamepad": "Press A to go on", "mouse": "Click to go on"}.get(device, "Press a key to go on")
        again = {"touch": "", "gamepad": "View"}.get(device, "R")
        pill(h, c, words + (f", {again} to play again" if again else ""), W / 2, y + tall, a * (1.0 if calm else ease((g.over_t - SKIP_AFTER) / 0.25)), 22)


def words_of(h, c, x: float, y: float, room: float, a: float, t: float, short: float | None = None) -> None:
    """What the run is called, its points, and what to think of that. ``short``: the room beside the window, if that is there."""
    g = h.game
    title, tip = g.ending
    short = short or room
    over = f"{(g.mode or 'Marathon').upper()}   ·   {h.view.look.name.upper()}"
    c.text(over, x, y + 58, kit.fit_text(c, over, short * 0.86, 16, "semibold", 9.0), h.soft(a), weight="semibold", tracking=0.12, anchor="middle")
    good = g.beaten or g.lines >= story.GOAL and not g.ultra
    c.text(title, x, y + 116, kit.fit_text(c, title, short, 44, "bold", 20.0), kit.alpha(GOLD if good else kit.TEXT, a), weight="bold")
    points = f"{round(g.score * (1.0 if h.view.calm else ease((t - 0.1) / 0.7))):,}"
    size = kit.fit_text(c, f"{g.score:,}", short - 90, 96, "bold", 30.0)
    c.text(points, x - 3, y + 212, size, kit.alpha(kit.TEXT, a), weight="bold")
    c.text("points", x + c.measure(points, size, "bold") + 10, y + 212, 24, h.soft(a), weight="semibold")
    if g.beaten:
        under, tone = ("The first one to beat" if g.before is None else f"New best. It was {g.before:,}"), GOLD
    else:
        under, tone = (f"Your best: {g.before:,}" if g.before else "The next ones count"), h.metal()
    c.text(under, x, y + 248, 21, kit.alpha((*tone[:3], 235), a), weight="semibold", anchor="middle")
    h.icons.draw(c, "trophy" if g.beaten else "bulb", x + 12, y + 296, 25, kit.alpha(GOLD, a))
    for n, line in enumerate(kit.wrap(c, tip, short - 40, 20, "semibold", lines=4)):
        c.text(line, x + 40, y + 296 + 26 * n, 20, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")


def facts(g) -> list:
    """(what is drawn beside it, the number, what that is, and a line under it)."""
    far = "The whole day" if g.lines >= story.GOAL and not g.ultra else f"Further than ever: it was {g.far}" if 0 < g.far < g.lines else f"The furthest you came: {g.far}" if g.far else "The first ones to beat"
    share = story.in_fours(g.clears)
    fours = f"{share} of a hundred lines went like that" if g.quads else "Worth eight times one"
    if g.twists:
        fours = f"And {story.many(g.twists, 'T-spin')}"
    combo = f"Best combo: x{g.best_combo}" if g.best_combo >= 1 else f"{story.many(g.pieces, 'piece')} in {story.clock(g.run_time)}"
    return [("lines", str(g.lines), "line" if g.lines == 1 else "lines", far),
            ("four", str(g.quads), "time four at once" if g.quads == 1 else "times four at once", fours),
            ("pace", str(story.pace(g.pieces, g.run_time)), "pieces a minute", combo)]


def fact(h, c, x: float, y: float, one: tuple, room: float, a: float) -> None:
    what, big, words, under = one
    g, cx = h.game, x + 26
    if what == "four":
        for i in range(4):
            stone(c, cx - 7, y - 28 + 14 * i, 14, "I", a * (1.0 if g.quads else 0.4))
    elif what == "pace":
        h.icons.draw(c, "timer", cx, y, 44, kit.alpha(h.metal(), a))
    elif g.ultra:
        for i, kind in enumerate("ZSOJ"):
            stone(c, cx - 28 + 14 * i, y - 7, 14, kind, a)
    else:
        hours(c, cx, y, 15, 42, g.lines / story.EACH, a)
    size = kit.fit_text(c, big, room * 0.4, 38, "bold", 14.0)
    c.text(big, x + 72, y, size, kit.alpha(kit.TEXT, a), weight="bold", anchor="middle")
    at = x + 72 + max(56, c.measure(big, size, "bold") + 14)
    for i, (line, size, tone) in enumerate(((words, 20, kit.TEXT), (under, 16, (*h.metal(), 235)))):
        c.text(line, at, y - 12 + 25 * i, kit.fit_text(c, line, x + room - at, size, "semibold", 9.0), kit.alpha(tone, a), weight="semibold", anchor="middle")


def left_as_it_was(h, c, x: float, y: float, s: float, a: float) -> None:
    """The window at the end, as a small one of the same glass."""
    g = h.game
    w, tall = L.COLS * s, L.VISIBLE * s
    c.rect(x - 7, y - 7, w + 14, tall + 14, kit.alpha((*kit.mix(LEAD, (20, 20, 28), 0.35), 255), a), radius=4)
    c.rect(x - 7, y - 7, w + 14, tall + 14, (0, 0, 0, 0), radius=4, border=1.4, border_color=(*h.metal(), int(170 * a)))
    c.rect(x - 2, y - 2, w + 4, tall + 4, kit.alpha((17, 18, 30, 255), a), radius=1)
    for row in range(L.HIDDEN, L.ROWS):
        for col, v in enumerate(g.grid[row]):
            if v and row not in g.clear_rows:
                stone(c, x + col * s, y + (row - L.HIDDEN) * s, s, L.KINDS[v - 1], a)


def sections(g) -> list:
    """The rows that went, by the hour, or by the half minute in Ultra: (what it is called, when it began, in what light, its rows)."""
    out: list = []
    for one in g.clears:
        part = int(min(one.at, 4 * HALF - 1) // HALF) if g.ultra else one.hour
        if not out or out[-1][0] != part:
            out.append((part, one.at, []))
        out[-1][2].append(one)
    if g.ultra:
        return [(story.clock(part * HALF), "", art3d.LOOKS["eclipse"].metal, rows) for part, _at, rows in out]
    looks = [art3d.LOOKS[key] for key in art3d.HALLS]
    return [(looks[part].hour if part < 4 else "The stars", story.clock(at) if part else "0:00", light_of(art3d.HALLS[part]), rows) for part, at, rows in out]


def chart(h, c, x: float, y: float, w: float, tall: float, a: float, t: float) -> None:
    """Row by row: every time that rows let their light go is a column, as many panes high as there were rows."""
    g = h.game
    parts = sections(g)
    c.text("ROW BY ROW", x, y + 8, 16, h.soft(a), weight="semibold", tracking=0.12, anchor="middle")
    if not parts:
        c.text("Not one row was full. The next one will be.", x + w / 2, y + tall / 2, 22, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        return
    n = len(g.clears)
    said = f"{story.many(g.lines, 'line')} in {story.many(n, 'go', 'goes')}"
    if g.twists:                                        # what the mark over some of the columns means
        left = x + w - c.measure(said, 17, "semibold") - c.measure("T-spin", 17, "semibold") - 36
        c.rect(left - 18, y + 3, 10, 10, kit.alpha(VIOLET, a), radius=1.5, rotation=math.pi / 4)
        c.text("T-spin", left, y + 8, 17, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
    c.text(said, x + w, y + 8, 17, kit.alpha(kit.TEXT, a), weight="semibold", align="right", anchor="middle")
    floor, between = y + tall - 46, 16.0
    high = (floor - y - 42) / 4
    one = min(30.0, (w - between * (len(parts) - 1)) / max(n, 1))
    gap = min(4.0, one * 0.25)
    c.rect(x, floor + 3, w, 1.4, (255, 255, 255, int(46 * a)))
    at, i, free = x, 0, x
    for name, when, tone, rows in parts:
        begin = at
        for r in rows:
            up = 1.0 if h.view.calm else ease((t - 0.25 - 0.9 * i / max(n, 12)) / 0.18)
            for j in range(r.rows):
                c.rect(at, floor - (j + 1) * high + (1 - up) * 10, one - gap, high - 3, (*tone, int(236 * a * up)), radius=min(2.5, one * 0.2))
            if r.spin:
                s = min(10.0, one)
                c.rect(at + (one - gap - s) / 2, floor - r.rows * high - 14, s, s, kit.alpha(VIOLET, a * up), radius=1.5, rotation=math.pi / 4)
            at += one
            i += 1
        size = kit.fit_text(c, name, max(one * len(rows), 44.0) + between - 8, 17, "semibold", 11.0)
        wide = max(c.measure(name, size, "semibold"), c.measure(when, 15, "semibold"))
        if begin >= free and begin + wide <= x + w + 2:         # (an hour that was over in no time has no room for its name)
            c.text(name, begin, floor + 21, size, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
            c.text(when, begin, floor + 40, 15, kit.alpha((*h.metal(), 220), a), weight="semibold", anchor="middle")
            free = begin + wide + 7
        at += between
