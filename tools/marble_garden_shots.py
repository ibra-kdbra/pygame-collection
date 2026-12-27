"""Play Marble Garden's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/marble_garden_shots.py                      # 1920x1080, into ./marble-garden-shots
    python tools/marble_garden_shots.py --size 2560x1440 --out shots
    python tools/marble_garden_shots.py --headless           # offscreen (for checking the tool)
    python tools/marble_garden_shots.py --only fall,home     # just these; the sheet uses what is already in OUT
    python tools/marble_garden_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/marble_garden_shots.py --interface          # the interface's moments instead (interface.png)
    python tools/marble_garden_shots.py --pictures           # remake the pictures of the twelve courses
    python tools/marble_garden_shots.py --cover              # remake the launcher's cover art

The game is the real one: the course select, a course in each of the five gardens, a gem, a toadstool, a speed pad, a
checkpoint, a fall, the cup, the clock running out, Time Attack on its way to the next course, and the results. In a
window it plays for two seconds at each and prints the frame rate. ``--feel`` stages the moments the motion and effects
are for: the marble landing, its track in the grass and in the frost, a hedge and a toadstool hit, the masts bending as
the garden is swung over, a splash, butterflies making way, geese underneath, lanterns, the cup calling and the marble in it.
``--interface`` stages what the interface has to say: new stars arriving in the course select, a course's name on its way
to its plate, what is new on a course for each device, a gem and its seconds on their way to where they count, a fall, the
second star lost, hints, the last seconds, the panels at the end, Time Attack, and the results.
``--pictures`` renders the course select's view of every course, without the interface, into
``arcadium/assets/places/marble_tilt``, and ``--cover`` the launcher's cover (use a size of 2560x1440 for it). Uses a fresh save folder inside OUT, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NAMES = ("select", "locked", "ready", "gem", "fall", "toadstool", "pad", "orchard", "checkpoint", "pinball", "aurora", "low", "home", "next", "results")
FEEL = ("landing", "track", "hedge", "squash", "swung", "splash", "butterflies", "geese", "lanterns", "frost", "calling", "rattle")
INTERFACE = ("arrive", "shut", "title", "first", "touch", "flying", "taken", "starless", "hint", "seconds_left", "full", "pad", "three", "two", "one", "late", "lap", "sheet")
CLOSE = 0.42                    # small things: the sheet looks closer, at this much of the picture
STEP = 1 / 30


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="marble-garden-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--only", help="which moments (or, with --pictures, which courses: 1,8), separated by commas (all of them)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage the interface's moments (interface.png)")
    p.add_argument("--cover", action="store_true", help="render the launcher's cover art into arcadium/assets/covers")
    p.add_argument("--pictures", action="store_true", help="render the pictures of the courses into arcadium/assets/places")
    args = p.parse_args(argv)
    names, sheet = ((tuple(str(n) for n in range(1, 13)), None) if args.pictures else (("cover",), None) if args.cover else (FEEL, "feel.png") if args.feel else
                    (INTERFACE, "interface.png") if args.interface else (NAMES, "gardens.png"))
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
        elif args.cover:
            from arcadium.gfx import covers

            stage.cover()
            path = covers.path("marble_tilt")
            pygame.image.save(pygame.transform.smoothscale(picture(), (960, 540)), str(path))
        else:
            stage.at = None
            getattr(stage, ("ui_" if args.interface else "") + name)()
            path = out / f"{name}.png"
            shot = picture()
            pygame.image.save(_closer(shot, stage.at) if args.feel else shot, str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in names]
    if sheet and all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / sheet)
        print(f"sheet: {out / sheet}")
    return 0


class Stager:
    """Brings a course up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None
        self.at = None                                      # what the feel sheet looks closer at (0 to 1 across and down)

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, mode: str = "Courses", cleared: int = 7) -> None:
        """A game with the first ``cleared`` courses done."""
        self.fps = None
        stars, over = (3, 2, 3, 1, 2, 3, 2, 3, 1, 2, 3), (0.72, 0.95, 0.81, 1.4, 0.98, 0.8, 0.94, 0.9, 1.6, 0.96, 0.85)       # of what the second star allows
        from arcadium.games.marble_tilt.levels import COURSES

        data = self.app.storage.game_data("marble_tilt")
        data.clear()                                        # nothing left from the last picture, such as hints that have been seen
        data["courses"] = {str(i): {"stars": stars[i], "time": round((COURSES[i].time_limit - COURSES[i].star) * over[i], 2), "score": 500} for i in range(cleared)}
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

    def closer(self, x: float, z: float) -> None:
        """A last frame, and a closer look at (x, z) on the course."""
        self.shown()
        u, v = self.g.view.screen(x, z)
        w, h = self.g.view.ui_size
        self.at = (u / w, v / h)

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
        self.put(7.9, 5.4, 2.4, 0.1, (0.8, 0.1))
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
        self.open(9, 7.6 / 75, got=4)
        self.put(15.4, 7.9, 0.2, -4.6, (0.0, -0.9))
        self.run(0.32, (0.0, -0.9))
        self.shown()

    def home(self) -> None:
        self.open(4, 0.72, got=5)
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
        self.open(4, 0.72, got=5)
        g = self.g
        ex, ez = g.course.exit
        self.put(ex - 0.8, ez + 0.4, 3.0, 0.2, (0.8, 0.0))
        self.until(lambda: self.app.top is not g, (0.8, 0.0))
        while not self.app.top.covers_below:                # drawn: the results blur what is behind them until they are open
            self.app.step(1, STEP)
        self.app.step(50, STEP)
        self.app.toasts.items.clear()
        self.app.step(2)

    # ------------------------------------------------------------------ the feel of it
    def landing(self) -> None:
        """Down on its flagstone, and the grass round it jumps."""
        self.open(0)
        g = self.g
        g.load_course(0)
        self.wait()
        self.until(lambda: g.drop_v > 0)
        self.run(0.2)
        self.closer(1.4, 1.2)

    def track(self) -> None:
        """Round a corner, and the grass is still down where it came from."""
        self.open(0, 0.7)
        self.put(2.4, 2.9, 5.0, 0.6)
        for k in range(36):
            a = 0.1 + k * 0.06
            self.run(1 / 30, (0.9 * math.cos(a), 0.9 * math.sin(a)))
        self.closer(self.g.marble.x - 0.9, self.g.marble.z - 1.2)

    def hedge(self) -> None:
        self.open(1, 0.6, got=1)
        self.put(2.6, 3.4, 8.0, 0.5, (1.0, 0.0))
        self.until(lambda: self.g.marble.vx < 0, (1.0, 0.0))
        self.run(0.2)
        self.closer(3.9, 3.4)

    def squash(self) -> None:
        self.open(3, 0.56, got=1)
        g = self.g
        self.put(3.1, 4.4, 4.6, -2.4, (0.9, -0.5))
        self.until(lambda: any(b.hit > 0.9 for b in g.marble.bumpers), (0.9, -0.5))
        self.run(1 / 60)
        b = max(g.marble.bumpers, key=lambda b: b.hit)
        self.closer(b.x, b.z)

    def swung(self) -> None:
        """All the way over in a moment: everything on it bends."""
        self.open(7, 0.58, got=2)
        self.put(6.5, 4.4)
        self.run(0.8, (-1.0, 0.0))
        self.put(6.5, 4.4, lean=tuple(self.g.marble.tilt))
        self.run(0.27, (1.0, 0.2))
        self.closer(7.2, 4.6)

    def splash(self) -> None:
        self.open(4, 0.7)
        self.put(3.6, 1.0, 6.5, 0.0, (1.0, 0.0))
        self.until(lambda: self.g.marble.x > 5.2, (1.0, 0.0))
        self.run(0.12, (1.0, 0.0))
        self.closer(self.g.marble.x, self.g.marble.z)

    def butterflies(self) -> None:
        """They sit on a hedge until the marble comes."""
        self.open(0, 0.6, got=1)
        x, z = self.g.course.w / 2, self.g.course.h / 2
        for b, at in zip(self.g.view.life.folk, ((6.5, 3.6), (7.4, 3.3), (6.3, 2.4)), strict=False):
            b["at"] = b["goal"] = np.array([at[0] - x, 0.61, at[1] - z])
            b["rest"] = 9.0
        self.put(3.8, 4.7, 5.0, -0.2, (0.8, 0.0))
        self.run(0.7, (0.4, 0.0))
        self.closer(6.6, 3.6)

    def geese(self) -> None:
        self.open(6, 0.7, got=2)
        life = self.g.view.life
        self.put(9.4, 5.0)
        life.passing("mt_geese")
        for bird in life.flock:
            bird[4], bird[5] = 1.0, 1.0
        self.run(2.7, (0.1, 0.05))
        self.shown()

    def lanterns(self) -> None:
        self.open(8, 0.6, got=1)
        self.put(2.0, 6.0)
        self.run(1.0, (-0.8, 0.3))
        self.run(0.26, (0.9, 0.0))
        self.shown()

    def frost(self) -> None:
        """The marble's track stays in the frost, and the northern lights blaze up."""
        self.open(11, 0.7, got=2)
        self.g.marble.grace = 3.0
        self.put(1.4, 6.2, 5.0, 2.2)
        for k in range(46):
            a = 0.9 - k * 0.1
            self.run(1 / 30, (0.95 * math.cos(a), 0.95 * math.sin(a)))
            if k == 12:
                self.g.view.event("heard", what="mt_lights")
        self.shown()

    def calling(self) -> None:
        """Every gem is home: there is nothing left but the cup."""
        self.open(9, 0.4, got=8)
        self.put(5.4, 7.0)
        self.run(1.1, (-0.1, 0.0))
        self.closer(4.4, 6.8)

    def rattle(self) -> None:
        self.open(4, 0.72, got=5)
        g = self.g
        ex, ez = g.course.exit
        self.put(ex - 0.8, ez + 0.4, 3.0, 0.2, (0.8, 0.0))
        self.until(lambda: g.phase == "win", (0.8, 0.0))
        self.run(0.3)
        self.closer(ex - 0.6, ez + 0.3)


    # ------------------------------------------------------------------ the interface
    def won(self, i: int, left: float, got: int, falls: int = 0, best: float | None = None, seconds: float = 3.2, mode: str = "Courses") -> None:
        """Course ``i`` won with this share of the time left and so many gems."""
        self.open(i, left, got, mode)
        g = self.g
        g.falls = falls
        if best is not None:
            g._prog()[str(i)] = {"stars": 1, "time": best, "score": 100}
        ex, ez = g.course.exit
        self.put(ex + 0.5, ez + 0.5)
        self.until(lambda: g.phase == "win")
        self.run(seconds)
        self.shown()

    def ui_arrive(self) -> None:
        """Back in the course select with a new star, and a course that has just opened."""
        self.begin(cleared=7)
        g = self.g
        g.data["seen"] = [3, 2, 3, 1, 2, 3, 0, 0, 0, 0, 0, 0]
        g.sel = 6
        g._enter_select()
        self.run(0.7)
        self.run(0.62)
        self.shown()

    def ui_shut(self) -> None:
        self.locked()

    def ui_title(self) -> None:
        self.begin(cleared=4)
        self.g.load_course(4)
        self.wait()
        self.until(lambda: self.g.view.risen > 0.74)
        self.shown()

    def ui_first(self) -> None:
        self.ready()

    def ui_touch(self) -> None:
        self.begin(cleared=2)
        self.g.load_course(2)
        self.wait()
        self.g.input.last_device = "touch"
        self.run(2.0)
        self.shown()

    def ui_flying(self) -> None:
        self.open(1, 0.72, got=1)
        g = self.g
        g._prog()["1"] = {"stars": 2, "time": 17.0, "score": 100}
        cell = min(g.marble.gems, key=lambda c: abs(c[0] - 11))
        self.put(cell[0] + 0.5 - 0.95, cell[1] + 0.5, 3.6, 0.0, (0.7, 0.0))
        self.until(lambda: cell not in g.marble.gems, (0.9, 0.0))
        self.run(0.5, (0.9, 0.0))
        self.shown()

    def ui_taken(self) -> None:
        self.fall()

    def ui_starless(self) -> None:
        """The hand has just passed the star."""
        self.open(4, got=3)
        self.g.time_left = self.g.star + 0.3
        self.put(9.0, 4.4, 3.0, 0.2, (0.6, 0.1))
        self.until(lambda: not self.g.in_time, (0.3, 0.0))
        self.run(0.26, (0.3, 0.0))
        self.shown()

    def ui_hint(self) -> None:
        self.open(8, got=2)
        g = self.g
        g.time_left = g.star - 6.0
        g._prog()["8"] = {"stars": 2, "time": 14.0, "score": 100}
        self.put(9.6, 6.0, 1.0, 0.3)
        g.in_time = g.view.hud.mark_on = False
        g.view.hud.tip_wait = 0.0
        self.run(1.0, (0.3, 0.1))
        self.shown()

    def ui_seconds_left(self) -> None:
        self.low()

    def ui_full(self) -> None:
        """Every gem is in, and the third star with them."""
        self.open(6, 0.78, got=7)
        g = self.g
        cell = next(iter(g.marble.gems))
        self.put(cell[0] + 0.5 - 0.7, cell[1] + 0.5, 3.0, 0.0, (0.7, 0.0))
        self.until(lambda: not g.marble.gems, (0.9, 0.0))
        self.run(0.86, (0.2, 0.0))
        self.shown()

    def ui_pad(self) -> None:
        """Time Attack with a gamepad, before the first tilt."""
        self.begin("Time Attack", cleared=11)
        self.wait()
        self.g.input.last_device = "gamepad"
        self.run(2.0)
        self.shown()

    def ui_three(self) -> None:
        self.won(4, 0.72, 4, best=20.8)

    def ui_two(self) -> None:
        self.won(9, 0.78, 6, falls=1, best=15.2)

    def ui_one(self) -> None:
        self.won(7, 0.78, 6, falls=2, seconds=1.5)

    def ui_late(self) -> None:
        """The clock ran out most of the way there."""
        self.open(10, 0.02, got=3)
        g = self.g
        g.falls = 0
        self.put(14.5, 7.6, 0.6, 0.1)
        self.until(lambda: g.phase == "lose")
        self.run(2.4)
        self.shown()

    def ui_lap(self) -> None:
        self.open(10, 0.5, got=3, mode="Time Attack")
        g = self.g
        g.ta_idx, g.ta_ms, g.ta_gems = 10, 238400, 31
        ex, ez = g.course.exit
        self.put(ex + 0.5, ez - 0.4, 0.0, 2.4, (0.0, 0.8))
        self.until(lambda: g.phase == "next", (0.0, 0.8))
        self.run(0.4)
        self.shown()

    def ui_sheet(self) -> None:
        self.results()

    def cover(self) -> None:
        """The marble beside the last gem, almost home, from closer than the game ever gets; a little darker than the
        game, to stand out small."""
        from dataclasses import replace

        from arcadium.engine.renderer3d import Camera
        from arcadium.games.marble_tilt import art3d

        self.open(1, 0.6)
        g = self.g
        g.view.show_hud = False
        world = art3d.WORLDS[g.course.world]
        look = art3d.LOOKS[world]
        art3d.LOOKS[world] = replace(look, post={**look.post, "exposure": 0.86 * look.post.get("exposure", 1.0), "contrast": 1.12, "vignette": 0.5})
        w, h = g.course.w / 2, g.course.h / 2
        camera = Camera(position=(10.7 - w, 4.5, 11.5 - h), target=(13.5 - w, -0.1, 7.15 - h), fov=32, near=0.3, far=260.0)
        g.view.camera = lambda *_a: camera
        self.put(12.0, 7.5, 3.0, 0.4, (0.5, 0.1))
        self.run(0.35, (0.5, 0.1))
        self.shown()
        art3d.LOOKS[world] = look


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
