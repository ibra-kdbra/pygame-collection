"""Play Skyline Stack's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/skyline_stack_shots.py                      # 1920x1080, into ./skyline-stack-shots
    python tools/skyline_stack_shots.py --size 2560x1440 --out shots
    python tools/skyline_stack_shots.py --headless           # offscreen (for checking the tool)
    python tools/skyline_stack_shots.py --only cut,clouds    # just these; the sheet uses what is already in OUT
    python tools/skyline_stack_shots.py --feel               # the Feel phase's moments instead (feel.png)

The game is the real one: before the first drop, a cut, what was cut off hitting the square, a perfect landing, a chain
that makes the floors grow, the five heights and the ways between them, Zen, and the whole tower when a run is over. In a
window it draws two seconds of each and prints the frame rate. ``--feel`` stages the moments the motion, the life and the
effects are for: small ones are cut out of the picture so that they can be seen. Uses a fresh save folder inside OUT, so your own progress
is never touched.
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

NAMES = ("ready", "cut", "crash", "perfect", "grown", "rooftops", "arrival", "gathering", "clouds", "closing", "high", "opening", "space", "zen", "falling", "whole", "results")
FEEL = ("pigeons", "scatter", "lean", "blade", "landing", "lights", "copter", "liner", "lightning", "jet", "probe", "run_up")
STEP = 1 / 30
CLOSE = 0.42                    # small things: the sheet looks closer, at this much of the picture


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="skyline-stack-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--only", help="which moments, separated by commas (all of them)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    args = p.parse_args(argv)
    names, sheet = (FEEL, "feel.png") if args.feel else (NAMES, "climb.png")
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
    app.storage.game("skyline_stack")["seen_help"] = True
    stage = Stager(app, by_id("skyline_stack"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        stage.at = None
        getattr(stage, name)()
        img = app.engine.read()
        path = out / f"{name}.png"
        pygame.image.save(_closer(pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB"), stage.at), str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in names]
    if all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / sheet)
        print(f"sheet: {out / sheet}")
    return 0


class Stager:
    """Brings a tower up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None
        self.at = None                                      # what the feel sheet looks closer at (0 to 1 across and down)

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, floors: int = 0, mode: str = "Classic", seed: int = 5, skill: float = 0.72) -> None:
        """A game with so many floors up, by somebody who plays well: mostly perfect, and a cut now and then."""
        from arcadium.games.skyline_stack import rules
        from arcadium.games.skyline_stack.game import Floor

        self.fps = None
        self.app.launch(self.info, mode)
        g = self.g = self.app.current_game
        random.seed(seed)
        rng = random.Random(seed)
        g.input.last_device = "keyboard"
        while not g.view.loaded:
            self.app.step(1)
            time.sleep(0.005)
        chain = 0
        for n in range(1, floors + 1):
            top, axis = g.floors[-1], rules.axis_of(n - 1)
            at = list(top.c)
            at[axis] += 0.0 if rng.random() < skill else rng.choice((-1, 1)) * rng.uniform(0.15, 0.5)
            d = rules.drop(top.c, top.s, axis, at[axis], chain, g.zen)
            chain = chain + 1 if d.kind == "perfect" else 0
            info = {"kind": d.kind, "grew": d.grew, "piece": d.share, "at": tuple(at), "of": tuple(top.s), "drop": rules.HOVER, "side": d.side, "axis": axis}
            g.floors.append(Floor(d.centre, d.size, n, 0.0, info))
        g.score, g.started, g.hint_t = floors, floors > 0, 9.0 * (floors > 2)
        g.combo = 0
        g._spawn_slab()
        g._frame_camera(1.0)
        hud = g.view.hud
        from arcadium.games.skyline_stack import art3d

        hud.place = art3d.place_at(floors)
        self.run(0.6)

    def run(self, seconds: float) -> None:
        """Play on (without rendering the 3D scene, when there is no window)."""
        view = self.g.view
        if self.headless:
            view.shoot = lambda *_a: None
        step = STEP if self.headless else 1 / 60
        self.app.step(max(1, round(seconds / step)), step)
        view.__dict__.pop("shoot", None)

    def aim(self, off: float) -> None:
        """The slab, ``off`` from the middle of the tower."""
        from arcadium.games.skyline_stack import rules

        s = self.g.slab
        s["phase"], s["spawn"] = math.asin(max(-1.0, min(1.0, off / rules.AMP))), 1.0
        self.g._place_slab()

    def drop(self, off: float, wait: float = 0.5) -> None:
        """Let it go there, and give it time to land."""
        self.aim(off)
        self.g.lock = 0.0
        self.g._drop()
        self.run(wait)

    def miss(self, wait: float) -> None:
        """Let it go right beside the tower."""
        self.aim(0.0)
        s, top = self.g.slab, self.g.top
        s["pos"] = top.c[s["axis"]] + top.s[s["axis"]] + 0.1
        self.g.lock = 0.0
        self.g._drop()
        self.run(wait)

    def shown(self, off: float | None = None) -> None:
        """A last frame for the picture, without the trophy notices a fresh save would show."""
        if off is not None:
            self.aim(off)
        if not self.headless:
            t0 = time.perf_counter()
            for _ in range(120):
                self.app.draw()
            self.fps = 120 / (time.perf_counter() - t0)
        self.app.toasts.items.clear()
        self.app.step(1, 1 / 480)

    # ------------------------------------------------------------------ the moments
    def ready(self) -> None:
        self.begin()
        self.run(1.0)
        self.shown(-1.3)

    def cut(self) -> None:
        self.begin(4)
        self.drop(0.02)
        self.drop(-0.85, 0.3)
        self.shown(1.3)

    def crash(self) -> None:
        """What was cut off hits the square."""
        self.begin(2, seed=8)
        self.drop(0.8, 0.05)
        for _ in range(80):
            if not self.g.pieces:
                break
            self.run(STEP)
        self.run(0.12)
        self.shown(-1.2)

    def perfect(self) -> None:
        self.begin(6)
        self.drop(0.05, 0.36)
        self.shown(-1.25)

    def grown(self) -> None:
        """The third in a row: what is left of the floors begins to grow back."""
        self.begin(10, seed=3, skill=0.3)
        for _ in range(3):
            self.drop(0.03)
        self.drop(0.03, 0.34)
        self.shown(1.3)

    def rooftops(self) -> None:
        self.begin(13)
        self.shown(-1.25)

    def arrival(self) -> None:
        self.begin(7, seed=8)
        self.drop(0.04, 0.7)
        self.shown(1.25)

    def gathering(self) -> None:
        """The first clouds between the roofs."""
        self.begin(16, seed=6)
        self.shown(1.2)

    def clouds(self) -> None:
        self.begin(23, seed=9)
        self.drop(-0.6, 0.32)
        self.shown(1.1)

    def closing(self) -> None:
        """The city goes for good."""
        self.begin(29, seed=2)
        self.shown(-1.2)

    def high(self) -> None:
        self.begin(35, seed=4)
        self.drop(0.02, 0.38)
        self.shown(-1.4)

    def opening(self) -> None:
        """The sea of cloud gives way to the Earth."""
        self.begin(45, seed=4)
        self.shown(1.3)

    def space(self) -> None:
        self.begin(62, seed=7)
        self.shown(1.2)

    def zen(self) -> None:
        self.begin(19, "Zen", seed=12)
        self.miss(0.36)
        self.shown(-1.1)

    def falling(self) -> None:
        """A run is over: the view steps back, down through the clouds."""
        self.begin(40, seed=4)
        self.miss(0.9)
        self.shown()

    def whole(self) -> None:
        self.begin(44, seed=4)
        self.miss(2.3)
        self.shown()

    def results(self) -> None:
        self.begin(27, seed=4)
        self.miss(2.4)
        while self.app.top is self.g:
            self.run(STEP)
        while not self.app.top.covers_below:                # drawn: the results blur what is behind them until they are open
            self.app.step(1, STEP)
        self.app.step(50, STEP)
        self.app.toasts.items.clear()
        self.app.step(2)


    # ------------------------------------------------------------------ the feel of it
    def closer(self, x: float, y: float, z: float, off: float | None = None) -> None:
        """A last frame, and a closer look at a place (x and z as the game has them)."""
        self.shown(off)
        u, v = self.g.view.screen(x, y, z)
        w, h = self.g.view.ui_size
        self.at = (u / w, v / h)

    def passing(self, what: str, wait: float, side: int = 1) -> None:
        """Somebody is heard, and comes by."""
        self.g._tell("heard", what=what, side=side)
        self.run(wait)

    def pigeons(self) -> None:
        """The square, before anything heavy has landed on it."""
        self.begin()
        self.run(1.2)
        self.g.view.show_hud = False                 # the hint would be in front of them
        self.closer(0.5, 0.0, -3.9, 1.6)

    def scatter(self) -> None:
        self.begin()
        self.run(0.5)
        self.drop(0.1, 0.42)
        self.closer(-2.6, 0.6, -2.0, -1.8)

    def lean(self) -> None:
        """At the end of its swing a slab is turned round, and leans; over the middle it is level."""
        self.begin(40, seed=3)
        self.closer(2.0, 41.8 * 0.62, 0.0, 3.3)

    def blade(self) -> None:
        self.begin(12, seed=6)
        self.drop(0.9, 0.0)
        self.run(3 * STEP)
        self.closer(0.6, 13.4 * 0.62, 0.0)

    def landing(self) -> None:
        """The storeys give, dust comes out from under it, and its lights go out for a moment."""
        self.begin(10, seed=5)
        self.drop(-0.35, 0.0)
        while not self.g.top.landed:
            self.run(STEP)
        self.run(2 * STEP)
        self.closer(0.0, 10.4 * 0.62, 0.0)

    def lights(self) -> None:
        """The crossing behind the square: some wait, some drive."""
        self.begin(3, seed=5)
        self.run(1.0)
        self.closer(-8.0, 0.0, 8.0, 1.0)

    def copter(self) -> None:
        self.begin(12, seed=5)
        self.passing("sk_copter", 2.6)
        self.shown(-1.3)

    def liner(self) -> None:
        self.begin(24, seed=9)
        self.passing("sk_liner", 2.6)
        self.shown(1.1)

    def lightning(self) -> None:
        self.begin(26, seed=9)
        self.passing("sk_thunder", 0.34)
        self.shown(-1.1)

    def jet(self) -> None:
        self.begin(37, seed=4)
        self.passing("sk_jet", 4.3)
        self.shown(1.2)

    def probe(self) -> None:
        self.begin(60, seed=7)
        self.passing("sk_beep", 4.9)
        self.shown(-1.2)

    def run_up(self) -> None:
        """A run is over: light runs up the whole tower."""
        self.begin(36, seed=4)
        self.miss(2.05)
        self.shown()


def _closer(shot, at):
    if at is None:
        return shot
    w, h = shot.get_size()
    cw, ch = round(w * CLOSE), round(h * CLOSE)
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
