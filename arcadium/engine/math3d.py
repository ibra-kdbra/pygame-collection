"""3D maths for the engine: 4x4 matrices, quaternions and frustums, with numpy.

Matrices are float32, laid out the way they are written on paper (row-major,
column vectors: ``p' = M @ p``). ``gl(m)`` gives the bytes OpenGL expects
(column-major). Angles are radians. The world is right-handed with +Y up and
cameras looking down -Z.
"""

from __future__ import annotations

import math

import numpy as np

F32 = np.float32


def gl(m: np.ndarray) -> bytes:
    """Matrix bytes for a GLSL ``mat4``/``mat3`` uniform (column-major)."""
    return np.ascontiguousarray(np.asarray(m, F32).T).tobytes()


_IDENTITY = np.eye(4, dtype=F32)


def identity() -> np.ndarray:
    return _IDENTITY.copy()


def translate(x, y=None, z=None) -> np.ndarray:
    if y is None:
        x, y, z = x
    m = _IDENTITY.copy()
    m[0, 3], m[1, 3], m[2, 3] = x, y, z
    return m


def scale(x, y=None, z=None) -> np.ndarray:
    if y is None:
        if np.ndim(x) == 0:
            x = y = z = x
        else:
            x, y, z = x
    m = _IDENTITY.copy()
    m[0, 0], m[1, 1], m[2, 2] = x, y, z
    return m


def rotate_x(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]], F32)


def rotate_y(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1]], F32)


def rotate_z(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], F32)


def rotate_axis(axis, a: float) -> np.ndarray:
    return quat_matrix(quat_axis(axis, a))


def normalize(v) -> np.ndarray:
    v = np.asarray(v, F32)
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else v


# ---------------------------------------------------------------------------- quaternions (x, y, z, w)
def quat_axis(axis, a: float) -> np.ndarray:
    ax = normalize(axis)
    s = math.sin(a / 2)
    return np.array([ax[0] * s, ax[1] * s, ax[2] * s, math.cos(a / 2)], F32)


def quat_mul(a, b) -> np.ndarray:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return np.array([aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw,
                     aw * bw - ax * bx - ay * by - az * bz], F32)


def quat_matrix(q) -> np.ndarray:
    x, y, z, w = (float(v) for v in q)
    n = x * x + y * y + z * z + w * w
    s = 2.0 / n if n > 1e-12 else 0.0
    return np.array([
        [1 - s * (y * y + z * z), s * (x * y - z * w), s * (x * z + y * w), 0],
        [s * (x * y + z * w), 1 - s * (x * x + z * z), s * (y * z - x * w), 0],
        [s * (x * z - y * w), s * (y * z + x * w), 1 - s * (x * x + y * y), 0],
        [0, 0, 0, 1]], F32)


def quat_slerp(a, b, t: float) -> np.ndarray:
    a = np.asarray(a, F32)
    b = np.asarray(b, F32)
    d = float(np.dot(a, b))
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        return normalize(a + (b - a) * t)
    th = math.acos(d)
    return ((math.sin((1 - t) * th) * a + math.sin(t * th) * b) / math.sin(th)).astype(F32)


def compose(t=(0, 0, 0), q=(0, 0, 0, 1), s=(1, 1, 1)) -> np.ndarray:
    """Translation @ rotation @ scale (the glTF node order)."""
    m = quat_matrix(q)
    m[:3, :3] *= np.asarray(s, F32)[None, :]
    m[:3, 3] = t
    return m


# ---------------------------------------------------------------------------- cameras
def look_at(eye, target, up=(0, 1, 0)) -> np.ndarray:
    """View matrix: world to camera space (camera looks down -Z)."""
    eye = np.asarray(eye, F32)
    f = normalize(np.asarray(target, F32) - eye)
    up = np.asarray(up, F32)
    if abs(float(np.dot(f, normalize(up)))) > 0.999:
        up = np.array([0, 0, 1], F32) if abs(f[1]) > 0.9 else np.array([0, 1, 0], F32)
    r = normalize(np.cross(f, up))
    u = np.cross(r, f)
    m = np.eye(4, dtype=F32)
    m[0, :3], m[1, :3], m[2, :3] = r, u, -f
    m[:3, 3] = (-float(np.dot(r, eye)), -float(np.dot(u, eye)), float(np.dot(f, eye)))
    return m


def perspective(fov_y: float, aspect: float, near: float, far: float) -> np.ndarray:
    f = 1.0 / math.tan(fov_y / 2)
    m = np.zeros((4, 4), F32)
    m[0, 0] = f / aspect
    m[1, 1] = f
    m[2, 2] = (far + near) / (near - far)
    m[2, 3] = 2 * far * near / (near - far)
    m[3, 2] = -1.0
    return m


def orthographic(left, right, bottom, top, near, far) -> np.ndarray:
    m = np.eye(4, dtype=F32)
    m[0, 0] = 2 / (right - left)
    m[1, 1] = 2 / (top - bottom)
    m[2, 2] = -2 / (far - near)
    m[0, 3] = -(right + left) / (right - left)
    m[1, 3] = -(top + bottom) / (top - bottom)
    m[2, 3] = -(far + near) / (far - near)
    return m


def transform_points(m, pts) -> np.ndarray:
    """Apply a 4x4 matrix to N x 3 points (with the perspective divide)."""
    p = np.asarray(pts, F32)
    h = np.concatenate([p, np.ones((len(p), 1), F32)], axis=1) @ np.asarray(m, F32).T
    return h[:, :3] / h[:, 3:4]


def frustum_planes(view_proj) -> np.ndarray:
    """Six planes (a, b, c, d), normals pointing inwards, normalised: left, right, bottom, top, near, far."""
    m = np.asarray(view_proj, np.float64)
    rows = [m[3] + m[0], m[3] - m[0], m[3] + m[1], m[3] - m[1], m[3] + m[2], m[3] - m[2]]
    planes = np.array(rows)
    planes /= np.linalg.norm(planes[:, :3], axis=1)[:, None]
    return planes.astype(F32)


def sphere_visible(planes, center, radius: float) -> bool:
    c = np.asarray(center, F32)
    return bool(np.all(planes[:, :3] @ c + planes[:, 3] >= -radius))
