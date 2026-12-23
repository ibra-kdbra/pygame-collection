"""The desk in Word Rescue's engine window: the typewriter whose keys are the alphabet, the letter tiles on its
carriage, the lamp, and the study behind them, out of focus.

The keys are laid out like the classic on-screen keyboard: three rows and a wide hint key below. ``key_at`` finds the
key under a pixel of the classic window, by projecting the keys through the camera.
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, procedural, textures
from ...engine.figure import between
from ...engine.material import Material, srgb_to_linear
from ...engine.renderer3d import PointLight
from ...engine.text import font_data
from ...gfx import theme
from .art3d import CAM_DIST, DESK_Y, project
from .paper3d import grained, rrect, star, stroke

ROWS = ("QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM")
X0 = 1.95                          # the typewriter's middle
PITCH = 0.595                      # from key to key
ROW_AT = ((-0.42, 0.3), (-0.86, 0.96), (-1.22, 1.62))        # height and depth of the rows' key tops
BAR_AT = (-1.52, 2.27)             # and of the hint key's
TILT = math.radians(40)            # the key tops lean this far towards you
KEY_R = 0.25
SINK = 0.13                        # how far a wrong letter's key stays down
TILE_AT = (0.7, -0.78)             # the foot of the letter tiles: height and depth
TILE_H = 0.94
LAMP = (6.0, -2.7)

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
IVORY, GREEN, SOOT = (242, 232, 210), (36, 158, 104), (70, 64, 72)
INK, FADED, MISSED = (44, 32, 40), (128, 118, 124), (178, 44, 40)


def key_spots() -> dict[str, tuple[float, float, float]]:
    """The middle of each key's top."""
    out = {}
    for row, (y, z) in zip(ROWS, ROW_AT, strict=True):
        for i, ch in enumerate(row):
            out[ch] = (X0 + (i - (len(row) - 1) / 2) * PITCH, y, z)
    return out


def key_rects() -> dict[str, tuple[float, float, float, float]]:
    """Where each key is on screen, in the classic window's pixels (x, y, w, h), out to halfway to its neighbours."""
    out = {}
    for ch, (x, y, z) in key_spots().items():
        k = CAM_DIST / (CAM_DIST - z)
        px, py = project(x, y, z)
        w = PITCH * k * 100
        out[ch] = (px - w / 2, py - 33.0, w, 66.0)
    return out


def hint_rect() -> tuple[float, float, float, float]:
    """Where the hint key is on screen, in the classic window's pixels (x, y, w, h)."""
    y, z = BAR_AT
    k = CAM_DIST / (CAM_DIST - z)
    px, py = project(X0, y, z)
    return px - 1.5 * k * 100, py - 30.0, 3.0 * k * 100, 60.0


def tile_layout(n: int) -> tuple[float, float, list[float]]:
    """Tile width and height for a word of ``n`` letters, and the tiles' middles."""
    pitch = min(0.74, 5.95 / n)
    w = pitch - 0.075
    return w, TILE_H * (0.86 + 0.14 * min(1.0, w / 0.66)), [X0 - 0.02 + (i - (n - 1) / 2) * pitch for i in range(n)]


# ---------------------------------------------------------------------------- pictures
def wood(w: int, h: int, light, dark, seed: int, grain: float = 9.0, boards: int = 0) -> np.ndarray:
    """Polished wood with the grain running across: (H x W x 3)."""
    warp = procedural.fbm(w, h, cells=2, octaves=2, seed=seed)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    y, x = y / h, x / w
    ring = 0.5 + 0.5 * np.sin(math.tau * (y * grain + warp * 1.5 + 0.12 * np.sin(x * math.tau)))
    pores = np.random.default_rng(seed + 2).random((h, max(4, w // 64))).astype(np.float32)           # long thin streaks
    at = x * pores.shape[1]
    i = at.astype(int) % pores.shape[1]
    rows = np.arange(h)[:, None]
    u = at - np.floor(at)
    u = u * u * (3 - 2 * u)
    streak = pores[rows, i] * (1 - u) + pores[rows, (i + 1) % pores.shape[1]] * u
    k = np.clip(0.42 * ring + 0.58 * streak, 0, 1)
    shade = np.ones((h, w), np.float32)
    if boards:
        v = np.abs((y * boards) % 1 - 0.5)
        tone = np.random.default_rng(seed + 3).uniform(0.86, 1.08, boards)[np.minimum((y * boards).astype(int), boards - 1)]
        shade = tone * np.clip(0.35 + (0.5 - v) * h / boards * 0.35, 0.35, 1.0)
    lo, hi = np.array(dark, np.float32), np.array(light, np.float32)
    return (lo + (hi - lo) * k[..., None]) * shade[..., None]


def _rgba(img, alpha=None) -> np.ndarray:
    out = np.full((*img.shape[:2], 4), 255, np.uint8)
    out[..., :3] = np.clip(img, 0, 255)
    if alpha is not None:
        out[..., 3] = np.clip(alpha * 255, 0, 255)
    return out


GLYPHS = 7                         # cells across the letters' picture
GLYPH_PX = 160


def glyph_sheet() -> np.ndarray:
    """The alphabet, white on clear, one letter to a cell; the last cells hold the bulb of the hint key and a tick."""
    n = GLYPHS * GLYPH_PX
    cover = np.zeros((n, n), np.float32)
    font = font_data("bold")
    size = GLYPH_PX * 1.0
    for i, ch in enumerate(LETTERS):
        img = font.paint(ch, size)
        rows, cols = np.where(img.max(axis=1) > 0.02)[0], np.where(img.max(axis=0) > 0.02)[0]
        img = img[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
        # centred across; capitals share a base line
        cap = font.cap / font.upm * size
        r, c = divmod(i, GLYPHS)
        y0 = int(r * GLYPH_PX + (GLYPH_PX + cap) / 2 - (img.shape[0] if ch not in "QJ" else cap + size * 0.012))
        x0 = int(c * GLYPH_PX + (GLYPH_PX - img.shape[1]) / 2)
        cover[y0:y0 + img.shape[0], x0:x0 + img.shape[1]] = img
    return _rgba(np.full((n, n, 3), 255, np.float32), cover)


@lru_cache(maxsize=26)
def glyph_width(ch: str) -> float:
    """How wide a letter is, as a share of its cell in the letters' picture."""
    ink = font_data("bold").paint(ch, 100).max(axis=0) > 0.02
    return float(np.ptp(np.where(ink)[0]) + 1) / 100


def letter_size(ch: str, w: float, h: float) -> float:
    """How large a letter's picture is on a tile: the same for all, but for the widest, which must fit."""
    return min(w * 1.06, h * 0.8, w * 0.84 / glyph_width(ch))


def glyph_uv(ch: str) -> tuple[float, float, float, float]:
    r, c = divmod(LETTERS.index(ch), GLYPHS)
    return c / GLYPHS, r / GLYPHS, (c + 1) / GLYPHS, (r + 1) / GLYPHS


def card_picture(title: str, letters: int, w: int = 1024, h: int = 620) -> np.ndarray:
    """The sheet of paper in the typewriter, with the kind of word and its length typed at the top."""
    img = np.empty((h, w, 3), np.float32)
    img[:] = (252, 246, 232)
    y = np.arange(h)[:, None, None]
    img *= 1.0 - 0.05 * (y / h)
    line = np.array((206, 196, 190), np.float32)
    ink = np.array((74, 52, 72), np.float32)
    head = font_data("bold").paint(title.upper(), 74, 11)
    sub = font_data("semibold").paint(f"{letters} letters", 44, 2)
    gap = 46
    total = head.shape[1] + gap * 2 + sub.shape[1]
    x = (w - total) // 2
    for pic, x0, base, col in ((head, x, 122, ink), (sub, x + head.shape[1] + gap * 2, 126, np.array((166, 74, 66), np.float32))):
        y0 = base - pic.shape[0] // 2
        area = img[y0:y0 + pic.shape[0], x0:x0 + pic.shape[1]]
        area += (col - area) * pic[..., None]
    cx = x + head.shape[1] + gap
    yy, xx = np.mgrid[0:h, 0:w]
    dot = np.clip(9 - np.hypot(xx - cx, yy - 122), 0, 1)[..., None]
    img += (np.array((166, 74, 66), np.float32) - img) * dot
    for ly in (196,):
        img[ly:ly + 3, 90:w - 90] = line
    return _rgba(grained(img))


def study_picture(w: int = 1280, h: int = 720) -> np.ndarray:
    """The room behind the desk, out of focus, laid out on the screen: shelves of books, a window on the blue hour with
    the town's lights beyond it, and a string of small lamps."""
    rng = np.random.default_rng(12)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.empty((h, w, 3), np.float32)
    img[:] = np.array((58, 40, 56), np.float32)
    img *= (1.05 - 0.4 * y / h)[..., None]
    # shelves on the left, behind the book, and at the far right
    for x0, x1 in ((0, 560), (1130, 1280)):
        img[:, x0:x1] = (44, 28, 32)
        for row, base in enumerate((150, 330, 510, 690)):
            img[base:base + 16, x0:x1] = (104, 64, 48)
            u = x0 + 8
            while u < x1 - 12:
                bw, bh = int(rng.uniform(14, 34)), int(rng.uniform(90, 138))
                if rng.random() < 0.12:
                    u += bw
                    continue
                col = [(150, 62, 58), (52, 92, 116), (196, 150, 84), (66, 104, 84), (118, 74, 104), (206, 178, 142), (92, 60, 70)][int(rng.integers(7))]
                img[max(0, base - bh):base, u:min(u + bw - 3, x1)] = np.array(col, np.float32) * (0.72 + 0.06 * row)
                u += bw
    # the window: dusk over roofs, with a frame
    wx0, wx1, wy1 = 640, 1090, 470
    sky = np.clip(y / wy1, 0, 1)[..., None]
    dusk = np.array((40, 52, 96), np.float32) * (1 - sky) + np.array((176, 122, 130), np.float32) * sky
    inside = (x > wx0) & (x < wx1) & (y < wy1)
    img[inside] = dusk[inside]
    for _ in range(26):
        u, bw, bh = rng.uniform(wx0 - 20, wx1), rng.uniform(30, 80), rng.uniform(50, 180)
        img[(x > u) & (x < u + bw) & (y > wy1 - bh) & inside] = np.array((30, 34, 70), np.float32) * rng.uniform(0.8, 1.2)
    frame = (np.abs(x - 865) < 9) | (np.abs(y - 215) < 8)
    img[inside & frame] = (70, 50, 58)
    edge = (x > wx0 - 22) & (x < wx1 + 22) & (y < wy1 + 22) & ~inside
    img[edge] = (88, 62, 64)
    img = _soften(img, 15)
    # lights out of focus: the town's, and a string of lamps across the room
    spots = [(rng.uniform(wx0 + 14, wx1 - 14), rng.uniform(210, 440), rng.uniform(9, 17), c, rng.uniform(0.2, 0.55))
             for c in ((255, 206, 130), (255, 170, 110), (255, 226, 170), (150, 200, 255), (255, 130, 120)) for _ in range(9)]
    for k in range(15):
        u = k / 14
        spots.append((10 + 1260 * u, 26 + 74 * math.sin(math.pi * ((u * 2) % 1)) + 8 * (k % 2), 15, (255, 176, 84), 1.0))
    for cx, cy, r, col, a in spots:
        n = int(r + 3)
        rows, cols = slice(max(0, int(cy) - n), min(h, int(cy) + n)), slice(max(0, int(cx) - n), min(w, int(cx) + n))
        d = np.hypot(x[rows, cols] - cx, y[rows, cols] - cy)
        k = np.clip((r - d) / 1.6, 0, 1) * (0.72 + 0.28 * np.clip(d / r, 0, 1) ** 4) * a
        img[rows, cols] += np.array(col, np.float32) * k[..., None] * 0.9
    return _rgba(img)


def _soften(img: np.ndarray, sigma: float, k: int = 4) -> np.ndarray:
    """A wide blur, worked out on a picture ``k`` times smaller, where it costs next to nothing and looks the same."""
    h, w, _ = img.shape
    small = _blur(img.reshape(h // k, k, w // k, k, 3).mean(axis=(1, 3)), sigma / k)
    for axis, n in ((0, h), (1, w)):
        at = np.clip((np.arange(n, dtype=np.float32) + 0.5) / k - 0.5, 0, n // k - 1)
        i = np.minimum(at.astype(int), n // k - 2)
        u = (at - i).reshape((-1, 1, 1) if axis == 0 else (1, -1, 1))
        small = small.take(i, axis) * (1 - u) + small.take(i + 1, axis) * u
    return small.astype(np.float32)


def _blur(img: np.ndarray, sigma: float) -> np.ndarray:
    n = int(sigma * 2.6)
    k = np.exp(-0.5 * (np.arange(-n, n + 1) / sigma) ** 2)
    k = (k / k.sum()).astype(np.float32)
    for axis in (0, 1):
        pad = [(n, n) if a == axis else (0, 0) for a in range(3)]
        p = np.pad(img, pad, mode="edge")
        out = np.zeros_like(img)
        for i, w in enumerate(k):
            sl = [slice(None)] * 3
            sl[axis] = slice(i, i + img.shape[axis])
            out += w * p[tuple(sl)]
        img = out
    return img


# ---------------------------------------------------------------------------- the desk
class Desk:
    """Everything on the desk but the book."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.owned: list = []
        self.cards: dict = {}
        self.tiles: dict = {}
        self._materials()
        self._typewriter()
        self._keys()
        self._study()

    def mk(self, data):
        m = mesh.Mesh(self.ctx, data)
        self.owned.append(m)
        return m

    def tex(self, img, **kw):
        t = textures.Later(self.ctx, img, bleed=False, **kw)
        self.owned.append(t)
        return t

    def _materials(self) -> None:
        desk = self.tex(_rgba(wood(1024, 512, (140, 82, 54), (96, 52, 38), 3, 9, 3)), repeat=True, name="desk")
        maple = self.tex(_rgba(wood(512, 512, (248, 218, 164), (234, 194, 132), 7, 5)), repeat=True, name="maple")
        walnut = self.tex(_rgba(wood(512, 512, (134, 80, 56), (102, 57, 42), 9, 5)), repeat=True, name="walnut")
        self.glyphs = self.tex(glyph_sheet(), name="glyphs")
        self.desk_mat = Material("desk", base_color_tex=desk, uv_scale=(0.12, 0.2), roughness=0.38)
        self.maple = Material("maple", base_color_tex=maple, roughness=0.42)
        self.walnut = Material("walnut", base_color_tex=walnut, roughness=0.4)
        self.enamel = Material("enamel", base_color=(22, 108, 116), roughness=0.2)
        self.enamel2 = Material("enamel_dark", base_color=(12, 62, 72), roughness=0.35)
        self.chrome = Material("chrome", base_color=(222, 222, 226), metallic=1.0, roughness=0.16)
        self.brass = Material("brass", base_color=(255, 200, 104), metallic=1.0, roughness=0.26)
        self.gilt = Material("gilt", base_color=(255, 206, 112), metallic=0.35, roughness=0.35)
        self.black = Material("black", base_color=(34, 30, 36), roughness=0.4)
        self.rubber = Material("rubber", base_color=(40, 36, 42), roughness=0.6)
        self.ribbon = Material("ribbon", base_color=(196, 40, 54), roughness=0.7)
        self.key_mat = Material("key", roughness=0.24)                       # tinted by each key's state
        self.ring_mat = Material("ring", metallic=1.0, roughness=0.18)
        self.type_mat = Material("type", base_color_tex=self.glyphs, alpha_mode="blend", roughness=0.35, casts_shadow=False)
        self.amber = Material("hint", base_color=(255, 178, 74), roughness=0.16, emissive=(255, 150, 40), emissive_strength=0.55)
        self.dim = Material("hint_spent", base_color=(120, 96, 80), roughness=0.3)
        self.paper = Material("paper", roughness=0.9, double_sided=True)

    # ------------------------------------------------------------------ the typewriter
    def _typewriter(self) -> None:
        at = m3.translate
        half = 3.2
        # the body: a side profile (depth, height) with a sloping key deck, pulled out sideways
        side = [(2.72, DESK_Y + 0.12), (2.74, -2.2), (2.62, -1.98), (2.2, -1.82), (1.6, -1.55), (0.95, -1.2), (0.3, -0.8), (0.02, -0.62),
                (-0.08, -0.42), (-0.1, -0.12), (-0.2, 0.06), (-0.42, 0.14), (-1.75, 0.14), (-1.95, 0.0), (-2.0, -0.3), (-2.0, DESK_Y + 0.12)]
        faces, edge = mesh.extrude(side, 2 * half, 0.07, 0.75)
        body = mesh.merge([faces, edge])
        # the profile's (depth, height, along) become (z, y, x), which turns it inside out: so turn the triangles round
        self.body = self.mk(mesh.MeshData(body.positions[:, ::-1] + [X0 - half, 0.0, 0.0], body.normals[:, ::-1], None,
                                          body.indices.reshape(-1, 3)[:, ::-1]))
        # chrome along the front and round the foot
        deck = [(0.06, -0.625), (0.3, -0.785), (0.95, -1.185), (1.6, -1.535), (2.2, -1.805), (2.5, -1.915)]                   # just proud of the key deck
        lines = []
        for s in (-1, 1):
            x = X0 + s * (half - 0.13)
            lines.append(mesh.sweep([(x, y + 0.012, z) for z, y in deck], 0.014, 6))
        z, y = deck[-1]
        lines.append(mesh.sweep([(X0 - half + 0.13, y + 0.012, z), (X0 + half - 0.13, y + 0.012, z)], 0.014, 6))
        lines.append(mesh.sweep([(X0 - half + 0.02, 0.05, -0.19), (X0 + half - 0.02, 0.05, -0.19)], 0.022, 8))      # along the hood's crest
        self.trim = self.mk(mesh.merge(lines))
        # the type basket: a dark arch in the hood, and the bars fanned out in it
        arch = [(-1.5, 0.0), (1.5, 0.0)] + [(1.5 * math.cos(a), 0.46 * math.sin(a)) for a in np.linspace(0, math.pi, 30)][1:-1]
        self.basket = self.mk(mesh.extrude(arch, 0.012)[0].transformed(at(X0, -0.555, -0.075)))
        rim = [(1.52 * math.cos(a), 0.48 * math.sin(a), 0.0) for a in np.linspace(0, math.pi, 34)]
        self.basket_rim = self.mk(mesh.sweep(rim, 0.024, 8).transformed(at(X0, -0.555, -0.06)))
        bars = []
        for a in np.linspace(math.radians(14), math.radians(166), 27):
            p, q = (0.34 * math.cos(a), 0.06 + 0.1 * math.sin(a), 0.05), (1.34 * math.cos(a), 0.39 * math.sin(a), 0.03)
            bars.append(mesh.sweep([p, q], 0.013, 5))
            bars.append(mesh.box(0.05, 0.05, 0.03).transformed(at(*q) @ m3.rotate_z(a * 0.5 - math.pi / 4)))
        self.bars = self.mk(mesh.merge(bars).transformed(at(X0, -0.555, -0.05)))
        self.bar_up = self.mk(mesh.merge([mesh.sweep([(0, 0, 0), (0, 1, 0)], 0.017, 6), mesh.box(0.075, 0.09, 0.05).transformed(at(0, 0.98, 0))]))
        # ribbon spools on the deck
        spool, wound = [], []
        for s in (-1, 1):
            c = at(X0 + s * 2.35, 0.14, -0.72)
            spool += [mesh.cylinder(0.4, 0.03, 36).transformed(c @ at(0, 0.02, 0)), mesh.cylinder(0.4, 0.03, 36).transformed(c @ at(0, 0.16, 0)),
                      mesh.cylinder(0.07, 0.1, 18).transformed(c @ at(0, 0.21, 0))]
            wound.append(mesh.cylinder(0.33, 0.12, 36).transformed(c @ at(0, 0.09, 0)))
        self.spools, self.wound = self.mk(mesh.merge(spool)), self.mk(mesh.merge(wound))
        # the carriage: rail, platen, knobs, the lever, and the ledge the tiles stand on
        roll = m3.rotate_z(math.pi / 2)
        self.rail = self.mk(mesh.merge([mesh.box(6.7, 0.1, 0.2).transformed(at(X0, 0.3, -1.3)), mesh.box(6.5, 0.05, 0.05).transformed(at(X0, 0.62, -0.62)),
                                        *(mesh.box(0.08, 0.5, 0.62).transformed(at(X0 + s * 3.2, 0.48, -1.0)) for s in (-1, 1))]))
        self.platen = self.mk(mesh.cylinder(0.25, 6.3, 36).transformed(at(X0, 0.5, -1.12) @ roll))
        knobs = [mesh.tube([(0.0, 0.2, 0.2), (0.03, 0.235, 0.235), (0.2, 0.235, 0.235), (0.23, 0.2, 0.2)], 28).transformed(
            at(X0 + s * 3.24 + (0.0 if s > 0 else -0.23), 0.5, -1.12) @ m3.rotate_z(-math.pi / 2) if s > 0 else
            at(X0 - 3.24, 0.5, -1.12) @ m3.rotate_z(math.pi / 2)) for s in (-1, 1)]
        self.knobs = self.mk(mesh.merge(knobs))
        lever = [(X0 - 3.22, 0.72, -0.95), (X0 - 3.3, 0.95, -0.85), (X0 - 3.36, 1.2, -0.7), (X0 - 3.34, 1.34, -0.55)]
        self.lever = self.mk(mesh.sweep(lever, [0.035, 0.035, 0.045, 0.055], 10))
        self.ledge = self.mk(mesh.box(6.36, 0.07, 0.34).transformed(at(X0, TILE_AT[0] - 0.035, TILE_AT[1] + 0.02)))
        # the sheet of paper, curling back over the platen
        w, rows = 5.6, 12
        pos, uv, idx = [], [], []
        for j in range(rows + 1):
            v = j / rows
            y = 0.62 + 1.98 * v
            z = -0.98 - 0.28 * v - 0.22 * v ** 3
            for k in range(2):
                pos.append((X0 + (k - 0.5) * w, y, z))
                uv.append((k, 1 - v))
        for j in range(rows):
            a = 2 * j
            idx += [a, a + 1, a + 3, a, a + 3, a + 2]
        self.sheet = self.mk(mesh.MeshData(pos, None, uv, idx))
        # the badge
        plate = font_data("bold").paint("ARCADIUM", 64, 14)
        h, wpx = plate.shape
        self.badge = self.mk(_quad(wpx / h * 0.15, 0.24).transformed(at(X0, -1.868, 2.42) @ m3.rotate_x(-1.2)))
        self.badge_mat = Material("badge", base_color=(255, 206, 120), roughness=0.4, alpha_mode="blend", casts_shadow=False,
                                  emissive=(255, 190, 100), emissive_strength=0.16,
                                  base_color_tex=self.tex(_rgba(np.full((h, wpx, 3), 255.0), plate), name="badge"))

    # ------------------------------------------------------------------ keys and tiles
    def _keys(self) -> None:
        r = KEY_R
        self.cap = self.mk(mesh.tube([(-0.05, r * 0.94, r * 0.94), (0.0, r * 0.95, r * 0.95), (0.012, r * 0.88, r * 0.88), (0.004, r * 0.45, r * 0.45),
                                      (0.0, 0.01, 0.01)], 32))
        self.ring = self.mk(mesh.torus(r * 0.98, 0.034, 36, 12))
        self.focus = self.mk(mesh.torus(r * 1.2, 0.022, 40, 8).transformed(m3.translate(0, 0.01, 0)))
        self.focus_mat = Material("focus", base_color=(0, 0, 0), emissive=theme.FOCUS[:3], emissive_strength=1.5, casts_shadow=False)
        self.stem = self.mk(mesh.cylinder(0.05, 0.5, 10).transformed(m3.translate(0, -0.28, 0)))
        size = r * 1.62
        self.key_type = {ch: self.mk(_quad(size, size, glyph_uv(ch)).transformed(m3.translate(0, 0.016, 0) @ m3.rotate_x(-math.pi / 2)))
                         for ch in LETTERS}
        self.tile_type = {ch: self.mk(_quad(1.0, 1.0, glyph_uv(ch))) for ch in LETTERS}
        tick = stroke([(-0.075, 0.005), (-0.02, -0.055), (0.085, 0.065)], 0.036, 0.036, curve=False)
        self.tick = self.mk(mesh.merge(mesh.extrude(tick, 0.014, 0.004)).transformed(m3.rotate_x(-math.pi / 2)))
        self.pip = self.mk(mesh.merge([mesh.cylinder(0.105, 0.024, 22)]))
        self.strike = self.mk(mesh.box(r * 1.75, 0.016, 0.04).transformed(m3.translate(0, 0.02, 0) @ m3.rotate_y(math.pi / 4)))
        self.strike_mat = Material("strike", base_color=(214, 66, 70), roughness=0.4)
        self.pip_mat = Material("pip", base_color=(250, 250, 244), roughness=0.3)
        self.tick_mat = Material("tick", base_color=(24, 128, 82), roughness=0.4)
        # the hint key
        bar = mesh.extrude(rrect(-1.45, -0.2, 2.9, 0.4, 0.17, 8), 0.11, 0.03)
        self.bar = self.mk(mesh.merge(bar).transformed(m3.rotate_x(-math.pi / 2) @ m3.translate(0, 0, -0.06)))
        self.bar_ring = self.mk(mesh.sweep([(x, 0.0, y) for x, y in rrect(-1.475, -0.225, 2.95, 0.45, 0.19, 8)], 0.026, 8, closed=True))
        self.bar_focus = self.mk(mesh.sweep([(x, 0.01, y) for x, y in rrect(-1.55, -0.3, 3.1, 0.6, 0.26, 8)], 0.022, 8, closed=True))
        text = font_data("bold").paint("HINT", 72, 10)
        h, w = text.shape
        self.hint_type = self.mk(_quad(w / h * 0.36, 0.36).transformed(m3.translate(0.06, 0.055, 0) @ m3.rotate_x(-math.pi / 2)))
        self.hint_mat = Material("hint_type", base_color=(92, 40, 20), alpha_mode="blend", casts_shadow=False, roughness=0.5,
                                 base_color_tex=self.tex(_rgba(np.full((h, w, 3), 255.0), text), name="hint"))
        bulb = _bulb()
        self.bulb = self.mk(_quad(0.34, 0.34).transformed(m3.translate(-0.62, 0.055, 0) @ m3.rotate_x(-math.pi / 2)))
        self.bulb_mat = Material("bulb", base_color=(92, 40, 20), alpha_mode="blend", casts_shadow=False, roughness=0.5,
                                 base_color_tex=self.tex(bulb, name="bulb"))
        self.lit = Material("pip_lit", base_color=(255, 250, 226), emissive=(255, 236, 180), emissive_strength=1.2, roughness=0.3)
        self.resting = Material("pip_resting", base_color=(206, 168, 112), roughness=0.3)     # a hint is there, but not just now

    def _tile(self, w: float, h: float):
        """The body of a tile, one mesh per size."""
        key = (round(w, 3), round(h, 3))
        if key not in self.tiles:
            faces, edge = mesh.extrude(rrect(-w / 2, 0, w, h, 0.07), 0.15, 0.022)
            uv = faces.uvs * 0.8 + 0.1
            body = mesh.merge([mesh.MeshData(faces.positions, faces.normals, uv, faces.indices, faces.tangents), edge])
            bar = mesh.merge(mesh.extrude(rrect(-w * 0.36, 0.07, w * 0.72, 0.055, 0.027), 0.012, 0.004))
            back = mesh.merge([bar, mesh.merge(mesh.extrude(star(0, h * 0.56, w * 0.17, 0.46), 0.012, 0.004))])
            self.tiles[key] = tuple(self.mk(d.transformed(m3.translate(0, 0, z))) for d, z in ((body, -0.075), (bar, 0.075), (back, 0.075)))
        return self.tiles[key]

    # ------------------------------------------------------------------ the room
    def _study(self) -> None:
        self.top = self.mk(mesh.plane(56.0, 12.0, 1, uv_scale=1.0))
        z = -17.0
        k = (CAM_DIST - z) / CAM_DIST
        w, h = 12.8 * k * 1.12, 7.2 * k * 1.12
        cy = 4.5 + (0.0 - 4.5) * k
        # wider and taller screens see more of the room: the picture again, mirrored, on each side and above
        sides = [_quad(w, h, (1.0, 1.0 - v, 0.0, float(v)) if u else (0.0, 1.0 - v, 1.0, float(v))).transformed(m3.translate(u * w, cy + (1 - v) * h, z))
                 for u in (-1, 0, 1) for v in (0, 1)]
        self.wall = self.mk(mesh.merge(sides))
        img = self.tex(study_picture(), name="study")
        self.wall_mat = Material("study", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_tex=img, emissive_strength=1.05, roughness=1.0,
                                 casts_shadow=False)
        x, z = LAMP
        at = m3.translate(x, DESK_Y, z)
        base = [(0.0, 0.62, 0.62), (0.08, 0.62, 0.62), (0.14, 0.5, 0.5), (0.2, 0.12, 0.12), (2.4, 0.08, 0.08), (2.5, 0.2, 0.2), (2.9, 0.42, 0.42),
                (3.3, 0.3, 0.3), (3.5, 0.08, 0.08), (4.1, 0.07, 0.07)]
        self.lamp = self.mk(mesh.tube(base, 36).transformed(at))
        self.shade = self.mk(mesh.tube([(3.75, 1.2, 1.2), (5.35, 0.74, 0.74)], 64, caps=False).transformed(at))
        # light through linen: brightest round the bulb, on the side towards you, with the weave and the pleats showing
        v, u = np.mgrid[0:256, 0:512].astype(np.float32)
        v, u = v / 256, u / 512
        near = np.clip(np.cos((u - 0.75) * math.tau), 0, 1)
        glow = (0.16 + 0.95 * np.exp(-((v - 0.42) / 0.3) ** 2) * (0.35 + 0.65 * near ** 1.5)) * (0.94 + 0.06 * np.sin(u * math.tau * 48))
        glow = np.clip(glow, 0, 1)[..., None] * np.array((255, 206, 138), np.float32)
        glow[(v < 0.035) | (v > 0.965)] = (120, 70, 36)
        self.shade_mat = Material("shade", base_color=(120, 84, 56), roughness=0.9, double_sided=True, emissive=(255, 255, 255), emissive_strength=1.5,
                                  emissive_tex=self.tex(_rgba(glow), name="shade"))

    # ------------------------------------------------------------------ drawing
    def lights(self) -> list:
        return [PointLight((LAMP[0] - 0.4, DESK_Y + 4.4, LAMP[1] + 1.8), (255, 196, 128), 7.0, 7.5)]

    def draw_room(self, r) -> None:
        r.draw(self.wall, self.wall_mat)
        r.draw(self.top, self.desk_mat, m3.translate(0, DESK_Y, 1.2))
        r.draw(self.lamp, self.brass)
        r.draw(self.shade, self.shade_mat)

    def card(self, title: str, letters: int):
        """The paper for a kind of word and a length, printed once."""
        key = (title, letters)
        if key not in self.cards:
            self.cards[key] = Material("sheet", base_color_tex=self.tex(card_picture(title, letters), name="card"), roughness=0.9, double_sided=True)
        return self.cards[key]

    def sheet_for(self, title: str, letters: int) -> Material:
        """A sheet of paper of your own (release its ``base_color_tex``); printing it needs no OpenGL."""
        return Material("sheet", base_color_tex=textures.Later(self.ctx, card_picture(title, letters), bleed=False, name="card"),
                        roughness=0.9, double_sided=True)

    def draw_machine(self, r, title: str, letters: int, sheet: Material | None = None, *, slide: float = 0.0, papers=None,
                     bars=()) -> None:
        """The typewriter, with the paper for a kind of word in it (or ``sheet``).

        ``slide`` moves the carriage along, and its lever swings with it. ``papers`` are the sheets to draw instead of the
        one: (material, how far up from its place). ``bars`` are the letters on their way to the paper: (letter, 0..1)."""
        for part, mat in ((self.body, self.enamel), (self.trim, self.chrome), (self.basket, self.black), (self.basket_rim, self.chrome),
                          (self.bars, self.chrome), (self.spools, self.black), (self.wound, self.ribbon), (self.badge, self.badge_mat)):
            r.draw(part, mat)
        along = m3.translate(slide, 0.0, 0.0)
        for part, mat in ((self.rail, self.enamel2), (self.platen, self.rubber), (self.knobs, self.black), (self.ledge, self.walnut)):
            r.draw(part, mat, along)
        x, y, z = X0 - 3.22, 0.72, -0.95                       # where the lever is hinged
        r.draw(self.lever, self.chrome, along @ m3.translate(x, y, z) @ m3.rotate_y(-2.2 * abs(slide)) @ m3.translate(-x, -y, -z))
        for mat, up in papers if papers is not None else ((sheet or self.card(title, letters), 0.0),):
            r.draw(self.sheet, mat, along @ m3.translate(0.0, up, 0.0))
        for ch, up in bars:
            foot, head = type_bar(ch, up)
            r.draw(self.bar_up, self.chrome, between(foot, head))

    def draw_keys(self, r, states: dict, press: dict | None = None, hints: int = 2, hint_down: float = 0.0, *, live: bool = True,
                  back: float = 0.0, shake: dict | None = None, over: str | None = None, focus: str | None = None, glow: float = 1.0) -> None:
        """The keyboard. ``states``: "ok" or "bad" for letters that have been guessed; ``press``: 0..1 for a key on its way
        down; ``shake``: a key knocked sideways (in units). ``over`` is the key under the pointer and ``focus`` the one
        chosen with the arrows (a letter, or "hint"): each gets a ring of light, ``glow`` bright round the chosen one. ``live`` is off while the
        hint key can't be used: its lamps go out then too, and only show how many hints are left. ``back`` goes from 1 to 0 as a lamp comes back on."""
        press, shake = press or {}, shake or {}
        keys = []
        for ch, at in key_spots().items():
            state = states.get(ch, "")
            down = max({"bad": SINK, "ok": 0.03}.get(state, 0.0), 0.16 * press.get(ch, 0.0)) - (0.05 if ch == over and not state else 0.0)
            keys.append((ch, state, m3.translate(*at) @ m3.rotate_x(TILT) @ m3.translate(shake.get(ch, 0.0), -down, 0)))
            if ch == focus or (ch == over and not state):
                k = glow if ch == focus else 0.6
                r.draw(self.focus, self.focus_mat, keys[-1][2], tint=(k, k, k, 1.0))
        self._draw_keys(r, keys)
        y, z = BAR_AT
        m = m3.translate(X0, y, z) @ m3.rotate_x(TILT) @ m3.translate(0, -0.12 * hint_down + (0.03 if over == "hint" and live else 0.0), 0)
        if focus == "hint" or (over == "hint" and live):
            k = glow if focus == "hint" else 0.6
            r.draw(self.bar_focus, self.focus_mat, m, tint=(k, k, k, 1.0))
        r.draw(self.bar, self.amber if hints and live else self.dim, m)
        r.draw(self.bar_ring, self.chrome, m)
        r.draw(self.hint_type, self.hint_mat, m)
        r.draw(self.bulb, self.bulb_mat, m)
        for i in range(2):
            size = 0.8 + (0.5 * math.sin(math.pi * back) if i == hints - 1 else 0.0)
            r.draw(self.pip, self.dim if i >= hints else self.lit if live else self.resting, m @ m3.translate(0.66 + 0.26 * i, 0.05, 0) @ m3.scale(size))

    def draw_key(self, r, ch: str, state: str, m) -> None:
        """One key by itself, its top at ``m``."""
        self._draw_keys(r, [(ch, state, m)])

    def _draw_keys(self, r, keys) -> None:
        mats = [m for _ch, _st, m in keys]
        r.draw_instanced(self.cap, self.key_mat, mats, [_tint({"ok": GREEN, "bad": SOOT}.get(st, IVORY)) for _ch, st, _m in keys])
        r.draw_instanced(self.ring, self.ring_mat, mats,
                         [_tint({"ok": (190, 236, 196), "bad": (96, 90, 98)}.get(st, (226, 224, 226))) for _ch, st, _m in keys])
        r.draw_instanced(self.stem, self.black, mats)
        for ch, st, m in keys:
            r.draw(self.key_type[ch], self.type_mat, m, tint=_tint({"ok": (255, 255, 255), "bad": FADED}.get(st, INK)))
        ticks = [m @ m3.translate(KEY_R * 0.78, 0.045, -KEY_R * 0.78) for _ch, st, m in keys if st == "ok"]
        strikes = [m for _ch, st, m in keys if st == "bad"]
        if ticks:
            r.draw_instanced(self.pip, self.pip_mat, ticks)
            r.draw_instanced(self.tick, self.tick_mat, [m @ m3.translate(0, 0.01, 0) for m in ticks])
        if strikes:
            r.draw_instanced(self.strike, self.strike_mat, strikes)

    def draw_tiles(self, r, word: str, turned) -> None:
        """The word on the carriage. ``turned``: 0 for each letter still hidden, 1 once it faces you, between while it turns."""
        w, h, xs = tile_layout(len(word))
        for ch, x, k in zip(word.upper(), xs, turned, strict=True):
            self.draw_tile(r, ch, x, w, h, k)

    def draw_tile(self, r, ch: str, x: float, w: float, h: float, k: float, missed: bool = False, size: float = 1.0, *,
                  lift: float = 0.0, lean: float = 0.0) -> None:
        """One tile on the carriage at ``x``, turned ``k`` of the way to its letter. A ``missed`` letter was never found:
        its bar is red and broken, and its ink is red too. ``lift`` raises it off the ledge and ``lean`` tips it sideways."""
        body, bar, back = self._tile(w, h)
        hop = 0.16 * math.sin(math.pi * min(1.0, max(0.0, k)))
        m = m3.translate(x, TILE_AT[0] + hop + lift, TILE_AT[1]) @ m3.rotate_x(-0.06) @ m3.rotate_y(math.pi * (1 - k))
        if lean:
            m = m @ m3.rotate_z(lean)
        if size != 1.0:
            m = m @ m3.scale(size)
        shown = k > 0.5
        r.draw(body, self.maple if shown else self.walnut, m)
        if not shown:
            r.draw(back, self.gilt, m @ m3.rotate_y(math.pi))
            return
        if missed:
            for s in (-1, 0, 1):
                r.draw(bar, self.strike_mat, m @ m3.translate(s * w * 0.27, 0, 0) @ m3.scale(0.24, 1, 1))
        else:
            r.draw(bar, self.tick_mat, m)
        k = letter_size(ch, w, h)
        r.draw(self.tile_type[ch], self.type_mat, m @ m3.translate(0, h * 0.56, 0.0765) @ m3.scale(k, k, 1),
               tint=_tint(MISSED if missed else INK))

    def release(self) -> None:
        for o in self.owned:
            o.release()
        self.owned.clear()
        self.cards.clear()
        self.tiles.clear()


def type_bar(ch: str, up: float):
    """The two ends of a letter's type bar: at rest in the basket (``up`` 0) or against the paper (1)."""
    k = (key_spots()[ch][0] - X0) / PITCH / 4.5                 # -1 for the leftmost key .. 1 for the rightmost
    a = math.pi / 2 - k * math.radians(76)
    foot = np.array([0.34 * math.cos(a), 0.06 + 0.1 * math.sin(a), 0.05])
    rest = np.array([1.34 * math.cos(a), 0.39 * math.sin(a), 0.03]) - foot
    hit = np.array([0.08 * math.cos(a), 1.08, -0.2]) - foot
    d = rest + (hit - rest) * up + np.array([0.0, 0.0, 0.55 * math.sin(math.pi * up)])        # it swings out towards you on the way
    long = np.linalg.norm(rest) + (np.linalg.norm(hit) - np.linalg.norm(rest)) * up
    at = np.array([X0, -0.555, -0.05])
    return at + foot, at + foot + d / np.linalg.norm(d) * long


def _tint(c) -> tuple:
    return (srgb_to_linear(c[0]), srgb_to_linear(c[1]), srgb_to_linear(c[2]), 1.0)


def _quad(w: float, h: float, uv=(0.0, 0.0, 1.0, 1.0)) -> mesh.MeshData:
    """An upright picture about its middle, facing +z."""
    u0, v0, u1, v1 = uv
    return mesh.MeshData([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)], [(0, 0, 1)] * 4,
                         [(u0, v1), (u1, v1), (u1, v0), (u0, v0)], [0, 1, 2, 0, 2, 3])


def _bulb(n: int = 128) -> np.ndarray:
    """A light bulb, for the hint key."""
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n - 0.5
    glass = np.hypot(x, y + 0.1) - 0.3
    neck = np.maximum(np.abs(x) - 0.14, np.abs(y - 0.2) - 0.06)
    d = np.minimum(glass, neck)
    for k in range(2):
        d = np.minimum(d, np.maximum(np.abs(x) - (0.13 - 0.04 * k), np.abs(y - 0.31 - 0.085 * k) - 0.025))
    return _rgba(np.full((n, n, 3), 255.0), np.clip(0.5 - d * n, 0, 1))
