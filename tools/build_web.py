"""Build the browser version of Arcadium with pygbag.

Only the game package and the entry script are staged, so legacy folders,
tests and tooling never end up in the published bundle.

    python tools/build_web.py            # -> web/arcadium/build/web/  (index.html + arcadium.apk)
    python tools/build_web.py --serve    # build, then serve on http://localhost:8000

Requires ``pip install pygbag``. The first build downloads pygbag's runtime
template from its CDN.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess  # noqa: S404 - runs the local pygbag build only
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# pygbag names the bundle after this folder, hence "arcadium".
STAGE = ROOT / "web" / "arcadium"

# All sound is synthesised with numpy; in the browser pygbag fetches it from
# its package index. zengl (about 36 KB) backs the experimental GPU effects,
# switched on with ?gpu=1. Declared with the PEP 723 header pygbag reads.
HEADER = '''# /// script
# dependencies = [
#   "pygame-ce",
#   "numpy",
#   "zengl",
# ]
# ///
'''


def make_icon(path: Path) -> None:
    """Render the window icon to a PNG for the page favicon."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    sys.path.insert(0, str(ROOT))
    import pygame

    pygame.init()
    pygame.display.set_mode((1, 1))
    from arcadium.app import _make_icon

    pygame.image.save(pygame.transform.smoothscale(_make_icon(), (64, 64)), str(path))
    pygame.quit()


def write_fonts(folder: Path) -> None:
    """Ship the typeface as .ttf files so the browser build skips generating it at startup."""
    sys.path.insert(0, str(ROOT))
    from arcadium.gfx import typeface

    typeface.write_files(folder)


def stage() -> Path:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)
    shutil.copytree(ROOT / "arcadium", STAGE / "arcadium",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    (STAGE / "main.py").write_text(HEADER + src, encoding="utf-8")
    make_icon(STAGE / "favicon.png")
    write_fonts(STAGE / "arcadium" / "gfx" / "fonts")
    return STAGE


SITE_URL = "https://ibra-kdbra.github.io/pygame-collection/"
DESCRIPTION = ("{n} original arcade, action, puzzle, classic and 3D games in one launcher, "
               "written in Python with pygame-ce and playable in the browser.")

# pygbag's default page is grey with a green "Ready to start" box. These
# replacements give it Arcadium's own colours (arcadium/gfx/theme.py) and add
# link-preview tags; {n} becomes the number of games. Each one must match
# exactly once, so a pygbag upgrade that changes the page fails the build
# instead of shipping it half-styled. The prompt text stays ASCII because
# pygbag's bridge from Python to the page garbles anything else.
PAGE_EDITS = [
    ('platform.document.body.style.background = "#7f7f7f"',
     'platform.document.body.style.background = "#0d0d10"'),
    ('msg  = "Ready to start ! Please click/touch page"',
     'msg  = "Click or tap to play"'),
    ("    <title>Arcadium</title>",
     f"""    <title>Arcadium: {{n}} games in your browser</title>
    <meta name="description" content="{DESCRIPTION}">
    <meta property="og:type" content="website">
    <meta property="og:url" content="{SITE_URL}">
    <meta property="og:title" content="Arcadium: {{n}} games in your browser">
    <meta property="og:description" content="{DESCRIPTION}">
    <meta property="og:image" content="{SITE_URL}preview.png">
    <meta property="og:image:width" content="1280">
    <meta property="og:image:height" content="640">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="theme-color" content="#0d0d10">"""),
    ("    </style>",
     """        /* Arcadium colours over pygbag's defaults */
        body { background-color: #0d0d10; color: #eeeef2; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
        #status { color: #a0a0ab; font-weight: 600; }
        #progress { accent-color: #ff7a54; }
        #infobox {
            background: #eeeef2;
            color: #111115;
            font: 600 18px system-ui, -apple-system, "Segoe UI", sans-serif;
            padding: 14px 28px;
            border-radius: 14px;
            box-shadow: 0 10px 40px rgba(0, 0, 0, 0.5), 0 0 0 1px rgba(255, 122, 84, 0.35);
            cursor: pointer;
        }
    </style>"""),
]


def brand_page(web: Path) -> None:
    """Restyle pygbag's loading page and add the link-preview image."""
    page = web / "index.html"
    html = page.read_text(encoding="utf-8")
    sys.path.insert(0, str(ROOT))
    from arcadium.games.base import discover

    count = str(len(discover()))
    for old, new in PAGE_EDITS:
        new = new.replace("{n}", count)
        if html.count(old) != 1:
            raise SystemExit(f"pygbag's page changed, cannot restyle it: {old!r} not found exactly once")
        html = html.replace(old, new)
    page.write_text(html, encoding="utf-8")

    # 1280x640 card image, cut from the middle of the launcher screenshot
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    shot = pygame.image.load(str(ROOT / "docs" / "media" / "launcher.png"))
    top = (shot.get_height() - 640) // 2
    pygame.image.save(shot.subsurface((0, top, 1280, 640)), str(web / "preview.png"))


def build(serve: bool = False) -> int:
    stage_dir = stage()
    cmd = [sys.executable, "-m", "pygbag", "--app_name", "arcadium", "--title", "Arcadium",
           "--ume_block", "1", "--icon", "favicon.png"]
    if not serve:
        cmd.append("--build")
    cmd.append(str(stage_dir))
    print("$", " ".join(cmd))
    result = subprocess.run(cmd, cwd=ROOT, check=False)  # noqa: S603 - fixed argument list
    if result.returncode == 0 and not serve:
        brand_page(stage_dir / "build" / "web")
        print(f"\nWeb build ready in {stage_dir / 'build' / 'web'}")
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--serve", action="store_true", help="serve locally after building")
    args = parser.parse_args()
    return build(args.serve)


if __name__ == "__main__":
    raise SystemExit(main())
