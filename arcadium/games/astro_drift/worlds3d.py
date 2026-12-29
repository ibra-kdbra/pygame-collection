"""What Astro Drift's five worlds are made of, and what hangs behind them: gas with young suns in it, and a far star.

None of it is a picture. The engine's ``cosmos`` works a world out for every pixel, down to what a pixel can show, so there is
always more of it to see the larger the window is: belts that eddies fold into each other, ice broken along arcs that go half
round the world, crust adrift on fire, weather with its shadows on the sea and towns at night. This module only says how.

Colours are what the eye sees (0-255), as everywhere in the game; how bright a world may be is set by the rocks, which it is
never to outshine.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...engine import cosmos as c
from .art3d import World, lin


@dataclass
class Place:
    """One place's sky. The planet and the star still have to be hung up (``sky3d.Sky``)."""

    planet: dict                                     # what cosmos.Planet is given, but for where it is
    gas: c.GasLook
    star: tuple | None                               # (across and up the picture in half pictures' heights, its light, its size)


def _light(rgb, k: float = 1.0) -> tuple:
    return tuple(float(v) for v in lin(rgb, k))


def _ringed() -> Place:
    """A gas giant in ochre and cream, three storms on it, and a ring that is nearly all the picture's width."""
    return Place(
        planet=dict(kind="giant", sunlight=0.30, ramp=c.bands_picture([(92, 46, 30), (150, 86, 50), (206, 148, 94), (236, 200, 150), (255, 240, 214)], 4, belts=11), shine=(0.40,) * 3, seed=2.0,
                    storms=((-20, 60, 0.17), (28, 110, -0.07), (-38, 95, 0.06)), storm_shape=(1.7, 4.2, 3.0), storm_colour=_light((206, 92, 50)), flow=(0.030, 2.6, 0.60, 1.0),
                    air=_light((255, 206, 150)), dusk=_light((255, 120, 50)), haze=(0.55, 0.010, 0.5, 0.10), relief=0.02,
                    ring_look=(0.62, 0.45), ring_picture=c.ring_bands((228, 204, 170), 7)),
        gas=c.GasLook(colours=(_light((120, 60, 150), 0.34), _light((190, 96, 64), 0.34), _light((255, 190, 140), 0.9)),
                      lamps=((-1.35, 0.55, 0.5, 0.42, _light((255, 170, 110))), (-0.1, -0.3, 0.7, 0.20, _light((190, 110, 255)))), amount=0.20, frayed=0.60, slope=0.45, band=(0.40, 0.9), seed=2),
        star=((-1.32, 0.62), _light((255, 214, 170), 2.2), 0.022))


def _frozen() -> Place:
    """Ice from pole to pole, with what comes up through the cracks staining them brown."""
    return Place(
        planet=dict(kind="frozen", sunlight=0.43, ramp=c.ramp_picture([(0, (30, 78, 116)), (0.35, (84, 146, 178)), (0.62, (168, 206, 220)), (1, (246, 252, 252))], [(0, (120, 70, 60)), (1, (128, 76, 62))]),
                    shine=(0.26,) * 3, seed=5.0, air=_light((110, 200, 235)), dusk=_light((90, 120, 220)), haze=(0.7, 0.014, 0.4, 0.12), relief=0.09),
        gas=c.GasLook(colours=(_light((40, 70, 160), 0.40), _light((30, 140, 150), 0.42), _light((180, 255, 250), 0.9)),
                      lamps=((1.2, 0.1, 0.6, 0.40, _light((120, 230, 255))), (0.4, 0.8, 0.5, 0.22, _light((120, 130, 255)))), amount=0.20, frayed=0.60, slope=-0.6, band=(0.40, 0.9), seed=5),
        star=((1.18, 0.50), _light((190, 230, 255), 2.0), 0.018))


def _molten() -> Place:
    """Black crust over fire, thin enough in places to have broken up."""
    return Place(
        planet=dict(kind="molten", sunlight=0.66, ramp=c.ramp_picture([(0, (18, 15, 17)), (0.5, (58, 48, 48)), (1, (120, 100, 94))],
                                                       [(0, (0, 0, 0)), (0.25, (120, 8, 0)), (0.6, (240, 60, 4)), (0.85, (255, 150, 40)), (1, (255, 226, 150))]),
                    shine=(0.8,) * 3, seed=9.0, glow=(0.34,) * 3, air=_light((255, 90, 40)), dusk=_light((255, 60, 20)), haze=(0.6, 0.016, 0.5, 0.12), relief=0.10),
        gas=c.GasLook(colours=(_light((150, 36, 40), 0.42), _light((150, 84, 40), 0.42), _light((255, 170, 100), 1.0)),
                      lamps=((1.25, -0.2, 0.6, 0.40, _light((255, 140, 70))), (1.0, 0.8, 0.7, 0.24, _light((255, 80, 90)))), amount=0.20, folds=1.1, frayed=0.60, slope=0.8, band=(0.35, 1.0), seed=9),
        star=((1.30, 0.55), _light((255, 150, 90), 2.4), 0.034))


def _green() -> Place:
    """A gas giant again, but green, slow and deep, with weather like ink in water."""
    return Place(
        planet=dict(kind="giant", sunlight=0.3, ramp=c.bands_picture([(8, 44, 56), (14, 86, 88), (38, 140, 112), (120, 196, 140), (226, 240, 190)], 14, belts=8), shine=(0.50,) * 3, seed=14.0,
                    storms=((-6, 62, 0.34), (24, 110, -0.16), (-30, 120, 0.12), (34, 60, 0.10)), storm_shape=(1.25, 5.4, 1.8), storm_colour=_light((10, 60, 70)), flow=(0.055, 1.7, 0.60, 0.7),
                    air=_light((120, 255, 190)), dusk=_light((120, 80, 255)), haze=(0.6, 0.012, 0.4, 0.10), glow=_light((120, 255, 220), 0.10)),
        gas=c.GasLook(colours=(_light((150, 50, 170), 0.42), _light((60, 80, 190), 0.46), _light((255, 160, 220), 1.0)),
                      lamps=((-1.3, 0.3, 0.5, 0.45, _light((255, 120, 210))), (-1.0, -0.7, 0.6, 0.30, _light((120, 130, 255)))), amount=0.22, frayed=0.60, slope=-0.5, band=(0.30, 1.1), seed=14),
        star=((-1.25, 0.42), _light((255, 190, 240), 2.0), 0.020))


def _living() -> Place:
    """Home: sea and land under weather, and the lights of its towns before the sun is up."""
    return Place(
        planet=dict(kind="living", sunlight=0.37, ramp=c.ramp_picture([(0, (216, 192, 132)), (0.12, (198, 160, 98)), (0.30, (156, 114, 72)), (0.499, (206, 194, 180)), (0.501, (104, 150, 70)), (0.6, (56, 122, 52)),
                                                        (0.8, (42, 94, 46)), (1, (122, 118, 92))], [(0, (44, 164, 178)), (0.12, (20, 108, 172)), (0.4, (8, 60, 134)), (1, (5, 32, 90))]),
                    shine=(0.62,) * 3, seed=20.0, storms=((30, 70, 0.20), (-8, 120, -0.16), (48, 120, 0.15), (12, 40, 0.13)), glow=_light((255, 190, 110), 1.3), clouds=(1.0, -0.02, 0.66), land=-0.04,
                    air=_light((80, 150, 255)), dusk=_light((255, 150, 100)), haze=(1.3, 0.013, 0.55, 0.10), relief=0.05),
        gas=c.GasLook(colours=(_light((50, 70, 150), 0.38), _light((110, 70, 150), 0.36), _light((170, 190, 255), 0.9)),
                      lamps=((1.2, 0.8, 0.6, 0.36, _light((160, 180, 255))), (-1.4, 0.7, 0.6, 0.20, _light((255, 160, 200)))), amount=0.16, frayed=0.60, slope=0.3, band=(0.35, 1.0), seed=20),
        star=None)


WORLDS = {"ringed": _ringed, "frozen": _frozen, "molten": _molten, "green": _green, "living": _living}
_made: dict = {}


def place(world: World) -> Place:
    """What there is where ``world`` is. Made once: the engine keeps what it paints a planet from by the planet's own pictures."""
    if world.kind not in _made:
        _made[world.kind] = WORLDS[world.kind]()
    return _made[world.kind]
