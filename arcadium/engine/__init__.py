"""Arcadium Engine: desktop rendering on OpenGL 4.3 (see docs/ENGINE.md).

pygame-ce supplies the window, input and audio; everything on screen is drawn
with moderngl into an HDR frame and finished by a post chain.
"""

from .frame import DEFAULT_POST, Frame
from .window import Window

__all__ = ["DEFAULT_POST", "Frame", "Window"]
