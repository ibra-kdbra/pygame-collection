"""How a garden moves in your hands: it is heavy, it hangs in the air, and whatever stands on it is alive to being swung.

The game's own tilt is what the marble feels, and the garden always leans by that. What ``Swing`` adds is what a heavy
thing does besides: it runs on a little when it is stopped, gives when the marble knocks against it, and sends a shiver
through the masts, the lanterns and the grass. ``Trail`` is where the marble has rolled: grass stays down for a moment,
frost for much longer.

None of this changes where the game says the marble is. Lengths are in metres; leans are shares of the game's full tilt.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.tween import Wobble, clamp
from ...engine import math3d as m3
from ...engine import mesh
from ...engine.material import Material
from . import physics

RUN_ON = 0.09                   # how far the garden may run past its lean (of 10 degrees)
GIVE = 0.09                     # and how far it may be knocked out of its place
WHIP = 0.3                      # the most a mast bends, in radians
SQUASH = 27.0                   # how hard the marble hits a toadstool
PRESS = 0.2                     # half the width of the track in the grass


class Swing:
    """The garden, and what stands on it, on their springs."""

    def __init__(self):
        self.over = Wobble(130.0, 7.0, np.zeros(2))         # how far it has run on: x, z
        self.off = Wobble(260.0, 9.0, np.zeros(3))          # and how far it is out of its place
        self.mast = Wobble(200.0, 3.6, np.zeros(2))         # the masts, the lanterns and the grass: which way they bend
        self.stools: dict[int, Wobble] = {}                 # each toadstool the marble has hit: how flat it is
        self.pushed: dict[int, tuple] = {}                  # and which way it was pushed
        self._was: tuple | None = None                      # the lean, and how fast it was changing

    def fresh(self) -> None:
        """A new marble: nothing has touched the toadstools yet."""
        self.stools, self.pushed, self._was = {}, {}, None

    def still(self) -> None:
        """Everything rests (reduced motion, another garden)."""
        for w in (self.over, self.off, self.mast):
            w.still()
        self.fresh()

    # ------------------------------------------------------------------ what happens to it
    def knock(self, dx: float, dz: float, k: float) -> None:
        """The marble ran into something on it, going (dx, dz), ``k`` (0 to 1) as hard as it can."""
        self.off.kick(np.array([dx, 0.0, dz]) * 2.0 * k)
        self.over.kick(np.array([dx, dz]) * 0.9 * k)
        self.mast.kick(np.array([dx, dz]) * 2.6 * k)

    def drop(self, k: float) -> None:
        """Something heavy landed on it (or fell off it: less than nothing)."""
        self.off.kick(np.array([0.0, -2.0 * k, 0.0]))
        self.mast.kick(np.array([1.2, 1.6]) * k)

    def bounce(self, i: int, dx: float, dz: float) -> None:
        """Toadstool ``i`` was hit by a marble going (dx, dz)."""
        self.pushed[i] = (dx, dz)
        w = self.stools.setdefault(i, Wobble(420.0, 8.5))
        w.still()
        w.kick(SQUASH)
        self.knock(-dx, -dz, 0.5)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, lean, calm: bool = False) -> None:
        """``lean`` is the game's tilt (x, z)."""
        if calm:
            self.still()
            return
        if dt <= 0.0:
            return
        if self._was is not None:
            x, z, vx, vz = self._was
            fast = ((lean[0] - x) / dt, (lean[1] - z) / dt)
            jerk = np.clip(np.array([fast[0] - vx, fast[1] - vz]), -14.0, 14.0)
            self.over.kick(jerk * 0.11)
            self.mast.kick(-jerk * 0.36)
            self._was = (lean[0], lean[1], *fast)
        else:
            self._was = (lean[0], lean[1], 0.0, 0.0)
        for w in (self.over, self.off, self.mast, *self.stools.values()):
            w.update(dt)
        self.stools = {i: w for i, w in self.stools.items() if abs(w.value) + abs(w.velocity) * 0.05 > 0.004}

    # ------------------------------------------------------------------ what comes of it
    def lean(self) -> tuple:
        """What to add to the game's tilt."""
        x, z = np.clip(self.over.value, -RUN_ON, RUN_ON)
        return float(x), float(z)

    def place(self, t: float) -> tuple:
        """How far the garden is out of its place. It floats, too."""
        x, y, z = np.clip(self.off.value, -GIVE, GIVE)
        return float(x), float(y) + 0.03 * math.sin(t * 0.8), float(z)

    def bend(self) -> tuple:
        """How far a mast bends (radians): x, z."""
        x, z = np.clip(self.mast.value, -WHIP, WHIP)
        return float(x), float(z)

    def stool(self, i: int) -> tuple:
        """Toadstool ``i``: how flat (stretched: less than nothing) and which way the marble has pushed it."""
        w = self.stools.get(i)
        k = clamp(float(w.value), -0.5, 1.0) if w is not None else 0.0
        dx, dz = self.pushed.get(i, (0.0, 0.0))
        return k, (dx * k, dz * k)

    def into(self, bumper) -> tuple:
        """How a toadstool that walks leans, setting off and stopping."""
        if not bumper.axis:
            return 0.0, 0.0
        k = 0.02 * (math.tau / bumper.period) ** 2
        return (bumper.bx - bumper.x) * k, (bumper.bz - bumper.z) * k


def rattle(since: float) -> tuple:
    """Where the marble is in the cup, off its middle, ``since`` it dropped in: round and round, less and less."""
    far = 0.055 * (1.0 - math.exp(-since * 14.0)) * math.exp(-since * 3.0)
    a = 13.0 * since + 9.0 * since * since
    return math.cos(a) * far, math.sin(a) * far


def soft_ground(course, fine: int) -> np.ndarray:
    """Where there is a lawn to leave a track in, ``fine`` dots a metre: not over holes, water, stone or brass."""
    out = np.ones((course.h * fine, course.w * fine))
    for x, z in {*course.holes, *course.ramps, *course.pads, *course.flags, course.start, course.exit}:
        part = out[z * fine:(z + 1) * fine, x * fine:(x + 1) * fine]
        if (x, z) in course.holes:
            part[:] = 0.0
            continue
        for j in range(fine):
            for i in range(fine):
                part[j, i] = physics.ground(course, x + (i + 0.5) / fine, z + (j + 0.5) / fine) == "lawn"
    return out


class Trail:
    """Which way the grass was pressed, and how far down it still is: a map of a course, looked up by the grass
    (``Renderer3D.tread``), and a shade on the ground between its blades."""

    FINE = 10                                               # dots a metre

    def __init__(self, ctx, course, lasts: float, shade=(40, 60, 24, 0.35)):
        """``lasts``: seconds until the grass has stood up again. ``shade``: what shows where it is down, and how much."""
        self.lasts = lasts
        self.soft = soft_ground(course, self.FINE)
        self.place = (-course.w / 2, -course.h / 2, float(course.w), float(course.h))
        nx, nz = course.w * self.FINE, course.h * self.FINE
        self.x, self.z = (np.arange(nx) + 0.5) / self.FINE - course.w / 2, (np.arange(nz) + 0.5) / self.FINE - course.h / 2
        self.down, self.way = np.zeros((nz, nx)), np.zeros((nz, nx, 2))
        self.tex = self.mark = None                         # which way it lies, and the shade of it
        self.fresh = False
        if ctx is not None:
            self.tex, self.mark = (ctx.texture((nx, nz), 4, img.tobytes()) for img in (self.picture(), self.shading()))
            for tex in (self.tex, self.mark):
                tex.filter = (ctx.LINEAR, ctx.LINEAR)
                tex.repeat_x = tex.repeat_y = False
            sheet = mesh.plane(course.w, course.h)
            sheet.uvs[:] = sheet.positions[:, [0, 2]] / (course.w, course.h) + 0.5
            self.sheet = mesh.Mesh(ctx, sheet)
            self.ink = Material("trail", base_color=shade[:3], alpha=shade[3], alpha_mode="blend", roughness=0.9, base_color_tex=self.mark, casts_shadow=False)

    def picture(self) -> np.ndarray:
        out = np.zeros((*self.down.shape, 4), np.uint8)
        out[..., :2] = np.clip(self.way * 127.5 + 127.5, 0, 255)
        out[..., 2] = np.clip(self.down * 255.0, 0, 255)
        return out

    def shading(self) -> np.ndarray:
        out = np.full((*self.down.shape, 4), 255, np.uint8)
        out[..., 3] = np.clip(self.down * 255.0, 0, 255)
        return out

    def roll(self, a, b) -> None:
        """The marble rolled from ``a`` to ``b`` (x, z, in the garden's own frame)."""
        ax, az, bx, bz = a[0], a[1], b[0], b[1]
        far = math.hypot(bx - ax, bz - az)
        r = PRESS + 1.5 / self.FINE
        i0, i1 = np.searchsorted(self.x, (min(ax, bx) - r, max(ax, bx) + r))
        j0, j1 = np.searchsorted(self.z, (min(az, bz) - r, max(az, bz) + r))
        if i1 <= i0 or j1 <= j0:
            return
        x, z = np.meshgrid(self.x[i0:i1], self.z[j0:j1])
        k = np.clip(((x - ax) * (bx - ax) + (z - az) * (bz - az)) / max(far * far, 1e-9), 0.0, 1.0)
        d = np.hypot(x - ax - k * (bx - ax), z - az - k * (bz - az))
        press = np.clip((PRESS + 0.05 - d) / 0.1, 0.0, 1.0) * self.soft[j0:j1, i0:i1]
        down, way = self.down[j0:j1, i0:i1], self.way[j0:j1, i0:i1]
        if far > 1e-5:
            way += (np.array([(bx - ax) / far, (bz - az) / far]) - way) * press[..., None]
        np.maximum(down, press, out=down)
        self.fresh = True

    def stamp(self, x: float, z: float, wide: float, k: float) -> None:
        """Something came down at (x, z), ``k`` (0 to 1) as hard as it can: the grass round it is blown outwards."""
        dx, dz = np.meshgrid(self.x - x, self.z - z)
        d = np.maximum(np.hypot(dx, dz), 1e-6)
        press = np.clip((wide - d) / (0.5 * wide), 0.0, 1.0) * self.soft * k
        self.way += (np.stack([dx / d, dz / d], 2) - self.way) * press[..., None]
        np.maximum(self.down, press, out=self.down)
        self.fresh = True

    def update(self, dt: float) -> None:
        """The grass stands up again."""
        if self.down.any():
            np.maximum(self.down - dt / self.lasts, 0.0, out=self.down)
            self.fresh = True

    def send(self) -> None:
        if self.fresh and self.tex is not None:
            self.tex.write(self.picture().tobytes())
            self.mark.write(self.shading().tobytes())
        self.fresh = False

    def draw(self, r, board) -> None:
        if self.tex is not None and self.down.any():
            r.draw(self.sheet, self.ink, board @ m3.translate(0, 0.022, 0))

    def release(self) -> None:
        if self.tex is not None:
            for it in (self.tex, self.mark, self.sheet):
                it.release()
            self.tex = self.mark = None
