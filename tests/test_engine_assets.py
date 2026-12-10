"""Engine asset loaders: glTF 2.0 models and Radiance HDR images."""

import base64
import io
import json
import struct

import numpy as np
import pygame
import pytest

from arcadium.engine import gltf, hdr, math3d, mesh
from arcadium.engine.material import srgb_to_linear


# ---------------------------------------------------------------------------- builders
class Builder:
    """Collects binary data, bufferViews and accessors for a small test model."""

    def __init__(self):
        self.bin = bytearray()
        self.views = []
        self.accessors = []

    def view(self, data: bytes, stride=None) -> int:
        while len(self.bin) % 4:
            self.bin.append(0)
        v = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if stride:
            v["byteStride"] = stride
        self.bin.extend(data)
        self.views.append(v)
        return len(self.views) - 1

    def accessor(self, arr, kind, ctype=5126, view=None, **extra) -> int:
        arr = np.asarray(arr)
        a = {"componentType": ctype, "count": len(arr), "type": kind, **extra}
        a["bufferView"] = self.view(arr.tobytes()) if view is None else view
        self.accessors.append(a)
        return len(self.accessors) - 1

    def document(self, **parts) -> dict:
        doc = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": len(self.bin)}],
               "bufferViews": self.views, "accessors": self.accessors}
        doc.update(parts)
        return doc


def make_png(w=4, h=4) -> tuple[bytes, np.ndarray]:
    px = np.zeros((h, w, 4), np.uint8)
    px[..., 0] = np.arange(w) * 60
    px[..., 1] = (np.arange(h) * 70)[:, None]
    px[..., 2] = 99
    px[..., 3] = 255
    surf = pygame.image.frombytes(px.tobytes(), (w, h), "RGBA")
    buf = io.BytesIO()
    pygame.image.save(surf, buf, "x.png")
    return buf.getvalue(), px


def pack_glb(doc: dict, binary: bytes) -> bytes:
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    binary = bytes(binary) + b"\0" * (-len(binary) % 4)
    body = struct.pack("<II", len(js), gltf._CHUNK_JSON) + js
    body += struct.pack("<II", len(binary), gltf._CHUNK_BIN) + binary
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


def box_glb() -> tuple[bytes, mesh.MeshData, np.ndarray]:
    box = mesh.box(1, 2, 3)
    png, px = make_png()
    b = Builder()
    pos = b.accessor(box.positions, "VEC3")
    nor = b.accessor(box.normals, "VEC3")
    uv = b.accessor(box.uvs, "VEC2")
    ind = b.accessor(box.indices, "SCALAR", 5125)
    img_view = b.view(png)
    q = math3d.quat_axis((0, 1, 0), 0.7)
    doc = b.document(
        scene=0, scenes=[{"nodes": [0]}],
        nodes=[{"name": "parent", "translation": [1, 2, 3], "children": [1]},
               {"name": "child", "mesh": 0, "rotation": q.tolist(), "scale": [2, 2, 2]}],
        meshes=[{"name": "box", "primitives": [
            {"attributes": {"POSITION": pos, "NORMAL": nor, "TEXCOORD_0": uv}, "indices": ind, "material": 0}]}],
        materials=[{"name": "paint", "doubleSided": True, "alphaMode": "MASK", "alphaCutoff": 0.3,
                    "pbrMetallicRoughness": {"baseColorFactor": [0.2, 0.4, 0.6, 0.5], "metallicFactor": 0.25,
                                             "roughnessFactor": 0.75, "baseColorTexture": {"index": 0}},
                    "emissiveFactor": [1.0, 0.5, 0.0],
                    "extensions": {"KHR_materials_emissive_strength": {"emissiveStrength": 4.0}},
                    "normalTexture": {"index": 0, "scale": 0.5}}],
        textures=[{"source": 0}], images=[{"bufferView": img_view, "mimeType": "image/png"}])
    return pack_glb(doc, b.bin), box, px


# ---------------------------------------------------------------------------- glTF
def test_glb_box_model():
    data, box, px = box_glb()
    model = gltf.load(data)
    assert len(model.parts) == 1
    part = model.parts[0]
    assert part.mesh.vertex_count == box.vertex_count == 24
    assert len(part.mesh.indices) == len(box.indices) == 36
    assert np.allclose(part.mesh.positions, box.positions)
    assert np.allclose(part.mesh.uvs, box.uvs)
    q = math3d.quat_axis((0, 1, 0), 0.7)
    expect = math3d.translate(1, 2, 3) @ math3d.compose((0, 0, 0), q, (2, 2, 2))
    assert part.matrix.shape == (4, 4) and part.matrix.dtype == np.float32
    assert np.allclose(part.matrix, expect, atol=1e-5)
    lo, hi = model.bounds()
    corners = np.array([[x, y, z, 1] for x in (-.5, .5) for y in (-1, 1) for z in (-1.5, 1.5)], np.float32)
    world = corners @ expect.T
    assert np.allclose(lo, world[:, :3].min(axis=0), atol=1e-4)
    assert np.allclose(hi, world[:, :3].max(axis=0), atol=1e-4)

    m = part.material
    assert m is model.materials[0]
    linear = [srgb_to_linear(c) for c in m.base_color]
    assert np.allclose(linear, [0.2, 0.4, 0.6], atol=2e-3)
    assert m.alpha == 0.5 and m.metallic == 0.25 and m.roughness == 0.75
    assert np.allclose([srgb_to_linear(c) for c in m.emissive], [1.0, 0.5, 0.0], atol=2e-3)
    assert m.emissive_strength == 4.0 and m.normal_scale == 0.5
    assert m.alpha_mode == "mask" and m.alpha_cutoff == 0.3 and m.double_sided
    assert m.base_color_tex == gltf.ImageRef(0, True)
    assert m.normal_tex == gltf.ImageRef(0, False)
    assert m.metal_rough_tex is None
    assert len(model.images) == 1
    assert np.array_equal(model.images[0], px)


def test_default_material_and_matrix_node():
    b = Builder()
    pos = b.accessor(np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], np.float32), "VEC3")
    col_major = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 5, 6, 7, 1]
    doc = b.document(nodes=[{"mesh": 0, "matrix": col_major}],
                     meshes=[{"primitives": [{"attributes": {"POSITION": pos}}]}])
    model = gltf.load(pack_glb(doc, b.bin))
    p = model.parts[0]
    assert np.allclose(p.matrix[:3, 3], [5, 6, 7])
    assert list(p.mesh.indices) == [0, 1, 2]
    assert np.allclose(p.mesh.normals, [[0, 0, 1]] * 3)
    assert p.material.alpha_mode == "opaque"


def test_external_files_and_data_uri(tmp_path):
    b = Builder()
    pos = b.accessor(np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], np.float32), "VEC3")
    png, px = make_png()
    (tmp_path / "tex ture.png").write_bytes(png)
    (tmp_path / "m.bin").write_bytes(bytes(b.bin))

    def doc(buffer_uri):
        d = b.document(
            nodes=[{"mesh": 0}], meshes=[{"primitives": [{"attributes": {"POSITION": pos}, "material": 0}]}],
            materials=[{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
            textures=[{"source": 0}], images=[{"uri": "tex%20ture.png"}])
        d["buffers"][0]["uri"] = buffer_uri
        return d

    (tmp_path / "a.gltf").write_text(json.dumps(doc("m.bin")))
    model = gltf.load(tmp_path / "a.gltf")
    assert model.parts[0].mesh.vertex_count == 3
    assert np.array_equal(model.images[0], px)

    uri = "data:application/octet-stream;base64," + base64.b64encode(bytes(b.bin)).decode()
    (tmp_path / "b.gltf").write_text(json.dumps(doc(uri)))
    assert gltf.load(str(tmp_path / "b.gltf")).parts[0].mesh.vertex_count == 3


def test_interleaved_stride():
    verts = np.zeros((4, 8), np.float32)        # position(3) normal(3) uv(2)
    verts[:, :3] = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]]
    verts[:, 3:6] = [0, 0, 1]
    verts[:, 6:] = [[0, 0], [1, 0], [1, 1], [0, 1]]
    b = Builder()
    view = b.view(verts.tobytes(), stride=32)
    pos = b.accessor(verts[:, :3], "VEC3", view=view, byteOffset=0)
    nor = b.accessor(verts[:, 3:6], "VEC3", view=view, byteOffset=12)
    uv = b.accessor(verts[:, 6:], "VEC2", view=view, byteOffset=24)
    ind = b.accessor(np.array([0, 1, 2, 0, 2, 3], np.uint16), "SCALAR", 5123)
    doc = b.document(nodes=[{"mesh": 0}], meshes=[{"primitives": [
        {"attributes": {"POSITION": pos, "NORMAL": nor, "TEXCOORD_0": uv}, "indices": ind}]}])
    m = gltf.load(pack_glb(doc, b.bin)).parts[0].mesh
    assert np.allclose(m.positions, verts[:, :3])
    assert np.allclose(m.normals, verts[:, 3:6])
    assert np.allclose(m.uvs, verts[:, 6:])
    assert list(m.indices) == [0, 1, 2, 0, 2, 3]


def test_normalized_uvs_and_sparse():
    b = Builder()
    uv = b.accessor(np.array([[0, 0], [65535, 0], [65535, 65535], [0, 32768]], np.uint16), "VEC2", 5123,
                    normalized=True)
    # sparse: no base data, elements 1 and 3 replaced
    sp_idx = b.view(np.array([1, 3], np.uint16).tobytes())
    sp_val = b.view(np.array([[1, 2, 3], [4, 5, 6]], np.float32).tobytes())
    b.accessors.append({"componentType": 5126, "count": 4, "type": "VEC3",
                        "sparse": {"count": 2, "indices": {"bufferView": sp_idx, "componentType": 5123},
                                   "values": {"bufferView": sp_val}}})
    sparse = len(b.accessors) - 1
    doc = b.document(nodes=[{"mesh": 0}], meshes=[{"primitives": [
        {"attributes": {"POSITION": sparse, "TEXCOORD_0": uv}, "indices": b.accessor(
            np.array([0, 1, 2, 1, 2, 3], np.uint8), "SCALAR", 5121)}]}])
    m = gltf.load(pack_glb(doc, b.bin)).parts[0].mesh
    assert np.allclose(m.positions, [[0, 0, 0], [1, 2, 3], [0, 0, 0], [4, 5, 6]])
    assert np.allclose(m.uvs[:, 0], [0, 1, 1, 0]) and abs(m.uvs[3, 1] - 32768 / 65535) < 1e-6


@pytest.mark.parametrize("mode, idx, expect", [
    (5, [0, 1, 2, 3, 0], [0, 1, 2, 2, 1, 3, 2, 3, 0]),
    (6, [0, 1, 2, 3, 0], [0, 1, 2, 0, 2, 3, 0, 3, 0]),
])
def test_strip_and_fan(mode, idx, expect):
    b = Builder()
    pos = b.accessor(np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], np.float32), "VEC3")
    ind = b.accessor(np.array(idx, np.uint16), "SCALAR", 5123)
    doc = b.document(nodes=[{"mesh": 0}], meshes=[{"primitives": [
        {"attributes": {"POSITION": pos}, "indices": ind, "mode": mode},
        {"attributes": {"POSITION": pos}, "mode": 1}]}])          # lines are skipped
    model = gltf.load(pack_glb(doc, b.bin))
    assert len(model.parts) == 1
    assert list(model.parts[0].mesh.indices) == expect


def test_cycle_rejected():
    doc = {"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}],
           "nodes": [{"children": [1]}, {"children": [0]}]}
    with pytest.raises(ValueError):
        gltf.load(json.dumps(doc).encode())


@pytest.mark.parametrize("uri", ["../evil.bin", "sub/../../evil.bin", "/etc/passwd", "http://example.com/a.bin",
                                 "file:///etc/passwd", "C:/evil.bin", "..%2Fevil.bin", "%2Fetc%2Fpasswd"])
def test_path_traversal_rejected(tmp_path, uri):
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    (tmp_path / "evil.bin").write_bytes(b"\0" * 64)
    doc = {"asset": {"version": "2.0"}, "buffers": [{"uri": uri, "byteLength": 64}]}
    (model_dir / "a.gltf").write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        gltf.load(model_dir / "a.gltf")


def test_image_uri_traversal_and_limits(tmp_path):
    (tmp_path / "outside.png").write_bytes(make_png()[0])
    d = tmp_path / "m"
    d.mkdir()
    doc = {"asset": {"version": "2.0"}, "images": [{"uri": "../outside.png"}]}
    (d / "a.gltf").write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        gltf.load(d / "a.gltf")
    big = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": 1000, "uri": "b.bin"}]}
    (d / "b.bin").write_bytes(b"\0" * 1000)
    (d / "b.gltf").write_text(json.dumps(big))
    with pytest.raises(ValueError):
        gltf.load(d / "b.gltf", max_bytes=500)


def test_bad_glb():
    data, _, _ = box_glb()
    with pytest.raises(ValueError):
        gltf.load(b"glTF" + struct.pack("<II", 1, 20) + b"\0" * 8)          # wrong version
    with pytest.raises(ValueError):
        gltf.load(data[:-40])                                                # truncated
    with pytest.raises(ValueError):
        gltf.load(b"nonsense")


@pytest.fixture(scope="module")
def win():
    from arcadium.engine import Window
    try:
        return Window((64, 64), headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL here
        pytest.skip(f"no headless OpenGL: {exc}")


def test_upload_shares_meshes_and_textures(win):
    b = Builder()
    pos = b.accessor(np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], np.float32), "VEC3")
    png, _ = make_png()
    doc = b.document(
        nodes=[{"mesh": 0, "translation": [1, 0, 0]}, {"mesh": 0, "translation": [-1, 0, 0]}],
        scenes=[{"nodes": [0, 1]}],
        meshes=[{"primitives": [{"attributes": {"POSITION": pos}, "material": 0}]}],
        materials=[{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
                                             "metallicRoughnessTexture": {"index": 0}}}],
        textures=[{"source": 0}], images=[{"bufferView": b.view(png), "mimeType": "image/png"}])
    model = gltf.load(pack_glb(doc, b.bin))
    assert len(model.parts) == 2
    assert model.upload(win.ctx) is model
    assert model.upload(win.ctx) is model
    assert model.parts[0].gpu is model.parts[1].gpu
    assert model.parts[0].gpu.index_count == 3
    mat = model.materials[0]
    assert not isinstance(mat.base_color_tex, gltf.ImageRef)
    assert mat.base_color_tex.linear and not mat.metal_rough_tex.linear
    assert mat.base_color_tex.size == (4, 4)
    model.release()
    assert isinstance(mat.base_color_tex, gltf.ImageRef) and model.parts[0].gpu is None


# ---------------------------------------------------------------------------- HDR
def _test_image(w, h):
    rng = np.random.default_rng(3)
    img = rng.random((h, w, 3)).astype(np.float32) * rng.choice([0.01, 1.0, 50.0], (h, w, 1)).astype(np.float32)
    img[0, :5] = 0.0                    # zeros and long runs
    img[1, :] = [3.0, 1.0, 0.5]
    return img


@pytest.mark.parametrize("rle, w", [(True, 64), (False, 64), (True, 5), (True, 300)])
def test_hdr_round_trip(tmp_path, rle, w):
    img = _test_image(w, 9)
    path = tmp_path / "a.hdr"
    hdr.save_hdr(path, img, rle=rle)
    back = hdr.load_hdr(path)
    assert back.shape == img.shape and back.dtype == np.float32
    peak = img.max(axis=2, keepdims=True)
    assert np.all(np.abs(back - img) <= peak * 0.01 + 1e-30)
    assert np.array_equal(back[0, :5], np.zeros((5, 3), np.float32))
    assert hdr.load_hdr(path.read_bytes()).shape == img.shape


def test_hdr_known_pixel():
    pixels = bytes([128, 64, 32, 129, 0, 0, 0, 0, 255, 255, 255, 136, 100, 0, 0, 128])
    data = b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\nEXPOSURE=1.0\n\n-Y 2 +X 2\n" + pixels
    img = hdr.load_hdr(data)
    assert img.shape == (2, 2, 3)
    assert np.allclose(img[0, 0], [1.0, 0.5, 0.25])          # 128 * 2^(129-136)
    assert np.all(img[0, 1] == 0)
    assert np.allclose(img[1, 0], [255, 255, 255])
    assert np.allclose(img[1, 1], [100 / 256, 0, 0])


@pytest.mark.parametrize("data", [
    b"hello\n",
    b"#?RADIANCE\nFORMAT=32-bit_rle_xyze\n\n-Y 1 +X 1\n\0\0\0\0",
    b"#?RADIANCE\n\n+Y 1 +X 1\n\0\0\0\0",
    b"#?RADIANCE\n\n-Y 1 +X 2\n\0\0",
    b"#?RADIANCE\n\n-Y 0 +X 2\n",
    b"#?RADIANCE\n\n-Y 1 +X 8\n" + bytes([2, 2, 0, 8, 5, 1]),
    b"#?RADIANCE\n\n-Y 1 +X 2\n" + bytes([1, 1, 1, 4, 0, 0, 0, 0]),
])
def test_hdr_bad_data(data):
    with pytest.raises(ValueError):
        hdr.load_hdr(data)


# ---------------------------------------------------------------------------- asset manager
def test_asset_manager_finds_caches_and_refuses_escapes(tmp_path):
    from arcadium.engine.assets import Assets

    (tmp_path / "textures").mkdir()
    surf = pygame.Surface((4, 4))
    surf.fill((10, 200, 30))
    pygame.image.save(surf, str(tmp_path / "textures" / "green.png"))
    (tmp_path.parent / "outside.png").write_bytes(b"x")
    assets = Assets(None, roots=[tmp_path])
    assert assets.path("textures/green.png") == (tmp_path / "textures" / "green.png").resolve()
    assert assets.exists("textures/green.png") and not assets.exists("textures/missing.png")
    for bad in ("../outside.png", "/etc/passwd", "C:/x.png", "textures/../../outside.png"):
        with pytest.raises(ValueError):
            assets.path(bad)
    with pytest.raises(FileNotFoundError):
        assets.path("nope.png")


def test_asset_manager_loads_a_texture_once(tmp_path, win):
    from arcadium.engine.assets import Assets

    surf = pygame.Surface((4, 4))
    surf.fill((10, 200, 30))
    pygame.image.save(surf, str(tmp_path / "green.png"))
    assets = Assets(win.ctx, roots=[tmp_path])
    a = assets.texture("green.png")
    assert a is assets.texture("green.png") and a.size == (4, 4) and a.linear
    assert assets.texture("green.png", srgb=False) is not a
    assets.release()
