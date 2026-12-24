"""Board-space marble physics for Marble Garden (no pygame).

Board space: x to the right, z down the screen (towards the player), one unit per grid cell.
Everything here runs on a fixed sub-step so a long frame can never push the marble through a hedge.
"""

from __future__ import annotations

import math
import textwrap

R = 0.29                 # marble radius
G = 10.5                 # acceleration at full tilt (cells per second squared)
DRAG = 0.55              # linear air/lawn drag per second
ROLL_FRICTION = 0.7      # constant deceleration so the marble comes to rest
MAX_SPEED = 9.0
WALL_E = 0.42            # wall restitution
BUMPER_E = 0.95
RAMP_ACC = 7.0
PAD_KICK = 4.6
HOLE_R = 0.34            # the marble drops when its centre gets this close to a hole centre
HOLE_PULL = 0.62
EXIT_R = 0.3
GEM_R = 0.46
FALL_PENALTY = 4.0
GEM_BONUS = 1.0
STEP = 1 / 180

DIRS = {"^": (0, -1), "v": (0, 1), "<": (-1, 0), ">": (1, 0)}
PADS = {"u": (0, -1), "d": (0, 1), "l": (-1, 0), "r": (1, 0)}


class Bumper:
    """A round bumper that is fixed or slides back and forth along one axis."""

    def __init__(self, x, z, radius=0.36, axis="", amp=0.0, period=3.0, phase=0.0):
        self.bx, self.bz = x, z
        self.radius = radius
        self.axis = axis
        self.amp = amp
        self.period = period
        self.phase = phase
        self.x, self.z = x, z
        self.hit = 0.0
        self.update(0.0)

    def update(self, t):
        if self.axis:
            k = math.sin(t * math.tau / self.period + self.phase) * self.amp
            self.x = self.bx + (k if self.axis == "x" else 0.0)
            self.z = self.bz + (k if self.axis == "z" else 0.0)


class Course:
    """A parsed course: walls, holes, ramps, pads, gems, checkpoints, bumpers, the time limit and what the second star asks for."""

    def __init__(self, name, grid, time_limit, bumpers=(), world=0, star=0.0):
        rows = textwrap.dedent(grid).strip("\n").split("\n")
        self.name = name
        self.world = world
        self.rows = rows
        self.h = len(rows)
        self.w = max(len(r) for r in rows)
        self.time_limit = time_limit
        self.star = star                            # the seconds that must be left for a second star
        self.walls: set = set()
        self.holes: set = set()
        self.ramps: dict = {}
        self.pads: dict = {}
        self.gems: list = []
        self.flags: list = []
        self.start = (0, 0)
        self.exit = (0, 0)
        for z, row in enumerate(rows):
            for x, ch in enumerate(row.ljust(self.w)):
                if ch == "#":
                    self.walls.add((x, z))
                elif ch == "o":
                    self.holes.add((x, z))
                elif ch in DIRS:
                    self.ramps[(x, z)] = DIRS[ch]
                elif ch in PADS:
                    self.pads[(x, z)] = PADS[ch]
                elif ch == "*":
                    self.gems.append((x, z))
                elif ch == "c":
                    self.flags.append((x, z))
                elif ch == "S":
                    self.start = (x, z)
                elif ch == "X":
                    self.exit = (x, z)
        self.bumper_defs = list(bumpers)
        self._way: dict | None = None               # see way_left

    def is_wall(self, c):
        return c in self.walls or not (0 <= c[0] < self.w and 0 <= c[1] < self.h)


def centre(c):
    return (c[0] + 0.5, c[1] + 0.5)


def touching(course, x: float, z: float) -> tuple | None:
    """What the marble at (x, z) is up against: where, and whether it is a hedge (or the wall round the garden)."""
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        reach = R + 0.08
        cell = (math.floor(x + dx * reach), math.floor(z + dz * reach))
        if course.is_wall(cell):
            return x + dx * R, z + dz * R, cell in course.walls
    return None


def way_left(course) -> dict:
    """How many cells it is to the cup from every cell the marble can get home from: round hedges and holes, and never
    up a stream."""
    if course._way is None:
        course._way = way = {course.exit: 0}
        edge = [course.exit]
        while edge:
            nearer, edge = edge, []
            for x, z in nearer:
                for dx, dz in DIRS.values():
                    came = (x - dx, z - dz)                 # a step (dx, dz) leads from there to (x, z)
                    against = any(course.ramps.get(c) == (-dx, -dz) for c in (came, (x, z)))
                    if came not in way and not against and not course.is_wall(came) and came not in course.holes:
                        way[came] = way[x, z] + 1
                        edge.append(came)
    return course._way


def way_home(course, x: float, z: float) -> float:
    """How much of the way from the start to the cup is behind a marble at (x, z), 0 to 1."""
    way = way_left(course)
    cell = (math.floor(x), math.floor(z))
    if cell not in way:                                     # over a hole: as from the nearest lawn
        cell = min(way, key=lambda c: (math.dist(centre(c), (x, z)), way[c]))
    return max(0.0, 1.0 - way[cell] / max(1, way.get(course.start, 1)))


SLAB, LIP, PLATE = 0.4, 0.475, 0.44              # how far a flagstone, the cup's rim and (square) a plate reach from the middle of their cell


def ground(course, x: float, z: float) -> str:
    """What the marble at (x, z) rolls over: "lawn", "water", or "stone" (a flagstone, the cup's rim, a brass plate)."""
    cell = (math.floor(x), math.floor(z))
    if cell in course.ramps:
        return "water"
    dx, dz = x - cell[0] - 0.5, z - cell[1] - 0.5
    if cell in course.pads:
        return "stone" if max(abs(dx), abs(dz)) < PLATE else "lawn"
    far = LIP if cell == course.exit else SLAB if cell == course.start or cell in course.flags else 0.0
    return "stone" if dx * dx + dz * dz < far * far else "lawn"


class Marble:
    """Simulation state for one run of a course."""

    def __init__(self, course: Course):
        self.course = course
        self.bumpers = [Bumper(*b[:2], **(b[2] if len(b) > 2 else {})) for b in course.bumper_defs]
        self.t = 0.0
        self.tilt = [0.0, 0.0]
        self.gems = set(course.gems)
        self.collected = 0
        self.checkpoint = course.start
        self.flags_seen: set = set()
        self.pad_cd = 0.0
        self.respawn(course.start)
        self.state = "play"          # play | falling | won
        self.fall_t = 0.0
        self.fall_hole = None
        self.exit_t = 0.0
        self.angle = 0.0
        self.events: list = []

    def respawn(self, cell):
        self.x, self.z = centre(cell)
        self.vx = self.vz = 0.0
        self.grace = 0.6
        self.state = "play"

    # ------------------------------------------------------------------ stepping
    def step(self, dt, want):
        """Advance by ``dt`` seconds. ``want`` is the target tilt (-1..1, -1..1). Returns events."""
        self.events = []
        # tilt eases towards the command so keyboard taps feel like a heavy board, not a switch
        k = 1 - math.exp(-9.0 * dt)
        self.tilt[0] += (want[0] - self.tilt[0]) * k
        self.tilt[1] += (want[1] - self.tilt[1]) * k
        n = max(1, int(dt / STEP + 0.999))
        h = dt / n
        for _ in range(n):
            self._sub(h)
        return self.events

    def _sub(self, h):
        c = self.course
        self.t += h
        self.pad_cd = max(0.0, self.pad_cd - h)
        self.grace = max(0.0, self.grace - h)
        for b in self.bumpers:
            b.update(self.t)
            b.hit = max(0.0, b.hit - h * 4)
        if self.state == "falling":
            self.fall_t += h
            # slide to the hole centre while shrinking
            hx, hz = centre(self.fall_hole)
            self.x += (hx - self.x) * min(1.0, h * 10)
            self.z += (hz - self.z) * min(1.0, h * 10)
            return
        if self.state == "won":
            self.exit_t += h
            ex, ez = centre(c.exit)
            self.x += (ex - self.x) * min(1.0, h * 12)
            self.z += (ez - self.z) * min(1.0, h * 12)
            return
        ax = G * self.tilt[0]
        az = G * self.tilt[1]
        cell = (int(self.x // 1), int(self.z // 1))
        ramp = c.ramps.get(cell)
        if ramp:
            ax += ramp[0] * RAMP_ACC
            az += ramp[1] * RAMP_ACC
        pad = c.pads.get(cell)
        if pad and self.pad_cd <= 0:
            self.vx += pad[0] * PAD_KICK
            self.vz += pad[1] * PAD_KICK
            self.pad_cd = 0.45
            self.events.append(("pad", cell))
        # holes pull gently so a slow marble near the edge tips in
        for hc in c.holes:
            hx, hz = centre(hc)
            dx, dz = hx - self.x, hz - self.z
            d = math.hypot(dx, dz)
            if d < HOLE_PULL:
                pull = 5.0 * (1 - d / HOLE_PULL)
                ax += dx / (d + 1e-6) * pull
                az += dz / (d + 1e-6) * pull
                if d < HOLE_R and self.grace <= 0:
                    self.state = "falling"
                    self.fall_t = 0.0
                    self.fall_hole = hc
                    self.events.append(("fall", hc))
                    return
        ex, ez = centre(c.exit)
        de = math.hypot(ex - self.x, ez - self.z)
        if de < 0.75:
            pull = 4.0 * (1 - de / 0.75)
            ax += (ex - self.x) / (de + 1e-6) * pull
            az += (ez - self.z) / (de + 1e-6) * pull
            if de < EXIT_R and math.hypot(self.vx, self.vz) < 6.5:
                self.state = "won"
                self.exit_t = 0.0
                self.events.append(("exit", c.exit))
                return
        self.vx += ax * h
        self.vz += az * h
        damp = math.exp(-DRAG * h)
        self.vx *= damp
        self.vz *= damp
        sp = math.hypot(self.vx, self.vz)
        if sp > 1e-6:
            dec = min(sp, ROLL_FRICTION * h)
            self.vx -= self.vx / sp * dec
            self.vz -= self.vz / sp * dec
            if sp > MAX_SPEED:
                self.vx *= MAX_SPEED / sp
                self.vz *= MAX_SPEED / sp
        self.x += self.vx * h
        self.z += self.vz * h
        self._collide()
        # pickups
        for g in list(self.gems):
            gx, gz = centre(g)
            if math.hypot(gx - self.x, gz - self.z) < GEM_R:
                self.gems.discard(g)
                self.collected += 1
                self.events.append(("gem", g))
        for f in c.flags:
            if f not in self.flags_seen:
                fx, fz = centre(f)
                if math.hypot(fx - self.x, fz - self.z) < 0.5:
                    self.flags_seen.add(f)
                    self.checkpoint = f
                    self.events.append(("flag", f))
        self.angle += math.hypot(self.vx, self.vz) * h / R

    # ------------------------------------------------------------------ collisions
    def _collide(self):
        c = self.course
        cx, cz = int(self.x // 1), int(self.z // 1)
        worst = 0.0
        for gx in range(cx - 1, cx + 2):
            for gz in range(cz - 1, cz + 2):
                if not c.is_wall((gx, gz)):
                    continue
                nx = min(max(self.x, gx), gx + 1)
                nz = min(max(self.z, gz), gz + 1)
                dx, dz = self.x - nx, self.z - nz
                d2 = dx * dx + dz * dz
                if d2 >= R * R:
                    continue
                if d2 < 1e-9:
                    # centre inside the cell (only after a big shove): leave by the shortest side
                    opts = ((self.x - gx, -1, 0), (gx + 1 - self.x, 1, 0), (self.z - gz, 0, -1), (gz + 1 - self.z, 0, 1))
                    depth, ux, uz = min(opts)
                    self.x += ux * (depth + R)
                    self.z += uz * (depth + R)
                    nxn, nzn = ux, uz
                else:
                    d = math.sqrt(d2)
                    nxn, nzn = dx / d, dz / d
                    self.x += nxn * (R - d)
                    self.z += nzn * (R - d)
                worst = max(worst, self._bounce(nxn, nzn, WALL_E))
        # one-way ramp gates: closed when approached against the arrow
        for (rx, rz), (dx, dz) in c.ramps.items():
            if abs(rx - cx) > 2 or abs(rz - cz) > 2:
                continue
            mx, mz = rx + 0.5, rz + 0.5
            along = (self.x - mx) * dx + (self.z - mz) * dz - 0.5
            lateral = abs((self.x - mx) * dz) + abs((self.z - mz) * dx)
            if 0 < along < R and lateral < 0.5 and self.vx * dx + self.vz * dz < 0:
                self.x += dx * (R - along)
                self.z += dz * (R - along)
                worst = max(worst, self._bounce(dx, dz, 0.3))
        for b in self.bumpers:
            dx, dz = self.x - b.x, self.z - b.z
            d = math.hypot(dx, dz)
            rr = R + b.radius
            if d < rr:
                nxn, nzn = (dx / d, dz / d) if d > 1e-6 else (1.0, 0.0)
                self.x = b.x + nxn * rr
                self.z = b.z + nzn * rr
                b.hit = 1.0
                vn = self.vx * nxn + self.vz * nzn
                if vn < 3.0:
                    self.vx += nxn * (3.0 - vn) * 0.8
                    self.vz += nzn * (3.0 - vn) * 0.8
                worst = max(worst, self._bounce(nxn, nzn, BUMPER_E, bump=True))
                self.events.append(("bump", (b.x, b.z)))
        if worst > 1.8:
            self.events.append(("hit", worst))

    def _bounce(self, nx, nz, e, bump=False):
        vn = self.vx * nx + self.vz * nz
        if vn >= 0:
            return 0.0
        self.vx -= (1 + e) * vn * nx
        self.vz -= (1 + e) * vn * nz
        # a little friction along the wall keeps hugging it from feeling slippery
        tx, tz = -nz, nx
        vt = self.vx * tx + self.vz * tz
        self.vx -= tx * vt * 0.04
        self.vz -= tz * vt * 0.04
        return -vn
