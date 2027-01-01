"""How long every engine-drawn game takes to make a frame.

    python tools/graphics_bench.py [--size 1920x1080] [--quality low] [--games neon_highway,lantern_maze]

``cpu`` is the time Python and the driver spend preparing a frame, ``gpu`` the graphics card's own time for it
(both the median, in milliseconds), ``worst`` the slowest whole frame. 16.7 ms is 60 frames a second.
"""

import argparse
import os
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

GAMES = "neon_highway,lantern_maze,spectre_hunter,dune_runner,hyperdrive,marble_tilt,skyline_stack,block_roll,word_rescue,neon_arena,depths,astro_drift,paddle_duel,hex_pulse,flutter,gem_cascade,blockfall,serpent"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--size", default="1920x1080")
    p.add_argument("--quality", default="")
    p.add_argument("--games", default=GAMES)
    p.add_argument("--frames", type=int, default=60)
    args = p.parse_args()

    import pygame

    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id

    size = tuple(int(v) for v in args.size.split("x"))
    app = App(headless=True, audio=False, engine=True, window_size=size, storage=Storage(memory=True))
    if args.quality:
        app.set_quality(args.quality)
    ctx = app.engine.ctx
    print(f"{app.engine.info['GL_RENDERER']}, {args.size} {args.quality}")
    for name in args.games.split(","):
        random.seed(5)
        info = by_id(name)
        app.launch(info, info.modes[info.default_mode] if info.modes else None)
        app.step(3)
        until = time.perf_counter() + 30
        while not getattr(getattr(app.current_game, "view", None), "loaded", True) and time.perf_counter() < until:
            app.step(1)                          # places that are made in the background: loading is not what is measured
            time.sleep(0.01)
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP, mod=0, unicode="", scancode=0))
        app.step(25)
        ctx.finish()
        cpu, gpu, whole = [], [], []
        for _ in range(args.frames):
            query = ctx.query(time=True)
            start = time.perf_counter()
            with query:
                app.step(1)
            cpu.append((time.perf_counter() - start) * 1000)
            ctx.finish()
            whole.append((time.perf_counter() - start) * 1000)
            gpu.append(query.elapsed / 1e6)
        print(f"{name:16} cpu {statistics.median(cpu):6.1f}  gpu {statistics.median(gpu):6.1f}  worst {max(whole):6.1f}",
              flush=True)
        while app.stack:
            app.pop()
        app.running = True


if __name__ == "__main__":
    main()
