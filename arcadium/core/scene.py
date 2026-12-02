"""Scene base class.

The app keeps a stack of scenes. Only the top scene receives input and updates;
scenes flagged ``overlay`` are drawn on top of the scene beneath them (pause
menus, dialogs, results screens).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from .tween import Tweener

if TYPE_CHECKING:
    from ..app import App


class Scene:
    overlay = False      # draw the scene below first
    pausable = False     # the app opens the pause menu on Esc / Start / focus loss
    music: str | None = None  # name of the music track to play while active
    covers_below = False  # an overlay that currently hides everything beneath it

    def __init__(self, app: App):
        self.app = app
        self.tweens = Tweener()
        self.time = 0.0

    # -- lifecycle -------------------------------------------------------------
    def enter(self) -> None:
        """Called when the scene becomes the top of the stack for the first time."""

    def resume(self) -> None:
        """Called when a scene above this one is popped."""

    def exit(self) -> None:
        """Called when the scene leaves the stack."""

    # -- frame -----------------------------------------------------------------
    def handle(self, event: pygame.event.Event) -> None:
        """Raw pygame event. Most scenes poll ``self.app.input`` instead."""

    def on_pause_request(self) -> bool:
        """Esc / P / Start was pressed. Return True to handle it yourself instead of opening the pause menu."""
        return False

    def update(self, dt: float) -> None:
        self.time += dt
        self.tweens.update(dt)

    def draw(self, surf: pygame.Surface) -> None:
        pass

    # -- helpers -----------------------------------------------------------------
    @property
    def input(self):
        return self.app.input

    @property
    def audio(self):
        return self.app.audio

    def close(self) -> None:
        self.app.pop()
