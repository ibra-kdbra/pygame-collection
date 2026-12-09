"""Level share codes: the codec, its defences, and the copy / paste screens."""

import base64
import json
import zlib

import pygame
import pytest

from arcadium.core import sharecode
from arcadium.core.sharecode import ShareCodeError, decode, encode
from arcadium.games.base import discover
from arcadium.ui.share import ShareOverlay

GAMES = {g.id: g for g in discover()}


def key(k, mod=0):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod, unicode="", scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=mod, unicode="", scancode=0))


def _raw_code(game_id, payload: bytes) -> str:
    """A code with a valid checksum around arbitrary compressed bytes."""
    crc = zlib.crc32(game_id.encode() + payload).to_bytes(4, "big")
    text = base64.urlsafe_b64encode(payload + crc).decode().rstrip("=")
    return f"ARC1-{game_id}-{text}"


def _template(game_id):
    if game_id == "rebound":
        from arcadium.games.rebound.game import new_template

        return new_template()
    from arcadium.games.jungle_leap.game import blank_level

    return blank_level()


def _loader(game_id):
    if game_id == "rebound":
        from arcadium.games.rebound.game import load_level

        return load_level
    from arcadium.games.jungle_leap.game import load_map

    return load_map


# --------------------------------------------------------------------------- codec
@pytest.mark.parametrize("game_id", ["rebound", "jungle_leap"])
def test_round_trip(game_id):
    level = _template(game_id)
    code = encode(game_id, level.to_dict())
    assert code.startswith(f"ARC1-{game_id}-")
    assert len(code) < 400
    back = _loader(game_id)(decode(code, game_id))
    assert back is not None
    assert back.to_dict() == level.to_dict()
    # line breaks and spaces from chat apps are ignored
    wrapped = "  " + "\n".join(code[i:i + 40] for i in range(0, len(code), 40)) + " \n"
    assert decode(wrapped, game_id) == decode(code, game_id)


def test_rejects_bad_codes():
    code = encode("rebound", _template("rebound").to_dict())
    cases = {
        "": "Paste a level code first.",
        "hello there": "That is not a level code.",
        code.replace("ARC1", "ARC9", 1): "newer version",
        code: "different game",           # decoded as jungle_leap below
    }
    for text, msg in cases.items():
        with pytest.raises(ShareCodeError, match=msg):
            decode(text, "jungle_leap" if text == code else "rebound")
    tail = code.rsplit("-", 1)[1]
    flipped = code[:-len(tail)] + ("A" if tail[0] != "A" else "B") + tail[1:]
    for broken in (flipped, code[:-6], code + "AAAA", code[:-1] + "!"):
        with pytest.raises(ShareCodeError, match="damaged"):
            decode(broken, "rebound")
    with pytest.raises(ShareCodeError, match="too long"):
        decode("ARC1-rebound-" + "A" * (sharecode.MAX_CODE_CHARS + 10), "rebound")
    with pytest.raises(ShareCodeError):
        decode(None, "rebound")


def test_decompression_bomb_is_refused():
    bomb = zlib.compress(b"[" + b"0," * 3_000_000 + b"0]", 9)
    code = _raw_code("rebound", bomb)
    assert len(code) < sharecode.MAX_CODE_CHARS
    with pytest.raises(ShareCodeError, match="too big"):
        decode(code, "rebound")


def test_only_objects_come_back():
    for payload in (b"[1,2,3]", b'"level"', b"not json", b"\xff\xfe"):
        with pytest.raises(ShareCodeError):
            decode(_raw_code("rebound", zlib.compress(payload)), "rebound")


@pytest.mark.parametrize("game_id", ["rebound", "jungle_leap"])
def test_valid_code_with_a_hostile_level_is_rejected_by_the_game(game_id):
    load = _loader(game_id)
    for data in ({"cols": 99999, "rows": 3, "tiles": []},
                 {"cols": 2, "rows": 1, "tiles": ["~~"]},
                 {**_template(game_id).to_dict(), "entities": [{"type": "boss_of_everything", "c": 1, "r": 1}]},
                 {**_template(game_id).to_dict(), "entities": [{"type": "start", "c": 9999, "r": 1}]}):
        assert load(decode(encode(game_id, data), game_id)) is None


# --------------------------------------------------------------------------- screens
def _open_create(app, game_id):
    info = GAMES[game_id]
    app.launch(info, "Create")
    app.step(5)
    scene = app.current_game
    picker = scene.picker
    assert picker is not None and picker.share_id == game_id
    return scene, picker


@pytest.mark.parametrize("game_id", ["rebound", "jungle_leap"])
def test_copy_then_paste_into_a_free_slot(app, game_id):
    scene, picker = _open_create(app, game_id)
    picker.store["slot1"] = _template(game_id).to_dict()
    picker.refresh()
    picker.sel = 0

    key(pygame.K_c)
    app.step(20)
    share = app.top
    assert isinstance(share, ShareOverlay) and share.mode == "copy"
    code = share.text
    assert decode(code, game_id) == picker.store["slot1"]
    assert pygame.scrap.get_text() == code
    key(pygame.K_ESCAPE)
    app.step(20)
    assert app.top is scene

    pygame.scrap.put_text("  " + code + "\n")
    key(pygame.K_v)
    app.step(20)
    paste = app.top
    assert isinstance(paste, ShareOverlay) and paste.mode == "paste"
    assert paste.slot_index == 1 and not paste.replaces       # slot 1 is taken, slot 2 is free
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LCTRL, mod=pygame.KMOD_LCTRL, unicode="",
                                         scancode=0))
    key(pygame.K_v, pygame.KMOD_LCTRL)
    app.step(3)
    assert paste.level is not None and paste.ok
    key(pygame.K_RETURN)
    app.step(30)
    assert app.top is scene
    assert picker.store["slot2"] == picker.store["slot1"]
    assert picker.sel == 1


def test_paste_reports_problems_and_never_saves(app):
    scene, picker = _open_create(app, "rebound")
    picker.import_code()
    app.step(20)
    paste = app.top
    assert not paste.import_btn.enabled
    other = encode("jungle_leap", _template("jungle_leap").to_dict())
    pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text=other))
    app.step(3)
    assert "different game" in paste.message and not paste.import_btn.enabled
    key(pygame.K_DELETE)
    app.step(2)
    assert paste.text == "" and paste.message == ""
    pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text="ARC1-rebound-qqqq"))
    app.step(3)
    assert "damaged" in paste.message
    key(pygame.K_RETURN)
    app.step(30)
    assert not picker.store


def test_paste_over_a_full_set_asks_first(app):
    scene, picker = _open_create(app, "rebound")
    level = _template("rebound").to_dict()
    for name in picker.names:
        picker.store[name] = json.loads(json.dumps(level))
    picker.refresh()
    picker.sel = 2
    picker.import_code()
    app.step(20)
    paste = app.top
    assert paste.replaces and paste.slot_index == 2
    changed = dict(level, meta={"note": "shared"})
    paste.set_text(encode("rebound", changed))
    key(pygame.K_RETURN)
    app.step(30)
    from arcadium.hub.overlays import ConfirmOverlay

    assert isinstance(app.top, ConfirmOverlay)
    assert picker.store["slot3"] == level                      # nothing changes until confirmed
