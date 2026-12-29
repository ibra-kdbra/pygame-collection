"""Write the shapes and pictures of Flutter that its launcher picture is made of: ``python tools/flutter_shapes.py OUT``.

``tools/launcher_art.py`` runs inside Blender, which has none of the game's libraries, and reads ``OUT/flutter.npz``.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arcadium.games.flutter import art3d  # noqa: E402


def main() -> None:
    lk = art3d.lk
    shapes = {f"shaft{k}": art3d.shaft(seed=k) for k in range(3)} | art3d.end() | art3d.moth()
    shapes |= {f"{'front' if f else 'back'}{'L' if s < 0 else 'R'}": art3d.wing(f, s) for f in (True, False) for s in (-1, 1)}
    shapes |= {f"bay{k}": art3d.bay(k) for k in range(4)} | {f"{part}{i}": d for i, s in enumerate((1, 2)) for part, d in art3d.cypress(s).items()}
    shapes |= {"hills": art3d.hills(3, 15.0, 260.0), "lotus": lk.lotus(11, 0.8), "rock": lk.boulder(41), "ivy1": lk.ivy(61, 150, 1.5), "ivy2": lk.ivy(62, 170, 2.2),
               "reed0": lk.tuft(20, 22, 1.5, 0.22, 0.20, 0.034), "reed1": lk.tuft(21, 16, 1.1, 0.18, 0.28, 0.034)}
    out = {f"{name}.{k}": v for name, d in shapes.items() for k, v in (("p", d.positions), ("u", d.uvs), ("i", d.indices))}
    for name, (colour, light) in {"front": art3d.wing_picture(True, 1024), "back": art3d.wing_picture(False, 1024), "belly": art3d.belly_picture()}.items():
        out |= {f"{name}.colour": colour, f"{name}.light": light}
    out["moon.light"] = art3d.moon_picture()
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    np.savez(folder / "flutter.npz", **out)


if __name__ == "__main__":
    main()
