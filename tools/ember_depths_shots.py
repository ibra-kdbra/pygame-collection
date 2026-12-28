"""Play Ember Depths' moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/ember_depths_shots.py                      # 1920x1080, into ./ember-depths-shots
    python tools/ember_depths_shots.py --size 2560x1440 --out shots
    python tools/ember_depths_shots.py --headless           # offscreen (for checking the tool)
    python tools/ember_depths_shots.py --only pack,map      # just these; the sheet uses what is already in OUT

The game is the real one, on real floors: the first steps, the four realms with whoever lives there, both bosses, the light
nearly out, a potion of Clarity, a scroll of Fire, a Powder Keg going up, coming down to a new realm, the pack, the map, a touch
screen, losing, and the way out. In a window it draws two seconds of each and prints the frame rate. Uses a fresh save folder
inside OUT, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent / "demos")]

NAMES = ("start", "undercroft", "hollow", "warden", "sunken", "ember", "eater", "dark", "clarity", "fire", "blast", "arrive", "pack", "map", "touch", "lost", "dawn", "results")
STEP = 1 / 60


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="ember-depths-shots", help="folder for the screenshots")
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
    app.storage.game("depths")["seen_help"] = True
    stage = Stager(app, by_id("depths"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        getattr(stage, name)()
        img = app.engine.read()
        path = out / f"{name}.png"
        pygame.image.save(pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB"), str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in NAMES]
    if all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / "depths.png")
        print(f"sheet: {out / 'depths.png'}")
    return 0


class Stager:
    """Brings a run up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, scene, device: str = "keyboard", **changes) -> None:
        """A run that has got to one of the target pictures' scenes (or to any seed's first floor), just come up out of the dark."""
        import ember_depths_target as target

        from arcadium.games.depths.world import World

        self.fps = None
        self.app.storage.submit("depths", 8640, "Normal")
        self.app.launch(self.info, "Normal")
        g = self.g = self.app.current_game
        g.input.release_all()
        g.input.last_device = device
        s = None if isinstance(scene, int) else {**target.SCENES[scene], **changes}
        g.w = World(scene if s is None else s["seed"])
        g.view.release()
        g.view.seed, g.view.depth, g.view.halls = g.w.seed, 0, None
        bolts = []
        if s is not None:
            target.compose(g, s, cleared=scene == "dawn")
            bolts, g.bolts = g.bolts, []
        while not g.view.loaded:
            g.view.arrive(0.01)
            time.sleep(0.005)
        if s is not None:
            g.view.want = g.view.facing = math.atan2(*s["face"])
        self.app.engine._fade = 0.0
        g.view.open = 1.0
        g.view.kit.sight.follow(g.w, g.rad_show)
        for m in g.w.mons:                                      # (everybody is where they are, and has been for a while)
            g.view._meet(m, 1.0)
        g.bolts = bolts

    def run(self, seconds: float) -> None:
        """Let time pass (without rendering the 3D scene, when there is no window)."""
        view = self.g.view
        if self.headless:
            view.shoot = lambda *_a: None
        for _ in range(max(1, round(seconds / STEP))):
            self.app.step(1, STEP)
        view.__dict__.pop("shoot", None)

    def shown(self) -> None:
        """The last frames for the picture, without the trophy notices a fresh save would show."""
        if not self.headless:
            t0 = time.perf_counter()
            for _ in range(120):
                self.app.draw()
            self.fps = 120 / (time.perf_counter() - t0)
        self.app.toasts.items.clear()
        self.app.step(len(self.g.w.inv) + 1, 1 / 480)           # (whatever is in the pack has its picture taken, one in a frame)

    def scene(self, key: str, seconds: float = 0.5, **changes) -> None:
        self.begin(key, **changes)
        if key != "eater":
            self.run(seconds)
        self.shown()

    # ------------------------------------------------------------------ the moments
    def start(self) -> None:
        self.begin(21)
        self.run(0.9)
        self.shown()

    def undercroft(self) -> None:
        """A blow lands."""
        self.begin("hero", hit=None)
        g = self.g
        self.run(0.4)
        g.w.might = 0
        foe = min((m for m in g.w.mons if m.awake), key=lambda m: math.dist((m.x, m.y), (g.w.px, g.w.py)))
        g.w.rng.seed(5)
        g._act("move", foe.x - g.w.px, foe.y - g.w.py)
        self.run(0.13)
        self.shown()

    def hollow(self) -> None:
        self.scene("hollow")

    def warden(self) -> None:
        self.scene("warden")

    def sunken(self) -> None:
        self.scene("sunken")

    def ember(self) -> None:
        self.scene("ember")

    def eater(self) -> None:
        self.scene("eater")

    def dark(self) -> None:
        self.scene("dark")

    def clarity(self) -> None:
        """Everybody is felt, through walls and out of the light."""
        self.begin("hollow", device="mouse", oil=52, foes=[("brute", 6, -2, {}), ("caster", -7, -1, {}), ("wraith", 5, 4, {}), ("bloat", -5, 4, {}), ("scuttler", 8, 2, {}), ("grunt", -2, -2, {})])
        g = self.g
        g.w.inv.insert(0, {"k": "potion", "id": "clarity"})
        g._use_slot(0)
        g.input.mouse_pos = (0.0, 0.0)
        self.run(0.5)
        self.shown()

    def fire(self) -> None:
        """The scroll: whoever you see within six tiles."""
        self.begin("sunken")
        g = self.g
        g._use_slot(next(i for i, it in enumerate(g.w.inv) if it.get("id") == "fire"))
        self.run(0.2)
        self.shown()

    def blast(self) -> None:
        """A Powder Keg goes up among its own."""
        self.begin("ember", foes=[("bloat", 1, 2, {"fuse": 1}), ("scuttler", 2, 3, {}), ("grunt", 2, 1, {}), ("brute", 3, -1, {}), ("caster", 5, 1, {"cd": 3})])
        self.run(0.2)
        self.g._act("wait")
        self.run(0.12)
        self.shown()

    def arrive(self) -> None:
        """Down the stairs into another realm."""
        self.begin(14)
        g = self.g
        while g.w.depth < 6:
            g.w.descend_to(g.w.depth + 1)
        g.w.oil = 96.0
        g._events((g.w.px, g.w.py))
        g.score = g._score_now()
        self.run(1.1)
        self.shown()

    def pack(self) -> None:
        self.begin("sunken")
        self.g._toggle_inv()
        self.g.inv_sel = 1
        self.run(0.4)
        self.shown()

    def map(self) -> None:
        self.begin("hollow", walked=150)
        self.g.map_mode = 1
        self.run(0.4)
        self.shown()

    def touch(self) -> None:
        """What fingers get to press."""
        self.begin("hero", device="touch", hit=None)
        g = self.g
        g.path = [(g.w.px - k, g.w.py) for k in range(1, 4) if g.w.floor.walkable(g.w.px - k, g.w.py)]
        g.lock = 9.0
        self.run(0.4)
        self.shown()

    def lost(self) -> None:
        self.begin("dark", hp=1)
        g = self.g
        g.w._hurt_player(9, "Pale Wraith")
        g._events((g.w.px, g.w.py))
        self.run(1.05)
        self.shown()

    def dawn(self) -> None:
        self.scene("dawn")

    def results(self) -> None:
        self.begin("dawn")
        g = self.g
        x, y = g.w.floor.exit
        g.w.px, g.w.py = next((x + a, y + b) for b in (1, 0, -1) for a in (0, 1, -1) if (a or b) and g.w.floor.walkable(x + a, y + b))
        g._act("move", x - g.w.px, y - g.w.py)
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
