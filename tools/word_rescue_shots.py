"""Play Word Rescue's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/word_rescue_shots.py                      # 1920x1080, into ./word-rescue-shots
    python tools/word_rescue_shots.py --size 2560x1440 --out shots
    python tools/word_rescue_shots.py --headless           # offscreen (for checking the tool)
    python tools/word_rescue_shots.py --only leaf,rise     # just these; the sheet uses what is already in OUT
    python tools/word_rescue_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/word_rescue_shots.py --interface          # the HUD's moments (interface.png)
    python tools/word_rescue_shots.py --cover              # remake the launcher's cover art

The game is the real one, playing real words: a page of each subject at a different moment (the first letters, a word
found, a balloon popping, the net, a hint, the last balloon), the leaf going over, the next page standing up, a key
chosen with the arrows on a long word, and the results. In a window it plays two seconds at each and prints the
frame rate, with the longest frame while a page turns. ``--feel`` stages the moments the motion and effects are for: a
letter struck, one flying off to burst a balloon, the burst, a hint, the last balloon, the hat thrown up by the net, a
word solved, the paper changing. ``--interface`` stages the start panel for each device, what a mistake costs, a hint, a
life lost and won back, a word's points, a new level, two thumbs typing, the end of a run and the results. ``--cover``
renders without the HUD into ``arcadium/assets/covers`` (use a size of 2560x1440 for it). Uses a fresh save folder
inside OUT, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import datetime
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NAMES = ("animals", "space", "food", "nature", "home", "travel", "leaf", "rise", "arrows", "results")
FEEL = ("strike", "shot", "burst", "glint", "last", "hat", "cheer", "paper")
INTERFACE = ("start", "start_pad", "start_touch", "cost", "tip", "caught", "mended", "tally", "flying", "level", "thumbs", "best", "over",
             "results")
STEP = 1 / 20


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="word-rescue-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage the HUD's moments (interface.png)")
    p.add_argument("--cover", action="store_true", help="render the launcher's cover art into arcadium/assets/covers")
    p.add_argument("--only", help="which moments, separated by commas (all of them)")
    args = p.parse_args(argv)
    size = tuple(int(v) for v in args.size.lower().split("x"))
    names, sheet = ((FEEL, "feel.png") if args.feel else (INTERFACE, "interface.png") if args.interface else
                    (("cover",), None) if args.cover else (NAMES, "places.png"))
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
    app.storage.game("word_rescue")["seen_help"] = True
    stage = Stager(app, by_id("word_rescue"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        getattr(stage, name)()
        img = app.engine.read()
        shot = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        pygame.image.save(shot, str(out / f"{name}.png"))
        print(f"{name}: {stage.rate()}saved {out / f'{name}.png'} ({time.perf_counter() - t0:.0f} s)", flush=True)
        if args.cover:
            print(f"  into {_keep(pygame, shot)}", flush=True)
    done = [out / f"{n}.png" for n in names]
    if sheet and all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / sheet)
        print(f"sheet: {out / sheet}")
    return 0


def _keep(pygame, shot) -> Path:
    """Save the cover (16:9) where the launcher looks for it."""
    from arcadium.gfx import covers

    file = covers.path("word_rescue")
    file.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(pygame.transform.smoothscale(shot, (1280, 720)), str(file))
    return file


class Stager:
    """Plays a word of each subject up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = self.worst = None

    def rate(self) -> str:
        fps = "" if self.fps is None else f"{self.fps:.0f} fps, "
        return fps if self.worst is None else f"{fps}longest frame {self.worst * 1000:.0f} ms, "

    # ------------------------------------------------------------------ helpers
    def open(self, mode: str, seed: int = 5) -> None:
        """A run whose words come from ``seed``, played for two seconds."""
        from arcadium.core.progress import DailyChallenge

        self.fps = self.worst = None
        self.app.launch(self.info, mode, daily=DailyChallenge(datetime.date(2026, 1, 1), self.info.id, mode, seed))
        self.g = self.app.current_game
        self._device("keyboard")                            # whatever the moment before was played with
        self.app.step(1)
        while not self.g.view.loaded:
            self.app.step(1)
            time.sleep(0.005)
        if self.headless:
            self.run(1.6)
        else:
            t0 = time.perf_counter()
            self.app.step(120)
            self.fps = 120 / (time.perf_counter() - t0)

    def run(self, seconds: float) -> None:
        """Play on (without rendering the 3D scene, when there is no window to show it in)."""
        if not self.headless:
            self.app.step(max(1, round(seconds * 60)))
            return
        r = self.g.view.r
        r.render = lambda _frame: None
        self.app.step(max(1, round(seconds / STEP)), STEP)
        del r.render

    def frames(self, n: int) -> None:
        """Exactly ``n`` frames on, the last one drawn: for moments that are over in a blink."""
        self.app.toasts.items.clear()
        if self.headless and n > 1:
            r = self.g.view.r
            r.render = lambda _frame: None
            self.app.step(n - 1)
            del r.render
            n = 1
        self.app.step(n)

    def until(self, met) -> None:
        """Play on until ``met()``, keeping the longest frame."""
        while not met():
            t0 = time.perf_counter()
            self.run(1 / 60)
            if not self.headless:
                self.worst = max(self.worst or 0.0, time.perf_counter() - t0)

    def right(self, n: int) -> None:
        """Find ``n`` more letters of the word, from its middle outwards."""
        left = sorted(set(self.g.letters) - self.g.revealed, key=lambda c: abs(self.g.letters.index(c) - len(self.g.letters) / 2))
        for ch in left[:n]:
            self.g.guess(ch)
            self.run(0.25)

    def wrong(self, n: int) -> None:
        """Miss ``n`` times, and let the last balloon's scraps start to fly."""
        for ch in [c for c in "QXZJKVBWGFYPUMCDHL" if c not in self.g.letters and c not in self.g.wrong][:n]:
            self.run(0.35)
            self.g.guess(ch)
        self.run(0.12)

    def solve(self) -> None:
        self.right(len(self.g.letters))

    def finish(self, frames: int = 2) -> None:
        """The last few frames, drawn, without the trophy notices a fresh save would show."""
        self.app.toasts.items.clear()
        self.app.step(frames)

    # ------------------------------------------------------------------ the moments
    def animals(self) -> None:
        self.open("Animals", 11)
        self.right(3)
        self.wrong(1)
        self.run(0.8)
        self.finish()

    def space(self) -> None:
        self.open("Space", 5)
        self.solve()
        self.run(0.2)
        self.finish(6)

    def food(self) -> None:
        self.open("Food", 5)
        self.right(2)
        self.wrong(2)
        self.finish()

    def nature(self) -> None:
        self.open("Nature", 5)
        self.right(2)
        self.wrong(self.g.cap)
        self.until(lambda: self.g.landed)
        self.run(0.9)
        self.finish()

    def home(self) -> None:
        self.open("Home", 5)
        self.right(2)
        self.run(0.5)
        self.g.use_hint()
        self.finish(9)

    def travel(self) -> None:
        self.open("Travel", 3)
        self.right(2)
        self.wrong(self.g.cap - 1)
        self.run(0.5)
        self.finish()

    def _turn(self) -> None:
        """From a Food word to a Space one."""
        self.open("Mixed", 11)
        while True:
            word, page = self.g.word, self.g.category
            self.solve()
            self.until(lambda word=word: self.g.word != word)
            if self.g.category != page:
                return

    def leaf(self) -> None:
        self._turn()
        self.until(lambda: self.g.view.phase == "leaf" and self.g.view.leaf > 0.6)
        self.finish(1)

    def rise(self) -> None:
        self._turn()
        self.until(lambda: self.g.view.phase == "rise" and self.g.view.up > 0.5)
        self.finish(1)

    def arrows(self) -> None:
        import pygame

        self.open("Home", 5)
        self.wrong(1)
        for key in (pygame.K_LEFT, pygame.K_LEFT, pygame.K_UP):
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0))
            pygame.event.post(pygame.event.Event(pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))
            self.app.step(1)
        self.finish(3)

    def results(self) -> None:
        self.open("Animals", 21)
        self.solve()
        self.until(lambda: self.g.state == "play")
        self.g.lives = 1
        self.wrong(self.g.cap)
        self.until(lambda: self.app.top is not self.g)
        while not self.app.top.covers_below:                # drawn: the results blur what is behind them until they are open
            self.app.step(1, STEP)
        self.run(1.7)
        self.finish()

    # ------------------------------------------------------------------ the feel of it
    def _next(self, there: bool) -> str:
        """A letter that is in the word, or one that isn't."""
        g = self.g
        return next(c for c in "ERSTNLIAOCDUGMHPBYFKWVXZJQ" if (c in g.letters) == there and c not in g.revealed | g.wrong)

    def strike(self) -> None:
        """A letter found: its bar at the paper, its tile starting to turn."""
        self.open("Home", 5)
        self.right(2)
        self.run(0.8)
        self.g.guess(self._next(True))
        self.frames(6)

    def shot(self) -> None:
        """One that isn't there flies off towards a balloon."""
        self.open("Travel", 3)
        self.right(1)
        self.run(0.8)
        self.g.guess(self._next(False))
        self.frames(4)

    def burst(self) -> None:
        """The balloon goes."""
        self.open("Nature", 5)
        self.right(1)
        self.run(0.8)
        self.g.guess(self._next(False))
        self.frames(11)

    def glint(self) -> None:
        """A hint on its way from the lamp to its tile."""
        self.open("Space", 5)
        self.right(1)
        self.run(0.8)
        self.g.use_hint()
        self.frames(10)

    def last(self) -> None:
        """One balloon left."""
        self.open("Animals", 11)
        self.right(2)
        self.wrong(self.g.cap - 1)
        self.run(1.2)                                       # till the scraps are down
        beads = self.g.view.fx3d.beads
        self.until(lambda: not len(beads.alive))
        self.until(lambda: len(beads.alive))                # and the next drops of sweat fly
        self.frames(12)

    def hat(self) -> None:
        """In the net, and the hat still in the air."""
        self.open("Food", 5)
        self.right(2)
        self.wrong(self.g.cap)
        self.until(lambda: self.g.landed)
        self.frames(14)

    def cheer(self) -> None:
        """A word solved without a wrong letter."""
        self.open("Home", 11)
        self.right(len(set(self.g.letters)) - 1)
        self.run(0.4)
        self.right(1)
        self.until(lambda: self.g.state_t > 0.38)
        self.frames(6)

    def paper(self) -> None:
        """The old sheet whisked away and the leaf in the air."""
        self._turn()
        self.until(lambda: self.g.view.feed < 0.2)
        self.frames(4)

    # ------------------------------------------------------------------ the interface
    def _next_word(self) -> None:
        """On to the next word, its page open."""
        word = self.g.word
        self.until(lambda: self.g.word != word)

    def _save(self, n: int, wrong: tuple = ()) -> None:
        """Save ``n`` words, with a wrong letter in those numbered in ``wrong``."""
        for i in range(n):
            if i in wrong:
                self.wrong(1)
            self.solve()
            self._next_word()

    def _device(self, name: str) -> None:
        self.g.input.last_device = name

    def start(self) -> None:
        self.open("Mixed", 11)
        self.frames(30)

    def start_pad(self) -> None:
        self.open("Space", 5)
        self._device("gamepad")
        self.frames(30)

    def start_touch(self) -> None:
        self.open("Food", 5)
        self._device("touch")
        self.frames(30)

    def cost(self) -> None:
        """A wrong letter, and what it took off the word, on the way to the best score."""
        self.app.storage.submit(self.info.id, 1240, "Animals", True)
        self.open("Animals", 8)
        self._save(2)
        self.right(2)
        self.wrong(1)
        self.frames(20)

    def tip(self) -> None:
        self.open("Travel", 3)
        self.g.view.hud.tips_done.add("vowels")
        self.right(1)
        self.wrong(self.g.cap - 2)
        self.run(1.0)
        self.frames(2)

    def caught(self) -> None:
        """A life lost: how near the word was."""
        self.open("Nature", 5)
        self.right(len(set(self.g.letters)) - 2)
        self.wrong(self.g.cap)
        self.until(lambda: self.g.landed)
        self.run(0.6)
        self.frames(2)

    def mended(self) -> None:
        """A life won back, popping in among the others."""
        self.open("Home", 11)
        self.g.lives = self.g.view.hud.lives = 1
        self.solve()
        self.until(lambda: self.g.view.hud.mended.get(1, -1) > 0.12)
        self.frames(1)

    def tally(self) -> None:
        self.open("Space", 5)
        self._save(1)
        self.wrong(1)
        self.solve()
        self.until(lambda: self.g.view.hud.tally[2] > 0.7)
        self.frames(1)

    def flying(self) -> None:
        """The points on their way to the score."""
        self.open("Food", 5)
        self._save(1)
        self.solve()
        self.until(lambda: self.g.view.hud.tally[2] > 1.18)
        self.frames(1)

    def level(self) -> None:
        """A new level, as its first page turns."""
        self.open("Mixed", 11)
        self._save(2, wrong=(1,))
        self.g.words_solved = 11                            # one short of Steady
        self._save(1)
        self.until(lambda: self.g.view.hud.banner is not None and self.g.view.hud.banner[2] > 1.0)
        self.frames(1)

    def thumbs(self) -> None:
        """Two fingers at once on a touch screen."""
        import pygame

        self.open("Animals", 8)
        w, h = self.g.view.ui_size
        for i, ch in enumerate((self._next(True), self._next(False))):
            x, y = self.g.view.pick_ui(*self.g.key_rects[ch].center)
            pygame.event.post(pygame.event.Event(pygame.FINGERDOWN, touch_id=1, finger_id=i, x=x / w, y=y / h, dx=0.0, dy=0.0))
        self.frames(9)

    def best(self) -> None:
        """Past the best score so far, on a run of words."""
        self.app.storage.submit(self.info.id, 700, "Travel", True)
        self.open("Travel", 3)
        self._save(3)
        self.run(1.0)
        self.frames(2)

    def over(self) -> None:
        """The end of a run: how near it was, and the words it saved."""
        self.open("Animals", 21)
        self._save(7, wrong=(2, 5))
        self.g.lives = self.g.view.hud.lives = 1
        self.right(len(set(self.g.letters)) - 1)
        self.wrong(self.g.cap)
        self.until(lambda: self.g.view.hud.end_t > 1.3)
        self.frames(2)

    def cover(self) -> None:
        """The explorer beside a giraffe, and most of its name, without the HUD."""
        from arcadium.engine.renderer3d import Camera

        self.open("Animals", 8)
        g = self.g
        g._pick_word = lambda: ("giraffe", "Animals")
        g._new_word(first=True)
        self.run(2.5)
        for ch in "GIRAE":
            g.guess(ch)
            self.run(0.3)
        self.run(1.5)
        self._device("touch")                               # no key marked as chosen
        g.view.show_hud = False
        g.view.shot = Camera(position=(-2.9, 1.4, 8.6), target=(-1.5, 0.82, -0.6), fov=36.5, near=2.0, far=60.0)
        self.frames(3)


def _sheet(pygame, shots, path, cols: int = 2) -> None:
    w, h = 960, 540
    rows = (len(shots) + cols - 1) // cols
    sheet = pygame.Surface((w * cols, h * rows))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w, h)), ((i % cols) * w, (i // cols) * h))
    pygame.image.save(sheet, str(path))


if __name__ == "__main__":
    raise SystemExit(main())
