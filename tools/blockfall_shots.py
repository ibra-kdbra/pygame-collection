"""Play Blockfall's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/blockfall_shots.py                      # 1920x1080, into ./blockfall-shots
    python tools/blockfall_shots.py --size 2560x1440 --out shots
    python tools/blockfall_shots.py --headless           # offscreen (for checking the tool)
    python tools/blockfall_shots.py --only burn,change   # just these; the sheet uses what is already in OUT
    python tools/blockfall_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/blockfall_shots.py --interface          # and the interface's (interface.png)
    python tools/blockfall_shots.py --cover --headless --size 2560x1440    # remake the launcher's picture

The game is the real one, played by somebody who knows how: before the first piece, a run in each of the six halls, a piece that is
turned, one that is dropped, four rows that let their light go, the light of noon running over the Library, a window that is nearly
full, one that goes dark, the buttons for a touch screen, and the results. ``--feel`` stages what weight and light do at the window,
and who comes by in the halls, seen from closer by on the sheet. ``--interface`` stages what is told before the first piece, while the
stones fall and at the end. ``--cover`` renders the launcher's picture of the game, without the interface. In a window it draws two
seconds of each and prints the frame rate. Uses a fresh save folder inside OUT, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NAMES = ("ready", "dawn", "turn", "drop", "burn", "change", "noon", "dusk", "aurora", "stars", "eclipse", "last", "full", "dark", "touch", "results")
FEEL = ("blow", "twist", "four", "combo", "level", "back", "robin", "orange", "train", "sled", "comet", "hawk")
INTERFACE = ("first", "later", "fingers", "hint", "quad", "better", "plates", "lead", "ten", "lost", "won", "sunlight")
STEP = 1 / 60


def best_place(grid, kind: str, well: bool = True, rng=None):
    """Where somebody who knows the game would put this piece: (turn, x). ``well``: the right column stays open for a long one.
    With ``rng`` it is somebody clumsy."""
    from arcadium.games.blockfall import logic as L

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


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="blockfall-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--only", help="which moments, separated by commas (all of them)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage what the interface tells (interface.png)")
    p.add_argument("--cover", action="store_true", help="render the launcher's picture of the game into arcadium/assets/covers")
    args = p.parse_args(argv)
    names, sheet = ((("cover",), None) if args.cover else (FEEL, "feel.png") if args.feel else
                    (INTERFACE, "interface.png") if args.interface else (NAMES, "blockfall.png"))
    size = tuple(int(v) for v in args.size.lower().split("x"))
    only = [n.strip() for n in args.only.split(",") if n.strip()] if args.only else names
    unknown = set(only) - set(names)
    if unknown:
        p.error(f"no such moment: {', '.join(sorted(unknown))} (there are {', '.join(names)})")
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    os.environ["ARCADIUM_SAVE_DIR"] = str(out / "save")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"

    import pygame

    from arcadium.app import App
    from arcadium.games.base import by_id

    app = App(headless=args.headless, audio=False, engine=True, window_size=size)
    if app.engine is None:
        print("The engine window needs OpenGL 4.3.")
        return 1
    app.engine.set_quality("high")          # the pictures show the game at its best, whatever draws them and whatever is set
    app.storage.game("blockfall")["seen_help"] = True
    stage = Stager(app, by_id("blockfall"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        getattr(stage, name)()
        img = app.engine.read()
        path = out / f"{name}.png"
        whole = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        if args.cover:
            from arcadium.gfx import covers

            path, whole = covers.path("blockfall"), pygame.transform.smoothscale(whole, (960, 540))
        pygame.image.save(whole, str(path))
        if args.feel:
            (x, y), k = stage.at, stage.close
            w, h = whole.get_size()
            near = pygame.Rect(0, 0, round(w * k), round(h * k))
            near.center = round(x * w), round(y * h)
            pygame.image.save(whole.subsurface(near.clamp(whole.get_rect())), str(out / f"{name}-near.png"))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / (f"{n}-near.png" if args.feel else f"{n}.png") for n in names]
    if sheet and all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / sheet)
        print(f"sheet: {out / sheet}")
    return 0


class Stager:
    """Brings a run up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None
        self.at, self.close = (0.5, 0.5), 0.62                       # what the feel sheet looks closer at, and at how much of the picture

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, mode: str = "Marathon", lines: int = 0, pieces: int = 0, score: int = 0, seconds: float = 0.0, seed: int = 28, tall: int = 0, quads: bool = False,
              device: str = "keyboard", kept: dict | None = None, best: int | None = None) -> None:
        """A run in which so many ``pieces`` lie, or as many as make the stack so many rows ``tall``, and the count stands at ``lines``.
        ``quads``: on until four rows are full but for one piece, which is in hand. ``kept``: what the save file says about runs in this
        mode (somebody's fifth one, if nothing is said), and ``best`` the best score."""
        from arcadium.games.blockfall import logic as L

        self.fps = None
        entry = self.app.storage.game(self.info.id)
        entry.pop(f"best:{mode}", None)
        if best is not None:
            entry[f"best:{mode}"] = best
        entry["data"] = {"tips": dict.fromkeys(("hand", "drop", "hold", "four", "back", "twist"), 9),
                         **{k: {"seconds" if k == "fast" else mode: v} for k, v in {"runs": 5, **(kept or {})}.items()}}
        self.app.launch(self.info, mode)
        g = self.g = self.app.current_game
        g.bag = L.Bag(random.Random(seed))                           # (the same pieces every time)
        g._spawn()
        g.input.release_all()
        g.input.last_device = device
        while not g.view.loaded:
            g.view.loaded = g.view.kit.get_ready(g.view.here, 0.01)
            time.sleep(0.005)
        rng = random.Random(seed) if tall else None
        g.started = pieces > 0 or tall > 0 or quads
        tell, g._tell = g._tell, lambda *_a, **_k: True              # (what it took to get here is not shown)
        for i in range(400):
            if tall and any(any(row) for row in g.grid[:22 - tall]) or not (tall or quads) and i >= pieces:
                break
            if i == 7:
                g._hold()
            rot, x = best_place(g.grid, g.piece.kind, not tall, rng)
            g.piece.rot, g.piece.x = rot, x
            g._refresh_ghost()
            if quads and i >= pieces and self._would_fill(g) == 4:
                break
            g._hard_drop()
            if g.state == "clear":
                g.lines = min(g.lines, 9)                            # (a run that ends by itself is not what is wanted here)
                g._finish_clear()
        g._tell = tell
        g.over, g._results, g.state, g.over_t, g.beaten = False, None, "play", 0.0, False        # (a stack this tall may have been the end of it)
        g.drops, g.holds, g.backs, g.hint, g.clears = max(g.pieces, 1), 1, 3, "", []
        g.lines, g.level, g.score, g.run_time = lines, 1 + lines // 10, score, seconds
        g.combo, g.b2b, g.banner, g.level_pop, g.hold_pop = -1, False, None, 0.0, 0.0
        g.lock_flash, g.row_anim = [], 1.0
        v = g.view
        v.here = v.where()
        v.kit.want(v.here)
        while not v.kit.get_ready(v.here, 0.01):
            time.sleep(0.005)
        v.hud.score, v.hud.then = float(score), []
        if g.started:
            v.hud.ready_a, v.hud.t = 0.0, 1.0
        v.hud.touch_a = 0.0
        v.clock, v.sight.queue = 9.0, 0.0
        v.sight.life.enter(v.here)
        v.sight.life.time = 9.0
        g._far_t = math.inf                                          # (nobody comes by who isn't asked to)
        self.app.engine._fade = 0.0
        if g.started and g.piece is not None:
            rot, x = best_place(g.grid, g.piece.kind, not tall)
            g.piece.rot, g.piece.x = rot, x
            g._refresh_ghost()

    @staticmethod
    def _would_fill(g) -> int:
        full = [list(r) for r in g.grid]
        for c, y in g.piece.cells(y=g.ghost_y):
            full[y][c] = 1
        return sum(all(row) for row in full)

    def down_to(self, row: int) -> None:
        """The piece in hand has come down so far, or a little less if it would lie there."""
        g = self.g
        g.piece.y = max(g.piece.y, min(row, g.ghost_y - 2))
        g._refresh_ghost()

    def run(self, seconds: float) -> None:
        """Play on (without rendering the 3D scene, when there is no window)."""
        g = self.g
        if self.headless:                    # (but for the last frame of a hall that is about to be left: it is seen for a while yet)
            shoot = g.view.shoot
            g.view.shoot = lambda gfx: shoot(gfx) if g.view.where() != g.view.here else None
        for _ in range(max(1, round(seconds / STEP))):
            self.app.step(1, STEP)
        g.view.__dict__.pop("shoot", None)

    def shown(self) -> None:
        """A last frame for the picture, without the trophy notices a fresh save would show."""
        if not self.headless:
            t0 = time.perf_counter()
            for _ in range(120):
                self.app.draw()
            self.fps = 120 / (time.perf_counter() - t0)
        self.app.toasts.items.clear()
        self.app.step(1, 1 / 480)

    def press(self, key: int) -> None:
        import pygame

        for kind in (pygame.KEYDOWN, pygame.KEYUP):
            pygame.event.post(pygame.event.Event(kind, key=key, mod=0, unicode="", scancode=0))

    # ------------------------------------------------------------------ the moments
    def ready(self) -> None:
        self.begin()
        self.run(1.0)
        self.shown()

    def _hall(self, row: int, **how) -> None:
        self.begin(**how)
        self.down_to(row)
        self.run(0.4)
        self.shown()

    def dawn(self) -> None:
        self._hall(7, lines=17, pieces=16, score=18450, seconds=201)

    def noon(self) -> None:
        self._hall(6, lines=44, pieces=36, score=61200, seconds=468, seed=8)

    def dusk(self) -> None:
        self._hall(7, lines=71, pieces=20, score=128940, seconds=702, seed=6)

    def aurora(self) -> None:
        self._hall(6, lines=103, pieces=25, score=214300, seconds=930, seed=40)

    def stars(self) -> None:
        self._hall(8, lines=137, pieces=34, score=342780, seconds=1144, seed=16)

    def eclipse(self) -> None:
        self.begin("Ultra", lines=22, pieces=24, score=27600, seed=33)
        self.g.time_left = 71.0
        self.down_to(7)
        self.run(0.4)
        self.shown()

    def last(self) -> None:
        """Ultra's last seconds: the sand has nearly run, and the sun comes back."""
        self.begin("Ultra", lines=51, pieces=33, score=88400, seed=14)
        self.g.time_left = 3.4
        self.down_to(8)
        self.run(0.4)
        self.shown()

    def turn(self) -> None:
        """Half-way through a turn."""
        import pygame

        self.begin(lines=17, pieces=19, score=18900, seconds=208)
        self.down_to(8)
        self.run(0.1)
        self.press(pygame.K_UP)
        self.run(0.045)
        self.shown()

    def drop(self) -> None:
        import pygame

        self.begin(lines=23, pieces=22, score=24600, seconds=260, seed=9)
        self.down_to(4)
        self.run(0.1)
        self.press(pygame.K_SPACE)
        self.run(0.05)
        self.shown()

    def _burn(self, lines: int, after: float, seed: int) -> None:
        import pygame

        self.begin(lines=lines, pieces=12, score=31900, seconds=312, seed=seed, quads=True)
        self.run(0.1)
        self.press(pygame.K_SPACE)
        while self.g.state != "clear":
            self.run(STEP)
        self.run(after)
        self.shown()

    def burn(self) -> None:
        """Four rows at once let their light go."""
        self._burn(16, 0.18, 34)

    def change(self) -> None:
        """The thirtieth line: the light of noon has run over the window and is on its way through the hall."""
        self._burn(27, 0.80, 7)

    def full(self) -> None:
        self.begin(lines=142, tall=16, score=361250, seconds=1190, seed=3)
        self.down_to(2)
        self.run(0.3)
        self.shown()

    def dark(self) -> None:
        """The window is full, and goes dark from below."""
        self.begin(lines=66, tall=20, score=118300, seconds=640, seed=5)
        g = self.g
        g._die()
        self.run(0.42)
        self.shown()

    def touch(self) -> None:
        """The buttons for a finger, which holds one of them."""
        self.begin(lines=8, pieces=13, score=7650, seconds=84, seed=21, device="touch")
        self.down_to(7)
        g = self.g
        g.view.hud.layout()
        at = tuple(g.view.hud.buttons["right"].center)
        g.input.touches[1] = at
        g.fingers[1], g.holding[1] = at, "right"
        self.run(0.4)
        self.shown()
        g.input.touches.clear()

    # ------------------------------------------------------------------ what the interface tells
    def _before(self, mode: str, device: str, **how) -> None:
        self.begin(mode, device=device, **how)
        self.g.view.hud.t = 0.0
        self.run(1.86)
        self.shown()

    def first(self) -> None:
        """Somebody's first run."""
        self._before("Marathon", "keyboard", kept={"runs": 0})

    def later(self) -> None:
        """Somebody who has been here before, and has something to beat."""
        self._before("Marathon", "gamepad", kept={"lines": 112, "fast": 0}, best=214300)

    def fingers(self) -> None:
        """Ultra, with a finger."""
        self._before("Ultra", "touch", kept={"runs": 1}, best=8200)

    def hint(self) -> None:
        """One thing worth knowing, when there is nothing else to say."""
        self.begin(lines=17, pieces=16, score=6450, seconds=201, best=18450)
        self.down_to(7)
        g = self.g
        g.holds, g.hint_t = 0, 0.2
        self.app.storage.game_data(self.info.id)["tips"].clear()
        self.run(0.8)
        self.shown()

    def quad(self) -> None:
        """Four rows at once, said as loud as they are worth, and the points under the score."""
        self._burn(76, 0.30, 34)

    def better(self) -> None:
        """More points than ever."""
        self.begin(lines=103, pieces=25, score=214290, seconds=930, seed=40, best=214300)
        self.down_to(6)
        self.g.score += 40
        self.run(0.9)
        self.shown()

    def plates(self) -> None:
        """One full row after the other, and after the last four another four would count half as much again."""
        self.begin(lines=52, pieces=26, score=88200, seconds=520, seed=8, best=214300)
        self.down_to(6)
        self.g.combo, self.g.b2b = 3, True
        self.run(0.5)
        self.shown()

    def lead(self) -> None:
        """A finger leads the piece, wherever it is, and the buttons keep quiet."""
        self.begin(lines=8, pieces=13, score=7650, seconds=84, seed=21, device="touch", best=18450)
        self.down_to(7)
        g = self.g
        g.led = True
        self.run(0.8)
        g._tell("hand", at=(1500.0, 420.0))
        self.run(0.12)
        self.shown()

    def ten(self) -> None:
        """The last ten lines of a day."""
        import pygame

        self.begin(lines=136, pieces=12, score=305400, seconds=1100, seed=34, quads=True, best=361250)
        self.run(0.1)
        self.press(pygame.K_SPACE)
        while self.g.state != "clear":
            self.run(STEP)
        self.run(2.3)
        self.shown()

    def _history(self, lines: int, seconds: float, seed: int, fours: float) -> None:
        """The rows that went in a run up to here. ``fours``: how often they went four at a time."""
        from arcadium.games.blockfall import story

        g, rng = self.g, random.Random(seed)
        g.clears, n = [], 0
        while n < lines:
            rows = min(lines - n, 4 if rng.random() < fours else rng.choice((1, 1, 1, 2, 2, 3)))
            spin = rows == 2 and rng.random() < 0.3
            g.clears.append(story.Clear(seconds * (n + rows) / lines * (0.97 + 0.02 * rng.random()), rows, spin, story.hour_of(n)))
            n += rows
        g.quads, g.twists, g.best_combo = sum(c.rows == 4 for c in g.clears), sum(c.spin for c in g.clears), 4
        g.pieces = int(lines * 2.6)

    def _told(self) -> None:
        """Until all of it can be read, and what to press."""
        g = self.g
        while g.over_t < 3.6:
            self.run(STEP)
        self.shown()

    def lost(self) -> None:
        """The window was full, in the third hall."""
        self.begin(lines=71, tall=20, score=118300, seconds=640, seed=5, kept={"lines": 58}, best=96400)
        self._history(71, 640.0, 3, 0.18)
        self.g._die()
        self._told()

    def won(self) -> None:
        """From dawn to the stars."""
        import pygame

        self.begin(lines=146, pieces=12, score=361250, seconds=1190, seed=34, quads=True, kept={"lines": 150, "fast": 1263}, best=342780)
        self._history(146, 1190.0, 6, 0.5)
        self.run(0.1)
        self.press(pygame.K_SPACE)
        while not self.g.over:
            self.run(STEP)
        self._told()

    def sunlight(self) -> None:
        """Ultra is over, and the sun is back."""
        self.begin("Ultra", lines=51, pieces=33, score=88400, seed=14, kept={"lines": 47}, best=91200, device="touch")
        self._history(51, 118.0, 8, 0.35)
        self.g.time_left, self.g.run_time = 0.02, 119.98
        self.run(0.1)
        self._told()

    def cover(self) -> None:
        """Dusk at the Station: a long one has just come down, and four rows catch light. From closer by than one ever sits, and with
        the light a little up: it is a small picture among many."""
        from dataclasses import replace

        import pygame

        from arcadium.engine.renderer3d import Camera
        from arcadium.games.blockfall import art3d

        self.begin(lines=71, pieces=26, score=128940, seconds=702, seed=34, quads=True)
        view = self.g.view
        view.show_hud = False
        self.run(0.1)
        self.press(pygame.K_SPACE)
        while self.g.state != "clear":
            self.run(STEP)
        self.run(0.045)
        make, look = art3d.camera, art3d.LOOKS["dusk"]
        art3d.LOOKS["dusk"] = replace(look, post={**look.post, "exposure": 1.45 * look.post.get("exposure", 1.0), "vignette": 0.25})
        art3d.camera = lambda aspect=16 / 9, sway=(0.0, 0.0): Camera(position=(2.4, 0.75, 5.0), target=(0.05, 2.0, 0.0), fov=47.0, near=0.2, far=400.0)
        try:
            self.shown()
        finally:
            art3d.camera, art3d.LOOKS["dusk"] = make, look

    # ------------------------------------------------------------------ the feel of it
    def blow(self) -> None:
        """A piece from high up has just landed, and the stones around it know."""
        import pygame

        self.at, self.close = (0.5, 0.55), 0.62
        self.begin(lines=23, pieces=30, score=24600, seconds=260, seed=9)
        self.down_to(2)
        self.run(0.1)
        self.press(pygame.K_SPACE)
        self.run(0.034)
        self.shown()

    def twist(self) -> None:
        """An amethyst is turned into a place that nothing could have dropped into, and two rows let go."""
        import pygame

        from arcadium.games.blockfall import logic as L

        self.at, self.close = (0.5, 0.66), 0.50
        self.begin(lines=134, pieces=18, score=305400, seconds=1100, seed=12)
        g, low = self.g, L.ROWS - 1
        rng = random.Random(4)
        for y in range(L.ROWS):
            g.grid[y] = [rng.randint(1, 7) if y >= low - 1 and not (c == 4 or y == low - 1 and c in (3, 5)) or (c, y) in ((3, low - 2), (2, low - 2), (8, low - 2), (9, low - 2)) else 0 for c in range(L.COLS)]
        g.piece = L.Piece("T", 1, 3, low - 2)
        g._refresh_ghost()
        self.run(0.1)
        self.press(pygame.K_UP)
        self.run(0.12)
        self.press(pygame.K_SPACE)
        self.run(0.12)
        self.shown()

    def four(self) -> None:
        """Four rows at once: more light than the hall is used to."""
        self.at, self.close = (0.5, 0.5), 1.0
        self._burn(76, 0.26, 34)

    def combo(self) -> None:
        """One full row after the other: the frame gets hot."""
        import pygame

        self.at, self.close = (0.5, 0.60), 0.62
        self.begin(lines=112, pieces=12, score=231900, seconds=905, seed=7, quads=True)
        g = self.g
        g.combo = 5
        self.run(0.6)
        self.press(pygame.K_SPACE)
        while g.state != "clear":
            self.run(STEP)
        self.run(0.40)
        self.shown()

    def level(self) -> None:
        """Another level: light goes up the frame."""
        self.at, self.close = (0.5, 0.5), 0.80
        self.begin(lines=50, pieces=26, score=88200, seconds=520, seed=8)
        self.down_to(5)
        self.run(0.1)
        self.g._tell("level")
        self.run(0.36)
        self.shown()

    def back(self) -> None:
        """Ultra is over, and the sun is back."""
        self.at, self.close = (0.5, 0.5), 1.0
        self.begin("Ultra", lines=51, pieces=33, score=88400, seed=14)
        self.down_to(8)
        self.g.time_left = 0.02
        self.run(0.75)
        self.shown()

    def _guest(self, what: str, pan: float, after: float, at: tuple, close: float, **how) -> None:
        """Somebody comes by, so many seconds ago."""
        self.at, self.close = at, close
        ultra = how.pop("ultra", False)
        self.begin("Ultra" if ultra else "Marathon", **how)
        if ultra:
            self.g.time_left = 64.0
        life = self.g.view.sight.life
        self.g._tell("heard", what=what, pan=pan)
        for _ in range(round((after - 0.2) / STEP)):
            life.update(STEP)
        self.down_to(7)
        self.run(0.2)
        self.shown()

    def robin(self) -> None:
        self._guest("bf_robin", 0.6, 2.1, (0.80, 0.70), 0.40, lines=17, pieces=16, score=18450, seconds=201)

    def orange(self) -> None:
        self._guest("bf_orange", -0.6, 1.44, (0.27, 0.80), 0.40, lines=44, pieces=36, score=61200, seconds=468, seed=8)

    def train(self) -> None:
        self._guest("bf_train", -0.6, 2.2, (0.20, 0.50), 0.40, lines=71, pieces=20, score=128940, seconds=702, seed=6)

    def sled(self) -> None:
        self._guest("bf_sled", 0.6, 3.0, (0.80, 0.60), 0.40, lines=103, pieces=25, score=214300, seconds=930, seed=40)

    def comet(self) -> None:
        self._guest("bf_comet", 0.6, 0.7, (0.80, 0.50), 0.40, lines=137, pieces=34, score=342780, seconds=1144, seed=16)

    def hawk(self) -> None:
        self._guest("bf_hawk", -0.6, 3.6, (0.20, 0.45), 0.40, ultra=True, lines=22, pieces=24, score=27600, seed=33)

    def results(self) -> None:
        self.begin("Ultra", lines=51, pieces=33, score=88400, seed=14)
        g = self.g
        g.time_left, g.level, g.best_combo, g.quads = 0.05, 6, 4, 5
        while self.app.top is g:
            g._results_delay = min(g._results_delay, 1.4)       # (how the run went is in the sheet of the interface)
            self.run(STEP)
        while not self.app.top.covers_below:                # drawn: the results blur what is behind them until they are open
            self.app.step(1, 1 / 30)
        self.app.step(50, 1 / 30)
        self.app.toasts.items.clear()
        self.app.step(2)


def _sheet(pygame, shots, path, cols: int = 4) -> None:
    w, h = 960, 540
    rows = math.ceil(len(shots) / cols)
    sheet = pygame.Surface((w * cols, h * rows))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w, h)), ((i % cols) * w, (i // cols) * h))
    pygame.image.save(sheet, str(path))


if __name__ == "__main__":
    raise SystemExit(main())
