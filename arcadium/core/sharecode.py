"""Level share codes: a saved level as one line of text that can be pasted anywhere.

A code looks like ``ARC1-rebound-eNqrVkrOz...``: a version, the game it belongs
to, then the level's JSON compressed with zlib and written in URL-safe base64
with a CRC-32 at the end. Codes come from strangers, so decoding is defensive:
the text, the compressed data and the inflated JSON all have hard size limits,
and the result is only a plain dict. The game still validates it as a level
(``TileMap.from_dict``) before anything uses it.
"""

from __future__ import annotations

import base64
import binascii
import json
import zlib

PREFIX = "ARC"
VERSION = 1
MAX_CODE_CHARS = 64_000      # far beyond the largest level the editor can make
MAX_JSON_BYTES = 256_000     # inflated size cap: a tiny code cannot expand into a huge blob


class ShareCodeError(ValueError):
    """The text is not a usable level code. ``str(err)`` is a sentence for the player."""


def encode(game_id: str, level: dict) -> str:
    raw = json.dumps(level, separators=(",", ":"), sort_keys=True).encode("utf-8")
    body = zlib.compress(raw, 9)
    crc = zlib.crc32(game_id.encode("ascii") + body).to_bytes(4, "big")
    text = base64.urlsafe_b64encode(body + crc).decode("ascii").rstrip("=")
    return f"{PREFIX}{VERSION}-{game_id}-{text}"


def looks_like_code(text) -> bool:
    return isinstance(text, str) and text.strip().upper().startswith(PREFIX)


def decode(code: str, game_id: str) -> dict:
    """Turn a pasted code back into level data, or raise ShareCodeError."""
    if not isinstance(code, str):
        raise ShareCodeError("That is not a level code.")
    if len(code) > MAX_CODE_CHARS * 2:
        raise ShareCodeError("That code is far too long to be a level.")
    code = "".join(code.split())          # chat apps wrap long lines; whitespace never belongs to a code
    if not code:
        raise ShareCodeError("Paste a level code first.")
    if len(code) > MAX_CODE_CHARS:
        raise ShareCodeError("That code is far too long to be a level.")
    head, _, rest = code.partition("-")
    tag, _, text = rest.partition("-")
    if not head.upper().startswith(PREFIX) or not text:
        raise ShareCodeError("That is not a level code.")
    if head[len(PREFIX):] != str(VERSION):
        raise ShareCodeError("That code comes from a newer version of Arcadium.")
    if tag != game_id:
        raise ShareCodeError("That code is a level for a different game.")
    try:
        blob = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        raise ShareCodeError("That code is damaged. Copy it again in full.") from None
    if len(blob) < 8:
        raise ShareCodeError("That code is damaged. Copy it again in full.")
    body, crc = blob[:-4], blob[-4:]
    if zlib.crc32(game_id.encode("ascii") + body).to_bytes(4, "big") != crc:
        raise ShareCodeError("That code is damaged. Copy it again in full.")
    inflater = zlib.decompressobj()
    try:
        raw = inflater.decompress(body, MAX_JSON_BYTES)
    except zlib.error:
        raise ShareCodeError("That code is damaged. Copy it again in full.") from None
    if inflater.unconsumed_tail or not inflater.eof:
        raise ShareCodeError("That level is too big to load.")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise ShareCodeError("That code is damaged. Copy it again in full.") from None
    if not isinstance(data, dict):
        raise ShareCodeError("That code does not hold a level.")
    return data


# --------------------------------------------------------------------------- clipboard
def copy_text(text: str) -> bool:
    """Put ``text`` on the system clipboard. Returns False when that is not possible."""
    from ..config import IS_WEB

    if IS_WEB:
        try:
            import platform as web  # pygbag exposes the browser window here

            web.window.navigator.clipboard.writeText(text)
            return True
        except Exception:
            return False
    try:
        import pygame

        pygame.scrap.put_text(text)
        return True
    except Exception:
        return False


def paste_text() -> str:
    """Text from the system clipboard, or "" when there is none or it cannot be read."""
    from ..config import IS_WEB

    if IS_WEB:
        try:
            import platform as web

            # browsers only hand over the clipboard on a user gesture; a prompt box always works
            got = web.window.prompt("Paste a level code")
            return str(got) if got else ""
        except Exception:
            return ""
    try:
        import pygame

        if pygame.scrap.has_text():
            return pygame.scrap.get_text() or ""
    except Exception:
        return ""
    return ""
