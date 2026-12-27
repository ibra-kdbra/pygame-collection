"""Play Spectre Hunter's moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/spectre_hunter_shots.py                      # 1920x1080, into ./spectre-hunter-shots
    python tools/spectre_hunter_shots.py --size 2560x1440 --out shots
    python tools/spectre_hunter_shots.py --headless           # offscreen (for checking the tool)
    python tools/spectre_hunter_shots.py --only duchess,regent  # just these; the sheet uses what is already in OUT
    python tools/spectre_hunter_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/spectre_hunter_shots.py --interface          # the menu's and the HUD's moments (interface.png)
    python tools/spectre_hunter_shots.py --places             # remake the stage select's pictures of the places
    python tools/spectre_hunter_shots.py --cover              # remake the launcher's cover art

The game is the real one, with the hunter moved to each place: the stage select, the six stages with their spectres,
both bosses at work, a floor crumbling away and an Endless run. In a window it plays two seconds at each and prints
the frame rate. ``--feel`` stages the moments the effects are for: a hard landing, the beam, spectres going out, a
charge, a bottle and a book breaking, a slab giving way, a lantern catching, the fall, and a boss's worst.
``--interface`` stages the stage select, the start panel, hints, hearts lost, both bosses' bars, the fall, the gate and
the results. ``--places`` and ``--cover`` render without the HUD and write into ``arcadium/assets`` (use a size of
2560x1440 for them). Uses a fresh save folder inside OUT, so your own progress is never touched.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FEEL = ("landing", "beam", "banished", "charge", "smashed", "cave_in", "lantern", "fallen", "strike", "awakened", "banishing", "gate")
INTERFACE = ("menu", "menu_locked", "start", "start_pad", "hint", "last_heart", "lit", "rising", "wounded", "down", "tally",
             "results", "radiant_run", "swallowed")
# each place's picture: the stage, the hunter's column, the middle of the picture from there, who is about, how near
PLACES = {"town": (0, 24, (3.6, 2.1), [("Wisp", 7.6, 3.2)], 0.62),
          "graveyard": (1, 28, (3.4, 2.1), [("Bat", 6.6, 4.4), ("Bat", 5.0, 5.4)], 0.62),
          "manor": (2, 17, (3.6, 2.3), [("Poltergeist", 7.4, 2.9)], 0.64),
          "roofs": (3, 9, (1.4, 2.9), [("Bat", 5.6, 4.2)], 0.72),
          "vaults": (4, 12, (3.4, 1.9), [("Shade", 7.4, 0.0)], 0.58),
          "finale": (5, 14, (3.6, 2.4), [("Wisp", 6.0, 2.6), ("Wisp", 8.4, 4.4)], 0.68)}
NAMES = ("select", "streets", "graves", "manor", "roofs", "vaults", "reckoning", "duchess", "regent", "endless")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="spectre-hunter-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage the menu's and the HUD's moments (interface.png)")
    p.add_argument("--places", action="store_true", help="render the stage select's pictures into arcadium/assets/places")
    p.add_argument("--cover", action="store_true", help="render the launcher's cover art into arcadium/assets/covers")
    p.add_argument("--only", help="which moments, separated by commas (all of them)")
    args = p.parse_args(argv)
    names, sheet = ((FEEL, "feel.png") if args.feel else (INTERFACE, "interface.png") if args.interface else
                    (tuple(PLACES), "places.png") if args.places else (("cover",), None) if args.cover else (NAMES, "stages.png"))
    size = tuple(int(v) for v in args.size.lower().split("x"))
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
    app.storage.game("spectre_hunter")["seen_help"] = True
    data = app.storage.game_data("spectre_hunter")
    data["unlocked"], data["stage_best"] = 5, [2140, 1875, 2610, 1990, 0, 0]
    stage = Stager(app, by_id("spectre_hunter"), args.headless)
    for name in only:
        t0 = time.perf_counter()
        stage.place(name) if args.places else getattr(stage, name)()
        note = stage.rate()
        img = app.engine.read()
        shot = pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB")
        pygame.image.save(shot, str(out / f"{name}.png"))
        print(f"{name}: {note}saved {out / f'{name}.png'} ({time.perf_counter() - t0:.0f} s)", flush=True)
        if args.places or args.cover:
            print(f"  into {_keep(pygame, shot, name)}", flush=True)
    done = [out / f"{n}.png" for n in names]
    if sheet and all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / sheet)
        print(f"sheet: {out / sheet}")
    return 0


def _keep(pygame, shot, name: str) -> Path:
    """Save a picture of a place (2:1, for its card) or the cover (16:9) where the game looks for it."""
    from arcadium.games.spectre_hunter.menu3d import FOLDER
    from arcadium.gfx import covers

    w, h = shot.get_size()
    if name == "cover":
        file, size = covers.path("spectre_hunter"), (1280, 720)
    else:
        file, size = FOLDER / f"{name}.jpg", (1280, 640)
        shot = shot.subsurface((0, (h - w // 2) // 2, w, w // 2))
    file.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(pygame.transform.smoothscale(shot, size), str(file))
    return file


class Stager:
    """Puts the hunter in each place, with the spectres that live there up to something."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.fps = None

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def run(self, frames: int) -> None:
        """Play on (without drawing, when there is no window to draw to)."""
        view = self.g.view
        if self.headless:
            def on(_gfx) -> None:                           # the effects, the springs and the HUD go on
                dt = view._tick()
                if self.g.state == "select":
                    view.menu.update(dt)
                else:
                    view._motion(dt)
                    view.hud.update(dt)

            view.draw = on
            self.app.step(frames)
            del view.draw
            return
        t0 = time.perf_counter()
        self.app.step(frames)
        self.fps = frames / (time.perf_counter() - t0)

    def open(self, mode: str) -> None:
        self.app.launch(self.info, mode)
        self.g = self.app.current_game
        while not self.g.view.loaded:
            self.app.step(1)
            time.sleep(0.005)

    def stage(self, i: int, x: float | None = None) -> None:
        """Stage ``i`` with the hunter ``x`` tiles along it, the titles over."""
        self.open("Story")
        g = self.g
        g.begin_stage(i)
        while not g.view.loaded:
            self.app.step(1)
            time.sleep(0.005)
        g.started = True
        p = g.player
        if x is not None:
            p.teleport(x * 40, p.feet)
        self.settle()
        g.enemies = [e for e in g.enemies if e.kind == "boss" or abs(e.x - p.cx) > 700]

    def settle(self) -> None:
        g, p = self.g, self.g.player
        g.cam.snap(p.cx + 120, p.feet - 120)
        g.focus_y, g.lead = p.feet - 120, 120
        g.cam_floor = g.cam.x
        g.fade, g.banner_t, p.inv = 0.0, 9.0, 0.0

    def finish(self, frames: int = 2) -> None:
        """A last few frames, drawn."""
        self.g.floaters.items.clear()
        self.app.toasts.items.clear()
        self.app.step(frames)

    # ------------------------------------------------------------------ the moments
    def select(self) -> None:
        self.open("Story")
        self.app.step(3 if self.headless else 120)

    def streets(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.stage(0, 46)
        g, p = self.g, self.g.player
        self.run(100)
        shade = A.Shade(g, p.cx + 330, p.feet)
        shade.face, shade.state, shade.st = -1, "wind", 0.3
        g.enemies += [A.Wisp(g, p.cx + 230, p.feet - 190), shade]
        g.add_bolt(p.cx + 70, p.feet - 34, 0.0)
        self.finish(3)

    def graves(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.stage(1)
        g, p = self.g, self.g.player
        c, r = g.crumble_cells[1]
        p.teleport(c * 40 + 20, r * 40)
        self.settle()
        self.run(20)                                        # the slabs under it are shaking
        ghost = A.Poltergeist(g, p.cx + 250, p.feet - 150)
        ghost.state, ghost.st, ghost.thing, ghost.face = "wind", 0.5, 1, -1
        g.enemies += [ghost, A.Bat(g, p.cx + 420, p.feet - 260)]
        p.inv = 0.0
        self.finish()

    def manor(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.stage(2, 17)
        g, p = self.g, self.g.player
        self.run(100)
        shade = A.Shade(g, p.cx + 420, p.feet)
        shade.face, shade.state, shade.st = -1, "patrol", 0.3
        g.enemies += [shade, A.Poltergeist(g, p.cx + 300, p.feet - 190)]
        p.charge = 0.0
        g.add_beam(p.cx + 34, p.feet - 38, -0.35)
        self.finish(3)

    def roofs(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.stage(3, 9)
        g, p = self.g, self.g.player
        self.run(100)
        for k in range(3):
            g.enemies.append(A.Bat(g, p.cx + 180 + 130 * k, p.feet - 230 + 40 * (k % 2)))
        g.add_bolt(p.cx + 60, p.feet - 70, -0.5)
        self.finish(3)

    def vaults(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.stage(4, 12)
        g, p = self.g, self.g.player
        self.run(100)
        shade = A.Shade(g, p.cx + 300, p.feet)
        shade.face, shade.state, shade.dir, shade.st = -1, "charge", -1, 0.1
        g.enemies += [shade, A.Wisp(g, p.cx + 180, p.feet - 170)]
        self.finish(3)

    def reckoning(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.stage(5, 14)
        g, p = self.g, self.g.player
        self.run(100)
        g.enemies += [A.Wisp(g, p.cx + 220, p.feet - 150), A.Wisp(g, p.cx + 380, p.feet - 230), A.Bat(g, p.cx + 480, p.feet - 160)]
        self.finish(3)

    def _boss(self, i: int, attack: str, wait: int) -> None:
        self.stage(i)
        g = self.g
        p = g.player
        p.teleport(g.arena[0] + 8 * 40, g.arena[2])
        self.settle()
        self.run(70)                                        # the arena seals behind the hunter
        p.inv = 20.0
        g.boss._begin(g, attack)
        self.run(wait)
        p.inv = 0.0

    def duchess(self) -> None:
        self._boss(2, "ring", 60)
        self.finish(1)

    def regent(self) -> None:
        self._boss(5, "rain", 57)
        g, p = self.g, self.g.player
        g.boss.strikes = [s for s in g.boss.strikes if abs(s[0] - p.cx) > 40]
        self.finish(1)

    def endless(self) -> None:
        self.open("Endless")
        g, p = self.g, self.g.player
        g.started = True
        for _ in range(60):                                 # a few hundred metres on
            p.b.x += 240
            g._extend()
        c = int(p.cx // 40)
        row = next((r for r in range(3, g.m.rows) if g.m.kind_at(c, r) == "solid" and g.m.kind_at(c, r - 1) not in ("solid", "hazard")),
                   g.m.rows - 4)
        p.teleport(p.cx, row * 40)
        g.max_x = max(g.max_x, p.cx)
        self.settle()
        g.max_cam_x = g.cam.x
        self.run(30)
        p.inv = 0.0
        self.finish(9)                                      # the ground grows a piece a frame after such a jump


    # ------------------------------------------------------------------ the Feel phase's moments
    def until(self, done, most: int = 200) -> None:
        """Play on, a frame at a time, until ``done()``."""
        for _ in range(most):
            if done():
                return
            self.run(1)
        raise RuntimeError("the moment never came")

    def landing(self) -> None:
        self.stage(1, 11)
        p = self.g.player
        self.run(20)
        p.b.y -= 230
        p.b.vy, p.b.vx, p.b.on_ground = 700.0, 120.0, False
        self.until(lambda: p.b.on_ground)
        self.finish(5)

    def beam(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.stage(0, 46)
        g, p = self.g, self.g.player
        self.run(60)
        for k in range(3):
            w = A.Wisp(g, p.cx + 190 + 130 * k, p.feet - 38)
            w.amp, w.active = 4.0, True
            g.enemies.append(w)
        g.add_beam(p.cx + 34, p.feet - 38, 0.0)
        p.aim, p.aim_t, p.kick = 0.0, 0.5, 1.6
        self.finish(6)

    def banished(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.stage(2, 17)
        g, p = self.g, self.g.player
        self.run(60)
        who = [A.Shade(g, p.cx + 170, p.feet), A.Poltergeist(g, p.cx + 330, p.feet - 110), A.Bat(g, p.cx + 480, p.feet - 150)]
        for e in who:
            e.face, e.active = -1, True
        g.enemies += who
        self.run(1)
        for e in who:
            e.hurt(g, 9, 1)
        self.finish(16)

    def charge(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.stage(4, 12)
        g, p = self.g, self.g.player
        self.run(60)
        shade = A.Shade(g, p.cx + 520, p.feet)
        shade.face, shade.state, shade.dir, shade.st, shade.active = -1, "charge", -1, 0.1, True
        g.enemies.append(shade)
        p.holding, p.hold, p.aim, p.aim_t = True, 0.6, 0.0, 9.0
        self.run(24)
        p.charge = 0.8
        self.finish(3)

    def smashed(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.stage(2, 17)
        g, p = self.g, self.g.player
        self.run(60)
        for k in range(3):
            g.eshots.append(A.EShot(p.cx + 130 + 170 * k, p.feet - 60 + 30 * (k == 1), 0.0, 240.0, "object", k))
        self.until(lambda: not g.eshots)
        self.finish(9)

    def cave_in(self) -> None:
        self.stage(1)
        g, p = self.g, self.g.player
        c, r = g.crumble_cells[1]
        p.teleport(c * 40 + 20, r * 40)
        self.settle()
        self.until(lambda: g.gone)
        self.finish(7)

    def lantern(self) -> None:
        self.stage(3)
        g, p = self.g, self.g.player
        ln = g.lanterns[0]
        p.teleport(ln["x"] - 60, ln["y"])
        self.settle()
        self.run(30)
        p.teleport(ln["x"] - 24, ln["y"])
        self.finish(10)

    def fallen(self) -> None:
        self.stage(0, 46)
        g, p = self.g, self.g.player
        self.run(60)
        p.hp, p.inv = 1, 0.0
        g.hurt_player(1, p.cx + 30)
        self.finish(22)

    def strike(self) -> None:
        self._boss(5, "rain", 30)
        g, p = self.g, self.g.player
        p.inv = 9.0
        g.boss.strikes = [s for s in g.boss.strikes if abs(s[0] - p.cx) > 40]
        self.until(lambda: g.boss.strikes and g.boss.strikes[0][2])
        self.finish(5)

    def awakened(self) -> None:
        self._boss(2, "fan", 4)
        g = self.g
        g.boss.hurt(g, 14, 1)
        self.finish(12)

    def banishing(self) -> None:
        self._boss(5, "ring", 4)
        g = self.g
        g.boss.hurt(g, 99, 1)
        self.until(lambda: g.boss_done)
        self.finish(8)

    def gate(self) -> None:
        self.stage(0)
        g, p = self.g, self.g.player
        p.teleport(g.exit_pos[0] - 70, g.exit_pos[1])
        self.settle()
        self.run(30)
        p.teleport(g.exit_pos[0] - 26, g.exit_pos[1])
        self.until(lambda: g.over)
        self.run(8)
        self.finish(12)


    # ------------------------------------------------------------------ the Interface phase's moments
    def key(self, k) -> None:
        import pygame

        for kind in (pygame.KEYDOWN, pygame.KEYUP):
            pygame.event.post(pygame.event.Event(kind, key=k, mod=0, unicode="", scancode=0))

    def menu(self) -> None:
        self.open("Story")
        self.g.cursor = 2
        self.run(90)
        self.app.step(2)

    def menu_locked(self) -> None:
        self.menu()
        self.g.cursor = 5
        self.run(60)
        self.app.step(2)

    def _begin(self, i: int) -> None:
        self.open("Story")
        self.g.begin_stage(i)
        while not self.g.view.loaded:
            self.app.step(1)
            time.sleep(0.005)
        self.run(50)

    def start(self) -> None:
        self._begin(0)
        self.finish()

    def start_pad(self) -> None:
        self._begin(2)
        self.g.input.last_device = "gamepad"
        self.finish()
        self.g.input.last_device = "keyboard"

    def hint(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.app.storage.game_data("spectre_hunter").pop("tips", None)
        self.stage(0, 46)
        g, p = self.g, self.g.player
        g.enemies.append(A.Wisp(g, p.cx + 480, p.feet - 90))
        self.until(lambda: g.view.hud.tip and g.view.hud.tip[1] > 0.6)
        self.finish()

    def last_heart(self) -> None:
        self.stage(1, 11)
        g, p = self.g, self.g.player
        g.view.hud.tips_done.update(("shoot", "climb", "light", "slab"))
        p.hp = 2
        self.run(30)
        p.inv = 0.0
        g.hurt_player(1, p.cx + 30)
        self.run(8)
        self.finish(8)

    def lit(self) -> None:
        self.stage(3)
        g, p = self.g, self.g.player
        g.view.hud.tips_done.update(("light", "climb"))
        ln = g.lanterns[0]
        p.hp = 3
        p.teleport(ln["x"] - 60, ln["y"])
        self.settle()
        self.run(30)
        for k in range(5):
            from arcadium.games.spectre_hunter import actors as A

            g.motes.append(A.Mote(ln["x"] - 20 + 22 * k, ln["y"] - 50 - 12 * k))
        p.teleport(ln["x"] - 24, ln["y"])
        self.run(8)
        self.finish(6)

    def rising(self) -> None:
        self.stage(2)
        g, p = self.g, self.g.player
        p.teleport(g.arena[0] + 8 * 40, g.arena[2])
        self.settle()
        self.until(lambda: g.boss.engaged)
        p.inv = 9.0
        self.run(40)
        p.inv = 0.0
        self.finish()

    def wounded(self) -> None:
        self._boss(5, "ring", 60)
        g = self.g
        g.view.hud.banner = None
        g.boss.inv = 0.0
        g.boss.hurt(g, 12, 1)
        self.run(5)
        self.finish(3)

    def down(self) -> None:
        self.stage(4, 12)
        g, p = self.g, self.g.player
        g.lanterns[0]["lit"] = True
        self.run(60)
        p.hp, p.inv = 1, 0.0
        g.hurt_player(1, p.cx + 30, "shade")
        self.run(54)
        self.finish(3)

    def _through(self, i: int) -> None:
        self.stage(i)
        g, p = self.g, self.g.player
        g.motes_got, g.kills, g.shots_hit, p.shots, g.stage_time = 46, 17, 24, 29, 96.0
        g.data["stage_best"][i] = 1200
        p.teleport(g.exit_pos[0] - 70, g.exit_pos[1])
        self.settle()
        self.run(30)
        p.teleport(g.exit_pos[0] - 26, g.exit_pos[1])
        self.until(lambda: g.over)

    def tally(self) -> None:
        self._through(0)
        self.run(150)
        self.finish()

    def results(self) -> None:
        self._through(0)
        self.run(240)
        self.g._results_delay = 0.0
        while self.app.top is self.g:                       # drawn for real: the results stand on the last frame
            self.app.step(1)
        self.app.step(12)
        self.app.top.count_t, self.app.top.shown_score = 1.6, self.app.top.score
        self.finish(20)

    def radiant_run(self) -> None:
        from arcadium.games.spectre_hunter import actors as A

        self.app.storage.submit("spectre_hunter", 60, "Endless", True)
        self.endless()
        g, p = self.g, self.g.player
        g.view.hud.best_at_start = 60
        g.view.hud.tips_done.update(("shoot", "light", "climb", "shade", "slab", "oil"))
        g.view.hud.tip = None
        g.oil = 99.0
        for k in range(6):
            g.motes.append(A.Mote(p.cx + 8 * k, p.cy - 6 * k))
        self.run(9)
        self.finish(5)

    def swallowed(self) -> None:
        self.endless()
        g, p = self.g, self.g.player
        p.hp, p.inv = 1, 0.0
        g.hurt_player(1, p.cx + 30, "bat")
        self.run(60)
        self.finish(3)

    # ------------------------------------------------------------------ pictures of the places, and the cover
    def _picture(self, i: int, x: float, look, folk=(), near: float = 0.72, settle: int = 90) -> None:
        """Stage ``i`` with the hunter at column ``x``, seen from nearer (``look`` is the middle of the picture from
        there, in metres), with spectres (kind, across, up) about."""
        from arcadium.games.spectre_hunter import actors as A

        self.stage(i, x)
        g, p, v = self.g, self.g.player, self.g.view
        self.run(settle)
        for kind, dx, dy in folk:
            e = getattr(A, kind)(g, p.cx + dx * 40, p.feet - dy * 40)
            e.face, e.active = -1, True
            g.enemies.append(e)
        g.enemies = [e for e in g.enemies if e.kind != "boss"]
        px, py = v.world(p.cx, p.feet)
        v.show_hud, v.shot = False, (px + look[0], py + look[1], near)
        p.inv = 0.0
        self.finish(3)

    def place(self, theme: str) -> None:
        self._picture(*PLACES[theme])

    def cover(self) -> None:
        self._picture(3, 9, (2.5, 3.2), [("Wisp", 5.8, 2.8), ("Shade", 9.3, 2.0), ("Bat", 4.4, 5.6)], near=0.5)
        g, p = self.g, self.g.player
        p.aim, p.aim_t, p.kick = -0.42, 0.5, 1.0
        for e in g.enemies:
            if e.kind == "shade":
                e.state, e.st, e.dir, e.face = "wind", 0.2, -1, -1
        g.add_bolt(p.cx + 60, p.feet - 62, -0.42)
        self.finish(3)


def _sheet(pygame, shots, path, cols: int = 2) -> None:
    w, h = 960, 540
    rows = (len(shots) + cols - 1) // cols
    sheet = pygame.Surface((w * cols, h * rows))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w, h)), ((i % cols) * w, (i // cols) * h))
    pygame.image.save(sheet, str(path))


if __name__ == "__main__":
    raise SystemExit(main())
