"""Play Marble Garden's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/marble_garden_shots.py                      # 1920x1080, into ./marble-garden-shots
    python tools/marble_garden_shots.py --size 2560x1440 --out shots
    python tools/marble_garden_shots.py --headless           # offscreen (for checking the tool)
    python tools/marble_garden_shots.py --only fall,home     # just these; the sheet uses what is already in OUT
    python tools/marble_garden_shots.py --pictures           # remake the pictures of the twelve courses

The game is the real one: the course select, a course in each of the five gardens, a gem, a toadstool, a speed pad, a
checkpoint, a fall, the cup, the clock running out, Time Attack on its way to the next course, and the results. In a
window it plays for two seconds at each and prints the frame rate. ``--pictures`` renders the course select's view of
every course, without the interface, into ``arcadium/assets/places/marble_tilt``. Uses a fresh save folder inside OUT, so
your own progress is never touched.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NAMES = ("select", "locked", "ready", "gem", "fall", "toadstool", "pad", "orchard", "checkpoint", "pinball", "aurora", "low", "home", "next", "results")
STEP = 1 / 30


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="marble-garden-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--only", help="which moments (or, with --pictures, which courses: 1,8), separated by commas (all of them)")
    p.add_argument("--pictures", action="store_true", help="render the pictures of the courses into arcadium/assets/places")
    args = p.parse_args(argv)
    names = tuple(str(n) for n in range(1, 13)) if args.pictures else NAMES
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
    app.storage.game("marble_tilt")["seen_help"] = True
    stage = Stager(app, by_id("marble_tilt"), args.headless)

    def picture():
        img = app.engine.read()
        return pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")

    for name in only:
        t0 = time.perf_counter()
        if args.pictures:
            from arcadium.games.marble_tilt.menu3d import FOLDER

            stage.picture(int(name) - 1)
            path = FOLDER / f"{int(name):02d}.jpg"
            path.parent.mkdir(parents=True, exist_ok=True)
            pygame.image.save(pygame.transform.smoothscale(picture(), (1280, 720)), str(path))
        else:
            getattr(stage, name)()
            path = out / f"{name}.png"
            pygame.image.save(picture(), str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in names]
    if not args.pictures and all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / "gardens.png")
        print(f"sheet: {out / 'gardens.png'}")
    return 0


class Stager:
    """Brings a course up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, mode: str = "Courses", cleared: int = 7) -> None:
        """A game with the first ``cleared`` courses done."""
        self.fps = None
        stars, over = (3, 2, 3, 1, 2, 3, 2, 3, 1, 2, 3), (0.42, 0.55, 0.61, 0.7, 0.58, 0.4, 0.64, 0.6, 0.8, 0.5, 0.45)
        from arcadium.games.marble_tilt.levels import COURSES

        data = self.app.storage.game_data("marble_tilt")
        data["courses"] = {str(i): {"stars": stars[i], "time": round(COURSES[i].time_limit * over[i], 2), "score": 500} for i in range(cleared)}
        data["last"] = min(cleared, 11)
        self.app.launch(self.info, mode)
        self.g = self.app.current_game
        self.g.input.last_device = "keyboard"
        self.shown()

    def open(self, i: int, left: float | None = None, got: int = 0, mode: str = "Courses") -> None:
        """Course ``i`` under way, with ``left`` of its time (a share) and ``got`` gems."""
        self.begin(mode, cleared=min(11, i))
        g = self.g
        if g.ta:
            g.ta_idx = i
        g.load_course(i)
        self.wait()
        self.run(1.6)
        g.phase, g.phase_t = "run", 0.5
        if left is not None:
            g.time_left = g.limit * left
            g.run_time = g.limit - g.time_left
        for cell in sorted(g.marble.gems)[:got]:
            g.marble.gems.discard(cell)
            g.marble.collected += 1
        g.view.hud.ready_a = 0.0

    def wait(self) -> None:
        while not self.g.view.loaded:
            self.app.step(1)
            time.sleep(0.005)

    def run(self, seconds: float, lean=(0.0, 0.0)) -> None:
        """Play on with the garden held at ``lean`` (without rendering the 3D scene, when there is no window)."""
        g, view = self.g, self.g.view
        g._read_input = lambda: lean
        if self.headless:
            view.shoot = lambda *_a: None
        step = STEP if self.headless else 1 / 60
        self.app.step(max(1, round(seconds / step)), step)
        view.__dict__.pop("shoot", None)
        g.__dict__.pop("_read_input", None)

    def until(self, met, lean=(0.0, 0.0), most: float = 8.0) -> None:
        t = 0.0
        while not met() and t < most:
            self.run(1 / 60, lean)
            t += 1 / 60

    def put(self, x: float, z: float, vx: float = 0.0, vz: float = 0.0, lean=(0.0, 0.0)) -> None:
        """The marble at (x, z), on its way."""
        mb = self.g.marble
        mb.x, mb.z, mb.vx, mb.vz = x, z, vx, vz
        mb.tilt = list(lean)
        self.g.view.at = (x, z)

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
        """The course as the course select sees it, with nothing in front."""
        self.begin(cleared=11)
        g = self.g
        g.sel = i
        g.view.kit.ask(i, first=True)
        while not g.view.live(i):
            self.app.step(1)
        self.run(1.4)
        menu = g.view.menu
        menu.live, keep = 1.0, menu.draw

        def bare(gfx, dt):
            g.view.preview(gfx, i, g.preview, 0.0, dt)

        menu.draw = bare
        self.app.toasts.items.clear()
        self.app.step(1, 1 / 240)
        menu.draw = keep

    # ------------------------------------------------------------------ the moments
    def select(self) -> None:
        self.begin(cleared=7)
        self.g.sel = 6
        self.run(2.4)
        self.shown()

    def locked(self) -> None:
        """A course that isn't open yet was asked for."""
        self.begin(cleared=4)
        self.g.sel = 9
        self.run(1.2)
        self.g._start_selected()
        self.run(0.5)
        self.shown()

    def ready(self) -> None:
        self.begin(cleared=0)
        self.g.load_course(0)
        self.wait()
        self.run(2.0)
        self.shown()

    def gem(self) -> None:
        self.open(1, 0.72, got=1)
        g = self.g
        cell = min(g.marble.gems, key=lambda c: abs(c[0] - 11))
        self.put(cell[0] + 0.5 - 0.95, cell[1] + 0.5, 3.6, 0.0, (0.7, 0.0))
        self.until(lambda: cell not in g.marble.gems, (0.9, 0.0))
        self.run(0.13, (0.9, 0.0))
        self.shown()

    def fall(self) -> None:
        self.open(2, 0.64, got=1)
        g = self.g
        g.marble.grace = 0.0
        self.put(6.9, 5.4, 2.4, 0.1, (0.8, 0.1))
        self.until(lambda: g.phase == "fall", (1.0, 0.1))
        self.run(0.2)
        self.shown()

    def toadstool(self) -> None:
        self.open(3, 0.56, got=1)
        g = self.g
        self.put(3.1, 4.4, 4.6, -2.4, (0.9, -0.5))
        self.until(lambda: any(b.hit > 0.9 for b in g.marble.bumpers), (0.9, -0.5))
        self.run(0.09, (0.9, -0.5))
        self.shown()

    def pad(self) -> None:
        self.open(5, 0.8)
        g = self.g
        g.marble.pad_cd = 0.0
        self.put(2.4, 1.5, 4.2, 0.0, (0.9, 0.0))
        self.until(lambda: g.marble.pad_cd > 0, (1.0, 0.0))
        self.run(0.16, (1.0, 0.0))
        self.shown()

    def orchard(self) -> None:
        self.open(6, 0.62, got=5)
        self.put(9.5, 5.6, 5.2, 1.0, (0.8, 0.3))
        self.run(0.3, (0.8, 0.3))
        self.shown()

    def checkpoint(self) -> None:
        self.open(7, 0.58, got=2)
        g = self.g
        self.put(5.4, 5.5, 3.6, 0.0, (0.7, 0.0))
        self.until(lambda: g.marble.flags_seen, (0.7, 0.0))
        self.run(0.34)
        self.shown()

    def pinball(self) -> None:
        self.open(8, 0.5, got=2)
        self.put(6.6, 5.4, 4.0, 2.0, (0.6, 0.4))
        self.run(0.36, (0.6, 0.4))
        self.shown()

    def aurora(self) -> None:
        self.open(11, 0.61, got=4)
        self.put(8.6, 8.2, 2.0, -3.0, (0.3, -0.6))
        self.g.marble.flags_seen.add((9, 6))
        self.run(0.4, (0.3, -0.6))
        self.shown()

    def low(self) -> None:
        """Seconds left, in the snail shell."""
        self.open(9, 7.6 / 80, got=4)
        self.put(14.5, 7.9, 0.6, -4.6, (0.0, -0.9))
        self.run(0.32, (0.0, -0.9))
        self.shown()

    def home(self) -> None:
        self.open(4, 0.44, got=5)
        g = self.g
        ex, ez = g.course.exit
        self.put(ex - 0.8, ez + 0.4, 3.0, 0.2, (0.8, 0.0))
        self.until(lambda: g.phase == "win", (0.8, 0.0))
        self.run(0.42)
        self.shown()

    def next(self) -> None:
        """Time Attack: the clouds are about to close over a finished course."""
        self.open(10, 0.5, got=3, mode="Time Attack")
        g = self.g
        g.ta_ms, g.ta_gems = 238400, 31
        ex, ez = g.course.exit
        self.put(ex + 0.5, ez - 0.4, 0.0, 2.4, (0.0, 0.8))
        self.until(lambda: g.phase == "next", (0.0, 0.8))
        self.run(1.18)
        self.shown()

    def results(self) -> None:
        self.open(4, 0.44, got=5)
        g = self.g
        ex, ez = g.course.exit
        self.put(ex - 0.8, ez + 0.4, 3.0, 0.2, (0.8, 0.0))
        self.until(lambda: self.app.top is not g, (0.8, 0.0))
        while not self.app.top.covers_below:                # drawn: the results blur what is behind them until they are open
            self.app.step(1, STEP)
        self.app.step(50, STEP)
        self.app.toasts.items.clear()
        self.app.step(2)


def _sheet(pygame, shots, path, cols: int = 3) -> None:
    w, h = 960, 540
    rows = math.ceil(len(shots) / cols)
    sheet = pygame.Surface((w * cols, h * rows))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w, h)), ((i % cols) * w, (i // cols) * h))
    pygame.image.save(sheet, str(path))


if __name__ == "__main__":
    raise SystemExit(main())
