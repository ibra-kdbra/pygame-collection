"""Every game has something of its own on the launcher's shelves, and it can be made away from the window's thread."""

import importlib
import pkgutil

import numpy as np
import pytest

import arcadium.games
from arcadium.shell import backdrops, stage3d, toys3d, worlds3d

LEAVING = {"twofold", "crate_pusher", "minefield", "blockfall", "brickstorm", "serpent", "grid_defense"}
GAMES = {m.name for m in pkgutil.iter_modules(arcadium.games.__path__) if m.ispkg} - LEAVING


def test_every_game_has_a_toy_or_a_world_and_not_both():
    toys, worlds = set(toys3d.PLAY), {w.id for w in worlds3d.WORLDS}
    assert toys | worlds == GAMES and not toys & worlds


@pytest.mark.parametrize("game", sorted(toys3d.PLAY))
def test_a_toy_is_made_without_opengl_and_stays_on_its_place(game):
    toy = toys3d.Toy(None, game)                     # no context: nothing may ask for one yet
    lo = np.min([mesh.bounds[0] for mesh, _m, _t in toy.still.rows], axis=0)
    hi = np.max([mesh.bounds[1] for mesh, _m, _t in toy.still.rows], axis=0)
    assert lo[0] > -1.25 and hi[0] < 1.25 and lo[1] > -0.12 and hi[1] < 2.3


def test_the_paint_is_deep_enough_for_cream_letters():
    for name in GAMES:
        r, g, b = stage3d.wall_colour(importlib.import_module(f"arcadium.games.{name}").INFO.color)
        cream = 0.93
        assert (cream + 0.05) / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05) >= 3.0, name        # large letters


def test_every_game_has_a_place_behind_it():
    assert set(backdrops.PLACES) == GAMES
    assert backdrops.cloth("dune_runner").shape == (backdrops.SIZE, backdrops.SIZE, 3)
