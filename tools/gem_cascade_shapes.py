"""Write the shapes of Gem Cascade that its launcher picture is made of: ``python tools/gem_cascade_shapes.py OUT``.

``tools/launcher_art.py`` runs inside Blender, which has none of the game's libraries, and reads ``OUT/gem_cascade.npz``.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arcadium.games.gem_cascade import art3d  # noqa: E402


def main() -> None:
    shapes = {f"stone{k}": art3d.stone(k)[1] for k in range(7)} | {"seat": art3d.seat()} | {f"front.{k}": d for k, d in art3d.front().items()}
    for name in ("frame", "spout", "foot", "gauge", "lamp"):
        shapes |= {f"{name}.{k}": d for k, d in getattr(art3d, name)().items()}
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    np.savez(folder / "gem_cascade.npz", studs=art3d.studs(), colours=np.array(art3d.COLOURS), **{f"{n}.{k}": v for n, d in shapes.items() for k, v in (("p", d.positions), ("i", d.indices))})


if __name__ == "__main__":
    main()
