import io

import pygame
import pytest

from arcadium.gfx import text, typeface


@pytest.fixture(scope="module", autouse=True)
def _font():
    pygame.font.init()
    yield


@pytest.mark.parametrize("weight", sorted(typeface.WEIGHTS))
def test_every_weight_loads_and_covers_its_glyphs(weight):
    data = typeface.font_bytes(weight)
    assert data[:4] == b"\0\1\0\0"
    f = pygame.font.Font(io.BytesIO(data), 40)
    for ch in typeface.GLYPHS:
        img = f.render(ch, True, (255, 255, 255))
        if ch != " ":
            assert img.get_bounding_rect().w > 0, (weight, ch)


def test_cap_height_and_baseline():
    f = pygame.font.Font(io.BytesIO(typeface.font_bytes("regular")), 100)
    box = f.render("H", True, (255, 255, 255)).get_bounding_rect()
    assert abs(box.h - 70) <= 2
    assert abs(box.bottom - f.get_ascent()) <= 1


def test_heavier_weights_are_darker():
    ink = []
    for w in ("regular", "medium", "semibold", "bold"):
        f = pygame.font.Font(io.BytesIO(typeface.font_bytes(w)), 60)
        img = f.render("Hamburg", True, (255, 255, 255))
        ink.append(sum(pygame.mask.from_surface(img, 128).count() for _ in [0]))
    assert ink == sorted(ink) and ink[0] < ink[-1]


def test_display_text_sits_on_its_cap_rect():
    surf = pygame.Surface((400, 120), pygame.SRCALPHA)
    rect = text.draw_vtext(surf, "HELLO", (20, 30), 24, (255, 255, 255))
    ink = surf.get_bounding_rect()
    assert abs(ink.top - rect.top) <= 1 and abs(ink.bottom - rect.bottom) <= 2
    assert abs(text.measure("HELLO", 24) - text.vtext("HELLO", 24).get_width()) <= 2
    centred = pygame.Surface((400, 120), pygame.SRCALPHA)
    text.draw_vtext(centred, "MIDDLE", (200, 60), 20, (255, 255, 255), anchor="center")
    assert abs(centred.get_bounding_rect().centery - 60) <= 2


def test_all_caps_labels_are_tracked():
    f, _px, _extra = text._setup("SCORE", 14, 0.9, 1.55)
    assert text.measure("SCORE", 14) >= f.size("SCORE")[0] + 4
    g, _px, _extra = text._setup("Score", 14, 0.9, 1.55)
    assert text.measure("Score", 14) == g.size("Score")[0]
