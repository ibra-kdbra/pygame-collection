"""Measure Dune Runner: is every run passable, how far do players get, do hits look like hits, can you see what's coming?

    python tools/dune_runner_playtest.py                       # everything, on every core (about a minute)
    python tools/dune_runner_playtest.py --runs 24 --out report.md
    python tools/dune_runner_playtest.py --only passable,bots  # some parts: see PARTS

- **Passable** (exact): along whole generated runs, every state the fox could be in is followed frame by frame,
  with the game's own jump physics and hit boxes: standing, ducking, every height and speed of every jump, held,
  released or slammed. As long as one is left, a way through exists. If none is, the game made an impossible
  situation.
- **Windows** (exact): how long a player has to leave the ground for each obstacle: every take-off moment of one held
  jump, at the speeds of a run.
- **Bots:** three players run the real game logic. Each sees an obstacle its reaction time after it comes on
  screen, aims its jump for the middle of the safe window, and misses that moment by its timing error (a normal
  spread): **expert** 0.18 s and 20 ms (and slams down after a jump when the next obstacle is close), **average**
  0.28 s and 45 ms, **novice** 0.42 s and 80 ms. They know which verb each obstacle needs. After every crash the
  same exact search says whether it could be escaped, and until when.
- **Daily:** bots of different skill, start and frame rate run the same daily challenge; the obstacles must be the
  same.
- **Contact:** the visible fox against every visible obstacle, at every distance and height, against the hit
  boxes: how wide a gap can show at a hit, and how far they can overlap without one.
- **Contrast** (needs OpenGL 4.3): how far each obstacle stands out from what is behind it (CIE76 colour
  difference between the same pixels with and without it; 10 is plain at a glance, under 5 is hard to see) through
  the day.
"""

from __future__ import annotations

import argparse
import os
import random
import statistics
import sys
import time
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import numpy as np  # noqa: E402

DT = 1 / 60
FLIGHT = 2 * 880.0 / 2700.0                     # seconds a held jump stays up
PLAYERS = {
    "expert": dict(react=0.18, sigma=0.020, slam=True),
    "average": dict(react=0.28, sigma=0.045, slam=False),
    "novice": dict(react=0.42, sigma=0.080, slam=False),
}
LIMIT = 330.0                                    # seconds a bot's run may last
KINDS = ("spire_s", "spire_t", "spire_2", "spire_3", "cactus_s", "cactus_a", "drone_mid", "drone_low", "pit")
WHEN = (0.0, 30.0, 60.0, 120.0, 320.0, "turbo")
DAILY = (("expert", 0.0, 60), ("novice", 7.0, 60), ("average", 2.0, 144), ("average", 0.0, 30))
DAYS, DAILY_TIME = 16, 150.0
PARTS = ("passable", "windows", "bots", "daily", "contact", "contrast")


def new_app():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    return App(headless=True, audio=False, storage=Storage(memory=True))


def new_run(app, seed: int, daily=None):
    from arcadium.games.base import by_id

    random.seed(seed)
    app.launch(by_id("dune_runner"), None, daily=daily)
    if daily is None:
        random.seed(seed)
    return app.current_game


# ---------------------------------------------------------------- every state the fox could be in
class Reach:
    """The fox's reachable states, advanced a frame at a time over every choice a player could make.

    States that land in the same small cell (2 px high, 20 px/s) are kept as one of them, a real one, so a state
    that survives is a run that could really be played."""

    def __init__(self, dr, fy=None, vy=0.0, age=0.0, ground=True, pit=0.0):
        self.dr = dr
        self.fy = np.array([float(dr.GROUND_Y if fy is None else fy)])
        self.vy = np.array([float(vy)])
        self.age = np.array([float(age)])
        self.pit = np.array([float(pit)])
        self.ground = np.array([bool(ground)])

    def __len__(self) -> int:
        return len(self.fy)

    def step(self, rects, pits, dt: float = DT) -> int:
        """One frame: ``rects`` are the obstacles' hit boxes after they move, ``pits`` the sinkholes (left, right).
        Returns how many states are left."""
        dr, G = self.dr, float(self.dr.GROUND_Y)
        g = self.ground
        fy, vy, age, pit, ground, duck = [], [], [], [], [], []

        def add(f, v, a, p, on, dk):
            fy.append(f)
            vy.append(v)
            age.append(a)
            pit.append(p)
            ground.append(np.full(len(f), on))
            duck.append(np.full(len(f), dk))

        if g.any():
            p = self.pit[g]
            z = np.zeros(len(p))
            add(z + G, z, z, p, True, False)
            add(z + G, z, z, p, True, True)
            add(z[:1] + G, z[:1] + dr.JUMP_V, z[:1], z[:1], False, False)
        air = ~g
        if air.any():
            a = self.age[air] + dt
            for held in (True, False):
                for slam in (False, True):
                    k = np.full(len(a), dr.GRAVITY)
                    if not held:
                        k = np.where((self.vy[air] < 0) & (a > 0.11), k * 2.2, k)
                    if slam:
                        k = k * 2.6
                    v = self.vy[air] + k * dt
                    f = self.fy[air] + v * dt
                    down = f >= G
                    up = ~down
                    if up.any():
                        add(f[up], v[up], a[up], np.zeros(int(up.sum())), False, slam)
                    if down.any():
                        one = np.zeros(1)
                        # landing over a sinkhole gives no grace; elsewhere a buffered jump can follow at once
                        in_pit = any(a + 4 < dr.FOX_X < b - 4 for a, b in pits)
                        add(one + G, one, one, one + (dr.COYOTE if in_pit else 0.0), True, slam)
                        if not in_pit:
                            add(one + G, one + dr.JUMP_V, one, one, False, False)
        fy, vy, age, pit = (np.concatenate(x) for x in (fy, vy, age, pit))
        ground, duck = np.concatenate(ground), np.concatenate(duck)
        # hit boxes, as DuneRunner._fox_rect and pygame.Rect.colliderect
        low = duck & ground
        w = np.where(low, dr.DUCK_W, dr.STAND_W)
        h = np.where(low, dr.DUCK_H, dr.STAND_H)
        left, bottom = dr.FOX_X - dr.STAND_W // 2, fy.astype(int)
        ok = np.ones(len(fy), bool)
        for r in rects:
            ok &= ~((left < r.right) & (left + w > r.left) & (bottom - h < r.bottom) & (bottom > r.top))
        over = np.zeros(len(fy), bool)
        for a, b in pits:
            over |= ground & (a + 4 < dr.FOX_X) & (b - 4 > dr.FOX_X)
        pit = np.where(over, pit + dt, 0.0)
        ok &= pit <= dr.COYOTE
        fy, vy, age, pit, ground = fy[ok], vy[ok], age[ok], pit[ok], ground[ok]
        if len(fy):
            key = (np.round(fy / 2).astype(np.int64) * 4096 + np.round(vy / 20).astype(np.int64) + 1024) * 64
            key += np.minimum((age / dt).round().astype(np.int64), 7) * 8 + np.round(pit / dt).astype(np.int64)
            key = key * 2 + ground
            _, i = np.unique(key, return_index=True)
            fy, vy, age, pit, ground = fy[i], vy[i], age[i], pit[i], ground[i]
        self.fy, self.vy, self.age, self.pit, self.ground = fy, vy, age, pit, ground
        return len(fy)


def boxes(obstacles):
    """The hit boxes and the sinkholes of a list of obstacles."""
    return ([r for o in obstacles if o.kind != "pit" for r in o.rects()],
            [(o.x, o.x + o.w) for o in obstacles if o.kind == "pit"])


def passable_run(job) -> dict:
    """One whole generated run, followed through every state the fox could be in."""
    from arcadium.games.dune_runner import game as dr

    seed, seconds, turbo = job
    g = new_run(new_app(), seed)
    g.cheats["immortal"], g.cheats["turbo"] = True, turbo
    g._read_input = lambda: (False, False, False)
    g.started, g.cooldown = True, 300.0 * 1.9
    reach = Reach(dr)
    met, count = Counter(), 0
    for _ in range(int(seconds / DT)):
        g.update(DT)
        if g.spawned != count:
            count = g.spawned
            met[g.obstacles[-1].kind] += 1
        if reach.step(*boxes(g.obstacles)) == 0:
            near = [(o.kind, round(o.x - dr.FOX_X), o.w) for o in g.obstacles]
            return dict(seed=seed, turbo=turbo, ok=False, t=g.t, met=met, near=near, speed=g.speed)
    return dict(seed=seed, turbo=turbo, ok=True, t=g.t, met=met, speed=g.speed)


def windows(when) -> dict:
    """How long the safe take-off window is for each obstacle ``when`` seconds into a run (or "turbo"), in ms, with
    one held jump."""
    from arcadium.games.dune_runner import game as dr

    g = new_run(new_app(), 1)
    g.cheats["turbo"] = when == "turbo"
    g.t = g.course_t = 320.0 if when == "turbo" else when
    v, late = g.target_speed, g._late()
    wide = max(180.0, v * (0.46 + 0.12 * late))
    out = {"speed": v}
    step = 0.0025
    for kind in (*KINDS, "pit_wide"):
        if kind == "drone_mid":
            continue
        pit = kind.startswith("pit")
        o = dr.Obstacle("pit" if pit else kind, 0.0, wide if kind == "pit_wide" else max(180.0, v * (0.36 + 0.08 * late)))
        vr = v + (150.0 if o.flyer else 0.0)
        shapes = [] if pit else o.rects()
        lead = np.arange(-0.2, 1.2, step)                # how long before its left edge reaches the fox it takes off
        ok = np.ones(len(lead), bool)
        t = np.arange(0.0, FLIGHT + 1e-6, 1 / 240)
        fy = np.minimum(dr.GROUND_Y + dr.JUMP_V * t + dr.GRAVITY * t * t / 2, dr.GROUND_Y)
        if pit:                                          # off before the grace runs out, and down past the far edge
            ok = (lead * v > 4 - dr.COYOTE * v) & ((FLIGHT - lead) * v > o.w - 4)
        else:
            # the box follows the fox's height; before the jump and after it, it stands
            t = np.concatenate([np.arange(-1.2, 0.0, 1 / 240), t, FLIGHT + np.arange(1 / 240, 1.2, 1 / 240)])
            fy = np.concatenate([np.full(int(np.sum(t < 0)), dr.GROUND_Y), fy, np.full(int(np.sum(t > FLIGHT + 1e-6)), dr.GROUND_Y)])
            x = dr.FOX_X + (lead[:, None] - t[None, :]) * vr
            for r in shapes:
                near = (x + r.left < dr.FOX_X + dr.STAND_W / 2) & (x + r.right > dr.FOX_X - dr.STAND_W / 2)
                low = (fy > r.top) & (fy - dr.STAND_H < r.bottom)
                ok &= ~(near & low[None, :]).any(axis=1)
        out[kind] = 1000 * step * int(ok.sum())
    return out


# ---------------------------------------------------------------- bots
class Bot:
    """A player: sees late, aims for the middle of the safe window, and misses it by a little."""

    def __init__(self, g, dr, react, sigma, slam, rng):
        self.g, self.dr, self.react, self.sigma, self.slam, self.rng = g, dr, react, sigma, slam, rng
        self.seen: dict = {}                     # id -> when it came on screen
        self.error: dict = {}                    # id -> this obstacle's timing error
        self.done: set = set()
        self.met = Counter()
        self.keep: list = []                     # obstacles met, so their ids stay their own

    def act(self):
        g, dr = self.g, self.dr
        v = max(g.speed, 200.0)
        coming = []
        for o in g.obstacles:
            if id(o) not in self.seen:
                if o.x >= dr.WIDTH:
                    continue
                self.seen[id(o)] = g.t
                self.error[id(o)] = self.rng.gauss(0.0, self.sigma)
                self.met[o.kind] += 1
                self.keep.append(o)
            if g.t - self.seen[id(o)] < self.react or o.x + o.w < dr.FOX_X - 34:
                continue
            coming.append(o)
        if not g.started:
            return True, True, False
        duck = False
        jumps = []
        for o in coming:
            vr = v + (150.0 if o.flyer else 0.0)
            if o.kind == "drone_mid":
                front = (o.x + 16 - (dr.FOX_X + 32)) / vr
                if front <= 0.14 + 3 * abs(self.error[id(o)]) and o.x + 78 > dr.FOX_X - 32:
                    duck = True
            elif id(o) not in self.done:
                jumps.append((((o.x + o.w / 2) - dr.FOX_X) / vr, o))
        jumps.sort(key=lambda j: j[0])
        jump = False
        if jumps:
            o = jumps[0][1]
            vr = v + (150.0 if o.flyer else 0.0)
            group, end = [o], o.x + o.w
            if o.kind != "pit":                  # one jump clears a tight group
                for _, n in jumps[1:]:
                    if n.flyer != o.flyer or n.kind == "pit" or n.x - end > v * 0.2:
                        break
                    group.append(n)
                    end = n.x + n.w
                lead = ((o.x + end) / 2 - dr.FOX_X) / vr - FLIGHT / 2
            else:                                # leave the ground in the middle of the time that clears it
                lead = (o.x - dr.FOX_X) / v - max(0.0, (FLIGHT - o.w / v) / 2)
            if lead <= self.error[id(o)]:
                falling = not g.on_ground and g.vy > 0
                if g.on_ground or (falling and (dr.GROUND_Y - g.fy) / max(g.vy, 1.0) < 0.1):
                    jump = True
                    self.done.update(id(x) for x in group)
            if self.slam and not g.on_ground and not jump and g.vy > -200:
                below = any(x.x + x.w > dr.FOX_X - 40 and x.x < dr.FOX_X + 60 for x in g.obstacles if not x.flyer)
                if lead < (dr.GROUND_Y - g.fy) / 900.0 and not below:
                    duck = True
        return jump, True, duck


def snapshot(g):
    return dict(t=g.t, speed=g.speed, fy=g.fy, vy=g.vy, age=g.jump_age, ground=g.on_ground, pit=g.pit_t,
                obs=[(o, o.x, o.phase) for o in g.obstacles])


def escape(dr, g, culprit, history) -> dict:
    """Could the crash into ``culprit`` be escaped, and until when? Tries every choice from earlier and earlier
    moments of the run as it was played, up to when the obstacle came on screen."""
    frames = list(history)
    last = len(frames) - 1                       # the frame before the crash
    sight = next((i for i, f in enumerate(frames) if any(o is culprit and x < dr.WIDTH for o, x, _ in f["obs"])), last)

    def survives(i: int) -> bool:
        f = frames[i]
        obs = [[o, x, ph] for o, x, ph in f["obs"]]
        known = {id(o) for o, _, _ in obs}
        reach = Reach(dr, f["fy"], f["vy"], f["age"], f["ground"], f["pit"])
        speed, k = f["speed"], i
        for _ in range(400):
            k += 1
            speed = frames[k]["speed"] if k <= last else speed
            for rec in obs:
                rec[1] -= (speed + (150.0 if rec[0].flyer else 0.0)) * DT
                rec[2] += DT * 5
            if k <= last:                        # whatever came on since
                for o, x, ph in frames[k]["obs"]:
                    if id(o) not in known:
                        known.add(id(o))
                        obs.append([o, x, ph])
            rects, pits = [], []
            for o, x, ph in obs:
                if o.kind == "pit":
                    pits.append((x, x + o.w))
                    continue
                kept = o.x, o.phase
                o.x, o.phase = x, ph
                rects.extend(o.rects())
                o.x, o.phase = kept
            if reach.step(rects, pits) == 0:
                return False
            if all(x + o.w < dr.FOX_X - 34 for o, x, _ in obs if o is culprit):
                return True
        return True

    if not survives(sight):
        return dict(avoidable=False, react=0.0, sight=(last - sight) * DT)
    lo, hi = sight, last                         # the last moment a way out still existed
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if survives(mid):
            lo = mid
        else:
            hi = mid - 1
    return dict(avoidable=True, react=(lo - sight) * DT, sight=(last - sight) * DT)


def bot_run(job) -> dict:
    """One bot's run on the real game logic, and whether its crash could have been escaped."""
    from arcadium.games.dune_runner import game as dr

    player, seed, limit = job
    g = new_run(new_app(), seed)
    bot = Bot(g, dr, rng=random.Random(seed * 7919 + len(player)), **PLAYERS[player])
    g._read_input = bot.act
    history: deque = deque(maxlen=240)
    crash = {}
    crashed = g._crash
    g._crash = lambda o: (crash.update(o=o), crashed(o))[1]
    stuck = 0
    while g.t < limit and not g.dead and stuck < 200000:
        history.append(snapshot(g))
        g.update(DT)
        stuck += 1
    out = dict(player=player, seed=seed, t=g.t, score=g.score, dodged=g.dodged, day=g.day,
               when=dr.time_name(g.sky_phase), met=bot.met, kind=None, speed=g.speed)
    if g.dead:
        o = crash["o"]
        out.update(kind=o.kind, **escape(dr, g, o, history))
    return out


def daily_run(job) -> list:
    """The obstacles a bot meets on a daily challenge, in order, whatever it does about them. It waits ``wait``
    seconds on the start screen first."""
    import datetime

    from arcadium.core.progress import DailyChallenge
    from arcadium.games.dune_runner import game as dr

    player, wait, fps, day, seconds = job
    dt = 1 / fps
    day = DailyChallenge(datetime.date(2031, 3, 4), "dune_runner", None, 12345 + 7919 * day)
    g = new_run(new_app(), 0, daily=day)
    idle = {"on": True}
    bot = Bot(g, dr, rng=random.Random(5), **PLAYERS[player])
    g._read_input = lambda: (False, False, False) if idle["on"] else bot.act()
    g._crash = lambda o: None                    # runs on through its crashes, to compare the whole stream
    for _ in range(int(wait / dt)):
        g.update(dt)
    idle["on"] = False
    got = []
    spawn = g._spawn

    def spawned():
        spawn()
        got.append(g.obstacles[-1].kind)

    g._spawn = spawned
    while g.t < seconds:
        g.update(dt)
    return got


# ---------------------------------------------------------------- what you see against what the game tests
SCALE = 200                                      # pixels per metre when shapes are compared


def _mask(parts, at=(0.0, 0.0)):
    """The outline of posed parts (positions, triangles) seen from the side, as a mask with its origin."""
    import pygame

    pts = [np.asarray(p)[:, :2] for p, _ in parts]
    lo = np.min([p.min(axis=0) for p in pts], axis=0) - 0.02
    hi = np.max([p.max(axis=0) for p in pts], axis=0) + 0.02
    size = np.ceil((hi - lo) * SCALE).astype(int)
    surf = pygame.Surface(tuple(int(v) for v in size), pygame.SRCALPHA)
    for p, (_, idx) in zip(pts, parts, strict=True):
        q = np.stack([(p[:, 0] - lo[0]) * SCALE, (hi[1] - p[:, 1]) * SCALE], axis=1)
        for tri in np.asarray(idx).reshape(-1, 3):
            pygame.draw.polygon(surf, (255, 255, 255, 255), q[tri].tolist())
    return pygame.mask.from_surface(surf), (lo[0] + at[0], hi[1] + at[1])


def _turn(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _hull(pts: np.ndarray) -> np.ndarray:
    """The convex hull of some points."""
    pts = np.unique(pts, axis=0)

    def half(ps):
        out = []
        for p in ps:
            while len(out) > 1 and _turn(out[-2], out[-1], p) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]

    return np.array(half(pts) + half(pts[::-1]))


def _posed(parts):
    return [(np.asarray(p.positions) @ m[:3, :3].T + m[:3, 3], p.indices) for p, m in parts]


def contact_kind(kind: str) -> dict:
    """The visible fox against one visible obstacle, at every distance and height, beside the hit boxes."""
    import pygame

    from arcadium.engine import mesh
    from arcadium.games.dune_runner import art3d as a
    from arcadium.games.dune_runner import game as dr

    fox = a.FoxModel()
    loose = {id(fox.tail), id(fox.tail_tip), id(fox.scarf_end)}
    o = dr.Obstacle(kind, 0.0)
    o.phase = 0.0
    ox, _oy, ow, _oh = o.hit
    if o.flyer:
        d = a.drone_data(kind == "drone_low")
        body = mesh.merge([d["hull"]] + ([d["teeth"]] if "teeth" in d else []))
        shape = [(np.asarray(body.positions) + [0, a.DRONE_HEIGHTS[kind], 0], body.indices)]
        centre = ox + ow / 2
    else:
        data = a.obstacle_data(kind)
        shape = [(np.asarray(data.positions), data.indices)]
        centre = o.w / 2
    # the hit boxes in metres about the obstacle's middle, off the sand
    parts = [((r.left - centre) / 100, (r.right - centre) / 100, (dr.GROUND_Y - r.bottom) / 100,
              (dr.GROUND_Y - r.top) / 100) for r in o.rects()]
    omask, oorg = _mask(shape)
    outline = np.concatenate([np.array(c.outline(2), float) for c in omask.connected_components(20)])  # every piece
    worst_gap, worst_clip, hits, bare = 0.0, 0.0, 0, 0
    clip_at = gap_at = None
    poses = [("run", t, 0.0) for t in np.linspace(0, 1, 6, endpoint=False)]
    poses += [("duck", t, 0.0) for t in (0.0, 0.33, 0.66)] + [("jump", 0.0, v) for v in (6.0, 0.0, -6.0)]
    for pose, t, vy in poses:
        fmask, forg = _mask(_posed([(p, m) for p, _mat, m in fox.pose(pose, t, vy, 0.7) if id(p) not in loose]))
        w, h = (dr.DUCK_W, dr.DUCK_H) if pose == "duck" else (dr.STAND_W, dr.STAND_H)
        back, w, h = dr.STAND_W / 200, w / 100, h / 100
        hull = _hull(np.array(fmask.outline(2), float))            # its outline with the legs joined
        joined = pygame.Surface(fmask.get_size(), pygame.SRCALPHA)
        pygame.draw.polygon(joined, (255, 255, 255, 255), hull.tolist())
        jmask = pygame.mask.from_surface(joined)
        fout = np.array(jmask.outline(2), float)
        ys = np.arange(0.0, 1.3, 0.03) if pose == "jump" else [0.0]
        for y in ys:
            for dx in np.arange(-1.1, 1.1, 0.03):         # the obstacle's middle, from the fox
                hit = any(-back < b + dx and w - back > a + dx and y < top and y + h > low for a, b, low, top in parts)
                off = (int(round((oorg[0] + dx - forg[0]) * SCALE)), int(round((forg[1] + y - oorg[1]) * SCALE)))
                over = fmask.overlap(omask, off) is not None
                if hit:
                    hits += 1
                    if jmask.overlap(omask, off) is None:
                        bare += 1
                        delta = fout[:, None, :] - (outline + off)[None, :, :]
                        gap = float(np.sqrt((delta ** 2).sum(axis=2)).min()) / SCALE
                        if gap > worst_gap:
                            worst_gap, gap_at = gap, (pose, round(float(dx), 2), round(float(y), 2))
                elif over:
                    r = fmask.overlap_mask(omask, off).get_bounding_rects()
                    depth = max((min(b.width, b.height) for b in r), default=0) / SCALE
                    if depth > worst_clip:
                        worst_clip, clip_at = depth, (pose, round(float(dx), 2), round(float(y), 2))
    return dict(kind=kind, gap=worst_gap, gap_at=gap_at, clip=worst_clip, clip_at=clip_at,
                bare=100.0 * bare / max(1, hits))


# ---------------------------------------------------------------- can you see it?
def _lab(rgb: np.ndarray) -> np.ndarray:
    c = rgb.astype(float) / 255
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    xyz /= np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def contrast(phase: float, app=None) -> dict:
    """Each obstacle's colour difference from the ground around it at one time of day, in the engine window."""
    import pygame

    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id
    from arcadium.games.dune_runner import game as dr

    app = app or App(headless=True, audio=False, engine=True, window_size=(960, 540), storage=Storage(memory=True))
    if app.engine is None:
        return {}
    app.engine.set_quality("high")
    app.storage.game("dune_runner")["seen_help"] = True
    random.seed(3)
    app.launch(by_id("dune_runner"), None)
    app.step(1)
    g = app.current_game
    g.started, g.cooldown, g.speed = True, 1e9, 0.0
    g.phase, g.phase_offset = phase, 0.0
    g.view.show_hud = False
    def shot(obstacles):
        g.obstacles = obstacles
        app.engine.compose([g])
        return app.engine.read().astype(int)

    out = {}
    size = app.engine.window_size
    k = size[1] / g.view.ui_size[1]
    shot([])
    for batch in (("spire_s", "spire_t", "cactus_s", "cactus_a", "drone_mid"),
                  ("spire_2", "spire_3", "drone_low", "pit")):
        gap = 165 if len(batch) == 5 else 205
        put = [dr.Obstacle(kind, 420 + i * gap, 240) for i, kind in enumerate(batch)]
        empty = shot([])
        img = shot(put)
        for o in put:
            inside, behind = [], []
            rects = [pygame.Rect(int(o.x) + 24, dr.GROUND_Y - 4, o.w - 48, 34)] if o.kind == "pit" else o.rects()
            for r in rects:
                a, b = g.view.project(r.left, r.top), g.view.project(r.right, r.bottom)
                box = np.s_[int(a[1] * k):int(b[1] * k) + 1, int(a[0] * k):int(b[0] * k) + 1]
                inside.append(img[box].reshape(-1, 3))
                behind.append(empty[box].reshape(-1, 3))
            la, lb = (np.median(_lab(np.concatenate(v)), axis=0) for v in (inside, behind))
            out[o.kind] = float(np.linalg.norm(la - lb))
    return out


# ---------------------------------------------------------------- the report
def _median(xs):
    return statistics.median(xs) if xs else 0


def _num(x, n=2):
    return f"{x:.{n}f}"


def report(res: dict, args) -> str:
    out = ["# Dune Runner playtest report", "",
           f"Made by `python tools/dune_runner_playtest.py --runs {args.runs}` (see the tool for how each part "
           "measures). The findings are in [dune-runner.md](dune-runner.md#phase-5-playtest).", ""]
    if "passable" in res:
        rows = res["passable"]
        out += ["## Is every run passable?", "",
                "Every state the fox could be in, followed frame by frame along whole generated runs. A run is "
                "passable while at least one state is left.", "",
                "| Runs | Seconds each | Obstacles met | Impossible situations |", "|---|---|---|---|"]
        for turbo in (False, True):
            rs = [r for r in rows if r["turbo"] is turbo]
            if rs:
                bad = [r for r in rs if not r["ok"]]
                out.append(f"| {len(rs)}{' with Turbo' if turbo else ''} | {args.seconds:.0f} | "
                           f"{sum(sum(r['met'].values()) for r in rs):,} | {len(bad)} |")
        for r in rows:
            if not r["ok"]:
                out.append(f"\n- Seed {r['seed']}{' (Turbo)' if r['turbo'] else ''}: impossible at {r['t']:.1f} s, "
                           f"{r['speed']:.0f} px/s: {r['near']}")
        out.append("")
    if "windows" in res:
        kinds = [k for k in (*KINDS, "pit_wide") if k in res["windows"][0]]
        out += ["## How long you have to jump", "",
                "The safe take-off window of one held jump, in milliseconds, for each obstacle on its own (the blue "
                "drone is ducked: hold Down any time before it). The narrowest and the widest sinkhole of that moment.",
                "", "| Into the run | Speed | " + " | ".join(kinds) + " |", "|---|---|" + "---|" * len(kinds)]
        for when, w in zip(WHEN, res["windows"], strict=True):
            out.append(f"| {'Turbo, 320 s' if when == 'turbo' else f'{when:.0f} s'} | {w['speed'] * 0.036:.0f} km/h | "
                       + " | ".join(f"{w[k]:.0f}" for k in kinds) + " |")
        out.append("")
    if "bots" in res:
        out += ["## How far they get", "",
                f"{args.runs} runs per player; a run stops after {LIMIT:.0f} s.", "",
                "| Player | Time, s (median, range) | Distance (median, best) | Ended at (median run) | Reached 3,000 | "
                "Ran the whole time |", "|---|---|---|---|---|---|"]
        by = {p: sorted((r for r in res["bots"] if r["player"] == p), key=lambda r: r["t"]) for p in PLAYERS}
        for p, rs in by.items():
            mid = rs[len(rs) // 2]
            out.append(f"| {p} | {_median([r['t'] for r in rs]):.0f} ({rs[0]['t']:.0f}–{rs[-1]['t']:.0f}) | "
                       f"{_median([r['score'] for r in rs]):,.0f} ({max(r['score'] for r in rs):,}) | "
                       f"{mid['when']}, day {mid['day']} | {sum(r['score'] >= 3000 for r in rs)} of {len(rs)} | "
                       f"{sum(r['kind'] is None for r in rs)} of {len(rs)} |")
        out += ["", "## What ends the runs", "", "Crashes per hundred of each obstacle met.", "",
                "| Player | " + " | ".join(KINDS) + " |", "|---|" + "---|" * len(KINDS)]
        for p, rs in by.items():
            met, hit = Counter(), Counter(r["kind"] for r in rs if r["kind"])
            for r in rs:
                met.update(r["met"])
            out.append(f"| {p} | " + " | ".join(
                f"{100 * hit[k] / met[k]:.1f} ({hit[k]} of {met[k]})" if met[k] else "–" for k in KINDS) + " |")
        out += ["", "## Fairness of each crash", "",
                "Unavoidable: no choice from the moment the obstacle came on screen would have escaped it. Time to "
                "react: how long after it came on screen the last escape still existed.", "",
                "| Player | Crashes | Unavoidable | Time to react, s (median, shortest) | Shortest by obstacle |",
                "|---|---|---|---|---|"]
        for p, rs in by.items():
            cs = [r for r in rs if r["kind"]]
            ok = [r for r in cs if r["avoidable"]]
            short: dict = {}
            for r in ok:
                short[r["kind"]] = min(short.get(r["kind"], 9.9), r["react"])
            out.append(f"| {p} | {len(cs)} | {len(cs) - len(ok)} | {_num(_median([r['react'] for r in ok]))} "
                       f"({_num(min((r['react'] for r in ok), default=0))}) | "
                       + ", ".join(f"{k} {_num(v)}" for k, v in sorted(short.items(), key=lambda kv: kv[1])) + " |")
        out.append("")
    if "daily" in res:
        out += ["## Is a daily challenge the same for everyone?", "",
                f"{DAYS} dailies of {DAILY_TIME:.0f} s, each against an expert who starts at once at 60 frames a second:",
                "", "| Player | Waits first | Frames a second | Dailies the same throughout | Obstacles the same |",
                "|---|---|---|---|---|"]
        for i, (player, wait, fps) in list(enumerate(DAILY))[1:]:
            whole = same = total = 0
            for a, b in zip(res["daily"][0::len(DAILY)], res["daily"][i::len(DAILY)], strict=True):
                n = min(len(a), len(b))
                k = next((j for j in range(n) if a[j] != b[j]), n)
                whole, same, total = whole + (k == n), same + k, total + n
            out.append(f"| {player} | {wait:.0f} s | {fps} | {whole} of {DAYS} | {same:,} of {total:,} |")
        out.append("")
    if "contact" in res:
        out += ["## Do hits look like hits?", "",
                "The visible fox (without its tail and the scarf's ends) against each visible obstacle, at every "
                "distance and height. Gap: the widest space showing between them at a hit (a rock between the fox's "
                "legs counts as touching). Hits in the air: how many of all hit positions show a gap. Overlap: how far they can visibly overlap without a hit.", "",
                "| Obstacle | Widest gap at a hit | Hits in the air | Deepest overlap without a hit |", "|---|---|---|---|"]
        for r in res["contact"]:
            out.append(f"| {r['kind']} | {100 * r['gap']:.0f} cm {r['gap_at'] or ''} | {r['bare']:.0f} % | "
                       f"{100 * r['clip']:.0f} cm {r['clip_at'] or ''} |")
        out.append("")
    if res.get("contrast"):
        phases = sorted(res["contrast"])
        kinds = [k for k in KINDS if k in res["contrast"][phases[0]]]
        out += ["## Can you see it?", "",
                "Colour difference (CIE76) between each obstacle and what is behind it, by the sky's phase. 10 is "
                "plain at a glance; under 5 is hard to see.", "",
                "| Phase | " + " | ".join(kinds) + " |", "|---|" + "---|" * len(kinds)]
        from arcadium.games.dune_runner.game import time_name

        for p in phases:
            out.append(f"| {p:.3f} ({time_name(p)}) | " + " | ".join(
                f"{res['contrast'][p][k]:.0f}" for k in kinds) + " |")
        out.append("")
    return "\n".join(out)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=16, help="runs per bot (and passability runs)")
    p.add_argument("--seconds", type=float, default=150.0, help="seconds of each passability run")
    p.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="processes to use")
    p.add_argument("--only", default=",".join(PARTS), help="parts to measure, comma separated")
    p.add_argument("--out", default="", help="write the report here (Markdown)")
    args = p.parse_args(argv)
    only = set(args.only.split(","))
    if only - set(PARTS):
        p.error(f"unknown parts: {', '.join(sorted(only - set(PARTS)))}")
    t0 = time.perf_counter()
    res: dict = {}
    os.environ.setdefault("LP_NUM_THREADS", "1")          # the software renderer, one core per process
    with ProcessPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        todo = {}
        if "contrast" in only:
            phases = [i / 8 for i in range(8)]
            todo["contrast"] = [(ph, pool.submit(contrast, ph)) for ph in phases]
        if "passable" in only:
            n = args.runs
            todo["passable"] = [pool.submit(passable_run, (s, args.seconds, s > n - n // 4)) for s in range(1, n + 1)]
        if "bots" in only:
            todo["bots"] = [pool.submit(bot_run, (pl, s, LIMIT)) for s in range(1, args.runs + 1) for pl in PLAYERS]
        if "daily" in only:
            todo["daily"] = [pool.submit(daily_run, (*job, day, DAILY_TIME)) for day in range(DAYS) for job in DAILY]
        if "windows" in only:
            todo["windows"] = [pool.submit(windows, when) for when in WHEN]
        if "contact" in only:
            todo["contact"] = [pool.submit(contact_kind, k) for k in KINDS if k != "pit"]
        for part, jobs in todo.items():
            if part == "contrast":
                res[part] = {ph: j.result() for ph, j in jobs}
                if not all(res[part].values()):
                    print("contrast: skipped, the engine window needs OpenGL 4.3")
                    res.pop(part)
            else:
                res[part] = [j.result() for j in jobs]
    text = report(res, args)
    print(text)
    if args.out:
        Path(args.out).write_text(text.rstrip() + "\n")
        print(f"saved {args.out}")
    print(f"{time.perf_counter() - t0:.0f} s on {args.jobs} processes", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
