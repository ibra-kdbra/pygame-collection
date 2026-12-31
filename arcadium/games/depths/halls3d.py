"""One of the game's floors, stood up in stone.

``Kit`` makes the pieces and surfaces of the realms once and keeps them. ``Halls`` stands a floor up out of them, and keeps up
with what you know of it: a tile is drawn only once you have seen it, a wall only on the sides that you have seen, and one that
turns out to have a floor behind it goes down into the ground, so that it hides nothing. ``Sight`` is the light in which you see
all that: the picture of what is lit now and of what is only remembered.

Which stones, which urns: all of it comes from the floor's own tiles, so a floor always looks the same and the game's own
chance is never touched.
"""

from __future__ import annotations

import math
import zlib

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.material import Material
from . import cast3d, props3d
from . import stone3d as st
from .art3d import Realm, lin
from .dungeon import DOWN, UP, WALL, H, W
from .stone3d import HALF, HIGH, LOW, TILE

F32 = np.float32
SIDES = ((0, 1), (1, 0), (0, -1), (-1, 0))          # south, east, north, west: (x, y) of the game, and the way a wall there faces
NEAR = 0.17                    # how far behind its face a wall stops the light
SINK = HIGH - LOW              # how far down a wall goes that would hide a floor
SLACK = 1.5                    # tiles more than asked for are made ready to draw, so that it holds for a few steps

# ---------------------------------------------------------------------------- pieces and surfaces
PIECES = {                                                       # name -> (how many different ones, maker)
    "flags": (8, st.flags), "sunk": (8, lambda s: st.flags(s, 0.80, 0.010, -0.050, tilt=0.004, dry=0.16)), "basket": (3, st.basket), "crust": (8, lambda s: st.crust(s, 4 + s % 3, 0.026 + 0.012 * (s % 2))),
    "under": (1, lambda s: st.under()), "drifts": (5, lambda s: st.drifts(s, 0.03)), "water": (1, lambda s: st.water()),
    "ashlar": (6, st.ashlar), "brickwork": (4, st.brickwork), "organ": (5, st.organ),
    "growth": (5, st.growth), "growth_thick": (5, lambda s: st.growth(s, 0.12, 0.08)),
    "coping": (5, st.coping), "corner": (3, st.corner), "cut": (4, st.cut), "spires": (4, st.spires),
    "pillar": (3, st.pillar), "pillar_square": (3, lambda s: st.pillar(s, square=True)), "stand": (3, st.stand),
    "well": (1, st.well), "landing": (1, st.landing), "climb": (1, st.climb),
    "shaft": (1, lambda s: st.shaft()), "block": (1, lambda s: st.block()), "drum": (1, lambda s: st.drum()),
}


class Kit:
    """Pieces and surfaces, made when first asked for and kept. Without a context the pieces are plain data.

    Two threads may ask at once, as the next floor is built while this one is played: whoever is done first has made it."""

    def __init__(self, ctx=None):
        self.ctx = ctx
        self._pieces: dict = {}
        self._props: dict = {}
        self._pictures: dict = {}
        self._surfaces: dict = {}
        self.stop = Material("stand-in", shadow_only=True)

    def _up(self, data):
        return data if self.ctx is None else mesh.Mesh(self.ctx, data)

    def piece(self, name: str, pick: int = 0):
        count, make = PIECES[name]
        key = (name, pick % count)
        if key not in self._pieces:
            return self._pieces.setdefault(key, self._up(make(zlib.crc32(name.encode()) % 997 + 31 * key[1])))
        return self._pieces[key]

    def prop(self, name: str, pick: int = 0) -> list:
        count, make = props3d.ALL[name]
        key = (name, pick % count)
        if key not in self._props:
            return self._props.setdefault(key, [(s, self._up(d)) for s, d in make(zlib.crc32(name.encode()) % 997 + 31 * key[1])])
        return self._props[key]

    def thing(self, name, make) -> list:
        """Any other model of (surface, mesh) pairs, kept under a name."""
        if name not in self._props:
            return self._props.setdefault(name, [(s, self._up(d)) for s, d in make()])
        return self._props[name]

    def picture(self, name: str) -> list:
        """A surface's pictures: colour, normals and (for some) roughness."""
        if name not in self._pictures:
            made = {"stone": st.sandstone, "clay": st.brick, "basalt": st.basalt, "rock": st.rock, "moss": st.moss, "wood": st.wood, "cloth": st.cloth}[name]()
            return self._pictures.setdefault(name, [None if self.ctx is None else textures.Later(self.ctx, img, repeat=True, bleed=False, srgb=i == 0, name=f"{name}{i}") for i, img in enumerate(made)])
        return self._pictures[name]

    def _single(self, name: str, make, repeat: bool, srgb: bool):
        key = "one " + name
        if key not in self._pictures:
            return self._pictures.setdefault(key, [None if self.ctx is None else textures.Later(self.ctx, make(), repeat=repeat, bleed=False, srgb=srgb, name=name)])[0]
        return self._pictures[key][0]

    def surface(self, name: str, realm: Realm | None = None) -> Material:
        colour = realm.colours.get(name) if realm is not None else None
        key = (name, colour)
        if key not in self._surfaces:
            return self._surfaces.setdefault(key, self._make(name, colour))
        return self._surfaces[key]

    def _make(self, name: str, colour) -> Material:
        def of(picture, default, rough=0.86, **kw):
            p = self.picture(picture)
            return Material(name, base_color=colour or default, roughness=rough, base_color_tex=p[0], normal_tex=p[1], metal_rough_tex=p[2] if len(p) > 2 else None, ground_light=1.0, **kw)

        def plain(default, rough=0.7, **kw):
            return Material(name, base_color=colour or default, roughness=rough, ground_light=1.0, **kw)

        if name in cast3d.SKINS:
            kw = {"ground_light": 1.0, **cast3d.SKINS[name]}
            if kw.pop("molten", False):
                kw |= {"emissive_tex": self._single("embers", st.embers, True, True)}
            return of(kw.pop("picture"), kw.pop("base_color"), kw.pop("roughness"), **{k: v for k, v in kw.items() if k != "ground_light"}) if "picture" in kw else Material(name, **kw)
        if name == "felt":                                           # someone you do not see, but know to be there
            return Material(name, base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=0.10, rim=(255, 255, 255), rim_strength=0.9, rim_power=1.6, alpha_mode="add", casts_shadow=False)
        if name == "water":
            return Material(name, base_color=(16, 58, 62), metallic=0.0, roughness=0.10, alpha=0.66, alpha_mode="blend", normal_tex=self._single("ripples", st.ripples, True, False), normal_scale=1.0,
                            planar_reflection=0.9, casts_shadow=False, ground_light=0.6)
        if name == "beam":
            return Material(name, base_color=(0, 0, 0), base_color_tex=self._single("beam", st.beam, True, True), roughness=1.0, emissive=(255, 255, 255), alpha_mode="add", double_sided=True, casts_shadow=False)
        if name == "web":
            return Material(name, base_color=(190, 188, 184), alpha=0.42, alpha_mode="blend", base_color_tex=self._single("web", props3d.web_picture, False, True), roughness=0.9, double_sided=True, casts_shadow=False, ground_light=1.0)
        if name == "embers":
            return Material(name, base_color=(20, 8, 6), roughness=1.0, emissive=(255, 255, 255), emissive_strength=1.0, emissive_tex=self._single("embers", st.embers, True, True), uv_scale=(0.5, 0.5), casts_shadow=False, ground_light=0.2)
        if name == "stream":
            return Material(name, base_color=(150, 190, 196), alpha=0.5, alpha_mode="blend", roughness=0.08, casts_shadow=False, ground_light=1.0)
        made = {
            "stone": lambda: of("stone", (208, 186, 152)), "trim": lambda: of("stone", (230, 212, 180), 0.8), "clay": lambda: of("clay", (164, 118, 98)), "clay2": lambda: of("clay", (178, 92, 70)),
            "rock": lambda: of("rock", (92, 82, 78), 0.95), "basalt": lambda: of("basalt", (120, 110, 122), 0.62), "moss": lambda: of("moss", (120, 142, 80), 0.95),
            "earth": lambda: of("rock", (150, 124, 96), 1.0), "cloth": lambda: of("cloth", (168, 34, 34), 0.95, double_sided=True, translucency=0.25), "pot": lambda: of("stone", (196, 118, 78), 0.62), "bone": lambda: of("stone", (226, 214, 184), 0.6),
            "oak": lambda: of("wood", (150, 108, 72), 0.7), "chestwood": lambda: of("wood", (236, 160, 92), 0.62, rim=(255, 206, 140), rim_strength=0.16, rim_power=2.4),
            "iron": lambda: plain((104, 100, 102), 0.48, metallic=0.75), "steel": lambda: plain((206, 212, 224), 0.30, metallic=0.6, rim=(200, 220, 255), rim_strength=0.22, rim_power=2.4),
            "rust": lambda: plain((176, 104, 66), 0.62, metallic=0.5, rim=(255, 190, 140), rim_strength=0.16, rim_power=2.4), "brass": lambda: plain((226, 170, 84), 0.36, metallic=0.55),
            "gold": lambda: plain((255, 196, 74), 0.30, metallic=0.45, emissive=(255, 160, 30), emissive_strength=0.10, rim=(255, 230, 150), rim_strength=0.25, rim_power=2.2), "silver": lambda: plain((226, 232, 240), 0.22, metallic=0.9),
            "icy": lambda: plain((150, 226, 246), 0.06, emissive=(90, 210, 255), emissive_strength=0.55, rim=(190, 246, 255), rim_strength=0.9, rim_power=2.0),
            "black": lambda: plain((66, 60, 72), 0.3, metallic=0.8, rim=(255, 120, 110), rim_strength=0.22, rim_power=2.2), "blood": lambda: plain((120, 16, 20), 0.25, emissive=(255, 40, 36), emissive_strength=1.1),
            "leather": lambda: plain((112, 70, 46), 0.62), "soot": lambda: plain((20, 17, 18), 1.0, casts_shadow=False),
            "bottle": lambda: plain((52, 84, 58), 0.14), "reed": lambda: plain((186, 190, 150), 0.8), "obsidian": lambda: plain((48, 44, 56), 0.12, rim=(255, 130, 60), rim_strength=0.12, rim_power=2.5),
            "hot": lambda: plain((40, 14, 8), 0.9, emissive=(255, 96, 24), emissive_strength=1.6, casts_shadow=False),
            "oil": lambda: plain((255, 160, 50), 0.08, emissive=(255, 142, 34), emissive_strength=0.75, rim=(255, 226, 160), rim_strength=0.7, rim_power=2.0),
            "potion": lambda: Material(name, base_color=(255, 255, 255), roughness=0.07, emissive=(255, 255, 255), emissive_strength=0.42, rim=(255, 255, 255), rim_strength=0.75, rim_power=2.1, ground_light=1.0),
            "glass": lambda: plain((214, 230, 236), 0.08, rim=(220, 240, 255), rim_strength=0.5, rim_power=2.0), "cork": lambda: plain((186, 138, 92), 0.9),
            "parchment": lambda: plain((246, 228, 182), 0.85, double_sided=True, emissive=(255, 214, 140), emissive_strength=0.04), "seal": lambda: Material(name, base_color=(255, 255, 255), roughness=0.3, emissive=(255, 255, 255), emissive_strength=0.35, ground_light=1.0),
            "rag": lambda: of("cloth", (164, 134, 104), 0.95, double_sided=True), "quilt": lambda: of("cloth", (190, 148, 96), 0.9), "mail": lambda: of("cloth", (176, 188, 206), 0.4, metallic=0.75, uv_scale=(2.0, 2.0), rim=(200, 220, 255), rim_strength=0.18, rim_power=2.4),
            "warden": lambda: plain((186, 40, 44), 0.3, metallic=0.55, rim=(255, 150, 130), rim_strength=0.25, rim_power=2.3),
        }[name]
        return made()

    def release(self) -> None:
        if self.ctx is not None:
            for p in self._pieces.values():
                p.release()
            for parts in self._props.values():
                for _s, p in parts:
                    p.release()
            for made in self._pictures.values():
                for t in made:
                    t.release()
        self._pieces, self._props, self._pictures, self._surfaces = {}, {}, {}, {}


# ---------------------------------------------------------------------------- the light you see and remember by
class Sight:
    """A picture of the whole floor from above, two dots to a tile and one on every border: how warm it is lit now, and how much
    of it is only a memory. The renderer takes it for the light on the ground (``Renderer3D.ground``). At the edge of what you
    know it runs out to black within the last tile, so nothing shows of what lies beyond."""

    def __init__(self, ctx=None):
        self.seen = np.zeros((H, W), F32)             # how well each tile is known, 0 to 1
        self.lit = np.zeros((H, W), F32)              # how brightly it is lit just now
        self.wrap = 0.75                              # walls and figures are to be seen by it too, not the floor alone
        self.veil = 1.0                               # and what is not known yet is not to be seen by any light
        self.glows: list = []                         # (tile x, tile y, light, reach in tiles): what glows by itself
        self.image = np.zeros((2 * H + 1, 2 * W + 1, 4), np.float16)
        self._visible, self._radius, self._known = None, 0.0, None      # what it was last told, so that nothing is worked out twice
        self._want = self._lit = None
        self._there, self._stale, self._as = False, True, None
        self.texture = None
        if ctx is not None:
            self.texture = ctx.texture((2 * W + 1, 2 * H + 1), 4, dtype="f2")
            self.texture.filter = (ctx.LINEAR, ctx.LINEAR)
            self.texture.repeat_x = self.texture.repeat_y = False

    @property
    def mapping(self) -> tuple:
        """The picture's first and last dots lie on the floor's outer borders."""
        cell = TILE / 2
        return (-cell / 2, -cell / 2, 1.0 / ((2 * W + 1) * cell), 1.0 / ((2 * H + 1) * cell))

    def follow(self, world, radius: float, dt: float | None = None) -> None:
        """Ease towards what the game says is seen now, and how far the lantern reaches. Without ``dt``: be there at once."""
        radius, known = round(radius, 2), bytes(world.explored)
        if world.visible is not self._visible or radius != self._radius or known != self._known:
            self._visible, self._radius, self._known, self._there = world.visible, radius, known, False
            self._want = np.frombuffer(known, np.uint8).reshape(H, W).astype(F32)
            self._lit = np.zeros((H, W), F32)
            if world.visible:
                keys = np.array(list(world.visible), np.int32)
                far = np.fromiter(world.visible.values(), F32, len(keys))
                self._lit[keys[:, 1], keys[:, 0]] = np.clip(1.12 - far / max(radius, 1.0), 0.10, 1.0)
        elif self._there and dt is not None:
            return
        self._stale = True
        if dt is not None:
            to, warm = self._want - self.seen, self._lit - self.lit
            self._there = float(np.abs(to).max()) < 1e-3 and float(np.abs(warm).max()) < 4e-3
            if not self._there:
                self.seen += np.clip(to, -1, dt * 5.0)
                self.lit += warm * min(1.0, dt * 9.0)
                return
        self.seen, self.lit, self._there = self._want.copy(), self._lit.copy(), True

    def forget(self) -> None:
        """Another floor: it is dark, and nothing on it is known."""
        self.seen, self.lit = np.zeros((H, W), F32), np.zeros((H, W), F32)
        self._visible, self._stale = None, True

    @staticmethod
    def _spread(a, how) -> np.ndarray:
        """Tile values onto the finer picture: a border takes the ``how`` of both its sides, a corner that of all four."""
        p = np.pad(a, 1)
        out = np.empty((2 * H + 1, 2 * W + 1), F32)
        out[1::2, 1::2] = a
        out[0::2, 1::2] = how(p[:-1, 1:-1], p[1:, 1:-1])
        out[1::2, 0::2] = how(p[1:-1, :-1], p[1:-1, 1:])
        out[0::2, 0::2] = how(how(p[:-1, :-1], p[1:, 1:]), how(p[:-1, 1:], p[1:, :-1]))
        return out

    def paint(self, realm: Realm, warm=(1.0, 0.80, 0.58), memory: float = 1.1, now: float = 1.0) -> np.ndarray:
        """Draw it, unless it would come out just as it is. ``memory`` and ``now`` are how bright a remembered tile is and one right
        by the lantern. Returns the light of every dot."""
        glows = [(x, y, tuple(float(v) for v in light), far) for x, y, light, far in self.glows]
        ask = (realm.key, tuple(warm), memory, now, glows)
        if not self._stale and ask == self._as:
            return self._light
        self._stale, self._as = False, ask
        known = self._spread(self.seen, np.minimum)
        lit = self._spread(self.lit, lambda a, b: (a + b) * 0.5) * known
        rgb = (known * (1 - 0.7 * np.clip(lit * 1.6, 0, 1)))[..., None] * np.array(realm.memory, F32) * memory
        rgb += lit[..., None] * (np.array(warm, F32) * now)
        for x, y, light, far in glows:                               # each only where it reaches
            c0, c1 = max(0, math.floor(2 * (x - far) + 1)), min(2 * W + 1, math.ceil(2 * (x + far) + 2))
            r0, r1 = max(0, math.floor(2 * (y - far) + 1)), min(2 * H + 1, math.ceil(2 * (y + far) + 2))
            gx, gy = np.arange(c0, c1, dtype=F32) / 2 - 0.5 - x, np.arange(r0, r1, dtype=F32) / 2 - 0.5 - y
            k = np.clip(1 - (gx[None] ** 2 + gy[:, None] ** 2) / (far * far), 0, 1) ** 2 * known[r0:r1, c0:c1]
            rgb[r0:r1, c0:c1] += k[..., None] * np.array(light, F32)
        self.image[..., :3] = rgb
        self.image[..., 3] = known * known * (3 - 2 * known)
        if self.texture is not None:
            self.texture.write(self.image.tobytes())
        self._light = rgb
        return rgb

    def release(self) -> None:
        if self.texture is not None:
            self.texture.release()


# ---------------------------------------------------------------------------- a floor
def _spot(x, y) -> np.ndarray:
    return m3.translate((x + 0.5) * TILE, 0.0, (y + 0.5) * TILE)


class Halls:
    """A floor of the dungeon in the stones of its realm."""

    def __init__(self, kit: Kit, floor, realm: Realm, taken=()):
        """``taken``: tiles that something lies on, which keep clear of anything that is only there for its looks."""
        self.kit, self.floor, self.realm = kit, floor, realm
        self.wall = np.frombuffer(bytes(floor.tiles), np.uint8).reshape(H, W) == WALL
        self.rng = np.random.default_rng(zlib.crc32(bytes(floor.tiles) + bytes(floor.variant)))
        self.drop = np.zeros(H * W + 1, F32)                       # how far each wall has gone down, 0 to 1
        self._known, self._want = None, np.zeros(H * W, F32)
        self._still = True                                         # whether every wall is where it should be
        self._choice = None                                        # what is drawn, for as long as that stays the same
        self.taken = {(int(x), int(y)) for x, y in taken} | {tuple(floor.start), tuple(floor.exit)}
        self.lone: set = set()                                     # walls that stand alone in a room: columns
        self.stairs: list = []                                     # (kind, x, y): down, out, landing or back
        self.dressing = 0
        self._rows: dict = {}
        self._build()
        self.batches = []
        for part, mat, kind, rows in self._rows.values():
            self.batches.append((part, mat, kind, np.array([r[0] for r in rows], F32), np.array([r[1] for r in rows], np.int32),
                                 np.array([(r[2], r[2], r[2], 1.0) for r in rows], F32)))
        del self._rows
        self._blocks()

    # ---------------------------------------------------------------- building
    def _open(self, x, y) -> bool:
        return 0 <= x < W and 0 <= y < H and not self.wall[y, x]

    def _add(self, part, mat, m, tile, other=None, shade: float = 1.0, kind: str = "still") -> None:
        """``tile`` and ``other`` must both be known before it is drawn. ``kind``: still, wall (goes down with ``tile``) or step
        (the side of a wall towards one that has gone down)."""
        own = (tile[1] * W + tile[0], (other or tile)[1] * W + (other or tile)[0])
        self._rows.setdefault((id(part), id(mat), kind), (part, mat, kind, []))[3].append((m, own, shade))

    def _piece(self, name, surface, m, tile, other=None, shade=1.0, kind="still") -> None:
        if name != "none":
            self._add(self.kit.piece(name, int(self.rng.integers(64))), self.kit.surface(surface, self.realm), m, tile, other, shade, kind)

    def _prop(self, name, m, tile, other=None, kind="still") -> None:
        for surface, part in self.kit.prop(name, int(self.rng.integers(64))):
            self._add(part, self.kit.surface(surface, self.realm), m, tile, other, 1.0, kind)
        self.dressing += 1

    def _build(self) -> None:
        f, r, rng = self.floor, self.realm, self.rng
        quarter = lambda: m3.rotate_y(math.pi / 2 * int(rng.integers(4)))  # noqa: E731
        for y, x in zip(*np.nonzero(~self.wall), strict=True):
            tile, here = (int(x), int(y)), _spot(x, y)
            what = f.at(*tile)
            if what == DOWN and f.depth >= 10:
                self.stairs.append(("out", *tile))
                self._piece("climb", "trim", here, tile)
            elif what == DOWN:
                self.stairs.append(("down", *tile))
                self._piece("well", "trim", here, tile)
            elif what == UP:
                self.stairs.append(("back" if f.depth in (5, 10) else "landing", *tile))
                self._piece("landing", "trim", here, tile)
            else:
                self._piece(*r.floor, here @ quarter(), tile, shade=rng.uniform(0.92, 1.0))
                for name, surface, share in r.over:
                    if rng.random() < share:
                        self._piece(name, surface, here @ quarter(), tile)
            if r.embers and what != DOWN:
                self._piece("under", "embers", here, tile, shade=float(rng.uniform(0.4, 1.0) ** 1.6))
            if r.water is not None and what != DOWN:
                self._piece("water", "water", here @ m3.translate(0, r.water, 0), tile)
        for y, x in zip(*np.nonzero(self.wall), strict=True):
            tile = (int(x), int(y))
            sides = [k for k, (dx, dy) in enumerate(SIDES) if self._open(x + dx, y + dy)]
            if not sides and not any(self._open(x + dx, y + dy) for dx in (-1, 1) for dy in (-1, 1)):
                continue
            here = _spot(x, y)
            if len(sides) == 4:
                self.lone.add(tile)
                self._piece(r.floor[0], r.floor[1], here, tile)
                if r.embers:
                    self._piece("under", "embers", here, tile, shade=0.5)
                if r.water is not None:
                    self._piece("water", "water", here @ m3.translate(0, r.water, 0), tile)
                self._piece(*r.pillar, here @ quarter(), tile)
                continue
            self._piece(*r.cut, here @ quarter(), tile, kind="wall")
            for k, (dx, dy) in enumerate(SIDES):
                edge = here @ m3.rotate_y(math.pi / 2 * k) @ m3.translate(0, 0, HALF)
                other = (int(x + dx), int(y + dy))
                if k in sides:
                    self._side(edge, tile, other, k)
                elif 0 <= other[0] < W and 0 <= other[1] < H:
                    self._piece(*r.face, edge, tile, other, 0.8, "step")
            for k in range(4):                                       # the corners that stick out into a room
                a, b = SIDES[k], SIDES[(k + 1) % 4]
                if self._open(x + a[0], y + a[1]) and self._open(x + b[0], y + b[1]) and r.cope[0] != "none":
                    m = here @ m3.rotate_y(math.pi / 2 * k) @ m3.translate(HALF, 0, HALF)
                    self._piece("corner", r.cope[1], m, tile, (int(x + a[0]), int(y + a[1])), kind="wall")

    def _side(self, edge, tile, other, k: int) -> None:
        """A wall's side towards an open tile: its face, its coping, and what grows, hangs or lies there."""
        r, rng = self.realm, self.rng
        shade = rng.uniform(0.9, 1.0)
        self._piece(*r.face, edge, tile, other, shade, "wall")
        self._piece(*r.cope, edge, tile, other, rng.uniform(0.92, 1.0), "wall")
        for name, surface, share in r.climbs:
            if rng.random() < share:
                self._piece(name, surface, edge, tile, other, 1.0, "wall")
        if k != 0:                                                   # only walls to the north show their faces
            return
        behind = self._open(tile[0], tile[1] - 1)
        roll = rng.random()
        for name, share in r.hangs:
            roll -= share
            if roll < 0:
                if not behind:                                       # a wall that may go down keeps bare
                    self._prop(name, edge, tile, other, "wall")
                return
        if other in self.taken:
            return
        roll = rng.random()
        for name, share in r.lies:
            roll -= share
            if roll < 0:
                self._prop(name, edge @ m3.translate(rng.uniform(-0.2, 0.2) if name not in ("web", "cage") else 0.0, 0, 0.03), tile, other)
                return

    def _blocks(self) -> None:
        """What stops the lantern's light: every wall by a floor, as a tall box that ends a little behind its faces."""
        rows, own, drums, down = [], [], [], []
        for y, x in zip(*np.nonzero(self.wall), strict=True):
            tile = (int(x), int(y))
            if tile in self.lone:
                drums.append(_spot(x, y))
                down.append(tile)
                continue
            if not any(self._open(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                continue
            s, e, n, w = (NEAR if self._open(x + dx, y + dy) else -0.01 for dx, dy in SIDES)
            x0, x1, z0, z1 = x * TILE + w, (x + 1) * TILE - e, y * TILE + n, (y + 1) * TILE - s
            rows.append(m3.translate((x0 + x1) / 2, 0, (z0 + z1) / 2) @ m3.scale(x1 - x0, 5.0, z1 - z0))
            own.append(tile)
        self.stops = [(self.kit.piece("block"), np.array(rows, F32), np.array(own, np.int32))]
        if drums:
            self.stops.append((self.kit.piece("drum"), np.array(drums, F32), np.array(down, np.int32)))

    # ---------------------------------------------------------------- keeping up with the game
    def follow(self, explored, dt: float | None = None) -> None:
        """A wall goes down as soon as you know of a floor behind it. Without ``dt``: it is down at once."""
        explored = bytes(explored)
        if explored != self._known:
            self._known, self._still, self._choice = explored, False, None
            known = np.frombuffer(explored, np.uint8).reshape(H, W) > 0
            want = np.zeros((H, W), F32)
            want[1:] = self.wall[1:] & ~self.wall[:-1] & known[:-1]
            self._want = want.reshape(-1)
        if self._still:
            return
        if dt is None:
            self.drop[:-1] = self._want
        else:
            self.drop[:-1] += np.clip(self._want - self.drop[:-1], -dt * 3.0, dt * 3.0)
        self._still, self._choice = bool((self.drop[:-1] == self._want).all()), None

    def sunk(self) -> np.ndarray:
        """How far each wall is down, eased, in metres."""
        k = self.drop
        return k * k * (3 - 2 * k) * SINK

    def top(self, x: int, y: int) -> float:
        """How high the stone stands on a tile: 0 where there is none."""
        if self._open(x, y) or not (0 <= x < W and 0 <= y < H):
            return 0.0
        k = float(self.drop[y * W + x])
        return HIGH - k * k * (3 - 2 * k) * SINK

    def draw(self, r, explored, at=None, reach: tuple = (15.0, 11.0), light: float = 10.0) -> int:
        """Queue what is known of the floor within ``reach`` tiles of ``at`` (``art3d.in_view``), and what stops the light
        within ``light`` tiles of it. Returns how many triangles that is."""
        explored = bytes(explored)
        c = self._choice
        if c is None or c[0] != explored or (at is None) != (c[1] is None) or (at is not None and not (
                abs(at[0] - c[1][0]) + reach[0] <= c[2][0] and abs(at[1] - c[1][1]) + reach[1] <= c[2][1] and math.dist(at, c[1]) + light <= c[2][2])):
            room = (reach[0] + SLACK, reach[1] + SLACK, light + SLACK)       # (a little more, so that it holds for a few steps)
            c = self._choice = (explored, None if at is None else tuple(at), room, *self._choose(explored, at, room))
        for part, mat, mats, tints, still in c[3]:
            r.draw_instanced(part, mat, mats, tints, still=still)
        return c[4]

    def _choose(self, explored: bytes, at, room: tuple) -> tuple:
        known = np.append(np.frombuffer(explored, np.uint8) > 0, False)
        if at is not None:
            gy, gx = np.mgrid[0:H, 0:W]
            known[:-1] &= ((np.abs(gx - at[0]) <= room[0]) & (np.abs(gy - at[1]) <= room[1])).reshape(-1)
        down = self.sunk()
        out, tris = [], 0
        for part, mat, kind, mats, own, tints in self.batches:
            keep = known[own[:, 0]] & known[own[:, 1]]
            if kind == "step":
                keep &= down[own[:, 0]] < down[own[:, 1]] - 0.02
            keep = np.nonzero(keep)[0]
            if not len(keep):
                continue
            m = mats[keep]                                           # (a copy)
            if kind != "still":
                m[:, 1, 3] -= down[own[keep, 0]]
            out.append((part, mat, m, tints[keep], {}))
            tris += len(keep) * (len(part.indices) if hasattr(part, "indices") else part.index_count) // 3
        for part, mats, own in self.stops:
            keep = np.ones(len(mats), bool) if at is None else np.hypot(own[:, 0] - at[0], own[:, 1] - at[1]) <= room[2]
            if keep.any():
                out.append((part, self.kit.stop, mats[keep], None, {}))
        return out, tris


def glow_of(colour, k: float = 1.0) -> np.ndarray:
    """What a thing of this colour sheds on the floor round it."""
    return lin(colour, k)
