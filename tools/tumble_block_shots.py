"""Play Tumble Block's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/tumble_block_shots.py                      # 1920x1080, into ./tumble-block-shots
    python tools/tumble_block_shots.py --size 2560x1440 --out shots
    python tools/tumble_block_shots.py --headless           # offscreen (for checking the tool)
    python tools/tumble_block_shots.py --only fall,home     # just these; the sheet uses what is already in OUT
    python tools/tumble_block_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/tumble_block_shots.py --pictures           # remake the pictures of the twenty-four levels

The game is the real one: the level select, a locked level, a level coming up out of its lake, a roll, a floor that breaks, a
fall into the water, a round plate and its bridge, the view turned, a square plate, a hint, the block split in two and joined
again, the way home, and the results. ``--feel`` stages what the motion and effects are for, most of them seen from
closer: a floor giving under the block, a plate and a bridge settling, crumbs of a breaking floor, the lake and its ice, the
sparks and gold leaf at the goal, and what lives on each of the four lakes. In a window it plays for two seconds at each and prints the frame rate.
``--pictures`` renders the level select's view of every level, without the interface, into
``arcadium/assets/places/block_roll``. Uses a fresh save folder inside OUT, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NAMES = ("select", "locked", "rising", "roll", "breaking", "fall", "plate", "turned", "square", "hint", "split", "cubes", "joined", "home", "results")
FEEL = ("dropped", "plated", "bridged", "crumbs", "wet", "plunge", "gold", "leaf", "meadow", "dusk", "frost", "neon")
CLOSE = 0.42                    # small things: the sheet looks closer, at this much of the picture
STEP = 1 / 60


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="tumble-block-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--only", help="which moments (or, with --pictures, which levels: 1,8), separated by commas (all of them)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--pictures", action="store_true", help="render the pictures of the levels into arcadium/assets/places")
    args = p.parse_args(argv)
    names = tuple(str(n) for n in range(1, 25)) if args.pictures else FEEL if args.feel else NAMES
    size = tuple(int(v) for v in args.size.lower().split("x"))
    only = [n.strip() for n in args.only.split(",") if n.strip()] if args.only else names
    unknown = set(only) - set(names)
    if unknown:
        p.error(f"no such moment: {', '.join(sorted(unknown))} (there are {', '.join(names)})")
    out = Path(tempfile.mkdtemp() if args.pictures else args.out).resolve()     # (the pictures go where the game keeps them)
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
    app.storage.game("block_roll")["seen_help"] = True
    stage = Stager(app, by_id("block_roll"), args.headless)

    def picture():
        img = app.engine.read()
        return pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")

    for name in only:
        t0 = time.perf_counter()
        if args.pictures:
            from arcadium.games.block_roll.menu3d import FOLDER

            stage.picture(int(name) - 1)
            path = FOLDER / f"{int(name):02d}.jpg"
            path.parent.mkdir(parents=True, exist_ok=True)
            pygame.image.save(pygame.transform.smoothscale(picture(), (1280, 720)), str(path))
        else:
            stage.at = None
            getattr(stage, name)()
            path = out / f"{name}.png"
            shot = picture()
            pygame.image.save(stage.closer(pygame, shot) if args.feel else shot, str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in names]
    if not args.pictures and all(f.exists() for f in done):
        sheet = out / ("feel.png" if args.feel else "temples.png")
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], sheet)
        print(f"sheet: {sheet}")
    return 0


class Stager:
    """Brings a level up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None
        self.at = None                                      # a point of the level the feel sheet looks closer at

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, cleared: int = 7) -> None:
        """A game with the first ``cleared`` levels done."""
        from arcadium.games.block_roll.levels import PARS

        self.fps = None
        over = (0, 0, 1, 0, 3, 0, 2, 0, 0, 6, 1, 0, 2, 0, 0, 4, 0, 0, 1, 0, 7, 0, 0)           # moves more than the fewest
        data = self.app.storage.game_data("block_roll")
        data.clear()
        data["levels"] = {str(i): {"moves": PARS[i] + over[i], "stars": 3 if not over[i] else 2 if over[i] <= max(2, PARS[i] // 2) else 1} for i in range(cleared)}
        data["last"] = min(cleared, 23)
        self.app.launch(self.info)
        self.g = self.app.current_game
        self.g.input.last_device = "keyboard"

    def open(self, i: int, moves: int = 0, late: float = 1.3) -> list:
        """Level ``i`` with so many moves of its shortest solution made; the moves that are left."""
        from arcadium.games.block_roll.rules import solve

        self.begin(cleared=min(23, i))
        g = self.g
        g.load_level(i)
        while not g.view.loaded:
            self.app.step(1)
            time.sleep(0.005)
        self.run(late)
        path = solve(g.level)
        for cube, d in path[:moves]:
            self.move(cube, d)
            self.until(lambda: g.phase == "idle")
        return path[moves:]

    def move(self, cube, d: int) -> None:
        g = self.g
        if cube is not None and cube != g.active:
            g._set_active(cube)
        g.first_move = True
        g._start_roll(d)

    def run(self, seconds: float) -> None:
        """Play on (without rendering the 3D scene, when there is no window)."""
        view = self.g.view
        if self.headless:
            view.shoot = lambda *_a: None
        self.app.step(max(1, round(seconds / STEP)), STEP)
        view.__dict__.pop("shoot", None)

    def until(self, met, most: float = 8.0) -> None:
        t = 0.0
        while not met() and t < most:
            self.run(STEP)
            t += STEP

    def shown(self) -> None:
        """A last frame for the picture, without the trophy notices a fresh save would show."""
        if not self.headless:
            t0 = time.perf_counter()
            for _ in range(120):
                self.app.draw()
            self.fps = 120 / (time.perf_counter() - t0)
        self.app.toasts.items.clear()
        self.app.step(1, 1 / 240)

    def picture(self, i: int) -> None:
        """The level as the level select sees it, with nothing in front."""
        self.begin(cleared=23)
        g = self.g
        g.sel = i
        self.run(1.0)                                       # the launcher has made way for the game
        g.view.kit.ask(i, first=True)
        while not g.view.live(i):
            self.app.step(1)
        menu, view = g.view.menu, g.view
        view._stand(i, 0.0)
        view.risen = 1.0                                    # its floors are up, and the view hasn't turned yet
        menu.live, keep = 1.0, menu.draw
        menu.draw = lambda gfx, _dt: view.preview(gfx, i, 0.0)
        self.app.toasts.items.clear()
        self.app.step(1, 1 / 240)
        menu.draw = keep

    # ------------------------------------------------------------------ the moments
    def select(self) -> None:
        self.begin(cleared=8)
        self.run(2.6)
        self.shown()

    def locked(self) -> None:
        """A level that isn't open yet was asked for."""
        self.begin(cleared=5)
        self.g.sel = 13
        self.run(1.2)
        self.g._start_selected()
        self.run(0.4)
        self.shown()

    def rising(self) -> None:
        """A level comes up out of its lake, and the block after it."""
        self.begin(cleared=6)
        self.run(1.0)                                       # the launcher has made way for the game
        self.g.load_level(5)
        while not self.g.view.loaded:
            self.app.step(1)
        self.run(0.3)
        self.shown()

    def roll(self) -> None:
        cube, d = self.open(5, moves=9)[0]
        self.move(cube, d)
        self.run(0.17)
        self.shown()

    def breaking(self) -> None:
        """Upright on a floor that only holds the block lying down."""
        self.open(6)
        self._to_ruin("fragile")
        self.run(0.36)
        self.shown()

    def fall(self) -> None:
        self.open(3)
        self._to_ruin("void", sideways=True)
        self.run(0.26)
        self.shown()

    def _to_ruin(self, why: str, sideways: bool = False) -> None:
        """The shortest way to lose the block: for ``sideways``, with one half still on a floor."""
        from arcadium.games.block_roll import rules

        g = self.g
        seen, queue = {g.state: ()}, [g.state]
        while queue:
            s = queue.pop(0)
            for cube in (0,) if s[0] == 0 else (0, 1):
                for d in range(4):
                    r = rules.step(g.level, s, d, cube)
                    if r is None or r.won:
                        continue
                    way = (*seen[s], (None if s[0] == 0 else cube, d))
                    if r.fell and r.why == why and (not sideways or (len(way) > 2 and sum(g.level.has_floor(c, r.state[-1]) for c in rules.cells(r.state)) == 1)):
                        for c, k in way[:-1]:
                            self.move(c, k)
                            self.until(lambda: g.phase == "idle")
                        self.move(*way[-1])
                        self.until(lambda: g.phase == "fall")
                        return
                    if not r.fell and r.state not in seen:
                        seen[r.state] = way
                        queue.append(r.state)

    def _to_plate(self, i: int, wait: float) -> None:
        g_path = self.open(i)
        g = self.g
        for cube, d in g_path:
            was = g.state[-1]
            self.move(cube, d)
            self.until(lambda: g.phase == "idle")
            if g.state[-1] != was:
                break
        self.run(wait)
        self.shown()

    def plate(self) -> None:
        """A round plate, and its bridge on the way up."""
        self._to_plate(7, 0.42)

    def turned(self) -> None:
        self.open(10, moves=4)
        self.g._rotate(1)
        self.run(1.4)
        self.shown()

    def square(self) -> None:
        self._to_plate(12, 0.36)

    def hint(self) -> None:
        self.open(14, moves=5)
        self.g._show_hint()
        self.run(0.3)
        self.shown()

    def split(self) -> None:
        """The block on the splitter: its cubes are on their way."""
        g_path = self.open(18)
        g = self.g
        for cube, d in g_path:
            self.move(cube, d)
            self.until(lambda: g.phase in ("idle", "hop"))
            if g.phase == "hop":
                break
        self.run(0.2)
        self.shown()

    def cubes(self) -> None:
        """Two cubes to steer, one at a time, with a finger."""
        g_path = self.open(20)
        g = self.g
        for n, (cube, d) in enumerate(g_path):
            if g.state[0] == 1 and n >= 8:
                break
            self.move(cube, d)
            self.until(lambda: g.phase == "idle")
        g.input.last_device = "touch"
        g.toast_t = 0.0
        self.run(0.7)
        self.shown()

    def joined(self) -> None:
        g_path = self.open(23)
        g = self.g
        was = False
        for cube, d in g_path:
            self.move(cube, d)
            self.until(lambda: g.phase == "idle")
            if was and g.state[0] == 0:
                break
            was = g.state[0] == 1
        self.run(0.05)
        self.shown()

    def home(self) -> None:
        g_path = self.open(8, moves=8)
        self.move(*g_path[0])
        self.until(lambda: self.g.phase == "win")
        self.run(0.34)
        self.shown()

    def results(self) -> None:
        g_path = self.open(2, moves=4)
        g = self.g
        self.move(*g_path[0])
        self.until(lambda: self.app.top is not g)
        while not self.app.top.covers_below:                # drawn: the results blur what is behind them until they are open
            self.app.step(1, STEP)
        self.app.step(90, STEP)
        self.app.toasts.items.clear()
        self.app.step(2)

    # ------------------------------------------------------------------ the feel of it
    def closer(self, pygame, shot):
        """The part of the picture round ``at``, as big as the whole."""
        if self.at is None:
            return shot
        view = self.g.view
        u, v = view.screen(*self.at)
        w, h = shot.get_size()
        cw, ch = round(w * CLOSE), round(h * CLOSE)
        x = min(max(round(u / view.ui_size[0] * w - cw / 2), 0), w - cw)
        y = min(max(round(v / view.ui_size[1] * h - ch / 2), 0), h - ch)
        return pygame.transform.smoothscale(shot.subsurface((x, y, cw, ch)), (w, h))

    def _under(self, up: float = 0.0) -> None:
        b = self.g._active_body()
        self.at = (b.c[0], up, -b.c[2])

    def dropped(self) -> None:
        """Set down on the start: the floor gives, and dust comes from under the edges."""
        self.open(1, late=0.0)
        self.until(lambda: self.g._dropped)
        self.run(0.14)
        self._under()
        self.shown()

    def plated(self) -> None:
        g_path = self.open(7)
        g = self.g
        for cube, d in g_path:
            was = g.state[-1]
            self.move(cube, d)
            self.until(lambda: g.phase == "idle")
            if g.state[-1] != was:
                break
        self.run(0.08)
        self._under()
        self.shown()

    def bridged(self) -> None:
        """The bridge has just arrived, and sags before it holds."""
        self.plated()
        g = self.g
        self.until(lambda: all(v in (0.0, 1.0) for v in g.prog.values()))
        self.run(0.06)
        cells = [c for c, (k, group) in g.level.tiles.items() if k == 4 and g.state[-1] >> group & 1]
        self.at = g.view.spot(cells[len(cells) // 2], 0.0)
        self.shown()

    def crumbs(self) -> None:
        self.open(6)
        self._to_ruin("fragile")
        self.run(0.3)
        self.at = self.g.view.spot(self.g.broken, 0.0)
        self.shown()

    def _into_the_lake(self, i: int) -> None:
        self.open(i)
        view = self.g.view
        real, where = view.fx3d.splash, []
        view.fx3d.splash = lambda x, z, *a: (where.append((x, z)), real(x, z, *a))
        self._to_ruin("void", sideways=True)
        self.until(lambda: where)
        del view.fx3d.splash
        self.run(0.1)
        self.g.toast_t = 0.0
        self.at = (where[0][0], -3.8, where[0][1])
        self.shown()

    def wet(self) -> None:
        self._into_the_lake(0)

    def plunge(self) -> None:
        self._into_the_lake(12)

    def _homeward(self, i: int, wait: float) -> None:
        g_path = self.open(i)
        for cube, d in g_path[:-1]:
            self.move(cube, d)
            self.until(lambda: self.g.phase == "idle")
        self.move(*g_path[-1])
        self.until(lambda: self.g.phase == "win")
        self.run(wait)
        self.at = self.g.view.spot(self.g.level.goal, 0.8)
        self.shown()

    def gold(self) -> None:
        self._homeward(2, 0.3)

    def leaf(self) -> None:
        """The same, a moment later, on pale stone by day."""
        self._homeward(4, 0.85)

    def _lake(self, i: int, seconds: float) -> None:
        """A closer look at the water beside a level, where its small life is."""
        from arcadium.games.block_roll.levels import LEVELS

        self.open(i)
        self.g.first_move = True                            # no tip in the way
        self.run(seconds)
        fx = self.g.view.fx3d
        near = LEVELS[i].width / 2 + 1.5
        rings = [(r[0], -4.6, r[1]) for r in fx.rings if r[3] > 0.2]
        motes = [tuple(p) for p in fx.motes.pos[fx.motes.alive] if p[2] > 0 and abs(p[0]) > near]
        self.at = (rings or motes or [(near, -4.6, 1.0)])[-1]
        self.shown()

    def meadow(self) -> None:
        self._lake(0, 3.0)

    def dusk(self) -> None:
        self._lake(8, 4.0)

    def frost(self) -> None:
        self._lake(13, 8.0)

    def neon(self) -> None:
        self._lake(20, 4.0)


def _sheet(pygame, shots, path, cols: int = 3) -> None:
    w, h = 960, 540
    rows = math.ceil(len(shots) / cols)
    sheet = pygame.Surface((w * cols, h * rows))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w, h)), ((i % cols) * w, (i // cols) * h))
    pygame.image.save(sheet, str(path))


if __name__ == "__main__":
    raise SystemExit(main())
