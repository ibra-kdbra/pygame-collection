"""Render screenshots of the launcher, overlays and games for visual QA.

Usage:
    python tools/qa_shots.py OUT_DIR [game_id ...] [--hub] [--frames N]

Runs headless; nothing is written outside OUT_DIR.
"""

from __future__ import annotations

import os
import random
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame  # noqa: E402

from arcadium.app import App  # noqa: E402
from arcadium.core.storage import Storage  # noqa: E402
from arcadium.games.base import by_id, discover  # noqa: E402


def key(k, up=True):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
    if up:
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))


def click(pos):
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(4, 4), buttons=(0, 0, 0), touch=False))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=False))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False))


def save(app, out: Path, name: str):
    pygame.image.save(app.screen, str(out / f"{name}.png"))


def hub_shots(out: Path):
    from arcadium.hub.home import HomeScene
    from arcadium.hub.settings import SettingsOverlay
    from arcadium.hub.splash import SplashScene

    app = App(headless=True, storage=Storage(memory=True))
    home = app.push(HomeScene(app))
    splash = app.push(SplashScene(app))
    app.step(150)
    save(app, out, "hub_splash")
    app.pop(splash)
    app.step(40)
    key(pygame.K_RIGHT)
    app.step(30)
    save(app, out, "hub_home")
    for _ in range(5):
        key(pygame.K_DOWN)
        app.step(4)
    app.step(30)
    save(app, out, "hub_home_scrolled")
    key(pygame.K_e)
    app.step(40)
    save(app, out, "hub_tab_arcade")
    home.set_tab(len(__import__("arcadium.hub.home", fromlist=["TABS"]).TABS) - 1)
    app.step(40)
    save(app, out, "hub_empty_favorites")
    home.set_tab(0)
    app.push(SettingsOverlay(app))
    app.step(40)
    save(app, out, "hub_settings")


def game_shots(out: Path, info, frames: int):
    from arcadium.hub.overlays import HelpOverlay, PauseOverlay

    app = App(headless=True, storage=Storage(memory=True))
    from arcadium.hub.home import HomeScene

    app.push(HomeScene(app))
    rng = random.Random(7)
    for mode in info.modes or [None]:
        tag = f"{info.id}" + (f"_{mode.lower().replace(' ', '')}" if mode else "")
        app.launch(info, mode)
        app.step(20)
        save(app, out, f"{tag}_0start")
        held = []
        for f in range(frames):
            if f % 20 == 0:
                for k in held:
                    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))
                held = [rng.choice([pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN])]
                for k in held:
                    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
            if f % 9 == 0:
                key(rng.choice([pygame.K_SPACE, pygame.K_z, pygame.K_x]))
            if f % 23 == 0:
                click((rng.randint(200, 1080), rng.randint(120, 640)))
            app.step()
            if f == frames // 2:
                save(app, out, f"{tag}_1mid")
            if app.top is not app.current_game:
                break
        app.step(60)
        save(app, out, f"{tag}_2end")
        if mode == (info.modes or [None])[0]:
            app.launch(info, mode)
            app.step(30)
            app.push(PauseOverlay(app, app.current_game))
            app.step(30)
            save(app, out, f"{tag}_3pause")
            app.push(HelpOverlay(app, info, blur=False))
            app.step(30)
            save(app, out, f"{tag}_4help")
        app.back_to_hub()
        app.step(5)


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Render screenshots of the launcher, overlays and games.")
    parser.add_argument("out", type=Path, help="folder for the PNG files")
    parser.add_argument("games", nargs="*", help="game ids (default: every game)")
    parser.add_argument("--hub", action="store_true", help="also capture the launcher and shared overlays")
    parser.add_argument("--frames", type=int, default=600, help="frames to simulate per mode")
    args = parser.parse_args()
    if args.out.name.startswith("-"):
        parser.error("the output folder must not start with '-'")
    args.out.mkdir(parents=True, exist_ok=True)
    if args.hub:
        hub_shots(args.out)
    ids = args.games or ([] if args.hub else [g.id for g in discover()])
    for gid in ids:
        info = by_id(gid)
        if info is None:
            print("unknown", gid)
            continue
        game_shots(args.out, info, max(1, args.frames))
        print("shot", gid)


if __name__ == "__main__":
    main()
