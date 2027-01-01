import os
import random
from functools import lru_cache

import pygame
import pytest

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"


@pytest.fixture
def app():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    random.seed(1234)
    a = App(headless=True, storage=Storage(memory=True))
    yield a
    a.running = False


@lru_cache(maxsize=1)
def _no_graphics() -> str:
    """Why no engine window can be opened here, "" when one can."""
    try:
        from arcadium.engine import Window

        Window((64, 64), headless=True).ctx.release()
    except Exception as e:  # noqa: BLE001 - no moderngl, no driver, no OpenGL 4.3
        return str(e) or type(e).__name__
    return ""


def needs_graphics() -> None:
    """Skip the test on a machine without OpenGL 4.3, and only there: anything else that goes wrong is still an error."""
    if why := _no_graphics():
        pytest.skip(f"no OpenGL 4.3 here: {why}")


def close_engine(app) -> None:
    """Done with an app in the engine window: hand back its OpenGL context and all that was made in it. Left to itself,
    each one stays in memory until the tests end, 100 MB or more at a time."""
    app.running = False
    app.release_scenes()
    if app.engine is not None:
        ctx = app.engine.window.ctx
        app.engine.release()
        ctx.release()


def post_random_input(rng: random.Random, keys=None):
    """Inject a plausible mix of player input for fuzzing a scene."""
    keys = keys or [pygame.K_SPACE, pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_z,
                    pygame.K_x, pygame.K_c, pygame.K_RETURN, pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d,
                    pygame.K_r, pygame.K_e, pygame.K_q, pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_h,
                    pygame.K_u, pygame.K_m, pygame.K_TAB]
    roll = rng.random()
    if roll < 0.35:
        k = rng.choice(keys)
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
    elif roll < 0.6:
        k = rng.choice(keys)
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))
    elif roll < 0.75:
        pos = (rng.randint(0, 1279), rng.randint(0, 719))
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(5, 5), buttons=(0, 0, 0), touch=False))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=rng.choice((1, 1, 1, 3)), touch=False))
    elif roll < 0.85:
        pos = (rng.randint(0, 1279), rng.randint(0, 719))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False))
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(9, -3), buttons=(1, 0, 0), touch=False))
