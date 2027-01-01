"""Fly Flutter in the engine and save the moments of its interface, with a sheet of them all.

    python tools/flutter_shots.py                      # 1920x1080, into ./flutter-shots
    python tools/flutter_shots.py --only end --size 3840x2160 --out shots

The game is the real one, flown by a simple pilot. Uses a save kept in memory, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import datetime
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--out", type=Path, default=Path("flutter-shots"))
    ap.add_argument("--only", default="", help="moments whose name has this in it")
    args = ap.parse_args()
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

    import pygame

    from arcadium.app import App
    from arcadium.core.progress import DailyChallenge
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id
    from arcadium.games.flutter import game as rules

    size = tuple(int(v) for v in args.size.split("x"))
    store = Storage(memory=True)
    save = store.game("flutter")
    save["seen_help"] = True
    app = App(headless=True, audio=False, engine=True, storage=store, window_size=size)
    app.engine.set_quality("high")
    info = by_id("flutter")
    args.out.mkdir(parents=True, exist_ok=True)
    kept = []

    def fresh(device="keyboard", best=None, far=0, daily=None, seed=4, phase=0.06):
        app.storage.game_data("flutter")["far"] = {"Normal": far}
        app.input.last_device = device
        random.seed(seed)
        old = app.current_game
        app.launch(info, "Normal", replace=old is not None, daily=daily)
        while app.current_game in (old, None):
            app.step(1)
        g = app.current_game
        g.view.hud.best_at_start, g.phase = best, phase
        app.step(40)
        return g

    def fly(g, gates, draw=0):
        """On to that many gates, the last ``draw`` frames of it seen."""
        g.started = True
        for i in range(60000):
            k = next(k for k in g.gates if k.x > rules.MOTH_X - 60)
            low = k.gy + k.gh / 2 - rules.MOTH_R - 6 if g.gate_count % 6 == 4 and not k.amp else k.gy + min(46, k.gh * 0.2)       # now and then a close call
            if g.my + g.vy * 0.05 > low:
                g._flap()
            g.update(1 / 60)
            if g.dead:
                raise SystemExit(f"the pilot hit something after {g.gate_count} gates")
            if g.gate_count >= gates and i > draw:
                break
        g.view.hud.start_a = 0.0
        app.step(1)
        return g

    def end(g, how="bottom", wait=150):
        k = next(k for k in g.gates if not k.passed)
        if how == "water":                                      # nothing in the way of the fall
            g.gates = [q for q in g.gates if q.x < 60]
        while not g.dead:
            want = {"bottom": k.gy + k.gh / 2 + 22, "top": k.gy - k.gh / 2 - 30, "water": rules.GROUND_Y}[how]
            if how != "water" and g.my + g.vy * 0.05 > want:
                g._flap()
            g.update(1 / 60)
        while not g.landed:
            app.step(1)
        app.step(wait)
        return g

    def moment(name, make):
        if args.only in name:
            make()
            im = app.engine.read()
            pygame.image.save(pygame.image.frombytes(im.tobytes(), (im.shape[1], im.shape[0]), "RGB"), str(args.out / f"{name}.png"))
            kept.append(args.out / f"{name}.png")
            print(name)

    today = DailyChallenge(datetime.date(2026, 12, 29), "flutter", "Normal", 7)
    moment("start-first", lambda: fresh())
    moment("start-gamepad", lambda: fresh("gamepad", best=410, far=38))
    moment("start-daily", lambda: fresh("mouse", best=184, daily=today))
    moment("start-touch", lambda: fresh("touch", best=410, far=38, phase=0.5))
    moment("fly-furthest", lambda: fly(fresh(best=92, far=8), 7, 30))
    moment("fly-new-best", lambda: fly(fresh("touch", best=60, far=6, phase=0.55), 14))
    moment("end-short", lambda: end(fly(fresh(best=410, far=38), 3), "water"))
    moment("end-so-close", lambda: end(fly(fresh("mouse", best=214, far=19), 18), "top"))

    def long_one():
        g = fly(fresh("gamepad", best=214, far=19), 34)
        for i in (6, 7, 21):                                    # the pilot keeps away from the stone: its close calls are made up
            g.stones[i] = (*g.stones[i][:2], True)
        g.graze_count = 3
        end(g)
    moment("end-new-best", long_one)

    def results():
        g = end(fly(fresh(best=100, far=9), 12))
        g._results_delay = 0.0
        app.step(110)
    moment("results", results)

    w, h = 960, round(960 * size[1] / size[0])
    sheet = pygame.Surface((2 * w, (len(kept) + 1) // 2 * h))
    for i, p in enumerate(kept):
        sheet.blit(pygame.transform.smoothscale(pygame.image.load(str(p)), (w, h)), (i % 2 * w, i // 2 * h))
    pygame.image.save(sheet, str(args.out / "sheet.jpg"))


if __name__ == "__main__":
    main()
