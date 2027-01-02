"""Write the shapes and pictures of Serpent that its launcher picture is made of: ``python tools/serpent_shapes.py OUT``.

``tools/launcher_art.py`` runs inside Blender, which has none of the game's libraries, and reads ``OUT/serpent.npz``.
"""

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arcadium.engine import math3d as m3  # noqa: E402
from arcadium.engine import mesh  # noqa: E402
from arcadium.games.serpent import art3d, fruit3d, houses3d, plants3d, serpent3d  # noqa: E402
from arcadium.games.serpent import surfaces3d as sf  # noqa: E402

WAY = [(0.30, -1.02), (0.47, -1.10), (0.66, -1.16), (0.82, -1.30), (0.80, -1.50), (0.62, -1.60), (0.40, -1.60), (0.20, -1.68), (0.14, -1.86), (0.30, -2.02), (0.50, -2.08), (0.64, -2.24), (0.66, -2.46), (0.62, -2.70), (0.66, -2.95), (0.72, -3.2)]
FRUIT = (-0.055, -0.90)                              # metres on the floor, like the way that it lies, from its head on


def finished(half: mesh.MeshData) -> mesh.MeshData:
    """One half of its head, as good as it has to be for a look from so near: the neck goes in under the scales, and the nose is closed."""
    p, uv = (np.asarray(v, np.float64).reshape(34, -1, k).copy() for v, k in ((half.positions, 3), (half.uvs, 2)))
    k = np.clip(np.arange(34) / 7.0, 0, 1)
    k = (0.74 + 0.26 * k * (2 - k))[:, None]
    middle = 0.226 * art3d.CELL
    p[..., 0] *= k
    p[..., 1] = middle + (p[..., 1] - middle) * k
    p, uv = p[:-2], uv[:-2]                                 # (the last two are only a little spike)
    tip = np.array((0.0, (serpent3d.MOUTH + 0.01) * art3d.CELL, 0.0))
    nose = []
    for s, far in ((0.94, 0.4), (0.70, 0.8), (0.36, 0.96), (0.0, 1.0)):
        ring = tip + (p[-1] - tip) * (s, s, 1.0)
        ring[:, 2] = p[-1, :, 2] + far * 0.024 * art3d.CELL
        nose.append(ring)
    p, uv = np.concatenate([p, nose]), np.concatenate([uv, np.repeat(uv[-1:], len(nose), axis=0)])
    return mesh.MeshData(p.reshape(-1, 3), None, uv.reshape(-1, 2), mesh._grid_indices(len(p) - 1, p.shape[1] - 1).reshape(-1))


def inside(sheet: mesh.MeshData) -> mesh.MeshData:
    """The roof or the floor of its mouth, no further than the lips."""
    p = np.asarray(sheet.positions, np.float64).reshape(34, 7, 3)[5:32].copy()
    p[..., 0] *= 0.93
    idx = mesh._grid_indices(len(p) - 1, 6).reshape(-1, 3)
    out = mesh.MeshData(p.reshape(-1, 3), None, None, idx.reshape(-1))
    return out if out.normals[:, 1].mean() * np.asarray(sheet.normals)[:, 1].mean() > 0 else mesh.MeshData(p.reshape(-1, 3), None, None, idx[:, ::-1].reshape(-1))


def serpent() -> dict:
    """It has come out from under the leaves and over the edge, and lifts its head a little."""
    line = np.array(WAY)
    far = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    at = np.arange(0.0, far[-1], art3d.CELL)
    even = np.stack([np.interp(at, far, line[:, k]) for k in (0, 1)], axis=1)
    cells = np.stack([(even[:, 0] + art3d.WIDE) / art3d.CELL - 0.5, (even[:, 1] + art3d.DEEP) / art3d.CELL - 0.5], axis=1)

    def lift(u):
        return art3d.climb(serpent3d.spine(cells, u)[0]) + 0.050 * np.exp(-(np.asarray(u) / 0.75) ** 2)

    (head,), (way,) = serpent3d.spine(cells, [0.0])
    x, z = art3d.at_cell(*head)
    place = m3.translate(x, float(lift(np.array([0.0]))[0]), z) @ m3.rotate_y(math.atan2(-way[0], -way[1])) @ m3.scale(serpent3d.BIG) @ m3.rotate_x(0.12)
    hinge = [serpent3d.HINGE[k] * art3d.CELL for k in (0, 1)]
    joint, back = m3.translate(0, *hinge), m3.translate(0, -hinge[0], -hinge[1])
    up, low = place @ joint @ m3.rotate_x(-0.10) @ back, place @ joint @ m3.rotate_x(0.16) @ back
    crown, chin, roof, bed = serpent3d.jaws()
    crown, chin, roof, bed = finished(crown), finished(chin), inside(roof), inside(bed)
    eyes = [mesh.sphere(serpent3d.EYE[3] * art3d.CELL, 40, 28).transformed(up @ m3.translate(s * serpent3d.EYE[0] * art3d.CELL, *(v * art3d.CELL for v in serpent3d.EYE[1:3])) @ serpent3d.look_along((s * 0.9, 0.35, 0.55)))
            for s in (-1, 1)]
    fork = serpent3d.tongue().transformed(low @ m3.translate(0, serpent3d.MOUTH * art3d.CELL, 0.63 * art3d.CELL) @ m3.rotate_x(-0.12) @ m3.scale(1, 1, 0.66))
    return {"scales": serpent3d.body(cells, 0.10, len(cells) - 1.2, 0.0, 0.0, lift), "face": mesh.merge([crown.transformed(up), chin.transformed(low)]),
            "gum": mesh.merge([roof.transformed(up), bed.transformed(low)]), "iris": mesh.merge(eyes), "fork": fork}


def main() -> None:
    rng = np.random.default_rng(5)
    coat = art3d.LOOKS["palm"].coat
    shapes = serpent()
    shapes["floor"] = mesh.plane(2 * art3d.WIDE, 2 * art3d.DEEP, 1, 1 / (8 * art3d.CELL))
    shapes["kerb"], shapes["soil"] = houses3d.kerb(rng), houses3d.beds()
    lies = m3.translate(FRUIT[0], 0.0, FRUIT[1]) @ m3.rotate_y(-0.75) @ m3.scale(1.12)
    shapes |= {part: d.transformed(lies) for part, d in fruit3d.strawberry().items() if part != "leaf"}
    shapes["fruit.leaf"] = fruit3d.strawberry()["leaf"].transformed(lies)
    for k in range(3):                                      # some of each plant, to be put where they are wanted
        for name, made in (("banana", plants3d.banana(k, 8, 1.0)), ("monstera", plants3d.monstera(k)), ("fern", plants3d.fern(k)), ("striped", plants3d.striped(k))):
            shapes |= {f"{name}{k}.{part}": d for part, d in made.items()}
    shapes |= {f"flower.{part}": d for part, d in plants3d.flower(3).items()}
    shapes["feather.blade"] = plants3d.frond(1.9, 24, 1)["blade"]
    out = {f"{name}/{k}": v for name, d in shapes.items() for k, v in (("p", d.positions), ("u", d.uvs), ("n", d.normals), ("i", d.indices))}
    skins = {"scales": sf.scales(coat, 1536), "face": sf.head_skin(coat, 1024), "floor": sf.tiles((216, 205, 180), (184, 186, 162), (112, 106, 92), px=4096), "kerb": sf.stone((112, 104, 90), (186, 176, 154), moss=0.30, px=1024),
             "soil": sf.soil(), "strawberry": sf.strawberry(1024), "monstera": sf.monstera(1024), "banana": sf.banana(1024), "fern": sf.fern(1024), "striped": sf.striped(1024), "blade": sf.blade(512), "petal": sf.petal(512)}
    for name, skin in skins.items():
        out[f"{name}.colour"], out[f"{name}.surface"], out[f"{name}.bumps"] = skin.colour, skin.surface, skin.normal
    out["iris.colour"] = sf.eye(coat, 512)
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    np.savez(folder / "serpent.npz", **out)
    print(folder / "serpent.npz")


if __name__ == "__main__":
    main()
