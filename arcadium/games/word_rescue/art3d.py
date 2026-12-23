"""Word Rescue's stage for the engine: the camera, the room's light and the pop-up book on the desk.

The world is laid out on the classic window: at depth z = 0 one unit is 100 of its pixels, x to the right and y up from
the middle of the picture. The camera is level, like the front row of a toy theatre, but sits higher than the
picture's middle with its lens shifted down: you look down onto the desk while everything upright stays upright, and
the plane of the explorer maps straight onto the screen.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import environment, mesh, textures
from ...engine import math3d as m3
from ...engine.material import Material
from ...engine.renderer3d import Camera, PointLight
from . import paper3d, places3d
from .places3d import BACK, FRONT, HALF, TALL

VIEW_W, VIEW_H = 12.8, 7.2         # what the camera shows at z = 0
CAM_DIST, CAM_Y = 14.0, 4.5
DESK_Y = -3.05                     # the desk's top
BOOK = (-3.72, -2.62)              # the middle of the page's floor: x, and the height of its paper
KEY = (-0.5, 0.78, 0.62)           # towards the desk lamp, the main light


def camera(aspect: float = 16 / 9, close: float = 1.0, about=(0.0, 0.0)) -> Camera:
    """The view. A screen narrower than 16:9 sees the whole width with more above and below it. ``close`` is how many
    times nearer it comes to the point ``about`` of the explorer's plane, which stays where it is on the screen."""
    half = max(VIEW_H / 2, VIEW_W / 2 / aspect)
    away = 1.0 - close
    return Camera(position=(0.0, CAM_Y, CAM_DIST), target=(0.0, CAM_Y, 0.0), fov=math.degrees(2 * math.atan(half / CAM_DIST / close)),
                  near=4.0, far=60.0, shift=(-about[0] / (half * aspect) * away, -CAM_Y / half * close - about[1] / half * away))


def project(x: float, y: float, z: float) -> tuple[float, float]:
    """A point of the world in the classic window's pixels."""
    k = CAM_DIST / (CAM_DIST - z)
    return 640.0 + 100.0 * x * k, 360.0 - 100.0 * (CAM_Y + (y - CAM_Y) * k)


def unproject(px: float, py: float, z: float) -> tuple[float, float]:
    """Where a pixel of the classic window lies at depth ``z``: (x, y)."""
    k = (CAM_DIST - z) / CAM_DIST
    return (px - 640.0) / 100.0 * k, CAM_Y + ((360.0 - py) / 100.0 - CAM_Y) * k


# ---------------------------------------------------------------------------- the room's light
def room(ctx, size=(512, 256), samples: int = 64):
    """The study at dusk, painted as light: a tall window, the desk lamp and its spill, warm wood all round. It lights
    everything softly and shows in the balloons, the chrome and the keys."""
    w, h = size
    d = environment.equirect_dirs(w, h).reshape(h, w, 3).astype(np.float32)
    x, y, z = d[..., 0], d[..., 1], d[..., 2]
    up = np.clip(y * 0.5 + 0.5, 0, 1)[..., None]
    img = np.array([0.085, 0.05, 0.036], np.float32) * (1 - up) + np.array([0.15, 0.145, 0.19], np.float32) * up

    def pane(toward, right, half_w, half_h, colour, edge=0.03):
        """A bright rectangle at one unit's distance."""
        f = np.array(toward, np.float32) / np.linalg.norm(toward)
        r = np.array(right, np.float32) / np.linalg.norm(right)
        u = np.cross(r, f)
        depth = np.maximum(d @ f, 1e-3)
        a, b = (d @ r) / depth, (d @ u) / depth
        k = np.clip((half_w - np.abs(a)) / edge, 0, 1) * np.clip((half_h - np.abs(b)) / edge, 0, 1) * (d @ f > 0)
        return k[..., None] * np.array(colour, np.float32)

    # the window, four panes over the reader's right shoulder; a skylight behind; the lamp's shade, up on the left
    for i in (-1, 1):
        for j in (-1, 1):
            f = np.array([0.72, 0.36 + 0.2 * j, 0.72]) + 0.15 * i * np.array([0.7, 0, -0.7])
            img = img + pane(f, (0.7, 0, -0.7), 0.13, 0.17, (2.6, 3.3, 5.0))
    img = img + pane((-0.62, 0.62, 0.52), (0.64, 0, 0.77), 0.36, 0.2, (9.5, 6.4, 3.6), 0.1)
    img = img + pane((-0.3, 1.0, 0.12), (1, 0, 0.0), 0.35, 0.3, (1.5, 1.3, 1.15), 0.7)               # lamplight on the ceiling
    img = img + pane((0.1, 0.3, -1.0), (-1, 0, 0), 0.6, 0.3, (0.55, 0.42, 0.5), 0.3)
    img = img * np.where(np.abs(np.sin(np.arctan2(x, z) * 9)) > 0.12, 1.0, 0.85)[..., None]      # shelves, just barely
    env = environment.Environment.from_hdr(ctx, img, sun=KEY, sun_intensity=1.0, samples=samples)
    env.sun_disc = False
    return env


def light(env, place, level: float = 1.0) -> None:
    """Set the desk lamp for a page: its colour and strength."""
    from ...engine.material import srgb_to_linear

    k = 5.2 * place.power * level
    env.sun_color = tuple(srgb_to_linear(c) * k for c in place.lamp)
    env.intensity = 0.9 + 0.6 * place.power


# ---------------------------------------------------------------------------- the book
class Book:
    """The pop-up book, open at a page: the back page stands, the floor lies in front of it, and the layers stand up
    between them."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.pages: dict = {}
        self.fibre = textures.Later(ctx, paper3d.fibre_normals(), srgb=False, repeat=True, bleed=False, name="fibre")
        mk = lambda data: mesh.Mesh(ctx, data)  # noqa: E731
        deep = FRONT - BACK
        # the page boards, with the picture on their faces
        self.back = mk(_sheet(2 * HALF, TALL))
        self.floor = mk(_sheet(2 * HALF, deep).transformed(m3.rotate_x(-math.pi / 2)))
        # the paper block under and behind them, and the cloth cover
        block = [mesh.box(2 * HALF + 0.0, 0.2, deep, 1.0).transformed(m3.translate(0, -0.115, (FRONT + BACK) / 2)),
                 mesh.box(2 * HALF, TALL - 0.03, 0.16, 1.0).transformed(m3.translate(0, TALL / 2 - 0.02, BACK - 0.1))]
        self.block = mk(mesh.merge(block))
        cover = [_board(2 * HALF + 0.3, deep + 0.36, 0.07).transformed(m3.translate(0, -0.29, (FRONT + BACK) / 2 + 0.02) @ m3.rotate_x(-math.pi / 2)),
                 _board(2 * HALF + 0.3, TALL + 0.32, 0.07).transformed(m3.translate(0, TALL / 2 - 0.06, BACK - 0.26))]
        self.cover = mk(mesh.merge(cover))
        self.block_mat = Material("pages", base_color=(236, 226, 204), roughness=0.9)
        self.cloth = Material("cover", base_color=(150, 44, 52), roughness=0.75, normal_tex=self.fibre, normal_scale=1.4)

    def load(self, page: places3d.Page) -> None:
        """Put a cut page in the book. Nothing goes to the GPU until it is drawn, or uploaded with ``parts``."""
        name = page.place.name
        if name in self.pages:
            return
        kw = dict(bleed=False)
        ink = textures.Later(self.ctx, page.picture, name=name, **kw)
        paper = dict(roughness=0.86, normal_tex=self.fibre, normal_scale=0.8)
        back = textures.Later(self.ctx, page.back, name=name + "_back", **kw)
        self.pages[name] = dict(
            page=page, ink=ink,
            mat=Material("paper", base_color_tex=ink, **paper),
            lit=Material("paper_lit", base_color_tex=ink, emissive=(255, 255, 255), emissive_tex=ink, emissive_strength=0.9, **paper),
            back=Material("back", base_color_tex=back, **paper),
            leaf=Material("leaf", base_color_tex=back, emissive=(255, 255, 255), emissive_tex=back, **paper),   # on its way over
            floor=Material("floor", base_color_tex=textures.Later(self.ctx, page.floor, name=name + "_floor", **kw), **paper),
            layers=[(layer, mesh.Mesh(self.ctx, layer.data) if layer.data else None, mesh.Mesh(self.ctx, layer.glow) if layer.glow else None)
                    for layer in page.layers])

    def lights(self, name: str) -> list:
        return [PointLight((BOOK[0] + x, BOOK[1] + y, z), col, power, reach)
                for x, y, z, col, power, reach in self.pages[name]["page"].place.glow]

    def shine(self, name: str, k: float) -> None:
        """How bright a page's own flames, lamps and stars are (1 as printed)."""
        self.pages[name]["lit"].emissive_strength = 0.9 * k

    def parts(self, name: str) -> list:
        """Everything of a page (and of the book) that can go to the GPU ahead of time."""
        p = self.pages[name]
        out = [self.fibre, self.back, self.floor, self.block, self.cover, p["ink"], p["back"].base_color_tex, p["floor"].base_color_tex]
        return out + [m for _layer, a, b in p["layers"] for m in (a, b) if m is not None]

    def draw(self, r, name: str, up: float = 1.0, turning=None, stir=None) -> None:
        """Draw the book open at a place; ``up`` folds its layers flat (0) or stands them up (1), one after another.

        ``turning`` is (the place before, how far 0..1) while a leaf is on its way over: it swings up from the floor
        with the last floor on its top and the next back page underneath, and leaves the next floor lying there.
        ``stir(layer's name)`` gives a layer a movement of its own: a matrix about the middle of its foot, or None.
        """
        p = self.pages[name]
        at = m3.translate(*BOOK, 0.0)
        r.draw(self.cover, self.cloth, at)
        r.draw(self.block, self.block_mat, at)
        r.draw(self.floor, p["floor"], at @ m3.translate(0, 0, FRONT))
        upright = at @ m3.translate(0, 0, BACK)
        if turning is None:
            r.draw(self.back, p["back"], upright)
        else:
            before, k = turning
            old, a, deep = self.pages[before], k * math.pi / 2, FRONT - BACK
            r.draw(self.back, old["back"], upright)
            self._hung(r, old, upright, 0.0)
            hinge = at @ m3.translate(0, 0.012, BACK + 0.012 + 0.06 * math.sin(math.pi * k))
            long = 1.0 + (TALL / deep - 1.0) * k                 # a leaf reaches the floor's edge, then the back page's top
            r.draw(self.floor, old["floor"], hinge @ m3.rotate_x(-a) @ m3.scale(1, 1, long) @ m3.translate(0, 0.004, deep))
            upright = hinge @ m3.rotate_x(math.pi / 2 - a) @ m3.scale(1, long * deep / TALL, 1)
            p["leaf"].emissive_strength = 0.3 * math.sin(math.pi * k)     # the lamp shines through a raised leaf
            r.draw(self.back, p["leaf"], upright)
        self._hung(r, p, upright, up, stir)
        standing = [q for q in p["layers"] if not q[0].hung]
        for i, (layer, plain, lit) in enumerate(standing):
            k = _stand(up, i, len(standing))
            if k < 0.02:
                continue
            m = at @ m3.translate(0, 0.004, layer.z)
            if k != 1.0:
                m = m @ m3.rotate_x(-(1 - k) * 1.1) @ m3.scale(1, k, 1)
            own = stir(layer.name) if stir is not None else None
            self._layer(r, p, plain, lit, m if own is None else m @ own)

    def _hung(self, r, p, upright, up: float, stir=None) -> None:
        """What hangs in front of a back page: pressed flat against it when the page is folded."""
        k = max(0.04, min(1.0, up))
        for layer, plain, lit in p["layers"]:
            if layer.hung:
                own = stir(layer.name) if stir is not None else None
                m = upright @ m3.translate(0, 0.004, 0.004 + (layer.z - BACK - 0.004) * k) @ m3.scale(1, 1, k)
                self._layer(r, p, plain, lit, m if own is None else m @ own)

    @staticmethod
    def _layer(r, p, plain, lit, m) -> None:
        if plain is not None:
            r.draw(plain, p["mat"], m)
        if lit is not None:
            r.draw(lit, p["lit"], m)

    def release(self) -> None:
        for m in (self.back, self.floor, self.block, self.cover):
            m.release()
        for p in self.pages.values():
            p["ink"].release()
            for k in ("back", "floor"):
                p[k].base_color_tex.release()
            for _layer, a, b in p["layers"]:
                for m in (a, b):
                    if m is not None:
                        m.release()
        self.fibre.release()
        self.pages.clear()


def _stand(up: float, i: int, n: int) -> float:
    """How far layer ``i`` of ``n`` stands as the page opens: from the back forward, each springing up a little past
    straight and settling."""
    if up >= 1.0:
        return 1.0
    late = 0.45 * i / max(1, n - 1)
    u = max(0.0, min(1.0, (up - late) / 0.55)) - 1.0
    return max(0.0, 1.0 + 2.2 * u ** 3 + 1.2 * u * u)


def _sheet(w: float, h: float) -> mesh.MeshData:
    """An upright picture: its foot along the x axis, the picture's top row at the top."""
    return mesh.MeshData([(-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, h, 0), (-w / 2, h, 0)], [(0, 0, 1)] * 4,
                         [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3])


def _board(w: float, h: float, thick: float, r: float = 0.09) -> mesh.MeshData:
    faces, edge = mesh.extrude(paper3d.rrect(-w / 2, -h / 2, w, h, r), thick, 0.02)
    uv = faces.uvs * np.array([w, h], np.float32) * 0.5
    return mesh.merge([mesh.MeshData(faces.positions, faces.normals, uv, faces.indices, faces.tangents), edge])
