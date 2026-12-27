"""Run Dune Runner through a day in the engine window and save a screenshot of each time of day, plus a sheet.

    python tools/dune_runner_shots.py                      # 1920x1080, into ./dune-runner-shots
    python tools/dune_runner_shots.py --size 2560x1440 --out shots
    python tools/dune_runner_shots.py --headless           # offscreen (for checking the tool)
    python tools/dune_runner_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/dune_runner_shots.py --interface          # the HUD's moments (interface.png)
    python tools/dune_runner_shots.py --cover              # remake the launcher's cover art (no HUD)

The game is the real one, with its own autopilot (the Autopilot secret word) doing the jumping and ducking,
so the frames show the game as it plays: dawn, midday, dusk and night, a drone being ducked, a sinkhole being
cleared, and a crash. ``--feel`` stages the moments the effects are for (dust at speed, a take-off, a landing,
a slide under a drone, a skimmer's wash, a sinkhole's rim crumbling, a tumble and a fall) and saves them as a
second sheet. Uses a fresh save folder inside OUT, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

DAY = (("dawn", 0.02), ("midday", 0.25), ("dusk", 0.46), ("night", 0.75))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="dune-runner-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage the HUD's moments (interface.png)")
    p.add_argument("--cover", action="store_true",
                   help="render the launcher's cover art (dusk, no HUD) into arcadium/assets/covers")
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
    from arcadium.games.dune_runner.game import FOX_X, WIDTH, Obstacle

    app = App(headless=args.headless, audio=False, engine=True, window_size=size)
    if app.engine is None:
        print("The engine window needs OpenGL 4.3.")
        return 1
    app.engine.set_quality("high")          # the pictures show the game at its best, whatever draws them and whatever is set
    app.storage.game("dune_runner")["seen_help"] = True
    app.launch(by_id("dune_runner"), None)
    app.step(2)
    g = app.current_game

    def run(frames: int) -> float:
        t0 = time.perf_counter()
        app.step(frames)
        return frames / (time.perf_counter() - t0)

    def save(name: str):
        img = app.engine.read()
        surf = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        path = out / f"{name}.png"
        pygame.image.save(surf, str(path))
        return surf, path

    def until(test, limit: int = 900) -> bool:
        for _ in range(limit):
            if test():
                return True
            app.step(1)
        return False

    app.step(20)
    if args.feel:
        return _feel(app, g, save, until, out)
    if args.interface:
        return _interface(app, g, save, until, out)
    if args.cover:
        return _cover(app, g, until)
    shots = [save("start")[0]]
    g.cheats["autopilot"] = True                         # set directly: no banner, the run just plays itself
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode=" ", scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_SPACE, mod=0, unicode=" ", scancode=0))
    app.step(2)
    g.t = 30.0                                           # past the opening: tall spires, twins and drones
    for name, phase in DAY:
        g.phase, g.phase_offset = phase, 0.0
        fps = run(150)
        # wait for something on screen near the fox
        until(lambda: any(FOX_X - 80 < o.x < FOX_X + 700 for o in g.obstacles), 240)
        surf, path = save(name)
        shots.append(surf)
        print(f"{name}: {fps:.0f} fps, {'crashed' if g.dead else 'running'}, saved {path}")
        if g.dead:
            return 1
    # a blue drone being ducked, at dusk
    g.phase = 0.4
    g.obstacles = [o for o in g.obstacles if o.x > WIDTH]
    g.plan = [("drone_mid", None)]
    g.cooldown = 0.0
    until(lambda: any(o.kind == "drone_mid" and o.x < FOX_X + 120 for o in g.obstacles))
    surf, _ = save("drone")
    shots.append(surf)
    # a sinkhole being cleared, at midday
    g.phase = 0.3
    g.plan = [("pit", None)]
    g.cooldown = 0.0
    until(lambda: any(o.kind == "pit" and o.x < FOX_X + 160 for o in g.obstacles))
    surf, _ = save("sinkhole")
    shots.append(surf)
    # a spire straight ahead: the crash (the run cleared first, so nothing else gets the fox)
    until(lambda: g.on_ground and not any(o.kind == "pit" and o.x < FOX_X + 200 for o in g.obstacles))
    g.cheats["autopilot"] = False
    g.phase = 0.52
    g.obstacles = []
    g.plan = [("spire_s", None)]
    g.cooldown = 1e9
    app.step(20)
    g.obstacles.append(Obstacle("spire_t", FOX_X + 140))
    until(lambda: g.dead, 120)
    app.step(18)
    surf, path = save("crash")
    shots.append(surf)
    print(f"crash: saved {path}")
    _sheet(pygame, shots, out / "day.png")
    print(f"sheet: {out / 'day.png'}")
    return 0


def _feel(app, g, save, until, out) -> int:
    """Stage each moment the effects are for, on the real game, and save a sheet of them."""
    import pygame

    from arcadium.games.dune_runner.game import FOX_X, GROUND_Y, JUMP_V, Obstacle

    shots = []

    def shot(name: str) -> None:
        surf, path = save(f"feel-{name}")
        shots.append(surf)
        print(f"{name}: saved {path}")

    def tap(key, frames: int = 1) -> None:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0))
        app.step(frames)
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))

    def clear(phase: float, speed: float = 900.0) -> None:
        g.obstacles, g.plan, g.cooldown = [], [("spire_s", None)], 1e9
        g.phase, g.phase_offset, g.speed = phase, 0.0, speed

    tap(pygame.K_SPACE)
    g.t = 200.0                                          # top speed
    clear(0.3, 1100.0)
    app.step(50)
    shot("speed")                                        # dust at every footfall, wind streaks
    tap(pygame.K_SPACE, 4)
    shot("take-off")
    until(lambda: g.on_ground, 120)
    app.step(2)
    shot("landing")
    clear(0.42)
    g.obstacles = [Obstacle("drone_mid", FOX_X + 330)]
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0, unicode="", scancode=0))
    app.step(14)
    shot("slide")
    until(lambda: not g.obstacles or g.obstacles[0].x < FOX_X - 160, 120)    # ducked under it
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_DOWN, mod=0, unicode="", scancode=0))
    app.step(20)
    clear(0.47)
    g.cheats["autopilot"] = True                         # it hops the skimmer itself
    g.obstacles = [Obstacle("drone_low", FOX_X + 900)]
    until(lambda: g.obstacles and g.obstacles[0].x < FOX_X + 420, 200)
    shot("skimmer")
    app.step(40)
    g.cheats["autopilot"] = False
    clear(0.28)
    g.cheats["immortal"] = True                          # it lands back on the far side, not in the hole
    g.obstacles = [Obstacle("pit", FOX_X + 260, 320)]
    until(lambda: g.obstacles and g.obstacles[0].x < FOX_X + 140, 200)
    g.on_ground, g.vy, g.fy = False, JUMP_V * 0.6, GROUND_Y - 80   # in the air over it
    app.step(8)
    shot("sinkhole")
    app.step(60)
    g.cheats["immortal"] = False
    g.shield = 0.0
    clear(0.55)
    g.obstacles = [Obstacle("spire_t", FOX_X + 60)]
    until(lambda: g.dead, 120)
    app.step(14)
    shot("tumble")
    app.step(50)
    shot("knocked-out")
    _sheet(pygame, shots, out / "feel.png")
    print(f"sheet: {out / 'feel.png'}")
    return 0


def _interface(app, g, save, until, out) -> int:
    """Stage each of the HUD's moments, on the real game, and save a sheet of them."""
    import pygame

    from arcadium.games.dune_runner.game import FOX_X, Obstacle

    shots = []

    def shot(name: str) -> None:
        surf, path = save(f"interface-{name}")
        shots.append(surf)
        print(f"{name}: saved {path}")

    def key(k, down=True) -> None:
        kind = pygame.KEYDOWN if down else pygame.KEYUP
        pygame.event.post(pygame.event.Event(kind, key=k, mod=0, unicode="", scancode=0))

    app.step(20)
    shot("start")                                        # the start panel, with the keyboard's keys
    g.input.last_device = "touch"
    app.step(10)
    shot("start-touch")                                  # and with touch's, and the line between the zones
    g.input.last_device = "keyboard"
    key(pygame.K_SPACE)
    app.step(2)
    key(pygame.K_SPACE, False)
    g.data.get("hints", {}).clear()                      # the first-run hints, as a new player sees them
    g.hinted.clear()
    g.view.hud.best_at_start = 40                        # a best to beat, a little way ahead
    g.t, g.cooldown, g.plan = 20.0, 1e9, []
    app.step(40)
    g.obstacles = [Obstacle("drone_mid", FOX_X + 1000)]
    g.cheats["autopilot"] = True
    until(lambda: g.hint_left > 2.6, 200)
    app.step(12)
    shot("hint")
    until(lambda: g.view.hud.beat_best, 600)
    app.step(8)
    shot("new-best")
    g.phase = 0.36                                       # just before dusk: its banner slides in
    until(lambda: g.view.hud.banner is not None and g.view.hud.banner[0] == "Dusk", 400)
    app.step(30)
    shot("dusk")
    app.step(200)
    g._toggle_cheat("turbo")                             # a secret word
    app.step(20)
    shot("secret-word")
    app.step(120)
    g.cheats["autopilot"] = False
    g.obstacles, g.plan, g.cooldown = [], [("spire_s", None)], 1e9
    app.step(10)
    g.obstacles = [Obstacle("spire_t", FOX_X + 60)]
    until(lambda: g.dead, 120)
    app.step(55)
    shot("end")
    app.step(110)
    shot("results")
    _sheet(pygame, shots, out / "interface.png")
    print(f"sheet: {out / 'interface.png'}")
    return 0


def _cover(app, g, until) -> int:
    """Dusk, the fox in mid-leap over a saguaro with a drone coming, without the HUD, as the launcher's cover."""
    import pygame

    from arcadium.games.dune_runner.game import FOX_X, Obstacle
    from arcadium.gfx import covers

    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode=" ", scancode=0))
    app.step(2)
    g.cheats["autopilot"] = True
    g.t, g.cooldown, g.plan = 40.0, 1e9, []
    g.phase, g.phase_offset = 0.44, 0.0
    app.step(90)
    g.obstacles = [Obstacle("cactus_a", FOX_X + 700), Obstacle("drone_mid", FOX_X + 1300)]
    until(lambda: not g.on_ground and g.vy > -150 and g.obstacles and abs(g.obstacles[0].x - FOX_X + 30) < 60, 300)
    g.view.show_hud = False
    g.view.cover = True
    app.toasts.items.clear()
    app.step(1)
    img = app.engine.read()
    surf = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
    out = covers.path("dune_runner")
    out.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(pygame.transform.smoothscale(surf, (1280, 720)), str(out))
    print(f"cover: {out} ({'crashed' if g.dead else 'running'})")
    return 1 if g.dead else 0


def _sheet(pygame, shots, path, cols: int = 2) -> None:
    w, h = 960, 540
    rows = (len(shots) + cols - 1) // cols
    sheet = pygame.Surface((w * cols, h * rows))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w, h)), ((i % cols) * w, (i // cols) * h))
    pygame.image.save(sheet, str(path))


if __name__ == "__main__":
    raise SystemExit(main())
