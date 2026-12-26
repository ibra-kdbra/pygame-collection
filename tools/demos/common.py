"""Shared runner for the engine demos: a window, a loop, a stats overlay and screenshots.

Every demo runs in a real window by default:

    python tools/demos/lit_room.py              # window sized to the screen
    python tools/demos/lit_room.py --size 1280x720

Keys in every demo: F3 stats overlay, F11 fullscreen, F12 screenshot (saved next
to the current folder as demo-*.png), Esc quits.

``--headless --frames N --out file.png`` renders N frames offscreen and saves
the last one (used to make the reference pictures in docs/media/engine).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import numpy as np  # noqa: E402
import pygame  # noqa: E402


class Demo:
    """Override ``setup``, ``update`` and ``draw``. ``self.window``, ``self.ctx`` and ``self.size`` are ready."""

    title = "Arcadium engine demo"
    help_lines: tuple = ()

    def setup(self) -> None:
        pass

    def event(self, e) -> None:
        pass

    def update(self, dt: float) -> None:
        pass

    def draw(self) -> None:
        pass

    def stats(self) -> list[str]:
        """Extra lines for the overlay."""
        return []


def parse_args(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--size", default=None, help="window size, e.g. 1920x1080")
    p.add_argument("--headless", action="store_true", help="render offscreen and save a picture")
    p.add_argument("--frames", type=int, default=120, help="frames to render with --headless")
    p.add_argument("--out", default="demo.png", help="picture to save with --headless")
    p.add_argument("--no-vsync", action="store_true", help="draw as fast as possible (measuring)")
    p.add_argument("--look", default=None, help="a demo's variant, where it has several")
    p.add_argument("--fresh", action="store_true", help="make again what a demo keeps between runs")
    return p.parse_args(argv)


def run(demo_cls, argv=None) -> None:
    from arcadium.engine import Window
    from arcadium.engine.canvas import Canvas
    from arcadium.engine.host import _initial_size

    args = parse_args(argv)
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    pygame.init()
    if args.size:
        size = tuple(int(v) for v in args.size.lower().split("x"))
    else:
        size = (1920, 1080) if args.headless else _initial_size()
    demo = demo_cls()
    demo.args = args
    win = Window(size, title=demo.title, headless=args.headless, vsync=not args.no_vsync)
    demo.window, demo.ctx = win, win.ctx
    demo.size = win.size
    demo.time = 0.0
    demo.overlay = not args.headless
    demo.mouse = (size[0] / 2, size[1] / 2)
    t0 = time.perf_counter()
    demo.setup()
    setup_ms = (time.perf_counter() - t0) * 1000
    canvas = Canvas(win.ctx)
    renderer = f"{win.info.get('GL_RENDERER', '?')} · OpenGL {win.info.get('GL_VERSION', '?').split(' ')[0]}"
    print(f"{demo.title}: {renderer} · {size[0]}x{size[1]} · set-up {setup_ms:.0f} ms")
    clock = pygame.time.Clock()
    frame_ms = 16.7
    fps = 60.0
    frames = 0
    running = True
    while running:
        dt = 1 / 60 if args.headless else min(clock.tick(0 if args.no_vsync else 240) / 1000.0, 0.1)
        if dt > 0 and not args.headless:
            fps += (1 / dt - fps) * 0.05
        if not args.headless:
            for e in pygame.event.get():
                if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                    running = False
                elif e.type == pygame.KEYDOWN and e.key == pygame.K_F11:
                    win.toggle_fullscreen()
                elif e.type == pygame.KEYDOWN and e.key == pygame.K_F3:
                    demo.overlay = not demo.overlay
                elif e.type == pygame.KEYDOWN and e.key == pygame.K_F12:
                    _save(win, Path.cwd() / time.strftime("demo-%Y%m%d-%H%M%S.png"))
                else:
                    if e.type == pygame.MOUSEMOTION:
                        demo.mouse = e.pos
                    demo.event(e)
        demo.size = win.size
        demo.time += dt
        t1 = time.perf_counter()
        demo.update(dt)
        demo.draw()
        if demo.overlay:
            _overlay(canvas, win, demo, renderer, fps, frame_ms)
        win.ctx.finish() if args.headless else None
        frame_ms += ((time.perf_counter() - t1) * 1000 - frame_ms) * 0.05
        win.present()
        frames += 1
        if args.headless and frames >= args.frames:
            out = Path(args.out)
            _save(win, out)
            print(f"saved {out} ({frames} frames, last frame {frame_ms:.0f} ms on this renderer)")
            running = False
    canvas.release()


def _overlay(canvas, win, demo, renderer, fps, frame_ms) -> None:
    w, h = win.size
    lines = [f"{fps:5.1f} fps · {frame_ms:5.2f} ms CPU+GPU submit", renderer, *demo.stats(), *demo.help_lines,
             "F3 hide · F11 fullscreen · F12 screenshot · Esc quit"]
    canvas.begin(win.screen, (w, h), scale=h / 1080)
    box_h = 30 + 30 * len(lines)
    canvas.rect(24, 24, 760, box_h, (10, 12, 18, 190), radius=16, border=1, border_color=(255, 255, 255, 30))
    for i, line in enumerate(lines):
        canvas.text(line, 44, 60 + i * 30, 20 if i else 22, (240, 240, 246) if i == 0 else (180, 186, 204),
                    weight="semibold" if i == 0 else "regular")
    canvas.end()


def _save(win, path: Path) -> None:
    w, h = win.size
    img = np.frombuffer(win.read(), np.uint8).reshape(h, w, 3)
    pygame.image.save(pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (w, h), "RGB"), str(path))
    print(f"screenshot: {path}")
