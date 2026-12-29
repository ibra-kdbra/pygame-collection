"""Play Paddle Duel's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/paddle_duel_shots.py                      # 1920x1080, into ./paddle-duel-shots
    python tools/paddle_duel_shots.py --size 2560x1440 --out shots
    python tools/paddle_duel_shots.py --headless           # offscreen (for checking the tool)
    python tools/paddle_duel_shots.py --only point,long    # just these; the sheet uses what is already in OUT

The game is the real one: before the first move, a rally in each of the four rooms, the count before a serve, a hit, a rally that
has gone on too long, a point, the ball in the trough and on its way back, match point, the end of a match, two people at one
touch screen, and the results. In a window it draws two seconds of each and prints the frame rate. Uses a fresh save folder inside
OUT, so your own progress is never touched.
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
STEP = 1 / 60
EASY, USUAL, HARD, TWO = "Vs CPU Easy", "Vs CPU", "Vs CPU Hard", "2 Players"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="paddle-duel-shots", help="folder for the screenshots")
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
    app.storage.game("paddle_duel")["seen_help"] = True
    stage = Stager(app, by_id("paddle_duel"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        getattr(stage, name)()
        img = app.engine.read()
        path = out / f"{name}.png"
        pygame.image.save(pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB"), str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in NAMES]
    if all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / "duel.png")
        print(f"sheet: {out / 'duel.png'}")
    return 0


class Stager:
    """Brings a match up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, mode: str = USUAL, scores=(0, 0), rally: int = 0, ball=None, paddles=(390, 390), seed: int = 5, device: str = "keyboard") -> None:
        """A match that stands at ``scores``, with the ball on its way (x, y, which way in degrees, how fast, how much spin)."""
        from arcadium.games.paddle_duel import game as rules

        self.fps = None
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

    def run(self, seconds: float, hands: bool = True) -> None:
        """Play on (without rendering the 3D scene, when there is no window)."""
        g = self.g
        if self.headless:
            g.view.shoot = lambda *_a: None
        if hands:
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

    def _until(self, done, most: float = 4.0) -> None:
        for _ in range(round(most / STEP)):
            if done():
                return
            self.run(STEP)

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
            self.run(STEP)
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
