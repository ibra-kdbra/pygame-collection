"""Ember Depths remake: the target picture and the other scenes for the Direction phase (docs/remakes/ember-depths.md).

    python tools/demos/ember_depths_target.py

The game itself, by its own rules, seen in the new way: from above and a little from the south, cut open, by the light of the
lantern you carry. Everything is the engine and everything is made in code: no downloaded assets.

Keys: W A S D or the arrows walk (Q E Z C on the slant), Space waits, G picks up, 1 to 8 use what is in the pack, and a click
walks there or strikes. N goes down a floor, O pours oil in, P lets some out, H hides the HUD, R starts the scene again.
``--look`` picks a scene: hero (default, the target picture), hollow, warden, sunken, ember, eater, dark (the oil nearly out) or
dawn (the way out). ``--look cast`` lines up everyone in the Depths, and ``--look loot`` everything to be found there.
"""

from __future__ import annotations

import math
import random
from types import SimpleNamespace

import numpy as np
import pygame
from common import Demo, run

from arcadium.engine import Frame, fx3d, mesh
from arcadium.engine import math3d as m3
from arcadium.engine.material import Material
from arcadium.engine.renderer3d import Camera, PointLight, Renderer3D
from arcadium.games.base import by_id
from arcadium.games.depths import art3d, cast3d, data, dungeon, halls3d, props3d
from arcadium.games.depths import game as rules
from arcadium.games.depths.stone3d import TILE
from arcadium.games.depths.world import FloorItem

T = rules.T
# each scene: the floor, the run's seed, how much of the floor has been walked, where you stand (from the middle of the room that
# is the largest, the boss's or the stairs'), what you carry, and who and what is about (kind, x, y from where you stand)
SCENES = {
    "hero": dict(depth=2, seed=107, walked=70, room="exit", stand=(-1, 1), oil=104, hp=27, weapon=1, armour=2, gold=86, kills=5, t=1.2, face=(1, 1), foes=[
        ("grunt", 1, 1, {"hp": 4}), ("grunt", 3, 2, {}), ("scuttler", -2, 2, {}), ("bloat", 3, -2, {}), ("grunt", -3, -2, {"awake": False}), ("scuttler", 5, 0, {})],
        loot=[("chest", -4, 0, {}), ("oil", 1, 5, {}), ("potion", 5, 3, {"id": "might"}), ("gold", -1, 3, {"n": 12}), ("scroll", 0, -3, {"id": "map"})],
        inv=[("potion", {"id": "clarity"}), ("scroll", {"id": "fire"}), ("potion", {"id": "heal"})], hit=(0, 5),
        log=[("You open the chest: a Leather Coat (+2). You put it on.", data.COLOURS[2][1]), ("You hit the Gloomling for 5.", (238, 238, 242))]),
    "hollow": dict(depth=4, seed=5, walked=70, room="large", stand=(0, 1), oil=88, hp=21, weapon=2, armour=2, gold=214, kills=13, t=2.0, face=(1, -1), foes=[
        ("brute", 1, -1, {"wind": True}), ("caster", -4, -2, {"cd": 1}), ("wraith", 4, 1, {}), ("mimic", -2, 2, {}), ("brute", -3, -3, {"awake": False})],
        loot=[("oil", 3, -2, {}), ("potion", -1, -3, {"id": "vigor"}), ("armour", 3, 3, {"tier": 3})],
        inv=[("potion", {"id": "heal"}), ("scroll", {"id": "teleport"}), ("potion", {"id": "murk"}), ("weapon", {"tier": 1})],
        log=[("A Pale Wraith comes through the wall.", (255, 214, 120)), ("The Moss Brute rears back!", (255, 214, 120))]),
    "warden": dict(depth=5, seed=9, walked=40, room="boss", stand=(-3, 1), oil=92, hp=30, weapon=3, armour=3, gold=322, kills=19, t=1.4, face=(1, 0), foes=[
        ("boss1", 4, 0, {"wind": True, "wdir": (-1, 0), "hp": 37}), ("grunt", 2, 3, {}), ("grunt", 1, -3, {})],
        loot=[("oil", -1, 3, {}), ("potion", -2, -2, {"id": "heal"})], inv=[("potion", {"id": "heal"}), ("potion", {"id": "heal"}), ("scroll", {"id": "fire"})],
        log=[("The Warden calls for help!", (255, 140, 140)), ("The Warden lowers its horns!", (255, 214, 120))]),
    "sunken": dict(depth=7, seed=12, walked=60, room="large", stand=(-1, 1), oil=90, hp=31, weapon=4, armour=4, gold=486, kills=28, t=2.6, face=(1, 0), foes=[
        ("summoner", 3, -2, {"cd": 1}), ("imp", 1, -1, {}), ("imp", 2, 1, {}), ("caster", -4, -1, {"cd": 3}), ("scuttler", -2, 2, {})],
        loot=[("oil", 4, 1, {}), ("scroll", -3, -3, {"id": "teleport"}), ("gold", 1, 3, {"n": 30}), ("weapon", -4, 1, {"tier": 4})],
        inv=[("potion", {"id": "heal"}), ("potion", {"id": "clarity"}), ("scroll", {"id": "fire"}), ("scroll", {"id": "map"}), ("potion", {"id": "might"})],
        log=[("The Hollow Priest chants. Imps appear!", (255, 140, 140)), ("You hit the Imp for 9.", (238, 238, 242))]),
    "ember": dict(depth=9, seed=3, walked=70, room="large", stand=(0, 1), oil=84, hp=33, weapon=5, armour=5, gold=718, kills=41, t=0.8, face=(-1, 0), foes=[
        ("bloat", -1, 1, {"fuse": 1}), ("brute", 3, -1, {}), ("wraith", 2, 2, {}), ("caster", -3, 3, {"cd": 1}), ("scuttler", 1, 3, {})],
        loot=[("oil", 4, 2, {}), ("potion", 1, -3, {"id": "heal", "label": True}), ("chest", -2, -3, {})],
        inv=[("potion", {"id": "heal"}), ("potion", {"id": "heal"}), ("scroll", {"id": "teleport"}), ("scroll", {"id": "fire"})],
        log=[("You hit the Powder Keg for 12.", (238, 238, 242)), ("The Powder Keg hisses and starts to swell!", (255, 214, 120))]),
    "eater": dict(depth=10, seed=7, walked=40, room="boss", stand=(0, 2), oil=70, hp=29, weapon=5, armour=5, gold=846, kills=47, t=1.9, face=(1, -1), foes=[
        ("boss2", 1, -2, {"cd": 3, "hp": 62}), ("wraith", -4, -1, {}), ("wraith", 3, 2, {})], bolt=(255, 190, 80),
        loot=[("oil", -3, 2, {})], inv=[("potion", {"id": "heal"}), ("scroll", {"id": "fire"}), ("potion", {"id": "vigor"})],
        log=[("The Lantern Eater swallows your light!", (255, 140, 140)), ("A bolt of fire hits you for 5.", (255, 140, 140))]),
    "dark": dict(depth=8, seed=6, walked=70, room="large", stand=(0, 0), oil=7, hp=11, weapon=3, armour=4, gold=560, kills=33, t=3.0, face=(0, 1), foes=[
        ("wraith", 1, -2, {}), ("scuttler", -2, 1, {})], loot=[("oil", 5, 1, {}), ("oil", -7, 0, {})], inv=[("potion", {"id": "poison"})],
        log=[("The Wraith's touch drinks your lantern oil!", (255, 140, 140)), ("Your lantern is almost out.", (255, 214, 120))]),
    "dawn": dict(depth=10, seed=8, walked=260, room="exit", stand=(-2, 1), oil=34, hp=9, weapon=5, armour=5, gold=1012, kills=52, t=1.0, face=(1, -1), foes=[],
        loot=[("gold", 1, 2, {"n": 60})], inv=[("scroll", {"id": "map"})], log=[("The Lantern Eater bursts into a hundred lights.", (255, 226, 150)), ("There is daylight on the steps.", (255, 236, 206))]),
}
ROWS = (("wraith", "summoner", "imp", "boss1", "boss2"), ("player", "grunt", "scuttler", "bloat", "mimic", "caster", "brute"))


class Hands:
    """The keyboard and the mouse as the game asks for them. The pointer is told as a place in the picture, far off any button
    of the old screen, and ``Target`` says which tile that is."""

    def __init__(self):
        self.mouse_pos, self.last_device = (0.0, 0.0), "keyboard"
        self.fresh, self.click = set(), False

    def key_held(self, key) -> bool:
        return bool(pygame.key.get_pressed()[key])

    def key_pressed(self, key) -> bool:
        return key in self.fresh

    def clicked(self, _button=1) -> bool:
        return self.click

    def nav(self, _way) -> bool:
        return False

    def pressed(self, _name) -> bool:
        return False


class Quiet:
    """Stands in for what a run needs of the app and this scene does not: sound, trophies, saves."""

    def __getattr__(self, _name):
        return lambda *a, **k: None


class Settings(dict):
    """The game's settings as they come."""

    shake = 1.0

    def __missing__(self, key):
        return {"particles": 1.0, "reduced_motion": False}.get(key, 1.0)


class Sparks:
    """The game's own particles, in 3D: bright chips from a blow, motes from what heals, a ring of fire from what bursts."""

    def __init__(self, ctx):
        self.rng = np.random.default_rng(5)
        self.pool, self.motes, self.rings = fx3d.Pool(900, gravity=6.0, drag=1.6), fx3d.Pool(300, gravity=-0.5, drag=1.0), []
        self.box, self.hoop = mesh.Mesh(ctx, mesh.box()), mesh.Mesh(ctx, fx3d.hoop(72, 0.30))
        self.ball = mesh.Mesh(ctx, mesh.sphere(1.0, 8, 6))
        self.hot = Material("spark", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False)
        self.wave = Material("wave", base_color=(0, 0, 0), base_color_tex=fx3d.soft_disc(ctx), roughness=1.0, alpha_mode="add", emissive=(255, 255, 255), double_sided=True, casts_shadow=False)

    def emit(self, x, y, n, color, speed=(40, 160), life=(0.25, 0.55), size=(2, 4), kind="dot", angle=None, **_kw) -> None:
        rng, at = self.rng, art3d.at(x / T - 0.5, y / T - 0.5, 0.7)
        light = art3d.lin(color)
        if kind == "ring":
            self.rings.append([at, 0.0, life[1], size[0] / T * TILE, light * 4.0])
            return
        n = int(n * 2)
        a, v = rng.uniform(0, math.tau, n), rng.uniform(*speed, n) / T * TILE * 0.55
        rgb = np.concatenate([light[None] * rng.uniform(1.5, 4.0, (n, 1)), np.ones((n, 1))], axis=1)
        if angle is not None:
            self.motes.spawn(np.array(at) + rng.uniform(-0.4, 0.4, (n, 3)), np.stack([np.cos(a) * 0.2, rng.uniform(0.5, 1.4, n), np.sin(a) * 0.2], axis=1), rng.uniform(*life, n) * 1.6, rng.uniform(0.018, 0.034, n), rgb)
            return
        self.pool.spawn(np.tile(at, (n, 1)), np.stack([np.cos(a) * v, rng.uniform(0.6, 2.6, n), np.sin(a) * v], axis=1), rng.uniform(*life, n), rng.uniform(0.018, 0.034, n), rgb, floor=0.03)

    def update(self, dt) -> None:
        self.pool.update(dt)
        self.motes.update(dt)
        for r in self.rings:
            r[1] += dt
        self.rings = [r for r in self.rings if r[1] < r[2]]

    def clear(self) -> None:
        self.pool.clear()
        self.motes.clear()
        self.rings = []

    def draw(self, r) -> None:
        i = self.pool.alive
        if len(i):
            tint = self.pool.color[i].copy()
            tint[:, :3] *= self.pool.fade(i)[:, None]
            r.draw_instanced(self.box, self.hot, fx3d.streak_matrices(self.pool.pos[i], self.pool.vel[i], 0.05 + np.linalg.norm(self.pool.vel[i], axis=1) * 0.03, self.pool.scale[i], (0, 0, 0)), tint)
        i = self.motes.alive
        if len(i):
            m = np.zeros((len(i), 4, 4), np.float32)
            m[:, 0, 0] = m[:, 1, 1] = m[:, 2, 2] = self.motes.scale[i]
            m[:, 3, 3] = 1.0
            m[:, :3, 3] = self.motes.pos[i]
            tint = self.motes.color[i].copy()
            tint[:, :3] *= self.motes.fade(i)[:, None]
            r.draw_instanced(self.ball, self.hot, m, tint)
        for at, age, life, size, light in self.rings:
            k = age / life
            r.draw(self.hoop, self.wave, m3.translate(at[0], 0.25, at[2]) @ m3.rotate_x(-math.pi / 2) @ m3.scale(0.2 + size * k ** 0.5), tint=(*(light * (1 - k) ** 2), 1.0))


def explore(w, steps: int) -> None:
    """Walk to the nearest edge of what is known, again and again."""
    f = w.floor
    for _ in range(steps):
        far = dungeon.distance_map(f, w.px, w.py)
        edge = [(d, x, y) for (x, y), d in far.items() if d and w.explored[y * dungeon.W + x] and (x, y) != f.exit and (x, y) != f.start
                and any(not w.explored[(y + b) * dungeon.W + x + a] for a in (-1, 0, 1) for b in (-1, 0, 1) if 0 <= x + a < dungeon.W and 0 <= y + b < dungeon.H)]
        path = dungeon.find_path(f, (w.px, w.py), min(edge)[1:], {f.exit}) if edge else None
        if not path:
            return
        w.px, w.py = path[0]
        w.refresh_vision()


class Target(Demo):
    title = "Ember Depths · target scenes"
    help_lines = ("WASD walk · QEZC slant · Space wait · G pick up · click walks or strikes", "N next floor · O P oil · R again · H HUD")

    def setup(self):
        ctx = self.ctx
        look = (getattr(self.args, "look", None) or "hero").lower()
        self.line_up = look if look in ("cast", "loot") else None
        self.frame = Frame(ctx, self.size)
        self.r = r = Renderer3D(ctx, self.size, shadow_size=16, cascades=0)
        r.lamp_shadow_size = 1024
        r.ssao_radius, r.ssao_strength = 0.5, 1.25
        self.env = art3d.dark(ctx)
        self.kit = halls3d.Kit(ctx)
        self.cast = cast3d.Cast(self.kit)
        self.sight = halls3d.Sight(ctx)
        self.sparks = Sparks(ctx)
        self.hands = Hands()
        self.hud, self.halls, self.clock = True, None, 0.0
        frame = mesh.merge([mesh.box(TILE * 0.94, 0.02, 0.045).transformed(m3.rotate_y(k * math.pi / 2) @ m3.translate(0, 0, TILE * 0.45)) for k in range(4)])
        self.mark, self.pane = mesh.Mesh(ctx, frame), mesh.Mesh(ctx, mesh.box(TILE * 0.88, 0.012, TILE * 0.88))
        self.alarm = Material("alarm", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), alpha_mode="add", casts_shadow=False)
        self.pictures: dict = {}
        self._open("hero" if self.line_up else look)

    # ---------------------------------------------------------------- a run
    def _run(self, seed: int):
        """The game's own class, with this scene's picture and hands."""
        app = SimpleNamespace(settings=Settings(), audio=Quiet(), input=self.hands, storage=SimpleNamespace(game_data=lambda _i: {}, best=lambda *_a: 8640, mark_dirty=lambda: None,
                              submit=lambda *_a: False), progress=Quiet(), engine=None, gpu=None, starting_daily=None, current_game=None)
        random.seed(seed)
        g = rules.LanternDepths(app, by_id("depths"), None)
        g.w = rules.World(seed)
        g.particles = self.sparks
        g._s2t = lambda _pos: self._tile_under()
        return g

    def _open(self, key: str) -> None:
        """A scene as it was composed: the real floor, with who and what is about put where the picture wants them."""
        s = self.scene = SCENES[key]
        self.key = key
        self.game = g = self._run(s["seed"])
        w = g.w
        while w.depth < s["depth"]:
            w.descend_to(w.depth + 1)
        w.inv = [{"k": k, **d} for k, d in s["inv"]]
        w.weapon, w.armour = {"k": "weapon", "tier": s["weapon"]}, {"k": "armour", "tier": s["armour"]}
        w.inv += [w.weapon, w.armour]
        w.oil = 110.0
        if s["depth"] == 10 and key == "dawn":
            w.mons = [m for m in w.mons if not m.kind.startswith("boss")]
        explore(w, s["walked"])
        f = w.floor
        if s["room"] == "large":
            x, y, rw, rh = max((r for r in f.rooms if not (r[0] <= f.start[0] < r[0] + r[2] and r[1] <= f.start[1] < r[1] + r[3])), key=lambda r: min(r[2], 11) * min(r[3], 9))
        elif s["room"] == "exit":
            x, y, rw, rh = f.exit[0], f.exit[1], 1, 1
        else:
            x, y, rw, rh = f.boss_room or next(r for r in f.rooms if r[0] <= f.exit[0] < r[0] + r[2] and r[1] <= f.exit[1] < r[1] + r[3])
        goal = self._near((x + rw // 2 + s["stand"][0], y + rh // 2 + s["stand"][1]), set())
        for step in dungeon.find_path(f, (w.px, w.py), goal, frozenset()) or []:       # and there on foot, so that the way is known
            w.px, w.py = step
            w.refresh_vision()
        w.px, w.py = goal
        w.mons, w.mon_at = [m for m in w.mons if max(abs(m.x - goal[0]), abs(m.y - goal[1])) > 9 and not m.kind.startswith("boss")], {}
        w.mon_at = {(m.x, m.y): m for m in w.mons}
        w.items = {p: i for p, i in w.items.items() if max(abs(p[0] - goal[0]), abs(p[1] - goal[1])) > 7}
        used = {goal}
        for kind, dx, dy, more in s["foes"]:
            at = self._near((goal[0] + dx, goal[1] + dy), used)
            used.add(at)
            m = w.spawn_mon(kind, *at, awake=True)
            for name, value in more.items():
                setattr(m, name, value)
        for k, dx, dy, d in s["loot"]:
            at = self._near((goal[0] + dx, goal[1] + dy), used)
            used.add(at)
            w.items[at] = FloorItem(*at, k, dict(d))
        w.oil, w.hp, w.gold, w.kills = float(s["oil"]), s["hp"], s["gold"], s["kills"]
        w.refresh_vision()
        w.events.clear()
        w.log = [[text, col, 1] for text, col in s["log"]]
        g.prx, g.pry, g.rad_show, g.floor_banner = float(w.px), float(w.py), w.light_radius(), None
        g.score = g._score_now()
        g.refresh_mini()
        self.clock, self.yaws = s["t"], {}
        self.facing = math.atan2(*s["face"])
        self.cam_at = [g.prx, g.pry]
        self.wide = art3d.width(g.rad_show)
        if s.get("bolt"):
            m = w.mons[-len(s["foes"])]
            g.bolts.append([m.x, m.y, w.px, w.py, s["bolt"], 0.12, 0.22])
        if s.get("hit"):                                             # a blow just landing
            m = w.mons[s["hit"][0] - len(s["foes"])]
            g.pbump, m.flash = (m.x - w.px, m.y - w.py, 0.08), 0.0
            g._pop(m.x, m.y, s["hit"][1], (255, 255, 255), 24)
            for share, n, color in ((0.6, 16, (255, 214, 140)), (0.9, 10, (150, 255, 190))):
                self.sparks.emit((m.x * share + w.px * (1 - share) + 0.5) * T, (m.y * share + w.py * (1 - share) + 0.5) * T, n, color)
            self.sparks.update(0.12)
        self._floor()

    def _near(self, want, used) -> tuple:
        """The open tile nearest to one."""
        f = self.game.w.floor
        return min(((x, y) for y in range(1, dungeon.H - 1) for x in range(1, dungeon.W - 1) if f.at(x, y) == dungeon.FLOOR and (x, y) not in used),
                   key=lambda p: (math.dist(p, want), p))

    def _floor(self) -> None:
        w = self.game.w
        self.depth, self.realm = w.depth, art3d.realm_for(w.depth)
        self.halls = halls3d.Halls(self.kit, w.floor, self.realm, w.items)
        self.halls.follow(w.explored)
        self.sight.follow(w, self.game.rad_show)

    # ---------------------------------------------------------------- hands
    def _camera(self):
        return art3d.camera(self.cam_at[0], self.cam_at[1], self.size[0] / self.size[1], self.wide)

    def _tile_under(self) -> tuple:
        x, y = art3d.aim(self._camera(), self.size[0] / self.size[1], self.mouse[0] / self.size[0], self.mouse[1] / self.size[1])
        return round(x), round(y)

    def event(self, e):
        h, w = self.hands, self.game.w
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            h.click, h.last_device = True, "mouse"
        elif e.type == pygame.MOUSEMOTION:
            h.last_device = "mouse"
        if e.type != pygame.KEYDOWN:
            return
        if e.key == pygame.K_n and w.depth < data.MAX_DEPTH:
            w.descend_to(w.depth + 1)
        elif e.key == pygame.K_o:
            w.oil = min(data.OIL_MAX, w.oil + 20)
        elif e.key == pygame.K_p:
            w.oil = max(0.0, w.oil - 20)
        elif e.key == pygame.K_r:
            self._open(self.key)
        elif e.key == pygame.K_h:
            self.hud = not self.hud
        elif e.key not in (pygame.K_i, pygame.K_m):
            h.fresh.add(e.key)

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        if self.args.headless or self.line_up:
            return
        g = self.game
        self.hands.mouse_pos = (-9000.0, -9000.0)
        before = (g.w.px, g.w.py)
        g.update(dt)
        self.clock += dt
        self.hands.fresh.clear()
        self.hands.click = False
        w = g.w
        bx, by, bt = g.pbump
        way = (w.px - before[0], w.py - before[1]) if (w.px, w.py) != before else (bx, by) if bt > 0.15 else None
        if way and w.depth == self.depth and max(map(abs, way)) <= 1:
            self.want = math.atan2(way[0], way[1])
        self.facing += (((getattr(self, "want", self.facing) - self.facing) + math.pi) % math.tau - math.pi) * min(1.0, dt * 16)
        if w.depth != self.depth:
            self.cam_at = [g.prx, g.pry]
            self._floor()
        k = 1 - math.exp(-8 * dt)
        self.cam_at = [c + (p - c) * k for c, p in zip(self.cam_at, (g.prx, g.pry), strict=True)]
        self.wide += (art3d.width(g.rad_show) - self.wide) * min(1.0, dt * 3)
        self.halls.follow(w.explored, dt)
        self.sight.follow(w, g.rad_show, dt)
        if not w.alive or w.won:
            self._open(self.key)

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {s.get('instances', 0)} pieces"]

    # ---------------------------------------------------------------- the scene
    def draw(self):
        if self.line_up:
            return self._draw_line_up()
        g, w, t = self.game, self.game.w, self.clock
        cam = self._camera()
        lights = []
        self.sight.glows = []
        self._people(lights)
        self._things(lights)
        far = g.rad_show
        flame = self.cast["player"].flame_at
        low = max(0.0, 1.0 - w.oil / 40.0)
        flick = 1.0 + (0.03 + 0.09 * low) * math.sin(t * 9) + (0.02 + 0.10 * low) * math.sin(t * 15.7 + 1)
        lights = art3d.lantern(flame, far, flick if not self.args.headless else 1.0) + lights
        art3d.set_realm(self.env, self.r, self.frame, self.realm)
        self.sight.paint(self.realm)
        r = self.r
        r.ground = self.sight
        r.begin(cam, self.env, lights=lights, time=t)
        self.halls.draw(r, w.explored, self.cam_at, art3d.in_view(cam, self.size[0] / self.size[1], *self.cam_at))
        self.cast.draw(r)
        self._marks(r)
        self.sparks.draw(r)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud(cam)

    @staticmethod
    def _gait(m_x, m_y, x, y) -> float:
        left = max(abs(m_x - x), abs(m_y - y))
        return 0.0 if left < 0.03 else max(0.01, 1.0 - min(1.0, left))

    def _people(self, lights) -> None:
        g, w, t, cast = self.game, self.game.w, self.clock, self.cast
        px, _y, pz = art3d.at(g.prx, g.pry)
        bx, by, bt = g.pbump
        strike = 1 - bt / 0.18 if bt > 0 else 0.0
        hero = cast["player"]
        parts = hero.pose(t, gait=self._gait(w.px, w.py, g.prx, g.pry), strike=strike, weapon=w.weapon["tier"], armour=w.armour["tier"], oil=w.oil / data.OIL_MAX)
        red = (1.0, 1.0, 1.0, 1.0) if g.hurt_flash < 0.6 else (2.6, 0.7, 0.7, 1.0)
        big, shown = cast3d.SCALE["player"], cast3d.facing(self.facing)
        cast.add(cast3d.turned(parts, px, pz, shown, big, tint=red))
        c, s = math.cos(shown), math.sin(shown)
        fx, fy, fz = hero.flame * big
        hero.flame_at = (px + fx * c + fz * s, fy, pz - fx * s + fz * c)
        for m in w.mons:
            if not m.alive or not w.monster_visible(m):
                continue
            x, _y, z = art3d.at(m.rx, m.ry)
            one = cast[m.kind]
            gait = self._gait(m.x, m.y, m.rx, m.ry)
            want = math.atan2(m.x - m.rx, m.y - m.ry) if gait > 0.02 else math.atan2(w.px - m.x, w.py - m.y) if m.awake or m.disguised is False and m.kind == "mimic" else (m.uid * 2.4) % 1.6 - 0.8
            if m.kind == "mimic" and m.disguised:
                want = 0.0
            if m.kind == "boss1" and m.wind:
                want = math.atan2(*m.wdir)
            yaw = self.yaws.get(m.uid, want)
            yaw += ((want - yaw + math.pi) % math.tau - math.pi) * 0.25
            self.yaws[m.uid] = yaw
            pose = dict(gait=gait, strike=1 - m.bump / 0.2 if m.bump > 0 else 0.0, sleep=float(m.disguised if m.kind == "mimic" else not m.awake))
            if m.kind in ("brute", "boss1", "boss2"):
                pose["wind"] = float(m.rear or (m.kind == "brute" and m.wind))
            if m.kind in ("caster", "summoner") and m.awake:            # the light in its hands grows until it is let go
                pose["wind"] = max(0.0, 1 - m.cd / 4) ** 2
            if m.kind in ("bloat", "boss1"):
                pose["fuse"] = float(m.fuse if m.kind == "bloat" else m.wind)
            tint = (2.4, 2.4, 2.4, 1.0) if m.flash > 0 else None
            yaw = cast3d.facing(yaw)
            cast.add(cast3d.turned(one.pose(t + m.uid * 1.7, **pose), x, z, yaw, cast3d.SCALE.get(m.kind, 1.18), tint=tint))
            if not m.awake:
                continue
            if m.kind == "caster":
                lights.append(PointLight((x + math.sin(yaw) * 0.5, 0.9, z + math.cos(yaw) * 0.5), (140, 156, 255), 2.0 + 7.0 * pose["wind"], 3.4, soft=0.8, haze=0.03))
            elif m.kind == "summoner":
                lights.append(PointLight((x, 1.7, z), (255, 110, 220), 2.0 + 6.0 * pose["wind"], 3.4, soft=0.8, haze=0.03))
            elif m.kind == "bloat" and m.fuse:
                lights.append(PointLight((x, 1.2, z), (255, 120, 50), 13.0 + 4 * math.sin(t * 21), 3.6, soft=0.7, haze=0.05))
            elif m.kind == "boss1":
                lights.append(PointLight((x + math.sin(yaw) * 0.6, 1.5, z + math.cos(yaw) * 0.6), (255, 110, 50), 5.0 + 6.0 * (m.wind or m.rear), 3.6, soft=0.8, haze=0.03))
            elif m.kind == "boss2":
                lights.append(PointLight((x + math.sin(yaw) * 1.25, 0.9, z + math.cos(yaw) * 1.25), (255, 124, 40), 26.0, 5.0, soft=1.0, haze=0.06))

    def _things(self, lights) -> None:
        """What lies about, the ways in and out, and shots under way."""
        w, t = self.game.w, self.clock
        for (x, y), item in w.items.items():
            if not w.explored[y * dungeon.W + x]:
                continue
            name, make, tints = props3d.loot(item.k, item.d, w.look.get(item.d.get("id")))
            seen = (x, y) in w.visible
            k = 1.0 if seen else 0.22
            px, _y, pz = art3d.at(x, y)
            turn = 0.0 if item.k == "chest" else math.sin(t * 0.8 + x) * 0.25
            lift = 0.0 if item.k in ("chest", "gold") or not seen else 0.05 + 0.03 * math.sin(t * 2.2 + x * 1.3 + y)
            m = m3.translate(px, lift, pz) @ m3.rotate_y(turn) @ m3.scale(1.1 if item.k == "chest" else 1.25)
            self.cast.add([(s, p, m, tuple(np.array(tints.get(s, (1, 1, 1, 1))) * (k, k, k, 1))) for s, p in self.kit.thing(name, make)])
            glow = {"oil": ((255, 150, 50), 0.9), "potion": (data.COLOURS[w.look[item.d["id"]][0]][1] if item.k == "potion" else None, 0.6), "gold": ((255, 200, 90), 0.4), "chest": ((255, 200, 120), 0.35)}.get(item.k, ((255, 230, 190), 0.35))
            self.sight.glows.append((x, y, art3d.lin(glow[0], glow[1] * k), 1.15))
        for m in w.mons:                                             # and what only looks like a chest shines like one
            if m.alive and m.kind == "mimic" and m.disguised and w.monster_visible(m):
                self.sight.glows.append((m.x, m.y, art3d.lin((255, 200, 120), 0.35), 1.15))
        for kind, x, y in self.halls.stairs:
            if w.explored[y * dungeon.W + x] and kind != "landing":
                lights.append(art3d.way_light(x, y, kind))
                if kind == "down":
                    self.sight.glows.append((x, y, art3d.lin((255, 120, 40), 0.7), 1.7))
        for x0, y0, x1, y1, col, life, full in self.game.bolts:
            u = min(1.0, (1 - life / full) * 1.6)
            x, _y, z = art3d.at(x0 + (x1 - x0) * u, y0 + (y1 - y0) * u)
            lights.append(PointLight((x, 1.0, z), col, 30.0, 4.0, soft=0.5, haze=0.10))
            d = np.array([x1 - x0, 0.0, y1 - y0])
            d /= max(1e-6, np.linalg.norm(d))
            n = 26
            back = np.arange(n) / n
            m = np.zeros((n, 4, 4), np.float32)
            m[:, 0, 0] = m[:, 1, 1] = m[:, 2, 2] = 0.17 * (1 - back) ** 0.8 + 0.01
            m[:, 3, 3] = 1.0
            m[:, :3, 3] = np.array([x, 1.0, z]) - d[None] * back[:, None] * 1.7
            tint = np.concatenate([np.tile(art3d.lin(col), (n, 1)) * (0.4 + 4.0 * (1 - back[:, None]) ** 2), np.ones((n, 1))], axis=1)
            self.bolt = (m, tint.astype(np.float32))

    def _marks(self, r) -> None:
        """Where a blow or a charge will land, lit up on the floor; the tile under the pointer; and a bolt's tail."""
        g, w = self.game, self.game.w
        beat = 0.75 + 0.25 * math.sin(self.clock * 10)
        tiles = []
        for m in w.mons:
            if not m.alive or not w.monster_visible(m):
                continue
            if m.kind == "boss1" and m.wind:
                x, y = m.x, m.y
                for _ in range(5):
                    x, y = x + m.wdir[0], y + m.wdir[1]
                    if not w.floor.walkable(x, y):
                        break
                    tiles.append((x, y))
            elif m.kind == "bloat" and m.fuse:
                tiles += [(m.x + a, m.y + b) for a in (-1, 0, 1) for b in (-1, 0, 1) if w.floor.walkable(m.x + a, m.y + b)]
            elif (m.rear or (m.kind == "brute" and m.wind)) and max(abs(m.x - w.px), abs(m.y - w.py)) <= 1:
                tiles.append((w.px, w.py))
        for x, y in sorted(set(tiles)):
            m = m3.translate(*art3d.at(x, y, 0.035))
            r.draw(self.mark, self.alarm, m, tint=(*(art3d.lin((255, 58, 34), 2.6 * beat)), 1.0))
            r.draw(self.pane, self.alarm, m, tint=(*(art3d.lin((255, 40, 24), 0.26 * beat)), 1.0))
        if g.hover_tile and self.hands.last_device == "mouse" and w.explored[g.hover_tile[1] * dungeon.W + g.hover_tile[0]] and w.floor.walkable(*g.hover_tile):
            r.draw(self.mark, self.alarm, m3.translate(*art3d.at(*g.hover_tile, 0.03)), tint=(0.30, 0.28, 0.24, 1.0))
        for x, y in g.path:
            r.draw(self.pane, self.alarm, m3.translate(*art3d.at(x, y, 0.03)) @ m3.scale(0.13, 1, 0.13), tint=(*(art3d.lin((255, 206, 120), 1.2)), 1.0))
        if g.bolts:
            r.draw_instanced(self.sparks.ball, self.sparks.hot, *self.bolt)
        for kind, x, y in self.halls.stairs:
            if kind == "out" and w.explored[y * dungeon.W + x]:
                r.draw(self.kit.piece("shaft"), self.kit.surface("beam"), m3.translate(*art3d.at(x, y)), tint=(*(art3d.lin(art3d.DAWN, 0.055)), 1.0))

    # ---------------------------------------------------------------- the interface, sketched
    def _canvas(self):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "_c"):
            self._c = Canvas(self.ctx)
            self.icons = kit.Icons(self.ctx)
            self.plan = self.ctx.texture((dungeon.W, dungeon.H), 4)
            self.plan.filter = (self.ctx.NEAREST, self.ctx.NEAREST)
        return self._c, kit

    def _picture(self, it: dict):
        """A small picture of a thing, taken of the thing itself."""
        w = self.game.w
        name, make, tints = props3d.loot(it["k"], it, w.look.get(it.get("id")))
        key = name + str(sorted(tints.items()))
        if key not in self.pictures:
            ctx, px = self.ctx, 160
            tex = ctx.texture((px, px), 4)
            target = ctx.framebuffer([tex])
            r, frame = Renderer3D(ctx, (px, px), shadow_size=16, cascades=0, ssao=False), Frame(ctx, (px, px))
            parts = self.kit.thing(name, make)
            lo, hi = np.min([p.bounds[0] for _s, p in parts], axis=0), np.max([p.bounds[1] for _s, p in parts], axis=0)
            mid, reach = (lo + hi) / 2, float(np.linalg.norm((hi - lo) * (1, 0.9, 1))) / 2
            cam = Camera(position=(mid[0], mid[1] + reach * 3.6, mid[2] + reach * 4.6), target=tuple(mid), fov=21.0, near=0.05, far=50.0)
            self.env.intensity = 0.8
            frame.post.update(**{**art3d.POST, "vignette": 0.0, "exposure": 1.5})
            r.begin(cam, self.env, lights=[PointLight((mid[0] - 1.2, mid[1] + 2.4, mid[2] + 1.6), art3d.FLAME, 60.0, 20.0, soft=1.0, haze=0.0)])
            for s, p in parts:
                r.draw(p, self.kit.surface(s), m3.identity(), tint=tints.get(s, (1, 1, 1, 1)))
            frame.begin()
            r.render(frame)
            frame.end(target)
            self.pictures[key] = tex
        return self.pictures[key]

    def _bar(self, c, x, y, w, k, color, icon) -> None:
        self.icons.draw(c, icon, x + 13, y, 30, color)
        c.rect(x + 42, y - 7, w, 14, (255, 255, 255, 34), radius=7)
        if k > 0:
            c.rect(x + 42, y - 7, max(14, w * min(1.0, k)), 14, color, radius=7, intensity=1.15)

    def _hud(self, cam):
        c, kit = self._canvas()
        g, w = self.game, self.game.w
        wide, high = self.size
        pics = [self._picture(it) for it in w.inv]
        u = high / 1080
        W = wide / u
        aspect = wide / high
        red, amber = (255, 92, 92), (255, 186, 84)
        c.begin(self.window.screen, self.size, scale=u)
        half = min(W / 2, 960) - 44
        left, right = W / 2 - half, W / 2 + half
        # left: what keeps you going, body and light
        self._bar(c, left, 62, 250, w.hp / w.max_hp, red, "heart")
        c.text(f"{w.hp}", left + 306, 72, 30, kit.TEXT, weight="bold")
        c.text(f"/ {w.max_hp}", left + 312 + c.measure(f"{w.hp}", 30, "bold"), 72, 20, kit.DIM, weight="semibold")
        low = w.oil <= data.WARN_OIL
        self._bar(c, left, 108, 250, w.oil / data.OIL_MAX, red if low else amber, "flame")
        c.text(f"{int(w.oil)}", left + 306, 118, 30, red if low else kit.TEXT, weight="bold")
        lo, hi = w.atk_range
        c.text(f"Attack {lo}\u2013{hi}     Defence {w.defence}", left + 42, 158, 20, kit.DIM, weight="semibold")
        if low:
            c.text(f"The lantern dies in {w.light_turns} turns" if w.oil > 0 else "The lantern is out", left + 42, 194, 22, (255, 190, 150), weight="semibold")
        # right: where you are, and what you have made of it
        c.text(self.realm.name.upper(), right, 48, 16, kit.DIM, weight="semibold", tracking=0.14, align="right")
        c.text(f"Floor {w.depth}", right, 94, 42, kit.TEXT, weight="bold", align="right")
        c.text(f"{g.score:,}", right, 130, 24, amber, weight="bold", align="right")
        self._plan(c, right - 280, 156, 5)
        # the pack
        size, gap, n = 74, 10, data.INV_SLOTS
        x0, y0 = W / 2 - (n * size + (n - 1) * gap) / 2, 1080 - 44 - size
        for i in range(n):
            x = x0 + i * (size + gap)
            c.rect(x, y0, size, size, (6, 7, 11, 150), radius=16, border=1.5, border_color=(255, 255, 255, 26))
            if i < len(w.inv):
                c.image(pics[i], x + 9, y0 + 11, size - 16, size - 16, radius=8)
                if w.inv[i] is w.weapon or w.inv[i] is w.armour:
                    c.circle(x + size - 13, y0 + 13, 4.5, amber)
            c.text(str(i + 1), x + 9, y0 + 20, 15, (255, 255, 255, 170), weight="semibold")
        # what has just happened
        for i, (text, col, times) in enumerate(reversed(w.log[-3:])):
            c.text(text + (f"  \u00d7{times}" if times > 1 else ""), left, 1080 - 56 - i * 32, 22, (*kit.mix(col, (255, 255, 255), 0.35)[:3], (255, 190, 110)[i]), weight="semibold" if i == 0 else "regular")
        # over their heads: how much of them is left, and who sleeps
        for m in w.mons:
            if not m.alive or not w.monster_visible(m) or m.disguised:
                continue
            tall = {"boss1": 2.2, "boss2": 2.0, "brute": 1.55, "summoner": 1.7, "caster": 1.6, "wraith": 1.6}.get(m.kind, 1.15)
            sx, sy = art3d.on_screen(cam, aspect, m.rx, m.ry, tall)
            sx, sy = sx * W, sy * 1080
            if m.kind.startswith("boss"):
                continue
            if not m.awake:
                c.text("z", sx + 8, sy + 2, 26, (200, 212, 255, 210), weight="bold")
                c.text("z", sx + 24, sy - 14, 18, (200, 212, 255, 150), weight="bold")
            elif m.hp < m.max_hp:
                c.rect(sx - 27, sy - 4, 54, 7, (0, 0, 0, 150), radius=3.5)
                c.rect(sx - 26, sy - 3, 52 * m.hp / m.max_hp, 5, red, radius=2.5)
        boss = next((m for m in w.mons if m.alive and m.kind.startswith("boss") and m.awake and w.monster_visible(m)), None)
        if boss:
            c.text(data.MONSTERS[boss.kind]["name"], W / 2, 62, 28, kit.TEXT, weight="bold", align="center")
            c.rect(W / 2 - 230, 78, 460, 9, (255, 255, 255, 40), radius=4.5)
            c.rect(W / 2 - 230, 78, 460 * boss.hp / boss.max_hp, 9, red, radius=4.5, intensity=1.2)
        for p in g.pops:
            sx, sy = art3d.on_screen(cam, aspect, p[0] / T - 0.5, (p[1] - p[7] * (1 - p[5] / p[6])) / T - 0.6, 1.0)
            c.text(p[2], sx * W, sy * 1080, p[4] * 1.5, (*p[3][:3], int(255 * min(1.0, p[5] / p[6] * 2.2))), weight="bold", align="center")
        c.end()

    def _plan(self, c, x, y, s) -> None:
        """The way so far: floors, the stairs, oil you have seen, and what is near."""
        w = self.game.w
        tiles = np.frombuffer(bytes(w.floor.tiles), np.uint8).reshape(dungeon.H, dungeon.W)
        known = np.frombuffer(bytes(w.explored), np.uint8).reshape(dungeon.H, dungeon.W) > 0
        img = np.zeros((dungeon.H, dungeon.W, 4), np.uint8)
        img[known & (tiles != dungeon.WALL)] = (186, 194, 214, 96)
        for vx, vy in w.visible:
            if tiles[vy, vx] != dungeon.WALL:
                img[vy, vx] = (255, 222, 170, 190)
        self.plan.write(img.tobytes())
        c.image(self.plan, x, y, dungeon.W * s, dungeon.H * s)
        spot = lambda tx, ty, r, col: c.circle(x + (tx + 0.5) * s, y + (ty + 0.5) * s, r, col)  # noqa: E731
        for (tx, ty), it in w.items.items():
            if it.k == "oil" and known[ty, tx]:
                spot(tx, ty, 3.4, (255, 178, 70))
        for kind, tx, ty in self.halls.stairs:
            if known[ty, tx] and kind != "landing":
                c.rect(x + tx * s - 2, y + ty * s - 2, s + 4, s + 4, (255, 255, 255), radius=2)
        for m in w.mons:
            if m.alive and w.monster_visible(m) and not m.disguised:
                spot(m.x, m.y, 3.4, (255, 84, 84))
        spot(w.px, w.py, 4.6, (110, 176, 255))

    # ---------------------------------------------------------------- side by side
    def _draw_line_up(self):
        w, h = self.size
        aspect, t = w / h, 1.32
        cast, names = self.cast, []
        realm = art3d.realm_for(1)
        art3d.set_realm(self.env, self.r, self.frame, realm)
        self.r.ground = None
        if self.line_up == "cast":
            cam, mid = art3d.camera(5.3, 2.45, aspect, 11.9, lift=0.0), (5.3, 3.4, 4.7)
            for row, y, gap in ((ROWS[0], 0.9, 2.35), (ROWS[1], 3.55, 1.72)):
                for i, kind in enumerate(row):
                    x = 5.3 + (i - (len(row) - 1) / 2) * gap + (0.35 if kind == "boss2" else 0.0)
                    px, _y, pz = art3d.at(x, y)
                    pose = dict(sleep=0.0) if kind != "player" else dict(weapon=1, armour=3)
                    cast.add(cast3d.turned(cast[kind].pose(t + i, **pose), px, pz, (5.3 - x) * 0.07))
                    names.append((x, y + (1.02 if kind == "boss2" else 0.72), "You" if kind == "player" else data.MONSTERS[kind]["name"]))
        else:
            cam, mid = art3d.camera(4.5, 2.65, aspect, 9.2, lift=0.0), (4.5, 3.4, 4.6)
            shelf = [[("potion", {"id": p}) for p in data.POTION_ORDER] + [("oil", {}), ("gold", {}), ("chest", {})], [("weapon", {"tier": k}) for k in range(6)] + [("scroll", {"id": s}) for s in data.SCROLLS], [("armour", {"tier": k}) for k in range(6)]]
            look = {p: (i, data.SHAPES[i]) for i, p in enumerate(data.POTION_ORDER)}
            for j, row in enumerate(shelf):
                for i, (k, d) in enumerate(row):
                    x, y = 4.5 + (i - (len(row) - 1) / 2) * (1.04 if j < 2 else 1.4), 0.75 + j * 1.75
                    name, make, tints = props3d.loot(k, d, look.get(d.get("id")))
                    m = m3.translate(*art3d.at(x, y))
                    cast.add([(s, p, m, tints.get(s)) for s, p in self.kit.thing(name, make)])
                    label = {"potion": lambda d=d: f"{data.COLOURS[look[d['id']][0]][0]} {look[d['id']][1]}", "scroll": lambda d=d: data.SCROLLS[d["id"]]["name"], "weapon": lambda d=d: data.WEAPONS[d["tier"]][0], "armour": lambda d=d: data.ARMOURS[d["tier"]][0]}.get(k, lambda k=k: {"oil": "Lamp oil", "gold": "Gold", "chest": "Chest"}[k])()
                    names.append((x, y + 0.60, label))
        r = self.r
        r.begin(cam, self.env, lights=art3d.lantern(art3d.at(mid[0], mid[2], mid[1]), 8.2, 2.2), time=t)
        rng = np.random.default_rng(2)
        for pick in range(8):
            spots = [halls3d._spot(x, y) for x in range(-6, 18) for y in range(-6, 12) if (x * 7 + y * 13 + (x * y) % 5) % 8 == pick]
            r.draw_instanced(self.kit.piece("flags", pick), self.kit.surface("stone", realm), np.array([m @ m3.rotate_y(math.pi / 2 * int(rng.integers(4))) for m in spots], np.float32))
        cast.draw(r)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        c, kit = self._canvas()
        u = h / 1080
        c.begin(self.window.screen, self.size, scale=u)
        size = 21 if self.line_up == "cast" else 17
        for x, y, name in names:
            sx, sy = art3d.on_screen(cam, aspect, x, y)
            sx, sy = sx * w / u, sy * 1080
            tw = c.measure(name, size, "semibold") + size * 1.2
            c.rect(sx - tw / 2, sy, tw, size * 1.75, (10, 10, 15, 210), radius=size * 0.87)
            c.text(name, sx, sy + size * 0.88, size, kit.TEXT, weight="semibold", align="center", anchor="middle")
        c.end()


if __name__ == "__main__":
    run(Target)
