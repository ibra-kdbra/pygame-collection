"""Radiance ``.hdr`` images (RGBE): high dynamic range pictures such as sky and lighting maps.

Each pixel is stored as three 8-bit mantissas sharing one 8-bit exponent, so
values run far above 1.0 at about 1% precision. ``load_hdr`` returns linear
float32 RGB, top row first. Only the standard ``-Y H +X W`` layout is read.
``save_hdr`` writes the same layout, with or without run-length compression.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

MAX_PIXELS = 1 << 26
_HEADER_LIMIT = 1 << 16


def _parse_header(data: bytes) -> tuple[int, int, int]:
    """Return (height, width, offset of the first scanline)."""
    pos = 0

    def line() -> bytes:
        nonlocal pos
        end = data.find(b"\n", pos, _HEADER_LIMIT)
        if end < 0:
            raise ValueError("malformed HDR header")
        out = data[pos:end]
        pos = end + 1
        return out.rstrip(b"\r")

    if line().strip() not in (b"#?RADIANCE", b"#?RGBE"):
        raise ValueError("not a Radiance HDR file")
    while True:
        text = line().strip()
        if not text:
            break
        if text.startswith(b"#"):
            continue
        key, sep, value = text.partition(b"=")
        if sep and key.strip() == b"FORMAT" and value.strip() != b"32-bit_rle_rgbe":
            raise ValueError(f"unsupported HDR format {value.strip()!r}")
    fields = line().split()
    if len(fields) != 4 or fields[0] != b"-Y" or fields[2] != b"+X":
        raise ValueError("unsupported HDR orientation (only -Y H +X W)")
    try:
        h, w = int(fields[1]), int(fields[3])
    except ValueError as exc:
        raise ValueError("malformed HDR resolution") from exc
    if h <= 0 or w <= 0 or h * w > MAX_PIXELS:
        raise ValueError("bad HDR size")
    return h, w, pos


def _rle_scanline(buf: bytes, pos: int, w: int) -> tuple[bytearray, int]:
    """Decode one new-style RLE scanline (after its 4-byte marker) into planar bytes."""
    line = bytearray(4 * w)
    n_buf = len(buf)
    for c in range(4):
        x = c * w
        end = x + w
        while x < end:
            if pos >= n_buf:
                raise ValueError("truncated HDR data")
            count = buf[pos]
            pos += 1
            if count > 128:
                n = count - 128
                if pos >= n_buf or x + n > end:
                    raise ValueError("bad HDR run")
                line[x:x + n] = buf[pos:pos + 1] * n
                pos += 1
            else:
                if count == 0 or x + count > end or pos + count > n_buf:
                    raise ValueError("bad HDR run")
                line[x:x + count] = buf[pos:pos + count]
                pos += count
            x += n if count > 128 else count
    return line, pos


def load_hdr(source) -> np.ndarray:
    """Read a Radiance HDR (path or bytes) as H x W x 3 float32 linear RGB, top row first."""
    data = bytes(source) if isinstance(source, (bytes, bytearray, memoryview)) else Path(source).read_bytes()
    h, w, pos = _parse_header(data)
    rgbe = np.empty((h, w, 4), np.uint8)
    n_data = len(data)
    can_rle = 8 <= w < 32768
    for y in range(h):
        if pos + 4 > n_data:
            raise ValueError("truncated HDR data")
        if can_rle and data[pos] == 2 and data[pos + 1] == 2 and not data[pos + 2] & 0x80:
            if (data[pos + 2] << 8 | data[pos + 3]) != w:
                raise ValueError("HDR scanline width does not match the header")
            line, pos = _rle_scanline(data, pos + 4, w)
            rgbe[y] = np.frombuffer(line, np.uint8).reshape(4, w).T
        else:
            end = pos + 4 * w
            if end > n_data:
                raise ValueError("truncated HDR data")
            row = np.frombuffer(data, np.uint8, 4 * w, pos).reshape(w, 4)
            if (row[:, :3] == 1).all(axis=1).any():
                raise ValueError("old-style RLE HDR is not supported")
            rgbe[y] = row
            pos = end
    exp = rgbe[..., 3].astype(np.int32) - 136             # value = mantissa * 2^(e - 128 - 8)
    out = np.ldexp(rgbe[..., :3].astype(np.float32), exp[..., None])
    out[rgbe[..., 3] == 0] = 0.0
    return out.astype(np.float32, copy=False)


def _encode_channel(c: np.ndarray, out: bytearray) -> None:
    """Append one channel of a scanline in the new-style RLE format."""
    n = len(c)
    starts = np.concatenate([[0], np.flatnonzero(c[1:] != c[:-1]) + 1])
    lengths = np.diff(np.concatenate([starts, [n]]))
    literal = bytearray()

    def flush() -> None:
        for i in range(0, len(literal), 128):
            piece = literal[i:i + 128]
            out.append(len(piece))
            out.extend(piece)
        literal.clear()

    for s, ln in zip(starts.tolist(), lengths.tolist(), strict=True):
        v = int(c[s])
        if ln >= 4:
            flush()
            while ln > 0:
                k = min(ln, 127)
                out.append(128 + k)
                out.append(v)
                ln -= k
        else:
            literal.extend(bytes([v]) * ln)
    flush()


def save_hdr(path, rgb: np.ndarray, rle: bool = True) -> None:
    """Write H x W x 3 linear RGB as a Radiance HDR file."""
    a = np.asarray(rgb, np.float64)
    if a.ndim != 3 or a.shape[2] != 3:
        raise ValueError(f"expected an H x W x 3 image, got {a.shape}")
    h, w = a.shape[:2]
    a = np.clip(np.nan_to_num(a, nan=0.0, posinf=1e30, neginf=0.0), 0.0, None)
    peak = a.max(axis=2)
    _, exp = np.frexp(peak)                                # peak = mant * 2^exp, mant in [0.5, 1)
    scale = np.where(peak > 1e-32, np.ldexp(1.0, -exp) * 256.0, 0.0)
    rgbe = np.zeros((h, w, 4), np.uint8)
    rgbe[..., :3] = np.clip(np.floor(a * scale[..., None] + 0.5), 0, 255)
    rgbe[..., 3] = np.where(peak > 1e-32, np.clip(exp + 128, 1, 255), 0)
    out = bytearray(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n" + f"-Y {h} +X {w}\n".encode())
    use_rle = rle and 8 <= w < 32768
    for y in range(h):
        if use_rle:
            out.extend((2, 2, w >> 8, w & 255))
            for c in range(4):
                _encode_channel(rgbe[y, :, c], out)
        else:
            out.extend(rgbe[y].tobytes())
    Path(path).write_bytes(bytes(out))
