"""Four Up drawn by the engine: the potter's bench, the discs on it and a plain line of who is where.

The view only reads the game's state; the rules stay in ``game.py`` and are the same in both windows. The place is made on a
background thread the first time, and the game waits for it (``loaded``).
"""

from __future__ import annotations

import math
import time

import numpy as np

from ...engine.ahead import Ahead
from ...engine.frame import DEFAULT_POST
from ...engine.renderer3d import Renderer3D
from ...shell import kit
from ...shell.brand import FONT
from . import art3d
from . import game as rules
from . import logic as L

HOUR = {"Vs CPU": "morning", "Vs CPU Hard": "night", "2 Players": "evening"}
PULL = 0.2                          # seconds the slat takes to come out, before anything falls
FALL = 7.0                          # metres a second, every second
WHITE = (255, 252, 246)


class Kit:
    """What every run shares for as long as the window is open."""

    def __init__(self, host):
        self.ctx = ctx = host.ctx
        self.ahead = Ahead(threaded=not host.headless)
        self.r = Renderer3D(ctx, (1280, 720), shadow_size=4096, cascades=1)
        self.r.ssao_radius = 0.05
        self.skies: dict = {}
        self._sent = False
        self.ahead.ask("workshop", lambda: art3d.Workshop(ctx))

    @property
    def place(self) -> art3d.Workshop:
        return self.ahead.get("workshop")

    def want(self, key: str) -> None:
        if key not in self.skies:
            self.ahead.ask(key, lambda: art3d.surroundings(art3d.HOURS[key]))

    def ready(self, key: str, seconds: float) -> bool:
        """True once this hour can be drawn; until then, send about ``seconds``' worth of it to the graphics card."""
        if self._sent and key in self.skies:
            return True
        if not (self.ahead.ready("workshop") and (key in self.skies or self.ahead.ready(key))):
            return False
        threaded = self.ahead.threaded
        end = time.perf_counter() + seconds if threaded else math.inf
        for piece in self.place.made:
            while not piece.uploaded:
                if threaded and hasattr(piece, "upload_part"):
                    piece.upload_part()
                else:
                    piece.upload()
                if time.perf_counter() > end:
                    return False
        self._sent = True
        if key not in self.skies:                   # the light can't be cut into slices: it has a frame to itself
            self.skies[key] = art3d.environment(self.ctx, art3d.HOURS[key], self.ahead.get(key))
            self.ahead.drop(key)
            return not threaded
        return True

    def release(self) -> None:
        if not self.ahead.cancel("workshop"):
            self.place.release()
        for env in self.skies.values():
            env.release()
        self.skies.clear()
        self.r.release()


def height(y_px: float) -> float:
    """How high a disc of the rules' board is, in metres: the row it is in, and above the frame a little higher still."""
    row = L.H - 0.5 - (y_px - rules.BY) / rules.CELL
    return art3d.spot(0, row + 0.55 * max(0.0, min(1.0, (row - 5.5) / 0.5)))[1]


def pieces(g) -> list:
    """Every disc on and over the frame, as ``Workshop.discs`` takes them."""
    out, calm = [], g.reduced_motion
    dim = 1.0
    if g.line and g.state in ("round_end", "match_end"):           # the others step back, so that the four are seen without colour
        dim = 1.0 - 0.72 * (1.0 if calm else min(1.0, g.line_t / 0.4))
    for i, d in enumerate(g.discs):
        x, y, turn = art3d.spot(d.c, 0)[0], height(d.y), 0.06 * math.sin(i * 7.3)
        if g.state == "clear":                       # the slat goes out to the right, so the left columns lose their floor first
            wait = PULL + (0 if calm else 0.04 * d.c + 0.018 * d.r + 0.012 * math.sin(i * 5.1))
            fallen = max(0.0, g.state_t - wait)
            y -= 0.5 * FALL * fallen * fallen
            turn += 0 if calm else fallen * 2.2 * math.sin(i * 3.7)
            if y < art3d.FLOOR - 0.12:               # in the box
                continue
        out.append((d.p, x, y, 0.0, turn, 1.0 if (d.c, d.r) in g.line else dim))
    if g.state == "turn" and not g.over:
        across = art3d.spot((g.pv_x - rules.BX) / rules.CELL - 0.5, 0)[0]
        bob = 0.0 if calm else 0.006 * math.sin(g.pv_t * 2.6)
        lean = 0.0 if calm else max(-0.4, min(0.4, (g.pv_x - rules.col_x(g.sel)) / rules.CELL * 0.35))       # it hangs back a little as it is carried
        out.append((g.board.to_move, across, height(rules.PREVIEW_Y) + bob, 0.0, lean))
    return out


def pulled(g) -> float:
    """How far the slat is out."""
    if g.state == "clear":
        return min(1.0, g.state_t / PULL)
    if g.state == "serve" and g.round > 1:           # and it is pushed back
        return max(0.0, 1.0 - g.state_t / 0.3)
    return 0.0


def bead(g) -> tuple:
    """Whose bead is on its way down to the rail, and how high it still is: it touches when it is heard."""
    if g.state != "round_end" or not g.line:
        return -1, 0.0
    left = max(0.0, rules.BEAD - g.line_t)
    return g.results[-1], 0.0 if g.reduced_motion and left <= 0 else min(2.0, 0.5 * FALL * left * left)


class BenchView:
    """Draws one run."""

    def __init__(self, host, game):
        self.game = game
        self.kit = host.shared("four_up.kit", lambda _ctx: Kit(host))
        self.hour = art3d.HOURS[HOUR[game.mode]]
        self.kit.want(self.hour.key)
        self.ui_size = host.gfx.ui_size
        self.waited = 0.0
        self.last_t = None
        self.loaded = self.kit.ready(self.hour.key, 0.0)       # False while the place is still being made: the game waits

    # ------------------------------------------------------------------ where things are
    @property
    def narrow(self) -> bool:
        return self.ui_size[0] / self.ui_size[1] < art3d.NARROW

    def camera(self):
        g = self.game
        sway = (0.0, 0.0)
        if not g.reduced_motion:
            ox, oy = g.shake.offset
            sway = 0.016 * math.sin(g.time * 0.33) + ox * 0.0008, 0.010 * math.sin(g.time * 0.26) + oy * 0.0008
        return art3d.camera(self.ui_size[0] / self.ui_size[1], sway)

    def column_at(self, pos) -> int | None:
        """The column seen under a point of the window (UI pixels), from above the frame down to its lowest row."""
        cam, (w, h) = self.camera(), self.ui_size
        inv = np.linalg.inv(cam.projection(w / h) @ cam.view())
        a, b = (inv @ np.array((2 * pos[0] / w - 1, 1 - 2 * pos[1] / h, z, 1.0)) for z in (-1.0, 1.0))
        a, b = a / a[3], b / b[3]
        p = a + (b - a) * ((art3d.GAP + art3d.BOARD - a[2]) / (b[2] - a[2]))
        c = math.floor(p[0] / art3d.CELL + L.W / 2)
        return c if 0 <= c < L.W and art3d.FLOOR - art3d.CELL < p[1] < height(rules.PREVIEW_Y) + 0.08 else None

    def button(self) -> tuple | None:
        """The pause button, for fingers: x, y, width and height."""
        if self.game.input.last_device != "touch":
            return None
        w, h = self.ui_size
        return (w - 92, h - 92, 64.0, 64.0)

    def at(self, pos) -> str | None:
        b = self.button()
        return "pause" if b and b[0] <= pos[0] <= b[0] + b[2] and b[1] <= pos[1] <= b[1] + b[3] else None

    # ------------------------------------------------------------------ the picture
    def draw(self, gfx) -> None:
        g, kit_, hour = self.game, self.kit, self.hour
        self.ui_size = gfx.ui_size
        dt = 1 / 60 if self.last_t is None else max(0.0, min(0.1, g.time - self.last_t))
        self.last_t = g.time
        if not self.loaded:
            self.loaded = kit_.ready(hour.key, 0.012)
            if not self.loaded:
                self._loading(gfx, dt)
                return
        r, place, t = kit_.r, kit_.place, 0.0 if g.reduced_motion else g.time
        frame = gfx.frame(4)
        cam = self.camera()
        r.shadow_distance = max(4.6, math.dist(cam.position, cam.target) + 1.2)          # (a narrow window stands further back)
        r.begin(cam, kit_.skies[hour.key], place.lights(hour, t), art3d.fog(hour), t)
        place.scene(r, hour, t, g.wins, pulled(g), self.narrow, bead(g))
        shown = pieces(g)
        used = [sum(d.p == p for d in g.discs) + (g.state == "turn" and not g.over and g.board.to_move == p) for p in (0, 1)]
        place.discs(r, shown, [L.CELLS // 2 - n for n in used], self.narrow)
        if g.state == "turn" and not g.over and g.human_turn and g.board.can_play(g.sel):
            place.ghost(r, g.board.to_move, g.sel, g.board.height(g.sel))
        if g.line and g.state in ("round_end", "match_end"):
            for line in g.board.winning_lines():
                place.four(r, line, [1.0 if g.reduced_motion else min(1.0, max(0.0, (g.line_t - 0.1 - 0.11 * i) / 0.18)) for i in range(len(line))])
        frame.post = {**DEFAULT_POST, **art3d.POST, "exposure": hour.exposure, "focus": art3d.focus(cam)}
        frame.begin()
        r.render(frame)
        frame.end(gfx.screen)
        self._hud(gfx)

    def _loading(self, gfx, dt: float) -> None:
        self.waited += dt
        a = min(1.0, max(0.0, (self.waited - 0.25) / 0.4))
        w, h = self.ui_size
        c = gfx.begin_ui(FONT)
        c.rect(0, 0, w, h, (14, 11, 9))
        c.text(self.game.info.title, w / 2, h * 0.46, 60, kit.alpha(WHITE, a), weight="bold", align="center")
        c.text("Setting out the bench", w / 2, h * 0.46 + 50, 26, kit.alpha((232, 176, 128), 0.85 * a), weight="semibold", align="center")
        c.end()

    def _hud(self, gfx) -> None:
        """Who is who, whose turn it is and what has just happened. Plain, until the Interface phase."""
        g = self.game
        w, h = self.ui_size
        c = gfx.begin_ui(FONT)
        soft = dict(shadow=(0, 2, 12, (20, 14, 10, 220)))
        c.gradient(0, 0, w, 170, (20, 14, 10, 125), (20, 14, 10, 0))
        c.gradient(0, h - 170, w, 170, (20, 14, 10, 0), (20, 14, 10, 140))
        for p, at, align in ((0, 40, "left"), (1, w - 40, "right")):
            on = g.state == "turn" and g.board.to_move == p
            c.text(g.names[p], at, 70, 46, (*WHITE, 255 if on else 185), weight="bold", align=align, **soft)
            n = g.wins[p]
            c.text(f"{n} round{'s' if n != 1 else ''} won", at, 108, 24, (*WHITE, 240 if on else 190), weight="semibold", align=align, **soft)
        text = g._status()[0]
        if g.state == "turn" and not g.human_turn:
            text = "CPU is thinking"
        if text:
            c.text(text, w / 2, h - 66, kit.fit_text(c, text, w - 220, 38, "bold"), WHITE, weight="bold", align="center", **soft)
        device = g.input.last_device
        if g.state == "round_end" and g.state_t > 0.9:
            what = {"gamepad": "A", "keyboard": "Space", "touch": "Tap"}.get(device, "Click")
            line = f"{what} to {'see the results' if g._match_over() else 'continue'}"
        elif not g.started and g.human_turn:
            line = {"gamepad": "D-pad chooses, A drops", "keyboard": "Arrows choose, Space drops", "touch": "Touch a column and let go"}.get(device, "Click a column")
        else:
            line = f"Round {g.round} of {rules.ROUNDS}, first to {rules.TO_WIN}" if g.round <= rules.ROUNDS else "Decider round"
        c.text(line, w / 2, h - 28, 22, (*WHITE, 220), weight="semibold", align="center", **soft)
        if b := self.button():
            c.rect(*b, (20, 14, 10, 150), radius=18)
            for i in (0, 1):
                c.rect(b[0] + 21 + 15 * i, b[1] + 19, 7, 26, WHITE, radius=2)
        c.end()
