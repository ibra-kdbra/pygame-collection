"""Play Paddle Duel's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/paddle_duel_shots.py                      # 1920x1080, into ./paddle-duel-shots
    python tools/paddle_duel_shots.py --size 2560x1440 --out shots
    python tools/paddle_duel_shots.py --headless           # offscreen (for checking the tool)
    python tools/paddle_duel_shots.py --only point,long    # just these; the sheet uses what is already in OUT
    python tools/paddle_duel_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/paddle_duel_shots.py --interface          # and the interface's (interface.png)
    python tools/paddle_duel_shots.py --cover --headless --size 2560x1440    # remake the launcher's picture

The game is the real one: before the first move, a rally in each of the four rooms, the count before a serve, a hit, a rally that
has gone on too long, a point, the ball in the trough and on its way back, match point, the end of a match, two people at one
touch screen, and the results. ``--feel`` stages how ball and opponents move and who comes by in the rooms, seen from closer by
(they are sharper in a large picture: --size 3840x2160). ``--interface`` stages what is told before the first move, between two
points and at the end. ``--cover`` renders the launcher's picture of the game, without the interface. In a window it draws two
seconds of each and prints the frame rate. Uses a fresh save folder inside OUT, so your own progress is never touched.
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

NAMES = ("ready", "garden", "salon", "midnight", "terrace", "serve", "hit", "long", "point", "trough", "throw", "last", "won", "thumb", "results")
FEEL = ("tip", "swipe", "embers", "launch", "through", "hair", "slowly", "bell", "chips", "baton", "sad", "paper", "rundown", "bird", "sprinkler", "mouse", "log", "airship", "piano", "gull", "steamer")
INTERFACE = ("first", "later", "fingers", "drum", "rally", "hint", "decider", "victory", "defeat", "evening")
STEP = 1 / 60
EASY, USUAL, HARD, TWO = "Vs CPU Easy", "Vs CPU", "Vs CPU Hard", "2 Players"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="paddle-duel-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage what the interface tells (interface.png)")
    p.add_argument("--cover", action="store_true", help="render the launcher's picture of the game into arcadium/assets/covers")
    p.add_argument("--only", help="which moments, separated by commas (all of them)")
    args = p.parse_args(argv)
    size = tuple(int(v) for v in args.size.lower().split("x"))
    names, sheet = ((("cover",), None) if args.cover else (FEEL, "feel.png") if args.feel else
                    (INTERFACE, "interface.png") if args.interface else (NAMES, "duel.png"))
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
    app.storage.game("paddle_duel")["seen_help"] = True
    stage = Stager(app, by_id("paddle_duel"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        stage.at = None
        getattr(stage, name)()
        img = app.engine.read()
        path = out / f"{name}.png"
        shot = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        if args.cover:
            from arcadium.gfx import covers

            path, shot = covers.path("paddle_duel"), pygame.transform.smoothscale(shot, (960, 540))
        pygame.image.save(_closer(shot, stage.at), str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in names]
    if sheet and all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / sheet)
        print(f"sheet: {out / sheet}")
    return 0


class Stager:
    """Brings a match up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None
        self.at = None                                      # what the feel sheet looks closer at (0 to 1 across and down), and at how much of the picture

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, mode: str = USUAL, scores=(0, 0), rally: int = 0, ball=None, paddles=(390, 390), seed: int = 5, device: str = "keyboard",
              kept: dict | None = None, best: int | None = None, new: bool = False) -> None:
        """A match that stands at ``scores``, with the ball on its way (x, y, which way in degrees, how fast, how much spin).
        ``kept``: what the save file says about matches in this mode, and ``best`` the best result; ``new``: somebody's first ones."""
        from arcadium.games.paddle_duel import game as rules

        self.fps = None
        entry = self.app.storage.game(self.info.id)
        entry.pop(f"best:{mode}", None)
        if best is not None:
            entry[f"best:{mode}"] = best
        entry["data"] = {"shown": {"matches": 0 if new else 9}, "tips": {} if new else dict.fromkeys(("short", "middle", "swipe", "ends"), 9), **{k: {mode: v} for k, v in (kept or {}).items()}}
        random.seed(seed)
        self.app.launch(self.info, mode)
        g = self.g = self.app.current_game
        g.input.release_all()
        g.input.last_device = device
        while not g.view.loaded:
            g.view.loaded = g.view.kit.get_ready(g.view.key, 0.01)
            time.sleep(0.005)
        g.scores, g.rally, g.best_rally = list(scores), rally, max(rally, 11)
        g.paddle_y = [float(y) for y in paddles]
        if ball is not None:
            x, y, way, speed, spin = ball
            g.state, b = "play", g.ball
            b.x, b.y, b.spin = float(x), float(y), spin
            b.vx, b.vy = math.cos(math.radians(way)) * speed, math.sin(math.radians(way)) * speed
            g.ph = rules.PADDLE_H * (1 - (1 - rules.PADDLE_MIN) * g.pressure())
            g.view.hud.ready_a, g.view.hud.t = 0.0, 1.0
        g.view.hud.points, g.view.hud.was = list(scores), list(scores)          # (their drums have long since turned)
        self.app.engine._fade = 0.0

    def hand(self, side: int) -> float:
        """A paddle that plays by itself: it goes to where the ball will come, and never quite to its middle."""
        from arcadium.games.paddle_duel import cpu
        from arcadium.games.paddle_duel import game as rules

        g, f = self.g, rules.FIELD
        b = g.ball
        goal = f.centery + (b.y - f.centery) * 0.3
        if g.state == "play" and (b.vx < 0) == (side == 0):
            goal = cpu.predict_y(b.x, b.y, b.vx, b.vy, g.paddle_x(side), f.y + rules.BALL_R, f.bottom - rules.BALL_R) + 0.32 * g.ph * math.sin(g.rally * 2.3)
        off = goal - g.paddle_y[side]
        return 0.0 if abs(off) < 9 else math.copysign(min(1.0, abs(off) / 24), off)

    def run(self, seconds: float, hands: bool = True, push: float | None = None) -> None:
        """Play on (without rendering the 3D scene, when there is no window). ``push``: the left paddle is pushed that way, and
        nobody moves the other."""
        g = self.g
        if self.headless:
            g.view.shoot = lambda *_a: None
        if push is not None:
            g._keyboard_axes = lambda: (push, 0.0)
        elif hands:
            g._keyboard_axes = lambda: (self.hand(0), self.hand(1) if g.two_players else 0.0)
        for _ in range(max(1, round(seconds / STEP))):
            self.app.step(1, STEP)
        g.__dict__.pop("_keyboard_axes", None)
        g.view.__dict__.pop("shoot", None)

    def shown(self) -> None:
        """A last frame for the picture, without the trophy notices a fresh save would show."""
        if not self.headless:
            t0 = time.perf_counter()
            for _ in range(120):
                self.app.draw()
            self.fps = 120 / (time.perf_counter() - t0)
        self.app.toasts.items.clear()
        self.app.step(1, 1 / 480)

    def _until(self, done, most: float = 4.0, push: float | None = None) -> None:
        for _ in range(round(most / STEP)):
            if done():
                return
            self.run(STEP, push=push)

    # ------------------------------------------------------------------ the moments
    def ready(self) -> None:
        self.begin(EASY)
        self.run(1.0, hands=False)
        self.shown()

    def garden(self) -> None:
        self.begin(EASY, (2, 1), 4, (905, 210, 158, 640, 0.7), (430, 230))
        self.run(0.42)
        self.shown()

    def salon(self) -> None:
        self.begin(USUAL, (4, 3), 9, (262, 560, -31, 940, -1.0), (545, 330))
        self.run(0.42)
        self.shown()

    def midnight(self) -> None:
        self.begin(HARD, (5, 4), 12, (1085, 330, 197, 1130, 0.9), (400, 330))
        self.run(0.36)
        self.shown()

    def terrace(self) -> None:
        self.begin(TWO, (3, 3), 5, (330, 300, 36, 760, 0.8), (280, 520))
        self.run(0.42)
        self.shown()

    def serve(self) -> None:
        """Three, two, one: and arrows that say who it goes to."""
        from arcadium.games.paddle_duel import game as rules

        self.begin(HARD, (1, 2), paddles=(420, 390))
        g = self.g
        g.state, g.serve_len, g.serve_t, g.serve_dir = "serve", rules.SERVE_QUICK, rules.SERVE_QUICK, -1
        g.view.hud.ready_a, g.view.hud.t = 0.0, 1.0
        self.run(0.5)
        self.shown()

    def hit(self) -> None:
        """The moment the ball meets leather."""
        self.begin(TWO, (2, 5), 7, (420, 330, 172, 980, 0.4), (366, 420))
        g = self.g
        self._until(lambda: g.rally > 7)
        self.run(0.05)
        self.shown()

    def long(self) -> None:
        """A rally that has gone on too long: the ball at its hottest, and hardly any paddle left."""
        self.begin(HARD, (6, 5), 31, (205, 300, 22, 1490, 0.6), (315, 470))
        self.run(0.33)
        self.shown()

    def _lose(self, mode: str, scores, seconds: float) -> None:
        """Somebody misses, on the right."""
        self.begin(mode, scores, 6, (1040, 430, 14, 900, 0.0), (400, 250))
        g = self.g
        if g.cpu is not None:
            g.cpu.update = lambda *_a, **_k: 0.0
        self._until(lambda: g.state != "play")
        if seconds > 0:
            self.run(seconds)
        self.shown()

    def point(self) -> None:
        self._lose(EASY, (3, 2), 0.10)

    def trough(self) -> None:
        self._lose(USUAL, (3, 2), 0.62)

    def throw(self) -> None:
        self._lose(TWO, (3, 2), 1.18)

    def last(self) -> None:
        """One more point decides it, for either of them."""
        self.begin(USUAL, (6, 6), 10, (880, 520, 205, 1080, -0.6), (420, 480))
        self.run(0.40)
        self.shown()

    def won(self) -> None:
        self._lose(HARD, (6, 5), 0.42)

    def thumb(self) -> None:
        """Two people at one touch screen."""
        self.begin(TWO, (1, 1), device="touch")
        g = self.g
        g.input.touches = {1: (0.0, 0.0), 2: (0.0, 0.0)}
        g.fingers, g.finger_side = {1: (300.0, 260.0), 2: (1000.0, 520.0)}, {1: 0, 2: 1}
        g.state = "idle"
        g._pointer_targets = lambda: False
        g.target_y = [260.0, 520.0]
        self.run(0.8, hands=False)
        self.shown()
        g.input.touches = {}

    def results(self) -> None:
        self.begin(USUAL, (6, 4), 6, (1040, 430, 14, 900, 0.0), (400, 250))
        g = self.g
        g.top_speed, g.play_time = 1126.0, 158.0
        g.cpu.update = lambda *_a, **_k: 0.0
        while self.app.top is g:
            g._results_delay = min(g._results_delay, 1.4)       # (what the match was like is in the sheet of the interface)
            self.run(STEP)
        while not self.app.top.covers_below:                # drawn: the results blur what is behind them until they are open
            self.app.step(1, 1 / 30)
        self.app.step(50, 1 / 30)
        self.app.toasts.items.clear()
        self.app.step(2)


    # ------------------------------------------------------------------ what the interface tells
    def _before(self, mode: str, device: str, **kw) -> None:
        self.begin(mode, device=device, **kw)
        self.run(1.82, hands=False)
        self.shown()

    def first(self) -> None:
        """Somebody's first match."""
        self._before(EASY, "keyboard", new=True)

    def later(self) -> None:
        """Later there is only what there is to beat."""
        self._before(HARD, "gamepad", kept={"won": 4, "lost": 9, "row": 2, "rallies": 23}, best=11)

    def fingers(self) -> None:
        """Two people at one touch screen, before their third match tonight."""
        from arcadium.games.paddle_duel import game as rules

        rules.TONIGHT[:] = [1, 1]
        self._before(TWO, "touch", kept={"rallies": 17})
        rules.TONIGHT[:] = [0, 0]

    def drum(self) -> None:
        """A point that curved past him: the number turns over."""
        self.begin(USUAL, (3, 2), 5, (640, 390, 14, 900, -0.9), (400, 250), kept={"rallies": 17})
        g = self.g
        g.cpu.update, g.struck = lambda *_a, **_k: 0.0, (0, 0.2, -0.9)
        self._until(lambda: g.state != "play")
        self.run(0.20)
        self.shown()

    def rally(self) -> None:
        """Nobody has played a longer rally at this table."""
        self.begin(USUAL, (4, 4), 17, (420, 330, 180, 1200, 0.0), (330, 420), kept={"rallies": 17})
        self._until(lambda: self.g.rally > 17)
        self.run(0.20)
        self.shown()

    def hint(self) -> None:
        """What a long rally does, for somebody who has just lost one."""
        self.begin(EASY, (2, 1), 11, (250, 430, 166, 900, 0.0), (250, 420), new=True, kept={"rallies": 9})
        g = self.g
        g.struck = (1, 0.1, 0.0)
        self._until(lambda: g.state != "play", push=0.0)
        self.run(1.25, push=0.0)
        self.shown()

    def decider(self) -> None:
        """One more point decides it, for either of them, and the count runs."""
        self.begin(HARD, (6, 6), kept={"rallies": 23}, device="touch")
        g = self.g
        g.state, g.serve_len, g.serve_t, g.serve_dir = "serve", 1.2, 0.92, 1
        self.run(0.40)
        self.shown()

    def _done(self, mode: str, points: str, speed: float, took: float, returned: tuple, **kw) -> None:
        """How a match went. ``points``: who made each (a capital: you), how (s, c, e; anything else is a plain one), and how long the
        rally was."""
        from arcadium.games.paddle_duel import game as rules

        story = []
        for word in points.split():
            who, hits = word[0], int(word[1:])
            story.append(rules.Point(0 if who.isupper() else 1, hits, {"s": "serve", "c": "curve", "e": "end"}.get(who.lower(), ""), 900.0, 90.0))
        last = story.pop()
        if sorted(sum(q.side == side for q in (*story, last)) for side in (0, 1))[1] != rules.WIN:
            raise ValueError(f"nobody has seven points: {points}")
        scores = [sum(q.side == side for q in story) for side in (0, 1)]
        way = (1040, 430, 14, 900, 0.0) if last.side == 0 else (250, 430, 166, 900, 0.0)
        self.begin(mode, scores, last.hits, way, (400, 250) if last.side == 0 else (250, 420), **kw)
        g = self.g
        g.points, g.best_rally, g.top_speed, g.play_time = story, max(q.hits for q in (*story, last)), speed, took
        g.returns, g.curved, g.ended = returned
        g.struck = None if last.how == "serve" else (last.side, 0.9 if last.how == "end" else 0.1, 0.9 if last.how == "curve" else 0.0)
        if g.cpu is not None and last.side == 0:
            g.cpu.update = lambda *_a, **_k: 0.0
        self._until(lambda: g.state != "play", push=0.0)
        self.run(5.6, push=0.0)
        self.shown()

    def victory(self) -> None:
        """The croupier has run down."""
        self._done(USUAL, "C5 x9 E3 C12 x4 P7 C6 e8 E19 C4", 1236.0, 143.0, (41, 12, 9), kept={"won": 3, "lost": 4, "row": 1, "rallies": 17}, best=10)

    def defeat(self) -> None:
        """The maestro takes his hat off to himself."""
        self._done(HARD, "P6 e9 s0 P11 x7 E8 c5 x13 P4 E10 x8 e14", 1310.0, 171.0, (52, 0, 11), kept={"won": 0, "lost": 5, "rallies": 23}, best=3)

    def evening(self) -> None:
        """Two people, and the cat."""
        from arcadium.games.paddle_duel import game as rules

        rules.TONIGHT[:] = [1, 1]
        self._done(TWO, "P3 e5 x2 c8 P6 x4 E9 s0 C7 P5 E12 C10", 1150.0, 129.0, (60, 14, 12), kept={"rallies": 17})
        rules.TONIGHT[:] = [0, 0]

    def cover(self) -> None:
        """The winter garden, from closer by than one ever sits: the ball is white hot, the bellboy is late, and the cat looks on."""
        from arcadium.engine.renderer3d import Camera

        self.begin(EASY, (5, 5), 13, (470, 520, -9, 1200, 0.35), (430, 300))
        view = self.g.view
        view.show_hud = False
        self.run(0.32)
        up, turn, away, at = math.radians(27.0), math.radians(-15.0), 2.75, (0.46, 0.10, -0.27)
        eye = (at[0] + away * math.sin(turn) * math.cos(up), at[1] + away * math.sin(up), at[2] + away * math.cos(turn) * math.cos(up))
        view.camera = lambda *_a: Camera(position=eye, target=at, fov=39.0, near=0.2, far=400.0)
        self.shown()

    # ------------------------------------------------------------------ the feel of it
    def closer(self, at, much: float = 0.3, hands: bool = True) -> None:
        """A last frame without the interface, and a closer look at a place in the room (metres)."""
        view = self.g.view
        view.show_hud = False
        self.shown()
        view.show_hud = True
        cam = view.camera()
        p = cam.projection(view.aspect) @ cam.view() @ (*(float(v) for v in at), 1.0)
        self.at = (0.5 + 0.5 * p[0] / p[3], 0.5 - 0.5 * p[1] / p[3], much)

    def _struck(self, scores, rally: int, ball, paddle: float, vy: float = 0.0, after: float = 0.05) -> None:
        self.begin(TWO, scores, rally, ball, (paddle, 420))
        self._until(lambda: self.g.rally > rally, push=vy)
        self.run(after)

    def tip(self) -> None:
        """Off the very end of the paddle, which is brass."""
        from arcadium.games.paddle_duel import art3d

        self._struck((2, 5), 5, (300, 330, 180, 900, 0.0), 384, after=0.035)
        self.closer((art3d.on_table(200, 340)[0], 0.0, art3d.on_table(200, 340)[1]), 0.24)

    def swipe(self) -> None:
        """Hit while the paddle was on its way: the ball leaves with a curve, and what flies off flies that way."""
        from arcadium.games.paddle_duel import art3d

        self._struck((2, 5), 5, (420, 500, 180, 900, 0.0), 290, 1.0, after=0.06)
        self.closer((art3d.on_table(230, 500)[0], 0.0, art3d.on_table(230, 500)[1]), 0.24)

    def embers(self) -> None:
        """Thirty hits: too hot to touch."""
        self.begin(HARD, (6, 5), 31, (980, 330, 172, 1490, -0.6), (400, 330))
        self.run(0.25)
        self.closer(self.g.view.sight.ball(self.g)[0], 0.34)

    def launch(self) -> None:
        from arcadium.games.paddle_duel import game as rules

        self.begin(EASY, (1, 2), paddles=(420, 390))
        g = self.g
        g.state, g.serve_len, g.serve_t, g.serve_dir = "serve", rules.SERVE_QUICK, 0.12, 1
        self._until(lambda: g.state == "play")
        self.run(0.17)
        self.closer((0.08, 0.0, 0.0), 0.3)

    def through(self) -> None:
        """What a hit sets off in everything that is metal: the light of it runs through the table."""
        self.begin(EASY, (4, 5), 9, (930, 330, 12, 1080, 0.0), (420, 330))
        self._until(lambda: self.g.rally > 9)
        self.run(0.20)
        self.at = (0.62, 0.62, 0.55)
        self.shown()

    def hair(self) -> None:
        """Past it, by the width of a finger."""
        from arcadium.games.paddle_duel import art3d

        self.begin(TWO, (4, 5), 6, (330, 330, 180, 900, 0.0), (404, 420))
        g = self.g
        self._until(lambda: g.passed, push=0.0)
        self.run(STEP, push=0.0)
        self.closer((art3d.on_table(150, 340)[0], 0.0, art3d.on_table(150, 340)[1]), 0.30)

    def slowly(self) -> None:
        """The ball that decides a match has all the time in the world."""
        self.begin(HARD, (6, 5), 21, (1040, 430, 14, 1180, 0.0), (400, 250))
        g = self.g
        g.cpu.update = lambda *_a, **_k: 0.0
        self._until(lambda: g.passed)
        self.run(0.16)
        self.shown()

    def _across(self, mode: str, scores, side: int, seconds: float, much: float = 0.42) -> None:
        """Whoever sits across, a while after a point."""
        self.begin(mode, scores, 6, (1040, 430, 14, 900, 0.0) if side == 0 else (250, 430, 166, 900, 0.0), (250, 420))
        g = self.g
        if side == 0:
            g.cpu.update = lambda *_a, **_k: 0.0
        self._until(lambda: g.state != "play", push=0.0)
        self.run(seconds, push=0.0)
        self.closer((2.05, 0.32, 0.0), much)

    def bell(self) -> None:
        """The bell boy has won a point."""
        self._across(EASY, (3, 2), 1, 0.62)

    def chips(self) -> None:
        """So has the croupier."""
        self._across(USUAL, (3, 2), 1, 0.78)

    def baton(self) -> None:
        """And so has the maestro."""
        self._across(HARD, (3, 2), 1, 0.70)

    def sad(self) -> None:
        """He has not."""
        self._across(USUAL, (3, 2), 0, 0.75)

    def paper(self) -> None:
        """You have won: the lamps run, and somebody has thought of paper."""
        self._across(EASY, (6, 4), 0, 0.85, 1.0)

    def rundown(self) -> None:
        """And his spring has run down."""
        self._across(HARD, (6, 4), 0, 1.30)

    def _visit(self, mode: str, what: str, pan: float, seconds: float, much: float, at=None) -> None:
        """Somebody comes by."""
        self.begin(mode, (3, 3), 2, (640, 390, 20, 640, 0.0), (390, 390))
        self.run(0.3)
        g, life = self.g, self.g.view.sight.life
        g._far_t = 99.0
        life.heard(what, pan)
        g.state = "idle"
        self.run(seconds, hands=False)
        self.closer(at or life.where(life.of(what)), much, hands=False)

    def bird(self) -> None:
        self._visit(EASY, "pd_bird", -0.28, 1.25, 0.40, (-0.75, -0.25, -2.0))

    def sprinkler(self) -> None:
        self._visit(EASY, "pd_sprinkler", -0.25, 0.80, 0.40, (-0.35, -0.55, -2.4))

    def mouse(self) -> None:
        """A clockwork one, and somebody who has seen it."""
        self._visit(USUAL, "pd_mouse", -0.5, 0.68, 0.40, (-0.75, -0.55, -1.7))

    def log(self) -> None:
        self._visit(USUAL, "pd_log", 0.0, 0.22, 0.40, (0.0, -0.45, -2.1))

    def airship(self) -> None:
        self._visit(HARD, "pd_airship", 0.5, 3.1, 0.50, (0.4, -0.4, -2.3))

    def piano(self) -> None:
        """Nobody is playing it."""
        self._visit(HARD, "pd_piano", -0.45, 0.88, 0.40, (-1.2, -0.3, -1.6))

    def gull(self) -> None:
        self._visit(TWO, "pd_gull", 0.5, 1.22, 0.40, (1.3, -0.1, -2.1))

    def steamer(self) -> None:
        self._visit(TWO, "pd_steamer", 0.5, 4.6, 0.40, (0.75, -0.1, -2.1))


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
