"""Stage the moments of Gem Cascade in the engine and save a picture of each, with a sheet of them all.

    python tools/gem_cascade_shots.py                      # 1920x1080, into ./gem-cascade-shots
    python tools/gem_cascade_shots.py --only power --size 3840x2160 --out shots

The game is the real one. Uses a save kept in memory, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--out", type=Path, default=Path("gem-cascade-shots"))
    ap.add_argument("--only", default="", help="moments whose name has this in it")
    args = ap.parse_args()
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

    import pygame

    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id
    from arcadium.games.gem_cascade import board as B

    size = tuple(int(v) for v in args.size.split("x"))
    store = Storage(memory=True)
    store.game("gem_cascade")["seen_help"] = True
    app = App(headless=True, audio=False, engine=True, storage=store, window_size=size)
    app.engine.set_quality("high")
    info = by_id("gem_cascade")
    args.out.mkdir(parents=True, exist_ok=True)
    kept = []

    def fresh(mode="Timed", device="mouse", seed=4):
        app.input.last_device = device
        random.seed(seed)
        old = app.current_game
        app.launch(info, mode, replace=old is not None)
        while app.current_game in (old, None):
            app.step(1)
        g = app.current_game
        while g.phase != "idle":
            g.update(1 / 60)
        app.step(30)
        return g

    def going(mode="Timed", points=640, **kw):
        g = fresh(mode, **kw)
        g.started = True
        g.points = g.shown = points
        g.view.hud.start_a = 0.0
        app.step(40)
        return g

    def until(seen, most=240):
        for _ in range(most):
            app.step(1)
            if seen():
                return
        raise SystemExit("the moment never came")

    def power(kind, mode, after):
        """That power in the middle of the wall, set off, and seen ``after`` that many frames."""
        g = going(mode)
        p = g.grid[4][4]
        p.special = kind
        if kind == B.PRISM:
            p.kind = B.PRISM_KIND
        else:
            for r, c in ((4, 3), (3, 5)):
                g.grid[r][c].kind, g.grid[r][c].special = p.kind, B.PLAIN
        app.step(2)
        g._try_swap(*(((4, 4), (4, 5)) if kind == B.PRISM else ((3, 5), (4, 5))))
        until(lambda: g.beams or g.bolts or g.view.water.rings)
        app.step(after)

    def hint():
        g = going("Moves")
        g.show_hint()
        app.step(38)

    def level():
        g = going(points=980)
        g._try_swap(*g.moves_cache[0])
        until(lambda: g.level == 2)
        app.step(12)

    def low():
        going().time_left = 7.4
        app.step(30)

    def results():
        g = going("Moves")                      # (no new level, which would give more swaps)
        g.moves_left = 1
        g._try_swap(*g.moves_cache[0])
        until(lambda: g.over, 1500)
        app.step(110)

    def moment(name, make):
        if args.only in name:
            make()
            im = app.engine.read()
            pygame.image.save(pygame.image.frombytes(im.tobytes(), (im.shape[1], im.shape[0]), "RGB"), str(args.out / f"{name}.png"))
            kept.append(args.out / f"{name}.png")
            print(name)

    moment("start-mouse", lambda: fresh())
    moment("start-gamepad", lambda: fresh("Moves", "gamepad"))
    moment("start-touch", lambda: fresh("Zen", "touch"))
    moment("hint", hint)
    moment("power-row", lambda: power(B.LINE_H, "Timed", 5))
    moment("power-column", lambda: power(B.LINE_V, "Moves", 5))
    moment("power-bomb", lambda: power(B.BOMB, "Timed", 7))
    moment("power-prism", lambda: power(B.PRISM, "Zen", 5))
    moment("level-up", level)
    moment("time-low", low)
    moment("results", results)
    if not kept:
        raise SystemExit(f"no moment has {args.only!r} in its name")

    w, h = 960, round(960 * size[1] / size[0])
    sheet = pygame.Surface((2 * w, (len(kept) + 1) // 2 * h))
    for i, p in enumerate(kept):
        sheet.blit(pygame.transform.smoothscale(pygame.image.load(str(p)), (w, h)), (i % 2 * w, i // 2 * h))
    pygame.image.save(sheet, str(args.out / "sheet.jpg"))


if __name__ == "__main__":
    main()
