"""Generate the game catalogue from the game registry.

    python tools/gen_docs.py            # rewrite docs/GAMES.md and the table in README.md
    python tools/gen_docs.py --media    # also render docs/media/launcher.png and docs/media/games.jpg

The README table lives between the markers ``<!-- games:start -->`` and
``<!-- games:end -->``; everything else in the README is left untouched.
"""

from __future__ import annotations

import os
import random
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from arcadium.games.base import discover  # noqa: E402
from arcadium.gfx import theme  # noqa: E402

START, END = "<!-- games:start -->", "<!-- games:end -->"


def _controls(info) -> str:
    return "; ".join(f"{keys}: {action}" for keys, action in info.controls if "pause" not in action.lower())


def catalogue_md(games) -> str:
    lines = ["# Game catalogue", "",
             "Every game is original: code, art, sound and levels are made from scratch for this project.",
             "Games marked with a legacy title replace an older prototype that used to live in this repository.",
             ""]
    for cat in theme.CATEGORY_ORDER:
        group = [g for g in games if g.category == cat]
        if not group:
            continue
        label = theme.CATEGORIES[cat][0]
        lines += [f"## {label} ({len(group)})", "", "| Game | What it is | Modes | Controls | Replaces |",
                  "|---|---|---|---|---|"]
        for g in group:
            modes = ", ".join(g.modes) if g.modes else "—"
            lines.append(f"| **{g.title}** | {g.tagline} | {modes} | {_controls(g)} | {g.replaces or 'new'} |")
        lines.append("")
    return "\n".join(lines)


def readme_table(games) -> str:
    rows = ["| Game | Category | What it is |", "|---|---|---|"]
    for g in games:
        rows.append(f"| **{g.title}** | {theme.CATEGORIES[g.category][0]} | {g.tagline} |")
    return "\n".join(rows)


def write_docs(games) -> None:
    (ROOT / "docs" / "GAMES.md").write_text(catalogue_md(games) + "\n", encoding="utf-8")
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    if START in text and END in text:
        head, rest = text.split(START, 1)
        _, tail = rest.split(END, 1)
        text = f"{head}{START}\n{readme_table(games)}\n{END}{tail}"
        readme.write_text(text, encoding="utf-8")
    print(f"catalogue: {len(games)} games")


def render_media(games) -> None:
    """Launcher screenshot plus a contact sheet of every game mid-play."""
    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.shell.home import ShellHome

    out = ROOT / "docs" / "media"
    out.mkdir(parents=True, exist_ok=True)
    app = App(headless=True, audio=False, engine=True, storage=Storage(memory=True), window_size=(1920, 1080))
    home = ShellHome(app)
    app.push(home, fade=False)
    while not (home.tiles and home.pictures.lit):    # the pictures are read on other threads
        app.step(1)
    app.step(120)
    img = app.engine.read()
    pygame.image.save(pygame.image.frombytes(img.tobytes(), (img.shape[1], img.shape[0]), "RGB"), str(out / "launcher.png"))
    app.release_scenes()

    cols = 4
    tw, th = 320, 180
    rows = (len(games) + cols - 1) // cols
    sheet = pygame.Surface((cols * tw + (cols + 1) * 8, rows * th + (rows + 1) * 8))
    sheet.fill(theme.BG)
    for i, g in enumerate(games):
        app = App(headless=True, storage=Storage(memory=True))
        app.launch(g, g.modes[g.default_mode] if g.modes else None)
        game = app.top
        rng = random.Random(i)
        best = None
        for f in range(240):
            if f % 9 == 0:
                k = rng.choice([pygame.K_SPACE, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_RETURN])
                pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
                pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))
            app.step(1)
            # Keep the latest frame of actual play; scripted input can end short games early.
            if app.top is game and not getattr(game, "over", False):
                best = app.screen.copy()
            elif best is not None and f > 60:
                break
        shot = pygame.transform.smoothscale(best or app.screen, (tw, th))
        r, c = divmod(i, cols)
        sheet.blit(shot, (8 + c * (tw + 8), 8 + r * (th + 8)))
    pygame.image.save(sheet, str(out / "games.jpg"))  # JPEG keeps the big sheet small
    print(f"media written to {out}")


def main() -> int:
    pygame.init()
    pygame.display.set_mode((1, 1))
    games = discover()
    write_docs(games)
    if "--media" in sys.argv:
        render_media(games)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
