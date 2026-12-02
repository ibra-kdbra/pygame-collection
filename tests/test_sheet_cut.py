"""The sprite sheet slicer in tools/."""

import importlib.util
from pathlib import Path

import pygame
import pytest

_spec = importlib.util.spec_from_file_location("sheet_cut", Path(__file__).parents[1] / "tools" / "sheet_cut.py")
sheet_cut = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sheet_cut)


def _sheet(tmp_path):
    """A 4x2 sheet of 16 px cells; the last cell is left transparent."""
    s = pygame.Surface((64, 32), pygame.SRCALPHA)
    for i in range(7):
        c, r = i % 4, i // 4
        pygame.draw.circle(s, (40 * i, 200, 90, 255), (c * 16 + 8, r * 16 + 8), 5)
    path = tmp_path / "hero sheet.png"
    pygame.image.save(s, str(path))
    return path


def test_tile_grid_and_empty_cells(tmp_path):
    src = _sheet(tmp_path)
    assert sheet_cut.main([str(src), str(tmp_path / "a"), "--tile", "16x16"]) == 0
    files = sorted((tmp_path / "a").glob("*.png"))
    assert len(files) == 7 and files[0].name == "hero_sheet_000.png"
    assert sheet_cut.main([str(src), str(tmp_path / "b"), "--grid", "4x2", "--keep-empty", "--scale", "2"]) == 0
    files = sorted((tmp_path / "b").glob("*.png"))
    assert len(files) == 8 and pygame.image.load(str(files[0])).get_size() == (32, 32)


def test_auto_detection_and_rects(tmp_path):
    src = _sheet(tmp_path)
    sheet = pygame.image.load(str(src))
    rects = sheet_cut.auto_rects(sheet)
    assert len(rects) == 7
    assert [r.centerx // 16 for r in rects[:4]] == [0, 1, 2, 3]  # reading order
    assert sheet_cut.main([str(src), str(tmp_path / "c"), "--rect", "0,0,16,16", "--rect", "16,0,16,16",
                           "--size", "8x8", "--name", "pick"]) == 0
    assert sorted(p.name for p in (tmp_path / "c").glob("*.png")) == ["pick_000.png", "pick_001.png"]


@pytest.mark.parametrize("args", [
    ["--tile", "0x16"], ["--grid", "100x100"], ["--rect", "60,0,16,16"], ["--rect", "nope"],
    ["--tile", "16x16", "--scale", "0"], ["--tile", "16x16", "--name", "../evil"],
])
def test_bad_arguments_are_refused(tmp_path, args):
    src = _sheet(tmp_path)
    assert sheet_cut.main([str(src), str(tmp_path / "out"), *args]) == 2


def test_never_overwrites_without_force(tmp_path):
    src = _sheet(tmp_path)
    out = str(tmp_path / "d")
    assert sheet_cut.main([str(src), out, "--tile", "16x16"]) == 0
    assert sheet_cut.main([str(src), out, "--tile", "16x16"]) == 2
    assert sheet_cut.main([str(src), out, "--tile", "16x16", "--force"]) == 0
    bad = tmp_path / "notes.txt"
    bad.write_text("x")
    assert sheet_cut.main([str(bad), out, "--auto"]) == 2
