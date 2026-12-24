"""Marble Garden as it really looks: in each of the five gardens, everything that matters can be told from the lawn."""

import math

import numpy as np
import pytest

from arcadium.games.base import by_id
from arcadium.games.marble_tilt.levels import COURSES
from arcadium.games.marble_tilt.physics import R, centre

from .conftest import close_engine

SIZE = (640, 360)
K = SIZE[1] / 1080


@pytest.fixture(scope="module")
def engine():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    try:
        a = App(headless=True, audio=False, engine=True, window_size=SIZE, storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"no OpenGL here: {e}")
    if a.engine is None:
        pytest.skip("no OpenGL here")
    a.storage.game("marble_tilt")["seen_help"] = True
    a.launch(by_id("marble_tilt"), "Courses")
    yield a
    close_engine(a)


def _lab(rgb):
    """Colours as the eye spaces them (CIELAB): about 2 apart is just noticeable side by side."""
    c = np.asarray(rgb, float) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


# one course or more in each garden, so that everything the garden has is seen
@pytest.mark.parametrize("i", [2, 4, 5, 7, 9, 11])
def test_everything_on_the_lawn_can_be_told_from_it(engine, i):
    c, g = COURSES[i], engine.current_game
    g.load_course(i)
    v = g.view
    v.r.__dict__["render"] = lambda _frame: None
    for _ in range(80):
        engine.step(1, 1 / 20)
        if v.loaded and g.phase == "ready" and g.drop_y == 0:
            break
    del v.r.__dict__["render"]
    v.show_hud = False
    engine.toasts.items.clear()
    engine.step(1, 1e-6)
    img = _lab(engine.engine.read())

    def at(x, z, y=0.0, r=3):
        px, py = (int(q * K) for q in v.screen(x, z, y))
        return img[py - r:py + r + 1, px - r:px + r + 1].reshape(-1, 3)

    things = {"hole": c.holes, "water": c.ramps, "plate": c.pads, "gem": c.gems, "checkpoint": c.flags, "cup": [c.exit]}
    stools = [(b.x, b.z) for b in g.marble.bumpers]
    busy = {q for cells in things.values() for q in cells} | c.walls | {c.start} | {(int(x), int(z)) for x, z in stools}
    lawn = {centre(q): at(*centre(q)) for q in ((x, z) for z in range(c.h) for x in range(c.w)) if q not in busy}

    def apart(x, z, y=0.0):
        """How far what is at a place is from the lawn round it, on average over its pixels."""
        near = sorted(lawn, key=lambda q: math.dist(q, (x, z)))[:4]
        grass = np.median(np.concatenate([lawn[q] for q in near]), axis=0)
        return float(np.linalg.norm(at(x, z, y) - grass, axis=1).mean())

    itself = float(np.median([apart(*q) for q in lawn]))
    high = {"gem": 0.36}
    far = {name: min(apart(*centre(q), high.get(name, 0.0)) for q in cells) for name, cells in things.items() if cells}
    if stools:
        far["toadstool"] = min(apart(x, z, 0.4) for x, z in stools)
    far["marble"] = apart(g.marble.x, g.marble.z, R)
    print(c.name, f"lawn {itself:.1f}", {k: round(d) for k, d in far.items()})
    assert min(far.values()) > max(11.0, 1.7 * itself), (c.name, itself, far)       # (measured: 13 or more, and twice or more)
