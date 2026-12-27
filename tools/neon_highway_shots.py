"""Drive each Neon Highway stage in the engine window and save a screenshot of each, plus a 2 x 2 sheet.

    python tools/neon_highway_shots.py                    # 1920x1080, into ./neon-highway-shots
    python tools/neon_highway_shots.py --size 2560x1440 --seconds 6 --out shots
    python tools/neon_highway_shots.py --headless         # offscreen (for checking the tool)
    python tools/neon_highway_shots.py --cover            # remake the launcher's cover art (no HUD)

The game is the real one: a small driver holds the throttle and changes lanes to
pass traffic, so the frames show the game as it plays. Uses a fresh save folder
inside OUT, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--seconds", type=float, default=4.0, help="seconds of driving before each shot")
    p.add_argument("--out", default="neon-highway-shots", help="folder for the screenshots")
    p.add_argument("--mode", default="Arcade", choices=("Arcade", "Endless"))
    p.add_argument("--stages", type=int, default=4, help="how many stages to drive (1-4)")
    p.add_argument("--cover", action="store_true",
                   help="render the launcher's cover art (Neon Downtown, no HUD) into arcadium/assets/covers")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    args = p.parse_args(argv)
    size = tuple(int(v) for v in args.size.lower().split("x"))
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
    from arcadium.games.neon_highway import game as nh

    app = App(headless=args.headless, audio=False, engine=True, window_size=size)
    if app.engine is None:
        print("The engine window needs OpenGL 4.3.")
        return 1
    app.engine.set_quality("high")          # the pictures show the game at its best, whatever draws them and whatever is set
    app.storage.game("neon_highway")["seen_help"] = True
    app.launch(by_id("neon_highway"), args.mode)
    app.step(2)
    g = app.current_game
    held: set = set()

    def hold(keys) -> None:
        for k in held - keys:
            pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))
        for k in keys - held:
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
        held.clear()
        held.update(keys)

    def drive() -> None:
        """Throttle on, and steer for the lane with the most room ahead."""
        front = g.pos + nh.PLAYER_Z
        room = {}
        for lane in nh.LANE_X:
            ahead = [g._rel(c.z, front) for c in g.cars if abs(c.x - lane) < 0.3 and g._rel(c.z, front) > -800]
            room[lane] = min(ahead, default=1e9)
        lane = max(room, key=lambda k: (room[k], -abs(k - g.px)))
        keys = {pygame.K_UP}
        if g.bend and g.speed / nh.MAX_SPEED > g.bend[1]:
            keys = {pygame.K_DOWN}
        if lane - g.px > 0.06:
            keys.add(pygame.K_RIGHT)
        elif g.px - lane > 0.06:
            keys.add(pygame.K_LEFT)
        hold(keys)

    if args.cover:
        return _cover(app, g, drive, hold)
    shots = []
    for stage in range(1, max(1, min(4, args.stages)) + 1):
        if stage > 1:                                  # jump to the final checkpoint and over the line
            g.pos = g.track.length - 3000
            g.gate_i = len(g.track.gates) - 1
            g._checkpoint()
            for _ in g._prep:
                pass
            g.pos = g.track.length + 5
        g.time_left = max(g.time_left, 40.0)
        t0 = time.perf_counter()
        frames = int(args.seconds * 60)
        for _ in range(frames):
            drive()
            app.step(1)
        fps = frames / (time.perf_counter() - t0)
        img = app.engine.read()
        surf = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        path = out / f"stage{stage}-{g.view.stage.look.key}.png"
        pygame.image.save(surf, str(path))
        shots.append(surf)
        print(f"stage {stage} ({g.stage_name()}): {fps:.0f} fps, saved {path}")
    hold(set())
    if len(shots) < 4:
        return 0
    w, h = shots[0].get_size()
    sheet = pygame.Surface((w, h))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w // 2, h // 2)), ((i % 2) * w // 2, (i // 2) * h // 2))
    pygame.image.save(sheet, str(out / "stages.png"))
    print(f"sheet: {out / 'stages.png'}")
    return 0


def _cover(app, g, drive, hold) -> int:
    """Neon Downtown after a few seconds of driving, without the HUD, as the launcher's cover."""
    import pygame

    from arcadium.engine.assets import PACKAGE_ROOT

    g.pos = g.track.length - 3000
    g.gate_i = len(g.track.gates) - 1
    g._checkpoint()
    for _ in g._prep:
        pass
    g.pos = g.track.length + 5
    g.view.show_hud = False
    for _ in range(150):
        drive()
        g.time_left = 60.0
        app.step(1)
    hold(set())
    app.toasts.items.clear()
    app.step(1)
    img = app.engine.read()
    surf = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
    out = PACKAGE_ROOT / "covers" / "neon_highway.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(pygame.transform.smoothscale(surf, (1280, 720)), str(out))
    print(f"cover: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
