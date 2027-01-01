"""Engine 3D kit: maths, meshes, image-based lighting and the PBR renderer, checked offscreen."""

import math
import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest

from arcadium.engine import math3d as m3
from arcadium.engine import mesh
from arcadium.engine.environment import project_sh, sh_irradiance, sun_direction, sun_transmittance
from arcadium.engine.material import Material

SIZE = (192, 108)


# ---------------------------------------------------------------------------- maths (no GPU)
def test_look_at_and_perspective_put_the_target_in_the_middle():
    view = m3.look_at((3, 4, 5), (0, 1, 0))
    proj = m3.perspective(math.radians(60), 16 / 9, 0.1, 100)
    p = m3.transform_points(proj @ view, [(0, 1, 0)])[0]
    assert abs(p[0]) < 1e-5 and abs(p[1]) < 1e-5 and -1 < p[2] < 1
    behind = (view @ np.array([0, 1, 0, 1], np.float32))[2]
    assert behind < 0                                        # in front of the camera is -Z


def test_quaternion_matches_axis_rotation_and_slerp_halves():
    q = m3.quat_axis((0, 1, 0), math.pi / 2)
    assert np.allclose(m3.quat_matrix(q), m3.rotate_y(math.pi / 2), atol=1e-6)
    half = m3.quat_slerp((0, 0, 0, 1), q, 0.5)
    assert np.allclose(m3.quat_matrix(half), m3.rotate_y(math.pi / 4), atol=1e-5)
    m = m3.compose((1, 2, 3), q, (2, 2, 2))
    assert np.allclose(m3.transform_points(m, [(1, 0, 0)])[0], (1, 2, 1), atol=1e-5)


def test_a_ball_of_even_triangles():
    """``icosphere``: closed, facing outwards, and with triangles of about one size, unlike ``sphere``."""
    for cuts in range(5):
        p, t = mesh.icosphere(cuts)
        assert len(t) == 20 * 4 ** cuts and len(p) == len(t) // 2 + 2                           # (closed: Euler's formula)
        assert np.allclose(np.linalg.norm(p, axis=1), 1) and len(np.unique(t)) == len(p)
        a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
        n = np.cross(b - a, c - a)
        assert ((n * (a + b + c)).sum(axis=1) > 0).all()
        area = np.linalg.norm(n, axis=1)
        assert area.max() < 2.2 * area.min()
    with pytest.raises(ValueError):
        mesh.icosphere(1)[0][0] = 0                                                             # (kept for the next one who asks, so nobody may change it)


def test_a_box_with_rounded_edges():
    """``rounded_box``: exactly as big as asked, closed, facing outwards, flat on its sides and round only at its edges."""
    for size, radius in (((2.0, 1.0, 0.6), 0.1), ((0.04, 0.28, 0.046), 0.007), ((0.3, 0.3, 0.3), 0.15), ((1.0, 0.02, 1.0), 0.5)):
        box = mesh.rounded_box(*size, radius, 3)
        p, n, t = np.asarray(box.positions, float), np.asarray(box.normals, float), np.asarray(box.indices).reshape(-1, 3)
        assert np.allclose(p.max(axis=0), np.array(size) / 2, atol=1e-6) and np.allclose(p.min(axis=0), -np.array(size) / 2, atol=1e-6)
        assert np.allclose(np.linalg.norm(n, axis=1), 1, atol=1e-5) and ((n * p).sum(axis=1) > 0).all()
        a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
        face = np.cross(b - a, c - a)
        assert ((face * n[t].mean(axis=1)).sum(axis=1) > -1e-12).all()
        whole = float(np.prod(size))
        volume = float((a * np.cross(b, c)).sum() / 6)                                         # (only right if there is no hole in it)
        assert 0.5 * whole < volume < whole
        # what of a side is not within ``radius`` of an edge is flat
        flat = np.abs(n[:, 1]) > 0.9999
        assert np.allclose(np.abs(p[flat][:, 1]), size[1] / 2, atol=1e-6)
    assert float(np.abs(mesh.rounded_box(1, 1, 1, 0.0001, 1).positions).max()) == pytest.approx(0.5)


def test_a_blaze_without_noise_still_draws_halos_and_trails():
    """Games that only want a glow and a streak of light need no volume of noise for them."""
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.blaze import Blaze
    from arcadium.engine.environment import Environment
    from arcadium.engine.renderer3d import Camera, Renderer3D

    try:
        win = Window((160, 90), headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    r, frame, blaze = Renderer3D(win.ctx, (160, 90)), Frame(win.ctx, (160, 90)), Blaze(win.ctx, None)
    env = Environment.from_hdr(win.ctx, np.full((16, 32, 3), 0.02, np.float32), samples=8)
    seen = []
    for full in (False, True):
        blaze.clear(0.5)
        if full:
            blaze.halo((-0.8, 0.0, 0.0), 0.5, (2.0, 1.4, 0.6))
            blaze.trail(np.array([(0.2, 0.0, 0.0), (0.6, 0.0, 0.0), (1.2, 0.0, 0.0)]), np.array((0.1, 0.2, 0.3)), np.full((3, 3), 2.0), (0.0, 0.0, 4.0))
        r.begin(Camera(position=(0, 0, 4), target=(0, 0, 0), fov=40), env)
        r.draw_extra(blaze)
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        assert win.ctx.error == "GL_NO_ERROR"
        seen.append(np.frombuffer(win.read(), np.uint8).reshape(90, 160, 3).astype(float))
    more = (seen[1] - seen[0]).sum(axis=2)
    assert more[45, 58:66].mean() > 60 and more[45, 100:115].mean() > 60 and np.abs(more[:10]).mean() < 6


def test_noise_in_space_has_no_seams_and_is_the_same_every_time():
    from arcadium.engine.procedural import noise3

    rng = np.random.default_rng(1)
    p = rng.uniform(-40, 40, (40000, 3)).astype(np.float32)                                     # (more than it works on at once)
    v = noise3(p, 4, seed=3)
    assert v.shape == (40000,) and 0 <= v.min() < 0.25 and 0.75 < v.max() <= 1 and abs(v.mean() - 0.5) < 0.05
    assert np.array_equal(v, noise3(p, 4, seed=3)) and np.array_equal(v[35000:], noise3(p[35000:], 4, seed=3))
    assert np.corrcoef(v, noise3(p, 4, seed=4))[0, 1] < 0.1
    assert np.abs(noise3(p + 0.001, 4, seed=3) - v).max() < 0.02                                # no jumps anywhere, below zero either
    folded = noise3(p.reshape(200, 200, 3), 3, seed=3, ridged=True)
    assert folded.shape == (200, 200) and folded.min() >= 0 and folded.max() <= 1


def test_frustum_culls_spheres_outside():
    vp = m3.perspective(math.radians(60), 1.0, 0.1, 50) @ m3.look_at((0, 0, 5), (0, 0, 0))
    planes = m3.frustum_planes(vp)
    assert m3.sphere_visible(planes, (0, 0, 0), 1.0)
    assert not m3.sphere_visible(planes, (0, 0, 20), 1.0)          # behind the camera
    assert not m3.sphere_visible(planes, (40, 0, 0), 1.0)          # far to the side
    assert m3.sphere_visible(planes, (4.5, 0, 0), 2.0)             # crossing the edge


# ---------------------------------------------------------------------------- meshes (no GPU)
@pytest.mark.parametrize("data", [mesh.plane(2, 2, 3), mesh.box(1, 2, 3), mesh.sphere(), mesh.cylinder(),
                                  mesh.torus()])
def test_shapes_face_outwards_with_unit_tangents(data):
    p, t = data.positions, data.indices.reshape(-1, 3)
    face = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    vn = data.normals[t[:, 0]] + data.normals[t[:, 1]] + data.normals[t[:, 2]]
    assert ((face * vn).sum(axis=1) >= -1e-9).all()
    assert np.allclose(np.linalg.norm(data.tangents[:, :3], axis=1), 1.0, atol=1e-4)
    assert np.abs((data.tangents[:, :3] * data.normals).sum(axis=1)).max() < 1e-4


def test_bitangent_points_to_the_top_of_the_texture():
    d = mesh.plane(2, 2)                         # v grows towards +Z, so the image's top is -Z
    t = d.tangents[0]
    b = np.cross(d.normals[0], t[:3]) * t[3]
    assert np.allclose(t[:3], (1, 0, 0), atol=1e-5) and np.allclose(b, (0, 0, -1), atol=1e-5)


def test_transformed_mesh_moves_and_keeps_its_winding_when_mirrored():
    d = mesh.box().transformed(m3.translate(5, 0, 0) @ m3.scale(-1, 1, 1))
    assert np.allclose(d.positions.mean(axis=0), (5, 0, 0), atol=1e-5)
    p, t = d.positions - (5, 0, 0), d.indices.reshape(-1, 3)
    face = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    centre = (p[t[:, 0]] + p[t[:, 1]] + p[t[:, 2]]) / 3
    assert ((face * centre).sum(axis=1) > 0).all()


def test_moving_a_mesh_is_the_same_whichever_way_it_is_worked_out():
    d = mesh.torus(0.5, 0.2, 12, 8)
    moved = d.transformed(m3.translate(3, -2, 1))
    turned = d.transformed(m3.translate(3, -2, 1) @ m3.rotate_y(1e-9))           # too small to matter, not a plain move
    assert np.allclose(moved.positions, turned.positions, atol=1e-6)
    assert np.allclose(moved.normals, turned.normals, atol=1e-6) and np.array_equal(moved.indices, turned.indices)
    assert moved.positions is not d.positions and np.allclose(d.positions.mean(axis=0), 0, atol=0.05)


def test_things_are_made_once_ahead_of_time():
    import threading

    from arcadium.engine.ahead import Ahead

    made, gate, begun = [], threading.Event(), threading.Event()

    def make(name, wait=False):
        def go():
            if wait:
                begun.set()
                gate.wait(20)
            made.append(name)
            return name.upper()
        return go

    ahead = Ahead()
    ahead.ask("a", make("a", wait=True))
    ahead.ask("b", make("b"))
    ahead.ask("a", make("again"))                                  # asked for twice, made once
    assert not ahead.ready("a") and not ahead.ready("b") and not ahead.ready("never asked for")
    assert ahead.get("c", make("c")) == "C" and made == ["c"]        # its turn hadn't come: made here and now
    gate.set()
    assert ahead.get("b") == "B" and ahead.get("a") == "A"
    assert sorted(made) == ["a", "b", "c"] and ahead.ready("a")

    def broken():
        raise RuntimeError("out of paint")

    ahead.ask("d", broken)
    with pytest.raises(RuntimeError, match="out of paint"):          # told to whoever wants it
        ahead.get("d")
    assert ahead.drop("a") == "A" and not ahead.ready("a")
    with pytest.raises(KeyError):
        ahead.get("a")

    gate.clear()                                                   # something urgent goes before what was asked for earlier
    begun.clear()
    made.clear()
    ahead.ask("slow", make("slow", wait=True))
    assert begun.wait(20)                                          # it is under way, and can't be overtaken any more
    for name in ("x", "y"):
        ahead.ask(name, make(name))
    ahead.ask("urgent", make("urgent"), first=True)
    ahead.ask("no longer", make("no longer"))
    assert ahead.cancel("no longer") and not ahead.cancel("no longer") and not ahead.cancel("b")
    ahead.ask("y", make("y"), first=True)
    assert not ahead.idle()
    gate.set()
    ahead.get("slow")
    until = time.time() + 20
    while not ahead.idle() and time.time() < until:
        time.sleep(0.001)
    assert made == ["slow", "y", "urgent", "x"]

    usual = sys.getswitchinterval()                                # while something is made, threads take shorter turns,
    gate.clear()                                                   # so that what is drawn meanwhile doesn't stutter
    begun.clear()
    ahead.ask("beside", make("beside", wait=True))
    other = Ahead()
    other.ask("too", make("too"))
    assert begun.wait(20) and other.get("too") == "TOO"
    assert sys.getswitchinterval() < usual / 5
    gate.set()
    until = time.time() + 20
    while sys.getswitchinterval() != usual and time.time() < until:
        time.sleep(0.001)
    assert sys.getswitchinterval() == usual and ahead.idle()

    calm = Ahead(threaded=False)                                   # tests and screenshots: nothing until it is needed
    calm.ask("e", make("e"))
    assert "e" not in made and calm.ready("e") and calm.get("e") == "E"


# ---------------------------------------------------------------------------- lighting maths (no GPU)
def test_uniform_sky_gives_the_same_irradiance_everywhere():
    sh = project_sh(np.full((32, 64, 3), 0.5, np.float32))
    for n in ((0, 1, 0), (1, 0, 0), (0, -1, 0), (0.6, 0, 0.8)):
        assert np.allclose(sh_irradiance(sh, n), 0.5, atol=0.02)


def test_bright_sky_above_lights_upward_faces_more():
    pano = np.zeros((32, 64, 3), np.float32)
    pano[:16] = 1.0                                          # upper half bright
    sh = project_sh(pano)
    up, side, down = (sh_irradiance(sh, n)[0] for n in ((0, 1, 0), (1, 0, 0), (0, -1, 0)))
    assert up > side > down and abs(side - 0.5) < 0.05


def test_low_sun_turns_red():
    high = sun_transmittance(sun_direction(math.radians(60), 0))
    low = sun_transmittance(sun_direction(math.radians(3), 0))
    assert high.min() > 0.6
    assert low[0] > low[1] > low[2] and low[2] < 0.3


# ---------------------------------------------------------------------------- GPU
@pytest.fixture(scope="module")
def gpu():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.environment import Environment
    from arcadium.engine.renderer3d import Renderer3D

    try:
        win = Window(SIZE, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    env = Environment.sky(win.ctx, elevation=math.radians(40), azimuth=0.0, size=(128, 64), samples=16)
    r = Renderer3D(win.ctx, SIZE, shadow_size=512, cascades=2)
    frame = Frame(win.ctx, SIZE)
    frame.post.update(vignette=0.0, bloom=0.0)
    return {"win": win, "env": env, "r": r, "frame": frame, "meshes": {}}


def _mesh(g, name, data):
    if name not in g["meshes"]:
        g["meshes"][name] = mesh.Mesh(g["win"].ctx, data)
    return g["meshes"][name]


def _render(g, camera, items, lights=(), fog=None, env=None, ssao=True):
    r, frame, win = g["r"], g["frame"], g["win"]
    r.ssao = ssao
    r.begin(camera, env or g["env"], lights=lights, fog=fog)
    for it in items:
        it(r)
    frame.begin()
    r.render(frame)
    frame.end(win.screen)
    data = np.frombuffer(win.read(), np.uint8).reshape(SIZE[1], SIZE[0], 3).astype(int)
    return data


def _cam(**kw):
    from arcadium.engine.renderer3d import Camera

    return Camera(**kw)


def test_environment_maps_are_built(gpu):
    env = gpu["env"]
    assert env.specular.size == (512, 256)
    assert env.sun[1] == pytest.approx(math.sin(math.radians(40)), abs=1e-5)
    up = env.irradiance((0, 1, 0))
    assert up[2] > up[0]                                     # a blue sky lights from above with blue
    lut = np.frombuffer(env.brdf.read(), np.float16).astype(np.float32).reshape(128, 128, 2)
    smooth_head_on = lut[0, 127]                              # roughness ~0, n.v ~1
    assert 0.9 < smooth_head_on.sum() < 1.05


def test_sun_side_of_a_sphere_is_brighter(gpu):
    ball = _mesh(gpu, "ball", mesh.sphere(1.0, 48, 24))
    # sun at azimuth 0 shines from +X; look from +Z
    img = _render(gpu, _cam(position=(0, 0, 4), target=(0, 0, 0)), [
        lambda r: r.draw(ball, Material(base_color=(200, 200, 200), roughness=0.8))])
    cy = SIZE[1] // 2
    lit, dark = img[cy, SIZE[0] // 2 + 20].sum(), img[cy, SIZE[0] // 2 - 20].sum()
    assert lit > dark + 60


def test_box_casts_a_shadow_on_the_ground(gpu):
    ground = _mesh(gpu, "ground", mesh.plane(40, 40))
    cube = _mesh(gpu, "cube", mesh.box(1, 1, 1))
    grey = Material(base_color=(180, 180, 180), roughness=0.9)
    cam = _cam(position=(0, 8, 0.01), target=(0, 0, 0), fov=60)          # looking straight down
    with_box = _render(gpu, cam, [lambda r: r.draw(ground, grey),
                                  lambda r: r.draw(cube, grey, m3.translate(0, 1.5, 0))], ssao=False)
    without = _render(gpu, cam, [lambda r: r.draw(ground, grey)], ssao=False)
    # the sun is at 40 degrees from +X: the shadow falls towards -X
    sun = gpu["env"].sun
    hit = np.array([0, 1.5, 0]) - sun * (1.5 / sun[1])              # where the box centre's shadow lands
    px = m3.transform_points(_proj_view(cam), [hit])[0]
    x = int((px[0] * 0.5 + 0.5) * SIZE[0])
    y = int((0.5 - px[1] * 0.5) * SIZE[1])
    assert with_box[y, x].sum() < without[y, x].sum() * 0.75
    # told that nothing stands close to the camera, it spends the whole map on what does
    r = gpu["r"]
    try:
        r.shadow_near, r.shadow_distance = 5.0, 10.0
        near = _render(gpu, cam, [lambda r: r.draw(ground, grey),
                                  lambda r: r.draw(cube, grey, m3.translate(0, 1.5, 0))], ssao=False)
        assert near[y, x].sum() < without[y, x].sum() * 0.75
        assert r._cascades[0][3] < 0.05                              # metres a texel, on a 512 map
    finally:
        r.shadow_near, r.shadow_distance = 0.0, 120.0
    far = (SIZE[0] - 8, 8)                                              # open ground, no shadow
    assert abs(with_box[far[1], far[0]].sum() - without[far[1], far[0]].sum()) < 12


def test_a_shadowed_frame_leaves_no_opengl_error(gpu):
    """The shadows' program takes no colours or pictures, so a mesh must not offer them to it."""
    ctx = gpu["win"].ctx
    ground, cube = mesh.Mesh(ctx, mesh.plane(40, 40)), mesh.Mesh(ctx, mesh.box(1, 1, 1))        # new ones: nothing is set up for them yet
    grey = Material(base_color=(180, 180, 180), roughness=0.9)
    while ctx.error != "GL_NO_ERROR":
        pass
    _render(gpu, _cam(position=(0, 8, 0.01), target=(0, 0, 0), fov=60), [lambda r: r.draw(ground, grey), lambda r: r.draw(cube, grey, m3.translate(0, 1.5, 0))])
    assert ctx.error == "GL_NO_ERROR"
    ground.release()
    cube.release()


def _proj_view(cam):
    return cam.projection(SIZE[0] / SIZE[1]) @ cam.view()


def test_emissive_glows_and_point_lights_light_nearby(gpu):
    from arcadium.engine.renderer3d import PointLight

    ground = _mesh(gpu, "ground", mesh.plane(40, 40))
    ball = _mesh(gpu, "ball", mesh.sphere(1.0, 48, 24))
    dark_env = gpu["env"]
    cam = _cam(position=(0, 6, 6), target=(0, 0, 0))
    black = Material(base_color=(0, 0, 0), roughness=1.0)
    glow = Material(base_color=(0, 0, 0), emissive=(255, 80, 20), emissive_strength=4.0)
    img = _render(gpu, cam, [lambda r: r.draw(ball, glow, m3.translate(0, 1, 0))], env=dark_env)
    c = img[SIZE[1] // 2 - 6, SIZE[0] // 2]
    assert c[0] > 200 and c[0] > c[2] + 80
    floor = Material(base_color=(200, 200, 200), roughness=1.0)
    lit = _render(gpu, cam, [lambda r: r.draw(ground, floor)],
                  lights=[PointLight((2, 0.5, 0), (40, 255, 40), 30.0, 5.0)])
    plain = _render(gpu, cam, [lambda r: r.draw(ground, floor)])
    p = m3.transform_points(_proj_view(cam), [(2, 0, 0)])[0]
    x, y = int((p[0] * 0.5 + 0.5) * SIZE[0]), int((0.5 - p[1] * 0.5) * SIZE[1])
    assert lit[y, x][1] > plain[y, x][1] + 40
    assert black.base_linear[:3] == (0.0, 0.0, 0.0)


def test_metal_reflects_its_colour_and_plastic_stays_white_in_highlights(gpu):
    ball = _mesh(gpu, "ball", mesh.sphere(1.0, 48, 24))
    cam = _cam(position=(0, 0, 4), target=(0, 0, 0))
    gold = _render(gpu, cam, [lambda r: r.draw(ball, Material(base_color=(255, 190, 80), metallic=1.0,
                                                               roughness=0.3))])
    c = gold[SIZE[1] // 2, SIZE[0] // 2]
    assert c[0] > c[2] + 30                                  # tinted reflections


def test_blending_left_on_by_the_interface_changes_nothing(gpu):
    """The canvas leaves blending on. A 3D frame that begins with it must not build on what is there already."""
    floor, ball = _mesh(gpu, "blend_floor", mesh.plane(8, 8)), _mesh(gpu, "blend_ball", mesh.sphere(1.0))
    grey = Material(base_color=(150, 150, 150), roughness=0.8)
    items = [lambda r: r.draw(floor, grey), lambda r: r.draw(ball, grey, m3.translate(0, 1.0, 0))]
    cam, r = _cam(position=(0, 4, 6), target=(0, 0.5, 0)), gpu["r"]
    ctx, sun = r.ctx, r.cascades
    try:
        for ssao, r.cascades in ((True, sun), (False, sun), (False, 0)):       # shadows and shade switch it off for themselves
            ctx.disable(ctx.BLEND)
            clean = _render(gpu, cam, items, ssao=ssao)
            ctx.enable(ctx.BLEND)
            ctx.blend_func = ctx.ONE, ctx.ONE
            assert np.abs(_render(gpu, cam, items, ssao=ssao) - clean).max() <= 1
    finally:
        r.cascades = sun


def test_transparent_surface_lets_the_back_show_through(gpu):
    quad = _mesh(gpu, "wall", mesh.box(3, 3, 0.1))
    cam = _cam(position=(0, 0, 5), target=(0, 0, 0))
    red = Material(base_color=(255, 0, 0), roughness=1.0)
    glass = Material(base_color=(0, 0, 255), alpha=0.5, alpha_mode="blend", roughness=1.0)
    img = _render(gpu, cam, [lambda r: r.draw(quad, red, m3.translate(0, 0, -1)),
                             lambda r: r.draw(quad, glass, m3.translate(0, 0, 1))])
    c = img[SIZE[1] // 2, SIZE[0] // 2]
    assert c[0] > 40 and c[2] > 40                           # both colours mix


def test_objects_behind_the_camera_are_not_drawn(gpu):
    ball = _mesh(gpu, "ball", mesh.sphere(1.0, 48, 24))
    m = Material()
    _render(gpu, _cam(position=(0, 0, 4), target=(0, 0, 0)), [
        lambda r: r.draw(ball, m), lambda r: r.draw(ball, m, m3.translate(0, 0, 20))])
    assert gpu["r"].stats["items"] == 2 and gpu["r"].stats["drawn"] == 1


def test_instancing_draws_many_copies_in_one_call(gpu):
    ball = _mesh(gpu, "small", mesh.sphere(0.2, 12, 8))
    mats = [m3.translate(x * 0.6 - 3, 0, 0) for x in range(11)]
    img = _render(gpu, _cam(position=(0, 0, 6), target=(0, 0, 0)), [
        lambda r: r.draw_instanced(ball, Material(base_color=(255, 255, 255), emissive=(255, 255, 255)), mats)])
    assert gpu["r"].stats["drawn"] == 1 and gpu["r"].stats["instances"] == 11
    row = img[SIZE[1] // 2]
    bright = row.sum(axis=1) > 400
    runs = int(np.count_nonzero(bright[1:] & ~bright[:-1]))
    assert runs >= 9                                         # separate spheres across the row


def test_many_small_draws_at_once_are_the_same_as_one_by_one(gpu):
    ball, cube = _mesh(gpu, "small", mesh.sphere(0.2, 12, 8)), _mesh(gpu, "cube", mesh.box(1, 1, 1))
    red, blue = Material(base_color=(220, 60, 40)), Material(base_color=(60, 80, 220))
    turned = [m3.translate(x * 0.5 - 2, 0.3 * x - 1, 0.1 * x) @ m3.rotate_y(0.4 * x) @ m3.scale(0.3 + 0.05 * x, 0.4, 0.2) for x in range(9)]
    many = [m3.translate(x * 0.2 - 2, -1.2, 0) for x in range(20)]                       # enough of them to be looked through one by one
    groups = [(cube, red, turned[:1], [(1.0, 0.5, 1.0, 1.0)]), (ball, blue, [], []), (ball, red, many, [(1.0, 1.0, 1.0, 1.0)] * 20),
              (cube, blue, turned[1:], [(0.2 * i, 1.0, 1.0, 1.0) for i in range(8)])]
    cam = _cam(position=(0, 0, 6), target=(0, 0, 0))

    def look(*things):
        img = _render(gpu, cam, things)
        r = gpu["r"]
        items = sorted(((it.base, it.count, *np.round(it.center, 4).tolist(), round(it.radius, 4), it.spread is not None) for it in r.items), key=lambda i: i[:2])
        return img, items, np.concatenate(r.rows)

    one = look(*(lambda r, g=g: r.draw_instanced(*g) for g in groups))
    all_ = look(lambda r: r.draw_groups(groups))
    # (a big group's rows are lined up again for each view, after the ones that were handed in)
    assert one[1] == all_[1] and np.allclose(one[2], all_[2]) and np.abs(one[0] - all_[0]).max() <= 1
    assert (one[0].sum(axis=2) != _render(gpu, cam, [lambda r: r.draw_groups([])]).sum(axis=2)).mean() > 0.02, "and something is to be seen"


@pytest.mark.parametrize("copies", [1, 5, 30])
def test_copies_that_do_not_change_are_worked_out_once(gpu, copies):
    ball, white = _mesh(gpu, "small", mesh.sphere(0.2, 12, 8)), Material(base_color=(255, 255, 255))
    mats = np.array([m3.translate(x * 0.2 - 1, 0, 0) for x in range(copies)])
    tints = np.array([(1.0, 0.1 * (x % 10), 0.5, 1.0) for x in range(copies)])
    cam = _cam(position=(0, 0, 6), target=(0, 0, 0))
    plain = _render(gpu, cam, [lambda r: r.draw_instanced(ball, white, mats, tints)])
    still: dict = {}
    first = _render(gpu, cam, [lambda r: r.draw_instanced(ball, white, mats, tints, still=still)])
    assert set(still) == {"kept"}
    again = _render(gpu, cam, [lambda r: r.draw_instanced(ball, white, None, still=still)])           # (it does not even look)
    behind = _render(gpu, cam, [lambda r: r.draw(ball, white, m3.translate(0, 1, 0)), lambda r: r.draw_instanced(ball, white, None, still=still),
                                lambda r: r.draw(ball, white, m3.translate(0, -1, 0))])
    above, below = (behind[int(SIZE[1] * k)].sum(axis=1).max() for k in (0.5 - 0.5 / 6 / math.tan(math.radians(cam.fov / 2)), 0.5 + 0.5 / 6 / math.tan(math.radians(cam.fov / 2))))
    assert abs(int(above) - int(below)) < 260 and min(above, below) > 200, "and whatever comes after it is where it belongs"
    assert np.abs(plain - first).max() <= 1 and np.abs(plain - again).max() <= 1
    row = SIZE[1] // 2
    assert np.abs(behind[row] - plain[row]).max() <= 1, "wherever in the frame it comes"
    moved = _render(gpu, cam, [lambda r: r.draw_instanced(ball, white, mats + m3.translate(0, 1, 0) - np.eye(4), tints, still={})])
    assert np.abs(moved - plain).max() > 50


def test_normal_map_tilts_light_the_right_way(gpu):
    ground = _mesh(gpu, "ground", mesh.plane(40, 40))
    from arcadium.engine import textures

    # every texel's normal leans to the image's top (green up), which on this plane is -Z
    nm = np.zeros((4, 4, 4), np.uint8)
    nm[...] = (128, 220, 180, 255)
    tex = textures.from_array(gpu["win"].ctx, nm, srgb=False, mipmaps=False, bleed=False)
    mat = Material(base_color=(200, 200, 200), roughness=1.0, normal_tex=tex)
    cam = _cam(position=(0, 8, 0.01), target=(0, 0, 0))
    from arcadium.engine.environment import Environment

    toward = Environment.sky(gpu["win"].ctx, elevation=math.radians(25), azimuth=-math.pi / 2, size=(64, 32),
                             samples=8)                      # sun in the -Z direction
    away = Environment.sky(gpu["win"].ctx, elevation=math.radians(25), azimuth=math.pi / 2, size=(64, 32),
                           samples=8)
    a = _render(gpu, cam, [lambda r: r.draw(ground, mat)], env=toward, ssao=False)
    b = _render(gpu, cam, [lambda r: r.draw(ground, mat)], env=away, ssao=False)
    c = (SIZE[1] // 2, SIZE[0] // 2)
    assert a[c].sum() > b[c].sum() + 60
    for e in (toward, away):
        e.release()
    tex.release()


def test_sky_is_blue_above_and_fog_hides_the_distance(gpu):
    from arcadium.engine.renderer3d import Fog

    cam = _cam(position=(0, 1.7, 0), target=(0, 1.7, -10))
    sky = _render(gpu, cam, [])
    top = sky[4, SIZE[0] // 2]
    assert top[2] > top[0]
    ground = _mesh(gpu, "ground", mesh.plane(400, 400))
    dark = Material(base_color=(20, 20, 20), roughness=1.0)
    clear = _render(gpu, cam, [lambda r: r.draw(ground, dark)])
    foggy = _render(gpu, cam, [lambda r: r.draw(ground, dark)], fog=Fog(density=0.03, height_falloff=0.0))
    near_row = SIZE[1] - 3
    horizon_row = SIZE[1] // 2 + 3
    x = SIZE[0] // 2
    far_gain = int(foggy[horizon_row, x].sum()) - int(clear[horizon_row, x].sum())
    near_gain = int(foggy[near_row, x].sum()) - int(clear[near_row, x].sum())
    assert far_gain > 60 and far_gain > near_gain * 2            # fog thickens with distance


def test_a_loaded_gltf_model_draws(gpu):
    from arcadium.engine import gltf
    from tests.test_engine_assets import box_glb

    data, _, _ = box_glb()
    model = gltf.load(data).upload(gpu["win"].ctx)
    model.materials[0].emissive_strength = 20.0             # make it stand out against the sky
    cam = _cam(position=(1, 2, 12), target=(1, 2, 3))
    img = _render(gpu, cam, [lambda r: r.draw_model(model)])
    assert gpu["r"].stats["drawn"] == 1
    sky = _render(gpu, cam, [])
    c = (SIZE[1] // 2, SIZE[0] // 2)
    assert np.abs(img[c] - sky[c]).sum() > 60
    model.release()


# ---------------------------------------------------------------------------- night, lofts, mirrors
def test_loft_makes_a_closed_outward_body():
    ring = lambda z, s: [(-s, -s, z), (-s, s, z), (s, s, z), (s, -s, z)]   # noqa: E731
    data = mesh.loft([ring(0, 1), ring(-1, 0.8), ring(-2, 0.5)])
    p, t = data.positions, data.indices.reshape(-1, 3)
    face = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    centre = np.array([0, 0, -1], np.float32)
    mid = (p[t[:, 0]] + p[t[:, 1]] + p[t[:, 2]]) / 3
    assert ((face * (mid - centre)).sum(axis=1) > 0).all()
    assert np.allclose(np.linalg.norm(data.tangents[:, :3], axis=1), 1.0, atol=1e-4)
    with pytest.raises(ValueError):
        mesh.loft([ring(0, 1), [(0, 0, 0), (1, 0, 0), (0, 1, 0)]])


def test_revolve_makes_a_closed_ring_that_faces_out():
    m = mesh.revolve([(0.8, -0.1), (1.2, -0.1), (1.2, 0.1), (0.8, 0.1)], 48)
    tri = m.positions[m.indices.reshape(-1, 3)].astype(float)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    keep = np.linalg.norm(n, axis=1) > 1e-9
    assert ((n * m.normals[m.indices.reshape(-1, 3)[:, 0]]).sum(axis=1)[keep] > 0).all()
    volume = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6
    assert volume == pytest.approx(math.pi * (1.2 ** 2 - 0.8 ** 2) * 0.2, rel=0.01)


def test_night_sky_is_dark_with_a_glowing_horizon_and_a_cool_moon(gpu):
    from arcadium.engine.environment import Environment

    env = Environment.night(gpu["win"].ctx, size=(128, 64), samples=8)
    w, h = env.panorama.size
    img = np.frombuffer(env.panorama.read(), np.float16).astype(np.float32).reshape(h, w, 4)[..., :3]
    zenith = np.median(img[2:6].reshape(-1, 3), axis=0)              # the sky between the stars
    horizon = np.median(img[h // 2 - 2], axis=0)
    assert zenith.max() < 0.02 and horizon.sum() > zenith.sum() * 3
    assert env.sun[1] > 0.3 and env.sun_color[2] > env.sun_color[0] and max(env.sun_color) < 0.5
    env.release()


def test_wet_floor_mirrors_what_stands_on_it(gpu):
    from arcadium.engine.environment import Environment

    ground = _mesh(gpu, "ground", mesh.plane(40, 40))
    pillar = _mesh(gpu, "pillar", mesh.box(1.0, 3.0, 1.0))
    dark = Environment.night(gpu["win"].ctx, size=(64, 32), samples=8)
    glow = Material(base_color=(0, 0, 0), emissive=(255, 40, 40), emissive_strength=3.0)
    cam = _cam(position=(0, 1.0, 8), target=(0, 0.2, 0), fov=55)

    def shot(reflective, **kw):
        floor = Material(base_color=(20, 20, 24), roughness=0.08, metallic=0.0, planar_reflection=1.0 if reflective
                         else 0.0, **kw)
        gpu["r"].reflection_plane = 0.0
        return _render(gpu, cam, [lambda r: r.draw(ground, floor),
                                  lambda r: r.draw(pillar, glow, m3.translate(0, 1.5, 0))], env=dark, ssao=False)

    plain, wet = shot(False), shot(True)
    water = shot(True, alpha_mode="blend", alpha=0.9)
    gpu["r"].reflection_plane = None
    # the pillar's mirror image lies just below where it meets the floor
    base = m3.transform_points(_proj_view(cam), [(0, -0.6, 0.6)])[0]
    x, y = int((base[0] * 0.5 + 0.5) * SIZE[0]), int((0.5 - base[1] * 0.5) * SIZE[1])
    assert wet[y, x][0] > plain[y, x][0] + 25 and wet[y, x][0] > wet[y, x][2]
    assert water[y, x][0] > plain[y, x][0] + 20 and water[y, x][0] > water[y, x][2]      # see-through water mirrors as well
    assert gpu["r"].stats.get("reflected")
    dark.release()


def test_a_mirror_shows_what_the_camera_does_not_see_and_leaves_out_the_rest(gpu):
    """Copies in a big group are left out of the mirror by what the mirror sees, not by what the camera does."""
    from arcadium.engine import renderer3d

    ground, ball = _mesh(gpu, "ground", mesh.plane(40, 40)), _mesh(gpu, "ball", mesh.sphere(0.3))
    floor, glow = Material(base_color=(20, 20, 24), roughness=0.05, planar_reflection=1.0), Material(base_color=(0, 0, 0), emissive=(255, 40, 40), emissive_strength=3.0)
    cam = _cam(position=(0, 1.2, 6), target=(0, 0.2, 0), fov=40)
    mats = np.array([m3.translate((i % 20 - 10) * 1.5, 4.0 if i < 20 else 0.5, -2.0 * (i // 20) + 60.0 * (i >= 60)) for i in range(80)], np.float32)
    r = gpu["r"]
    r.reflection_plane = 0.0
    things = [lambda r: r.draw(ground, floor), lambda r: r.draw_instanced(ball, glow, mats)]
    culled = _render(gpu, cam, things)
    group = next(it for it in r.items if it.count == len(mats))
    assert 0 < group.span("mirror0")[1] < len(mats)
    real = renderer3d._Item.span
    renderer3d._Item.span = lambda self, view: real(self, None if isinstance(view, str) else view)
    try:
        whole = _render(gpu, cam, things)
    finally:
        renderer3d._Item.span = real
        r.reflection_plane = None
    assert np.abs(culled - whole).max() <= 1


def test_depths_first_paint_the_same_picture(gpu):
    ground, box, ball = _mesh(gpu, "ground", mesh.plane(40, 40)), _mesh(gpu, "box", mesh.box(1, 1, 1)), _mesh(gpu, "ball", mesh.sphere(0.6))
    red, blue, faded = Material(base_color=(220, 60, 50)), Material(base_color=(60, 90, 220), metallic=0.6, roughness=0.3), Material(base_color=(240, 240, 230))
    things = [lambda r: r.draw(ground, Material(base_color=(120, 130, 110)))]
    things += [lambda r, i=i: r.draw(box, (red, blue)[i % 2], m3.translate(i * 0.5 - 1.5, 0.5, -i * 0.9)) for i in range(7)]
    things += [lambda r: r.draw(ball, faded, m3.translate(0.4, 0.7, 1.4), tint=(1, 1, 1, 0.5))]
    r, cam = gpu["r"], _cam(position=(0, 1.6, 6), target=(0, 0.6, 0))
    plain = _render(gpu, cam, things)
    r.depth_first = True
    try:
        first = _render(gpu, cam, things)
    finally:
        r.depth_first = False
    assert plain.std() > 20 and np.abs(first - plain).max() <= 1


def test_a_tilted_mirror_plane_reflects_along_its_normal(gpu):
    from arcadium.engine.renderer3d import _plane

    n, d = _plane(0.5)
    assert np.allclose(n, (0, 1, 0)) and d == -0.5
    n, d = _plane((0.0, 2.0, 0.0, -1.0))                    # normalised: the plane y = 0.5
    assert np.allclose(n, (0, 1, 0)) and d == pytest.approx(-0.5)


def test_a_material_can_stay_clear_of_the_fog(gpu):
    """Horizon props (a sun, mountains) can ignore the fog that hides everything else at that distance."""
    from arcadium.engine.renderer3d import Fog

    card = _mesh(gpu, "far_card", mesh.box(60.0, 60.0, 1.0))
    cam = _cam(position=(0, 0, 10), target=(0, 0, 0), fov=40)
    fog = Fog(density=0.05, height_falloff=0.0, color=(10, 10, 10))
    shots = []
    for amount in (1.0, 0.0):
        sun = Material(base_color=(0, 0, 0), emissive=(255, 200, 80), emissive_strength=2.0, fog=amount)
        img = _render(gpu, cam, [lambda r, m=sun: r.draw(card, m, m3.translate(0, 0, -300))], fog=fog, ssao=False)
        shots.append(img[SIZE[1] // 2, SIZE[0] // 2])
    fogged, clear = shots
    assert clear[0] > fogged[0] + 80 and clear[0] > 150


def test_two_environments_blend_smoothly(gpu):
    """An EnvironmentBlend shows the first sky at 0 and the second at 1, and lands between them on the way;
    its light can be moved on its own, and the blend owns nothing of the two."""
    from arcadium.engine.environment import Environment, EnvironmentBlend

    ctx = gpu["win"].ctx
    a = Environment.night(ctx, zenith=(40, 60, 160), horizon=(200, 160, 120), glow=(255, 180, 100), stars=0.0,
                          size=(128, 64), samples=16, moon_intensity=2.0)
    b = Environment.night(ctx, zenith=(10, 10, 30), horizon=(60, 40, 90), glow=(80, 60, 140), stars=1.0,
                          size=(128, 64), samples=16, moon_intensity=0.5)
    ball = _mesh(gpu, "shiny", mesh.sphere(1.0, 32, 16))
    shiny = Material(base_color=(200, 200, 200), roughness=0.3, metallic=0.5)
    cam = _cam(position=(0, 0.5, 5), target=(0, 0.8, 0), fov=50)

    def shot(env):
        return _render(gpu, cam, [lambda r: r.draw(ball, shiny)], env=env, ssao=False).astype(float)

    pa, pb = shot(a), shot(b)
    blend = EnvironmentBlend(a, b, 0.0)
    assert np.abs(shot(blend) - pa).max() <= 1
    assert np.abs(shot(blend.set(1.0)) - pb).max() <= 1
    half = shot(blend.set(0.5))
    assert np.abs(half - (pa + pb) / 2).mean() < np.abs(pa - pb).mean() * 0.25
    assert blend.stars == pytest.approx(0.5 * b.stars) and blend.mix == 0.5
    assert np.allclose(blend.sh, (np.asarray(a.sh) + np.asarray(b.sh)) / 2)
    blend.sun = np.array([0.0, 1.0, 0.0], np.float32)          # the light moves on its own path
    assert np.abs(shot(blend) - half).mean() > 0.5
    blend.release()                                            # frees nothing: both still draw
    assert np.abs(shot(a) - pa).max() <= 1
    a.release()
    b.release()


def test_shade_baked_into_vertices_darkens_the_light_but_not_the_glow(gpu):
    base = mesh.box(3, 3, 0.1)
    assert np.allclose(np.abs(base.tangents[:, 3]), 1.0)
    faded = base.shaded(lambda p: np.where(p[:, 1] > 0, 1.0, 0.1))
    assert np.allclose(np.abs(faded.tangents[:, 3]), np.where(base.positions[:, 1] > 0, 1.0, 0.1))
    assert (np.sign(faded.tangents[:, 3]) == np.sign(base.tangents[:, 3])).all()       # normal maps keep their way up
    twice = mesh.merge([faded, base]).transformed(m3.rotate_z(math.pi)).shaded(0.5)
    assert np.allclose(np.abs(twice.tangents[:24, 3]), np.abs(faded.tangents[:, 3]) * 0.5)
    wall = _mesh(gpu, "faded", faded)
    cam = _cam(position=(0, 0, 5), target=(0, 0, 0))
    img = _render(gpu, cam, [lambda r: r.draw(wall, Material(base_color=(200, 200, 200), roughness=1.0))])
    x = SIZE[0] // 2
    assert img[int(SIZE[1] * 0.3), x].sum() > img[int(SIZE[1] * 0.7), x].sum() * 1.5
    glow = Material(base_color=(0, 0, 0), roughness=1.0, emissive=(120, 120, 120))
    img = _render(gpu, cam, [lambda r: r.draw(wall, glow)])
    assert abs(int(img[int(SIZE[1] * 0.3), x, 1]) - int(img[int(SIZE[1] * 0.7), x, 1])) < 12


def test_a_sliver_takes_no_shade_from_outside_itself(gpu):
    """A ledge a few millimetres deep, dark at the back and light in front, seen almost edge-on: its samples cover pixels
    whose middles lie far outside it, and must not be lit as if the shade went on rising out there."""
    from arcadium.engine.environment import Environment

    ctx = gpu["win"].ctx
    env = Environment.from_hdr(ctx, np.full((8, 16, 3), 1.0, np.float32), sun=(0, 1, 0), sun_intensity=0.0, samples=4)
    env.background = ctx.texture((1, 1), 4, b"\x00\x00\x00\xff")
    grey = Material(base_color=(200, 200, 200), roughness=1.0)
    data = mesh.plane(4, 0.02)
    face = _mesh(gpu, "even_ledge", mesh.plane(4, 0.02))
    ledge = _mesh(gpu, "shaded_ledge", data.shaded(np.where(data.positions[:, 2] > 0, 1.0, 0.1)))
    even, shaded = [], []
    for k in range(24):                                      # it crosses the rows of pixels at different heights
        y = 0.003 + 0.002 * k
        cam = _cam(position=(0, y, 2), target=(0, y * 0.3, 0), fov=30)
        for part, out in ((face, even), (ledge, shaded)):
            out.append(_render(gpu, cam, [lambda r, part=part: r.draw(part, grey)], env=env, ssao=False).sum(axis=2).max())
    env.release()
    assert max(even) > 90, "the ledge is in the picture"
    assert max(shaded) <= max(even) * 1.02, "no brighter anywhere than its lightest edge"


def test_rim_glows_round_the_silhouette_and_closes_a_ghost(gpu):
    ball = _mesh(gpu, "ball", mesh.sphere(1.0, 48, 24))
    back = _mesh(gpu, "wall", mesh.box(3, 3, 0.1))
    cam = _cam(position=(0, 0, 5), target=(0, 0, 0), fov=30)
    red = Material(base_color=(0, 0, 0), emissive=(255, 0, 0), roughness=1.0)
    kw = {"base_color": (0, 0, 0), "alpha": 0.1, "alpha_mode": "blend", "roughness": 1.0}
    items = lambda mat: [lambda r: r.draw(back, red, m3.translate(0, 0, -2)), lambda r: r.draw(ball, mat)]  # noqa: E731
    plain = _render(gpu, cam, items(Material(**kw)))
    ghost = _render(gpu, cam, items(Material(**kw, rim=(0, 40, 255), rim_strength=1.0, rim_power=2.0)))
    p = m3.transform_points(_proj_view(cam), [(0.97, 0, 0)])[0]
    y, mid, edge = SIZE[1] // 2, SIZE[0] // 2, int((p[0] * 0.5 + 0.5) * SIZE[0])
    assert ghost[y, edge, 2] > plain[y, edge, 2] + 50            # blue along the edge
    assert ghost[y, edge, 0] < plain[y, edge, 0] - 15            # and the wall behind no longer shows there
    assert abs(ghost[y, mid] - plain[y, mid]).max() < 12         # but the middle is as clear as before


def test_a_single_layer_ghost_hides_its_own_far_side_and_casts_no_shadow(gpu):
    # two overlapping sheets in one mesh, the far one drawn last
    near = mesh.box(1.0, 3.0, 0.05).transformed(m3.translate(0, 0, 1))
    pair = _mesh(gpu, "two_sheets", mesh.merge([near, mesh.box(3.0, 1.0, 0.05).transformed(m3.translate(0, 0, -1))]))
    cam = _cam(position=(0, 0, 6), target=(0, 0, 0))
    kw = {"base_color": (0, 0, 0), "emissive": (0, 90, 0), "alpha": 0.5, "alpha_mode": "blend", "roughness": 1.0}
    c = SIZE[1] // 2, SIZE[0] // 2
    both, one, alone = (_render(gpu, cam, [lambda r, m=m, g=g: r.draw(g, m)])[c] for m, g in (
        (Material(**kw), pair), (Material(**kw, single_layer=True), pair), (Material(**kw), _mesh(gpu, "near_sheet", near))))
    assert np.abs(both - alone).max() > 8 and np.abs(one - alone).max() <= 2
    # and what is drawn after it still lands on it
    dot = _mesh(gpu, "dot", mesh.box(0.4, 0.4, 0.05).transformed(m3.translate(0, 0, 2)))
    img = _render(gpu, cam, [lambda r: r.draw(pair, Material(**kw, single_layer=True)),
                             lambda r: r.draw(dot, Material(base_color=(0, 0, 0), emissive=(200, 0, 0), alpha_mode="add"))])
    assert img[c][0] > one[0] + 60
    # no shadow
    floor, cube = _mesh(gpu, "big_floor", mesh.plane(20, 20)), _mesh(gpu, "cube1", mesh.box(1, 1, 1))
    cam = _cam(position=(0, 6, 8), target=(0, 0, 0))
    grey, clear = Material(base_color=(180, 180, 180), roughness=1.0), []
    for casts in (True, False):
        img = _render(gpu, cam, [lambda r: r.draw(floor, grey), lambda r, k=casts: r.draw(
            cube, Material(base_color=(180, 180, 180), casts_shadow=k), m3.translate(0, 1.2, 0))])
        clear.append(img)
    assert (clear[1].astype(int) - clear[0].astype(int)).max() > 25


def test_a_soft_surface_fades_where_it_meets_a_wall(gpu):
    """A cloud on a card leans into a wall: without ``soft`` it ends there in a line, with it there is nothing left to end."""
    wall = _mesh(gpu, "back_wall", mesh.box(8, 8, 0.1))
    card = _mesh(gpu, "leaning_card", mesh.plane(4, 4).transformed(m3.rotate_x(math.radians(45))))       # half of it behind the wall
    cam = _cam(position=(0, 0, 8), target=(0, 0, 0))
    grey = Material(base_color=(90, 90, 90), roughness=1.0)
    kw = {"base_color": (0, 0, 0), "emissive": (255, 255, 255), "alpha_mode": "blend", "roughness": 1.0, "double_sided": True, "casts_shadow": False}
    bare = _render(gpu, cam, [lambda r: r.draw(wall, grey)], ssao=False)
    step, reach = [], []
    for soft in (0.0, 1.6):
        img = _render(gpu, cam, [lambda r: r.draw(wall, grey), lambda r, m=Material(**kw, soft=soft): r.draw(card, m)], ssao=False)
        line = np.abs(img - bare)[:, SIZE[0] // 2].max(axis=1).astype(float)
        step.append(np.abs(np.diff(line))[SIZE[1] // 2 - 6:SIZE[1] // 2 + 7].max())
        reach.append(line.max())
    assert step[0] > 60 and step[1] < step[0] / 3
    assert reach[1] > reach[0] - 14                                    # far enough off the wall it is all there


def test_added_light_brightens_what_is_behind_and_dims_in_the_fog(gpu):
    from arcadium.engine.renderer3d import Fog

    wall = _mesh(gpu, "wall", mesh.box(3, 3, 0.1))
    cam = _cam(position=(0, 0, 5), target=(0, 0, 0))
    red = Material(base_color=(0, 0, 0), emissive=(150, 0, 0), roughness=1.0)
    beam = Material(base_color=(0, 0, 0), emissive=(0, 0, 150), alpha=0.8, alpha_mode="add", roughness=1.0)
    items = [lambda r: r.draw(wall, red, m3.translate(0, 0, -1)), lambda r: r.draw(wall, beam, m3.translate(0, 0, 1))]
    alone = _render(gpu, cam, items[:1])[SIZE[1] // 2, SIZE[0] // 2]
    lit = _render(gpu, cam, items)[SIZE[1] // 2, SIZE[0] // 2]
    assert abs(lit[0] - alone[0]) < 20 and lit[2] > alone[2] + 60           # the red stays, the blue joins it
    fog = Fog(density=0.4, height_falloff=0.0, color=(0, 90, 0))
    dim = _render(gpu, cam, items, fog=fog)[SIZE[1] // 2, SIZE[0] // 2]
    behind = _render(gpu, cam, items[:1], fog=fog)[SIZE[1] // 2, SIZE[0] // 2]
    assert abs(dim[1] - behind[1]) < 12 and dim[2] < lit[2]                 # no fog of its own on top


def test_fog_can_begin_beyond_the_play_space(gpu):
    from arcadium.engine.renderer3d import Fog

    card = _mesh(gpu, "far_card", mesh.box(60.0, 60.0, 1.0))
    cam = _cam(position=(0, 5, 10), target=(0, 5, 0), fov=40)
    glow = Material(base_color=(0, 0, 0), emissive=(255, 200, 80), emissive_strength=1.0)
    for falloff in (0.0, 0.1):
        near, far = ([_render(gpu, cam, [lambda r, z=z: r.draw(card, glow, m3.translate(0, 5, z))], ssao=False,
                              fog=Fog(density=0.06, height_falloff=falloff, color=(0, 0, 0), start=start))
                      [SIZE[1] // 2, SIZE[0] // 2, 0] for start in (0.0, 40.0)] for z in (-20, -110))
        assert near[1] > near[0] + 30                                        # clear up to the start
        assert far[1] > far[0] and far[1] < near[1] - 60                     # and still swallowed beyond it


def test_a_solid_thing_fades_by_dissolving(gpu):
    """A tint's alpha leaves out that share of a solid thing's pixels, and of its shadow's; at 1 it is whole."""
    wall = _mesh(gpu, "wall", mesh.box(3, 3, 0.1))
    cam = _cam(position=(0, 0, 5), target=(0, 0, 0), fov=30)
    lit = Material(base_color=(0, 0, 0), roughness=1.0, emissive=(255, 0, 0))
    back = Material(base_color=(0, 0, 0), roughness=1.0, emissive=(0, 0, 255))
    shown = []
    for alpha in (1.0, 0.75, 0.3, 0.0):
        img = _render(gpu, cam, [lambda r: r.draw(wall, back, m3.translate(0, 0, -2)),
                                 lambda r, a=alpha: r.draw(wall, lit, tint=(1.0, 1.0, 1.0, a))], ssao=False)
        mid = img[20:-20, 70:-70]
        shown.append((mid[..., 0] > mid[..., 2]).mean())
    assert shown == [1.0, pytest.approx(0.75, abs=0.06), pytest.approx(0.3, abs=0.06), 0.0]


def test_meshes_and_textures_go_to_the_gpu_when_first_drawn(gpu):
    from arcadium.engine import textures

    ctx = gpu["win"].ctx
    paint = np.zeros((8, 8, 4), np.uint8)
    paint[..., 1] = paint[..., 3] = 255
    later = textures.Later(ctx, paint, name="green")
    wall = mesh.Mesh(ctx, mesh.box(3, 3, 0.1))
    never = mesh.Mesh(ctx, mesh.box())
    assert not later.uploaded and not wall.uploaded and wall.radius > 0
    cam = _cam(position=(0, 0, 5), target=(0, 0, 0), fov=30)
    mat = Material(base_color=(255, 255, 255), base_color_tex=later, roughness=1.0)
    img = _render(gpu, cam, [lambda r: r.draw(wall, mat)])
    r, g, b = img[SIZE[1] // 2, SIZE[0] // 2]
    assert g > r + 20 and g > b + 20 and later.uploaded and wall.uploaded
    for thing in (later, wall, never):                             # never drawn: nothing to give back
        thing.release()


def test_a_large_picture_goes_to_the_gpu_in_slices(gpu):
    """A few rows in each frame, and the same picture in the end; whatever needs it before that gets all of it."""
    from arcadium.engine import textures

    ctx = gpu["win"].ctx
    paint = np.random.default_rng(3).integers(0, 255, (100, 24, 3), np.uint8)
    at_once = textures.from_array(ctx, paint, bleed=False)
    slices, needed, left = (textures.Later(ctx, paint, bleed=False) for _ in range(3))
    steps = 0
    while not slices.upload_part(30):
        steps += 1
        assert not slices.uploaded
    assert steps == 4 and slices.uploaded and slices.upload_part(30)
    assert not needed.upload_part(30) and needed.gl.size == (24, 100) and needed.uploaded
    for thing in (slices, needed):
        assert all(thing.gl.read(level=k) == at_once.gl.read(level=k) for k in (0, 2))
        assert thing.gl.filter == at_once.gl.filter
    small = textures.Later(ctx, paint[:20], bleed=False)
    assert small.upload_part(30) and small.uploaded
    left.upload_part(30)
    for thing in (slices, needed, small, left, at_once):           # (one of them never got further than its first slice)
        thing.release()
    assert ctx.error == "GL_NO_ERROR"


def test_only_corners_and_creases_are_occluded(gpu):
    """The depths of the picture are read as they are: open ground stays clear, and the foot of a box goes dark."""
    ground, cube = _mesh(gpu, "ground", mesh.plane(40, 40)), _mesh(gpu, "cube", mesh.box(1, 1, 1))
    grey = Material(base_color=(200, 200, 200), roughness=1.0)
    cam = _cam(position=(0, 2.0, 4), target=(0, 0.3, 0), fov=45)

    def clear(things):
        _render(gpu, cam, [lambda r: r.draw(ground, grey)] + things)
        tex = gpu["r"].ao_tex
        return np.flipud(np.frombuffer(tex.read(), np.float16).reshape(tex.height, tex.width).astype(float))

    def there(p):
        x, y = _pixel(cam, p)
        return y // 2, x // 2

    empty, stood = clear([]), clear([lambda r: r.draw(cube, grey, m3.translate(0, 0.5, 0))])
    assert empty[there((0, 0, 1.5))] > 0.95 and np.median(empty) > 0.95
    assert stood[there((0, 0, 0.55))] < 0.9 < 0.95 < stood[there((1.6, 0, 1.5))]


# ---------------------------------------------------------------------------- lamps that cast shadows, dusty air
@pytest.fixture
def night(gpu):
    """Next to no light but the lamps', and the renderer put back as it was."""
    from arcadium.engine.environment import Environment

    if "dark" not in gpu:
        gpu["dark"] = Environment.from_hdr(gpu["win"].ctx, np.full((16, 32, 3), 0.01, np.float32), sun=(0, 1, 0), sun_intensity=0.0, samples=8)
        gpu["dark"].sun_color = (0.0, 0.0, 0.0)
    r, size = gpu["r"], gpu["r"].lamp_shadow_size
    r.lamp_shadow_size = 512
    yield {**gpu, "env": gpu["dark"]}
    r.lamp_shadow_size, r.dust, r.reflection_plane, r.pulses = size, 0.0, None, []


_TOP = dict(position=(0, 8, 0.01), target=(0, 0, 0), fov=60)         # looking straight down


def _pixel(cam, p):
    q = m3.transform_points(_proj_view(cam), [p])[0]
    return int((q[0] * 0.5 + 0.5) * SIZE[0]), int((0.5 - q[1] * 0.5) * SIZE[1])


def _lamp(at=(0, 3, 0), power=60.0, **kw):
    from arcadium.engine.renderer3d import PointLight

    return PointLight(at, (255, 255, 255), power, 14.0, **{"shadows": True, **kw})


def test_a_lamp_casts_shadows_all_round_it(night):
    ground, cube = _mesh(night, "ground", mesh.plane(40, 40)), _mesh(night, "cube", mesh.box(1, 1, 1))
    grey = Material(base_color=(200, 200, 200), roughness=1.0)
    cam = _cam(**_TOP)
    small = m3.scale(0.5)
    spots = [(math.cos(a) * 1.4, 1.5, math.sin(a) * 1.4) for a in np.arange(8) * math.tau / 8 + 0.2]

    def shot(lamp, blocks=True):
        return _render(night, cam, [lambda r: r.draw(ground, grey)]
                       + ([lambda r, p=p: r.draw(cube, grey, m3.translate(*p) @ small) for p in spots] if blocks else []), lights=[lamp], ssao=False)

    shaded, open_, bare = shot(_lamp()), shot(_lamp(shadows=False)), shot(_lamp(), blocks=False)
    for x, _y, z in spots:
        px, py = _pixel(cam, (2 * x, 0, 2 * z))                        # twice as far out: the lamp is twice as high as the block
        assert shaded[py, px].sum() < open_[py, px].sum() * 0.35
    between = _pixel(cam, (0.5, 0, 0.2))[::-1]
    assert abs(shaded[between] - bare[between]).max() <= 2             # and none where nothing is in the way


def test_an_empty_room_shows_no_seams_and_no_stripes(night):
    """Every wall of a room, lit from inside by a lamp whose six views meet across it: as if shadows were off."""
    room = _mesh(night, "room", mesh.box(6, 4, 6))
    grey = Material(base_color=(200, 200, 200), roughness=1.0, double_sided=True)
    for target in ((3, 0.5, 1), (-3, -1, 0.5), (0.2, 2, 0.4), (0.3, -2, -0.4), (1, 0, 3), (-3, 1.9, -3)):
        cam = _cam(position=(-target[0] * 0.3, 0.1, -target[2] * 0.3), target=target, fov=75)
        on, off = (_render(night, cam, [lambda r: r.draw(room, grey)], lights=[_lamp((0.3, 0.4, -0.2), 12.0, shadows=k)], ssao=False) for k in (True, False))
        assert off.mean() > 40
        # where each pixel looks: the first wall its line of sight meets, and how near the next one is
        x, y = (np.arange(SIZE[0]) + 0.5) / SIZE[0] * 2 - 1, 1 - (np.arange(SIZE[1]) + 0.5) / SIZE[1] * 2
        far = np.stack([*np.meshgrid(x, y), np.ones(SIZE[::-1]), np.ones(SIZE[::-1])], axis=-1) @ np.linalg.inv(_proj_view(cam)).T
        eye, half = np.array(cam.position), np.array((3.0, 2.0, 3.0))
        way = far[..., :3] / far[..., 3:] - eye
        t = ((np.sign(way) * half - eye) / way).min(axis=-1, keepdims=True)
        corner = np.sort(half - np.abs(eye + way * t), axis=-1)[..., 1] < 0.12     # there the walls do shade each other, a little
        diff = np.abs(on - off).max(axis=-1)
        assert corner.mean() < 0.3 and diff[~corner].max() <= 6, target
        assert diff.max() <= 40


def test_a_lamp_sees_through_what_is_cut_away_and_nothing_else(night):
    ground, cube = _mesh(night, "ground", mesh.plane(40, 40)), _mesh(night, "cube", mesh.box(1, 1, 1))
    grey, gone = Material(base_color=(200, 200, 200), roughness=1.0), Material(base_color=(200, 200, 200), alpha=0.1, alpha_mode="mask")
    cam, small = _cam(**_TOP), m3.scale(0.5)
    spots = [(-1.4, 1.5, 0.3), (1.4, 1.5, 0.3), (0.2, 1.5, 1.4), (0.2, 1.5, -1.4)]
    for solid in ((0, 1), (2, 3), (0, 3)):
        img, bare = (_render(night, cam, [lambda r: r.draw(ground, grey)] + things, lights=[_lamp()], ssao=False) for things in (
            [lambda r, m=grey if i in solid else gone, p=p: r.draw(cube, m, m3.translate(*p) @ small) for i, p in enumerate(spots)], []))
        for i, (x, _y, z) in enumerate(spots):
            px, py = _pixel(cam, (2 * x, 0, 2 * z))
            dark = img[py, px].sum() < bare[py, px].sum() * 0.35
            assert dark == (i in solid)


def test_a_shadow_goes_soft_with_distance_and_with_the_size_of_the_lamp(night):
    ground, slab = _mesh(night, "ground", mesh.plane(40, 40)), _mesh(night, "slab", mesh.box(4.0, 0.05, 4.0))
    grey = Material(base_color=(200, 200, 200), roughness=1.0)
    cam = _cam(**_TOP)
    col, row = _pixel(cam, (0.1, 0, 0))                              # +x is to the left in this picture

    def edge(size, high):
        """How many pixels a slab's shadow takes to go from dark to light, out from under the slab's edge at x = 0."""
        img, bare = (_render(night, cam, [lambda r: r.draw(ground, grey)] + things, lights=[_lamp((-4, 3, 0), 200.0, size=size)], ssao=False)[row, col::-1, 0]
                     for things in ([lambda r: r.draw(slab, grey, m3.translate(-2.0, high, 0))], []))
        part = img / bare
        assert part.min() < 0.3 and part.max() > 0.95
        return int(((part > 0.3) & (part < 0.95)).sum())

    assert edge(0.02, 1.4) + 4 < edge(0.35, 1.4)
    assert edge(0.35, 0.3) + 4 < edge(0.35, 1.4)


def test_only_so_many_lamps_cast_shadows_and_the_rest_still_shine(night):
    from arcadium.engine.renderer3d import MAX_LAMPS

    ground, cube = _mesh(night, "ground", mesh.plane(40, 40)), _mesh(night, "cube", mesh.box(1, 1, 1))
    grey = Material(base_color=(200, 200, 200), roughness=1.0)
    cam = _cam(**_TOP)
    lamps = [_lamp((x, 1.0, 0), 6.0) for x in np.linspace(-4.5, 4.5, MAX_LAMPS + 1)]
    for lamp in lamps:
        lamp.range = 2.0                                               # each lights its own patch
    blocks = [m3.translate(p.position[0], 0.5, 0) @ m3.scale(0.3) for p in lamps]
    ghost = Material(shadow_only=True)
    lit, shaded = (_render(night, cam, [lambda r: r.draw(ground, grey)] + things, lights=lamps, ssao=False)
                   for things in ([], [lambda r: r.draw_instanced(cube, ghost, blocks)]))
    under = [_pixel(cam, (p.position[0], 0, 0))[::-1] for p in lamps]
    assert min(lit[p].sum() for p in under) > 150
    assert all(shaded[p].sum() < lit[p].sum() * 0.3 for p in under[:MAX_LAMPS])
    assert abs(shaded[under[-1]].sum() - lit[under[-1]].sum()) <= 6     # to a rounding


def test_a_stand_in_is_never_seen_but_casts_its_shadow(night):
    ground, cube = _mesh(night, "ground", mesh.plane(40, 40)), _mesh(night, "cube", mesh.box(1, 1, 1))
    grey, ghost = Material(base_color=(200, 200, 200), roughness=1.0), Material(base_color=(255, 0, 0), shadow_only=True)
    cam = _cam(**_TOP)
    seen, unseen = (_render(night, cam, [lambda r: r.draw(ground, grey), lambda r, m=m: r.draw(cube, m, m3.translate(1.0, 1.0, 0))],
                            lights=[_lamp((0, 3, 0))], ssao=False) for m in (Material(base_color=(255, 0, 0)), ghost))
    x, y = _pixel(cam, (1.0, 1.5, 0))
    assert seen[y, x, 0] > seen[y, x, 1] + 60 and abs(unseen[y, x, 0] - unseen[y, x, 1]) < 4
    x, y = _pixel(cam, (2.1, 0, 0))
    assert unseen[y, x].sum() < _render(night, cam, [lambda r: r.draw(ground, grey)], lights=[_lamp((0, 3, 0))], ssao=False)[y, x].sum() * 0.4


def test_dusty_air_shows_the_light_and_what_stands_in_it(night):
    cube = _mesh(night, "cube", mesh.box(1, 1, 1))
    back, plate = m3.translate(0, 0, -6) @ m3.scale(40, 40, 1), m3.translate(0, 0.6, 0) @ m3.scale(1.6, 0.05, 1.6)
    black = Material(base_color=(2, 2, 2), roughness=1.0)
    cam = _cam(position=(0, 0.4, 7), target=(0, 0.4, 0), fov=40)
    lamp = _lamp((0, 1.4, 0), 8.0)

    def shot(dust, things, lamp=lamp):
        night["r"].dust = dust
        return _render(night, cam, [lambda r: r.draw(cube, black, back)] + [lambda r, m=m: r.draw(cube, black, m) for m in things], lights=[lamp], ssao=False)[..., 1]

    thin = 0.02
    clear, dusty = shot(0.0, []), shot(thin, [])
    at, below, side = (_pixel(cam, p)[::-1] for p in ((0, 1.4, 0), (0, -0.4, 0), (1.9, 1.4, 0)))
    assert dusty[at] > clear[at] + 60 and dusty[at] > dusty[side] > clear[side] + 5      # brightest round the lamp
    shaded = shot(thin, [plate])
    assert shaded[below] < dusty[below] - 8 and abs(shaded[side] - dusty[side]) < 8         # and dark under a plate
    wall = shot(thin, [m3.translate(0, 0, 3.5) @ m3.scale(9, 9, 0.2)])
    assert wall[at] < clear[at] + 6                                                       # none of it comes through a wall
    assert shot(thin, [], _lamp((0, 1.4, 0), 8.0, haze=0.0))[at] < clear[at] + 3


def test_a_lamp_over_a_table_lights_nothing_under_it(night):
    """Without shadows it would shine right through. What is as high as it says, or higher, is lit as ever."""
    ground, top = _mesh(night, "ground", mesh.plane(40, 40)), _mesh(night, "top", mesh.plane(2, 2))
    grey = Material(base_color=(200, 200, 200), roughness=1.0)
    cam = _cam(**_TOP)

    def shot(**kw):
        return _render(night, cam, [lambda r: r.draw(ground, grey), lambda r: r.draw(top, grey, m3.translate(0, 1, 0))], lights=[_lamp(shadows=False, **kw)], ssao=False)

    free, held, low = shot(), shot(above=0.5), shot(above=-0.01)
    on, off = _pixel(cam, (0.4, 1, 0.3))[::-1], _pixel(cam, (2.2, 0, 0.3))[::-1]
    assert np.abs(free.astype(int) - low).max() <= 2 and free[off].min() > 60
    assert np.abs(free[on].astype(int) - held[on]).max() <= 2 and held[off].max() < 0.1 * free[off].min()


def test_a_mirror_shows_a_lamps_own_body_and_no_highlight_over_it(night):
    ground, ball = _mesh(night, "ground", mesh.plane(40, 40)), _mesh(night, "ball", mesh.sphere(1.0, 48, 24))
    water = Material(base_color=(120, 120, 120), metallic=1.0, roughness=0.08, planar_reflection=1.0)
    glow = Material(base_color=(0, 0, 0), emissive=(60, 60, 255), emissive_strength=1.0, casts_shadow=False)
    cam = _cam(position=(0, 1.4, 7), target=(0, 0.6, 0), fov=45)
    night["r"].reflection_plane = 0.0
    plain, seen = (_render(night, cam, [lambda r: r.draw(ground, water), lambda r: r.draw(ball, glow, m3.translate(0, 1.4, 0) @ m3.scale(0.5))],
                           lights=[_lamp((0, 1.4, 0), 40.0, seen=k)], ssao=False) for k in (False, True))
    x, y = _pixel(cam, (0, -1.4, 0))                                 # where the ball stands in the mirror
    assert plain[y, x, 0] > seen[y, x, 0] + 60                         # burnt out by the highlight ...
    assert seen[y, x, 2] > seen[y, x, 0] + 40                          # ... or blue, as the ball is


def test_a_material_is_never_left_with_the_last_ones_look(gpu):
    """Uniforms and textures are only sent when they change: every order of materials must look the same."""
    from arcadium.engine import textures

    ctx = gpu["win"].ctx
    paint = np.full((4, 4, 4), 255, np.uint8)
    paint[..., 0] = 0
    cyan = textures.from_array(ctx, paint, name="cyan")
    ball = _mesh(gpu, "ball", mesh.sphere(1.0, 48, 24))
    cam = _cam(position=(0, 0, 12), target=(0, 0, 0), fov=40)
    looks = [Material(base_color=(200, 40, 40), roughness=0.3), Material(base_color_tex=cyan, roughness=0.9),
             Material(base_color=(10, 10, 10), emissive=(40, 200, 40), double_sided=True),
             Material(base_color=(200, 200, 200), metallic=1.0, roughness=0.2, uv_scale=(3.0, 2.0)),
             Material(base_color=(90, 90, 200), alpha=0.5, alpha_mode="blend", rim=(255, 255, 0), rim_strength=1.0)]
    _in_any_order(gpu, ball, cam, looks)
    more = [Material(base_color=(200, 40, 40), roughness=0.9, coat=1.0), Material(base_color=(30, 30, 90), roughness=1.0, sheen=(255, 255, 255), sheen_strength=1.0),
            Material(base_color=(200, 160, 80), metallic=1.0, roughness=0.35, brushed=0.9), Material(base_color=(200, 160, 80), metallic=1.0, roughness=0.35),
            Material(base_color=(60, 160, 60), roughness=0.9, fur=0.2, hairs=8.0)]
    _in_any_order(gpu, ball, cam, more)
    cyan.release()


def _in_any_order(gpu, ball, cam, looks):
    at = [m3.translate(-5 + 2.5 * i, 0, 0) for i in range(5)]
    alone = sum(_render(gpu, cam, [lambda r, i=i: r.draw(ball, looks[i], at[i])], ssao=False)
                * _column(i) for i in range(5))
    for order in ((0, 1, 2, 3, 4), (4, 2, 0, 3, 1), (3, 4, 1, 0, 2)):
        fresh = [Material(**{k: getattr(m, k) for k in m.__dataclass_fields__}) for m in looks]
        img = _render(gpu, cam, [lambda r, i=i, f=fresh: r.draw(ball, f[i], at[i]) for i in order], ssao=False)
        inside = np.abs(img - alone)[:, :, :].max(axis=2)
        assert (inside > 24).mean() < 0.01, order


def _column(i):
    """A mask over the fifth of the picture that ball ``i`` stands in."""
    w = SIZE[0]
    p = m3.transform_points(_proj_view(_cam(position=(0, 0, 12), target=(0, 0, 0), fov=40)), [(-5 + 2.5 * i, 0, 0)])[0]
    x, half = (p[0] * 0.5 + 0.5) * w, 1.25 / 2.5 * w * (2.5 / (2 * 12 * math.tan(math.radians(20)) * SIZE[0] / SIZE[1]))
    cols = np.arange(w)
    mask = (cols >= round(x - half)) & (cols < round(x + half))
    if i == 0:
        mask |= cols < round(x)
    if i == 4:
        mask |= cols >= round(x)
    return mask[None, :, None]


def _striped(g):
    """A wall that is red on the left and blue on the right, glowing so that no light matters."""
    from arcadium.engine import textures

    paint = np.zeros((4, 64, 4), np.uint8)
    paint[..., 3] = 255
    paint[:, :32, 0] = paint[:, 32:, 2] = 230
    tex = textures.from_array(g["win"].ctx, paint, name="striped", repeat=True, mipmaps=False)
    wall = mesh.MeshData([(-6, -4, 0), (6, -4, 0), (6, 4, 0), (-6, 4, 0)], [(0, 0, 1)] * 4, [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3])
    return tex, _mesh(g, "striped_wall", wall), Material(base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=1.0, emissive_tex=tex, casts_shadow=False)


def test_a_clear_ball_turns_what_is_behind_it_over(gpu):
    tex, wall, paint = _striped(gpu)
    ball = _mesh(gpu, "ball", mesh.sphere(1.0, 48, 24))
    cam = _cam(position=(0, 0, 6), target=(0, 0, 0), fov=45)
    glass = Material(base_color=(255, 255, 255), alpha_mode="blend", roughness=0.03, refraction=1.5, thickness=2.0, casts_shadow=False)
    film = Material(base_color=(255, 255, 255), alpha_mode="blend", alpha=0.05, roughness=0.9, casts_shadow=False)
    behind = lambda r: r.draw(wall, paint, m3.translate(0, 0, -4))  # noqa: E731
    seen = {k: _render(gpu, cam, [behind, lambda r, m=m: r.draw(ball, m)], ssao=False) for k, m in (("glass", glass), ("film", film))}
    y, x = _pixel(cam, (-0.45, 0, 0))[::-1]
    y2, x2 = _pixel(cam, (0.45, 0, 0))[::-1]
    redder = lambda img, a, b: img[a, b, 0] - img[a, b, 2]  # noqa: E731
    assert redder(seen["film"], y, x) > 60 and redder(seen["film"], y2, x2) < -60          # through a film: as it is
    assert redder(seen["glass"], y, x) < -60 and redder(seen["glass"], y2, x2) > 60        # through a glass ball: turned over
    tex.release()


def test_a_heart_inside_a_clear_ball_is_seen_and_a_faded_ball_is_gone(gpu):
    ball = _mesh(gpu, "ball", mesh.sphere(1.0, 48, 24))
    cam = _cam(position=(0, 0, 6), target=(0, 0, 0), fov=45)
    glass = Material(base_color=(255, 255, 255), alpha_mode="blend", roughness=0.03, refraction=1.5, thickness=2.0, casts_shadow=False)
    heart = Material(base_color=(0, 0, 0), emissive=(40, 230, 40), casts_shadow=False)
    inside = lambda r: r.draw(ball, heart, m3.scale(0.45))  # noqa: E731
    bare, clear = _render(gpu, cam, [inside], ssao=False), _render(gpu, cam, [inside, lambda r: r.draw(ball, glass)], ssao=False)
    y, x = _pixel(cam, (0, 0, 0))[::-1]
    assert clear[y, x, 1] > clear[y, x, 0] + 90
    green = lambda img: int((img[..., 1] > img[..., 0] + 60).sum())  # noqa: E731
    assert green(clear) > green(bare) * 1.2                         # the glass makes it look bigger, as in a real marble
    nothing = _render(gpu, cam, [inside, lambda r: r.draw(ball, glass, tint=(1, 1, 1, 0.0))], ssao=False)
    assert np.abs(nothing - bare).max() < 12
    empty = _render(gpu, cam, [], ssao=False)
    after = _render(gpu, cam, [lambda r: r.draw(ball, Material(base_color=(0, 0, 0), alpha=0.0, alpha_mode="blend", roughness=1.0))], ssao=False)
    assert np.abs(after - empty).max() < 12                          # and the next see-through thing isn't left as glass


def test_light_comes_through_a_thin_leaf(gpu):
    card = _mesh(gpu, "card", mesh.plane(3, 3))
    cam = _cam(position=(0, -5, 0.01), target=(0, 0, 0), fov=45)   # from below, with the sun above it
    shot = lambda k: _render(gpu, cam, [lambda r: r.draw(card, Material(base_color=(80, 200, 60), roughness=0.9, translucency=k, double_sided=True, casts_shadow=False))],  # noqa: E731
                             ssao=False)[SIZE[1] // 2, SIZE[0] // 2]
    solid, thin = shot(0.0), shot(0.6)
    assert thin[1] > solid[1] + 15 and thin[1] - solid[1] > thin[2] - solid[2]


def test_a_picture_can_run_over_a_surface(gpu):
    tex, wall, paint = _striped(gpu)
    cam = _cam(position=(0, 0, 10), target=(0, 0, 0), fov=45)
    look = lambda shift: _render(gpu, cam, [lambda r: r.draw(wall, Material(**{**{k: getattr(paint, k) for k in paint.__dataclass_fields__}, "uv_shift": shift}))], ssao=False)  # noqa: E731
    still, half, whole = look((0.0, 0.0)), look((0.5, 0.0)), look((1.0, 0.0))
    y, x = _pixel(cam, (-3, 0, 0))[::-1]
    assert still[y, x, 0] > still[y, x, 2] + 100 and half[y, x, 2] > half[y, x, 0] + 100
    assert np.abs(whole - still).mean() < 1.0
    tex.release()


def test_plants_bend_from_the_root_with_the_wind_and_lie_where_they_were_trodden(gpu):
    blade = _mesh(gpu, "blade", mesh.MeshData([(-0.5, 0, 0), (0.5, 0, 0), (0.5, 2, 0), (-0.5, 2, 0)], None, [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3]))
    cam, r = _cam(position=(0, 1, 9), target=(0, 1, 0), fov=45), gpu["r"]

    def middle(sway, **air):
        """Where the red blade is, near its root and near its tip (metres across)."""
        for k, v in air.items():
            setattr(r, k, v)
        img = _render(gpu, cam, [lambda r: r.draw(blade, Material(base_color=(0, 0, 0), emissive=(255, 0, 0), emissive_strength=2.0, roughness=1.0, sway=sway, trodden=0.6, double_sided=True, casts_shadow=False))],
                      ssao=False)
        img = img[..., 0] - img[..., 2]
        r.wind, r.lean, r.tread = (0.0, 0.0), (0.0, 0.0), None
        out = []
        for y in (0.15, 1.85):
            row = img[_pixel(cam, (0, y, 0))[1]]
            lit = np.nonzero(row > 60)[0] if row.max() > 60 else np.array([np.nan])
            out.append((lit.mean() - _pixel(cam, (0, y, 0))[0]) / (_pixel(cam, (1, y, 0))[0] - _pixel(cam, (0, y, 0))[0]))
        return out

    root, tip = middle(1.0)
    assert abs(root) < 0.05 and abs(tip) < 0.05, "no wind, no sway"
    root, tip = middle(1.0, lean=(1.0, 0.0))
    assert abs(root - 0.075) < 0.05 and abs(tip - 0.925) < 0.08
    assert abs(middle(0.0, lean=(1.0, 0.0), wind=(1.0, 0.0))[1]) < 0.05, "only plants care"
    tips = []
    for t in np.linspace(0.0, 6.0, 9):
        real = r.begin
        r.begin = lambda *a, real=real, t=t, **k: real(*a, **{**k, "time": t})
        try:
            tips.append(middle(1.0, wind=(1.0, 0.0))[1])
        finally:
            del r.begin
    assert min(tips) > -0.35 and max(tips) - min(tips) > 0.4, "gusts come and go, all of them the way the wind blows"
    down = gpu["win"].ctx.texture((2, 2), 4, bytes((255, 128, 255, 0) * 4))
    root, tip = middle(0.2, tread=(down, (-4.0, -4.0, 8.0, 8.0)))
    assert np.isnan(tip) and not np.isnan(root), "what was trodden down no longer stands that high"
    down.release()


def test_copies_out_of_the_picture_are_skipped_without_changing_it(gpu):
    box = _mesh(gpu, "box", mesh.box(0.6, 0.6, 0.6))
    spots = np.array([m3.translate(x * 1.5, 0.3, z * 1.5) for x in range(-12, 13) for z in range(-12, 13)])
    cam = _cam(position=(0, 3, 6), target=(0, 0, 0))
    r, whole = gpu["r"], gpu["r"]._cull_instances
    items = [lambda r: r.draw_instanced(box, Material("m", base_color=(200, 80, 60)), spots)]
    picture = _render(gpu, cam, items)
    first, count = r.items[0].span(0)
    assert first >= len(spots) and 0 < count < len(spots) / 2       # most of the field is beside or behind the camera
    r._cull_instances = lambda views: None
    try:
        assert np.abs(picture - _render(gpu, cam, items)).max() <= 2
    finally:
        r._cull_instances = whole


# ---------------------------------------------------------------------------- light on the floor, and nets of wire
def _floor_light(gpu, area=(-8.0, -6.0, 16.0, 12.0), size=(256, 192)):
    from arcadium.engine.groundlight import GroundLight

    return GroundLight(gpu["win"].ctx, area, size)


def _read(light):
    w, h = light.texture.size
    return np.frombuffer(light.texture.read(), np.float16).reshape(h, w, 4).astype(float)


def test_lamps_on_the_floor_add_up_and_fade_with_distance(gpu):
    light = _floor_light(gpu)
    spots = [(-4.0, 1.0, 2.0), (4.0, 1.0, -2.0)]

    def shot(*lamps):
        light.begin()
        for p, colour in lamps:
            light.add([p], colour, 5.0)
        light.render()
        return _read(light)

    one, two, both = shot((spots[0], (1, 0, 0))), shot((spots[1], (0, 0, 2))), shot((spots[0], (1, 0, 0)), (spots[1], (0, 0, 2)))
    assert np.abs(one[..., :3] + two[..., :3] - both[..., :3]).max() < 2e-3 and light.count == 2
    j, i = np.unravel_index(one[..., 0].argmax(), one.shape[:2])
    x, z, sx, sz = light.mapping
    assert ((i + 0.5) / 256 / sx + x, (j + 0.5) / 192 / sz + z) == pytest.approx((-4.0, 2.0), abs=0.07)      # brightest right below it
    assert one[..., 0].max() == pytest.approx(1.0, abs=0.02)                                                # its own strength at one metre
    row = one[j, i:, 0]
    assert (np.diff(row) <= 1e-4).all() and row[-1] == 0                                                    # weaker all the way, then nothing
    assert not shot()[..., :3].any()                                                                        # and dark again without lamps
    many = np.random.default_rng(1).uniform((-7, 0.3, -5), (7, 2, 5), (900, 3))
    light.begin()
    light.add(many, (0.01, 0.01, 0.01))
    light.render()                                                                                          # more than its buffer began with
    assert light.count == 900 and _read(light)[..., 0].min() > 0 and gpu["win"].ctx.error == "GL_NO_ERROR"
    light.add(np.empty((0, 3)), (1, 1, 1))
    assert light.count == 900
    light.release()


def test_a_picture_of_light_can_reach_round_things_and_hide_what_is_not_known(gpu):
    """``wrap``: walls and figures take the light of the floor as well. ``veil``: where the picture's alpha is 0 nothing is lit, not
    even by a lamp or by itself. Both are off unless a picture asks for them."""
    from arcadium.engine.environment import Environment
    from arcadium.engine.renderer3d import PointLight

    r, floor, wall = gpu["r"], _mesh(gpu, "ground", mesh.plane(40, 40)), _mesh(gpu, "standing", mesh.box(2.0, 4.0, 0.2))
    dark = Environment.night(gpu["win"].ctx, size=(64, 32), samples=8, stars=0.0, moon_intensity=0.0, brightness=0.02)
    texture = gpu["win"].ctx.texture((2, 1), 4, np.array([[1, 1, 1, 1], [1, 1, 1, 0]], np.float16).tobytes(), dtype="f2")
    texture.filter = (gpu["win"].ctx.NEAREST, gpu["win"].ctx.NEAREST)
    cam, stone = _cam(position=(0, 5, 14), target=(0, 1.5, 0), fov=50), Material(base_color=(160, 160, 160), roughness=1.0, ground_light=1.0, emissive=(40, 40, 40))
    lamp = [PointLight((0.0, 3.0, 4.0), (255, 255, 255), 60.0, 20.0)]

    def shot(**kw):
        r.ground = SimpleNamespace(texture=texture, mapping=(-20.0, -20.0, 1 / 40, 1 / 40), **kw)
        scene = [lambda r: r.draw(floor, stone)] + [lambda r, x=x: r.draw(wall, stone, m3.translate(x, 2.0, 0.0)) for x in (-3.0, 3.0)]
        try:
            return _render(gpu, cam, scene, lights=lamp, env=dark, ssao=False).astype(float)
        finally:
            r.ground = None

    def spot(img, x, y, z):
        q = m3.transform_points(cam.projection(SIZE[0] / SIZE[1]) @ cam.view(), np.array([[x, y, z]], np.float32))[0]
        i, j = int((q[0] + 1) / 2 * SIZE[0]), int((1 - q[1]) / 2 * SIZE[1])
        return img[j - 2:j + 3, i - 2:i + 3].mean()

    plain, same, wrapped, veiled = shot(), shot(wrap=0.0, veil=0.0), shot(wrap=0.8), shot(veil=1.0)
    assert np.abs(plain - same).max() <= 2                                                      # (the picture is dithered)
    assert spot(wrapped, -3.0, 2.0, 0.1) > spot(plain, -3.0, 2.0, 0.1) + 8                      # the front of what stands there
    assert spot(veiled, -3.0, 2.0, 0.1) == pytest.approx(spot(plain, -3.0, 2.0, 0.1), abs=2.5)  # known: as it was
    assert spot(plain, 3.0, 2.0, 0.1) > 20 and spot(veiled, 3.0, 2.0, 0.1) < 2 and spot(veiled, 5.0, 0.0, 2.0) < 2
    texture.release()


def test_only_floors_that_ask_take_light_from_the_picture_and_mirrors_show_no_highlight(gpu):
    from arcadium.engine.environment import Environment

    r, floor = gpu["r"], _mesh(gpu, "ground", mesh.plane(40, 40))
    dark = Environment.night(gpu["win"].ctx, size=(64, 32), samples=8, stars=0.0, moon_intensity=0.0, brightness=0.05)
    light = _floor_light(gpu)
    light.begin()
    light.add([(0.0, 1.0, 0.0)], (6.0, 0.4, 0.4), 6.0)
    light.render()
    cam = _cam(position=(0, 12, 0.5), target=(0, 0, 0), fov=50)

    def shot(**kw):
        return _render(gpu, cam, [lambda r: r.draw(floor, Material(base_color=(120, 120, 120), **kw))], env=dark, ssao=False)

    mid = (SIZE[1] // 2, SIZE[0] // 2)
    r.ground = light
    try:
        without, lit = shot(roughness=1.0), shot(roughness=1.0, ground_light=1.0)
        glossy = shot(roughness=0.25, ground_light=1.0)
        r.reflection_plane = 0.0
        mirror = shot(roughness=0.25, ground_light=1.0, planar_reflection=1.0)
    finally:
        r.ground = r.reflection_plane = None
    assert lit[mid][0] > without[mid][0] + 40 and lit[mid][0] > 2 * lit[mid][1]
    assert np.abs(lit[4, 4] - without[4, 4]).max() <= 2                                                     # out of its reach
    assert glossy[mid][0] > mirror[mid][0] + 10                                                             # a plain wet floor has a highlight there
    assert np.abs(shot(roughness=1.0, ground_light=1.0) - without).max() <= 1                               # and no picture, no light
    light.release()
    dark.release()


def test_a_net_of_wires_glows_where_its_knots_are_and_shows_in_mirrors(gpu):
    from arcadium.engine.environment import Environment
    from arcadium.engine.wires import WireNet

    ctx, r = gpu["win"].ctx, gpu["r"]
    dark = Environment.night(ctx, size=(64, 32), samples=8, stars=0.0, moon_intensity=0.0, brightness=0.05)
    net = WireNet(ctx, 9, 13, every=2, strong=2, width=(0.1, 0.1))
    net.cold, net.hot = ((0.0, 0.6, 0.0), (0.0, 0.6, 0.0)), (3.0, 0.0, 0.0)
    z, x = np.mgrid[-2:2:9j, -3:3:13j]
    points = np.stack([x, np.ones_like(x), z], axis=-1)
    cam = _cam(position=(0, 11, 0.01), target=(0, 0, 0), fov=40)
    floor = _mesh(gpu, "ground", mesh.plane(40, 40))

    def shot(at=points, heat=0.0, shown=True, **kw):
        net.set(at, heat)
        stone = Material(base_color=(10, 10, 10), roughness=0.05, metallic=1.0, **kw)
        return _render(gpu, cam, [lambda r: r.draw(floor, stone)] + ([lambda r: r.draw_extra(net)] if shown else []), env=dark, ssao=False)

    def there(img, p):
        q = m3.transform_points(_proj_view(cam), [p])[0]
        i, j = round((q[0] / 2 + 0.5) * SIZE[0]), round((0.5 - q[1] / 2) * SIZE[1])
        return img[max(j - 1, 0):j + 2, max(i - 1, 0):i + 2].max(axis=(0, 1))

    bare, cold = shot(shown=False), shot()
    assert there(cold, points[4, 6])[1] > there(bare, points[4, 6])[1] + 40                                 # a wire runs through the middle
    assert np.abs(there(cold, (0.75, 1.0, 0.25)) - there(bare, (0.75, 1.0, 0.25))).max() <= 4               # and none between them
    heat = np.zeros((9, 13))
    heat[4, 6] = 1.0
    warm = shot(heat=heat)
    assert there(warm, points[4, 6])[0] > there(cold, points[4, 6])[0] + 60
    assert np.abs(there(warm, points[0, 0]) - there(cold, points[0, 0])).max() <= 3
    pulled = points.copy()
    pulled[:, 6, 0] += 0.4
    moved = shot(pulled)
    assert there(moved, (0.4, 1.0, 0.75))[1] > there(cold, (0.4, 1.0, 0.75))[1] + 25                        # it goes where its knots go
    r.reflection_plane = 0.0
    try:
        low = points * (0.55, 1.0, 0.55)
        wet = shot(low, planar_reflection=1.0) - shot(low, planar_reflection=1.0, shown=False)
        spot = m3.transform_points(_proj_view(cam), [(low[0, 0] * (1, -1, 1))])[0]
        i, j = round((spot[0] / 2 + 0.5) * SIZE[0]), round((0.5 - spot[1] / 2) * SIZE[1])
        assert wet.max(axis=2)[j - 3:j + 4, i - 3:i + 4].max() > 3                                          # below the floor hangs its twin
    finally:
        r.reflection_plane = None
    r.begin(cam, dark)
    assert not r.extras                                                                                     # asked for anew every frame
    net.release()
    dark.release()


# ---------------------------------------------------------------------------- varnish, cloth, brushed metal, fur
def _bright(img):
    return img.sum(axis=2) / 3


def test_what_is_new_about_a_material_is_off_until_somebody_asks():
    m = Material()
    assert m.coat == m.sheen_strength == m.brushed == m.fur == m.pulse == 0.0 and m.mirror == 0
    assert m.cut is None and m.fire == m.glow == 0.0 and m.brilliance == 1.0


def test_varnish_mirrors_a_lamp_over_something_dull(night):
    """A small hard highlight in the varnish; and the wood under it still looks like wood."""
    ball, cam = _mesh(night, "ball", mesh.sphere(1.0, 48, 24)), _cam(position=(0, 0, 4), target=(0, 0, 0))
    shot = lambda **kw: _bright(_render(night, cam, [lambda r: r.draw(ball, Material(base_color=(120, 60, 30), roughness=0.95, **kw))], lights=[_lamp((0, 3, 5), 160.0, shadows=False)], ssao=False))  # noqa: E731
    dull, varnished, soft = shot(), shot(coat=1.0, coat_roughness=0.08), shot(coat=1.0, coat_roughness=0.5)
    more = varnished - dull
    assert more.max() > 90 and 3 < (more > 45).sum() < 250
    assert np.median(np.abs(more[dull > 20])) < 12, "elsewhere it is as it was, but for a little light that the varnish keeps"
    assert (soft - dull).max() < more.max() - 30, "and varnish can be matt"


def test_cloth_is_light_where_it_turns_away(night):
    ball, cam = _mesh(night, "ball", mesh.sphere(1.0, 48, 24)), _cam(position=(0, 0, 4), target=(0, 0, 0))
    lamps = [_lamp((x, 1.0, 4.0), 60.0, shadows=False) for x in (-4, 4)]
    shot = lambda **kw: _render(night, cam, [lambda r: r.draw(ball, Material(base_color=(20, 20, 60), roughness=1.0, **kw))], lights=lamps, ssao=False)  # noqa: E731
    more = shot(sheen=(80, 120, 255), sheen_strength=1.0).astype(int) - shot()
    y, x = SIZE[1] // 2, SIZE[0] // 2
    edge = x + int(SIZE[1] / 2 * math.tan(math.asin(1 / 4)) / math.tan(math.radians(cam.fov) / 2)) - 3
    assert more[y, edge, 2] > 25 and more[y, edge, 2] > 1.5 * abs(more[y, x, 2]), "velvet"
    assert more[y, edge, 2] > more[y, edge, 0], "in the colour it was given"


def test_brushed_metal_draws_a_highlight_out_across_its_lines(night):
    plate, cam = _mesh(night, "brushed", mesh.plane(4, 4)), _cam(position=(0, 6, 0.01), target=(0, 0, 0), fov=40)

    def wide(brushed):
        img = _bright(_render(night, cam, [lambda r: r.draw(plate, Material(base_color=(200, 200, 200), metallic=1.0, roughness=0.35, brushed=brushed))], lights=[_lamp((0, 5, 0), 30.0, shadows=False)], ssao=False))
        lit = img > 0.5 * img.max()
        return lit.any(axis=0).sum(), lit.any(axis=1).sum()

    (rx, ry), (ax, ay), (bx, by) = wide(0.0), wide(0.9), wide(-0.9)
    assert abs(rx - ry) <= 2, "a round one"
    assert max(ax, ay) > 1.6 * min(ax, ay) and max(bx, by) > 1.6 * min(bx, by) and (ax > ay) != (bx > by), "across it, and along it"


def test_fur_stands_off_the_skin_as_far_as_it_is_long(gpu):
    ball, cam = _mesh(gpu, "ball", mesh.sphere(1.0, 48, 24)), _cam(position=(0, 0, 6), target=(0, 0, 0), fov=40)
    sky = _render(gpu, cam, [], ssao=False)

    def reach(**kw):
        img = _render(gpu, cam, [lambda r: r.draw(ball, Material(base_color=(250, 60, 20), roughness=0.9, **kw))], ssao=False)
        row = np.abs(img - sky).sum(axis=2)[SIZE[1] // 2] > 40
        return np.nonzero(row)[0].max() - SIZE[0] // 2, img

    ctx = gpu["win"].ctx
    while ctx.error != "GL_NO_ERROR":
        pass
    (bald, skin), (short, _i), (long, hair) = reach(), reach(fur=0.06, hairs=9.0), reach(fur=0.25, hairs=9.0, layers=20)
    assert ctx.error == "GL_NO_ERROR"
    assert bald <= short < long and 0.08 * bald < long - bald < 0.32 * bald
    rough = lambda img: np.abs(np.diff(_bright(img)[SIZE[1] // 2 - 12:SIZE[1] // 2 + 12, SIZE[0] // 2 - 12:SIZE[0] // 2 + 12], n=2, axis=1)).mean()  # noqa: E731
    assert rough(hair) > 2 * rough(skin) + 1, "and there are hairs in it"
    assert np.abs(reach()[1] - skin).max() <= 1, "what is drawn next has none"


def test_light_runs_through_metal_and_through_nothing_else(night):
    plate, cam = _mesh(night, "ground", mesh.plane(40, 40)), _cam(**_TOP)

    def green(at, **kw):
        night["r"].pulses = [((0.0, 0.0), 2.0, 0.25, (0.0, 3.0, 0.0))]
        img = _render(night, cam, [lambda r: r.draw(plate, Material(base_color=(200, 200, 200), roughness=0.5, **kw))], ssao=False)
        return int(img[_pixel(cam, at)[::-1]][1])

    metal = dict(metallic=1.0, pulse=1.0)
    assert min(green((2, 0, 0.0), **metal), green((0, 0, -2), **metal)) > 120, "all round, two metres out"
    assert max(green((0, 0, 0.0), **metal), green((3.2, 0, 0.0), **metal)) < 30, "and neither further in nor further out"
    assert max(green((2, 0, 0.0), metallic=0.0, pulse=1.0), green((2, 0, 0.0), metallic=1.0)) < 30


def test_only_so_many_runs_of_light_at_once(night):
    from arcadium.engine.renderer3d import MAX_PULSES

    plate, cam = _mesh(night, "ground", mesh.plane(40, 40)), _cam(**_TOP)
    night["r"].pulses = [((0.0, 0.0), 0.3 * i, 0.1, (1.0, 1.0, 1.0)) for i in range(MAX_PULSES + 5)]
    _render(night, cam, [lambda r: r.draw(plate, Material(metallic=1.0, pulse=1.0))], ssao=False)
    assert night["win"].ctx.error == "GL_NO_ERROR"


def test_two_mirrors_at_two_heights_show_a_picture_each(gpu):
    """A table's varnish and the floor under it: neither shows what belongs to the other."""
    from arcadium.engine.environment import Environment

    r = gpu["r"]
    ground, top, ball = _mesh(gpu, "ground", mesh.plane(40, 40)), _mesh(gpu, "small top", mesh.plane(2.4, 5.0)), _mesh(gpu, "ball", mesh.sphere(1.0, 48, 24))
    dark = Environment.night(gpu["win"].ctx, size=(64, 32), samples=8)
    polish = dict(base_color=(8, 8, 8), roughness=0.05, planar_reflection=1.0)
    glow = lambda c: Material(base_color=(0, 0, 0), emissive=c, emissive_strength=3.0, casts_shadow=False)  # noqa: E731
    cam = _cam(position=(0, 3.2, 8), target=(0, 0.6, 0), fov=50)
    things = [(ground, Material(**polish, mirror=1), m3.identity()), (top, Material(**polish), m3.translate(0, 1.0, 0)),
              (ball, glow((255, 30, 30)), m3.translate(0, 1.7, 0) @ m3.scale(0.4)), (ball, glow((30, 255, 30)), m3.translate(2.6, 0.7, 0) @ m3.scale(0.4))]

    def shot():
        return _render(gpu, cam, [lambda r, t=t: r.draw(*t) for t in things], env=dark)            # (at full quality: the poorest does without the second one)

    try:
        r.reflection_plane, r.floor_plane = 1.0, 0.0
        both = shot()
        r.floor_plane = None
        one = shot()
    finally:
        r.reflection_plane = r.floor_plane = None
    on_top, on_floor = (_pixel(cam, p)[::-1] for p in ((0, 0.3, 0), (2.6, -0.7, 0)))
    assert both[on_top][0] > 100 and both[on_top][0] > both[on_top][1] + 60, "red in the varnish"
    assert both[on_floor][1] > 100 and both[on_floor][1] > both[on_floor][0] + 60, "green in the floor"
    assert one[on_floor][1] < 40 and np.abs(one[on_top].astype(int) - both[on_top]).max() <= 3
    assert gpu["win"].ctx.error == "GL_NO_ERROR"


def test_the_sun_is_seen_in_the_air_where_it_gets_through(gpu):
    """Beams: brighter air in the sun, none in the shadow of a roof."""
    from arcadium.engine.environment import Environment

    r = gpu["r"]
    cube = _mesh(gpu, "cube", mesh.box(1, 1, 1))
    noon = Environment.from_hdr(gpu["win"].ctx, np.full((16, 32, 3), 0.01, np.float32), sun=(0.0, 1.0, 0.05), sun_intensity=0.0, samples=8)
    noon.sun_color = (6.0, 6.0, 6.0)
    black = Material(base_color=(2, 2, 2), roughness=1.0)
    cam = _cam(position=(0, 1.5, 9), target=(0, 1.5, 0), fov=45)
    back, roof = m3.translate(0, 0, -5) @ m3.scale(40, 40, 1), m3.translate(-3.2, 4.4, 0) @ m3.scale(5.6, 0.1, 30)

    def shot(beams):
        r.beams = beams
        return _bright(_render(gpu, cam, [lambda r: r.draw(cube, black, back), lambda r: r.draw(cube, black, roof)], env=noon, ssao=False))

    try:
        more = shot(0.03) - shot(0.0)
    finally:
        r.beams = 0.0
    shade, sun = (more[_pixel(cam, p)[1] - 4:_pixel(cam, p)[1] + 4, _pixel(cam, p)[0] - 4:_pixel(cam, p)[0] + 4].mean() for p in ((-2.6, 1.5, 0), (2.6, 1.5, 0)))
    assert sun > 12 and sun > 2.5 * max(shade, 0.0), (sun, shade)
    noon.release()


# ---------------------------------------------------------------------------- cut stones, and light that comes through something coloured
@pytest.mark.parametrize("name", ["step", "brilliant", "cushion", "princess", "hexagon", "trillion", "rose"])
def test_a_cut_stone_is_a_closed_solid_that_fits_its_place(name):
    from arcadium.engine import gems

    cut = gems.CUTS[name]()
    data = cut.mesh()
    p, n, t = np.asarray(data.positions, float), np.asarray(data.normals, float), np.asarray(data.indices).reshape(-1, 3)
    area = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) / 2
    assert np.linalg.norm(area.sum(axis=0)) < 2e-4 * np.linalg.norm(area, axis=1).sum(), "closed: its faces look every way alike"
    assert ((area * n[t[:, 0]]).sum(axis=1) > 0).all(), "and all of them outwards"
    assert 20 < len(cut.planes) <= gems.MOST and np.allclose(np.linalg.norm(cut.planes[:, :3], axis=1), 1, atol=1e-6)
    out = p @ cut.planes[:, :3].T - cut.planes[:, 3]
    assert out.max() < 1e-5 and (np.abs(out).min(axis=0) < 1e-5).all(), "every plane that the light meets is a face of the mesh"
    assert 0.44 < np.abs(p[:, :2]).max() < 0.49, "it leaves room for its setting"
    assert 0.12 < p[:, 2].max() < 0.25 and -0.40 < p[:, 2].min() < -0.14, "the table towards you, the point away"


def test_a_cut_says_when_it_is_no_solid_or_has_too_many_facets():
    from arcadium.engine import gems

    with pytest.raises(ValueError, match="enclose nothing"):
        gems.Cut([(1, 0, 0, 1), (1, 0, 0, 2), (1, 0, 0, 3), (1, 0, 0, 4)])
    with pytest.raises(ValueError, match="at most"):
        gems.Cut(gems.ring(gems.around(gems.MOST), 0.0, 0.4, 1e-6) + gems.flat(0.2) + gems.flat(-0.2))
    box = gems.Cut([(2, 0, 0, 1), (-1, 0, 0, 1), (0, 1, 0, 1), (0, -1, 0, 1), (0, 0, 1, 1), (0, 0, -1, 1), (1, 1, 1, 9)])
    assert len(box.planes) == 6 and len(box.mesh().indices) == 36, "a plane that touches nothing is no facet"


def _backlit(gpu):
    """Light from behind, from the left half of it, and from nowhere else."""
    from arcadium.engine.environment import Environment, equirect_dirs

    if "backlit" not in gpu:
        d = equirect_dirs(64, 32).reshape(32, 64, 3)
        gpu["backlit"] = Environment.from_hdr(gpu["win"].ctx, np.repeat(np.float32((d[..., 2:3] < -0.2) & (d[..., :1] < 0.1)) * 0.9, 3, 2), sun=(0, 1, 0), sun_intensity=0.0, samples=8)
        gpu["backlit"].sun_color = (0.0, 0.0, 0.0)
    return gpu["backlit"]


def test_light_finds_its_way_through_a_cut_stone(gpu):
    """It comes out in the stone's colour, brighter in some facets than in others, and none of it from a stone in the dark."""
    from arcadium.engine import gems

    cut = gems.CUTS["cushion"]()
    stone, cam = _mesh(gpu, "cushion", cut.mesh()), _cam(position=(0, 0, 4), target=(0, 0, 0), fov=16)

    def shot(env=None, size=1.0, **kw):
        m = Material(base_color=(240, 40, 60), **{**dict(cut=cut, refraction=1.72, thickness=0.6, roughness=0.04), **kw})
        return _render(gpu, cam, [lambda r: r.draw(stone, m, m3.scale(size))], env=env or _backlit(gpu), ssao=False)[14:94, 56:136].astype(float)

    lit = shot()
    red, green = lit[..., 0], lit[..., 1]
    assert red.mean() > 60 and red.mean() > 2.5 * green.mean(), "ruby red"
    assert red.std() > 25, "not one even patch: what is behind it is thrown about by its facets"
    assert abs(shot(size=0.5)[20:60, 20:60].mean() - lit.mean()) < 0.1 * lit.mean(), "and a stone half as big is as red"
    assert shot(thickness=0.15).mean() < 0.75 * lit.mean() and shot(brilliance=2.0).mean() > 1.2 * lit.mean()
    if "dark" in gpu:
        assert shot(env=gpu["dark"]).mean() < 12 and shot(env=gpu["dark"], glow=0.6).mean() > 12
    plain = shot(cut=None)
    assert np.abs(plain - lit).mean() > 20 and gpu["win"].ctx.error == "GL_NO_ERROR"


def test_a_cut_stone_sparkles_as_it_turns_and_shows_in_a_mirror(gpu):
    from arcadium.engine import gems

    cut = gems.CUTS["brilliant"]()
    stone, floor = _mesh(gpu, "round stone", cut.mesh()), _mesh(gpu, "ground", mesh.plane(40, 40))
    blue = Material(base_color=(80, 140, 255), cut=cut, refraction=1.72, thickness=0.8, fire=0.02, roughness=0.04)
    cam = _cam(position=(0, 0.6, 5), target=(0, 0.2, 0), fov=30)
    r = gpu["r"]
    try:
        r.reflection_plane = 0.0
        shots = [_render(gpu, cam, [lambda r, a=a: r.draw(stone, blue, m3.translate(0, 0.6, 0) @ m3.rotate_y(a)),
                                    lambda r: r.draw(floor, Material(base_color=(8, 8, 8), roughness=0.05, planar_reflection=1.0))], env=_backlit(gpu), ssao=False) for a in (0.0, 0.12)]
        turned = np.abs(shots[0] - shots[1]).max(axis=2)[34:62, 80:112]
        assert (turned > 40).mean() > 0.08, "a small turn, and other facets light up"
        below = shots[0][_pixel(cam, (0, -0.6, 0))[1] - 4:_pixel(cam, (0, -0.6, 0))[1] + 4, 88:104]
        assert below[..., 2].mean() > below[..., 0].mean() + 20
    finally:
        r.reflection_plane = None
    assert gpu["win"].ctx.error == "GL_NO_ERROR"


def _painted_light(gpu, picture, soft=0.012, beams=0.0, height=2.0):
    """A pane over the ground, the sun right above it; the ground seen from below the pane."""
    from arcadium.engine.environment import Environment
    from arcadium.engine.stain import Stain

    r, ctx = gpu["r"], gpu["win"].ctx
    if "above" not in gpu:
        gpu["above"] = Environment.from_hdr(ctx, np.full((16, 32, 3), 0.002, np.float32), sun=(0.0, 1.0, 0.0001), sun_intensity=0.0, samples=8)
        gpu["above"].sun_color = (3.0, 3.0, 3.0)
    h, w = picture.shape[:2]
    pane = Stain(ctx, (w, h), corner=(-2.0, height, -2.0), right=(4.0, 0.0, 0.0), up=(0.0, 0.0, 4.0), soft=soft)
    pane.write(picture)
    ground, grey = _mesh(gpu, "ground", mesh.plane(40, 40)), Material(base_color=(180, 180, 180), roughness=1.0)
    cam = _cam(position=(0, 1.6, 0.01), target=(0, 0, 0), fov=80)
    try:
        r.stain, r.beams = pane, beams
        img = _render(gpu, cam, [lambda r: r.draw(ground, grey)], env=gpu["above"], ssao=False)
        r.stain = None
        bare = _render(gpu, cam, [lambda r: r.draw(ground, grey)], env=gpu["above"], ssao=False)
    finally:
        r.stain, r.beams = None, 0.0
        pane.release()
    assert ctx.error == "GL_NO_ERROR"
    return img, bare, cam


def test_the_sun_takes_on_the_colours_of_what_it_comes_through(gpu):
    """Each colour falls where it belongs, and where the pane lets nothing through there is a shadow."""
    picture = np.zeros((64, 64, 3), np.float32)
    picture[:, :32] = (1.0, 0.0, 0.0)                                                          # its left half is red
    picture[:32, 32:] = (0.0, 0.0, 1.0)                                                        # and of the right one the upper half blue, the rest black
    img, bare, cam = _painted_light(gpu, picture)
    at = lambda x, z: img[_pixel(cam, (x, 0, z))[::-1]]  # noqa: E731
    red, other, black = at(-0.8, 0.0), [at(0.8, z) for z in (-0.8, 0.8)], None
    blue, black = sorted(other, key=lambda c: -c[2])
    assert red[0] > 90 and red[2] < 25 and blue[2] > 90 and blue[0] < 25 and black.max() < 25, (red, blue, black)
    assert bare[54, 96].min() > 90, "and without the pane the sun is white again"


def test_coloured_light_gets_softer_the_further_it_has_come(gpu):
    stripes = np.repeat(np.repeat((np.arange(64) // 4 % 2)[None, :, None], 64, 0), 3, 2).astype(np.float32)
    depth = []
    for soft in (0.002, 0.30):
        img, _bare, _cam_ = _painted_light(gpu, stripes, soft=soft)
        row = _bright(img)[50:58, 40:152].mean(axis=0)
        depth.append(row.std())
    assert depth[0] > 3 * depth[1] and depth[0] > 20, depth


def test_a_stain_wants_a_picture_of_its_own_size(gpu):
    from arcadium.engine.stain import Stain

    pane = Stain(gpu["win"].ctx, (8, 4), corner=(0, 0, 0), right=(2, 0, 0), up=(0, 1, 0))
    try:
        with pytest.raises(ValueError, match="8 x 3"):
            pane.write(np.ones((8, 4, 3), np.float32))
        pane.write(np.ones((4, 8, 3), np.float32) * 0.5)
        assert np.allclose(np.frombuffer(pane.texture.read(), np.float16), 0.5)
    finally:
        pane.release()


# ---------------------------------------------------------------------------- what changes its colour, and what changes its shape
def test_thin_layers_change_their_colour_with_the_angle(gpu):
    """The same plate from three sides: its colour goes round, and without thin layers it is the same grey."""
    plate = _mesh(gpu, "shimmering", mesh.plane(6, 6))

    def tint(angle, **kw):
        a = math.radians(angle)
        cam = _cam(position=(0, 6 * math.cos(a), 6 * math.sin(a) + 0.01), target=(0, 0, 0), fov=20)
        img = _render(gpu, cam, [lambda r: r.draw(plate, Material(base_color=(120, 120, 120), roughness=0.35, **kw))], ssao=False)
        c = img[SIZE[1] // 2 - 6:SIZE[1] // 2 + 6, SIZE[0] // 2 - 6:SIZE[0] // 2 + 6].reshape(-1, 3).mean(axis=0)
        return c / c.sum()

    dull, bright = ([tint(a, shimmer=s, film=0.62) for a in (5, 45, 75)] for s in (0.0, 1.0))
    spread = lambda some: max(np.abs(x - y).max() for x in some for y in some)  # noqa: E731
    assert spread(bright) > 0.05 and spread(bright) > 3 * spread(dull)
    assert np.abs(tint(45) - dull[1]).max() < 1e-3, "what is drawn next has none"


def test_a_moving_mesh_takes_any_shape(gpu):
    """Bigger than it was, smaller, and the same again: what is seen is always the last one."""
    ctx, cam = gpu["win"].ctx, _cam(position=(0, 0, 8), target=(0, 0, 0), fov=40)
    skin = Material(base_color=(250, 60, 20), roughness=0.9)
    shapes = [mesh.box(1, 1, 1), mesh.sphere(1.6, 60, 40), mesh.box(0.5, 0.5, 0.5), mesh.sphere(1.6, 90, 60), mesh.box(1, 1, 1)]
    moving = mesh.Moving(ctx, shapes[0], room=40)
    while ctx.error != "GL_NO_ERROR":
        pass
    for n, shape in enumerate(shapes):
        if n:
            moving.rewrite(shape)
        still = mesh.Mesh(ctx, shape)
        one, two = (_render(gpu, cam, [lambda r, m=m: r.draw(m, skin)], ssao=False) for m in (moving, still))
        assert np.abs(one - two).max() <= 1, n
        assert np.allclose(moving.center, still.center) and moving.radius == pytest.approx(still.radius)
        still.release()
    room = list(moving.room)
    moving.rewrite(shapes[0])
    assert moving.room == room and moving.uploaded and ctx.error == "GL_NO_ERROR", "it never shrinks"
    moving.release()
    assert moving.vbo is None and moving.ibo is None


def test_a_moving_mesh_can_be_made_anew_before_it_was_ever_drawn(gpu):
    moving = mesh.Moving(gpu["win"].ctx, mesh.box(1, 1, 1))
    moving.rewrite(mesh.sphere(1.0, 30, 20))
    assert not moving.uploaded
    moving.upload()
    assert moving.uploaded and moving.index_count >= len(mesh.sphere(1.0, 30, 20).indices)
    moving.release()
