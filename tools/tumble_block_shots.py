"""Play Tumble Block's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/tumble_block_shots.py                      # 1920x1080, into ./tumble-block-shots
    python tools/tumble_block_shots.py --size 2560x1440 --out shots
    python tools/tumble_block_shots.py --headless           # offscreen (for checking the tool)
    python tools/tumble_block_shots.py --only fall,home     # just these; the sheet uses what is already in OUT
    python tools/tumble_block_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/tumble_block_shots.py --interface          # the Interface phase's moments (interface.png)
    python tools/tumble_block_shots.py --pictures           # remake the pictures of the twenty-four levels
    python tools/tumble_block_shots.py --cover --headless --size 2560x1440    # remake the launcher's picture

The game is the real one: the level select, a locked level, a level coming up out of its lake, a roll, a floor that breaks, a
fall into the water, a round plate and its bridge, the view turned, a square plate, a hint, the block split in two and joined
again, the way home, and the results. In a window it plays for two seconds at each and prints the frame rate.
``--feel`` stages the moments the weight, the lakes' life and the effects are about, some of them seen from close by.
``--interface`` stages the HUD, its hints and panels, for a keyboard, a gamepad and a finger, and the level select.
``--cover`` renders the launcher's picture into ``arcadium/assets/covers``.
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

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NAMES = ("select", "locked", "rising", "roll", "breaking", "fall", "plate", "turned", "square", "hint", "split", "cubes", "joined", "home", "results")
FEEL = ("landing", "bridge", "clay", "splash", "ice", "undo", "gold", "fish", "swallows", "frog", "gust", "hum")
INTERFACE = ("name", "before", "calls", "path", "star", "steer", "turn", "award", "closer", "touch", "opened", "locked")
STEP = 1 / 60


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="tumble-block-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--only", help="which moments (or, with --pictures, which levels: 1,8), separated by commas (all of them)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage the Interface phase's moments (interface.png)")
    p.add_argument("--cover", action="store_true", help="render the launcher's picture of the game into arcadium/assets/covers")
    p.add_argument("--pictures", action="store_true", help="render the pictures of the levels into arcadium/assets/places")
    args = p.parse_args(argv)
    sheet = not (args.pictures or args.cover)
    names = tuple(str(n) for n in range(1, 25)) if args.pictures else ("cover",) if args.cover else FEEL if args.feel else INTERFACE if args.interface else NAMES
    size = tuple(int(v) for v in args.size.lower().split("x"))
    only = [n.strip() for n in args.only.split(",") if n.strip()] if args.only else names
    unknown = set(only) - set(names)
    if unknown:
        p.error(f"no such moment: {', '.join(sorted(unknown))} (there are {', '.join(names)})")
    out = Path(args.out if sheet else tempfile.mkdtemp()).resolve()             # (the pictures go where the game keeps them)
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
    app.storage.game("block_roll")["seen_help"] = True
    stage = Stager(app, by_id("block_roll"), args.headless)

    def picture():
        img = app.engine.read()
        return pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")

    for name in only:
        t0 = time.perf_counter()
        stage.at = None
        if args.pictures:
            from arcadium.games.block_roll.menu3d import FOLDER

            stage.picture(int(name) - 1)
            path = FOLDER / f"{int(name):02d}.jpg"
            path.parent.mkdir(parents=True, exist_ok=True)
            pygame.image.save(pygame.transform.smoothscale(picture(), (1280, 720)), str(path))
        elif args.cover:
            from arcadium.gfx import covers

            stage.cover()
            path = covers.path("block_roll")
            pygame.image.save(pygame.transform.smoothscale(picture(), (960, 540)), str(path))
        else:
            getattr(stage, ("ui_" if args.interface else "") + name)()
            path = out / f"{name}.png"
            pygame.image.save(_closer(picture(), stage.at), str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in names]
    if sheet and all(f.exists() for f in done):
        path = out / ("feel.png" if args.feel else "interface.png" if args.interface else "temples.png")
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], path)
        print(f"sheet: {path}")
    return 0


class Stager:
    """Brings a level up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None
        self.at = None                                      # what the feel sheet looks closer at (0 to 1 across and down), and at how much of the picture

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, cleared: int = 7) -> None:
        """A game with the first ``cleared`` levels done."""
        from arcadium.games.block_roll.levels import ORDER, PARS

        self.fps = None
        over = (0, 0, 1, 0, 3, 0, 2, 0, 0, 6, 1, 0, 2, 0, 0, 4, 0, 0, 1, 0, 7, 0, 0)           # moves more than the fewest
        data = self.app.storage.game_data("block_roll")
        data.clear()
        data["levels"] = {str(i): {"moves": PARS[i] + over[i], "stars": 3 if not over[i] else 2 if over[i] <= max(2, PARS[i] // 2) else 1} for i in range(cleared)}
        data["last"], data["order"] = min(cleared, 23), ORDER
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

    def _to_ruin(self, why: str, sideways: bool = False, in_sight: bool = False) -> None:
        """The shortest way to lose the block: for ``sideways``, with one half still on a floor; ``in_sight``: where one sees it reach the lake."""
        from arcadium.games.block_roll import rules

        g, view = self.g, self.g.view

        def shown(state, d: int) -> bool:                   # (it is thrown about a metre and a half further on)
            x, _y, z = np.mean([view.spot(c, 0.0) for c in rules.cells(state)], axis=0) + np.array((rules.DIRS[d][0], 0.0, -rules.DIRS[d][1])) * 1.4
            u, v = view.screen(x, -4.6, z)
            return view.life._seen(x, z) and abs(u / view.ui_size[0] - 0.5) < 0.35 and abs(v / view.ui_size[1] - 0.5) < 0.38

        seen, queue = {g.state: ()}, [g.state]
        while queue:
            s = queue.pop(0)
            for cube in (0,) if s[0] == 0 else (0, 1):
                for d in range(4):
                    r = rules.step(g.level, s, d, cube)
                    if r is None or r.won:
                        continue
                    way = (*seen[s], (None if s[0] == 0 else cube, d))
                    if r.fell and r.why == why and (not sideways or (len(way) > 2 and sum(g.level.has_floor(c, r.state[-1]) for c in rules.cells(r.state)) == 1)) and (not in_sight or shown(r.state, d)):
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
        self._to_plate(9, 0.42)

    def turned(self) -> None:
        self.open(8, moves=4)
        self.g._rotate(1)
        self.run(1.4)
        self.shown()

    def square(self) -> None:
        self._to_plate(17, 0.36)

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
        g_path = self.open(21)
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
        g_path = self.open(11, moves=8)
        self.move(*g_path[0])
        self.until(lambda: self.g.phase == "win")
        self.run(0.34)
        self.shown()

    def results(self) -> None:
        self.finish(2)

    def finish(self, i: int, detour: tuple = (), **told) -> None:
        """Level ``i`` cleared, with a few moves more than it takes, and the panel that says so."""
        g_path = self.open(i)
        g = self.g
        for cube, d in (*detour, *g_path):
            self.move(cube, d)
            self.until(lambda: g.phase in ("idle", "win"))
        for name, value in told.items():
            setattr(g, name, value)
        self.until(lambda: g.phase == "win" and g.win_t > 3.2)
        self.shown()

    # ------------------------------------------------------------------ the interface
    def ui_name(self) -> None:
        """A new level comes up out of its lake, and its name with it."""
        self.open(7, late=0.0)
        self.run(0.75)
        self.shown()

    def ui_before(self) -> None:
        self.open(0, late=3.0)
        self.shown()

    def ui_calls(self) -> None:
        """What is new on a level, said where it lies."""
        self.open(7, late=3.0)
        self.shown()

    def ui_path(self) -> None:
        """On the way, on a level that was cleared before."""
        from arcadium.games.block_roll.levels import PARS

        path = self.open(5)
        g = self.g
        g._prog()["5"] = {"moves": PARS[5] + 1, "stars": 2}
        for cube, d in path[:8]:
            self.move(cube, d)
            self.until(lambda: g.phase == "idle")
        self.run(0.4)
        self.shown()

    def ui_star(self) -> None:
        """One move too many: the third star falls off the path, and undo would bring it back."""
        self.open(3)
        g = self.g
        while g.moves <= g.par:
            for cube, d in self.there_and_back(3):
                if g.moves <= g.par:
                    self.move(cube, d)
                    self.until(lambda: g.phase == "idle")
        self.run(0.2)
        self.shown()

    def ui_steer(self) -> None:
        """Two cubes to steer, one at a time, with a finger."""
        self.cubes()

    def ui_turn(self) -> None:
        """A long way round, with a gamepad: how to look from another side."""
        g_path = self.open(15)
        g = self.g
        g.input.last_device = "gamepad"
        for cube, d in g_path[:12]:
            self.move(cube, d)
            self.until(lambda: g.phase == "idle")
        self.run(3.0)
        self.shown()

    def ui_award(self) -> None:
        self.finish(11)

    def ui_closer(self) -> None:
        """Home with moves to spare for one star less, on a gamepad."""
        self.finish(16, self.there_and_back(16))

    def there_and_back(self, i: int) -> tuple:
        """Two moves that lead nowhere."""
        from arcadium.games.block_roll import rules
        from arcadium.games.block_roll.levels import LEVELS

        lv = LEVELS[i]
        way = next(d for d in range(4) for r in (rules.step(lv, lv.initial(), d, 0),) if r is not None and not r.fell and r.state[-1] == lv.initial()[-1])
        return (None, way), (None, {rules.UP: rules.DOWN, rules.DOWN: rules.UP, rules.LEFT: rules.RIGHT, rules.RIGHT: rules.LEFT}[way])

    def ui_touch(self) -> None:
        """What the stars of a level are for, with a finger."""
        self.open(19, late=0.0)
        self.g.input.last_device = "touch"
        self.run(3.0)
        self.shown()

    def ui_opened(self) -> None:
        """Back to the levels: three new stars, and the next level's lock comes off."""
        from arcadium.games.block_roll.levels import PARS

        self.begin(cleared=10)
        g = self.g
        g._prog()["10"] = {"moves": PARS[10], "stars": 3}
        g._to_select()
        g.sel = 10
        self.run(1.62)
        self.shown()

    def ui_locked(self) -> None:
        """A level that isn't open yet, asked for with a gamepad."""
        self.begin(cleared=12)
        self.g.input.last_device = "gamepad"
        self.g.sel = 15
        self.run(1.2)
        self.g._start_selected()
        self.run(0.4)
        self.shown()

    def cover(self) -> None:
        """The block tipping over into the golden hole among the lanterns, from closer than the game ever gets; a little darker
        than the game, to stand out small."""
        from dataclasses import replace

        from arcadium.engine.renderer3d import Camera
        from arcadium.games.block_roll import art3d
        from arcadium.games.block_roll.levels import PARS

        cube, d = self.open(6, moves=PARS[6] - 1)[0]
        self.move(cube, d)
        self.run(0.1)
        view = self.g.view
        view.show_hud = False
        look = art3d.LOOKS["dusk"]
        art3d.LOOKS["dusk"] = replace(look, post={**look.post, "exposure": 0.9 * look.post.get("exposure", 1.0), "contrast": 1.1, "vignette": 0.45})
        camera = Camera(position=(-4.27, 4.45, 5.24), target=(0.19, 0.55, 1.7), fov=34, near=0.3, far=260.0)
        view.camera = lambda *_a: camera
        self.shown()
        art3d.LOOKS["dusk"] = look

    # ------------------------------------------------------------------ the feel of it
    def closer(self, x: float, y: float, z: float, much: float = 0.5) -> None:
        """A last frame without the interface, and a closer look at a place in the engine's world."""
        view = self.g.view
        view.show_hud = False
        self.shown()
        view.show_hud = True
        u, v = view.screen(x, y, z)
        w, h = view.ui_size
        self.at = (u / w, v / h, much)

    def block(self) -> None:
        """A closer look at where the block is."""
        at = self.g.view.bodies()[0][1][:3, 3]
        self.closer(float(at[0]), 0.0, float(at[2]))

    def visit(self, i: int, what: str, wait: float, pan: float = 0.5):
        """Somebody of level ``i``'s lake is heard on one side, and is there; who is about."""
        self.open(i, late=2.0)
        self.g._tell("heard", what=what, pan=pan)
        self.run(wait)
        return self.g.view.life

    def landing(self) -> None:
        """The block comes down on its long side: dust from under its edges, and a floor that gives."""
        cube, d = self.open(5, moves=9)[0]
        self.move(cube, d)
        self.until(lambda: self.g.phase == "idle")
        self.run(0.1)
        self.block()

    def bridge(self) -> None:
        """Water runs off the pillars of a bridge on its way up."""
        self._to_plate(9, 0.3)

    def clay(self) -> None:
        self.open(6)
        self._to_ruin("fragile")
        self.run(0.5)
        self.block()

    def splash(self) -> None:
        self.open(3)
        self._to_ruin("void", in_sight=True)
        self.until(lambda: self.g.fall["wet"], 2.0)
        self.run(0.12)
        self.shown()

    def ice(self) -> None:
        self.open(16)
        self._to_ruin("void", in_sight=True)
        self.until(lambda: self.g.fall["wet"], 2.0)
        self.run(0.12)
        self.shown()

    def undo(self) -> None:
        """A move is taken back: the block rolls back over the same edge."""
        self.open(5, moves=9)
        self.g._undo()
        self.run(0.07)
        self.block()

    def gold(self) -> None:
        """The way home: gold dust, and a wave of light over all the floors."""
        left = self.open(4)
        for cube, d in left:
            self.until(lambda: self.g.phase == "idle")
            self.move(cube, d)
        self.until(lambda: self.g.phase == "win")
        self.run(0.5)
        self.closer(*self.g.view.spot(self.g.level.goal, 0.0))

    def fish(self) -> None:
        life = self.visit(2, "tb_fish", 0.25)
        (x, z), *_ = life.leaps[0]
        self.closer(float(x), -4.2, float(z), 0.36)

    def swallows(self) -> None:
        life = self.visit(5, "tb_swallow", 1.5)
        at, way, far = life.birds[len(life.birds) // 2][:3]
        self.closer(float(at[0] + way[0] * far), -3.4, float(at[1] + way[1] * far), 0.36)

    def frog(self) -> None:
        life = self.visit(11, "tb_frog", 0.7)
        (x, z), *_ = life.leaps[0]
        self.closer(float(x), -4.2, float(z), 0.27)

    def gust(self) -> None:
        """Snow blown over the ice, which has just cracked."""
        life = self.visit(14, "tb_gust", 1.0)
        life.heard("tb_sing", -0.5)
        self.run(0.2)
        x, z = life.cracks[-1][1][5]
        self.closer(float(x), -4.6, float(z), 0.4)

    def hum(self) -> None:
        """A crystal answers, and a shoal of lights comes by."""
        life = self.visit(21, "tb_shoal", 1.2)
        life.heard("tb_hum", 0.5)
        self.run(0.4)
        _age, x, z = life.glows[-1]
        self.closer(x, -4.6, z, 0.4)


def _closer(shot, at):
    if at is None:
        return shot
    w, h = shot.get_size()
    cw, ch = round(w * at[2]), round(h * at[2])
    return shot.subsurface((max(0, min(w - cw, round(at[0] * w - cw / 2))), max(0, min(h - ch, round(at[1] * h - ch / 2))), cw, ch))


def _sheet(pygame, shots, path, cols: int = 3) -> None:
    w, h = 960, 540
    rows = math.ceil(len(shots) / cols)
    sheet = pygame.Surface((w * cols, h * rows))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w, h)), ((i % cols) * w, (i // cols) * h))
    pygame.image.save(sheet, str(path))


if __name__ == "__main__":
    raise SystemExit(main())
