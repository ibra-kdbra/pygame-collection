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
# its package index. Declared with the PEP 723 header pygbag reads.
HEADER = '''# /// script
# dependencies = [
#   "pygame-ce",
#   "numpy",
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
        print(f"\nWeb build ready in {stage_dir / 'build' / 'web'}")
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--serve", action="store_true", help="serve locally after building")
    args = parser.parse_args()
    return build(args.serve)


if __name__ == "__main__":
    raise SystemExit(main())
