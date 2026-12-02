"""Global constants shared by the whole application."""

import sys

TITLE = "Arcadium"
VERSION = "1.0.0"

# Every scene draws onto a fixed logical canvas. The window (or browser canvas)
# is scaled by the GPU, so games never have to think about the real resolution.
WIDTH = 1280
HEIGHT = 720
SIZE = (WIDTH, HEIGHT)
CENTER = (WIDTH // 2, HEIGHT // 2)

FPS = 60
# Longest simulation step we allow. A long hitch (window drag, breakpoint, tab
# switch on the web) must never teleport objects through walls.
MAX_DT = 1 / 20

IS_WEB = sys.platform == "emscripten"

AUDIO_RATE = 22050
