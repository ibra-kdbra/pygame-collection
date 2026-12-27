"""Fly Hyperdrive through its five sectors in the engine window and save a screenshot of each, plus a sheet.

    python tools/hyperdrive_shots.py                      # 1920x1080, into ./hyperdrive-shots
    python tools/hyperdrive_shots.py --size 2560x1440 --seconds 6 --out shots
    python tools/hyperdrive_shots.py --headless           # offscreen (for checking the tool)
    python tools/hyperdrive_shots.py --feel               # the Feel phase's moments instead of the five sectors
    python tools/hyperdrive_shots.py --cover              # remake the launcher's cover art (no HUD)
    python tools/hyperdrive_shots.py --interface          # the HUD's moments (interface.png)

The game is the real one: a small autopilot steers for the gaps and the orbs, so
the frames show the game as it plays. The last shot is a crash. ``--feel`` stages
the moments the effects are for (a near miss, a boost, top speed, a sector jump, a
gap and a crash) and saves them as a second sheet. Uses a fresh save folder inside
OUT, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def pilot(g) -> int:
    """Which way to steer (-1, 0 or 1): towards the clearest line through the hazards ahead, by the orbs."""
    import numpy as np

    from arcadium.games.hyperdrive.game import LANE, SHIP_HX

    xs = np.linspace(-LANE, LANE, 63)
    cost = np.abs(xs - g.x) * 0.02
    reach = max(25.0, g.v * 1.1)
    for o in g.obs:
        ahead = o.d - g.dist
        if -1.5 < ahead < reach:
            near = 1.0 / (1.0 + max(ahead, 0.0) / 10.0)         # the next row matters most
            cost += (np.abs(xs - o.x) < o.hx + SHIP_HX + 0.35) * 10.0 * near
    for x, d, _spin, taken in g.orbs:
        ahead = d - g.dist
        if not taken and 0 < ahead < reach:
            cost -= (np.abs(xs - x) < 1.0) * 0.5 / (1.0 + ahead / 10.0)
    target = float(xs[int(np.argmin(cost))])
    gap = target - g.x - g.vx / 11.0                            # where the ship would stop if it let go now
    return 1 if gap > 0.2 else -1 if gap < -0.2 else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--seconds", type=float, default=4.0, help="seconds of flying in each sector before its shot")
    p.add_argument("--out", default="hyperdrive-shots", help="folder for the screenshots")
    p.add_argument("--mode", default="Normal", choices=("Normal", "Insane"))
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage the HUD's moments (interface.png)")
    p.add_argument("--cover", action="store_true",
                   help="render the launcher's cover art (Neon Dusk, no HUD) into arcadium/assets/covers")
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
    from arcadium.games.hyperdrive.art3d import sector_for
    from arcadium.games.hyperdrive.game import SECTOR_TIME, Obs

    app = App(headless=args.headless, audio=False, engine=True, window_size=size)
    if app.engine is None:
        print("The engine window needs OpenGL 4.3.")
        return 1
    app.engine.set_quality("high")          # the pictures show the game at its best, whatever draws them and whatever is set
    app.storage.game("hyperdrive")["seen_help"] = True
    app.launch(by_id("hyperdrive"), args.mode)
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

    def fly(frames: int) -> float:
        t0 = time.perf_counter()
        for _ in range(frames):
            if not g.dead:
                steer = pilot(g)
                hold({pygame.K_RIGHT} if steer > 0 else {pygame.K_LEFT} if steer < 0 else set())
            app.step(1)
        return frames / (time.perf_counter() - t0)

    def save(name: str):
        img = app.engine.read()
        surf = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        path = out / f"{name}.png"
        pygame.image.save(surf, str(path))
        return surf, path

    app.step(30)
    save("start")
    if args.interface:
        return _interface(app, g, save, out)
    hold({pygame.K_RIGHT})                                  # steering launches the run
    app.step(3)
    if args.feel:
        hold(set())
        return _feel(app, g, save, out)
    if args.cover:
        return _cover(app, g, fly, hold)
    shots = []
    for n in range(5):
        if n:                                               # skip to just before the next sector
            g.run_time = SECTOR_TIME * n - 0.5
        fps = fly(int(args.seconds * 60))
        look = sector_for(g.view.shown())
        surf, path = save(f"sector{n + 1}-{look.key}")
        shots.append(surf)
        print(f"sector {n + 1} ({look.name}): {fps:.0f} fps, {'crashed' if g.dead else 'flying'}, saved {path}")
        if g.dead:
            return 1
    hold(set())
    # a block straight ahead: the crash, a third of a second in
    g.obs.append(Obs("cube", g.x, g.dist + g.v * 0.1 + 1.5, 0.9, 0.85, 1.7, 0, -1))
    app.step(24)
    surf, path = save("crash")
    shots.append(surf)
    print(f"crash: saved {path}")
    w, h = shots[0].get_size()
    sheet = pygame.Surface((w, h // 2 * 3))                 # two columns, three rows, each shot at half size
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w // 2, h // 2)), ((i % 2) * w // 2, (i // 2) * h // 2))
    pygame.image.save(sheet, str(out / "sectors.png"))
    print(f"sheet: {out / 'sectors.png'}")
    return 0


def _sheet(shots, out, name) -> None:
    import pygame

    w, h = shots[0].get_size()
    sheet = pygame.Surface((w, h // 2 * 3))                 # two columns, three rows, each shot at half size
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w // 2, h // 2)), ((i % 2) * w // 2, (i // 2) * h // 2))
    pygame.image.save(sheet, str(out / name))
    print(f"sheet: {out / name}")


def _interface(app, g, save, out) -> int:
    """Stage the HUD's moments: the start panel (keyboard, then gamepad), a knife-edge chain with points rising
    into the score, the last seconds of a sector, a new sector's banner, and the crash."""
    import pygame

    from arcadium.games.hyperdrive.game import SECTOR_TIME, Obs

    shots = []

    def shot(name: str) -> None:
        surf, path = save(f"interface-{name}")
        shots.append(surf)
        print(f"{name}: saved {path}")

    shot("start-keyboard")
    g.input.last_device = "gamepad"
    app.step(2)
    shot("start-gamepad")
    g.input.last_device = "keyboard"
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, mod=0, unicode="", scancode=0))
    app.step(2)
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_RIGHT, mod=0, unicode="", scancode=0))
    crash = g._crash
    g._crash = lambda: None
    g.run_time = 14.0
    app.step(40)
    g.obs.clear()
    for i in range(6):                                      # six near misses in a row
        g._near_miss(Obs("cube", g.x + 2.0, g.dist, 0.9, 0.85, 1.7, i % 3, 700 + i), 1, 0.2)
        app.step(8)
    g._collect([g.x, g.dist + 0.5, 0.0, False])
    app.step(6)
    shot("knife-edge")
    g.run_time = SECTOR_TIME - 3.0                          # the last seconds: the card names the next world
    app.step(30)
    shot("next-sector")
    app.step(int(60 * 4.9))                                 # into sector 2: its banner, after the jump
    shot("new-sector")
    g._crash = crash
    g.obs.append(Obs("cube", g.x, g.dist + g.v * 0.05 + 1.5, 0.9, 0.85, 1.7, 0, -1))
    app.step(50)
    shot("wrecked")
    _sheet(shots, out, "interface.png")
    return 0


def _cover(app, g, fly, hold) -> int:
    """Neon Dusk a few seconds into a run, without the HUD, as the launcher's cover."""
    import pygame

    from arcadium.gfx import covers

    fly(6 * 60)
    g.view.show_hud = False
    fly(20)
    hold(set())
    app.toasts.items.clear()
    app.step(1)
    img = app.engine.read()
    surf = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
    out = covers.path("hyperdrive")
    out.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(pygame.transform.smoothscale(surf, (1280, 720)), str(out))
    print(f"cover: {out} ({'crashed' if g.dead else 'flying'})")
    return 1 if g.dead else 0


def _feel(app, g, save, out) -> int:
    """Stage each moment the Feel phase added and save it: a near miss, a boost, top speed, a jump, a gap, a crash."""
    import pygame

    from arcadium.games.hyperdrive.game import SECTOR_TIME, SHIP_HX, Obs

    crash = g._crash
    g._crash = lambda: None                                 # staged moments only: nothing ends the run early

    def sector(n: int, into: float = 8.0) -> None:
        g.sector, g.pal_from, g.pal_to, g.pal_mix = n, n, n, 1.0
        g.run_time = SECTOR_TIME * n + into
        g.obs.clear()
        g.orbs.clear()
        app.step(20)
        g.obs.clear()
        g.orbs.clear()

    shots = []

    def shot(name: str) -> None:
        surf, path = save(f"feel-{name}")
        shots.append(surf)
        print(f"{name}: saved {path}")

    sector(1)                                               # a near miss in Emerald Void: sparks off the wing tip
    g.obs.append(Obs("bar", g.x + SHIP_HX + 0.2 + 3.0, g.dist + 12.0, 3.0, 0.8, 2.0, 1, 900))
    while g.near_total == 0:
        app.step(1)
    app.step(5)
    shot("near-miss")
    sector(0)                                               # the first orb starts a boost: a ring across the grid
    g.orbs.append([g.x, g.dist + 1.0, 0.0, False])
    app.step(9)
    shot("boost")
    sector(3, 20.0)                                         # top speed under boost in Ice Storm: warp lines
    g.boost = 3.0
    for _ in range(50):
        g.v = 72.0
        app.step(1)
    shot("top-speed")
    sector(1, 21.0)                                         # the jump from Emerald Void into Solar Flare
    g.run_time = SECTOR_TIME * 2 - 0.02
    app.step(int(60 * 1.15))
    shot("jump")
    sector(4)                                               # through a gap in Violet Abyss: the pylons flare
    g._wall(g.dist + 9.0, g.x, 4.4, 2.2, 0)
    for _ in range(200):
        app.step(1)
        if any(o.d - g.dist < -0.6 for o in g.obs):
            break
    shot("gap")
    g._crash = crash                                        # and a crash: the camera stops, the wreck flies on
    g.obs.append(Obs("cube", g.x, g.dist + g.v * 0.05 + 1.5, 0.9, 0.85, 1.7, 0, -1))
    app.step(26)
    shot("crash")
    w, h = shots[0].get_size()
    sheet = pygame.Surface((w, h // 2 * 3))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w // 2, h // 2)), ((i % 2) * w // 2, (i // 2) * h // 2))
    pygame.image.save(sheet, str(out / "feel.png"))
    print(f"sheet: {out / 'feel.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
