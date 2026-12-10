"""glTF 2.0 loader: ``.gltf`` and ``.glb`` files become a ``Model`` of positioned, textured parts.

``load`` reads everything on the CPU (no OpenGL needed): geometry as ``MeshData``,
materials as ``Material`` (colours converted from glTF's linear values to the
engine's sRGB 0-255), images as H x W x 4 uint8 arrays. Texture slots on a
material hold ``ImageRef`` placeholders until ``Model.upload(ctx)`` turns them
into GPU textures and meshes.

Files may only pull in other files from the model's own folder, or from
``data:`` URIs; absolute paths, ``..`` escapes and any URL scheme are rejected,
and nothing is ever fetched from the network.

Supported: triangle lists, strips and fans; interleaved, normalized and sparse
accessors; the metallic-roughness material with ``KHR_materials_emissive_strength``;
node hierarchies (matrix or translation/rotation/scale).

Not yet: cameras, skins, animations, morph targets, lights, texture samplers.
Only texture coordinate set 0 is used, and ``KHR_texture_transform`` is ignored.
glTF already uses +Y up, a right-handed system and a top-left UV origin, so the
data is used as it is.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import os
import struct
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

import numpy as np

from . import math3d, textures
from .material import Material
from .mesh import Mesh, MeshData

F32 = np.float32

_COMPONENT = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
_ALPHA = {"OPAQUE": "opaque", "MASK": "mask", "BLEND": "blend"}
_GLB_MAGIC = b"glTF"
_CHUNK_JSON = 0x4E4F534A
_CHUNK_BIN = 0x004E4942


@dataclass
class ImageRef:
    """A texture slot before upload: which image, and whether it holds colour (sRGB) or data."""

    index: int        # into Model.images
    srgb: bool        # True for base colour and emissive, False for data maps


@dataclass(eq=False)
class Part:
    """One mesh primitive placed in the model."""

    mesh: MeshData
    material: Material
    matrix: np.ndarray            # 4x4 float32 world transform (row-major, column vectors, as math3d)
    name: str = ""
    gpu: object = None            # mesh.Mesh after Model.upload()


_SLOTS = (("base_color_tex", True), ("metal_rough_tex", False), ("normal_tex", False),
          ("occlusion_tex", False), ("emissive_tex", True))


class Model:
    """The parts, materials and images of a loaded glTF file."""

    def __init__(self, parts: list[Part], materials: list[Material], images: list[np.ndarray]):
        self.parts = parts
        self.materials = materials
        self.images = images
        self._meshes: list[Mesh] = []
        self._textures: list = []
        self._refs: list[tuple[Material, str, ImageRef]] = []
        self._uploaded = False

    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        """World-space (min, max) over every part."""
        lo = np.full(3, np.inf, F32)
        hi = np.full(3, -np.inf, F32)
        for p in self.parts:
            if not len(p.mesh.positions):
                continue
            m = np.asarray(p.matrix, F32)
            w = p.mesh.positions @ m[:3, :3].T + m[:3, 3]
            lo = np.minimum(lo, w.min(axis=0))
            hi = np.maximum(hi, w.max(axis=0))
        if not np.isfinite(lo).all():
            z = np.zeros(3, F32)
            return z, z.copy()
        return lo, hi

    def upload(self, ctx) -> Model:
        """Create GPU meshes and textures. Parts sharing a primitive share one ``Mesh``."""
        if self._uploaded:
            return self
        by_data: dict[int, Mesh] = {}
        for p in self.parts:
            gpu = by_data.get(id(p.mesh))
            if gpu is None:
                gpu = Mesh(ctx, p.mesh, p.name)
                by_data[id(p.mesh)] = gpu
                self._meshes.append(gpu)
            p.gpu = gpu
        made: dict[tuple[int, bool], object] = {}
        for mat in self.materials:
            for slot, _ in _SLOTS:
                ref = getattr(mat, slot)
                if not isinstance(ref, ImageRef):
                    continue
                key = (ref.index, ref.srgb)
                tex = made.get(key)
                if tex is None:
                    tex = textures.from_array(ctx, self.images[ref.index], srgb=ref.srgb, bleed=ref.srgb,
                                              repeat=True, name=f"{mat.name}:{slot}")
                    made[key] = tex
                    self._textures.append(tex)
                self._refs.append((mat, slot, ref))
                setattr(mat, slot, tex)
        self._uploaded = True
        return self

    def release(self) -> None:
        """Free GPU resources and put the ImageRefs back, so the model can be uploaded again."""
        for mat, slot, ref in self._refs:
            setattr(mat, slot, ref)
        for t in self._textures:
            t.release()
        for m in self._meshes:
            m.release()
        for p in self.parts:
            p.gpu = None
        self._meshes, self._textures, self._refs = [], [], []
        self._uploaded = False


# ---------------------------------------------------------------------------- colour
def linear_to_srgb(c) -> np.ndarray:
    """Linear 0-1 to sRGB 0-255 (floats)."""
    c = np.clip(np.asarray(c, np.float64), 0.0, 1.0)
    s = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)
    return s * 255.0


# ---------------------------------------------------------------------------- container
def _read_file(path: Path, max_bytes: int) -> bytes:
    if path.stat().st_size > max_bytes:
        raise ValueError(f"{path.name} is larger than max_bytes")
    return path.read_bytes()


def _parse_glb(data: bytes, max_bytes: int) -> tuple[dict, bytes | None]:
    if len(data) < 20 or data[:4] != _GLB_MAGIC:
        raise ValueError("not a glb file (bad magic)")
    _, version, length = struct.unpack_from("<4sII", data, 0)
    if version != 2:
        raise ValueError(f"unsupported glb version {version}")
    if length > len(data) or length < 20:
        raise ValueError("glb length does not match the data")
    pos = 12
    doc = None
    binary = None
    while pos < length:
        if pos + 8 > length:
            raise ValueError("truncated glb chunk header")
        size, kind = struct.unpack_from("<II", data, pos)
        pos += 8
        if pos + size > length:
            raise ValueError("glb chunk runs past the end of the file")
        if size > max_bytes:
            raise ValueError("glb chunk is larger than max_bytes")
        chunk = data[pos:pos + size]
        pos += (size + 3) & ~3          # chunks are padded to 4 bytes
        if doc is None:
            if kind != _CHUNK_JSON:
                raise ValueError("first glb chunk must be JSON")
            doc = json.loads(chunk.decode("utf-8"))
        elif kind == _CHUNK_BIN and binary is None:
            binary = chunk
    if doc is None:
        raise ValueError("glb has no JSON chunk")
    return doc, binary


def _resolve_uri(uri: str, base: Path | None, max_bytes: int) -> tuple[bytes, str]:
    """Bytes behind a uri, and its extension. Only ``data:`` URIs and files inside ``base`` are allowed."""
    if uri[:5].lower() == "data:":
        head, sep, payload = uri.partition(",")
        if not sep:
            raise ValueError("malformed data URI")
        if not head.lower().endswith(";base64"):
            raise ValueError("only base64 data URIs are supported")
        if len(payload) * 3 // 4 > max_bytes + 3:
            raise ValueError("data URI is larger than max_bytes")
        try:
            raw = base64.b64decode(payload, validate=False)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("bad base64 in data URI") from exc
        mime = head[5:].split(";")[0].lower()
        return raw, {"image/png": ".png", "image/jpeg": ".jpg"}.get(mime, "")
    parts = urlsplit(uri)
    if parts.scheme or parts.netloc or parts.query or parts.fragment:
        raise ValueError(f"external URIs are not allowed: {uri!r}")
    rel = unquote(parts.path)
    if (not rel or "\0" in rel or rel.startswith(("/", "\\")) or os.path.isabs(rel)
            or (len(rel) > 1 and rel[1] == ":")):
        raise ValueError(f"URI must be a relative path inside the model folder: {uri!r}")
    if base is None:
        raise ValueError("this model has no folder to read external files from")
    root = base.resolve()
    target = (root / rel).resolve()
    if not target.is_relative_to(root):
        raise ValueError(f"URI escapes the model folder: {uri!r}")
    if not target.is_file():
        raise ValueError(f"missing file: {uri!r}")
    return _read_file(target, max_bytes), target.suffix.lower()


# ---------------------------------------------------------------------------- accessors
def _raw(buffers, views, view_index: int, offset: int, count: int, elem: int, stride: int | None) -> np.ndarray:
    """``count`` elements of ``elem`` bytes (stride apart) as a contiguous (count, elem) uint8 array."""
    view = views[view_index]
    data = buffers[view["buffer"]]
    vstart = view.get("byteOffset", 0)
    stride = stride or elem
    if stride < elem:
        raise ValueError("byteStride is smaller than the element")
    start = vstart + offset
    need = (count - 1) * stride + elem if count else 0
    if start < 0 or start + need > vstart + view["byteLength"] or start + need > len(data):
        raise ValueError("accessor runs past its bufferView")
    if not count:
        return np.zeros((0, elem), np.uint8)
    raw = np.frombuffer(data, np.uint8, count=need, offset=start)
    if stride == elem:
        return raw.reshape(count, elem).copy()
    return np.lib.stride_tricks.as_strided(raw, (count, elem), (stride, 1), writeable=False).copy()


def _accessor(doc, buffers, index: int) -> np.ndarray:
    """An accessor as an (count, components) array in its stored type (not yet normalized)."""
    acc = doc["accessors"][index]
    views = doc.get("bufferViews", [])
    dtype = np.dtype(_COMPONENT[acc["componentType"]])
    width = _WIDTH[acc["type"]]
    count = int(acc["count"])
    elem = dtype.itemsize * width
    if "bufferView" in acc:
        stride = views[acc["bufferView"]].get("byteStride")
        out = _raw(buffers, views, acc["bufferView"], acc.get("byteOffset", 0), count, elem, stride)
        out = out.view(dtype).reshape(count, width)
    else:
        out = np.zeros((count, width), dtype)
    sparse = acc.get("sparse")
    if sparse:
        n = int(sparse["count"])
        ind, val = sparse["indices"], sparse["values"]
        idt = np.dtype(_COMPONENT[ind["componentType"]])
        idx = _raw(buffers, views, ind["bufferView"], ind.get("byteOffset", 0), n, idt.itemsize, None)
        idx = idx.view(idt).reshape(n)
        vals = _raw(buffers, views, val["bufferView"], val.get("byteOffset", 0), n, elem, None)
        vals = vals.view(dtype).reshape(n, width)
        if n and int(idx.max()) >= count:
            raise ValueError("sparse index out of range")
        out = out.copy()
        out[idx.astype(np.int64)] = vals
    return out


def _floats(doc, buffers, index: int) -> np.ndarray:
    """An accessor converted to float32, undoing ``normalized`` integer storage."""
    arr = _accessor(doc, buffers, index)
    if arr.dtype.kind == "f":
        return arr.astype(F32, copy=False)
    out = arr.astype(np.float64)
    if doc["accessors"][index].get("normalized"):
        if arr.dtype.kind == "u":
            out /= np.iinfo(arr.dtype).max
        else:
            out = np.maximum(out / np.iinfo(arr.dtype).max, -1.0)
    return out.astype(F32)


# ---------------------------------------------------------------------------- geometry
def _triangles(indices: np.ndarray, mode: int) -> np.ndarray | None:
    idx = indices.astype(np.uint32)
    if mode == 4:
        return idx[: len(idx) // 3 * 3]
    if mode == 5 and len(idx) >= 3:
        k = np.arange(len(idx) - 2)
        odd = (k & 1).astype(bool)
        tri = np.stack([idx[k], idx[k + 1], idx[k + 2]], axis=1)
        tri[odd] = tri[odd][:, [1, 0, 2]]          # keep the winding consistent
        return tri.reshape(-1)
    if mode == 6 and len(idx) >= 3:
        k = np.arange(1, len(idx) - 1)
        return np.stack([np.full(len(k), idx[0], np.uint32), idx[k], idx[k + 1]], axis=1).reshape(-1)
    return None


def _primitive(doc, buffers, prim: dict) -> MeshData | None:
    mode = prim.get("mode", 4)
    if mode not in (4, 5, 6):
        return None                                 # points and lines are not drawn
    attrs = prim["attributes"]
    pos = _floats(doc, buffers, attrs["POSITION"])
    n = len(pos)
    if "indices" in prim:
        ind = _accessor(doc, buffers, prim["indices"]).reshape(-1)
        if len(ind) and int(ind.max()) >= n:
            raise ValueError("index out of range")
    else:
        ind = np.arange(n, dtype=np.uint32)
    tris = _triangles(ind, mode)
    if tris is None or not len(tris):
        return None

    def optional(name: str, width: int):
        if name not in attrs:
            return None
        arr = _floats(doc, buffers, attrs[name])
        if arr.shape != (n, width):
            raise ValueError(f"{name} does not match POSITION")
        return arr

    return MeshData(pos, optional("NORMAL", 3), optional("TEXCOORD_0", 2), tris, optional("TANGENT", 4))


# ---------------------------------------------------------------------------- materials and images
def _material(doc, index: int) -> Material:
    src = doc["materials"][index]
    pbr = src.get("pbrMetallicRoughness", {})
    bc = [float(v) for v in pbr.get("baseColorFactor", (1, 1, 1, 1))]
    em = [float(v) for v in src.get("emissiveFactor", (0, 0, 0))]
    strength = src.get("extensions", {}).get("KHR_materials_emissive_strength", {}).get("emissiveStrength", 1.0)
    mode = _ALPHA.get(str(src.get("alphaMode", "OPAQUE")).upper())
    if mode is None:
        raise ValueError(f"unknown alphaMode {src.get('alphaMode')!r}")

    def ref(info, srgb: bool):
        # texCoord sets other than 0 and KHR_texture_transform are ignored
        if not info:
            return None
        source = doc["textures"][info["index"]].get("source")
        if source is None:
            return None
        if not 0 <= source < len(doc.get("images", [])):
            raise ValueError("texture refers to a missing image")
        return ImageRef(int(source), srgb)

    normal = src.get("normalTexture") or {}
    occlusion = src.get("occlusionTexture") or {}
    return Material(
        name=src.get("name", ""),
        base_color=tuple(float(v) for v in linear_to_srgb(bc[:3])),
        alpha=bc[3],
        metallic=float(pbr.get("metallicFactor", 1.0)),
        roughness=float(pbr.get("roughnessFactor", 1.0)),
        emissive=tuple(float(v) for v in linear_to_srgb(em[:3])),
        emissive_strength=float(strength),
        normal_scale=float(normal.get("scale", 1.0)),
        occlusion_strength=float(occlusion.get("strength", 1.0)),
        alpha_mode=mode,
        alpha_cutoff=float(src.get("alphaCutoff", 0.5)),
        double_sided=bool(src.get("doubleSided", False)),
        base_color_tex=ref(pbr.get("baseColorTexture"), True),
        metal_rough_tex=ref(pbr.get("metallicRoughnessTexture"), False),
        normal_tex=ref(src.get("normalTexture"), False),
        occlusion_tex=ref(src.get("occlusionTexture"), False),
        emissive_tex=ref(src.get("emissiveTexture"), True),
    )


def _decode_image(data: bytes, hint: str) -> np.ndarray:
    import pygame

    if not hint:
        hint = ".png" if data[:8] == b"\x89PNG\r\n\x1a\n" else ".jpg" if data[:2] == b"\xff\xd8" else ""
    try:
        surf = pygame.image.load(io.BytesIO(data), "x" + hint)
    except pygame.error as exc:
        raise ValueError(f"cannot decode image: {exc}") from exc
    w, h = surf.get_size()
    return np.frombuffer(pygame.image.tobytes(surf, "RGBA"), np.uint8).reshape(h, w, 4).copy()


def _load_image(doc, buffers, img: dict, base: Path | None, max_bytes: int) -> np.ndarray:
    mime = img.get("mimeType", "")
    hint = {"image/png": ".png", "image/jpeg": ".jpg"}.get(mime, "")
    if "uri" in img:
        data, ext = _resolve_uri(img["uri"], base, max_bytes)
        hint = hint or (ext if ext in (".png", ".jpg", ".jpeg") else "")
    elif "bufferView" in img:
        views = doc.get("bufferViews", [])
        view = views[img["bufferView"]]
        data = _raw(buffers, views, img["bufferView"], 0, view["byteLength"], 1, None).tobytes()
    else:
        raise ValueError("image has neither uri nor bufferView")
    return _decode_image(data, hint)


# ---------------------------------------------------------------------------- nodes
def _node_matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], F32).reshape(4, 4, order="F")      # the file is column-major
    return math3d.compose(node.get("translation", (0, 0, 0)), node.get("rotation", (0, 0, 0, 1)),
                          node.get("scale", (1, 1, 1)))


def _build(doc: dict, binary: bytes | None, base: Path | None, max_bytes: int) -> Model:
    if not str(doc.get("asset", {}).get("version", "")).startswith("2"):
        raise ValueError("not a glTF 2.0 file")
    buffers = []
    for i, buf in enumerate(doc.get("buffers", [])):
        if "uri" in buf:
            data, _ = _resolve_uri(buf["uri"], base, max_bytes)
        elif i == 0 and binary is not None:
            data = binary
        else:
            raise ValueError(f"buffer {i} has no data")
        if buf["byteLength"] > max_bytes or len(data) < buf["byteLength"]:
            raise ValueError(f"buffer {i} is too large or shorter than its byteLength")
        buffers.append(data)

    images = [_load_image(doc, buffers, img, base, max_bytes) for img in doc.get("images", [])]

    default_material = Material()
    materials: dict[int, Material] = {}
    used: list[Material] = []

    def material_for(idx):
        if idx is None:
            if default_material not in used:
                used.append(default_material)
            return default_material
        if idx not in materials:
            materials[idx] = _material(doc, idx)
            used.append(materials[idx])
        return materials[idx]

    prims: dict[tuple[int, int], MeshData | None] = {}
    parts: list[Part] = []
    nodes = doc.get("nodes", [])
    scenes = doc.get("scenes", [])
    if scenes:
        roots = scenes[doc.get("scene", 0)].get("nodes", [])
    else:
        children = {c for n in nodes for c in n.get("children", [])}
        roots = [i for i in range(len(nodes)) if i not in children]

    seen: set[int] = set()
    stack = [(r, np.eye(4, dtype=F32)) for r in reversed(roots)]
    while stack:
        ni, parent = stack.pop()
        if ni in seen:
            raise ValueError(f"node {ni} is reached twice (cycle or shared child)")
        seen.add(ni)
        node = nodes[ni]
        world = (parent @ _node_matrix(node)).astype(F32)
        if "mesh" in node:
            mesh = doc["meshes"][node["mesh"]]
            for pi, prim in enumerate(mesh.get("primitives", [])):
                key = (node["mesh"], pi)
                if key not in prims:
                    prims[key] = _primitive(doc, buffers, prim)
                if prims[key] is not None:
                    parts.append(Part(prims[key], material_for(prim.get("material")), world,
                                      mesh.get("name") or node.get("name", "")))
        for c in reversed(node.get("children", [])):
            stack.append((c, world))
    return Model(parts, used, images)


def load(source, *, max_bytes: int = 512 * 1024 * 1024) -> Model:
    """Read a ``.gltf`` / ``.glb`` file (path) or the bytes of a glb. Raises ValueError for bad or unsafe files."""
    base: Path | None = None
    if isinstance(source, (bytes, bytearray, memoryview)):
        data = bytes(source)
        if len(data) > max_bytes:
            raise ValueError("data is larger than max_bytes")
    else:
        path = Path(source)
        data = _read_file(path, max_bytes)
        base = path.parent
    try:
        if data[:4] == _GLB_MAGIC:
            doc, binary = _parse_glb(data, max_bytes)
        else:
            doc, binary = json.loads(data.decode("utf-8")), None
        if not isinstance(doc, dict):
            raise ValueError("glTF JSON must be an object")
        return _build(doc, binary, base, max_bytes)
    except (KeyError, IndexError, TypeError, AttributeError, struct.error) as exc:
        raise ValueError(f"malformed glTF: {exc!r}") from exc
