"""Every discovered game must launch, survive fuzzed input in every mode, and render."""

import random
import re
import zlib
from pathlib import Path

import pytest

from arcadium.games.base import discover

from .conftest import post_random_input

GAMES = discover()


def test_registry_is_consistent():
    ids = [g.id for g in GAMES]
    assert len(ids) == len(set(ids)), "duplicate game ids"
    for g in GAMES:
        assert g.category in ("arcade", "action", "puzzle", "classic", "3d"), g.id
        assert g.title and g.tagline and g.description and g.controls, g.id
        assert g.thumbnail is not None, f"{g.id} has no thumbnail"


def test_mode_names_in_code_are_declared():
    """A typo such as "My levels" for "My Levels" silently sends players to the wrong screen."""
    root = Path(__file__).resolve().parents[1] / "arcadium" / "games"
    same = re.compile(r"""\bmode\s*[!=]=\s*["']([^"']+)["']""")
    member = re.compile(r"""\bmode\s+(?:not\s+)?in\s+\(([^)]*)\)""")
    for g in GAMES:
        for path in (root / g.id).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            names = same.findall(text) + [n for grp in member.findall(text)
                                          for n in re.findall(r"""["']([^"']+)["']""", grp)]
            for name in names:
                if name[0].isupper() or name[0].isdigit():   # lowercase "modes" are AI states and the like
                    assert name in g.modes, f"{g.id}/{path.name} compares mode to '{name}', not one of {g.modes}"


@pytest.mark.parametrize("info", GAMES, ids=[g.id for g in GAMES])
def test_game_runs(app, info):
    # a stable seed (str hashes change per process) so a failure reproduces on the next run
    rng = random.Random(zlib.crc32(info.id.encode()))
    modes = info.modes or [None]
    for mode in modes:
        app.launch(info, mode)
        for frame in range(420):
            if frame % 3 == 0:
                post_random_input(rng)
            app.step()
            top = app.top
            # results screen reached: restart so the run keeps exercising gameplay
            if top is not app.current_game and top is not None and top.overlay and hasattr(top, "game"):
                top.game.restart()
        app.back_to_hub()


@pytest.mark.parametrize("info", GAMES, ids=[g.id for g in GAMES])
def test_thumbnail_renders_at_any_size(info):
    import pygame

    for size in ((178, 112), (380, 220), (64, 40)):
        surf = pygame.Surface(size)
        for t in (0.0, 1.3, 7.7):
            info.thumbnail(surf, t)


def test_grid_defense_tower_tip_survives_losing_the_selection(app):
    """Selling or deselecting a tower while its buttons are hovered must not break the tooltip."""
    import pygame

    info = next(g for g in GAMES if g.id == "grid_defense")
    app.launch(info, info.modes[0])
    app.step(2)
    game = app.current_game
    game.input.last_device = "mouse"
    game.sel_tower = None
    surf = pygame.Surface(app.screen.get_size())
    for hid in ("mode", "up", "sell"):
        game.hover_id = hid
        game._draw_tip(surf)
    app.back_to_hub()
