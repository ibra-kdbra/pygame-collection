"""Play Ember Depths' moments in the engine window and save a screenshot of each, plus a sheet.

    python tools/ember_depths_shots.py                      # 1920x1080, into ./ember-depths-shots
    python tools/ember_depths_shots.py --size 2560x1440 --out shots
    python tools/ember_depths_shots.py --headless           # offscreen (for checking the tool)
    python tools/ember_depths_shots.py --only pack,map      # just these; the sheet uses what is already in OUT
    python tools/ember_depths_shots.py --feel               # the Feel phase's moments instead (feel.png)
    python tools/ember_depths_shots.py --interface          # what the interface has to say, moment by moment (interface.png)
    python tools/ember_depths_shots.py --cover              # the launcher's picture (cover.png)

The game is the real one, on real floors: the first steps, the four realms with whoever lives there, both bosses, the light
nearly out, a potion of Clarity, a scroll of Fire, a Powder Keg going up, coming down to a new realm, the pack, the map, a touch
screen, losing, and the way out. ``--feel`` stages the moments the weight of things is about, seen from nearer: a step, a wall, a
blow and what it does to whoever takes it, a shot on its way and landing, the Warden's charge, and who else lives down there. ``--interface`` shows
the panels before the first step, finds on their way to the pack, who is new, hints, the pack, the big plan, and how runs went that
a simple made-up player really played. In a window it draws two seconds of each and prints the frame rate. Uses a fresh save folder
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
FEEL = ("step", "wall", "blade", "driven", "glass", "slam", "shot", "landed", "charge", "rat", "bats", "fish", "flare", "moth", "spills")
INTERFACE = ("first", "later", "meet", "hint", "finds", "near", "unknown", "better", "plan", "best", "over", "won")
STEP = 1 / 60


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--size", default="1920x1080", help="window size, WxH")
    p.add_argument("--out", default="ember-depths-shots", help="folder for the screenshots")
    p.add_argument("--headless", action="store_true", help="no window (offscreen engine)")
    p.add_argument("--feel", action="store_true", help="stage the Feel phase's moments (feel.png)")
    p.add_argument("--interface", action="store_true", help="stage what the interface says (interface.png)")
    p.add_argument("--cover", action="store_true", help="the launcher's picture (cover.png)")
    p.add_argument("--device", help="keyboard, mouse, touch or gamepad: what the --interface moments are played with")
    p.add_argument("--only", help="which moments, separated by commas (all of them)")
    args = p.parse_args(argv)
    size = tuple(int(v) for v in args.size.lower().split("x"))
    names, sheet = (FEEL, "feel.png") if args.feel else (INTERFACE, "interface.png") if args.interface else (("cover",), "cover-sheet.png") if args.cover else (NAMES, "depths.png")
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
    app.storage.game("depths")["seen_help"] = True
    stage = Stager(app, by_id("depths"), args.headless)
    stage.device = args.device
    for name in only:
        t0 = time.perf_counter()
        stage.at = None
        getattr(stage, name)()
        img = app.engine.read()
        path = out / f"{name}.png"
        pygame.image.save(_closer(pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB"), stage.at), str(path))
        print(f"{name}: {stage.rate()}saved {path} ({time.perf_counter() - t0:.0f} s)", flush=True)
    done = [out / f"{n}.png" for n in names]
    if all(f.exists() for f in done):
        _sheet(pygame, [pygame.image.load(str(f)) for f in done], out / sheet)
        print(f"sheet: {out / sheet}")
    return 0


class Stager:
    """Brings a run up to the moment worth a picture."""

    def __init__(self, app, info, headless: bool):
        self.app, self.info, self.headless = app, info, headless
        self.g = None
        self.device = None                                      # what every moment is played with, whatever it asks for itself
        self.fps = None
        self.at = None                                          # what the feel sheet looks closer at (0 to 1 across and down), and at how much of the picture

    def rate(self) -> str:
        return "" if self.fps is None else f"{self.fps:.0f} fps, "

    # ------------------------------------------------------------------ helpers
    def begin(self, scene, device: str = "keyboard", **changes) -> None:
        """A run that has got to one of the target pictures' scenes (or to any seed's first floor), just come up out of the dark."""
        import ember_depths_target as target

        from arcadium.games.depths import data, hud3d
        from arcadium.games.depths.world import World

        self.fps = None
        saved = self.app.storage.game("depths")                 # (whatever an earlier picture has left behind is gone)
        for key in [k for k in saved if k.startswith("best")]:
            del saved[key]
        for key in ("shown", "met", "tips", "deepest"):         # (nor has anybody been told anything, in this run of the tool or the last)
            self.app.storage.game_data("depths").pop(key, None)
        self.app.storage.submit("depths", 8640, "Normal")
        self.app.launch(self.info, "Normal")
        g = self.g = self.app.current_game
        g.input.release_all()
        g.input.last_device = self.device or device
        s = None if isinstance(scene, int) else {**target.SCENES[scene], **changes}
        g.w = World(scene if s is None else s["seed"])
        g.view.release()
        g.view.seed, g.view.depth, g.view.halls = g.w.seed, 0, None
        bolts = []
        if s is not None:
            target.compose(g, s, cleared=scene == "dawn")
            g.w.turn = 90 * g.w.depth
            g.w.inv = [it for it in g.w.inv if it is not g.w.weapon and it is not g.w.armour]      # (what is worn has slots of its own)
            g.data["met"] = {k: 2 for k in data.MONSTERS}       # (nobody is new, and nothing is hinted at, unless that is what it is about)
            g.view.hud.new, g.view.hud.told_of = set(), set(hud3d.TIPS)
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
        g.view.hud.score = float(g.told[1])
        g.view.hud.mine = {id(it): 9.0 for it in g.view.hud._kept()}

    def run(self, seconds: float) -> None:
        """Let time pass (without rendering the 3D scene, when there is no window)."""
        r = self.g.view.r
        if self.headless:
            r.render = lambda *_a: None
        for _ in range(max(1, round(seconds / STEP))):
            self.app.step(1, STEP)
        r.__dict__.pop("render", None)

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

    # ------------------------------------------------------------------ the feel of it
    def closer(self, x: float, y: float, much: float = 0.3) -> None:
        """Show the part of the picture round a tile."""
        view = self.g.view
        (sx, sy), (w, h) = view.screen(x, y, 0.7), view.ui_size
        self.at = (sx / w, sy / h, much)

    def alone(self, scene: str, foes=(), **changes) -> None:
        """A scene with just these about, and nobody else coming by."""
        self.begin(scene, foes=list(foes), loot=[], hit=None, bolt=None, **changes)
        self.g.view.life.next = 99.0
        self.run(0.5)

    def _room(self, dx: int, dy: int) -> None:
        """Stand where there is a clear way for some steps."""
        g = self.g
        w = g.w
        ok = [p for p in sorted(w.visible) if all(w.floor.walkable(p[0] + dx * k, p[1] + dy * k) and (p[0] + dx * k, p[1] + dy * k) not in w.mon_at for k in range(4))]
        w.px, w.py = min(ok, key=lambda p: math.dist(p, (w.px, w.py)))
        g.prx, g.pry = float(w.px), float(w.py)
        w.refresh_vision()
        g.view.at, g.view.stood = [g.prx, g.pry], (w.px, w.py)
        self.run(0.3)

    def step(self) -> None:
        """Through black water, with the lantern behind."""
        self.alone("sunken")
        self._room(1, 0)
        for _ in range(3):
            self.g._act("move", 1, 0)
            self.run(0.11)
        self.closer(self.g.w.px - 0.5, self.g.w.py)
        self.shown()

    def wall(self) -> None:
        """Into the wall: you stop, the lantern doesn't."""
        self.alone("hero")
        w = self.g.w
        spots = [(x, y) for x, y in sorted(w.visible) if w.floor.walkable(x, y) and not w.floor.walkable(x, y - 1) and not w.floor.walkable(x + 1, y - 1) and (x, y) != w.floor.exit]
        w.px, w.py = min(spots, key=lambda p: math.dist(p, (w.px, w.py)))
        self.g.prx, self.g.pry = float(w.px), float(w.py)
        w.refresh_vision()
        self.run(0.5)
        self.g._act("move", 0, -1)
        self.run(0.16)
        self.closer(w.px, w.py)
        self.shown()

    def _strike(self, scene: str, kind: str, after: float, seed: int = 5, **changes) -> None:
        self.alone(scene, [(kind, 1, 0, {})], **changes)
        g = self.g
        foe = min((m for m in g.w.mons if m.kind == kind), key=lambda m: math.dist((m.x, m.y), (g.w.px, g.w.py)))
        g.view.want = g.view.facing = math.atan2(foe.x - g.w.px, foe.y - g.w.py)
        g.w.rng.seed(seed)
        g._act("move", foe.x - g.w.px, foe.y - g.w.py)
        self.run(after)
        self.closer((g.w.px + foe.x) / 2, (g.w.py + foe.y) / 2)
        self.shown()

    def blade(self) -> None:
        """The blade is on its way."""
        self._strike("hollow", "grunt", 0.075, weapon=5, armour=3)

    def driven(self) -> None:
        """And has arrived."""
        self._strike("hollow", "grunt", 0.125, weapon=5, armour=3)

    def glass(self) -> None:
        """The Glass Blade."""
        self._strike("sunken", "scuttler", 0.10, weapon=4)

    def slam(self) -> None:
        """A Moss Brute's fists, as they come down."""
        self.alone("hollow", [("brute", 1, 0, {"wind": True})])
        self.g._act("wait")
        self.run(0.15)
        self.closer(self.g.w.px + 0.5, self.g.w.py)
        self.shown()

    def _shoot(self, seconds: float) -> None:
        self.alone("sunken", [("caster", 5, 0, {"cd": 1})], hp=31)
        g = self.g
        foe = next(m for m in g.w.mons if m.kind == "caster" and m.awake)
        for _ in range(6):
            g._act("wait")
            if any(e[0] == "bolt" for _t, e, _by in g.beats) or g.bolts:
                break
            self.run(0.3)
        while not g.bolts:
            self.run(STEP)
        self.run(seconds)
        self.closer((g.w.px + foe.x) / 2, (g.w.py + foe.y) / 2, 0.5)
        self.shown()

    def shot(self) -> None:
        """It is on its way: nothing has hurt yet."""
        self._shoot(0.08)

    def landed(self) -> None:
        """And now it has."""
        self._shoot(0.24)

    def charge(self) -> None:
        """The Warden comes, and leaves a trail."""
        self.begin("warden")
        g = self.g
        g.w.px, g.w.py = g.w.px, g.w.py + 1
        g.prx, g.pry = float(g.w.px), float(g.w.py)
        self.run(0.4)
        g._act("wait")
        self.run(0.16)
        self.closer(g.w.px + 1, g.w.py - 0.6, 0.5)
        self.shown()

    def _guest(self, scene: str, who: str, seconds: float, much: float = 0.5) -> None:
        self.alone(scene)
        life, w = self.g.view.life, self.g.w
        at = next((p for p in (life.visit(who, w) for _ in range(60)) if p), (w.px, w.py))
        self.run(seconds)
        if who in ("rat", "fish") and getattr(life, who):
            r = getattr(life, who)
            at = ((r["from"][0] + r["way"] * r["gone"]) / 1.5 - 0.5, r["from"][1] / 1.5 - 0.5)
        self.closer(*at, much)
        self.shown()

    def rat(self) -> None:
        self._guest("hero", "rat", 0.55, 0.24)

    def bats(self) -> None:
        self._guest("hollow", "bats", 1.75, 0.45)

    def fish(self) -> None:
        self._guest("sunken", "fish", 0.9, 0.24)

    def moth(self) -> None:
        self._guest("hero", "moth", 3.0, 0.24)

    def flare(self) -> None:
        self.alone("ember")
        g = self.g
        at = g.view.life._pick(g.w, 1.5, 4.0)
        g.view.fx.flare(*at)
        self.run(0.22)
        self.closer(*at, 0.32)
        self.shown()

    def spills(self) -> None:
        """The Lantern Eater gives back what it took."""
        self.begin("eater", bolt=None)
        g = self.g
        boss = next(m for m in g.w.mons if m.kind == "boss2")
        self.run(0.4)
        boss.hp = 1
        g.w._damage_mon(boss, 9, "hit")
        g._events((g.w.px, g.w.py))
        self.run(0.62)
        self.closer(boss.x, boss.y, 0.6)
        self.shown()


    # ------------------------------------------------------------------ what the interface says
    def _pictures(self) -> None:
        """Everybody and everything on this floor has had its picture taken: one in a frame."""
        self.run(20 * STEP)

    def first(self) -> None:
        """Somebody's first run, before the first step."""
        self.begin(21, device="keyboard")
        g = self.g
        g.before = None
        g.view.hud.cards = True
        self._pictures()
        self.run(1.9)
        self.shown()

    def later(self) -> None:
        """And somebody's tenth."""
        self.begin(4, device="mouse")
        g = self.g
        g.view.hud.cards, g.deepest = False, 6
        self.run(1.6)
        self.shown()

    def meet(self) -> None:
        """Somebody you have not seen before."""
        self.begin("hollow")
        g = self.g
        g.view.hud.new = {"brute"}
        self._pictures()
        self.run(1.2)
        self.shown()

    def hint(self) -> None:
        """What would help just now."""
        self.begin("sunken", device="keyboard", hp=9, foes=[("wraith", 2, -1, {}), ("grunt", -2, 1, {})], bolt=None)
        g = self.g
        g.w.known.add("heal")
        g.view.hud.told_of, g.view.hud.tip_wait = set(), 0.3
        self._pictures()
        self.run(1.1)
        self.shown()

    def finds(self) -> None:
        """A flask on its way to the lantern, gold to the score, and a sword to where it is kept."""
        self.begin("hero", hit=None)
        g = self.g
        g.w.inv = g.w.inv[:3]
        self._pictures()
        self.run(0.5)
        g._moment(("pickup", g.w.px, g.w.py, "gold", 44))
        self.run(0.08)
        g._moment(("pickup", g.w.px, g.w.py, "oil", 1))
        g.w.inv.append({"k": "scroll", "id": "fire"})
        self.run(0.24)
        self.shown()

    def near(self) -> None:
        """Whom you see, and what they are about to do."""
        self.begin("hollow", foes=[("brute", 2, 0, {"wind": True}), ("grunt", -2, 1, {"hp": 3}), ("bloat", 1, -3, {"fuse": 1}), ("caster", -4, -2, {}), ("scuttler", 3, 3, {})], hit=None)
        g = self.g
        next(m for m in g.w.mons if m.kind == "caster").awake = False
        self._pictures()
        self.run(0.6)
        self.shown()

    def unknown(self) -> None:
        """A potion nobody has told you about."""
        self.begin("hollow")
        w = self.g.w
        w.known = {"murk"}
        w.weapon, w.armour = {"k": "weapon", "tier": 2}, {"k": "armour", "tier": 2}
        w.inv = [{"k": "potion", "id": "vigor"}, {"k": "potion", "id": "heal"}, {"k": "scroll", "id": "fire"}, {"k": "weapon", "tier": 1}, {"k": "potion", "id": "murk"}]
        self._pictures()
        self.g._toggle_inv()
        self.g.inv_sel = 1
        self.run(0.5)
        self.shown()

    def better(self) -> None:
        """A blade against the one you have."""
        self.begin("sunken")
        w = self.g.w
        w.weapon, w.armour = {"k": "weapon", "tier": 3}, {"k": "armour", "tier": 3}
        w.inv = [{"k": "potion", "id": "heal"}, {"k": "scroll", "id": "map"}, {"k": "weapon", "tier": 4}, {"k": "armour", "tier": 2}, {"k": "potion", "id": "poison"}, {"k": "scroll", "id": "teleport"}]
        self._pictures()
        self.g._toggle_inv()
        self.g.inv_sel = 2
        self.run(0.5)
        self.shown()

    def plan(self) -> None:
        self.begin("sunken", walked=170)
        self._pictures()
        self.g.map_mode = 1
        self.run(0.4)
        self.shown()

    def best(self) -> None:
        """More than ever before, while you are still going."""
        self.begin("ember", bolt=None)
        self._pictures()
        g = self.g
        g.before = g.told[1] - 20
        self.run(0.5)
        self.shown()

    def played(self, seed: int, spare: int = 0) -> None:
        """A run that a simple made-up player has really played, by the rules and without a picture, up to its end. ``spare``:
        the last floor on which they are helped along."""
        from arcadium.games.depths import data, dungeon

        self.begin(seed)
        g = self.g
        w, (view, g.view) = g.w, (g.view, None)                 # (nobody looks on)
        while w.alive and not w.won and w.turn < 4000:
            if w.depth <= spare:
                w.hp, w.oil = max(w.hp, int(w.max_hp * (0.35 + 0.3 * math.sin(w.turn * 0.021) ** 2))), max(w.oil, 26.0)
            foes = [m for m in w.mons if m.alive and max(abs(m.x - w.px), abs(m.y - w.py)) == 1 and w.monster_visible(m) and not m.disguised]
            known = [i for i, it in enumerate(w.inv) if it["k"] == "potion" and it["id"] == "heal" and "heal" in w.known]
            strange = [i for i, it in enumerate(w.inv) if it["k"] == "potion" and it["id"] not in w.known]
            f, keep = w.floor, {w.floor.start, w.floor.exit}
            if known and w.hp < 0.4 * w.max_hp:
                g._use_slot(known[0])
            elif strange and not w.hostile_visible_ids() and w.hp > 0.7 * w.max_hp:
                g._use_slot(strange[0])
            elif foes:
                foe = min(foes, key=lambda m: (m.hp, m.uid))
                g._act("move", foe.x - w.px, foe.y - w.py)
            elif (w.px, w.py) in w.items and len(w.inv) < data.INV_SLOTS:
                g._act("pickup")
            else:
                oil = [p for p, it in w.items.items() if it.k in ("oil", "chest", "potion") and w.explored[p[1] * dungeon.W + p[0]] and p != (w.px, w.py)] if len(w.inv) < data.INV_SLOTS else []
                far = dungeon.distance_map(f, w.px, w.py)
                edge = [(d, x, y) for (x, y), d in far.items() if d and w.explored[y * dungeon.W + x] and (x, y) not in keep
                        and any(not w.explored[(y + b) * dungeon.W + x + a] for a in (-1, 0, 1) for b in (-1, 0, 1) if 0 <= x + a < dungeon.W and 0 <= y + b < dungeon.H)]
                goals = [min(oil, key=lambda p: far.get(p, 999))] if oil else []
                goals += [min(edge)[1:]] if edge and not w.stairs_known() else []
                goals += [f.exit] if w.stairs_known() else []
                path = next((p for p in (dungeon.find_path(f, (w.px, w.py), goal, frozenset(keep - {goal})) for goal in goals) if p), None)
                g._act(*("move", path[0][0] - w.px, path[0][1] - w.py) if path else ("wait",))
            if w.alive and not w.won:
                g._beat(9.0)
        g.view, g.pops, view.halls, view.depth = view, [], None, 0
        if g._results is not None:
            g._results_delay = 99.0
        g.particles.clear()
        g.prx, g.pry, g.rad_show = float(w.px), float(w.py), w.light_radius()
        while not g.view.loaded:
            g.view.arrive(0.01)

    def over(self) -> None:
        """How a run went. This one had no help at all."""
        self.played(9)
        self._pictures()
        self.g.over_t = 5.0                                     # (the panel has drawn itself)
        self.run(0.1)
        self.shown()

    def won(self) -> None:
        """And one that got out."""
        self.played(2, 10)
        self._pictures()
        self.g.over_t = 5.0                                     # (the panel has drawn itself)
        self.run(0.1)
        self.shown()

    def cover(self) -> None:
        """The hero with the lantern held up, and who is coming up behind."""
        from arcadium.engine.renderer3d import Camera
        from arcadium.games.depths import art3d

        self.begin("hollow", face=(-0.3, 1), foes=[("grunt", -1, -1, {}), ("brute", 2, -2, {"wind": True}), ("wraith", 0, -3, {}), ("caster", -3, -3, {})], hit=None, bolt=None, oil=110, loot=[])
        g = self.g
        g.view.show_hud = False
        self.run(0.5)
        px, _up, pz = art3d.at(g.w.px, g.w.py)
        plain, camera = art3d.camera, Camera(position=(px + 1.0, 1.6, pz + 3.7), target=(px + 0.05, 1.1, pz - 1.0), fov=46, near=0.2, far=200.0)
        art3d.camera = lambda *_a, **_k: camera
        self.shown()
        art3d.camera = plain


def _closer(shot, at):
    """A part of a picture: round a place in it, and as much of it as that."""
    if at is None:
        return shot
    (w, h), (u, v, much) = shot.get_size(), at
    cw, ch = int(w * much), int(h * much)
    return shot.subsurface((max(0, min(w - cw, int(u * w - cw / 2))), max(0, min(h - ch, int(v * h - ch / 2))), cw, ch)).copy()


def _sheet(pygame, shots, path, cols: int = 3) -> None:
    w, h = 960, 540
    rows = math.ceil(len(shots) / cols)
    sheet = pygame.Surface((w * cols, h * rows))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.smoothscale(s, (w, h)), ((i % cols) * w, (i // cols) * h))
    pygame.image.save(sheet, str(path))


if __name__ == "__main__":
    raise SystemExit(main())
