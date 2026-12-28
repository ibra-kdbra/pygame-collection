"""Play Astro Drift's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/astro_drift_shots.py                      # 1920x1080, into ./astro-drift-shots
    python tools/astro_drift_shots.py --size 2560x1440 --out shots
    python tools/astro_drift_shots.py --headless           # offscreen (for checking the tool)
    python tools/astro_drift_shots.py --only trip,forge    # just these; the sheet uses what is already in OUT

The game is the real one: before the first move, the five places with their rocks and saucers, a rock and a saucer going to
pieces, losing a ship and getting the next, a jump, a wave done with, the way to another place, the next wave's rocks on their
way up, thirty rocks at once, a finger on a touch screen, and the results. In a window it draws two seconds of each and prints
the frame rate. Uses a fresh save folder inside OUT, so your own progress is never touched.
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

NAMES = ("ready", "rings", "thaw", "forge", "reef", "crowd", "split", "wreck", "jump", "lost", "back", "clear", "trip", "rise", "dawn", "home", "thumb", "results")
STEP = 1 / 60


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="astro-drift-shots", help="folder for the screenshots")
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
    app.storage.game("astro_drift")["seen_help"] = True
    stage = Stager(app, by_id("astro_drift"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        getattr(stage, name)()
        img = app.engine.read()
        path = out / f"{name}.png"
        pygame.image.save(pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB"), str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in NAMES]
    if all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / "drift.png")
        print(f"sheet: {out / 'drift.png'}")
    return 0


class Stager:
    """Brings a game up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, wave: int = 1, mode: str = "Classic", score: int = 0, rocks=(), saucers=(), ship=(640, 380, -1.4, 0), seed: int = 5, lives: int = 3,
              device: str = "keyboard", best: int = 38460, started: bool = True, left: float | None = None) -> None:
        """A game that has got as far as ``wave``, with so many ``rocks`` on the field (size, x, y, way in degrees, speed), ``saucers`` (large?, x, y) and
        the ``ship`` (x, y, way in radians, speed)."""
        from arcadium.games.astro_drift import game as rules

        self.fps = None
        self.app.storage.submit("astro_drift", best, mode)
        random.seed(seed)
        self.app.launch(self.info, mode)
        g = self.g = self.app.current_game
        g.input.release_all()
        g.input.last_device = device
        view = g.view
        g.wave, g.score, g.lives, g.started, g.saucer_t = wave, score, lives, started, 99.0
        g.next_life = (score // rules.EXTRA_LIFE_EVERY + 1) * rules.EXTRA_LIFE_EVERY
        if left is not None:
            g.zen_left, g.mult = left, 2.4 if score else 1.0
        if rocks:
            dice = random.Random(seed)
            g.rocks = [rules.Rock(x, y, math.cos(math.radians(a)) * v, math.sin(math.radians(a)) * v, size, dice) for size, x, y, a, v in rocks]
        for big, x, y in saucers:
            s = rules.Saucer(big, True, y, random.Random(seed))
            s.x, s.t, s.turn_t, s.shot_t = x, 1.0, 9.0, 0.35
            g.saucers.append(s)
        x, y, g.sang, speed = ship
        g.sx, g.sy, g.svx, g.svy = x, y, math.cos(g.sang) * speed, math.sin(g.sang) * speed
        view.here = view.where()
        view.kit.want(view.here, None)
        while not view.loaded or view.dawn < 1.0 or not (view.kit.warm(("rocks", view.here)) and view.kit.warm(("sky", view.here))):
            view.loaded = view.kit.get_ready(view.here, g.zen, 0.01)
            view.dawn = 1.0
            time.sleep(0.005)
        view.fx.look, view.hud.shown, view.hud.news = view.look, float(score), None
        self.app.engine._fade = 0.0

    def run(self, seconds: float, fire: bool = False, thrust: bool = False, turn: float = 0.0, safe: bool = True) -> None:
        """Play on (without rendering the 3D scene, when there is no window). ``safe``: whatever comes."""
        g = self.g
        if self.headless:
            g.view.shoot = lambda *_a: None
        g._controls = lambda: {"rot": turn, "thrust": thrust, "brake": False, "fire": fire, "jump": False, "aim": None, "any": False}
        for _ in range(max(1, round(seconds / STEP))):
            if safe and g.alive:
                g.invuln = max(g.invuln, 0.05)
            self.app.step(1, STEP)
        g.__dict__.pop("_controls", None)
        g.view.__dict__.pop("shoot", None)

    def shown(self, thrust: bool = False) -> None:
        """A last frame for the picture, without the trophy notices a fresh save would show."""
        g = self.g
        if not self.headless:
            t0 = time.perf_counter()
            for _ in range(120):
                self.app.draw()
            self.fps = 120 / (time.perf_counter() - t0)
        if g.alive and g.invuln < 0.1:
            g.invuln = 0.0
        self.app.toasts.items.clear()
        g._controls = lambda: {"rot": 0.0, "thrust": thrust, "brake": False, "fire": False, "jump": False, "aim": None, "any": False}
        self.app.step(1, 1 / 480)
        g.__dict__.pop("_controls", None)

    # ------------------------------------------------------------------ the moments
    def ready(self) -> None:
        self.begin(started=False)
        self.run(1.0)
        self.shown()

    def rings(self) -> None:
        self.begin(2, score=4260, seed=11, ship=(520, 430, -0.42, 150), saucers=[(True, 900, 170)], rocks=[
            (0, 190, 200, 20, 40), (0, 402, 610, 200, 50), (0, 860, 356, 100, 30), (0, 1190, 520, 160, 46), (1, 610, 150, 330, 90), (1, 300, 400, 80, 80), (1, 1080, 330, 200, 80),
            (2, 720, 560, 40, 150), (2, 460, 250, 120, 140), (2, 960, 610, 250, 140), (0, 700, 716, 350, 40)])
        self.run(0.62, fire=True, thrust=True)
        self.shown(thrust=True)

    def thaw(self) -> None:
        self.begin(5, score=17850, seed=5, ship=(760, 420, 2.6, 120), saucers=[(False, 200, 200)], rocks=[
            (0, 400, 300, 40, 46), (0, 1010, 250, 160, 40), (0, 880, 620, 250, 50), (0, 170, 560, 10, 40), (1, 560, 170, 80, 90), (1, 1130, 470, 220, 90), (1, 520, 560, 300, 80),
            (2, 300, 420, 200, 150), (2, 760, 210, 90, 140), (2, 1190, 640, 180, 150), (0, 1262, 130, 200, 40)])
        self.run(0.7, fire=True, thrust=True)
        self.shown(thrust=True)

    def forge(self) -> None:
        self.begin(8, score=41200, seed=7, ship=(450, 500, -0.8, 200), saucers=[(True, 940, 560)], rocks=[
            (0, 250, 220, 30, 50), (0, 690, 230, 140, 50), (0, 960, 330, 210, 40), (1, 380, 640, 300, 90), (1, 820, 520, 120, 100), (1, 1180, 200, 60, 80), (1, 160, 440, 20, 90),
            (2, 560, 330, 200, 150), (2, 640, 620, 330, 160), (2, 1100, 420, 170, 160), (0, 1210, 690, 200, 40), (2, 420, 130, 40, 150)])
        self.run(0.7, fire=True, thrust=True)
        self.shown(thrust=True)

    def reef(self) -> None:
        self.begin(11, score=76350, seed=9, ship=(760, 320, 2.9, 170), saucers=[(False, 1000, 500)], rocks=[
            (0, 300, 330, 40, 50), (0, 520, 590, 280, 50), (0, 960, 180, 170, 50), (0, 1180, 380, 190, 40), (1, 190, 560, 30, 90), (1, 560, 170, 100, 90), (1, 860, 620, 220, 100),
            (2, 420, 210, 60, 160), (2, 760, 500, 320, 170), (2, 1090, 660, 200, 160), (2, 130, 160, 10, 150), (1, 700, 4, 90, 80)])
        self.run(0.7, fire=True, thrust=True)
        self.shown(thrust=True)

    def crowd(self, n: int = 30) -> None:
        """As many as a late wave has when its large rocks have been split."""
        rng, rocks = random.Random(21), []
        while len(rocks) < n:
            size = len(rocks) % 3
            x, y = rng.uniform(20, 1260), rng.uniform(20, 700)
            if math.hypot(x - 640, y - 390) > 150 and all(math.hypot(x - a, y - b) > (76, 54, 44)[size] for _s, a, b, *_r in rocks):
                rocks.append((size, x, y, rng.uniform(0, 360), (50, 110, 180)[size]))
        self.begin(16, score=128400, seed=21, ship=(640, 390, 1.2, 60), saucers=[(True, 200, 160), (False, 1000, 600)], rocks=rocks)
        self.run(0.5, fire=True)
        self.shown()

    def split(self) -> None:
        """A large rock goes to pieces."""
        self.begin(3, score=9120, seed=4, ship=(560, 460, -0.5, 90), rocks=[
            (0, 760, 350, 210, 40), (0, 250, 230, 40, 46), (0, 1090, 560, 200, 40), (1, 1010, 190, 150, 90), (1, 330, 590, 340, 90), (2, 560, 200, 60, 150), (2, 890, 640, 260, 150)])
        self.run(0.2)
        g = self.g
        g._break_rock(g.rocks[0], math.cos(-0.5), math.sin(-0.5), True)
        self.run(0.2)
        self.shown()

    def wreck(self) -> None:
        """And a large saucer."""
        self.begin(5, score=21350, seed=6, ship=(520, 500, -0.6, 90), saucers=[(True, 770, 330)], rocks=[
            (0, 240, 260, 40, 46), (0, 1090, 590, 200, 40), (1, 1040, 180, 150, 90), (1, 300, 610, 340, 90), (2, 520, 190, 60, 150), (0, 640, 690, 0, 40)])
        self.run(0.1)
        self.g._kill_saucer(self.g.saucers[0])
        self.run(0.3)
        self.shown()

    def jump(self) -> None:
        """Out of here."""
        self.begin(9, score=52880, seed=8, ship=(610, 400, -0.6, 0), rocks=[
            (0, 760, 330, 160, 60), (0, 500, 520, 320, 60), (0, 520, 270, 60, 60), (1, 720, 520, 210, 90), (1, 250, 420, 10, 100), (2, 660, 230, 120, 150), (0, 1050, 560, 200, 50), (1, 1090, 220, 150, 90)])
        self.run(0.1)
        self.g._jump()
        self.run(0.12)
        self.shown()

    def lost(self) -> None:
        self.begin(6, score=24900, seed=8, ship=(700, 420, -0.5, 160), rocks=[
            (0, 760, 380, 160, 40), (0, 260, 250, 40, 46), (0, 1080, 590, 200, 40), (1, 1010, 190, 150, 90), (1, 330, 590, 340, 90), (2, 520, 220, 60, 150), (2, 920, 640, 260, 150)])
        self.run(0.1)
        self.g._break_rock(self.g.rocks[0], self.g.svx, self.g.svy, False)
        self.g._kill_ship()
        self.run(0.34, safe=False)
        self.shown()

    def back(self) -> None:
        self.begin(6, score=24900, seed=8, ship=(700, 420, -0.5, 160), rocks=[
            (0, 260, 250, 40, 46), (0, 1080, 590, 200, 40), (1, 1010, 190, 150, 90), (1, 330, 590, 340, 90), (2, 520, 180, 200, 60), (2, 920, 640, 260, 60)])
        self.run(0.1)
        self.g._kill_ship()
        while not self.g.alive:
            self.run(STEP, safe=False)
        self.run(0.22, safe=False)
        self.shown()

    def _last_rock(self, wave: int, score: int, seconds: float) -> None:
        self.begin(wave, score=score, seed=3, ship=(560, 440, -0.35, 60), rocks=[(2, 860, 330, 200, 60)])
        self.g._break_rock(self.g.rocks[0], 1.0, 0.0, True)
        self.run(seconds)
        self.shown()

    def clear(self) -> None:
        self._last_rock(2, 6480, 0.5)

    def trip(self) -> None:
        """Three waves are done with: on to the next place."""
        self._last_rock(6, 30150, 0.86)

    def rise(self) -> None:
        """And its rocks come up to the field."""
        self._last_rock(6, 30150, 1.78)

    def dawn(self) -> None:
        self.begin(1, "Zen", seed=3, ship=(640, 380, -1.4, 0), left=172.0, best=21400, rocks=[
            (0, 230, 210, 20, 40), (0, 980, 220, 150, 40), (0, 400, 600, 300, 40), (0, 1100, 590, 200, 40)])
        self.run(0.4)
        self.shown()

    def home(self) -> None:
        self.begin(4, "Zen", score=8640, seed=13, ship=(560, 420, -0.35, 130), left=60.0, best=21400, rocks=[
            (0, 230, 250, 20, 40), (0, 880, 300, 150, 40), (0, 460, 610, 300, 40), (1, 1100, 560, 200, 80), (1, 360, 430, 60, 80), (1, 700, 160, 100, 80), (2, 560, 270, 40, 140),
            (2, 980, 480, 210, 140), (2, 800, 610, 330, 140), (0, 1240, 150, 180, 40)])
        self.run(0.55, fire=True, thrust=True)
        self.shown(thrust=True)

    def thumb(self) -> None:
        """A finger on a touch screen, and the two buttons."""
        self.begin(4, score=13280, seed=12, ship=(560, 420, -0.6, 90), device="touch", rocks=[
            (0, 230, 210, 20, 40), (0, 860, 250, 150, 40), (1, 360, 600, 300, 90), (1, 1080, 330, 200, 90), (2, 700, 160, 100, 140), (2, 760, 600, 40, 140)])
        g = self.g
        g.jump_cd = 1.6
        g.input.touches = {0: g.view.screen(820, 260)}
        self.run(0.6, fire=True, thrust=True)
        self.shown(thrust=True)
        g.input.touches = {}

    def results(self) -> None:
        self.begin(7, score=33150, seed=8, ship=(700, 420, -0.5, 100), lives=1, rocks=[(0, 260, 250, 40, 46), (0, 1080, 590, 200, 40), (1, 1010, 190, 150, 90), (1, 330, 590, 340, 90)])
        g = self.g
        g.kills, g.saucer_kills, g.shots, g.hits = 143, 4, 260, 151
        g._kill_ship()
        while self.app.top is g:
            self.run(STEP, safe=False)
        while not self.app.top.covers_below:                # drawn: the results blur what is behind them until they are open
            self.app.step(1, 1 / 30)
        self.app.step(50, 1 / 30)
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
