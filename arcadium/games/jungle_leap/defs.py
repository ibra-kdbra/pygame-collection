"""Shared constants: tile ids, tile behaviour, entity types and theme names."""

from __future__ import annotations

from ...core.tilemap import DECOR, HAZARD, LADDER, PLATFORM, WATER

TILE = 40

# Tile ids (0 is empty). Ids not listed in KINDS are solid.
EARTH, STONE, PLANK, THORN, VINE, POOL, BUSH, FERN, PILLAR = range(1, 10)
ALL_TILES = tuple(range(1, 10))
KINDS = {PLANK: PLATFORM, THORN: HAZARD, VINE: LADDER, POOL: WATER, BUSH: DECOR, FERN: DECOR, PILLAR: DECOR}

ENTITIES = ("start", "goal", "fruit", "gem", "heart", "checkpoint", "beetle", "frog", "mover_h", "mover_v",
            "crumble")

THEMES = ("canopy", "ruins")
THEME_NAMES = {"canopy": "Sunny Canopy", "ruins": "Dusk Ruins"}

# World bounds a level may use in the editor.
MIN_SIZE = (24, 14)
MAX_SIZE = (200, 40)
