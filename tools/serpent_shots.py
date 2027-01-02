"""Play Serpent's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/serpent_shots.py                      # 1920x1080, into ./serpent-shots
    python tools/serpent_shots.py --size 2560x1440 --out shots
    python tools/serpent_shots.py --headless           # offscreen (for checking the tool)
    python tools/serpent_shots.py --only bite,shift    # just these; the sheet uses what is already in OUT
    python tools/serpent_shots.py --feel               # the Feel phase's moments instead, seen from closer by (feel.png)
    python tools/serpent_shots.py --interface          # the Interface phase's moments (interface.png)
    python tools/serpent_shots.py --playtest           # what the Playtest changed (playtest.png)

The game is the real one, played by somebody who knows how: before the first step, on the way to a fruit, a bite, a golden fruit and a
snail, an old serpent of more than sixty cells, the water with its open edges, the Night House before, while and after its pots change,
a blow, the leaves that a serpent turns into, and the results. ``--feel`` stages how it bites, hisses and runs into something, what that
leaves on the floor, and who else is in the three houses. ``--interface`` stages what is said before, during and after a run. In a window it draws two seconds of each
and prints the frame rate. Uses a fresh save folder inside OUT, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NAMES = ("ready", "way", "bite", "gold", "old", "wall", "leaves", "results", "swim", "through", "slow", "knot", "night", "shift", "risen", "pot")
FEEL = ("mouth", "gulp", "hiss", "stains", "bird", "gecko", "splash", "fish", "dragonfly", "crumbs", "fireflies", "blow")
INTERFACE = ("comes", "begin", "ring", "star", "warn", "top", "edge", "shut", "record")
PLAYTEST = ("waits", "sinks", "last")
STEP = 1 / 60
WAYS = ((1, 0), (0, 1), (-1, 0), (0, -1))


def find(g):
    """Where somebody who knows the game would go: the first step of the shortest way to something to eat, unless there is too little
    room behind it; then wherever there is most. None if there is no way on."""
    from arcadium.games.serpent.layouts import COLS, ROWS

    wall = set(g.body[:-1]) | set(g.obstacles) | set(g.incoming or ())
    goals = {i.pos for i in g.items}

    def beside(c):
        for d in WAYS:
            x, y = c[0] + d[0], c[1] + d[1]
            if g.wrap:
                x, y = x % COLS, y % ROWS
            if 0 <= x < COLS and 0 <= y < ROWS and (x, y) not in wall:
                yield d, (x, y)

    def room(c) -> int:
        seen, todo = {c}, [c]
        while todo and len(seen) < len(g.body) + 4:
            for _d, n in beside(todo.pop()):
                if n not in seen:
                    seen.add(n)
                    todo.append(n)
        return len(seen)

    first = [(d, n) for d, n in beside(g.body[0]) if d != (-g.dir[0], -g.dir[1])]
    if not first:
        return None
    rooms = {d: room(n) for d, n in first}
    todo, seen = deque(first), {n for _d, n in first} | {g.body[0]}
    while todo:
        d, c = todo.popleft()
        if c in goals and rooms[d] > len(g.body):
            return d
        for _d, n in beside(c):
            if n not in seen:
                seen.add(n)
                todo.append((d, n))
    return max(rooms, key=lambda d: (rooms[d], d == g.dir))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="serpent-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--only", help="which moments, separated by commas (all of them)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage the Interface phase's moments (interface.png)")
    p.add_argument("--playtest", action="store_true", help="stage what the Playtest changed (playtest.png)")
    args = p.parse_args(argv)
    names, sheet = (PLAYTEST, "playtest.png") if args.playtest else (FEEL, "feel.png") if args.feel else (INTERFACE, "interface.png") if args.interface else (NAMES, "serpent.png")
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
    app.storage.game("serpent")["seen_help"] = True
    stage = Stager(app, by_id("serpent"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        getattr(stage, {"begin": "begin_"}.get(name, name))()
        img = app.engine.read()
        path = out / f"{name}.png"
        whole = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        pygame.image.save(whole, str(path))
        if args.feel:
            (x, y), k = stage.at, stage.close
            w, h = whole.get_size()
            near = pygame.Rect(0, 0, round(w * k), round(h * k))
            near.center = round(x * w), round(y * h)
            pygame.image.save(whole.subsurface(near.clamp(whole.get_rect())), str(out / f"{name}-near.png"))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / (f"{n}-near.png" if args.feel else f"{n}.png") for n in names]
    if all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / sheet)
        print(f"sheet: {out / sheet}")
    return 0


class Stager:
    """Brings a run up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None
        self.at, self.close = (0.5, 0.5), 0.3        # what the feel sheet looks closer at, and at how much of the picture

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, mode: str = "Classic", eaten: int = 0, seed: int = 1, started: bool = True) -> None:
        """A run in which so many fruits are eaten already, every one of them really."""
        app = self.app
        app.launch(self.info, mode, replace=app.current_game is not None)
        g = self.g = app.current_game
        v = g.view
        while not v.loaded:
            v.loaded = v.kit.get_ready(v.key, 0.01)
            time.sleep(0.002)
        app.engine._fade = 0.0
        if not started:
            return
        for luck in range(seed, seed + 40):             # (somebody who loses on the way begins again)
            g.dice, g.fallen = luck, 0
            g.items.clear()
            g._spawn_apple()
            g._begin((1, 0))
            if self._eat(eaten):
                break
            app.launch(self.info, mode, replace=True)
            g = self.g = app.current_game
            g.view.loaded = True
            app.engine._fade = 0.0
        v = g.view
        v.sight.fx.clear()
        v.sight.time = v.clock = 9.0
        v.hud.words.clear()
        g.place.update = lambda *_a: None               # (nobody comes by who isn't asked to)

    def _eat(self, much: int) -> bool:
        g = self.g
        while g.eaten < much and not g.dying:
            self._steer()
            g.update(STEP * 1.5)
            g.view.sight.step(g, STEP * 1.5)
        return not g.dying

    def _steer(self) -> None:
        g = self.g
        if not g.queue and g.acc > 0.3 * g.interval():
            d = find(g)
            if d and d != g.dir:
                g._queue_dir(d)

    def run(self, seconds: float, steer: bool = True) -> None:
        """Play on (without rendering the 3D scene, when there is no window)."""
        self.until(lambda: False, seconds, steer)

    def until(self, what, seconds: float = 30.0, steer: bool = True) -> bool:
        g = self.g
        if self.headless:
            g.view.shoot = lambda _gfx: None
        for _ in range(max(1, round(seconds / STEP))):
            if what():
                break
            if steer:
                self._steer()
            self.app.step(1, STEP)
        g.view.__dict__.pop("shoot", None)
        return what()

    def shown(self) -> None:
        """A last frame for the picture, without the trophy notices a fresh save would show."""
        if not self.headless:
            t0 = time.perf_counter()
            for _ in range(120):
                self.app.draw()
            self.fps = 120 / (time.perf_counter() - t0)
        self.app.toasts.items.clear()
        self.app.step(1, 1 / 480)

    def drop(self, kind: str, ahead: int = 6) -> None:
        """Something to eat falls so many cells away, where there is room."""
        from arcadium.games.serpent import game as rules

        g = self.g
        x, y = g.body[0]
        free = [(abs(abs(c - x) + abs(r - y) - ahead), c, r) for c in range(2, rules.COLS - 2) for r in range(2, rules.ROWS - 2) if (c, r) not in g._occupied()]
        g.items.append(rules.Item(kind, min(free)[1:], {rules.GOLD: 8.0, rules.SLOW: 10.0}.get(kind)))

    def look(self, col: float, row: float, close: float) -> None:
        """What the feel sheet shows from closer by: a place on the floor, and how much of the picture round it."""
        v = self.g.view
        x, y = v.screen(col, row, 0.1)
        self.at, self.close = (x / v.ui_size[0], y / v.ui_size[1]), close

    def straight(self, mode: str, head: tuple, way: tuple, cells: int, *items, eaten: int = 20) -> None:
        """A serpent that lies in a straight line, and what lies before it."""
        from arcadium.games.serpent import game as rules

        self.begin(mode, eaten=2, seed=3)
        g = self.g
        g.body, g.dir = [(head[0] - way[0] * i, head[1] - way[1] * i) for i in range(cells)], way
        g.h_old, g.t_old, g.head_angle, g.acc = g.body[1], g.body[-1], math.atan2(way[1], way[0]), 0.0
        g.left.clear()
        g.queue.clear()
        g.eaten, g.grow, g.streak, g.streak_t, g.score = eaten, 0, 3, 4.0, 880
        g.obstacles, g.incoming = frozenset(), None
        g.items = [rules.Item(kind, pos, {rules.GOLD: 8.0, rules.SLOW: 10.0}.get(kind)) for kind, pos in items]
        for it in g.items:
            it.age, it.born = 2.0, None
        g.view.sight.eaten.clear()

    def eat_next(self, after: float) -> None:
        g = self.g
        was = g.eaten
        self.until(lambda: g.eaten > was)
        self.run(after)

    # ------------------------------------------------------------------ the Palm House
    def ready(self) -> None:
        self.begin(started=False)
        self.run(1.2, steer=False)
        self.shown()

    def way(self) -> None:
        self.begin(eaten=14, seed=3)
        self.run(0.8)
        self.shown()

    def bite(self) -> None:
        """Snapped up, with what it was worth."""
        self.begin(eaten=21, seed=5)
        self.g.streak, self.g.streak_t = 3, 4.0
        self.eat_next(0.10)
        self.shown()

    def gold(self) -> None:
        self.begin(eaten=26, seed=7)
        self.drop("gold", 5)
        self.run(0.45)
        self.shown()

    def old(self) -> None:
        self.begin(eaten=58, seed=11)
        self.run(0.6)
        self.shown()

    def _lose(self, mode: str, eaten: int, seed: int, after: float) -> None:
        self.begin(mode, eaten, seed)
        g = self.g
        self.until(lambda: g.dying, 12.0, steer=False)          # it goes straight on
        self.run(after, steer=False)
        self.shown()

    def wall(self) -> None:
        self._lose("Classic", 17, 13, 0.07)

    def leaves(self) -> None:
        self._lose("Classic", 24, 17, 0.95)

    def results(self) -> None:
        self._lose("Classic", 24, 17, 0.0)
        g = self.g
        while self.app.top is g:
            self.run(STEP, steer=False)
        while not self.app.top.covers_below:                    # drawn: the results blur what is behind them until they are open
            self.app.step(1, 1 / 30)
        self.app.step(50, 1 / 30)
        self.app.toasts.items.clear()
        self.app.step(2)

    # ------------------------------------------------------------------ the Lily House
    def swim(self) -> None:
        self.begin("Wrap", eaten=16, seed=19)
        self.run(0.5)
        self.shown()

    def through(self) -> None:
        """Out on the one side and in again on the other."""
        self.begin("Wrap", eaten=19, seed=23)
        g = self.g
        if g.dir[0] == 0:
            g._queue_dir((1, 0))
            self.until(lambda: g.dir[0] != 0, 2.0, steer=False)
        g.items = [i for i in g.items if i.pos[1] != g.body[0][1]]
        side = g.body[0][0]
        self.until(lambda: abs(g.body[0][0] - side) > 9 and g.body[0][0] != side and abs(g.body[0][0] - g.body[4][0]) > 9, 8.0, steer=False)
        self.shown()

    def slow(self) -> None:
        """A snail is eaten: everything is slow, and cooler."""
        self.begin("Wrap", eaten=22, seed=29)
        self.g.items.clear()
        self.drop("slow", 4)
        self.until(lambda: self.g.slow_t > 0)
        self.g._spawn_apple()
        self.run(0.5)
        self.shown()

    def knot(self) -> None:
        self.begin("Wrap", eaten=48, seed=31)
        self.run(0.6)
        self.shown()

    # ------------------------------------------------------------------ the Night House
    def night(self) -> None:
        self.begin("Maze", eaten=15, seed=37)
        self.until(lambda: self.g.incoming is None)
        self.run(0.7)
        self.shown()

    def _change(self, left: float) -> None:
        self.begin("Maze", eaten=19, seed=41)
        g = self.g
        self.until(lambda: g.incoming is not None and g.incoming_t < left)

    def shift(self) -> None:
        """The next pots come up, and frames show where."""
        self._change(0.7)
        self.shown()

    def risen(self) -> None:
        self._change(0.3)
        self.until(lambda: self.g.incoming is None)
        self.run(0.12)
        self.shown()

    def pot(self) -> None:
        self._lose("Maze", 22, 43, 0.6)

    # ------------------------------------------------------------------ what is said
    def _best(self, points: int | None, mode: str = "Classic") -> None:
        """The best run so far."""
        game = self.app.storage.game("serpent")
        game[self.app.storage._best_key(mode)] = points
        game.get("data", {}).pop("taught", None)

    def _end(self, mode: str, eaten: int, seed: int, best: int | None, after: float = 2.4) -> None:
        """A run, and the panel that tells it."""
        self._best(best, mode)
        self._lose(mode, eaten, seed, 0.0)
        g = self.g
        self.until(lambda: g.view.hud.opened > 0.0, 4.0, steer=False)
        self.run(after, steer=False)
        self.shown()

    def comes(self) -> None:
        """The serpent comes out from under the leaves."""
        self._best(2480)
        self.begin(started=False)
        self.run(0.34, steer=False)
        self.shown()

    def begin_(self) -> None:
        self._best(1630, "Maze")
        self.begin("Maze", started=False)
        self.run(2.0, steer=False)
        self.shown()

    def ring(self) -> None:
        """The first bite: what the ring round the next fruit is about."""
        self._best(None)
        self.begin(eaten=1, seed=3)
        self.run(0.7)
        self.shown()

    def star(self) -> None:
        self._best(2480)
        self.begin("Wrap", eaten=17, seed=19)
        g = self.g
        g.lesson = None
        self.drop("gold", 9)
        g.items.pop(-2) if g.items[-2].kind == "gold" else None
        g.lesson = ["gold", 4.5, g.items[-1].pos]
        self.run(0.8)
        self.shown()

    def warn(self) -> None:
        self._best(1630, "Maze")
        self._change(1.1)
        self.g.lesson = ["pots", 3.0, None]
        self.shown()

    def top(self) -> None:
        """Nothing gets faster any more, and it is the best run so far."""
        self._best(4100)
        self.begin(eaten=52, seed=11)
        self.g.lesson = None
        self.run(0.6)
        self.shown()

    def edge(self) -> None:
        self._end("Classic", 8, 17, 2480)

    def shut(self) -> None:
        """It has shut itself in."""
        from arcadium.games.serpent import game as rules

        self._best(9800, "Wrap")
        self.begin("Wrap", eaten=33, seed=31)
        g = self.g
        loop = [(13, 8), (13, 7), (14, 7), (15, 7), (16, 7), (16, 8), (16, 9), (16, 10), (15, 10), (14, 10), (13, 10), (12, 10), (11, 10), (11, 9), (11, 8), (11, 7), (11, 6), (12, 6), (13, 6)]
        g.body = [(12, 8), *loop, *((13 + i, 5) for i in range(len(g.body) - len(loop) - 1))][:len(loop) + 15]
        g.left.clear()
        g.queue.clear()
        g.dir, g.items, g.acc, g.grow = (-1, 0), [rules.Item("apple", (20, 12))], 0.0, 3
        self.until(lambda: g.dying, 3.0, steer=False)
        self.until(lambda: g.view.hud.opened > 0.0, 4.0, steer=False)
        self.run(2.4, steer=False)
        self.shown()

    def record(self) -> None:
        self._end("Maze", 31, 43, 1630)

    # ------------------------------------------------------------------ what the playtest changed
    def waits(self) -> None:
        """After a pause it waits until somebody steers."""
        self._best(2480)
        self.begin(eaten=17, seed=3)
        self.g.lesson = None
        self.run(0.5)
        self.g.resume()
        self.run(0.6, steer=False)
        self.shown()

    def sinks(self) -> None:
        """The old pots go down as soon as the new squares light up."""
        self._change(1.84)
        self.g.lesson = ["pots", 4.0, None]
        self.shown()

    def last(self) -> None:
        """The last moment before the edge: it still waits for a turn."""
        from arcadium.games.serpent.layouts import COLS

        self.straight("Classic", (COLS - 1, 8), (1, 0), 14, ("apple", (20, 13)))
        g = self.g
        self.until(lambda: g.waited > 0.05, 1.0, steer=False)
        self.shown()

    # ------------------------------------------------------------------ how it feels
    def mouth(self) -> None:
        """One step before a fruit."""
        self.straight("Classic", (13, 7), (0, 1), 7, ("apple", (13, 8)))
        g = self.g
        self.until(lambda: g.acc > 0.72 * g.interval(), 1.0, steer=False)
        self.look(13, 7.4, 0.13)
        self.shown()

    def gulp(self) -> None:
        """Bitten, and on its way down: a lump, and light that runs along its scales."""
        self.straight("Maze", (13, 8), (1, 0), 14, ("gold", (14, 8)))
        g = self.g
        self.until(lambda: g.eaten > 20, 1.0, steer=False)
        self.run(0.14, steer=False)
        self.look(g.body[0][0] - 2.5, 8, 0.26)
        self.shown()

    def hiss(self) -> None:
        """That was close."""
        from arcadium.games.serpent.layouts import COLS

        self.straight("Classic", (COLS - 1, 8), (1, 0), 9)
        g = self.g
        self.until(lambda: g.acc > 0.8 * g.interval(), 1.0, steer=False)
        g._queue_dir((0, 1))
        self.until(lambda: g.dir == (0, 1), 1.0, steer=False)
        self.run(0.12, steer=False)
        self.look(COLS - 2.5, 8.6, 0.16)
        self.shown()

    def stains(self) -> None:
        self.straight("Classic", (8, 8), (1, 0), 6, ("apple", (9, 8)), ("apple", (11, 8)), ("gold", (13, 8)), ("apple", (15, 8)))
        g = self.g
        self.until(lambda: g.body[0][0] >= 22, 4.0, steer=False)
        self.look(12.5, 8, 0.26)
        self.shown()

    def _visit(self, mode: str, who: str, pan: float, after: float, at, close: float) -> None:
        self.begin(mode, eaten=9, seed=3)
        g = self.g
        g.view.heard(who, pan)
        self.run(after)
        col, row = at() if callable(at) else at
        self.look(col, row, close)
        self.shown()

    def _cell_of(self, x: float, z: float) -> tuple[float, float]:
        from arcadium.games.serpent.art3d import CELL, DEEP, WIDE

        return (x + WIDE) / CELL - 0.5, (z + DEEP) / CELL - 0.5

    def bird(self) -> None:
        """Only its shadow crosses the floor."""
        self._visit("Classic", "bird", -0.6, 0.60, (14.5, 7.5), 0.34)

    def gecko(self) -> None:
        from arcadium.games.serpent import life3d

        self._visit("Classic", "gecko", 0.6, 0.5, lambda: self._cell_of(*life3d.round_the_floor(self.g.view.sight.life.gecko[0], 0.1)[:2]), 0.16)

    def splash(self) -> None:
        """A fruit falls into the water."""
        self.straight("Wrap", (9, 9), (1, 0), 10)
        g = self.g
        self.drop("apple", 6)
        it = g.items[-1]
        self.until(lambda: it.age > 0.40, 1.0, steer=False)
        self.look(it.pos[0] - 1.5, it.pos[1], 0.26)
        self.shown()

    def fish(self) -> None:
        def where():
            from arcadium.games.serpent import life3d

            one = min(self.g.view.sight.life.kois, key=lambda k: k[3])
            return self._cell_of(*life3d.round_the_floor(one[0], one[1])[:2])
        self.begin("Wrap", eaten=9, seed=3)
        self.g.view.sight.life.kois[0][:2] = 9.6, 0.5
        self.g.view.heard("fish", 0.8)
        self.run(0.42)
        self.look(*where(), 0.18)
        self.shown()

    def dragonfly(self) -> None:
        def where():
            side, along, _t = self.g.view.sight.life.dragonfly
            return self._cell_of(side * 3.9, along)
        self._visit("Wrap", "wings", -0.6, 0.9, where, 0.18)

    def crumbs(self) -> None:
        """New pots, a moment after they have come up."""
        self._change(0.1)
        self.until(lambda: self.g.incoming is None)
        self.run(0.07)
        c, r = min(self.g.obstacles, key=lambda p: abs(p[0] - 14) + abs(p[1] - 6))
        self.look(c, r, 0.26)
        self.shown()

    def fireflies(self) -> None:
        self._visit("Maze", "owl", -0.6, 1.4, (4.0, 2.0), 0.46)

    def blow(self) -> None:
        self._lose("Classic", 17, 13, 0.06)
        x, y = self.g.body[0]
        self.look(x, y, 0.16)
        self.shown()


def _sheet(pygame, shots, path, cols: int = 4) -> None:
    w, h = 960, 540
    rows = math.ceil(len(shots) / cols)
    sheet = pygame.Surface((w * cols, h * rows))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w, h)), ((i % cols) * w, (i // cols) * h))
    pygame.image.save(sheet, str(path))


if __name__ == "__main__":
    raise SystemExit(main())
