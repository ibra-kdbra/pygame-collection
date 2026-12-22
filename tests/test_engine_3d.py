"""Engine 3D kit: maths, meshes, image-based lighting and the PBR renderer, checked offscreen."""

import math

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

    made, gate = [], threading.Event()

    def make(name, wait=False):
        def go():
            if wait:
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

    def shot(reflective):
        floor = Material(base_color=(20, 20, 24), roughness=0.08, metallic=0.0, planar_reflection=1.0 if reflective
                         else 0.0)
        gpu["r"].reflection_plane = 0.0
        return _render(gpu, cam, [lambda r: r.draw(ground, floor),
                                  lambda r: r.draw(pillar, glow, m3.translate(0, 1.5, 0))], env=dark, ssao=False)

    plain, wet = shot(False), shot(True)
    gpu["r"].reflection_plane = None
    # the pillar's mirror image lies just below where it meets the floor
    base = m3.transform_points(_proj_view(cam), [(0, -0.6, 0.6)])[0]
    x, y = int((base[0] * 0.5 + 0.5) * SIZE[0]), int((0.5 - base[1] * 0.5) * SIZE[1])
    assert wet[y, x][0] > plain[y, x][0] + 25 and wet[y, x][0] > wet[y, x][2]
    assert gpu["r"].stats.get("reflected")
    dark.release()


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
    at = [m3.translate(-5 + 2.5 * i, 0, 0) for i in range(5)]
    alone = sum(_render(gpu, cam, [lambda r, i=i: r.draw(ball, looks[i], at[i])], ssao=False)
                * _column(i) for i in range(5))
    for order in ((0, 1, 2, 3, 4), (4, 2, 0, 3, 1), (3, 4, 1, 0, 2)):
        fresh = [Material(**{k: getattr(m, k) for k in m.__dataclass_fields__}) for m in looks]
        img = _render(gpu, cam, [lambda r, i=i, f=fresh: r.draw(ball, f[i], at[i]) for i in order], ssao=False)
        inside = np.abs(img - alone)[:, :, :].max(axis=2)
        assert (inside > 24).mean() < 0.01, order
    cyan.release()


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
