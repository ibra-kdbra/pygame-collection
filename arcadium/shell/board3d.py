"""The board that comes down on its rods when a hanging sign is chosen: here, the settings. Its controls are things: glass beads in
brass channels, and switches. The lit bar shows where you are."""

from __future__ import annotations

import math

from ..engine import math3d as m3
from ..engine import mesh, textures
from ..engine.material import Material
from . import brand as hs

W, H = 3.72, 2.16
COLS = (0.24, 1.98)                                  # where the lines of each column start
WIDE = 1.5                                           # and how long they are
RUN = 0.42                                           # the length of a channel
SOFT, INK = (92, 74, 100), (38, 26, 46)
# heading or line: (column, baseline from the board's foot, words, and for a line its kind, how far along it is and the word for that)
SETTINGS = [
    (0, 1.62, "Sound"), (0, 1.42, "Everything", "slide", 0.8, "80"), (0, 1.24, "Music", "slide", 0.65, "65"), (0, 1.06, "Effects", "slide", 0.9, "90"),
    (0, 0.78, "Picture"), (0, 0.58, "3D detail", "steps", 1.0, "High"), (0, 0.40, "Full screen", "switch", 1.0, "On"), (0, 0.22, "Frame rate", "switch", 0.0, "Off"),
    (1, 1.62, "Movement"), (1, 1.42, "Screen shake", "switch", 1.0, "On"), (1, 1.24, "Particles", "steps", 2 / 3, "Many"), (1, 1.06, "Calm motion", "switch", 0.0, "Off"), (1, 0.88, "Scanlines", "switch", 0.0, "Off"),
]


class Board:
    """The settings, painted on enamel and hung from the rail."""

    def __init__(self, ctx):
        mk = lambda d: mesh.Mesh(ctx, d)  # noqa: E731
        self.back, self.face = mk(hs.slab(W + 0.1, H + 0.1, 0.1, 0.05, 0.015)), mk(hs._card(W, H))
        self.rod, self.bead, self.sun = mk(mesh.box(0.03, 3.0, 0.03)), mk(mesh.sphere(0.052, 32, 20)), mk(mesh.sphere(0.034, 24, 16))
        self.channels = {n: mk(mesh.merge([mesh.sweep(self._loop(n), 0.0085, 8, closed=True)])) for n in (RUN, 0.17)}
        self.fill = mk(mesh.cylinder(0.017, 1.0, 14).transformed(m3.rotate_z(-math.pi / 2) @ m3.translate(0, 0.5, 0)))
        self.bar = mk(hs.slab(WIDE + 0.16, 0.165, 0.05, 0.006))
        x, y, c = WIDE / 2 + 0.05, 0.055, 0.03           # the lit bar's edge
        turn = [(sx * x + c * math.cos(a), sy * y + c * math.sin(a), 0) for i, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))) for a in [math.pi / 2 * (i + k / 6) for k in range(7)]]
        self.edge = mk(mesh.sweep(turn, 0.0075, 8, closed=True))
        self.pill, self.knob = mk(hs.slab(0.25, 0.115, 0.057, 0.02, 0.006)), mk(mesh.sphere(0.047, 32, 20))
        self.key = mk(hs.slab(0.5, 0.19, 0.06, 0.04, 0.012))
        lines = [("Settings", 0.2, "bold", COLS[0], 1.84, INK, 0)]
        for col, y, words, *line in SETTINGS:
            x = COLS[col]
            if line:
                lines += [(words, 0.095, "semibold", x, y, INK, 0), (line[2], 0.085, "semibold", x + WIDE - 0.2, y, SOFT, 0)]
            else:
                lines.append((words, 0.085, "bold", x, y, (168, 62, 0), 0))
        lines += [("Start all progress again...", 0.08, "semibold", COLS[1], 0.58, (156, 40, 30), 0), ("Arrows to move and change", 0.062, "medium", COLS[1], 0.22, SOFT, 0)]
        paint = textures.from_array(ctx, hs.lettering(W, H, lines, 560, hs.CREAM), bleed=False)
        self.enamel = Material("enamel", roughness=0.24, base_color_tex=paint, emissive=(255, 255, 255), emissive_strength=0.12, emissive_tex=paint)
        self.amber = Material("amber bead", base_color=(255, 150, 30), roughness=0.08, emissive=(255, 130, 20), emissive_strength=0.35)
        self.iron = Material("iron", base_color=(255, 148, 30), roughness=0.4)
        self.word = mk(hs._card(0.5, 0.19))
        words = textures.from_array(ctx, hs.lettering(0.5, 0.19, [("Done", 0.1, "bold", 0.17, 0.062, INK, 0.5), ("Esc", 0.062, "bold", 0.4, 0.074, (120, 60, 0), 0.5)]), bleed=False)
        self.done = Material("done", roughness=1.0, alpha_mode="blend", base_color_tex=words, casts_shadow=False)
        self.brass = Material("brass", base_color=(226, 172, 84), roughness=0.26, metallic=0.92)
        self.focus = Material("focus", base_color=(255, 170, 40), alpha=0.13, roughness=0.8, alpha_mode="blend", casts_shadow=False)
        self.off, self.white = Material("off", base_color=(176, 164, 160), roughness=0.5), Material("white", base_color=(255, 252, 244), roughness=0.25)
        self.clear = Material("clear bead", base_color=(206, 220, 208), roughness=0.08)

    @staticmethod
    def _loop(n: float) -> list:
        r = 0.03
        a = [math.pi / 2 + math.pi * i / 10 for i in range(11)]
        return [(r * math.cos(t), r * math.sin(t), 0) for t in a] + [(n - r * math.cos(t), -r * math.sin(t), 0) for t in a]

    def draw(self, r, m, chosen: int = 1) -> None:
        """``m`` is the board's middle; ``chosen`` counts the lines."""
        r.draw(self.back, self.iron, m @ m3.translate(0, 0, -0.06))
        r.draw(self.face, self.enamel, m)
        for s in (-1, 1):
            r.draw(self.rod, self.iron, m @ m3.translate(s * 1.5, H / 2 + 1.5, -0.03))
        n = 0
        for col, y, _words, *line in SETTINGS:
            if not line:
                continue
            kind, k, _said = line
            run = 0.17 if kind == "switch" else RUN
            x = COLS[col] + WIDE - 0.32 - run
            q = m @ m3.translate(x - W / 2, y + 0.032 - H / 2, 0.012)
            if kind == "switch":
                r.draw(self.pill, self.amber if k else self.off, q @ m3.translate(0.045, 0, -0.012))
                r.draw(self.knob, self.white, q @ m3.translate(0.045 + (0.066 if k else -0.066), 0, 0.02) @ m3.scale(1, 1, 0.6))
            else:
                r.draw(self.channels[run], self.brass, q)
                r.draw(self.fill, self.amber, q @ m3.scale(run * k, 1, 0.5))
                r.draw(self.bead, self.amber, q @ m3.translate(run * k, 0, 0.03))
            if kind == "steps":
                for i in range(4):
                    r.draw(self.sun, self.brass, q @ m3.translate(run * i / 3, -0.055, 0) @ m3.scale(0.28))
            if n == chosen:
                r.draw(self.bar, self.focus, m @ m3.translate(COLS[col] + WIDE / 2 - 0.02 - W / 2, y + 0.034 - H / 2, 0.002))
                r.draw(self.edge, self.amber, m @ m3.translate(COLS[col] + WIDE / 2 - 0.02 - W / 2, y + 0.034 - H / 2, 0.008))
            n += 1
        r.draw(self.key, self.amber, m @ m3.translate(COLS[1] + WIDE - 0.25 - W / 2, 0.24 - H / 2, -0.03))
        r.draw(self.word, self.done, m @ m3.translate(COLS[1] + WIDE - 0.25 - W / 2, 0.24 - H / 2, 0.012))
