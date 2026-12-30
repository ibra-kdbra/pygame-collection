"""Play Blockfall's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/blockfall_shots.py                      # 1920x1080, into ./blockfall-shots
    python tools/blockfall_shots.py --size 2560x1440 --out shots
    python tools/blockfall_shots.py --headless           # offscreen (for checking the tool)
    python tools/blockfall_shots.py --only burn,change   # just these; the sheet uses what is already in OUT

The game is the real one, played by somebody who knows how: before the first piece, a run in each of the six halls, a piece that is
turned, one that is dropped, four rows that let their light go, the light of noon running over the Library, a window that is nearly
full, one that goes dark, the buttons for a touch screen, and the results. In a window it draws two seconds of each and prints the
frame rate. Uses a fresh save folder inside OUT, so your own progress is never touched.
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
    args = p.parse_args(argv)
    size = tuple(int(v) for v in args.size.lower().split("x"))
    only = [n.strip() for n in args.only.split(",") if n.strip()] if args.only else NAMES
    unknown = set(only) - set(NAMES)
    if unknown:
        p.error(f"no such moment: {', '.join(sorted(unknown))} (there are {', '.join(NAMES)})")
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
        pygame.image.save(pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB"), str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in NAMES]
    if all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / "blockfall.png")
        print(f"sheet: {out / 'blockfall.png'}")
    return 0


class Stager:
    """Brings a run up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, mode: str = "Marathon", lines: int = 0, pieces: int = 0, score: int = 0, seconds: float = 0.0, seed: int = 28, tall: int = 0, quads: bool = False,
              device: str = "keyboard") -> None:
        """A run in which so many ``pieces`` lie, or as many as make the stack so many rows ``tall``, and the count stands at ``lines``.
        ``quads``: on until four rows are full but for one piece, which is in hand."""
        from arcadium.games.blockfall import logic as L

        self.fps = None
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
        g.lines, g.level, g.score, g.run_time = lines, 1 + lines // 10, score, seconds
        g.combo, g.b2b, g.banner, g.level_pop, g.hold_pop = -1, False, None, 0.0, 0.0
        g.lock_flash, g.row_anim = [], 1.0
        v = g.view
        v.here = v.where()
        v.kit.want(v.here)
        while not v.kit.get_ready(v.here, 0.01):
            time.sleep(0.005)
        v.hud.score, v.hud.then = float(score), None
        if g.started:
            v.hud.ready_a, v.hud.t = 0.0, 1.0
        v.hud.touch_a = 0.0
        v.clock, v.sight.queue = 9.0, 0.0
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

    def results(self) -> None:
        self.begin("Ultra", lines=51, pieces=33, score=88400, seed=14)
        g = self.g
        g.time_left, g.level, g.best_combo, g.quads = 0.05, 6, 4, 5
        while self.app.top is g:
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
