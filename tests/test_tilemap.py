"""Tile map collision, queries, camera and level validation."""

import json

import pygame
import pytest

from arcadium.core import tilemap as tm_mod
from arcadium.core.tilemap import HAZARD, PLATFORM, Body, Camera2D, LevelError, TileMap, valid_slot

LEVEL = """
..........
..........
....===...
..........
.P....^..C
##########
"""


def make():
    return TileMap.from_ascii(LEVEL, {"#": 1, "=": 2, "^": 3}, {"P": "player", "C": "coin"},
                              tile=32, kinds={2: PLATFORM, 3: HAZARD})


def test_ascii_parsing_and_entities():
    m = make()
    assert (m.cols, m.rows) == (10, 6)
    assert m.get(0, 5) == 1 and m.get(4, 2) == 2
    assert [e["type"] for e in m.entities] == ["player", "coin"]
    assert m.get(1, 4) == 0  # entity cells stay empty


def test_falling_body_lands_on_floor():
    m = make()
    b = Body(40, 0, 20, 28)
    for _ in range(120):
        b.vy = min(b.vy + 1800 / 60, 900)
        m.move(b, 0, b.vy / 60)
        if b.on_ground:
            b.vy = 0
    assert b.on_ground or m.grounded(b)
    assert abs(b.bottom - 5 * 32) < 0.01


def test_walls_stop_horizontal_motion_and_no_tunnelling():
    m = make()
    b = Body(40, 4 * 32 + 2, 20, 28)
    m.move(b, -5000, 0)  # huge step must still stop at the solid left edge
    assert b.x == 0 and b.hit_left
    m.move(b, 5000, 0)
    assert b.x + b.w == m.width and b.hit_right


def test_one_way_platform():
    m = make()
    # from below: passes through
    b = Body(4 * 32 + 4, 3 * 32 + 4, 20, 20)
    m.move(b, 0, -40)
    assert not b.hit_ceiling and b.y < 3 * 32
    # from above: lands
    b = Body(4 * 32 + 4, 2 * 32 - 30, 20, 20)
    m.move(b, 0, 40)
    assert b.on_ground and abs(b.bottom - 2 * 32) < 0.01
    # dropping through on purpose
    b.drop_through = True
    m.move(b, 0, 10)
    assert not b.on_ground


def test_queries_and_line_of_sight():
    m = make()
    assert m.touches((6 * 32 + 2, 4 * 32 + 2, 10, 10), HAZARD)
    assert not m.touches((2 * 32, 4 * 32, 10, 10), HAZARD)
    assert m.line_of_sight((10, 10), (300, 10))
    assert not m.line_of_sight((10, 4 * 32 + 10), (10, 6 * 32 + 10))


def test_json_round_trip_and_validation():
    m = make()
    m.meta["name"] = "Test"
    data = json.loads(json.dumps(m.to_dict()))
    n = TileMap.from_dict(data, kinds=m.kinds, allowed_tiles={1, 2, 3}, allowed_entities={"player", "coin"})
    assert n.grid == m.grid and n.entities == m.entities and n.meta["name"] == "Test"
    bad_cases = [
        None, [], {"cols": 5}, {"cols": 10**6, "rows": 2, "tiles": []},
        dict(data, tiles=data["tiles"][:-1]),
        dict(data, tiles=["!" * 10] * 6),
        dict(data, entities=[{"type": "Boss!", "c": 1, "r": 1}]),
        dict(data, entities=[{"type": "coin", "c": 99, "r": 1}]),
        dict(data, entities=[{"type": "dragon", "c": 1, "r": 1}]),
        dict(data, cols=True),
    ]
    for case in bad_cases:
        with pytest.raises(LevelError):
            TileMap.from_dict(case, allowed_tiles={1, 2, 3}, allowed_entities={"player", "coin"})
    with pytest.raises(LevelError):
        TileMap.from_dict(dict(data, tiles=["z" * 10] * 6), allowed_tiles={1, 2, 3})


def test_slot_names():
    assert valid_slot("My Level 2") and valid_slot("a-b_c")
    for bad in ("", "../x", "a/b", "x" * 40, " lead", None, 5, "dot.json"):
        assert not valid_slot(bad)


def test_edit_resize_fill_and_render():
    m = make()
    drawn = []
    m.set_drawer(lambda s, v, r, c, row, tm: drawn.append(v) or pygame.draw.rect(s, (200, 0, 0), r))
    surf = pygame.Surface((320, 192))
    m.draw(surf)
    assert drawn
    assert m.set(0, 0, 1) and not m.set(0, 0, 1)
    assert m.flood_fill(5, 1, 3) > 10
    m.resize(14, 8)
    assert (m.cols, m.rows) == (14, 8) and m.get(0, 7) == 1  # bottom row kept
    assert all(m.in_bounds(e["c"], e["r"]) for e in m.entities)
    m.draw(surf, (-50, -20))


def test_camera_clamps_and_follows():
    cam = Camera2D((320, 180), (1000, 400))
    cam.snap(0, 0)
    assert cam.offset == (0, 0)
    for _ in range(200):
        cam.follow(990, 390, 1 / 60)
    assert abs(cam.x - (1000 - 320)) < 1 and abs(cam.y - (400 - 180)) < 1
    small = Camera2D((320, 180), (200, 100))
    small.snap(100, 50)
    assert small.offset == (60, 40)  # centred when the world is smaller than the view


def test_limits_are_enforced():
    with pytest.raises(LevelError):
        TileMap(tm_mod.MAX_COLS + 1, 10)
    m = TileMap(5, 5)
    for i in range(tm_mod.MAX_ENTITIES + 10):
        m.place_entity("coin", i % 5, (i // 5) % 5)
    assert len(m.entities) <= 25


def test_prewarm_renders_chunks_up_front():
    m = TileMap(60, 20, 32)
    for c in range(60):
        m.set(c, 19, 1)
    calls = []
    m.set_drawer(lambda s, v, r, c, row, tm: calls.append((c, row)), chunk_px=256)
    m.prewarm(pygame.Rect(0, 0, 256, 640))
    first = len(calls)
    assert 0 < first < 60
    m.prewarm()
    assert len(calls) == 60  # the rest, without redrawing what was already warm
    m.draw(pygame.Surface((320, 192)))
    assert len(calls) == 60
