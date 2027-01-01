"""Write the shapes and pictures of Four Up that its launcher picture is made of: ``python tools/four_up_shapes.py OUT``.

``tools/launcher_art.py`` runs inside Blender, which has none of the game's libraries, and reads ``OUT/four_up.npz``.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arcadium.games.four_up import art3d  # noqa: E402


def main() -> None:
    shapes = art3d.stand() | art3d.disc() | {kind: art3d.pot(kind, *size, 0, 0, 0) for kind, size in {"jar": (0.26, 0.28), "bottle": (0.18, 0.34), "bowl": (0.27, 0.12), "pitcher": (0.2, 0.28)}.items()}
    shapes["table"] = art3d.block(6.4, 0.05, 1.9, 0, -0.05, 0.575, 0.008, 1.1, True)
    out = {f"{name}.{k}": v for name, d in shapes.items() for k, v in (("p", d.positions), ("u", d.uvs), ("i", d.indices))}
    for k in (0, 1):                                        # finer than in the game: these are seen from near
        out[f"glaze{k}.colour"], out[f"glaze{k}.surface"], out[f"glaze{k}.bumps"] = art3d.glaze(k, 1024)
    for name, skin in {"ash": art3d.timber((20, 19, 20), (62, 57, 54), 61, 0, 1.1), "oak": art3d.timber((158, 108, 66), (210, 160, 108), 62),
                       "beech": art3d.timber((186, 136, 90), (236, 198, 150), 64, 5, 0.9)}.items():
        out[f"{name}.colour"], out[f"{name}.surface"], out[f"{name}.bumps"] = skin.colour, skin.surface, skin.normal
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    np.savez(folder / "four_up.npz", **out)


if __name__ == "__main__":
    main()
