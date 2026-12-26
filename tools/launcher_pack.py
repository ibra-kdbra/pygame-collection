"""Pack what ``tools/launcher_art.py`` rendered into the pictures the launcher reads: ``python tools/launcher_pack.py OUT``.

Needs ``ffmpeg``, which can keep the colours of a JPEG as fine as its light: red neon turns to noise otherwise.
"""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arcadium.shell.lights import FOLDER, GLOW, LIGHTS, glow, pack, shown  # noqa: E402

TILE = 360
BRIGHTEST = 5.0                                      # the screen is white long before this


def save(pixels: np.ndarray, path: Path, size=None) -> None:
    im = pygame.surfarray.make_surface(pixels.transpose(1, 0, 2))
    im = pygame.transform.smoothscale(im, size) if size else im
    w, h = im.get_size()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-i", "-",  # noqa: S603, S607
                    "-pix_fmt", "yuvj444p", "-q:v", "3", str(path)], input=pygame.image.tobytes(im, "RGB"), check=True)


def main() -> None:
    source = Path(sys.argv[1])
    FOLDER.mkdir(parents=True, exist_ok=True)
    for game, light in LIGHTS.items():
        if not (source / f"{game}-key.npy").is_file():
            continue
        key, fill = (np.load(source / f"{game}-{part}.npy").astype(np.float32) for part in ("key", "fill"))
        save(pack(np.minimum(key, BRIGHTEST)), FOLDER / f"{game}-key.jpg")
        save(pack(fill), FOLDER / f"{game}-fill.jpg")
        h, w = key.shape[:2]
        n = w // GLOW[0]                             # the light of every n by n pixels, added up as light
        small = key[:GLOW[1] * n, :GLOW[0] * n].reshape(GLOW[1], n, GLOW[0], n, 3).mean(axis=(1, 3))
        save(pack(glow(small)), FOLDER / f"{game}-glow.jpg")
        x = round(min(max(0, w * light.at - h / 2), w - h))
        save((shown(key[:, x:x + h], fill[:, x:x + h], light) * 255).astype(np.uint8), FOLDER / f"{game}-tile.jpg", (TILE, TILE))
        print(game)


if __name__ == "__main__":
    main()
