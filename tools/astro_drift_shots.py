"""Play Astro Drift's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/astro_drift_shots.py                      # 1920x1080, into ./astro-drift-shots
    python tools/astro_drift_shots.py --size 2560x1440 --out shots
    python tools/astro_drift_shots.py --headless           # offscreen (for checking the tool)
    python tools/astro_drift_shots.py --only trip,forge    # just these; the sheet uses what is already in OUT
    python tools/astro_drift_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/astro_drift_shots.py --interface          # and the Interface phase's (interface.png)
    python tools/astro_drift_shots.py --cover --headless --size 2560x1440    # remake the launcher's picture

The game is the real one: before the first move, the five places with their rocks and saucers, a rock and a saucer going to
pieces, losing a ship and getting the next, a jump, a wave done with, the way to another place, the next wave's rocks on their
way up, thirty rocks at once, a finger on a touch screen, and the results. In a window it draws two seconds of each and prints
the frame rate. Uses a fresh save folder inside OUT, so your own progress is never touched.

``--feel`` stages the moments the tug's weight, hot rocks, saucers and whoever else is out there are about, the small ones seen
from closer by (they are sharper in a large picture: --size 3840x2160). ``--interface`` stages what the interface says before the
first move, on the way and at the end. ``--cover`` renders the launcher's picture of the game, without the interface.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NAMES = ("ready", "rings", "thaw", "forge", "reef", "crowd", "split", "wreck", "jump", "lost", "back", "clear", "trip", "rise", "dawn", "home", "thumb", "results")
FEEL = ("turn", "fire", "brake", "hot", "near", "charge", "leave", "arrive", "away", "train", "crack", "geyser", "comet", "erupt", "song", "storm", "rocket", "station")
INTERFACE = ("first", "quiet", "later", "fingers", "loss", "meet", "needle", "hint", "gift", "sunrise", "over", "morning")
STEP = 1 / 60


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="astro-drift-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage what the interface says (interface.png)")
    p.add_argument("--cover", action="store_true", help="render the launcher's picture of the game into arcadium/assets/covers")
    p.add_argument("--only", help="which moments, separated by commas (all of them)")
    args = p.parse_args(argv)
    size = tuple(int(v) for v in args.size.lower().split("x"))
    names, sheet = ((("cover",), None) if args.cover else (FEEL, "feel.png") if args.feel else
                    (INTERFACE, "interface.png") if args.interface else (NAMES, "drift.png"))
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
    app.storage.game("astro_drift")["seen_help"] = True
    stage = Stager(app, by_id("astro_drift"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        stage.at = None
        getattr(stage, name)()
        img = app.engine.read()
        path, shot = out / f"{name}.png", pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        if args.cover:
            from arcadium.gfx import covers

            path, shot = covers.path("astro_drift"), pygame.transform.smoothscale(shot, (960, 540))
        pygame.image.save(_closer(shot, stage.at), str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in names]
    if sheet and all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / sheet)
        print(f"sheet: {out / sheet}")
    return 0


class Stager:
    """Brings a game up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None
        self.at = None                                      # what the feel sheet looks closer at (0 to 1 across and down), and at how much of the picture

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, wave: int = 1, mode: str = "Classic", score: int = 0, rocks=(), saucers=(), ship=(640, 380, -1.4, 0), seed: int = 5, lives: int = 3,
              device: str = "keyboard", best: int | None = 38460, started: bool = True, left: float | None = None, new: bool = False) -> None:
        """A game that has got as far as ``wave``, with so many ``rocks`` on the field (size, x, y, way in degrees, speed), ``saucers`` (large?, x, y) and
        the ``ship`` (x, y, way in radians, speed). ``new``: for somebody who has never played this."""
        from arcadium.games.astro_drift import game as rules

        self.fps = None
        saved = self.app.storage.game("astro_drift")
        for key in [k for k in saved if k.startswith("best")]:
            del saved[key]
        if best is not None:
            self.app.storage.submit("astro_drift", best, mode)
        told = {} if new else {"shown": {mode: 9}, "met": {"big": 9, "little": 9}, "tips": dict.fromkeys(("risk", "jump", "brake", "shots"), 9)}
        self.app.storage.game_data("astro_drift").update({"shown": {}, "met": {}, "tips": {}, **told})
        self.app.toasts.items.clear()
        random.seed(seed)
        self.app.launch(self.info, mode)
        g = self.g = self.app.current_game
        g.input.release_all()
        g.input.last_device = device
        view = g.view
        g.wave, g.score, g.lives, g.started, g.saucer_t = wave, score, lives, started, 99.0
        g.beaten = bool(g.before) and score > g.before
        g.gifts = next(n for n in range(999) if rules.gift_at(n + 1) > score)
        g.next_life = rules.gift_at(g.gifts + 1)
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
        while view.dress():                                 # (the interface's small pictures are taken one in a frame)
            pass
        view.hud.whole = view.hud._weight()
        view.hud.seen = 9.0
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

    def shown(self, thrust: bool = False, turn: float = 0.0, brake: bool = False) -> None:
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
        g._controls = lambda: {"rot": turn, "thrust": thrust, "brake": brake, "fire": False, "jump": False, "aim": None, "any": False}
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

    # ------------------------------------------------------------------ what the interface says
    FIELD = ((0, 214, 226, 30, 44), (0, 1060, 566, 200, 44), (1, 960, 176, 150, 84), (1, 330, 590, 340, 84), (2, 742, 128, 80, 150), (2, 1150, 300, 260, 150))

    def _before(self, mode: str, device: str, new: bool, best: int | None) -> None:
        self.begin(1, mode, started=False, device=device, new=new, best=best, left=180.0 if mode == "Zen" else None)
        self.run(2.1)
        self.shown()

    def first(self) -> None:
        """Somebody's first game."""
        self._before("Classic", "keyboard", True, None)

    def quiet(self) -> None:
        """And their first in Zen."""
        self._before("Zen", "mouse", True, None)

    def later(self) -> None:
        """Later there is only what there is to beat."""
        self._before("Classic", "gamepad", False, 38460)

    def fingers(self) -> None:
        self.begin(5, score=17240, seed=12, ship=(560, 420, -0.6, 90), device="touch", rocks=self.FIELD)
        g = self.g
        g.jump_cd, g.view.hud.whole = 1.6, 40.0
        g.input.touches = {0: g.view.screen(820, 260)}
        self.run(0.6, fire=True, thrust=True)
        self.shown(thrust=True)
        g.input.touches = {}

    def loss(self) -> None:
        """A small rock got the second ship."""
        self.begin(8, score=36870, seed=8, lives=3, ship=(660, 380, -0.9, 120), rocks=self.FIELD)
        g = self.g
        g.view.hud.whole = 60.0
        self.run(0.3, thrust=True)
        g._kill_ship("small")
        self.run(0.75, safe=False)
        self.shown()

    def meet(self) -> None:
        """The first small saucer of all."""
        self.begin(5, score=16310, seed=5, ship=(500, 470, -0.7, 60), rocks=self.FIELD, saucers=[(False, 700, 330)], new=True)
        self.g.view.hud.strange = {"little"}
        self.run(0.5)
        self.shown()

    def needle(self) -> None:
        """The needle of the jump's dial spins, seen from closer by."""
        self.begin(11, score=61240, seed=5, best=74250, ship=(640, 400, -0.9, 60), rocks=self.FIELD)
        g = self.g
        self.run(0.2)
        g._jump()
        self.run(0.42)
        self.shown()
        self.at = (0.17, 0.12, 0.34)

    def hint(self) -> None:
        """A jump went wrong, and what the dial says about that."""
        self.begin(7, score=31380, seed=5, lives=2, ship=(640, 400, -0.9, 60), rocks=self.FIELD, new=True)
        g = self.g
        g.view.hud.strange, g.view.hud.tip_wait = set(), 0.0
        g.view.hud.tips_done = {"jump"}
        self.run(0.2)
        g.luck = self._luck(560.0, 380.0)
        g._jump()
        self.run(1.35)
        self.shown()

    def _luck(self, x: float, y: float) -> SimpleNamespace:
        """What makes the next jump lead there, and go wrong."""
        for i in range(99999):
            dice = random.Random(i / 99999)
            if dice.random() < 0.12:
                dice.uniform(0, math.tau)
                there = self.g._landing(dice)
                if math.hypot(there[0] - x, there[1] - y) < 60:
                    return SimpleNamespace(random=lambda i=i: i / 99999)
        raise LookupError("no such jump")

    def gift(self) -> None:
        """A wave without a lost ship brings another ship, and that is the last rock of it."""
        self.begin(5, score=19480, seed=8, lives=3, ship=(560, 440, -0.55, 30), rocks=[(2, 800, 292, 30, 20)])
        g = self.g
        g.view.hud.whole = 60.0
        self.run(0.6, fire=True)
        while g.wave_state == "active":
            self.run(STEP, fire=True)
        self.run(0.8)
        self.shown()

    def sunrise(self) -> None:
        """Zen, two minutes in, and more than ever."""
        self.begin(6, "Zen", score=61240, seed=8, left=58.0, best=61400, ship=(610, 430, -0.5, 60), rocks=self.FIELD)
        g = self.g
        g.mult = g.best_mult = 7.4
        self.run(0.3)
        g._add_score(50, 742, 200)
        self.run(1.1, thrust=True)
        self.shown(thrust=True)

    def _done(self, seconds: float) -> None:
        self.run(seconds, safe=False)
        self.shown()

    def over(self) -> None:
        """How a run went: the way flown, stop by stop."""
        from arcadium.games.astro_drift.game import Loss

        self.begin(11, score=61380, seed=8, lives=1, best=74250, ship=(640, 400, -0.5, 60), rocks=self.FIELD)
        g = self.g
        g.flown, g.shots, g.hits, g.kills, g.saucer_kills, g.jumps = 634.0, 812, 497, 465, 5, 6
        g.downed = {"large": 71, "middle": 139, "small": 255, "big": 3, "little": 2}
        g.wrecks = [(3, "big"), (5, "big"), (8, "little"), (9, "big"), (9, "little")]
        g.flawless = [1, 2, 3, 5, 6, 9]
        g.losses = [Loss(at, wave, by, False, 1.0, 1.0) for at, wave, by in ((170.0, 4, "middle"), (301.0, 7, "jump"), (366.0, 8, "little"), (533.0, 10, "small"))]
        g._kill_ship("small")
        self._done(4.6)

    def morning(self) -> None:
        """The end of three quiet minutes."""
        from arcadium.games.astro_drift.game import MULT_MOST, MULT_ROCK, Loss

        self.begin(7, "Zen", score=84655, seed=8, left=0.05, best=61400, ship=(640, 400, -0.5, 40), rocks=self.FIELD)
        g = self.g
        g.flown, g.shots, g.hits, g.kills, g.jumps, g.beaten = 180.0, 402, 281, 274, 1, True
        g.downed.update(large=40, middle=80, small=154)
        g.flawless = [1, 2, 4, 6]
        g.climb, m, t = [(0.0, 1.0)], 1.0, 2.0
        for at, by in ((71.0, "large"), (128.0, "middle"), (181.0, "")):
            while t < at:
                m = min(MULT_MOST, round(m + MULT_ROCK, 2))
                g.climb.append((t, m))
                t += 0.65 + 0.3 * math.sin(t)
            if by:
                g.losses.append(Loss(at, 3 if at < 100 else 5, by, False, m, round(m / 2, 2)))
                m = round(m / 2, 2)
                g.climb.append((at, m))
        g.mult, g.best_mult = m, max(v for _t, v in g.climb)
        self._done(4.6)

    def cover(self) -> None:
        """Your tug at the Rings, from closer by than one ever sees it, and a rock that has just been split."""
        from arcadium.games.astro_drift import art3d

        self.begin(2, seed=4, ship=(444, 508, -0.6, 210), rocks=[
            (0, 690, 336, 200, 44), (1, 742, 494, 60, 60), (1, 452, 346, 340, 60), (2, 616, 268, 30, 60), (2, 360, 420, 250, 60)])
        self.g.view.show_hud = False
        self.run(0.42, fire=True, thrust=True)
        plain = art3d.camera
        art3d.camera = lambda aspect, *_a: plain(aspect, (-1.2, 0.85), 0.285 - 1.0)
        self.shown(thrust=True)
        art3d.camera = plain

    # ------------------------------------------------------------------ the feel of it
    def closer(self, x: float, y: float, much: float = 0.16, **hand) -> None:
        """A last frame without the interface, and a closer look at a place of the field."""
        view = self.g.view
        view.show_hud = False
        self.shown(**hand)
        view.show_hud = True
        (u, v), (w, h) = view.screen(x, y), view.ui_size
        self.at = (u / w, v / h, much)

    def flight(self, wave: int, way: float, speed: float, seconds: float, much: float = 0.12, fire: bool = False, thrust: bool = False, turn: float = 0.0, brake: bool = False) -> None:
        """The tug from close by, after so long with the controls like that."""
        self.begin(wave, seed=4, ship=(640, 380, way, speed), rocks=[(0, 100, 640, 0, 0)])
        g = self.g
        g.view.shoot = lambda *_a: None
        g._controls = lambda: {"rot": turn, "thrust": thrust, "brake": brake, "fire": fire, "jump": False, "aim": None, "any": False}
        self.app.step(round(seconds / STEP), STEP)
        del g.view.shoot, g._controls
        self.closer(g.sx, g.sy, much, thrust=thrust, turn=turn, brake=brake)

    def turn(self) -> None:
        self.flight(1, -1.2, 120, 0.4, thrust=True, turn=1.0)

    def fire(self) -> None:
        self.flight(11, -0.3, 60, 0.42, 0.2, fire=True)

    def brake(self) -> None:
        self.flight(5, -0.5, 420, 0.25, turn=-0.6, brake=True)

    def hot(self) -> None:
        """What a shot has just broken off glows."""
        self.begin(2, seed=4, ship=(330, 560, -0.6, 60), rocks=[(1, 640, 360, 200, 40)])
        self.run(0.1)
        self.g._break_rock(self.g.rocks[0], math.cos(-0.6), math.sin(-0.6), True)
        self.g.view.hud.notes = []
        self.run(0.3)
        self.closer(self.g.rocks[0].x / 2 + self.g.rocks[1].x / 2, self.g.rocks[0].y / 2 + self.g.rocks[1].y / 2, 0.24)

    def near(self) -> None:
        self.begin(8, seed=4, ship=(640, 380, -1.57, 0), rocks=[(0, 480, 300, 0, 170)])
        g = self.g
        g.view.shoot = lambda *_a: None
        for _ in range(200):
            self.app.step(1, STEP)
            if len(g.view.fx.embers.alive):
                break
        self.app.step(5, STEP)
        del g.view.shoot
        self.closer(g.sx, g.sy - 20, 0.16)

    def charge(self) -> None:
        """All its lamps at once: it is about to fire."""
        self.begin(10, seed=4, ship=(1100, 600, -1.57, 0), rocks=[(0, 100, 640, 0, 0)], saucers=[(True, 500, 330), (False, 700, 380)])
        for s in self.g.saucers:
            s.shot_t = 0.28
        self.run(0.2)
        self.closer(610, 355, 0.24)

    def leave(self) -> None:
        self.begin(8, seed=4, ship=(560, 420, -0.5, 0), rocks=[(0, 860, 330, 200, 40), (1, 330, 260, 30, 80), (0, 480, 600, 300, 40)])
        self.run(0.1)
        self.g._jump()
        self.run(0.07)
        self.closer(640, 380, 0.4)

    def arrive(self) -> None:
        self.begin(8, seed=4, ship=(560, 420, -0.5, 0), rocks=[(0, 860, 330, 200, 40), (1, 330, 260, 30, 80), (0, 480, 600, 300, 40)])
        g = self.g
        g.jump_t = STEP
        g.luck = SimpleNamespace(random=lambda: 0.0)        # (it goes well)
        self.run(STEP)
        self.run(0.05)
        self.closer(g.sx, g.sy, 0.4)

    def away(self) -> None:
        """The way to another place."""
        self._last_rock(6, 30150, 0.86)
        self.closer(640, 380, 1.0)

    def visit(self, wave: int, what: str, wait: float, pan: float = 0.6, seed: int = 47) -> None:
        """The radio picks something up on one side, and there it is."""
        from arcadium.games.astro_drift.life3d import Life

        self.begin(wave, "Zen" if wave == 1 else "Classic", seed=11, ship=(640, 400, -0.6, 60), left=100.0 if wave == 1 else None, rocks=[
            (0, 190, 200, 20, 40), (0, 1060, 560, 200, 50), (1, 980, 190, 330, 60), (1, 300, 560, 80, 60), (2, 460, 250, 120, 60)])
        self.g.view.life = Life(seed)
        self.run(0.3)
        self.g._tell("heard", what=what, pan=pan)
        self.run(wait)
        self.shown()

    def train(self) -> None:
        self.visit(2, "ad_train", 6.5)

    def crack(self) -> None:
        self.visit(5, "ad_crack", 0.7, -0.5)

    def geyser(self) -> None:
        self.visit(5, "ad_geyser", 2.2, -0.4)

    def comet(self) -> None:
        self.visit(5, "ad_comet", 4.0, -0.6)

    def erupt(self) -> None:
        self.visit(8, "ad_erupt", 1.4, 0.4)

    def song(self) -> None:
        self.visit(11, "ad_song", 6.0, -0.6)

    def storm(self) -> None:
        self.visit(11, "ad_storm", 0.06, 0.5)

    def rocket(self) -> None:
        self.visit(1, "ad_rocket", 3.6, -0.5)

    def station(self) -> None:
        self.visit(1, "ad_voice", 11.0)


def _closer(shot, at):
    if at is None or at[2] >= 1.0:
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
