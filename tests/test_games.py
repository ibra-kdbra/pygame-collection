"""Every discovered game must launch, survive fuzzed input in every mode, and render."""

import random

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


@pytest.mark.parametrize("info", GAMES, ids=[g.id for g in GAMES])
def test_game_runs(app, info):
    rng = random.Random(hash(info.id) & 0xFFFF)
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
