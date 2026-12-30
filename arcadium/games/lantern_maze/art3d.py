"""Lantern Maze's five places, and how one of the game's floors is built out of their pieces.

One cell of the maze is ``stone3d.CELL`` (3 m) square; the maze's x runs along x and its y along z. ``Kit`` makes the
pieces and surfaces of a place once and keeps them. ``Halls`` stands them up for a level: a floor and a ceiling for
every open cell, a wall on every border with a solid one, an arch or a beam on the borders between open ones and an
upright wherever cells meet. It draws only what can be seen from the cell the explorer stands in.

All the choices (which stones, which barrels) come from the level's own grid, so a floor always looks the same and the
game's own chance is never touched.
"""

from __future__ import annotations

import math
import threading
import zlib
from dataclasses import dataclass, field

import numpy as np

from ...engine import environment, mesh, textures
from ...engine import math3d as m3
from ...engine.material import Material
from ...engine.renderer3d import Camera, PointLight
from . import cast3d, props3d
from . import stone3d as st
from .maze import place_key

CELL, HALF = st.CELL, st.HALF
EYE = 1.62
FOV = 62.0
F32 = np.float32
SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))


@dataclass(frozen=True)
class Place:
    key: str
    name: str
    about: str
    walls: dict                       # the maze's wall kinds 1, 2, 3: ((piece, surface), ...) laid over each other
    ceiling: tuple                    # (piece, surface) over every open cell
    floor: tuple
    upright: tuple                    # where cells meet
    colours: dict                     # surface -> base colour, for the surfaces this place tints
    span: tuple = ()                  # between two open cells
    ledge: tuple = ()                 # and where an open cell meets a wall
    props: tuple = ()                 # (piece, how often) against the walls
    niches: float = 0.0               # share of the dressed-stone walls with a niche in them
    over: tuple = ()                  # ((piece, surface, share of cells), ...) hung under the ceiling or laid on the floor
    lamp: tuple = (255, 203, 144)
    air: float = 0.10                 # the last of the light, where no lamp reaches
    dust: float = 0.035
    water: bool = False
    post: dict = field(default_factory=dict)


PALE = {"stone": (226, 216, 198), "clay": (206, 178, 156), "moss": (134, 150, 92), "pot": (204, 138, 98)}
PLACES = {p.key: p for p in (
    Place("crypt", "The Crypt", "Pale limestone, ribbed vaults, urns in their niches and bottles that were emptied long ago.",
          {1: (("ashlar", "stone"),), 2: (("bricks", "clay"),), 3: (("ashlar", "stone"), ("growth", "moss"))},
          ("vault", "stone"), ("flags", "stone"), ("column", "stone"), PALE,
          span=(("arch", "stone"),), ledge=(("arch", "stone"),), niches=0.34, props=(("rubble", 0.05), ("urns", 0.09), ("cobweb", 0.10), ("bottles", 0.05))),
    Place("cellars", "The Cellars", "Brick, oak posts and beams, barrels, crates and sacks nobody came back for.",
          {1: (("ashlar", "stone"),), 2: (("bricks", "clay"),), 3: (("bricks", "clay"), ("growth", "moss"))},
          ("joists", "oak"), ("setts", "clay2"), ("post", "oak"),
          {"stone": (190, 186, 178), "clay": (196, 162, 142), "clay2": (168, 152, 140), "moss": (158, 158, 120), "oak": (184, 160, 132)},
          span=(("lintel", "oak"),), props=(("barrels", 0.16), ("crates", 0.13), ("sacks", 0.11), ("coil", 0.08), ("cobweb", 0.10))),
    Place("roots", "The Roots", "Green stone the forest has got into: roots down the walls, ferns and toadstools at their feet.",
          {1: (("ashlar", "stone"), ("creep", "moss")), 2: (("bricks", "clay"), ("creep", "moss")), 3: (("ashlar", "stone"), ("mantle", "moss"))},
          ("vault", "stone"), ("flags", "stone"), ("column", "stone"),
          {"stone": (184, 198, 184), "clay": (176, 158, 142), "moss": (126, 158, 80), "earth": (208, 190, 158), "bark": (150, 138, 118)},
          span=(("arch", "stone"),), ledge=(("arch", "stone"),), over=(("litter", "earth", 0.75), ("danglers", "bark", 0.4)),
          props=(("roots", 0.24), ("fern", 0.24), ("toadstools", 0.14), ("rubble", 0.05)), air=0.12, dust=0.045),
    Place("cisterns", "The Cisterns", "Dark stone standing in still black water that gives every light back.",
          {1: (("ashlar", "stone"),), 2: (("bricks", "clay"),), 3: (("ashlar", "stone"), ("creep", "moss"))},
          ("web", "stone"), ("sunk", "stone"), ("pier", "stone"),
          {"stone": (146, 172, 188), "clay": (138, 146, 152), "moss": (96, 146, 122), "pot": (146, 112, 92)},
          span=(("arch", "stone"),), ledge=(("arch", "stone"),), props=(("chain", 0.14), ("spout", 0.14)), air=0.11, dust=0.05, water=True),
    Place("deep", "The Deep", "No mason came down here: columns of basalt, and a light that reaches less far.",
          {1: (("organ", "slate"),), 2: (("ashlar", "slate"),), 3: (("organ", "ochre"),)},
          ("hanging", "slate"), ("causeway", "slate"), ("cluster", "slate"),
          {"slate": (142, 152, 180), "ochre": (190, 156, 128), "calcite": (222, 214, 198)},
          props=(("stumps", 0.18), ("spires", 0.18)), air=0.075, dust=0.04),
)}
def place_for(floor: int, dim: bool = False) -> Place:
    """The place a floor is in (see ``maze.place_key``)."""
    return PLACES[place_key(floor, dim)]


# ---------------------------------------------------------------------------- pieces and surfaces
PIECES = {                                                       # name -> (how many different ones, maker)
    "ashlar": (6, st.ashlar), "niche": (3, lambda s: st.ashlar(s, niche=True)), "bricks": (4, st.bricks), "organ": (5, st.organ),
    "growth": (5, lambda s: st.growth(s, amount=0.02)), "creep": (5, lambda s: st.growth(s, amount=-0.09)), "mantle": (4, lambda s: st.growth(s, amount=0.16, thick=0.1)),
    "vault": (3, st.vault), "web": (3, lambda s: st.vault(s, ribs=False)), "joists": (3, st.joists), "hanging": (4, st.hanging),
    "flags": (6, st.flags), "sunk": (4, lambda s: st.flags(s, small=0.8, uneven=0.02, level=-0.16)), "stepping": (4, lambda s: st.flags(s, small=0.8, uneven=0.012, level=0.035)),
    "setts": (3, st.setts), "causeway": (4, st.causeway), "litter": (5, st.litter),
    "arch": (4, st.arch), "lintel": (3, st.lintel),
    "column": (1, lambda s: st.column(seed=s)), "pier": (1, lambda s: st.pier()), "post": (2, st.post), "cluster": (4, st.cluster), "pad": (1, st.pad),
    "block_wall": (1, lambda s: st.block_wall()), "block_niche": (1, lambda s: st.block_niche()), "block_arch": (1, lambda s: st.block_arch()),
    "block_column": (1, lambda s: st.block_post(((0, 0.26), (0.22, 0.23), (0.33, 0.15), (1.68, 0.15), (1.84, 0.22), (1.86, 0.24)))),
    "block_pier": (1, lambda s: st.block_post(((0, 0.32), (0.24, 0.31), (0.3, 0.24), (1.56, 0.235), (1.72, 0.3), (1.86, 0.3)), 8)),
    "block_post": (1, lambda s: mesh.box(0.23, 2.8, 0.23).transformed(m3.translate(0, 1.4, 0))),
    "block_cluster": (1, lambda s: st.block_post(((0, 0.36), (0.4, 0.34), (1.6, 0.2), (3.4, 0.14)), 6)),
    "water": (1, lambda s: st.pool()),
}


def _urns(seed: int):
    a = props3d._moved(props3d.urn(seed, 0.52), m3.translate(-0.24, 0, 0.27))
    b = props3d._moved(props3d.urn(seed + 1, 0.38), m3.translate(0.22, 0, 0.22))
    return props3d.join(a + b)


def _bottles(seed: int):
    return props3d._moved(props3d.bottles(seed), m3.translate(0, 0, 0.26))


PROPS = {                                                        # name -> (how many different ones, maker of (surface, mesh) pairs)
    "rubble": (3, props3d.rubble), "urns": (3, _urns), "bottles": (2, _bottles), "cobweb": (1, props3d.cobweb), "niche_urn": (3, props3d.niche_urn), "niche_bottles": (2, props3d.niche_bottles),
    "barrels": (2, props3d.barrels), "crates": (2, props3d.crates), "sacks": (2, props3d.sacks), "coil": (1, props3d.coil),
    "roots": (4, props3d.roots), "danglers": (3, props3d.danglers), "fern": (4, props3d.fern), "toadstools": (3, props3d.toadstools),
    "chain": (2, props3d.chain), "spout": (2, props3d.spout), "stumps": (4, props3d.stumps), "spires": (4, props3d.spires),
}
SHADOW = {"arch": "block_arch", "column": "block_column", "pier": "block_pier", "post": "block_post", "cluster": "block_cluster"}


class Kit:
    """Pieces and surfaces, made when first asked for and kept. Without a context the pieces are plain data.

    A floor may be built on another thread, one at a time (``Halls`` holds ``lock`` while it builds)."""

    def __init__(self, ctx=None):
        self.ctx = ctx
        self.lock = threading.RLock()
        self._pieces: dict = {}
        self._props: dict = {}
        self._pictures: dict = {}
        self._surfaces: dict = {}
        self.block = Material("stand-in", shadow_only=True)

    def _up(self, data):
        return data if self.ctx is None else mesh.Mesh(self.ctx, data)

    def piece(self, name: str, pick: int = 0):
        count, make = PIECES[name]
        key = (name, pick % count)
        if key not in self._pieces:
            self._pieces[key] = self._up(make(zlib.crc32(name.encode()) % 997 + 31 * key[1]))
        return self._pieces[key]

    def prop(self, name: str, pick: int = 0) -> list:
        count, make = PROPS[name]
        key = (name, pick % count)
        if key not in self._props:
            self._props[key] = [(s, self._up(d)) for s, d in make(zlib.crc32(name.encode()) % 997 + 31 * key[1])]
        return self._props[key]

    def picture(self, name: str) -> list:
        """A surface's pictures: colour, normals and (for some) roughness."""
        if name not in self._pictures:
            made = {"stone": st.stone, "clay": st.clay, "moss": st.moss, "oak": st.wood, "earth": st.earth, "slate": st.slate}[name]()
            self._pictures[name] = [None if self.ctx is None else textures.Later(self.ctx, img, repeat=True, bleed=False, srgb=i == 0, name=f"{name}{i}") for i, img in enumerate(made)]
        return self._pictures[name]

    def surface(self, name: str, place: Place, casts: bool = True) -> Material:
        """``casts``: False for the building itself, whose shadows come from the plain stand-ins."""
        key = (name, place.colours.get(name), casts)
        if key not in self._surfaces:
            made = self._surfaces[key] = self._make(name, place.colours.get(name))
            made.casts_shadow = made.casts_shadow and casts
        return self._surfaces[key]

    def _make(self, name: str, colour) -> Material:
        def of(picture, default, rough=0.85, **kw):
            p = self.picture(picture)
            return Material(name, base_color=colour or default, roughness=rough, base_color_tex=p[0], normal_tex=p[1],
                            metal_rough_tex=p[2] if len(p) > 2 else None, **kw)

        if name == "water":
            nor = None if self.ctx is None else textures.Later(self.ctx, st.ripples(), repeat=True, bleed=False, srgb=False, name="ripples")
            return Material(name, base_color=(112, 158, 162), metallic=0.6, roughness=0.06, normal_tex=nor, normal_scale=0.3, planar_reflection=0.95, casts_shadow=False)
        if name == "web":
            tex = None if self.ctx is None else textures.Later(self.ctx, props3d.web_picture(), repeat=False, name="web")
            return Material(name, base_color=(196, 192, 186), alpha=0.5, alpha_mode="blend", base_color_tex=tex, roughness=0.9, double_sided=True, casts_shadow=False)
        made = {
            "stone": lambda: of("stone", (200, 190, 172)), "clay": lambda: of("clay", (180, 130, 108)), "clay2": lambda: of("clay", (150, 116, 98)),
            "moss": lambda: of("moss", (128, 146, 74), 0.95), "oak": lambda: of("oak", (168, 120, 78), 0.7), "earth": lambda: of("earth", (150, 122, 92), 0.95),
            "slate": lambda: of("slate", (104, 110, 134), 0.62), "ochre": lambda: of("slate", (190, 156, 128), 0.62), "calcite": lambda: of("stone", (206, 196, 176), 0.4), "pot": lambda: of("stone", (186, 112, 74), 0.6),
            "sacking": lambda: of("earth", (188, 160, 118), 0.95), "bark": lambda: of("oak", (150, 118, 86), 0.92),
            "iron": lambda: Material(name, base_color=(92, 82, 76), metallic=0.85, roughness=0.52),
            "rope": lambda: Material(name, base_color=(170, 138, 92), roughness=0.95), "bottle": lambda: Material(name, base_color=(52, 84, 58), roughness=0.14), "cork": lambda: Material(name, base_color=(176, 132, 88), roughness=0.9), "wax": lambda: Material(name, base_color=(222, 208, 176), roughness=0.5),
            "cap": lambda: Material(name, base_color=(206, 128, 58), roughness=0.55),
            "leaf": lambda: Material(name, base_color=(142, 186, 88), roughness=0.6, double_sided=True),
        }[name]
        return made()

    def release(self) -> None:
        if self.ctx is not None:
            for p in self._pieces.values():
                p.release()
            for parts in self._props.values():
                for _s, p in parts:
                    p.release()
            for t in {id(t): t for m in self._surfaces.values() for t in pictures(m)}.values():
                t.release()
        self._pieces, self._props, self._pictures, self._surfaces = {}, {}, {}, {}


def pictures(material) -> list:
    """The textures of a surface that are its own."""
    return [t for t in (material.base_color_tex, material.normal_tex, material.metal_rough_tex, material.emissive_tex) if t is not None]


# ---------------------------------------------------------------------------- a floor of the maze
def _turn(k: float):
    return m3.rotate_y(k)


class Halls:
    """A level, stood up in a place. ``see(x, y)`` finds what can be seen from a spot in the maze, ``draw`` queues it."""

    def __init__(self, kit: Kit, level, place: Place):
        self.kit, self.level, self.place = kit, level, place
        self.gw, self.gh = level.gw, level.gh
        self.open = np.array(level.grid, np.int32).reshape(self.gh, self.gw) == 0
        self.rng = np.random.default_rng(zlib.crc32(np.array(level.grid, np.uint8).tobytes()))
        self._rows: dict = {}
        self.wall_props = 0
        self.dry: set = set()                                      # where the floor stands clear of the water
        with kit.lock:
            self._build()
        self.batches = []
        for part, mat, block, rows in self._rows.values():
            mats = np.array([m for m, _o, _t in rows], F32)
            own = np.full((len(rows), 4), self.gw * self.gh, np.int32)
            for i, (_m, o, _t) in enumerate(rows):
                own[i, :len(o)] = o
            self.batches.append((part, mat, block, mats, own, np.array([(t, t, t, 1.0) for _m, _o, t in rows], F32)))
        del self._rows
        self._own = np.concatenate([b[4] for b in self.batches])           # all in one, so they are looked up at once
        self.cell = None
        self._seen: dict = {}
        self.always = self._from(*level.exit_pos(), reach=6)       # the portal's shadows reach round corners

    # ---------------------------------------------------------------- building
    def _add(self, part, mat, m, owners, shade: float = 1.0, block: bool = False) -> None:
        self._rows.setdefault((id(part), id(mat)), (part, mat, block, []))[3].append((m, owners, shade))

    def _piece(self, name: str, surface: str, m, owners, shade: float = 1.0) -> None:
        self._add(self.kit.piece(name, int(self.rng.integers(64))), self.kit.surface(surface, self.place, casts=False), m, owners, shade)
        if name in SHADOW:
            self._add(self.kit.piece(SHADOW[name]), self.kit.block, m, owners, block=True)

    def _prop(self, name: str, m, owners) -> None:
        for surface, part in self.kit.prop(name, int(self.rng.integers(64))):
            self._add(part, self.kit.surface(surface, self.place), m, owners)

    def _build(self) -> None:
        p, rng = self.place, self.rng
        keep_clear = {self.level.exit, self.level.start}
        for cy, cx in zip(*np.nonzero(self.open), strict=True):
            cx, cy = int(cx), int(cy)
            me = cy * self.gw + cx
            at = m3.translate((cx + 0.5) * CELL, 0, (cy + 0.5) * CELL)
            quarter = lambda: _turn(math.pi / 2 * int(rng.integers(4)))  # noqa: E731
            across = self.open[cy, cx - 1] or self.open[cy, cx + 1]
            name, surface = p.ceiling
            # beams run across the way; everything else may lie any way round
            self._piece(name, surface, at @ (_turn(math.pi / 2 if across else 0.0) if name == "joists" else quarter()), (me,), rng.uniform(0.9, 1.0))
            name, surface = p.floor
            if name == "sunk" and (cx, cy) != self.level.exit and rng.random() < 0.38:
                name = "stepping"
                self.dry.add((cx, cy))
            self._piece(name, surface, at @ quarter(), (me,), rng.uniform(0.9, 1.0))
            if p.water:
                self._add(self.kit.piece("water"), self.kit.surface("water", p), at, (me,))
            for name, surface, share in p.over:
                if rng.random() < share:
                    if name in PROPS:
                        self._prop(name, at @ quarter(), (me,))
                    else:
                        self._piece(name, surface, at @ quarter(), (me,))
            free = (cx, cy) not in keep_clear
            order = rng.permutation(4)
            for k in order:
                dx, dy = SIDES[k]
                nx, ny = cx + dx, cy + dy
                edge = at @ m3.translate(dx * HALF, 0, dy * HALF) @ _turn(math.atan2(-dx, -dy))      # its front faces the cell
                if self.open[ny, nx]:
                    if dx + dy > 0:                                   # each border once
                        for name, surface in p.span:
                            self._piece(name, surface, edge, (me, ny * self.gw + nx), rng.uniform(0.92, 1.0))
                    continue
                free = self._wall_at(edge, int(self.level.grid[ny * self.gw + nx]), me, free)
        for vy in range(1, self.gh):
            for vx in range(1, self.gw):
                around = [(vy - 1, vx - 1), (vy - 1, vx), (vy, vx - 1), (vy, vx)]
                owners = tuple(y * self.gw + x for y, x in around if self.open[y, x])
                if owners:
                    at = m3.translate(vx * CELL, 0, vy * CELL)
                    self._piece(*p.upright, at @ _turn(rng.uniform(0, 6) if p.upright[0] == "column" else math.pi / 2 * int(rng.integers(4))), owners)
                    if p.upright[0] == "post":
                        self._add(self.kit.piece("pad"), self.kit.surface("stone", p), at, owners)

    def _wall_at(self, edge, kind: int, me: int, free: bool) -> bool:
        """The wall on one side of a cell, and what stands against it. Returns whether the cell still has room."""
        p, rng = self.place, self.rng
        shade = rng.uniform(0.9, 1.0)
        layers = p.walls.get(kind) or p.walls[1]
        niche = len(layers) == 1 and layers[0][0] == "ashlar" and rng.random() < p.niches
        for name, surface in layers:
            self._piece("niche" if niche else name, surface, edge, (me,), shade)
        self._add(self.kit.piece("block_niche" if niche else "block_wall"), self.kit.block, edge, (me,), block=True)
        for name, surface in p.ledge:
            self._piece(name, surface, edge, (me,), shade)
        if niche:
            if rng.random() < 0.8:
                self._prop("niche_urn" if rng.random() < 0.66 else "niche_bottles", edge, (me,))
        elif free:
            k = rng.random()
            for name, share in p.props:
                k -= share
                if k < 0:
                    slide = 0.0 if name in ("cobweb", "roots") else rng.uniform(-0.25, 0.25)
                    self._prop(name, edge @ m3.translate(slide, 0, 0.02), (me,))
                    self.wall_props += 1
                    return False
        return free

    # ---------------------------------------------------------------- what can be seen
    def _from(self, x: float, y: float, reach: float = 40.0, rays: int = 180) -> np.ndarray:
        """Which cells a light (or an eye) anywhere in the cell of ``x, y`` reaches, and the ones beside them."""
        cx, cy = int(x), int(y)
        spots = np.array([(cx + a, cy + b) for a, b in ((0.5, 0.5), (0.03, 0.03), (0.97, 0.03), (0.03, 0.97), (0.97, 0.97))])
        a = np.arange(rays) / rays * math.tau
        p = np.repeat(spots, rays, axis=0)
        d = np.tile(np.stack([np.cos(a), np.sin(a)], axis=1), (len(spots), 1)) * 0.24
        seen = np.zeros((self.gh, self.gw), bool)
        live = np.ones(len(p), bool)
        for _ in range(int(min(reach, self.gw + self.gh) / 0.24)):
            ix, iy = p[live].astype(np.int32).T
            ok = self.open[iy, ix]
            seen[iy[ok], ix[ok]] = True
            alive = np.nonzero(live)[0]
            live[alive[~ok]] = False
            if not live.any():
                break
            p[live] += d[live]
        wide = seen.copy()                                       # what is beside them shows at the edges, and holds the shadows
        wide[1:] |= seen[:-1]
        wide[:-1] |= seen[1:]
        wide[:, 1:] |= seen[:, :-1]
        wide[:, :-1] |= seen[:, 1:]
        return np.append((wide & self.open).reshape(-1), False)

    def see(self, x: float, y: float) -> np.ndarray:
        cell = (min(self.gw - 2, max(1, int(x))), min(self.gh - 2, max(1, int(y))))
        if cell not in self._seen:
            if len(self._seen) > 64:
                self._seen.clear()
            self._seen[cell] = self._from(*cell) if self.open[cell[1], cell[0]] else self.always
        self.cell = cell
        return self._seen[cell]

    def in_view(self, x: float, y: float, ang: float, spread: float = 0.95) -> np.ndarray:
        """Which cells may be in the picture, looking along ``ang`` (``spread``: half the picture's width, as an angle)."""
        gy, gx = np.mgrid[0:self.gh, 0:self.gw] + 0.5
        dx, dy = gx - x, gy - y
        ahead = dx * math.cos(ang) + dy * math.sin(ang)
        aside = np.abs(dy * math.cos(ang) - dx * math.sin(ang))
        room = 0.95                                              # a cell and the pieces on its edges
        return np.append(((ahead > -room) & (aside * math.cos(spread) - ahead * math.sin(spread) < room)).reshape(-1), False)

    def lit_by_portal(self, x: float, y: float) -> bool:
        """Whether any of the portal's light may show from ``x, y``."""
        return bool((self.see(x, y) & self.always).any())

    def draw(self, r, x: float, y: float, ang: float | None = None, spread: float = 0.95, portal: bool = True) -> int:
        """Queue everything that shows from ``x, y`` (in the maze's units), and what stands in the light: the portal's
        too, unless it is off (``portal``). Returns how many triangles that is."""
        seen = self.see(x, y)
        near = seen if ang is None else seen & self.in_view(x, y, ang, spread)
        holds = seen | self.always if portal else seen
        shows, blocks = near[self._own].any(axis=1), holds[self._own].any(axis=1)
        tris = at = 0
        for part, mat, block, mats, own, tints in self.batches:
            keep = (blocks if block else shows)[at:at + len(own)]
            at += len(own)
            n = int(np.count_nonzero(keep))
            if n:
                r.draw_instanced(part, mat, mats[keep], tints[keep])
                tris += 0 if block else n * (part.index_count // 3)
        return tris


# ---------------------------------------------------------------------------- light and lens
def dark(ctx):
    """What little comes from everywhere: a cold breath from above, a hint of the lantern's own warmth from below."""
    d = environment.equirect_dirs(64, 32).reshape(32, 64, 3)
    up = np.clip(d[..., 1] * 0.5 + 0.5, 0, 1)[..., None]
    img = np.array([0.95, 0.9, 0.95], F32) * (1 - up) + np.array([0.6, 0.92, 1.4], F32) * up
    env = environment.Environment.from_hdr(ctx, img.astype(F32), sun=(0, 1, 0), sun_intensity=0.0, samples=16)
    env.sun_color = (0.0, 0.0, 0.0)
    env.background = ctx.texture((1, 1), 4, b"\x00\x00\x00\xff")     # there is nothing behind the stone: a seam is just dark
    return env


def set_place(env, r, frame, place: Place) -> None:
    env.intensity = place.air
    r.dust = place.dust
    r.reflection_plane = (0.0, 1.0, 0.0, 0.0) if place.water else None
    frame.post.update(**{**POST, **place.post})


POST = dict(bloom=0.10, threshold=1.0, vignette=0.4, contrast=1.06, exposure=1.3)


def lens(aspect: float) -> float:
    """How much is in view from top to bottom, in degrees: a little less on a very wide window, which would stretch."""
    return max(54.0, min(FOV, math.degrees(2 * math.atan(math.tan(math.radians(55.0)) / max(0.1, aspect)))))


def spread(aspect: float, fov: float = FOV) -> float:
    """Half the picture's width, as an angle."""
    return math.atan(math.tan(math.radians(fov / 2)) * aspect)


def camera(x: float, y: float, ang: float, bob: float = 0.0, pitch: float = -0.035, fov: float = FOV, height: float = EYE) -> Camera:
    eye = (x * CELL, height + bob, y * CELL)
    c = math.cos(pitch)
    return Camera(position=eye, target=(eye[0] + math.cos(ang) * c, eye[1] + math.sin(pitch), eye[2] + math.sin(ang) * c), fov=fov, near=0.05, far=120.0)


HOLD = (0.47, -0.17, -0.86)           # where the hand is, from the eye: right, up, back
CLOSE = (0.32, 0.0, -0.42)            # and drawn in, with a wall in the way
SMALL = 0.8                           # the size of the lantern in it
ROOM = 0.34                           # what the lantern keeps from a wall where it can: a column fits in it


def _hold(back: float) -> tuple:
    return tuple(a + (b - a) * back for a, b in zip(HOLD, CLOSE, strict=True))


def drawn_in(level, x: float, y: float, ang: float) -> float:
    """How far the lantern has to be drawn in (0 to 1) to keep clear of the walls round ``x, y``."""
    c, s = math.cos(ang), math.sin(ang)
    for k in range(17):
        right, _up, away = _hold(k / 16)
        px, py = x + (-s * right - c * away) / CELL, y + (c * right - s * away) / CELL
        near = 9.0
        for cy in range(int(py) - 1, int(py) + 2):
            for cx in range(int(px) - 1, int(px) + 2):
                if not level.open(cx, cy):
                    near = min(near, math.hypot(max(cx - px, 0.0, px - cx - 1), max(cy - py, 0.0, py - cy - 1)))
        if near * CELL >= ROOM:
            return k / 16
    return 1.0


def carry(x: float, y: float, ang: float, bob: float = 0.0, back: float = 0.0, off: tuple = (0.0, 0.0, 0.0), swing: float = 0.0, sway: float = 0.0):
    """Where the lantern is held: a matrix for ``Lantern.pose``, and the flame's place. ``back`` draws it in (0 to 1),
    away from a wall that is close (see ``drawn_in``); the hand may be a little ``off`` its place (right, up, back),
    and the lantern out of true (``swing``, ``sway``, as in ``Lantern.pose``)."""
    hx, hy, hz = (a + b for a, b in zip(_hold(back), off, strict=True))
    m = m3.translate(x * CELL, EYE + bob * 0.6, y * CELL) @ m3.rotate_y(-ang - math.pi / 2) @ m3.translate(hx, hy, hz) @ m3.rotate_y(0.16) @ m3.scale(SMALL)
    fx, fy, fz = cast3d.FLAME_AT
    at = m @ m3.rotate_x(swing) @ m3.rotate_z(sway) @ np.array([fx, fy, fz, 1.0], F32)
    return m, tuple(float(v) for v in at[:3])


def lamp(place: Place, at, reach: float, glow: float = 1.0) -> list:
    """The lantern's light, ``reach`` metres of it, and the little of it that falls back on the hand."""
    k = (0.4 + 0.6 * min(1.0, reach / 23.0)) * glow
    return [PointLight(at, place.lamp, 84.0 * k, reach, soft=3.0, shadows=True, size=0.035, haze=0.02, seen=True),
            PointLight(at, place.lamp, 7.0 * k, reach * 0.6, soft=4.0, haze=0.0, seen=True),                       # what the stones give back
            PointLight((at[0], at[1] + 0.75, at[2]), place.lamp, 5.0 * k, 1.5, soft=0.5, haze=0.0)]


def portal_light(x: float, y: float, power: float = 1.0, inside: bool = False) -> PointLight:
    """The portal's light, which goes round corners; or, ``inside``, one that stays in the portal's own cell (Hardcore)."""
    if inside:
        return PointLight((x * CELL, cast3d.CORE_Y, y * CELL), cast3d.PORTAL, 26.0 * power, 2.3, soft=1.0, haze=0.0, seen=True)
    return PointLight((x * CELL, cast3d.CORE_Y, y * CELL), cast3d.PORTAL, 40.0 * power, 17.0, soft=1.9, shadows=True, size=0.06, haze=0.09, seen=True)


def crystal_light(x: float, y: float, kind: int, power: float = 1.0) -> PointLight:
    """Short enough of reach that none gets through a wall to the hall behind it."""
    return PointLight((x * CELL, 1.05, y * CELL), ((70, 214, 255), (255, 168, 74))[kind], (5.0, 7.0)[kind] * power, 4.4, soft=0.7, haze=0.1, seen=True)
