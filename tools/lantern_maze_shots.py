"""Play Lantern Maze's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/lantern_maze_shots.py                      # 1920x1080, into ./lantern-maze-shots
    python tools/lantern_maze_shots.py --size 2560x1440 --out shots
    python tools/lantern_maze_shots.py --headless           # offscreen (for checking the tool)
    python tools/lantern_maze_shots.py --only portal,dive   # just these; the sheet uses what is already in OUT
    python tools/lantern_maze_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/lantern_maze_shots.py --interface          # the HUD's moments instead (interface.png)
    python tools/lantern_maze_shots.py --cover              # remake the launcher's cover art

The game is the real one, on real mazes: the first step, a floor of each of the five places, a crystal on its way into
the lantern, the portal, the way through it and the floor on the other side, the last of the oil, Hardcore, the lantern
going out, and the results. In a window it walks for two seconds at each and prints the frame rate, with the longest
frame while the floors change. ``--feel`` stages the moments the motion and effects are for: the lantern flung round by
a quick turn, a crystal that wakes and one that is caught, rings on the water, who else lives down there, stone dust,
the portal's call and the rush into it, and a flame that smokes and is shaken. ``--interface`` stages the start panel for
each device, a hint, points and oil on their way to where they are counted, a floor cleared and the next one's title, a
touch screen's buttons, the last of the oil, a new best, the look back at the end, and the results. ``--cover`` renders
without the HUD into ``arcadium/assets/covers`` (use a size of 2560x1440 for it). Uses a fresh save folder inside OUT, so
your own progress is never touched.
"""

from __future__ import annotations

import argparse
import datetime
import math
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NAMES = ("start", "cellars", "crystal", "cisterns", "deep", "portal", "dive", "next", "low", "hardcore", "out", "results")
FEEL = ("turn", "wake", "caught", "moth", "mouse", "leaves", "rings", "bats", "dust", "rush", "smoke", "shaken")
INTERFACE = ("start", "start_pad", "start_touch", "tip", "points", "flying", "cleared", "title", "touch", "low_oil", "best", "unroll", "look_back",
             "look_back_daily", "results")
CLOSE = {"moth": (0.66, 0.66), "mouse": (0.52, 0.75), "leaves": (0.46, 0.53), "dust": (0.52, 0.36)}   # small things: the sheet looks closer, round here
STEP = 1 / 20


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="lantern-maze-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--only", help="which moments, separated by commas (all of them)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage the HUD's moments (interface.png)")
    p.add_argument("--cover", action="store_true", help="render the launcher's cover art into arcadium/assets/covers")
    args = p.parse_args(argv)
    names, sheet = ((FEEL, "feel.png") if args.feel else (INTERFACE, "interface.png") if args.interface else
                    (("cover",), None) if args.cover else (NAMES, "floors.png"))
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
    app.storage.game("lantern_maze")["seen_help"] = True
    stage = Stager(app, by_id("lantern_maze"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        getattr(stage, name)()
        img = app.engine.read()
        shot = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        path = out / f"{name}.png"
        if name == "cover":
            from arcadium.gfx import covers

            path = covers.path("lantern_maze")
            path.parent.mkdir(parents=True, exist_ok=True)
            shot = pygame.transform.smoothscale(shot, (960, 540))
        pygame.image.save(shot, str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    if sheet is None:
        return 0
    done = [out / f"{n}.png" for n in names]
    if all(f.exists() for f in done):
        _sheet(pygame, [_closer(pygame.image.load(str(f)), CLOSE.get(f.stem)) for f in done], out / sheet)
        print(f"sheet: {out / sheet}")
    return 0


class Stager:
    """Walks a floor up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = self.worst = None

    def rate(self) -> str:
        fps = "" if self.fps is None else f"{self.fps:.0f} fps, "
        return fps if self.worst is None else f"{fps}longest frame {self.worst * 1000:.0f} ms, "

    # ------------------------------------------------------------------ helpers
    def open(self, floor: int = 1, seed: int = 5, mode: str = "Explorer", fuel: float = 80.0, score: int = 0, got: int = 0,
             daily: bool = False, device: str = "keyboard") -> None:
        """A run whose mazes come from ``seed``, already down to ``floor``."""
        from arcadium.core.progress import DailyChallenge
        from arcadium.games.lantern_maze.hud3d import TIPS

        self.fps = self.worst = None
        self.app.launch(self.info, mode, daily=DailyChallenge(datetime.date(2026, 1, 1), self.info.id, mode, seed))
        g = self.g = self.app.current_game
        g.input.last_device = device                        # whatever the moment before was played with
        if not daily:
            g.daily = None                                  # it only brought the seed
        self.app.step(1)
        while not g.view.loaded:
            self.app.step(1)
            time.sleep(0.005)
        if floor > 1:
            g.floor = floor - 1
            g._new_floor()
            g.banner_t, g.started = 0.0, True
        g.fuel, g.score, g.crystals_got = fuel, score, got
        g.view.hud.jump()
        g.view.hud.tips_done |= set(TIPS)

    def run(self, seconds: float) -> None:
        """Play on (without rendering the 3D scene, when there is no window to show it in)."""
        if not self.headless:
            self.app.step(max(1, round(seconds * 60)))
            return
        r = self.g.view.r
        r.render = lambda _frame: None
        self.app.step(max(1, round(seconds / STEP)), STEP)
        del r.render

    def finish(self, seconds: float = 0.8) -> None:
        """Let the light settle, and measure the frame rate in a window. The last frame is drawn, without the trophy
        notices a fresh save would show."""
        g = self.g
        fuel = g.fuel
        if self.headless:
            self.run(seconds)
        else:
            t0 = time.perf_counter()
            self.app.step(120)
            self.fps = 120 / (time.perf_counter() - t0)
        g.fuel = fuel
        self.app.toasts.items.clear()
        self.app.step(1)

    def until(self, met) -> None:
        """Play on until ``met()``, keeping the longest frame."""
        while not met():
            t0 = time.perf_counter()
            self.run(1 / 60)
            if not self.headless:
                self.worst = max(self.worst or 0.0, time.perf_counter() - t0)

    def stand(self, cell: tuple, ang: float, ahead: float = 0.0) -> None:
        """Walk to a cell the shortest way, seeing what there is to see, and look along ``ang``."""
        g = self.g
        lv = g.level
        back = lv._bfs(cell)
        at = lv.start
        while True:
            g.px, g.py = at[0] + 0.5, at[1] + 0.5
            g._reveal()
            if at == cell:
                break
            at = min(lv.neighbors(*at), key=back.__getitem__)
        g.px, g.py, g.ang = g.px + math.cos(ang) * ahead, g.py + math.sin(ang) * ahead, ang
        g.view.back = 0.0

    def before(self, target: tuple, steps: int, pick: int = 0) -> tuple:
        """A cell from which ``target`` is straight ahead, ``steps`` cells on, and the way to look."""
        lv = self.g.level
        found = []
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            for far in range(steps, 0, -1):
                line = [(target[0] - dx * k, target[1] - dy * k) for k in range(1, far + 1)]
                if all(lv.open(*c) for c in line):
                    found.append((far, line[-1], math.atan2(dy, dx)))
                    break
        found.sort(reverse=True)
        _far, cell, ang = found[min(pick, len(found) - 1)]
        return cell, ang

    def crystals(self, kind: int | None = None) -> list:
        """The floor's crystals, those down a long hall first."""
        cells = [(int(c[0]), int(c[1])) for c in self.g.crystals if kind is None or c[2] == kind]
        far = lambda t: -math.dist(self.before(t, 6)[0], t)  # noqa: E731
        return sorted(cells, key=far)

    # ------------------------------------------------------------------ the moments
    def start(self) -> None:
        self.open(fuel=100.0)
        self.run(0.6)
        self.app.toasts.items.clear()
        self.app.step(1)

    def cellars(self) -> None:
        self.open(6, 3, fuel=64.0, score=1130, got=9)
        self.stand(*self.before(self.crystals()[0], 3))
        self.finish()

    def crystal(self) -> None:
        """One just picked up, flying into the lantern."""
        self.open(3, 8, fuel=58.0, score=610, got=5)
        target = self.crystals(1)[0]
        cell, ang = self.before(target, 2)
        self.stand(cell, ang)
        self.finish()
        c = next(c for c in self.g.crystals if (int(c[0]), int(c[1])) == target)
        self.g.px, self.g.py = c[0] - 0.7 * math.cos(ang), c[1] - 0.7 * math.sin(ang)
        self.run(0.3)
        self.g.px, self.g.py = c[0] - 0.54 * math.cos(ang), c[1] - 0.54 * math.sin(ang)
        self.app.step(8)

    def cisterns(self) -> None:
        self.open(8, 11, fuel=71.0, score=2380, got=16)
        self.stand(*self.before(self.crystals()[1], 4))
        self.finish()

    def deep(self) -> None:
        self.open(16, 6, fuel=88.0, score=9240, got=41)
        self.stand(*self.before(self.crystals()[0], 3))
        self.finish()

    def _portal(self, floor: int, seed: int, steps: int, **kw) -> None:
        self.open(floor, seed, **kw)
        self.stand(*self.before(self.g.level.exit, steps))

    def portal(self) -> None:
        self._portal(5, 2, 2, fuel=47.0, score=1840, got=12)
        self.finish()

    def _through(self) -> None:
        """Into the portal, straight ahead."""
        g = self.g
        self.run(0.4)
        ex, ey = g.level.exit_pos()
        g.px, g.py = ex - 0.59 * math.cos(g.ang), ey - 0.59 * math.sin(g.ang)
        self.until(lambda: g.state == "cleared")

    def dive(self) -> None:
        self._portal(5, 2, 2, fuel=47.0, score=1840, got=12)
        self._through()
        self.until(lambda: self.g.state_t > 0.36)
        self.app.toasts.items.clear()
        self.app.step(1)

    def next(self) -> None:
        """The floor on the other side."""
        self._portal(5, 2, 2, fuel=47.0, score=1840, got=12)
        self._through()
        self.until(lambda: self.g.floor == 6)
        self.until(lambda: self.g.state == "play" and self.g.banner_t < 1.7)     # its title is up
        self.app.toasts.items.clear()
        self.app.step(1)

    def low(self) -> None:
        """Nearly out, with a crystal in sight."""
        self.open(9, 4, fuel=7.0, score=3410, got=21)
        self.stand(*self.before(self.crystals()[0], 3))
        self.finish()

    def hardcore(self) -> None:
        self._portal(7, 9, 3, mode="Hardcore", fuel=61.0, score=1720, got=14)
        self.finish()

    def out(self) -> None:
        """The flame going."""
        self.open(4, 3, fuel=80.0, score=930, got=8)
        self.stand(*self.before(self.crystals()[0], 3))
        self.run(0.5)
        self.g.fuel = 0.01
        self.until(lambda: self.g.state == "dying" and self.g.state_t > 0.75)
        self.app.toasts.items.clear()
        self.app.step(1)

    def results(self) -> None:
        self.open(4, 3, fuel=0.01, score=930, got=8)
        self.g.walked, self.g.best_chain = 214.0, 3
        self.until(lambda: self.app.top is not self.g)
        while not self.app.top.covers_below:                # drawn: the results blur what is behind them until they are open
            self.app.step(1, STEP)
        self.run(1.7)
        self.app.toasts.items.clear()
        self.app.step(2)

    # ------------------------------------------------------------------ the feel of it
    def play(self, seconds: float) -> None:
        """Play on in small steps, whether they are shown or not: the lantern swings as it does in the game."""
        r, step = self.g.view.r, 1 / 30 if self.headless else 1 / 60
        if self.headless:
            r.render = lambda _frame: None
        self.app.step(round(seconds / step), step)
        r.__dict__.pop("render", None)

    def shown(self) -> None:
        self.app.toasts.items.clear()
        self.app.step(1, 1 / 60)

    def alone(self, seconds: float = 0.6) -> None:
        """Wait with nobody about, until the light has settled."""
        self.g.started = True
        self.play(seconds)
        self.g.view.life.clear()
        self.g.view.life.next = 99.0

    def turn(self) -> None:
        """Round on your heel: the lantern hasn't caught up."""
        self.open(1, 21, fuel=92.0, score=120, got=1)
        self.stand(*self.before(self.g.level.exit, 5))
        self.g.ang += math.pi
        self.alone()
        self.g._turn_round()
        self.play(0.2)
        self.shown()

    def wake(self) -> None:
        self.open(1, 14, fuel=84.0, score=140, got=2)
        self.stand(*self.before(self.crystals(1)[0], 2), ahead=0.95)
        self.alone(1.4)
        self.shown()

    def caught(self) -> None:
        self.open(9, 9, fuel=58.0, score=610, got=5)
        target = self.crystals(1)[0]
        self.stand(*self.before(target, 2))
        self.alone()
        c = next(c for c in self.g.crystals if (int(c[0]), int(c[1])) == target)
        a = self.g.ang
        self.g.px, self.g.py = c[0] - 0.54 * math.cos(a), c[1] - 0.54 * math.sin(a)
        self.play(0.2)
        self.shown()

    def _visit(self, who: str, seconds: float, steps: int = 6) -> None:
        g = self.g
        self.alone()
        for t in sorted((*self.crystals(), g.level.exit), key=lambda t: -math.dist(self.before(t, 7)[0], t)):
            self.stand(*self.before(t, steps))
            if g.view.life.visit(who, g.level, g.px, g.py, g.ang):
                break
        self.play(seconds)
        self.shown()

    def moth(self) -> None:
        self.open(5, 3, fuel=77.0, score=1510, got=11)
        self._visit("moth", 3.1)

    def mouse(self) -> None:
        self.open(2, 6, fuel=81.0, score=310, got=3)
        self._visit("mouse", 0.75)

    def leaves(self) -> None:
        self.open(3, 5, fuel=86.0, score=560, got=6)
        self.stand(*self.before(self.crystals()[0], 4))
        self.alone(1.2)
        self.shown()

    def rings(self) -> None:
        self.open(4, 7, fuel=83.0, score=870, got=8)
        cell, ang = self.before(self.crystals()[0], 4)
        self.stand(cell, ang)
        self.alone(2.2)
        g = self.g
        fx = g.view.fx3d
        for far, aside, wait in ((3.6, 0.5, 0.0), (5.4, -0.7, 0.12), (4.4, -0.2, 0.3)):
            self.play(wait)
            fx.drip((g.px * 3 + math.cos(ang) * far - math.sin(ang) * aside), (g.py * 3 + math.sin(ang) * far + math.cos(ang) * aside), 1.2)
        fx.ripple(g.px * 3, g.py * 3, 3.4, 1.0)
        self.play(0.62)
        self.shown()

    def bats(self) -> None:
        self.open(16, 4, fuel=93.0, score=9210, got=37)
        self._visit("bats", 2.1, 7)

    def dust(self) -> None:
        self.open(9, 6, fuel=90.0, score=2070, got=15)
        self.stand(*self.before(self.crystals()[0], 4))
        self.alone()
        g = self.g
        g.view.fx3d.trickle(g.px * 3 + math.cos(g.ang) * 4.6 - math.sin(g.ang) * 0.4, g.py * 3 + math.sin(g.ang) * 4.6 + math.cos(g.ang) * 0.4)
        self.play(0.85)
        self.shown()

    def rush(self) -> None:
        self._portal(6, 5, 2, fuel=52.0, score=1980, got=13)
        self.alone(0.4)
        g = self.g
        ex, ey = g.level.exit_pos()
        g.px, g.py = ex - 0.59 * math.cos(g.ang), ey - 0.59 * math.sin(g.ang)
        self.play(0.3)
        self.shown()

    def smoke(self) -> None:
        self.open(5, 8, fuel=5.0, score=1640, got=12)
        self.stand(*self.before(self.crystals()[0], 3))
        self.alone(1.6)
        self.g.fuel = 4.0
        self.shown()

    def shaken(self) -> None:
        self.open(1, 11, fuel=80.0, score=930, got=8)
        self.stand(*self.before(self.crystals()[0], 3))
        self.alone()
        self.g.fuel = 0.01
        self.play(0.62)
        self.shown()


    # ------------------------------------------------------------------ the interface
    def start_pad(self) -> None:
        self.open(mode="Hardcore", seed=9, fuel=100.0, daily=True, device="gamepad")
        self.play(0.8)
        self.shown()

    def start_touch(self) -> None:
        self.app.storage.game_data("lantern_maze")["deepest"] = {"Explorer": 6}
        self.open(seed=14, fuel=100.0, device="touch")
        self.play(0.8)
        self.shown()

    def tip(self) -> None:
        """At a dead end, for the first time."""
        self.open(1, 8, fuel=83.0, score=20, got=2)
        g = self.g
        lv = g.level
        end = max((c for c in lv.dead_ends() if c not in (lv.start, lv.exit)), key=lv.dist.__getitem__)
        x, y = next(lv.neighbors(*end))
        self.stand(end, math.atan2(end[1] - y, end[0] - x), ahead=-0.4)
        g.view.hud.tips_done.discard("turn")
        self.alone(1.6)
        self.shown()

    def _pick(self, n: int, wait: float) -> None:
        """Pick up ``n`` crystals one after another."""
        g = self.g
        for i in range(n):
            if i:
                self.play(0.9)
            target = self.crystals()[0]
            self.stand(*self.before(target, 2))
            if not i:
                self.alone()
            c = next(c for c in g.crystals if (int(c[0]), int(c[1])) == target)
            g.px, g.py = c[0] - 0.54 * math.cos(g.ang), c[1] - 0.54 * math.sin(g.ang)
        self.play(wait)
        self.shown()

    def points(self) -> None:
        self.open(3, 9, fuel=52.0, score=560, got=6)
        self._pick(1, 0.5)

    def flying(self) -> None:
        self.open(5, 9, fuel=41.0, score=1480, got=13)
        self._pick(3, 0.7)

    def _cross(self, met) -> None:
        self._portal(3, 5, 2, fuel=47.0, score=840, got=9)
        self.alone(0.4)
        g = self.g
        ex, ey = g.level.exit_pos()
        g.px, g.py = ex - 0.59 * math.cos(g.ang), ey - 0.59 * math.sin(g.ang)
        for _ in range(120):
            self.play(1 / 30)
            if met(g):
                break
        self.shown()

    def cleared(self) -> None:
        self._cross(lambda g: g.state == "cleared" and g.state_t > 1.0)

    def title(self) -> None:
        self._cross(lambda g: g.state == "play" and g.floor == 4 and g.banner_t < 1.5)

    def touch(self) -> None:
        self.open(6, 5, fuel=66.0, score=1730, got=15, device="touch")
        self.stand(*self.before(self.crystals()[1], 4))
        self.alone(1.0)
        self.shown()

    def low_oil(self) -> None:
        self.open(4, 12, fuel=9.0, score=1210, got=10)
        self.stand(*self.before(self.crystals()[0], 4))
        self.g.view.hud.tips_done.discard("low")
        self.alone(1.4)
        self.g.fuel = 7.6
        self.shown()

    def best(self) -> None:
        """Past the best score, with the floor's last crystal."""
        self.app.storage.submit("lantern_maze", 1500, "Explorer", True)
        self.open(5, 13, fuel=63.0, score=1495, got=12)
        del self.g.crystals[1:]
        self._pick(1, 1.5)

    def _lost(self, floor: int, seed: int, steps: int, seconds: float, **kw) -> None:
        """Wander about until the oil is gone, and wait for the map."""
        self.open(floor, seed, **kw)
        g, rng = self.g, random.Random(seed)
        lv, hud = g.level, g.view.hud
        at, trail, seen = lv.start, [lv.start], {lv.start}
        while len(seen) < steps:                            # as one does: on into the dark, and back from every dead end
            new = [n for n in lv.neighbors(*at) if n not in seen and n != lv.exit]
            if new:
                at = rng.choice(new)
                trail.append(at)
                seen.add(at)
            else:
                trail.pop()
                at = trail[-1]
            g.px, g.py = at[0] + 0.5, at[1] + 0.5
            g._reveal()
            hud.route.append((g.px, g.py))
            for c in list(g.crystals):
                if (int(c[0]), int(c[1])) == at:
                    g.crystals.remove(c)
        g.walked, g.best_chain = 2.0 * steps, 3
        self.alone(0.3)
        g.fuel = 0.01
        while hud.end_t < seconds:
            self.play(1 / 30)
        self.shown()

    def unroll(self) -> None:
        self._lost(4, 6, 62, 1.15, score=1260, got=13)

    def look_back(self) -> None:
        self.app.storage.game_data("lantern_maze")["deepest"] = {"Explorer": 6}
        self._lost(7, 4, 118, 3.2, score=2310, got=24)

    def look_back_daily(self) -> None:
        self._lost(6, 11, 74, 3.2, score=1890, got=17, daily=True, mode="Hardcore")

    def cover(self) -> None:
        """The portal in the halls the forest has got into, a crystal by the way and the lantern held up, without the
        HUD; a little darker than the game, to stand out small."""
        from dataclasses import replace

        from arcadium.games.lantern_maze import art3d

        self._portal(7, 4, 4, fuel=100.0)
        g = self.g
        g.view.show_hud = False
        place = g.view.place
        art3d.PLACES[place.key] = replace(place, post={**place.post, "exposure": 0.75, "vignette": 0.8, "bloom": 0.2, "contrast": 1.15})
        c, s = math.cos(g.ang), math.sin(g.ang)
        g.px, g.py = g.px + c * 1.95, g.py + s * 1.95
        g.crystals = [[g.px + c * 0.72 + s * 0.36, g.py + s * 0.72 - c * 0.36, 0]]
        g.ang -= 0.05
        self.alone(1.2)
        self.shown()
        art3d.PLACES[place.key] = place


def _closer(shot, at, k: float = 0.5):
    """The part of a picture round ``at`` (0 to 1 across and down), ``k`` of its size; all of it without ``at``."""
    if at is None:
        return shot
    w, h = shot.get_size()
    cw, ch = round(w * k), round(h * k)
    return shot.subsurface((max(0, min(w - cw, round(at[0] * w - cw / 2))), max(0, min(h - ch, round(at[1] * h - ch / 2))), cw, ch))


def _sheet(pygame, shots, path, cols: int = 3) -> None:
    w, h = 960, 540
    rows = (len(shots) + cols - 1) // cols
    sheet = pygame.Surface((w * cols, h * rows))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w, h)), ((i % cols) * w, (i // cols) * h))
    pygame.image.save(sheet, str(path))


if __name__ == "__main__":
    raise SystemExit(main())
