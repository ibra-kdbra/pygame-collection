"""Play Neon Arena's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/neon_arena_shots.py                      # 1920x1080, into ./neon-arena-shots
    python tools/neon_arena_shots.py --size 2560x1440 --out shots
    python tools/neon_arena_shots.py --headless           # offscreen (for checking the tool)
    python tools/neon_arena_shots.py --only bomb,lucky    # just these; the sheet uses what is already in OUT
    python tools/neon_arena_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/neon_arena_shots.py --interface          # and the Interface phase's (interface.png)
    python tools/neon_arena_shots.py --cover --headless --size 2560x1440    # remake the launcher's picture

The game is the real one: before the first move, the four quarters of the yard with their enemies, a gravity well breaking, a
smart bomb, losing a ship and getting the next, a wave done with, the way to another quarter, as many enemies as there can be,
two thumbs on a touch screen, and the results. In a window it draws two seconds of each and prints the frame rate. Uses a fresh
save folder inside OUT, so your own progress is never touched.

``--feel`` stages the moments the ship's weight, the glass, the yard's wiring and its night life are about, most of them seen
from closer by.

``--interface`` stages what the interface says before the first move, on the way and at the end. ``--cover`` renders the
launcher's picture into ``arcadium/assets/covers``.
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

NAMES = ("ready", "motel", "diner", "lanes", "lucky", "crowd", "well", "burst", "bomb", "lost", "back", "clear", "dark", "next", "thumbs", "waves", "last", "results")
FEEL = ("turn", "fire", "rock", "broken", "letter", "sag", "relays", "drip", "buzz", "train", "cat", "kitchen", "ball", "coin", "cards")
INTERFACE = ("first", "later", "fingers", "step", "gift", "meet", "hint", "loss", "close", "best", "over", "won")
STEP = 1 / 60


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="neon-arena-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage what the interface says (interface.png)")
    p.add_argument("--cover", action="store_true", help="render the launcher's picture of the game into arcadium/assets/covers")
    p.add_argument("--only", help="which moments, separated by commas (all of them)")
    args = p.parse_args(argv)
    size = tuple(int(v) for v in args.size.lower().split("x"))
    names, sheet = ((("cover",), None) if args.cover else (FEEL, "feel.png") if args.feel else
                    (INTERFACE, "interface.png") if args.interface else (NAMES, "arena.png"))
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
    app.storage.game("neon_arena")["seen_help"] = True
    stage = Stager(app, by_id("neon_arena"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        stage.at = None
        getattr(stage, name)()
        img = app.engine.read()
        path, shot = out / f"{name}.png", pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        if args.cover:
            from arcadium.gfx import covers

            path, shot = covers.path("neon_arena"), pygame.transform.smoothscale(shot, (960, 540))
        pygame.image.save(_closer(shot, stage.at), str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in names]
    if sheet and all(f.exists() for f in done):
        path = out / sheet
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], path)
        print(f"sheet: {path}")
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
    def begin(self, level: float = 1, mode: str = "Survival", score: int = 0, gems: int = 0, foes=(), calls=(), ship=(640, 390), aim: float = -1.57,
              seed: int = 5, device: str = "gamepad", best: int = 402300, started: bool = True, new: bool = False) -> None:
        """A game that has got as far as ``level``, or that wave, with so many ``foes`` on the field (kind, x, y) and others about to come.
        ``new``: for somebody who has never played this."""
        from arcadium.games.neon_arena import art3d
        from arcadium.games.neon_arena import game as rules

        self.fps = None
        if best:
            self.app.storage.submit("neon_arena", best, mode)
        told = self.app.storage.game_data("neon_arena")
        told.update({"shown": {}, "met": {}, "tips": {}} if new else {"shown": dict.fromkeys(("Survival", "Waves"), 9), "met": dict.fromkeys("cwsnh", 9),
                                                                   "tips": dict.fromkeys(("bomb", "head", "gems", "still"), 9)})
        random.seed(seed)
        self.app.launch(self.info, mode)
        g = self.g = self.app.current_game
        g.input.release_all()
        g.input.last_device = device
        while not g.view.loaded:
            self.app.step(1)
            time.sleep(0.005)
        g.started = started
        g.score, g.geom_count, g.best_mult = score, gems, 1 + gems // 10
        g.next_bomb_score, g.next_life_score = (rules.BOMB_EVERY * (score // rules.BOMB_EVERY + 1), rules.LIFE_EVERY * (score // rules.LIFE_EVERY + 1))
        if g.waves_mode:
            g._start_wave(int(level))
            g.play_t = 34.0 * level
        elif started:
            g.play_t = (level - 1) * 45.0
        if foes or calls:
            g.queue = []
            g.dir_t = 99.0
        g.px, g.py, g.aim = *ship, aim
        g.invuln = 0.0 if started else g.invuln
        view = g.view
        view.here, n = view.where()
        view.lit = [1.0 if i < n else 0.0 for i in range(5)]
        hud = view.hud
        hud.shown, hud.news, hud.coming, hud.seen = float(score), None, [], 9.0
        g.beaten = bool(g.before) and score > g.before
        self.app.engine._fade = 0.0
        view.kit.yard(art3d.quarter(level)[0])
        for kind, x, y in foes:
            e = rules.Enemy(kind, x, y)
            g._init_enemy(e)
            e.born = 1.0
            g.enemies.append(e)
        for kind, x, y in calls:
            g.spawns.append([x, y, kind, rules.SPAWN_TIME[kind] * 0.3 + 0.7, rules.SPAWN_TIME[kind] + 0.7, 0.0])

    def run(self, seconds: float, aim: float | None = None, move=(0.0, 0.0), safe: bool = True) -> None:
        """Play on, firing towards ``aim`` (without rendering the 3D scene, when there is no window). ``safe``: whatever comes."""
        g = self.g
        if self.headless:
            g.view.shoot = lambda *_a: None
        for i in range(max(1, round(seconds / STEP))):
            axes = g.input.axes
            axes[0], axes[1] = move
            a = None if aim is None else aim + 0.35 * math.sin(i / 9)
            axes[2], axes[3] = (0.0, 0.0) if a is None else (math.cos(a), math.sin(a))
            if safe and g.alive:
                g.invuln = max(g.invuln, 0.05)
            self.app.step(1, STEP)
        g.view.__dict__.pop("shoot", None)

    def shown(self) -> None:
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
        self.app.step(1, 1 / 480)

    # ------------------------------------------------------------------ the moments
    def ready(self) -> None:
        self.begin(started=False, device="keyboard")
        self.g.kb_used = True
        self.run(1.0)
        self.shown()

    def motel(self) -> None:
        self.begin(4, score=68250, gems=74, seed=11, ship=(560, 440), aim=0.35, foes=[
            ("h", 905, 300), ("c", 300, 250), ("c", 380, 210), ("c", 250, 330), ("c", 430, 300), ("c", 720, 560), ("c", 800, 600), ("c", 1010, 540),
            ("w", 180, 520), ("w", 620, 180), ("w", 1130, 420), ("w", 500, 610), ("s", 760, 470), ("s", 1110, 200), ("s", 330, 590),
            ("n", 1020, 620), ("n", 160, 160)], calls=[("c", 700, 150), ("w", 1160, 610)])
        self.run(0.8, 0.35)
        self.shown()

    def diner(self) -> None:
        self.begin(8, score=96400, gems=93, seed=5, ship=(700, 480), aim=-2.2, foes=[
            ("s", 420, 260), ("s", 900, 300), ("s", 520, 560), ("w", 200, 200), ("w", 300, 430), ("w", 1080, 480), ("w", 960, 600), ("c", 640, 200),
            ("c", 560, 260), ("c", 1120, 220), ("n", 240, 610)], calls=[("s", 1150, 620), ("c", 760, 140)])
        self.run(0.7, -2.2)
        self.shown()

    def lanes(self) -> None:
        self.begin(15, score=512300, gems=176, seed=7, ship=(480, 380), aim=0.1, foes=[
            ("n", 900, 200), ("n", 1000, 520), ("n", 640, 620), ("c", 740, 330), ("c", 800, 400), ("c", 760, 460), ("c", 860, 350), ("c", 200, 200),
            ("w", 1140, 330), ("w", 340, 580), ("w", 620, 170), ("s", 260, 480), ("h", 1080, 260)], calls=[("n", 160, 640), ("w", 520, 150)])
        self.run(0.7, 0.1)
        self.shown()

    def lucky(self) -> None:
        self.begin(19, score=894700, gems=231, seed=9, ship=(820, 420), aim=3.0, foes=[
            ("h", 380, 380), ("s", 600, 240), ("s", 620, 560), ("s", 1080, 260), ("c", 200, 180), ("c", 260, 620), ("c", 700, 160), ("c", 1120, 460), ("c", 1010, 620),
            ("c", 940, 160), ("w", 180, 440), ("w", 1160, 600), ("w", 480, 620), ("w", 520, 160), ("n", 1100, 380)], calls=[("h", 1130, 160), ("c", 800, 640)])
        self.run(0.7, 3.0)
        self.shown()

    def crowd(self, n: int = 70) -> None:
        """As many as Survival ever sends."""
        rng = random.Random(4)
        kinds = "c" * 28 + "w" * 20 + "s" * 13 + "n" * 7 + "h" * 2
        foes = []
        while len(foes) < n:
            x, y = rng.uniform(70, 1210), rng.uniform(120, 660)
            if math.hypot(x - 640, y - 420) > 150 and all(math.hypot(x - a, y - b) > 38 for _k, a, b in foes):
                foes.append((kinds[len(foes)], x, y))
        self.begin(14.4, score=488150, gems=205, seed=4, ship=(640, 420), aim=-0.4, foes=foes)
        self.run(0.55, -0.4)
        self.shown()

    def well(self) -> None:
        """Three gravity wells pulling at the net."""
        self.begin(18, score=1204350, gems=400, seed=17, ship=(640, 470), aim=-1.0, foes=[
            ("h", 330, 300), ("h", 930, 260), ("h", 900, 580), ("w", 160, 180), ("w", 520, 200), ("w", 1140, 420), ("c", 640, 180), ("c", 480, 600), ("c", 1100, 160), ("s", 200, 540)])
        self.run(1.1, -2.6)
        self.shown()

    def burst(self) -> None:
        """One of them shot down, and what was near it goes too."""
        self.begin(9, score=141200, gems=118, seed=3, ship=(520, 430), aim=-0.25, foes=[
            ("h", 830, 350), ("c", 760, 290), ("w", 900, 300), ("c", 910, 420), ("w", 780, 430), ("s", 250, 230), ("s", 1090, 560), ("n", 220, 600), ("c", 420, 170)])
        self.run(0.6)
        well = next(e for e in self.g.enemies if e.kind == "h")
        self.g._kill_enemy(well)
        self.run(0.2)
        self.shown()

    def bomb(self) -> None:
        self.begin(13, score=371950, gems=140, seed=13, aim=-0.6, foes=[
            ("c", 420, 240), ("c", 380, 420), ("c", 460, 520), ("c", 860, 260), ("c", 900, 480), ("c", 820, 560), ("w", 240, 200), ("w", 1060, 200), ("w", 1080, 600),
            ("w", 200, 600), ("s", 640, 200), ("s", 640, 610), ("s", 1140, 400), ("n", 160, 400), ("c", 1180, 180), ("c", 110, 150)])
        self.run(0.3)
        self.g._bomb()
        self.run(0.24)
        self.shown()

    def lost(self) -> None:
        self.begin(6, score=104800, gems=66, seed=8, ship=(720, 430), foes=[
            ("c", 760, 440), ("c", 640, 330), ("c", 860, 360), ("w", 420, 260), ("w", 1000, 560), ("s", 460, 540), ("n", 1060, 220)])
        self.run(0.2)
        self.g._kill_player()
        self.run(0.26, safe=False)
        self.shown()

    def back(self) -> None:
        self.begin(6, score=104800, gems=33, seed=8, ship=(720, 430), foes=[
            ("c", 700, 300), ("c", 340, 330), ("c", 960, 360), ("w", 420, 260), ("w", 1000, 560), ("s", 460, 540), ("n", 1060, 220)])
        self.run(0.1)
        self.g._kill_player()
        while not self.g.alive:
            self.run(STEP, safe=False)
        self.run(0.3, safe=False)
        self.shown()

    def clear(self) -> None:
        """The fifth wave is done with: the whole sign burns."""
        self.begin(5, "Waves", score=28350, gems=47, foes=[("c", 900, 300)], ship=(560, 420), aim=-0.35)
        self.g._kill_enemy(self.g.enemies[0])
        self.run(0.9)
        self.shown()

    def dark(self) -> None:
        """And the next quarter's turn: for a moment there is only what lights itself."""
        self.begin(6, score=99400, gems=81, seed=6, ship=(600, 420), aim=0.2, foes=[
            ("c", 800, 380), ("c", 840, 460), ("w", 300, 240), ("w", 1040, 560), ("s", 420, 560), ("s", 1000, 220), ("n", 260, 480), ("h", 700, 200)])
        view = self.g.view
        view.here, view.lit = "motel", [1.0] * 5
        self.run(0.24, 0.2)
        self.shown()

    def next(self) -> None:
        self.begin(5, "Waves", score=28350, gems=47, foes=[("c", 900, 300)], ship=(560, 420), aim=-0.35)
        g = self.g
        g._kill_enemy(g.enemies[0])
        while g.wave < 6:
            self.run(STEP)
        self.run(1.15)
        self.shown()

    def thumbs(self) -> None:
        """Two thumbs on a touch screen."""
        self.begin(3, score=24650, gems=38, seed=12, ship=(700, 400), aim=-2.4, device="touch", foes=[
            ("c", 420, 210), ("c", 480, 300), ("c", 900, 200), ("w", 280, 420), ("w", 1000, 520), ("s", 860, 300), ("s", 300, 170)], calls=[("c", 1100, 260)])
        g, (w, h) = self.g, self.g.view.ui_size
        at = {"L": (w * 0.15, h * 0.76), "R": (w * 0.86, h * 0.80)}
        g.input.touches = dict(enumerate(at.values()))
        g.sticks = {"L": [0, at["L"], at["L"]], "R": [1, at["R"], at["R"]]}
        g.input.touches = {0: (at["L"][0] + 62, at["L"][1] - 40), 1: (at["R"][0] - 74, at["R"][1] - 66)}
        self.run(0.8)
        self.shown()
        g.input.touches = {}

    def waves(self) -> None:
        self.begin(12, "Waves", score=214900, gems=128, seed=2, ship=(640, 390))
        self.run(5.2, 2.6)
        self.shown()

    def last(self) -> None:
        """The twentieth wave is over: every letter of the last sign burns."""
        self.begin(20, "Waves", score=1048300, gems=312, foes=[("s", 900, 300), ("c", 420, 520)], ship=(560, 420), aim=-0.35)
        for e in list(self.g.enemies):
            e.mini = True
            self.g._kill_enemy(e)
        self.run(0.8)
        self.shown()

    def results(self) -> None:
        self.begin(7, score=131250, gems=52, seed=8, ship=(720, 430), best=402300, foes=[("c", 760, 440), ("w", 420, 260), ("s", 460, 540), ("n", 1060, 220)])
        g = self.g
        g.lives, g.kills, g.best_mult = 1, 412, 11
        g._kill_player()
        while self.app.top is g:
            self.run(STEP, safe=False)
        while not self.app.top.covers_below:                # drawn: the results blur what is behind them until they are open
            self.app.step(1, 1 / 30)
        self.app.step(50, 1 / 30)
        self.app.toasts.items.clear()
        self.app.step(2)

    # ------------------------------------------------------------------ what the interface says
    CROWD = (("c", 300, 250), ("c", 980, 300), ("c", 430, 560), ("w", 220, 420), ("w", 1060, 560), ("s", 900, 600), ("n", 1080, 180), ("w", 640, 180))

    def first(self) -> None:
        """Somebody who has never played this."""
        self.begin(started=False, device="keyboard", best=0, new=True)
        self.g.kb_used = True
        self.g.before = None
        self.run(1.55)
        self.shown()

    def later(self) -> None:
        self.begin(mode="Waves", started=False, device="gamepad", best=214900)
        self.run(1.0)
        self.shown()

    def fingers(self) -> None:
        self.begin(started=False, device="touch", new=True)
        self.run(1.55)
        self.shown()

    def step(self) -> None:
        """The tenth gem: the multiplier goes up."""
        self.begin(9.6, score=141200, gems=119, seed=3, ship=(560, 430), aim=0.4, foes=self.CROWD)
        self.run(0.5, 0.4)
        g = self.g
        g.geoms = [[g.px + 6, g.py, 0.0, 0.0, 5.0, 0.0], *([g.px + 60 + 24 * i, g.py - 30 * (-1) ** i, 0.0, 0.0, 5.0, i] for i in range(3))]
        self.run(0.12, 0.4)
        self.shown()

    def gift(self) -> None:
        """25,000 points more: a smart bomb is on its way to where they are counted."""
        self.begin(10.3, score=249900, gems=132, seed=3, ship=(560, 430), aim=0.4, foes=self.CROWD)
        g = self.g
        g.bombs = 2
        self.run(0.3, 0.4)
        g._add_score(400, 700, 380, (90, 170, 255))
        self.run(0.27, 0.4)
        self.shown()

    def meet(self) -> None:
        """The first snake anybody has seen."""
        self.begin(5.4, score=61800, gems=58, seed=3, ship=(480, 470), aim=0.0, foes=[k for k in self.CROWD if k[0] != "n"])
        g = self.g
        from arcadium.games.neon_arena import game as rules

        g.view.hud.strange = {"n"}
        e = rules.Enemy("n", 860, 420)
        g._init_enemy(e)
        g.enemies.append(e)
        self.run(1.0, 2.9)
        self.shown()

    def hint(self) -> None:
        """Surrounded, and nobody has ever set off a smart bomb."""
        self.begin(12.2, score=286400, gems=147, seed=3, ship=(640, 420), device="keyboard", foes=[
            ("c", 560, 360), ("c", 720, 370), ("w", 540, 450), ("c", 730, 480), ("s", 640, 300), ("c", 620, 540), ("w", 780, 420), *self.CROWD])
        self.g.data["tips"] = {}
        self.g.view.hud.tip_wait = 0.0
        self.run(0.45, -0.8)
        self.shown()

    def loss(self) -> None:
        self.begin(14.2, score=371950, gems=214, seed=8, ship=(720, 430), foes=self.CROWD)
        self.run(0.3)
        self.g._kill_player("n")
        self.run(0.42, safe=False)
        self.shown()

    def close(self) -> None:
        """The last ship, and hardly anything to go."""
        self.begin(16.7, score=391150, gems=163, seed=8, ship=(520, 430), aim=0.2, foes=self.CROWD)
        self.g.lives = 1
        self.run(0.8, 0.2)
        self.shown()

    def best(self) -> None:
        self.begin(16.9, score=402100, gems=171, seed=8, ship=(520, 430), aim=0.2, foes=self.CROWD)
        self.run(0.3, 0.2)
        self.g._add_score(1500, 900, 600, (90, 238, 150))
        self.run(0.45, 0.2)
        self.shown()

    def past(self, seconds: float, ships: tuple, bombs: tuple, seed: int = 4) -> None:
        """What a run of so many seconds has behind it, with ships lost at some of them (when, to what kind)."""
        from arcadium.games.neon_arena import game as rules

        g, rng = self.g, random.Random(seed)
        gems, got, gone, t, lost = 0, 0, 0, 4.0, list(ships)
        g.climb, g.losses, g.bombed = [(0.0, 1)], [], [s for s in bombs]
        while t < seconds:
            if lost and t >= lost[0][0]:
                at, by = lost.pop(0)
                had = 1 + gems // 10
                gems //= 2
                g.losses.append(rules.Loss(at, by, had, 1 + gems // 10, rng.randint(0, 2)))
                g.climb.append((at, 1 + gems // 10))
                t = at + 3.0
                continue
            before = 1 + gems // 10
            gems, got, gone = gems + 1, got + 1, gone + int(rng.random() < 0.28)
            if 1 + gems // 10 > before:
                g.climb.append((t, 1 + gems // 10))
            t += rng.uniform(0.6, 2.8)
        g.play_t, g.geom_count, g.best_mult = seconds, gems, max(m for _t, m in g.climb)
        g.gems_got, g.gems_gone = got, gone
        k = seconds / 60
        g.downed = {"c": int(38 * k), "w": int(21 * k), "s": int(9 * k), "m": int(23 * k), "n": int(5 * k), "h": int(0.9 * k)}
        g.kills = sum(g.downed.values())

    def ended(self, seconds: float = 4.0) -> None:
        self.run(seconds, safe=False)
        self.shown()

    def over(self) -> None:
        """A run is over: how it went."""
        self.begin(10.4, score=248650, gems=118, seed=8, ship=(720, 430), foes=self.CROWD)
        self.past(422.0, ((118.0, "c"), (301.0, "n")), (96.0, 240.0, 372.0))
        self.g.lives = 1
        self.g._kill_player("n")
        self.ended()

    def won(self) -> None:
        self.begin(20, "Waves", score=618300, gems=312, best=402300, foes=[("s", 900, 300)], ship=(560, 420))
        self.past(804.0, ((290.0, "s"), (655.0, "h")), (188.0, 420.0, 590.0, 777.0), 7)
        for e in list(self.g.enemies):
            e.mini = True
            self.g._kill_enemy(e)
        self.ended()

    def cover(self) -> None:
        """The first yard with its whole sign burning, from over the ship's shoulder: a gravity well pulls the net down."""
        from arcadium.engine.renderer3d import Camera
        from arcadium.games.neon_arena import art3d

        self.begin(5, "Waves", seed=5, ship=(545, 350), aim=-0.32, foes=[
            ("h", 830, 215), ("c", 690, 330), ("c", 640, 205), ("c", 470, 225), ("w", 420, 300), ("w", 720, 420), ("s", 560, 175), ("s", 900, 360), ("n", 330, 200),
            ("c", 960, 280)])
        g = self.g
        g.wave_state, g.wave_t, g.view.lit, g.view.show_hud = "break", 99.0, [1.0] * 5, False
        self.run(0.45, -0.32)
        plain, camera = art3d.camera, Camera(position=(-3.5, 5.3, 4.1), target=(0.42, 0.0, -3.98), fov=41, near=0.3, far=400.0)
        art3d.camera = lambda *_a, **_k: camera
        self.shown()
        art3d.camera = plain

    # ------------------------------------------------------------------ the feel of it
    def closer(self, x: float, y: float, much: float = 0.3) -> None:
        """A last frame without the interface, and a closer look at a place of the game's field (or outside it)."""
        view = self.g.view
        view.show_hud = False
        self.shown()
        view.show_hud = True
        (u, v), (w, h) = view.screen(x, y), view.ui_size
        self.at = (u / w, v / h, much)

    def visit(self, level: float, what: str, wait: float, pan: float = 0.6):
        """Somebody is heard on one side of a quarter, and is there; who is about."""
        self.begin(level, foes=[("s", 300, 640)])
        self.g._far_t = 1e9                                 # (nobody else)
        self.g.enemies.clear()
        self.run(0.4)
        self.g._tell("heard", what=what, pan=pan)
        self.run(wait)
        return self.g.view.life

    def strip(self, metres: float, much: float) -> None:
        """A closer look at the strip behind the net's far edge, so many metres from its middle."""
        from arcadium.games.neon_arena import game as rules
        from arcadium.games.neon_arena import life3d

        self.closer(rules.ARENA.centerx + metres * 40, rules.ARENA.centery + (life3d.LANE - 0.3) * 40, much)

    def turn(self) -> None:
        """Hard over from right to left: it banks, and its flame is where the stick isn't."""
        self.begin(4, foes=[("c", 1100, 600)], ship=(420, 430), aim=0.0)
        self.run(0.5, 0.0, move=(1.0, 0.0))
        self.run(0.12, 0.0, move=(0.15, -1.0))
        self.closer(self.g.px - 40, self.g.py, 0.25)

    def fire(self) -> None:
        self.begin(9, foes=[("c", 1100, 600)], ship=(560, 430), aim=0.0)
        self.run(0.4, 0.0)
        while self.g.view.flight.flare < 0.03:
            self.run(STEP, 0.0)
        self.closer(self.g.px + 30, self.g.py, 0.2)

    def rock(self) -> None:
        """A tube that holds rocks under the shot."""
        self.begin(14, foes=[("s", 760, 430)], ship=(560, 430), aim=0.0)
        glass = self.g.view.glass
        while not glass.hits:
            self.run(STEP, 0.0)
        self.run(0.05)
        self.closer(self.g.enemies[0].x, self.g.enemies[0].y)

    def broken(self) -> None:
        """What is left of a fight lies on the ground for a while."""
        self.begin(4, foes=[("c", 700, 380), ("c", 760, 460), ("w", 620, 470), ("s", 820, 380), ("n", 680, 300), ("c", 860, 460), ("w", 900, 420)], ship=(320, 560))
        for e in list(self.g.enemies):
            e.mini = True
            self.g._kill_enemy(e)
        self.g.geoms = self.g.geoms[::3]
        self.run(1.1)
        self.closer(750, 410, 0.36)

    def letter(self) -> None:
        """The next letter of the sign gets its current: two tries, and it burns."""
        self.begin(4, foes=[("c", 1100, 600)], ship=(420, 520))
        self.g.view.lit = [1.0, 1.0, 0.0, 0.0, 0.0]
        self.run(0.15)
        self.closer(640, 10, 0.4)

    def sag(self) -> None:
        """A bomb takes the current from everything else."""
        self.begin(13, score=371950, gems=140, seed=13, aim=-0.6, foes=[("c", 420, 240), ("w", 1060, 200), ("s", 640, 200), ("n", 160, 400), ("c", 110, 150), ("w", 1180, 620)])
        self.run(0.3)
        self.g._bomb()
        self.run(0.3)
        self.shown()

    def relays(self) -> None:
        """The next quarter's work lamps come on one after another."""
        self.begin(6, score=99400, gems=81, seed=6, ship=(600, 420), aim=0.2, foes=[("w", 300, 240), ("s", 420, 560), ("n", 260, 480), ("s", 1000, 220)])
        view = self.g.view
        view.here, view.lit = "motel", [1.0] * 5
        while view.here == "motel":
            self.run(STEP, 0.2)
        self.run(0.62, 0.2)
        self.shown()

    def drip(self) -> None:
        life = self.visit(3, "ne_drip", 0.05)
        _t, x, z = life.drops[0]
        self.run(0.6)
        self.closer(640 + x * 40, 390 + z * 40)

    def buzz(self) -> None:
        self.visit(3, "ne_buzz", 0.95)
        self.strip(8.3, 0.28)

    def train(self) -> None:
        self.visit(3, "ne_train", 2.3)
        self.strip(9.5, 0.32)

    def cat(self) -> None:
        life = self.visit(8, "ne_cat", 4.0)
        while life.cat["turned"] < 1.0:
            self.run(0.1)
        self.strip(life.cat["x"], 0.2)

    def kitchen(self) -> None:
        """Steam from under the kitchen, and a tin the wind has found."""
        life = self.visit(8, "ne_steam", 0.7)
        life.heard("ne_can", 0.6)
        self.run(0.5)
        self.strip(8.4, 0.25)

    def ball(self) -> None:
        self.visit(13, "ne_ball", 2.12)
        self.strip(7.6, 0.25)

    def coin(self) -> None:
        life = self.visit(18, "ne_coin", 1.0)
        self.strip(life.coins[0][1], 0.2)

    def cards(self) -> None:
        self.visit(18, "ne_cards", 1.0)
        self.strip(8.6, 0.28)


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
