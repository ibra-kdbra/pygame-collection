"""Fly Hex Pulse in the engine and save its moments, with a sheet of them all.

    python tools/hex_pulse_shots.py                          # 1920x1080, into ./hex-pulse-shots
    python tools/hex_pulse_shots.py --feel                   # a wall landing in each place, and the craft coming down
    python tools/hex_pulse_shots.py --interface              # before the start, while flying and after the end
    python tools/hex_pulse_shots.py --size 3840x2160 --out shots

The game is the real one: before the first key, the five places, the fall between two, and an end with the way that was open. Nothing is
hit until then. Uses a save kept in memory, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def interface(app, keep) -> None:
    """Before the start, while flying and after the end. How a run went before it is looked at is made up; the rest is the game."""
    import datetime

    from arcadium.core.progress import DailyChallenge
    from arcadium.games.base import by_id
    from arcadium.games.hex_pulse.render import SECTOR

    save = app.storage.game_data("hex_pulse")

    def fresh(reached=4, device="keyboard", best=None, first=0, daily=None):
        save["reached"] = reached
        app.input.last_device = device
        old = app.current_game
        app.launch(by_id("hex_pulse"), "Normal", replace=True, daily=daily)
        while app.current_game in (old, None):
            app.step(1)
        g = app.current_game
        g.begin_in(first)
        g.view.hud.best_at_start = best
        app.step(56)
        return g

    def fly(g, steps=1, until=None):
        """Stay in the gap."""
        for _ in range(steps if until is None else 3000):
            near = min((r for r in g.rows if not r.cleared and r.mask != 63), key=lambda r: r.T, default=None)
            if near is not None and near.T - g.now < 9:
                g.pa = (next(s for s in range(6) if not (near.mask >> s) & 1) + 0.5) * SECTOR
            app.step(1)
            if until is not None and until():
                return

    def finish(g, t, visits, marks, walls, wait=110):
        g.started = True
        fly(g, 150)
        if g.dead:
            raise SystemExit("it hit a wall")
        g.t, g.visits, g.marks, g.walls = t, visits, marks, walls
        g.close_calls = sum(k == "close" for _t, k in marks)
        g.best_run = min(3, g.close_calls)
        g.close_run = 0
        while not g.dead:
            near = min((r for r in g.rows if not r.rated), key=lambda r: r.T, default=None)
            if near is not None and near.T - g.now < 2:
                g.pa = (next(s for s in range(6) if (near.mask >> s) & 1 and not (near.thin >> s) & 1) + 0.5) * SECTOR
            app.step(1)
        app.step(wait)

    fresh(0)
    keep("first-game")
    fresh(4, best=43.2, first=2)
    keep("choose")
    fresh(2, "gamepad", best=31.0, first=1)
    keep("gamepad")
    fresh(3, "touch", best=43.2, first=3)
    keep("touch")
    fresh(4, "mouse", best=22.4, daily=DailyChallenge(datetime.date(2026, 1, 1), "hex_pulse", "Normal", 77))
    keep("daily")
    g = fresh(4, best=43.2)
    g.started = True
    fly(g, 60)
    g.close_calls, g.close_run = 4, 2
    fly(g, 120)
    keep("flying")
    g.view.hud.best_at_start = 9.0
    fly(g, until=lambda: g.stage == 1)
    fly(g, 55)
    keep("arrive")
    g = fresh(4, "touch", best=43.2, first=4)
    g.started = True
    g.press_r = 1.0
    fly(g, 90)
    keep("touch-flying")
    finish(fresh(1, best=43.2), 7.4, [(0, 0.0)], [(3.0, "close"), (3.5, "close")], 6)
    keep("end-short")
    finish(fresh(4, best=60.5, first=2), 58.1, [(2, 0.0), (3, 16.4), (4, 32.1), (0, 47.3)], [(3.0, "break"), (5.1, "close"), (9.0, "break"), (20.2, "close"), (36.0, "close"), (37.0, "close"), (50.0, "close")], 71)
    keep("end-close")
    finish(fresh(4, "touch", best=43.2, first=3), 74.6, [(3, 0.0), (4, 16.3), (0, 32.1), (1, 47.4), (2, 62.3)], [(t, "close") for t in (4.0, 9.0, 22.0, 41.0, 42.0, 43.0, 55.0)] + [(66.0, "break")], 96)
    keep("end-best")
    app.step(300)
    keep("results")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080")
    p.add_argument("--out", default="hex-pulse-shots")
    p.add_argument("--feel", action="store_true", help="the moments of phase 3 instead")
    p.add_argument("--interface", action="store_true", help="the moments of phase 4 instead")
    p.add_argument("--places", action="store_true", help="the pictures of the places the game itself shows, into its assets")
    args = p.parse_args(argv)
    os.environ["SDL_AUDIODRIVER"] = "dummy"

    import numpy as np
    import pygame

    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id
    from arcadium.games.hex_pulse.render import SECTOR
    from arcadium.games.hex_pulse.track import PLACES

    size = tuple(int(v) for v in args.size.split("x"))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    st = Storage(memory=True)
    st.game("hex_pulse")["seen_help"] = True
    st.game_data("hex_pulse")["reached"] = len(PLACES) - 1
    app = App(headless=True, audio=False, engine=True, storage=st, window_size=size)
    if app.engine is None:
        print("The engine needs OpenGL 4.3.")
        return 1
    app.engine.set_quality("high")
    app.input.last_device = "keyboard"
    random.seed(8)
    app.launch(by_id("hex_pulse"), "Normal")
    g = app.current_game
    kept = []

    def keep(name: str) -> None:
        a = np.ascontiguousarray(app.engine.read())
        im = pygame.image.frombytes(a.tobytes(), (a.shape[1], a.shape[0]), "RGB")
        pygame.image.save(im, str(out / f"{name}.png"))
        kept.append(im)

    if args.places:
        from arcadium.games.hex_pulse.hud3d import FOLDER

        FOLDER.mkdir(parents=True, exist_ok=True)
        for i, name in enumerate(PLACES):
            g.begin_in(i)
            g.view.show_hud = False
            g.rot, g.rot_target = 0.4, 0.0
            app.step(40)
            a = np.ascontiguousarray(app.engine.read())
            im = pygame.image.frombytes(a.tobytes(), (a.shape[1], a.shape[0]), "RGB")
            pygame.image.save(pygame.transform.smoothscale(im, (960, 540)), str(FOLDER / f"{name}.jpg"))
        print(f"{len(PLACES)} pictures in {FOLDER}")
        app.running = False
        return 0
    if args.interface:
        interface(app, keep)
    elif not args.feel:
        app.step(60)
        keep("start")
    for i, name in enumerate(PLACES if not args.interface else ()):
        if i:
            app.launch(by_id("hex_pulse"), "Normal", replace=True)
            while app.current_game in (g, None):
                app.step(1)
            g = app.current_game
            for _ in range(i):
                g.choose(1)
        g._hits = lambda row: False
        g.started = True
        if not args.feel:
            app.step(300)
            keep(name)
            continue
        app.step(150)
        row = min((r for r in g.rows if not r.landed), key=lambda r: r.T)
        gap = next(s for s in range(6) if not (row.mask >> s) & 1)
        while not row.landed:
            g.pa = (gap + 0.5) * SECTOR
            app.step(1)
        app.step(8)
        keep(f"{name}-lands")
    if args.feel:
        for name in ("lacquer", "clockwork", "ice"):       # from the last place on into the first ones
            while g.touch_at is None:
                app.step(1)
            while g.touch_at is not None:
                app.step(1)
            app.step(5)
            keep(f"{name}-touch")
    elif not args.interface:
        while g.fall > 1.5:
            app.step(1)
        keep("fall")
        del g._hits
        while not g.dead:
            app.step(1)
        app.step(75)
        keep("end")

    w, h = 960, round(960 * size[1] / size[0])
    sheet = pygame.Surface((w * 2, h * -(-len(kept) // 2)))
    for i, im in enumerate(kept):
        sheet.blit(pygame.transform.smoothscale(im, (w, h)), (i % 2 * w, i // 2 * h))
    pygame.image.save(sheet, str(out / "sheet.jpg"))
    print(f"{len(kept)} pictures and sheet.jpg in {out}")
    app.running = False
    return 0


if __name__ == "__main__":
    sys.exit(main())
