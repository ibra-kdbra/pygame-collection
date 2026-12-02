"""Slice a sprite sheet into separate images.

    python tools/sheet_cut.py sheet.png out/ --tile 32x32            # fixed-size cells
    python tools/sheet_cut.py sheet.png out/ --grid 8x4              # columns x rows
    python tools/sheet_cut.py sheet.png out/ --rect 0,0,48,64 --rect 48,0,48,64
    python tools/sheet_cut.py sheet.png out/ --auto                   # one image per separate sprite
    python tools/sheet_cut.py sheet.png out/ --tile 16x16 --scale 4   # enlarge pixel art crisply

Cells that are completely transparent are skipped unless ``--keep-empty`` is given.
Existing files are never overwritten unless ``--force`` is given. Only pygame-ce is
needed; no window is opened.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

MAX_SIDE = 16384      # refuse absurd images instead of exhausting memory
MAX_PIECES = 10000
FORMATS = {".png", ".bmp", ".tga", ".jpg", ".jpeg"}


class CutError(ValueError):
    """Bad arguments or an image that cannot be cut as asked."""


def _pair(text: str, name: str) -> tuple[int, int]:
    try:
        a, b = text.lower().split("x")
        w, h = int(a), int(b)
    except ValueError:
        raise CutError(f"{name} must look like 32x32, got {text!r}") from None
    if w <= 0 or h <= 0:
        raise CutError(f"{name} must be positive, got {text!r}")
    return w, h


def _rect(text: str) -> pygame.Rect:
    try:
        x, y, w, h = (int(v) for v in text.split(","))
    except ValueError:
        raise CutError(f"--rect must look like x,y,w,h, got {text!r}") from None
    if w <= 0 or h <= 0 or x < 0 or y < 0:
        raise CutError(f"--rect needs a positive size inside the image, got {text!r}")
    return pygame.Rect(x, y, w, h)


def tile_rects(size, tile, margin=0, spacing=0) -> list[pygame.Rect]:
    """Cells of a fixed size, left to right then top to bottom."""
    sw, sh = size
    tw, th = tile
    rects = []
    y = margin
    while y + th <= sh - margin:
        x = margin
        while x + tw <= sw - margin:
            rects.append(pygame.Rect(x, y, tw, th))
            x += tw + spacing
        y += th + spacing
    return rects


def grid_rects(size, cols, rows, margin=0, spacing=0) -> list[pygame.Rect]:
    """Split into an exact number of columns and rows."""
    sw, sh = size
    tw = (sw - margin * 2 - spacing * (cols - 1)) // cols
    th = (sh - margin * 2 - spacing * (rows - 1)) // rows
    if tw <= 0 or th <= 0:
        raise CutError(f"a {cols}x{rows} grid does not fit a {sw}x{sh} image")
    return tile_rects(size, (tw, th), margin, spacing)


def auto_rects(sheet: pygame.Surface, min_size=2, pad=0) -> list[pygame.Rect]:
    """Bounding boxes of separate non-transparent shapes, in reading order."""
    mask = pygame.mask.from_surface(sheet, 1)
    bounds = [r for r in mask.get_bounding_rects() if r.w >= min_size and r.h >= min_size]
    area = sheet.get_rect()
    bounds = [r.inflate(pad * 2, pad * 2).clip(area) for r in bounds]
    # Reading order: group into rows by vertical overlap, then left to right.
    bounds.sort(key=lambda r: (r.y, r.x))
    rows: list[list[pygame.Rect]] = []
    for r in bounds:
        if rows and r.y < max(b.bottom for b in rows[-1]) - min(b.h for b in rows[-1]) // 2:
            rows[-1].append(r)
        else:
            rows.append([r])
    return [r for row in rows for r in sorted(row, key=lambda b: b.x)]


def is_empty(piece: pygame.Surface) -> bool:
    return pygame.mask.from_surface(piece, 1).count() == 0


def cut(sheet: pygame.Surface, rects, scale=1.0, size=None, smooth=False, keep_empty=False) -> list[pygame.Surface]:
    area = sheet.get_rect()
    pieces = []
    for r in rects:
        if not area.contains(r):
            raise CutError(f"rectangle {tuple(r)} is outside the {area.w}x{area.h} image")
        piece = sheet.subsurface(r).copy()
        if not keep_empty and is_empty(piece):
            continue
        target = size or (max(1, round(r.w * scale)), max(1, round(r.h * scale)))
        if target != piece.get_size():
            resize = pygame.transform.smoothscale if smooth else pygame.transform.scale
            piece = resize(piece, target)
        pieces.append(piece)
    return pieces


def load(path: Path) -> pygame.Surface:
    if path.suffix.lower() not in FORMATS:
        raise CutError(f"unsupported image type {path.suffix!r}; use one of {', '.join(sorted(FORMATS))}")
    try:
        img = pygame.image.load(str(path))
    except (pygame.error, FileNotFoundError) as err:
        raise CutError(f"could not read {path}: {err}") from None
    if max(img.get_size()) > MAX_SIDE:
        raise CutError(f"image is larger than {MAX_SIDE} px on a side")
    return img.convert_alpha() if pygame.display.get_surface() else img


def save(pieces, out_dir: Path, stem: str, force=False) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    digits = max(3, len(str(len(pieces) - 1)))
    paths = [out_dir / f"{stem}_{i:0{digits}d}.png" for i in range(len(pieces))]
    clash = [p for p in paths if p.exists()]
    if clash and not force:
        raise CutError(f"{clash[0]} already exists (use --force to overwrite)")
    for piece, path in zip(pieces, paths, strict=True):
        pygame.image.save(piece, str(path))
    return paths


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Slice a sprite sheet into separate images.")
    p.add_argument("sheet", type=Path, help="sprite sheet image (png, bmp, tga, jpg)")
    p.add_argument("out", type=Path, help="folder for the pieces")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--tile", help="cell size, e.g. 32x32")
    how.add_argument("--grid", help="columns x rows, e.g. 8x4")
    how.add_argument("--rect", action="append", help="x,y,w,h; repeat for several pieces")
    how.add_argument("--auto", action="store_true", help="find separate sprites by transparency")
    p.add_argument("--margin", type=int, default=0, help="border around the whole sheet (tile/grid)")
    p.add_argument("--spacing", type=int, default=0, help="gap between cells (tile/grid)")
    p.add_argument("--pad", type=int, default=0, help="extra pixels around each sprite (auto)")
    p.add_argument("--scale", type=float, default=1.0, help="resize factor for every piece")
    p.add_argument("--size", help="resize every piece to exactly WxH")
    p.add_argument("--smooth", action="store_true", help="smooth resizing instead of crisp pixels")
    p.add_argument("--keep-empty", action="store_true", help="also save fully transparent cells")
    p.add_argument("--name", help="file name prefix (default: the sheet's name)")
    p.add_argument("--force", action="store_true", help="overwrite existing files")
    return p


def run(argv=None) -> list[Path]:
    args = build_parser().parse_args(argv)
    if not 0 < args.scale <= 16:
        raise CutError("--scale must be between 0 and 16")
    if min(args.margin, args.spacing, args.pad) < 0:
        raise CutError("--margin, --spacing and --pad cannot be negative")
    size = _pair(args.size, "--size") if args.size else None
    pygame.display.init()
    pygame.display.set_mode((1, 1))
    sheet = load(args.sheet)
    if args.tile:
        rects = tile_rects(sheet.get_size(), _pair(args.tile, "--tile"), args.margin, args.spacing)
    elif args.grid:
        cols, rows = _pair(args.grid, "--grid")
        rects = grid_rects(sheet.get_size(), cols, rows, args.margin, args.spacing)
    elif args.rect:
        rects = [_rect(r) for r in args.rect]
    else:
        rects = auto_rects(sheet, pad=args.pad)
    if not rects:
        raise CutError("nothing to cut: the cells do not fit the image")
    if len(rects) > MAX_PIECES:
        raise CutError(f"that would make {len(rects)} pieces (limit {MAX_PIECES})")
    pieces = cut(sheet, rects, args.scale, size, args.smooth, args.keep_empty)
    if args.name and not args.name.replace("-", "").replace("_", "").isalnum():
        raise CutError("--name may only use letters, digits, - and _")
    stem = args.name or "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in args.sheet.stem) or "piece"
    return save(pieces, args.out, stem, args.force)


def main(argv=None) -> int:
    try:
        paths = run(argv)
    except CutError as err:
        print(f"sheet_cut: {err}", file=sys.stderr)
        return 2
    print(f"saved {len(paths)} piece{'s' if len(paths) != 1 else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
