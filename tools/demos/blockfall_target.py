"""Blockfall remake: the target picture and the other scenes for the Direction phase (docs/remakes/blockfall.md).

    python tools/demos/blockfall_target.py

The game itself, by its own rules, seen in the new way: cut stones that come down in a tall window, and the light of another hour of
the day that shines through them into the hall. Everything is the engine and everything is made in code: no downloaded assets.

Keys: left and right move, up turns, down is faster, Space drops, C holds. 1 to 6 change the hall (6 is Ultra's), H lets the
game play by itself, L lets a row go, R starts again, F1 hides the HUD. ``--look`` picks a scene: dawn (default, the target
picture), noon, dusk, aurora, stars, eclipse, clear (a row lets its light go), high (a stack that is nearly at the top) or empty.
``--look stones`` lines up the seven kinds, ``--look close`` is a view from close by, and ``--look rose`` looks up at the rose window.
"""

from __future__ import annotations

import math
import random
from types import SimpleNamespace

import pygame
from common import Demo, run

from arcadium.engine import Frame, mesh
from arcadium.engine import math3d as m3
from arcadium.engine.material import Material
from arcadium.engine.renderer3d import Camera, PointLight, Renderer3D
from arcadium.games.base import by_id
from arcadium.games.blockfall import art3d, halls3d, stones3d, vista3d, window3d
from arcadium.games.blockfall import game as rules
from arcadium.games.blockfall import logic as L

# each scene: the hall, how many pieces have been played, the lines and points so far, and how far the piece in hand has come down.
# ``tall``: by somebody clumsy, until the stack is so many rows high
SCENES = {
    "dawn": dict(hall="dawn", pieces=16, lines=17, score=18450, fall=5, seed=28, frames=14),
    "noon": dict(hall="noon", pieces=36, lines=44, score=61200, fall=4, seed=8, frames=14),
    "dusk": dict(hall="dusk", pieces=20, lines=71, score=128940, fall=5, seed=6, frames=14),
    "aurora": dict(hall="aurora", pieces=25, lines=103, score=214300, fall=4, seed=40, frames=14),
    "stars": dict(hall="stars", pieces=34, lines=137, score=342780, fall=6, seed=16, frames=14),
    "eclipse": dict(hall="eclipse", pieces=24, lines=22, score=27600, fall=4, seed=33, frames=14, left=47.0),
    "clear": dict(hall="dawn", pieces=30, lines=26, score=31900, fall=0, seed=11, frames=0, clear=4),
    "high": dict(hall="stars", pieces=90, lines=142, score=361250, fall=1, seed=3, frames=10, tall=15),
    "empty": dict(hall="dawn", pieces=0, lines=0, score=0, fall=2, seed=11, frames=10),
}
KEYS = ("dawn", "noon", "dusk", "aurora", "stars", "eclipse")


class Hands:
    """What the game asks about the keyboard, the pointer and the pad."""

    touches: dict = {}
    pressed_pad: set = set()
    mouse_pos = (0.0, 0.0)
    last_device = "keyboard"
    names = {"left": (pygame.K_LEFT, pygame.K_a), "right": (pygame.K_RIGHT, pygame.K_d), "up": (pygame.K_UP, pygame.K_w), "down": (pygame.K_DOWN, pygame.K_s)}

    def __init__(self):
        self.now: set = set()                        # keys that went down since the last step
        self.down: set = set()

    def pressed(self, name) -> bool:
        return any(k in self.now for k in self.names.get(name, ()))

    def held(self, name) -> bool:
        return any(k in self.down for k in self.names.get(name, ()))

    def key_pressed(self, key) -> bool:
        return key in self.now

    def clicked(self, _b=1) -> bool:
        return False

    def mouse_down(self, _b=1) -> bool:
        return False

    def any_pressed(self) -> bool:
        return bool(self.now)

    def consume(self) -> None:
        self.now.clear()

    def rumble(self, *_how) -> None:
        """Nobody holds a gamepad here."""


class Quiet:
    """Stands in for what a run needs of the app and this scene does not: sound, trophies, saves."""

    def __getattr__(self, _name):
        return lambda *a, **k: None


class Settings(dict):
    """The game's settings as they come."""

    shake = 1.0

    def __missing__(self, key):
        return {"particles": 1.0, "reduced_motion": False}.get(key, 1.0)


def best_place(grid, kind: str, well: bool = True, rng=None):
    """Where somebody who knows the game would put this piece: (turn, x). ``well``: the right column stays open for a long one."""
    best = None
    for rot in range(4):
        for x in range(-2, L.COLS):
            p = L.Piece(kind, rot, x, 0)
            if L.collides(grid, kind, rot, x, 0):
                continue
            p.y = L.drop_y(grid, p)
            cells = list(p.cells())
            full = [list(r) for r in grid]
            for cx, cy in cells:
                full[cy][cx] = 1
            rows = [y for y in range(L.ROWS) if all(full[y])]
            left = [r for y, r in enumerate(full) if y not in rows]
            left = [[0] * L.COLS for _ in rows] + left
            tall = [next((L.ROWS - y for y in range(L.ROWS) if left[y][c]), 0) for c in range(L.COLS)]
            holes = sum(1 for c in range(L.COLS) for y in range(L.ROWS - tall[c], L.ROWS) if not left[y][c])
            rough = sum(abs(a - b) for a, b in zip(tall[:-2 if well else -1], tall[1:-1 if well else None], strict=True))
            cost = 0.51 * sum(tall) + 7.5 * holes + 0.62 * rough + 0.3 * max(tall)
            if well and len(rows) < 4:
                cost += 5.0 * any(cx == L.COLS - 1 for cx, _ in cells) + 1.0 * len(rows)
            else:
                cost -= 4.0 * len(rows)
            if rng is not None:
                cost += rng.uniform(0, 14)
            if best is None or cost < best[0]:
                best = cost, rot, x
    return best[1:] if best else (0, 3)


class Target(Demo):
    title = "Blockfall · target scenes"
    help_lines = ("arrows move, turn and hurry · Space drop · C hold", "1-6 hall · H plays by itself · L let a row go · R again · F1 HUD")

    def setup(self):
        look = (getattr(self.args, "look", None) or "dawn").lower()
        self.frame = Frame(self.ctx, self.size)
        self.r = r = Renderer3D(self.ctx, self.size, shadow_size=2048, cascades=1)
        r.ssao_radius, r.ssao_strength, r.shadow_softness = 0.22, 1.2, 1.2
        r.shadow_near, r.shadow_distance = 3.0, 13.6
        self.kept: dict = {}
        self.hands = Hands()
        self.close = look if look in ("close", "rose") else None
        self.line_up = look == "stones"
        self.hud = not self.close and not self.line_up
        self.auto, self.wait, self.plan = False, 0.0, None
        self._open(look if look in SCENES else "dusk" if look == "close" else "stars" if look == "rose" else "dawn")

    # ---------------------------------------------------------------- a run
    def _enter(self, hall: str, lines: int = 0) -> None:
        self._hall(hall)
        app = SimpleNamespace(settings=Settings(), audio=Quiet(), input=self.hands, storage=SimpleNamespace(game_data=lambda _i: {}, best=lambda *_a: 0, mark_dirty=lambda: None, submit=lambda *_a: False),
                              progress=Quiet(), engine=None, gpu=None, starting_daily=None, current_game=None)
        self.game = g = rules.Blockfall(app, by_id("blockfall"), "Ultra" if hall == "eclipse" else "Marathon")
        g.started = True
        g.lines, g.level = lines, 1 + lines // 10
        self.clock = 0.0

    def _hall(self, hall: str) -> None:
        self.hall, self.look = hall, art3d.LOOKS[hall]
        if hall not in self.kept:
            look = self.look
            self.kept[hall] = SimpleNamespace(env=art3d.environment(self.ctx, hall), hall=halls3d.Hall(self.ctx, hall), glass=window3d.Glass(self.ctx, look),
                                              stones=stones3d.Stones(self.ctx, look), light=window3d.Light(self.ctx, look), outside=vista3d.Vista(self.ctx, hall))
        self.k = self.kept[hall]
        self.frame.post.update(**{**art3d.POST, **self.look.post})

    def _open(self, key: str) -> None:
        """A scene as it was composed: so many pieces played by somebody who knows how, and one more on its way down."""
        s = SCENES[key]
        random.seed(s["seed"])
        self._enter(s["hall"])                           # (its lines are set at the end: the 150th would be the end of the run)
        g, rng = self.game, random.Random(s["seed"]) if s.get("tall") else None
        for i in range(s["pieces"]):
            if i == 7:
                g._hold()
            if s.get("tall") and any(any(row) for row in g.grid[:L.ROWS - s["tall"]]):
                break
            self._place(rng)
            if g.state == "clear":
                g._finish_clear()
        while s.get("clear") and g.state != "clear":     # ... and on until so many rows go at once
            self._place(None)
            if g.state == "clear" and len(g.clear_rows) < s["clear"]:
                g._finish_clear()
        g.lines, g.level, g.score, g.combo = max(s["lines"], 0), 1 + s["lines"] // 10, s["score"], 1 if s.get("clear") else -1
        g.banner = g.banner if s.get("clear") else None
        g.lock_flash, g.trails, g.row_anim = [], [], 1.0
        if s.get("left"):
            g.time_left = s["left"]
        if g.state == "clear":
            g.clear_t = 0.11
            return
        if g.piece is not None:
            rot, x = best_place(g.grid, g.piece.kind)
            g.piece.rot, g.piece.x = rot, x
            g.piece.y = min(s["fall"], L.drop_y(g.grid, g.piece) - 2) if s["fall"] else g.piece.y
            g._refresh_ghost()
        self.clock = s["frames"] / 60

    def _place(self, rng) -> None:
        g = self.game
        rot, x = best_place(g.grid, g.piece.kind, rng is None, rng)
        g.piece.rot, g.piece.x = rot, x
        g._refresh_ghost()
        g._hard_drop()

    def _play(self, dt: float) -> None:
        """The game plays by itself: one key at a time, as a hand would."""
        g = self.game
        self.hands.now.clear()
        self.hands.down.clear()
        if g.piece is None or g.state != "play":
            self.plan = None
            return
        self.wait -= dt
        if self.plan is None or self.plan[0] is not g.piece:
            self.plan = (g.piece, *best_place(g.grid, g.piece.kind))
            self.wait = 0.30
        if self.wait > 0:
            return
        _p, rot, x = self.plan
        self.wait = 0.09
        if g.piece.rot != rot and g.piece.kind != "O":
            self.hands.now.add(pygame.K_UP)
        elif g.piece.x != x:
            before = g.piece.x
            self.hands.now.add(pygame.K_LEFT if x < before else pygame.K_RIGHT)
        else:
            self.hands.now.add(pygame.K_SPACE)
            self.wait = 0.4

    def event(self, e):
        if e.type == pygame.KEYUP:
            self.hands.down.discard(e.key)
        if e.type != pygame.KEYDOWN:
            return
        self.hands.now.add(e.key)
        self.hands.down.add(e.key)
        if e.key == pygame.K_h:
            self.auto = not self.auto
        elif e.key == pygame.K_r:
            self._enter(self.hall, self.game.lines if self.hall != "eclipse" else 0)
        elif pygame.K_1 <= e.key <= pygame.K_6:
            i = e.key - pygame.K_1
            self._enter(KEYS[i], i * art3d.EACH if i < 5 else 0)
        elif e.key == pygame.K_l and self.game.state == "play":
            row = L.ROWS - 1
            self.game.grid[row] = [c or 1 + i % 7 for i, c in enumerate(self.game.grid[row])]
            self.game._start_clear([row], None)
        elif e.key == pygame.K_F1:
            self.hud = not self.hud

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        if self.args.headless:
            return
        if self.auto:
            self._play(dt)
        self.game.update(dt)
        self.hands.now.clear()
        self.clock += dt
        if self.game.mode != "Ultra" and self.game.state == "play" and art3d.hall_of(self.game.mode, self.game.lines) != self.hall:
            self._hall(art3d.hall_of(self.game.mode, self.game.lines))
        if self.game.over:
            self._enter(self.hall, self.game.lines if self.hall != "eclipse" else 0)

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {s.get('instances', 0)} pieces"]

    # ---------------------------------------------------------------- the picture
    def _camera(self):
        w, h = self.size
        if self.close == "close":
            return Camera(position=(1.15, 0.95, 2.05), target=(0.40, 1.42, 0.0), fov=38, near=0.1, far=300.0)
        if self.close == "rose":
            return Camera(position=(-1.9, 1.5, 7.2), target=(0.0, 4.3, 0.0), fov=52, near=0.1, far=300.0)
        if self.line_up:
            return Camera(position=(0.0, 0.16, 5.0), target=(0.0, 0.02, 0.0), fov=2 * math.degrees(math.atan(1.02 / max(w / h, 0.5) / 5.0 * 1.0)), near=0.1, far=300.0)
        return art3d.camera(w / h, (0.10 * math.sin(self.clock * 0.21), 0.04 * math.sin(self.clock * 0.17)))

    def _cells(self):
        """Every stone in the window: those that lie, those in hand, and where they would land."""
        g = self.game
        lying = {(x, y - L.HIDDEN): L.KINDS[v - 1] for y, row in enumerate(g.grid) for x, v in enumerate(row) if v and y >= L.HIDDEN}
        hand = [(x, y - L.HIDDEN) for x, y in g.piece.cells()] if g.piece else []
        ghost = []
        if g.piece and g.state == "play" and g.ghost_y > g.piece.y:
            ghost = [(x, y + g.ghost_y - g.piece.y - L.HIDDEN) for x, y in g.piece.cells()]
        return lying, hand, ghost

    def _waiting(self):
        """The stone that is held and the next five: (kind, x, y, size, can it be used)."""
        g = self.game
        size, out = 0.185, []
        if g.hold_kind:
            out.append((g.hold_kind, -art3d.LANCET, 4.55, size, g.can_hold))
        for i, kind in enumerate(g.bag.peek(5)):
            out.append((kind, art3d.LANCET, 4.55 - i * 0.70 - 0.05 * (i > 0), size if i == 0 else size * 0.88, True))
        return out

    def _compose(self, cam) -> None:
        r, k, g, t = self.r, self.k, self.game, self.clock
        look, hall = self.look, k.hall
        k.outside.time = t + 3.0
        k.outside.share = 1.0 - g.time_left / rules.ULTRA_TIME if g.mode == "Ultra" else 0.0
        lying, hand, ghost = self._cells()
        flash = {}
        if g.state == "clear":
            full = math.sin(min(1.0, g.clear_t / rules.CLEAR_TIME) * math.pi) ** 0.6
            flash = {y - L.HIDDEN: full for y in g.clear_rows}
        kinds = {**lying, **{c: g.piece.kind for c in hand}}
        k.light.show(kinds, {y: 3.0 * f for y, f in flash.items()})
        lamps = hall.lights(t, self.size[0] / self.size[1])
        if kinds:                                    # what the stones throw onto the steps and the floor before them
            c = stones3d.average(list(kinds.values()))
            lamps.append(PointLight((0.0, 0.35, 1.7), tuple(255 * float(v) ** (1 / 2.2) for v in c / max(c.max(), 1e-3)), 0.03 * min(len(kinds), 90) * look.bright, 5.0, soft=0.8, haze=0.0, seen=True))
        for y, f in flash.items():
            lamps.append(PointLight((0.0, art3d.at_cell(0, y + L.HIDDEN)[1], 0.7), (255, 240, 214), 5.0 * f, 7.0, soft=0.5, haze=0.6, seen=True))
        r.reflection_plane = 0.0
        r.dust, r.beams = look.haze, look.beams
        r.begin(cam, k.env, lights=lamps, time=t)
        r.backdrop = k.outside
        r.stain = k.light.stain
        hall.draw(r, t)
        k.glass.draw(r)
        places: dict = {}
        for (c, y), kind in lying.items():
            places.setdefault(kind, []).append((*art3d.at_cell(c, y + L.HIDDEN), 0.0))
        k.stones.draw(r, places)
        if hand:
            at = [(*art3d.at_cell(c, y + L.HIDDEN), 0.022) for c, y in hand if y >= 0]
            k.stones.draw(r, {g.piece.kind: at}, k.stones.gold)
            k.stones.draw_pins(r, at)
            k.stones.draw_ghost(r, g.piece.kind, [(*art3d.at_cell(c, y + L.HIDDEN), -0.02) for c, y in ghost if y >= 0])
        for kind, body in k.stones.body.items():         # (a full row's stones are lit up by what they hold)
            body.glow = stones3d.shine(look, kind) + 0.25 * max(flash.values(), default=0.0)
        for kind, x, y, size, ready in self._waiting():
            shape = [(cx, cy) for cx, cy in L.Piece(kind, 0, 0, 0).cells()]
            mx, my = (min(c[i] for c in shape) + max(c[i] for c in shape) for i in (0, 1))
            at = [(x + (cx - mx / 2) * size, y - (cy - my / 2) * size, 0.0, size) for cx, cy in shape]
            k.stones.draw(r, {kind: at}, k.stones.gold if ready else stones3d.LEAD)
            k.stones.draw_pins(r, [p[:3] for p in at], k.stones.gold if ready else stones3d.LEAD, size)
        for y, f in flash.items():
            self._flare(y, f)

    def _flare(self, row: int, f: float) -> None:
        """A full row lets its light go."""
        if not hasattr(self, "_card"):
            self._card = mesh.Mesh(self.ctx, mesh.plane(1.0, 1.0, 1).transformed(m3.rotate_x(math.pi / 2)))
            self._white = Material("a row's light", base_color=(0, 0, 0), emissive=(255, 238, 204), emissive_strength=0.85, alpha_mode="add", casts_shadow=False, double_sided=True)
        _x, y = art3d.at_cell(0, row + L.HIDDEN)
        self.r.draw(self._card, self._white, m3.translate(0, y, 0.06) @ m3.scale((art3d.SIDE * 2, art3d.CELL * 0.96, 1.0)), (f, f, f, 1.0))

    def draw(self):
        r, cam = self.r, self._camera()
        if self.line_up:
            self._stage(cam)
        else:
            self._compose(cam)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud(cam)

    def _stage(self, cam) -> None:
        """The seven kinds side by side, each with its empty setting, on black stone."""
        r, k = self.r, self.k
        r.reflection_plane, r.dust, r.beams, r.stain = None, 0.0, 0.0, None
        lamps = [PointLight((x, 1.4, 2.2), (255, 236, 210), 5.0, 6.0, soft=0.2) for x in (-1.6, 0.4, 1.8)]
        r.begin(cam, k.env, lights=lamps, time=1.0)
        if not hasattr(self, "_back"):
            self._back = mesh.Mesh(self.ctx, mesh.box(8, 8, 0.1).transformed(m3.translate(0, 0, -0.11)))
            self._stone = Material("black", base_color=(9, 9, 14), roughness=0.5)
        r.draw(self._back, self._stone)
        for i, kind in enumerate(L.KINDS):
            x, s = (i - 3) * 0.285, 0.235
            k.stones.draw(r, {kind: [(x, 0.13, 0.0, s)]}, k.stones.gold)
            k.stones.draw_ghost(r, kind, [(x, -0.13, 0.0)], size=s)

    # ---------------------------------------------------------------- the interface, sketched
    def _hud(self, cam):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "_c"):
            self._c = Canvas(self.ctx)
        c, g = self._c, self.game
        w, h = self.size
        c.begin(self.window.screen, self.size, scale=1.0)
        per = h / (2 * math.tan(math.radians(cam.fov) / 2) * art3d.AWAY)        # pixels to a metre in the window
        soft = (*self.look.metal, 235)

        def put(text, x, y, size, tone=kit.TEXT, weight="semibold"):
            px, py = art3d.on_screen(cam, w / h, x, y, 0.0)
            c.text(text, px * w, py * h, size * per, tone, weight=weight, align="center")

        put("Hold", -art3d.LANCET, 5.02, 0.13, soft)
        put("Next", art3d.LANCET, 5.02, 0.13, soft)
        mins, secs = divmod(int(math.ceil(g.time_left)) if g.mode == "Ultra" else int(g.run_time) + 184, 60)
        rows = [("Score", f"{g.score:,}"), ("Level", str(g.level)), ("Lines", str(g.lines) if g.mode == "Ultra" else f"{g.lines} / {rules.MARATHON_GOAL}"), ("Time", f"{mins}:{secs:02d}")]
        for i, (name, value) in enumerate(rows):
            y = 3.62 - i * 0.72
            put(name, -art3d.LANCET, y, 0.115, soft)
            put(value, -art3d.LANCET, y - 0.25, 0.23 if len(value) < 9 else 0.19, kit.TEXT, "bold")
        if g.state == "clear" and g.banner:
            put(g.banner[0], 0.0, 4.10, 0.34, kit.TEXT, "bold")
            put(g.banner[1], 0.0, 3.80, 0.17, soft)
        c.end()


if __name__ == "__main__":
    run(Target)
