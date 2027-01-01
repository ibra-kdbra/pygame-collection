"""Stage the moments of Four Up in the engine and save a picture of each, with a sheet of them all.

    python tools/four_up_shots.py                      # 1920x1080, into ./four-up-shots
    python tools/four_up_shots.py --only end --size 608x1080 --out shots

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
    ap.add_argument("--out", type=Path, default=Path("four-up-shots"))
    ap.add_argument("--only", default="", help="moments whose name has this in it")
    args = ap.parse_args()
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

    import pygame

    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id
    from arcadium.games.four_up import _SCRIPT
    from arcadium.games.four_up import logic as L

    size = tuple(int(v) for v in args.size.split("x"))
    store = Storage(memory=True)
    store.game("four_up")["seen_help"] = True
    app = App(headless=True, audio=False, engine=True, storage=store, window_size=size)
    app.engine.set_quality("high")
    info = by_id("four_up")
    args.out.mkdir(parents=True, exist_ok=True)
    kept = []

    def fresh(mode="Vs CPU", device="mouse", seed=4):
        random.seed(seed)
        old = app.current_game
        app.launch(info, mode, replace=old is not None)
        while app.current_game in (old, None):
            app.step(1)
        app.input.last_device = device
        g = app.current_game
        until(g, lambda: g.state == "turn")
        app.step(30)
        return g

    def until(g, seen, most=4000):
        for _ in range(most):
            if seen():
                return
            g.update(1 / 60)
        raise SystemExit("the moment never came")

    def play(g, columns):
        """These discs, by both sides in turn."""
        for c in columns:
            until(g, lambda: g.state == "turn")
            g._drop(c)
        until(g, lambda: g.state != "drop")

    def turn(mode="Vs CPU Hard", device="mouse", cpu=False):
        g = fresh(mode, device)
        play(g, [3, 3, 4, 2, 2, 4, 3, 3] + [5] * cpu)
        until(g, lambda: g.state == "turn")
        if cpu:
            g.think_min = 99
        app.step(20)

    def won(device="mouse"):
        g = fresh(device=device)
        play(g, _SCRIPT)
        app.step(80)

    def serve():
        g = fresh("2 Players")
        play(g, _SCRIPT)
        until(g, lambda: g.round == 2)
        app.step(24)

    def by_the_cpu(g, rounds_for_cpu):
        """Real rounds against the CPU's own search: the player drops whatever goes, or what the search finds."""
        def best():
            s = L.Search(g.board, 6, {}, g.rng)
            while not s.done:
                s.step(50)
            return s.best
        while not g.over:
            until(g, lambda: g.state == "turn" or g.over)
            if g.over:
                break
            weak = g.round in rounds_for_cpu
            me = g.board.to_move == 0
            g._drop(g.rng.choice(g.board.legal()) if weak == me else best())
            until(g, lambda: g.state != "drop")

    def end(mode="Vs CPU", lost=(2, 4), device="mouse", results=False, wait=150):
        g = fresh(mode, device)
        by_the_cpu(g, lost)
        app.step(wait)
        if results:
            g._results_delay = 0.0
            app.step(70)

    def moment(name, make):
        if args.only in name:
            make()
            im = app.engine.read()
            pygame.image.save(pygame.image.frombytes(im.tobytes(), (im.shape[1], im.shape[0]), "RGB"), str(args.out / f"{name}.png"))
            kept.append(args.out / f"{name}.png")
            print(name)

    moment("start-mouse", lambda: fresh())
    moment("start-keys", lambda: fresh("Vs CPU Hard", "keyboard"))
    moment("start-touch", lambda: fresh("2 Players", "touch"))
    moment("turn-yours", turn)
    moment("turn-thinking", lambda: turn(cpu=True))
    moment("round-won", won)
    moment("round-next", serve)
    moment("end-won", lambda: end())
    moment("end-lost", lambda: end("Vs CPU Hard", (1, 2, 4), "keyboard"))
    moment("end-two", lambda: end("2 Players", (), "gamepad"))
    moment("results", lambda: end(lost=(1, 2, 4), results=True))
    if not kept:
        raise SystemExit(f"no moment has {args.only!r} in its name")

    w, h = 960, round(960 * size[1] / size[0])
    across = 2
    if size[0] < size[1]:
        w, h, across = 480, round(480 * size[1] / size[0]), 4
    sheet = pygame.Surface((across * w, -(-len(kept) // across) * h))
    for i, p in enumerate(kept):
        sheet.blit(pygame.transform.smoothscale(pygame.image.load(str(p)), (w, h)), (i % across * w, i // across * h))
    pygame.image.save(sheet, str(args.out / "sheet.jpg"))


if __name__ == "__main__":
    main()
