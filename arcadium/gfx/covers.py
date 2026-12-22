"""Cover art for the launcher: a frame the engine rendered from a game itself, drifting slowly.

A remade game keeps its cover in ``arcadium/assets/covers/<id>.jpg`` (its
screenshot tool makes it). The launcher's card, backdrop and preview draw the
game's thumbnail, which uses these helpers and falls back to the game's own
drawing when the file is missing.
"""

from __future__ import annotations

import math
from pathlib import Path

import pygame

FOLDER = Path(__file__).resolve().parents[1] / "assets" / "covers"
CACHE: dict = {}


def path(game_id: str) -> Path:
    return FOLDER / f"{game_id}.jpg"


def scaled(file: Path, size, room: float = 1.08):
    """The cover in ``file`` scaled once per size to cover it, with ``room`` to pan; None when it is missing."""
    key = (str(file), tuple(size))
    got = CACHE.get(key)
    if got is None:
        if not file.exists():
            return None
        try:
            img = CACHE.get(str(file))
            if img is None:
                img = CACHE[str(file)] = pygame.image.load(str(file))
            w, h = size
            k = max(w / img.get_width(), h / img.get_height()) * room
            got = pygame.transform.smoothscale(img, (int(img.get_width() * k) + 1, int(img.get_height() * k) + 1))
        except (pygame.error, OSError):
            return None
        CACHE[key] = got
    return got


def drift(surf, art, t: float) -> None:
    """Draw ``art`` panning slowly over ``surf``."""
    w, h = surf.get_size()
    room_x, room_y = art.get_width() - w, art.get_height() - h
    ox = room_x * (0.5 + 0.5 * math.sin(t * 0.18))
    oy = room_y * (0.5 + 0.3 * math.cos(t * 0.13))
    surf.blit(art, (-int(ox), -int(oy)))


def speed_lines(surf, t: float, vanish=(0.5, 0.44), count: int = 14, tint=(0, 0, 40)) -> None:
    """Lines of light streaming out of the vanishing point, as if the picture were moving."""
    w, h = surf.get_size()
    vx, vy = w * vanish[0], h * vanish[1]
    for i in range(count):
        a = i * 2.39996 + 0.4
        k = (t * 0.9 + i * 0.137) % 1.0
        r0, r1 = (0.15 + k * 0.9) * w, (0.15 + k * 0.9 + 0.05 + 0.12 * k) * w
        dx, dy = math.cos(a), math.sin(a) * 0.55
        shade = int(60 + 140 * k)
        col = tuple(min(255, shade + c) for c in tint)
        pygame.draw.line(surf, col, (vx + dx * r0, vy + dy * r0), (vx + dx * r1, vy + dy * r1),
                         max(1, int(h * 0.004)))
