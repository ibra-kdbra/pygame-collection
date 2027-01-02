"""The launcher's pictures: one scene for each game, rendered in Blender once for each of its lights.

    blender -b --factory-startup -P tools/launcher_art.py -- lantern_maze OUT 96 100 key+fill
    python tools/launcher_pack.py OUT

``key`` is the light that belongs to the game (a flame, the sun, neon), ``fill`` everything else; ``96`` is the samples and
``100`` the size in percent of 2560x1440. Everything in the scenes is made here, from nothing;
The shapes of Flutter, Gem Cascade, Four Up and Serpent come from the games themselves: run ``python tools/flutter_shapes.py OUT`` first,
``tools/gem_cascade_shapes.py``, ``tools/four_up_shapes.py`` or ``tools/serpent_shapes.py``. Instead of ``blender -b --factory-startup -P`` the
package ``bpy`` does as well, with plain ``python``.
"""

import math
import random
import sys

import bpy  # noqa: I001 (before the others: as a package only it knows where they are)
import bmesh
import numpy as np
from mathutils import Matrix, Vector

which, out, samples, pct, light = sys.argv[sys.argv.index('--') + 1:]
random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
cy = sc.cycles
cy.samples = int(samples)
cy.use_denoising = True
cy.max_bounces = 14
cy.transmission_bounces = 12
cy.caustics_refractive = False
p = bpy.context.preferences.addons['cycles'].preferences
for t in ('OPTIX', 'CUDA'):
    try:
        p.compute_device_type = t
        p.get_devices()
        if any(d.type == t for d in p.devices):
            for d in p.devices:
                d.use = d.type == t
            cy.device = 'GPU'
            break
    except Exception as e:
        print(e)
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = (2560, 1440, int(pct))
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium High Contrast'
w = bpy.data.worlds.new('w')
sc.world = w
w.use_nodes = True


def world(c, s):
    b = w.node_tree.nodes['Background']
    b.inputs[0].default_value = (*c, 1)
    b.inputs[1].default_value = s


def mat(name, color=(0.8, 0.8, 0.8), rough=0.4, metal=0, trans=0, ior=1.45, emit=None, power=0, coat=0, bump=None, vary=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes['Principled BSDF']
    for k, v in {'Base Color': (*color, 1), 'Roughness': rough, 'Metallic': metal, 'Transmission Weight': trans, 'IOR': ior, 'Coat Weight': coat}.items():
        b.inputs[k].default_value = v
    if emit:
        b.inputs['Emission Color'].default_value = (*emit, 1)
        b.inputs['Emission Strength'].default_value = power
    if bump or vary:
        co = nt.nodes.new('ShaderNodeTexCoord')

        def noise(scale, detail=8):
            n = nt.nodes.new('ShaderNodeTexNoise')
            n.inputs['Scale'].default_value = scale
            n.inputs['Detail'].default_value = detail
            nt.links.new(co.outputs['Object'], n.inputs['Vector'])
            return n
        if bump:
            n = noise(bump[0])
            u = nt.nodes.new('ShaderNodeBump')
            u.inputs['Strength'].default_value = bump[1]
            u.inputs['Distance'].default_value = bump[2]
            nt.links.new(n.outputs[0], u.inputs['Height'])
            nt.links.new(u.outputs[0], b.inputs['Normal'])
        if vary:
            n = noise(vary[0])
            r = nt.nodes.new('ShaderNodeValToRGB')
            r.color_ramp.elements[0].position = 0.35
            r.color_ramp.elements[1].position = 0.68
            r.color_ramp.elements[0].color = (*vary[1], 1)
            r.color_ramp.elements[1].color = (*vary[2], 1)
            nt.links.new(n.outputs[0], r.inputs[0])
            nt.links.new(r.outputs[0], b.inputs['Base Color'])
    return m


def add(me, name, m, loc=(0, 0, 0), rot=(0, 0, 0), smooth=False):
    o = bpy.data.objects.new(name, me)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    me.materials.append(m)
    if smooth:
        for f in me.polygons:
            f.use_smooth = True
    return o


def lathe(name, prof, m, n=160, loc=(0, 0, 0)):
    v = [(r * math.cos(i * math.tau / n), r * math.sin(i * math.tau / n), z) for r, z in prof for i in range(n)]
    f = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(len(prof) - 1) for i in range(n)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    o = add(me, name, m, loc, smooth=True)
    return o


def bevel(o, wd, seg=3):
    b = o.modifiers.new('b', 'BEVEL')
    b.width = wd
    b.segments = seg
    b.limit_method = 'ANGLE'
    return o


def box(size, m, loc, rot=(0, 0, 0), bev=0.02):
    x, y, z = [s / 2 for s in size]
    me = bpy.data.meshes.new('box')
    me.from_pydata([(a * x, b * y, c * z) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)], [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    return bevel(add(me, 'box', m, loc, rot), bev)


def tube(pts, r, m, closed=False):
    c = bpy.data.curves.new('t', 'CURVE')
    c.dimensions = '3D'
    c.bevel_depth = r
    c.bevel_resolution = 6
    s = c.splines.new('NURBS')
    s.points.add(len(pts) - 1)
    for q, a in zip(s.points, pts, strict=False):
        q.co = (*a, 1)
    s.use_cyclic_u = closed
    s.use_endpoint_u = not closed
    s.order_u = 3
    s.resolution_u = 12
    o = bpy.data.objects.new('t', c)
    sc.collection.objects.link(o)
    c.materials.append(m)
    return o


def area(loc, to, size, color, power, sy=None):
    light = bpy.data.lights.new('a', 'AREA')
    light.energy = power
    light.color = color
    light.size = size
    if sy:
        light.shape = 'RECTANGLE'
        light.size_y = sy
    o = bpy.data.objects.new('a', light)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return o


def point(loc, color, power, r=0.1):
    light = bpy.data.lights.new('p', 'POINT')
    light.energy = power
    light.color = color
    light.shadow_soft_size = r
    o = bpy.data.objects.new('p', light)
    sc.collection.objects.link(o)
    o.location = loc
    return o


def own(o):
    """This lamp is part of the game's own light."""
    o['own'] = True
    return o


def camera(loc, to, lens, focus=None, f=2.8, shift=(0, 0)):
    c = bpy.data.cameras.new('c')
    o = bpy.data.objects.new('c', c)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    c.lens = lens
    c.shift_x, c.shift_y = shift
    sc.camera = o
    if focus:
        c.dof.use_dof = True
        c.dof.focus_distance = (Vector(focus) - Vector(loc)).length
        c.dof.aperture_fstop = f


def shell(name, secs, m, ex):
    """A shell through (y, half width, bottom, top) sections, each a rounded box."""
    n = 72
    vv = []
    for y, hw, lo, hi in secs:
        for i in range(n):
            a = i * math.tau / n
            c, s = math.cos(a), math.sin(a)
            vv.append((hw * math.copysign(abs(c) ** (2 / ex), c), y, (lo + hi) / 2 + (hi - lo) / 2 * math.copysign(abs(s) ** (2 / ex), s)))
    ff = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(len(secs) - 1) for i in range(n)]
    ff += [tuple(range(n)), tuple(range((len(secs) - 1) * n, len(secs) * n))]
    me = bpy.data.meshes.new(name)
    me.from_pydata(vv, [], ff)
    o = bevel(add(me, name, m, smooth=True), 0.02, 4)
    return o


def dusk(low, high, s, up=0.42):
    """A sky that is ``low`` at the horizon and ``high`` above."""
    world((1, 1, 1), s)
    nt = w.node_tree
    co, sep, rp = (nt.nodes.new(n) for n in ('ShaderNodeTexCoord', 'ShaderNodeSeparateXYZ', 'ShaderNodeValToRGB'))
    rp.color_ramp.elements[0].color = (*low, 1)
    rp.color_ramp.elements[1].position = up
    rp.color_ramp.elements[1].color = (*high, 1)
    nt.links.new(co.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs['Z'], rp.inputs[0])
    nt.links.new(rp.outputs[0], nt.nodes['Background'].inputs[0])


def patchy(m, scale, smooth, rough):
    """Puddles: the roughness of ``m`` goes from ``smooth`` to ``rough`` in patches."""
    nt = m.node_tree
    co, n, r = (nt.nodes.new(k) for k in ('ShaderNodeTexCoord', 'ShaderNodeTexNoise', 'ShaderNodeMapRange'))
    n.inputs['Scale'].default_value = scale
    n.inputs['Detail'].default_value = 6
    for k, v in (('From Min', 0.42), ('From Max', 0.6), ('To Min', smooth), ('To Max', rough)):
        r.inputs[k].default_value = v
    nt.links.new(co.outputs['Object'], n.inputs['Vector'])
    nt.links.new(n.outputs[0], r.inputs[0])
    nt.links.new(r.outputs[0], nt.nodes['Principled BSDF'].inputs['Roughness'])


def city(spots, low, haze, lit, share=0.34, size=0.2):
    """Far towers ``(x, y, half width, bottom, top)`` with small windows, paler the farther they are."""
    walls = [mat(f'always haze{i}', (0.01, 0.012, 0.02), 0.6, emit=haze, power=0.02 + 0.1 * i / 5) for i in range(6)]
    for x, y, s, lo, hi in spots:
        box((s * 2, s * 2, hi - lo), walls[min(5, int((y - low) / 28))], (x, y, (lo + hi) / 2), bev=0.05)
        if random.random() < 0.4:
            box((0.12, 0.12, s * 1.6), walls[2], (x + random.uniform(-s, s) * 0.5, y, hi + s * 0.8), bev=0.01)
        faces = {}
        for b in range(int((hi - lo) / 0.62)):
            row = random.random() < 0.1
            for a in range(int(s * 2 / 0.42)):
                if row or random.random() < share * (0.35 + 0.65 * (math.sin(b * 0.7 + x) > -0.2)):
                    for side in (0, 1):
                        if side and random.random() < 0.5:
                            continue
                        u = -s + 0.2 + a * 0.42
                        z = hi - 0.7 - b * 0.62
                        vv, ff = faces.setdefault(lit[0] if random.random() < 0.8 else random.choice(lit), ([], []))
                        n = len(vv)
                        for d, e in ((0, 0), (size, 0), (size, size * 1.35), (0, size * 1.35)):
                            vv.append((x + u + d, y - s - 0.04, z + e) if not side else (x - math.copysign(s + 0.04, x), y + u + d, z + e))
                        ff.append((n, n + 1, n + 2, n + 3))
        for m, (vv, ff) in faces.items():
            me = bpy.data.meshes.new('windows')
            me.from_pydata(vv, [], ff)
            add(me, 'windows', m)

# ---------------------------------------------------------------------------- the scenes
if which == 'lantern_maze':
    world((0.05, 0.09, 0.16), 0.1)
    brass = mat('brass', (0.62, 0.36, 0.13), 0.28, 1, bump=(38, 0.12, 0.01), vary=(5, (0.3, 0.15, 0.05), (0.78, 0.48, 0.19)))
    dark = mat('iron', (0.045, 0.04, 0.038), 0.42, 1, bump=(60, 0.2, 0.01))
    glass = mat('glass', (1, 0.97, 0.92), 0.015, 0, 1, 1.46)
    stone = mat('stone', (0.2, 0.2, 0.2), 0.82, bump=(7, 0.75, 0.05), vary=(2.6, (0.055, 0.06, 0.068), (0.19, 0.19, 0.18)))
    lathe('base', [(0, 0), (0.62, 0), (0.66, 0.03), (0.66, 0.1), (0.6, 0.15), (0.56, 0.17), (0.56, 0.4), (0.52, 0.46), (0.36, 0.5), (0.34, 0.56), (0.4, 0.6), (0.4, 0.64), (0.28, 0.66), (0, 0.66)], brass)
    lathe('globe', [(0.33, 0.62), (0.4, 0.7), (0.5, 0.86), (0.54, 1.05), (0.52, 1.24), (0.43, 1.43), (0.33, 1.56), (0.31, 1.56), (0.41, 1.42), (0.5, 1.235), (0.52, 1.05), (0.48, 0.87), (0.385, 0.72), (0.315, 0.63)], glass).visible_shadow = False
    lathe('cap', [(0.36, 1.54), (0.4, 1.56), (0.4, 1.62), (0.34, 1.66), (0.3, 1.74), (0.44, 1.8), (0.45, 1.84), (0.3, 1.94), (0.16, 2.02), (0.14, 2.1), (0.06, 2.14), (0, 2.14)], brass)
    lathe('burner', [(0.12, 0.64), (0.13, 0.74), (0.09, 0.78), (0, 0.78)], dark)
    for i in range(4):
        a = i * math.tau / 4 + 0.5
        c, s = (math.cos(a), math.sin(a))
        tube([(r * c, r * s, z) for r, z in ((0.4, 0.6), (0.56, 0.72), (0.63, 1.05), (0.56, 1.42), (0.4, 1.6))], 0.017, dark)
    tube([(0.63 * math.cos(i * math.tau / 64), 0.63 * math.sin(i * math.tau / 64), 1.05) for i in range(64)], 0.014, dark, True)
    tube([(0.42 * math.cos(a), 0, 1.82 + 0.72 * math.sin(a)) for a in [math.pi * i / 14 for i in range(15)]], 0.022, dark)
    fl = lathe('flame', [(0.074 * math.sin(math.pi * t ** 0.62) ** 1.15, 0.77 + 0.4 * t) for t in [i / 30 for i in range(31)]], mat('flame', (1, 0.5, 0.1), 0.5, emit=(1, 0.36, 0.06), power=26), 48).visible_shadow = False
    point((0, 0, 1.0), (1, 0.47, 0.15), 330, 0.06)
    for ix in range(-7, 8):
        for iy in range(-3, 8):
            box((0.96, 0.96, 0.3), stone, (ix + 0.5 * (iy % 2) + random.uniform(-0.015, 0.015), iy, -0.15 + random.uniform(-0.035, 0.0)), (random.uniform(-0.012, 0.012), random.uniform(-0.012, 0.012), 0), 0.045)
    for side in (-1, 1):
        for z in range(6):
            for iy in range(9):
                box((0.7, 1.16, 0.56), stone, (side * 2.5 + random.uniform(-0.04, 0.04), iy * 1.2 - 1.4 + 0.6 * (z % 2), 0.3 + z * 0.6), (0, 0, random.uniform(-0.015, 0.015)), 0.05)
    for i in range(9):
        a = math.pi * (i + 0.5) / 9
        box((0.6, 0.6, 0.8), stone, (2.1 * math.cos(a), 6.2, 2.1 + 2.1 * math.sin(a)), (0, -a + math.pi / 2 + math.pi / 2, 0), 0.05)
    k = area((0, 11, 3.4), (0, 0, 0.6), 2.4, (0.3, 0.55, 1), 900)
    k.visible_camera = k.visible_transmission = k.visible_glossy = False
    area((-1.5, -3.5, 4.5), (0, 0, 1), 2.5, (0.45, 0.62, 1), 45)
    camera((-0.5, -7.4, 1.25), (-0.0, 0, 1.28), 56, (0, -0.4, 1.05), 1.1, (-0.16, 0.02))
elif which == 'marble_tilt':
    world((1, 1, 1), 1)
    nt = w.node_tree
    g = nt.nodes.new('ShaderNodeTexGradient')
    co = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Rotation'].default_value = (0, math.pi / 2, 0)
    rp = nt.nodes.new('ShaderNodeValToRGB')
    e = rp.color_ramp.elements
    e[0].position = 0
    e[0].color = (1.0, 0.5, 0.2, 1)
    e[1].position = 0.55
    e[1].color = (0.1, 0.22, 0.5, 1)
    x = e.new(0.12)
    x.color = (0.95, 0.58, 0.34, 1)
    nt.links.new(co.outputs['Generated'], mp.inputs[0])
    nt.links.new(mp.outputs[0], g.inputs[0])
    nt.links.new(g.outputs[0], rp.inputs[0])
    nt.links.new(rp.outputs[0], nt.nodes['Background'].inputs[0])
    nt.nodes['Background'].inputs[1].default_value = 0.75
    soil = mat('soil', (0.05, 0.09, 0.02), 0.9)
    lathe('ground', [(0, 0), (9, 0)], soil, 64)
    bl = bpy.data.meshes.new('blade')
    vs = []
    fs = []
    for k in range(5):
        t = k / 4
        b = 0.16 * t * t
        hw = 0.0085 * (1 - t ** 1.8) + 0.0004
        vs += [(-hw, b, t * 0.2), (hw, b, t * 0.2)]
    fs = [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(4)]
    bl.from_pydata(vs, [], fs)
    greens = [mat(f'g{i}', c, 0.42, trans=0, coat=0.15) for i, c in enumerate([(0.07, 0.23, 0.02), (0.11, 0.32, 0.03), (0.17, 0.38, 0.05)])]
    protos = []
    for g in greens:
        vv = []
        ff = []
        for _q in range(420):
            a = random.uniform(0, math.tau)
            x, y = (random.uniform(-0.25, 0.25), random.uniform(-0.25, 0.25))
            s = random.uniform(0.55, 1.15)
            n = len(vv)
            vv += [(x + (px * math.cos(a) - py * math.sin(a)) * s, y + (px * math.sin(a) + py * math.cos(a)) * s, pz * s) for px, py, pz in vs]
            ff += [tuple(n + i for i in f) for f in fs]
        me = bpy.data.meshes.new('tuft')
        me.from_pydata(vv, [], ff)
        me.materials.append(g)
        protos.append(me)
    cup = Vector((1.35, 1.5, 0))
    for i in range(-17, 18):
        for j in range(-7, 30):
            x, y = (i * 0.21 + random.uniform(-0.05, 0.05), j * 0.21 + random.uniform(-0.05, 0.05))
            if (Vector((x, y, 0)) - cup).length < 0.52:
                continue
            o = bpy.data.objects.new('tuft', random.choice(protos))
            sc.collection.objects.link(o)
            o.location = (x, y, 0)
            o.rotation_euler = (random.uniform(-0.1, 0.1), random.uniform(-0.1, 0.1), random.uniform(0, 6.28))
            d = math.hypot(x, y)
            o.scale = (1, 1, 0.62 if d < 0.42 else 1)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8)
    BALL = bpy.context.object.data
    bpy.data.objects.remove(bpy.context.object)
    leaf = [mat(f'leaf{i}', c, 0.45, trans=0.25) for i, c in enumerate([(0.03, 0.08, 0.015), (0.05, 0.12, 0.02), (0.1, 0.15, 0.02)])]
    crowns = []
    for lm in leaf:
        vv = []
        ff = []
        for _q in range(5200):
            d = Vector((random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))).normalized() * random.uniform(0.55, 1.08)
            u = Vector((random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))).normalized() * 0.055
            v = u.cross(d).normalized() * 0.035
            n = len(vv)
            vv += [tuple(d + u), tuple(d + v), tuple(d - u), tuple(d - v)]
            ff.append((n, n + 1, n + 2, n + 3))
        me = bpy.data.meshes.new('crown')
        me.from_pydata(vv, [], ff)
        me.materials.append(lm)
        crowns.append(me)
    for i in range(60):
        o = bpy.data.objects.new('crown', random.choice(crowns))
        sc.collection.objects.link(o)
        q = random.uniform(0.9, 1.9)
        o.scale = (q, q, q)
        o.location = (random.uniform(-13, 13), random.uniform(9, 15), random.uniform(0.1, 1.0) + (1.6 if i % 5 == 0 else 0))
        o.rotation_euler = (random.random() * 6, random.random() * 6, 0)
    fl = [mat(f'f{i}', c, 0.5) for i, c in enumerate([(1, 0.85, 0.75), (1, 0.55, 0.08), (0.75, 0.2, 0.55)])]
    for _i in range(46):
        a, b = (random.uniform(-4, 4), random.uniform(1.8, 6))
        add(BALL.copy(), 'f', random.choice(fl), (a, b, 0.21), smooth=True).scale = (0.03, 0.03, 0.012)
    R = 0.42
    c = (0, 0, R + 0.03)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64, radius=R, location=c)
    m = bpy.context.object
    bpy.ops.object.shade_smooth()
    m.data.materials.append(mat('mglass', (1, 1, 1), 0.0, 0, 1, 1.5))
    m.visible_shadow = False
    for k, (col, ph) in enumerate((((0.85, 0.02, 0.02), 0), ((1, 0.92, 0.85), 2.1), ((0.9, 0.16, 0.02), 4.2))):
        vv = []
        n = 60
        for i in range(n + 1):
            t = i / n * 2 - 1
            r = 0.3 * math.sqrt(max(0, 1 - t * t))
            a = ph + t * 3.6
            for q in range(9):
                u = (q / 8 - 0.5) * 0.34
                vv.append((r * math.cos(a + u * 0.9) * (0.55 + 0.45 * math.cos(u * 2)), r * math.sin(a + u * 0.9) * (0.55 + 0.45 * math.cos(u * 2)), t * 0.33))
        me = bpy.data.meshes.new('rib')
        me.from_pydata(vv, [], [(i * 9 + q, i * 9 + q + 1, i * 9 + q + 10, i * 9 + q + 9) for i in range(n) for q in range(8)])
        add(me, 'rib', mat(f'rib{k}', col, 0.25, coat=0.5), c, (0.9, 0.5, 0.3), True)
    gold = mat('gold', (0.95, 0.58, 0.16), 0.16, 1)
    lathe('cup', [(0.34, -0.2), (0.36, 0.02), (0.4, 0.1), (0.47, 0.13), (0.52, 0.1), (0.53, 0.0)], gold, 96, cup)
    lathe('in', [(0, -0.05), (0.36, -0.05)], mat('in', (0.02, 0.015, 0.01), 0.6), 64, cup)
    q = area((-6, 6.5, 3.6), (0, 0, 0.2), 0.7, (1, 0.55, 0.24), 5200)
    q.visible_camera = False
    area((4, -3, 4), (0, 0, 0.4), 5, (0.62, 0.78, 1), 110)
    camera((-0.25, -4.3, 0.92), (0.35, 0, 0.56), 60, (-0.0, -0.3, 0.45), 1.2, (-0.27, 0.05))
elif which == 'neon_highway':
    dusk((0.30, 0.06, 0.16), (0.012, 0.018, 0.06), 0.42)
    road = mat('road', (0.018, 0.018, 0.022), 0.2, bump=(70, 0.25, 0.01), coat=0.6)
    patchy(road, 0.55, 0.05, 0.34)
    box((60, 260, 0.2), road, (0, 110, -0.1), bev=0.001)
    paint = mat('paint', (0.55, 0.55, 0.58), 0.45)
    for k in range(-1, 40):
        box((0.13, 2.6, 0.012), paint, (-1.95, k * 6.5 + 2, 0.002), bev=0.002)
        box((0.13, 2.6, 0.012), paint, (1.95, k * 6.5 + 2, 0.002), bev=0.002)
    red = mat('red', (0.33, 0.004, 0.008), 0.2, 0.35, coat=1)
    blk = mat('gloss', (0.006, 0.006, 0.008), 0.08, coat=1)
    rub = mat('rubber', (0.012, 0.012, 0.012), 0.75)
    tail = mat('tail', (1, 0.02, 0.02), 0.4, emit=(1, 0.01, 0.015), power=2.1)
    chrome = mat('chrome', (0.5, 0.5, 0.52), 0.18, 1)
    shell('body', [(0, 0.91, 0.36, 0.86), (0.05, 0.96, 0.29, 0.90), (0.4, 1.0, 0.18, 0.90), (0.9, 1.02, 0.15, 0.89), (2.0, 0.97, 0.14, 0.84), (3.0, 0.98, 0.14, 0.76), (4.0, 0.93, 0.16, 0.62), (4.4, 0.8, 0.22, 0.5)], red, 5.5)
    shell('cabin', [(0.62, 0.62, 0.7, 0.90), (1.1, 0.72, 0.7, 1.05), (1.75, 0.76, 0.7, 1.19), (2.3, 0.74, 0.7, 1.17), (3.0, 0.68, 0.6, 0.86)], blk, 4)
    box((1.8, 0.2, 0.028), red, (0, 0.03, 0.915), (0.22, 0, 0), 0.012)
    box((1.66, 0.05, 0.2), blk, (0, 0.0, 0.695), bev=0.02)
    box((1.6, 0.03, 0.034), tail, (0, -0.028, 0.735), bev=0.008)
    for s in (-1, 1):
        box((0.3, 0.03, 0.018), tail, (s * 0.65, -0.028, 0.655), bev=0.005)
        lathe('pipe', [(0.05, -0.1), (0.05, 0.06), (0.042, 0.06), (0.042, -0.1)], chrome, 48, (s * 0.52, 0.0, 0.36)).rotation_euler = (math.pi / 2, 0, 0)
        for y in (0.82, 3.45):
            lathe('tyre', [(0.2, -0.15), (0.31, -0.15), (0.335, -0.11), (0.335, 0.11), (0.31, 0.15), (0.2, 0.15)], rub, 96, (s * 0.79, y, 0.335)).rotation_euler = (0, math.pi / 2, 0)
            lathe('rim', [(0.0, 0.1), (0.05, 0.13), (0.17, 0.1), (0.21, 0.15)], chrome, 10, (s * 0.82, y, 0.335)).rotation_euler = (0, s * math.pi / 2, 0)
    box((1.55, 0.16, 0.12), blk, (0, 0.05, 0.31), (0.25, 0, 0), 0.02)
    for i in range(7):
        box((0.018, 0.26, 0.13), blk, ((i - 3) * 0.2, 0.05, 0.27), (0.3, 0, 0), 0.004)
    box((0.42, 0.02, 0.1), mat('plate', (0.35, 0.35, 0.36), 0.5), (0, -0.0, 0.5), bev=0.008)
    wall = mat('wall', (0.05, 0.05, 0.06), 0.55, bump=(20, 0.2, 0.01))
    for s, c in ((-1, (1, 0.03, 0.3)), (1, (0.02, 0.55, 1))):
        box((0.35, 260, 0.75), wall, (s * 6.2, 110, 0.37), bev=0.05)
        box((0.05, 260, 0.05), mat(f'rail{s}', c, 0.4, emit=c, power=9), (s * 6.0, 110, 0.62), bev=0.01)
    lit = [mat(f'always{i}', c, 0.5, emit=c, power=q) for i, (c, q) in enumerate((((1, 0.45, 0.2), 2.6), ((0.35, 0.6, 1), 3), ((1, 0.08, 0.35), 3.4)))]
    spots = []
    for _i in range(90):
        x = random.choice((-1, 1)) * random.uniform(16, 90)
        spots.append((x, random.uniform(60, 190), random.uniform(3, 7), 0, random.uniform(10, 34) * (1.6 if random.random() < 0.15 else 1)))
    city(spots, 50, (0.45, 0.09, 0.32), lit, 0.2)
    lamp = mat('always lamp', (1, 0.75, 0.45), 0.5, emit=(1, 0.62, 0.3), power=16)
    for k in range(1, 12):
        for s in (-1, 1):
            box((0.09, 0.09, 6), wall, (s * 6.5, k * 13 + 4, 3), bev=0.01)
            box((0.9, 0.2, 0.05), lamp, (s * 5.8, k * 13 + 4, 6), bev=0.01)
    area((-3.4, -1.5, 5), (0, 1.5, 0.6), 1.0, (0.55, 0.68, 1), 230, 5)
    area((5, 3, 3.5), (0, 1.5, 0.6), 1.0, (0.5, 0.7, 1), 110, 5)
    own(area((0, -0.5, 0.75), (0, -3, 0.0), 1.6, (1, 0.02, 0.03), 16, 0.5)).visible_glossy = False
    camera((-2.5, -6.3, 0.62), (0.0, 1.0, 0.75), 47, (-0.5, 0, 0.7), 0.7, (-0.2, 0.0))
elif which == 'skyline_stack':
    dusk((0.34, 0.17, 0.30), (0.025, 0.055, 0.2), 0.55, 0.3)
    frame = mat('frame', (0.42, 0.13, 0.07), 0.5, bump=(30, 0.15, 0.01))
    slab = mat('slab', (0.34, 0.30, 0.28), 0.7, bump=(16, 0.3, 0.01), vary=(3, (0.24, 0.21, 0.2), (0.4, 0.36, 0.34)))
    mull = mat('mullion', (0.03, 0.028, 0.03), 0.35, 0.8)
    pane = mat('pane', (0.9, 0.95, 1), 0.02, trans=1, ior=1.12)
    floor = mat('floor', (0.35, 0.2, 0.1), 0.45, vary=(9, (0.25, 0.13, 0.06), (0.42, 0.25, 0.13)))
    plaster = mat('plaster', (0.75, 0.66, 0.55), 0.8)
    stuff = [mat(f'stuff{i}', c, 0.6) for i, c in enumerate(((0.05, 0.16, 0.16), (0.5, 0.12, 0.05), (0.32, 0.22, 0.12), (0.04, 0.06, 0.12), (0.12, 0.12, 0.08)))]
    glow = mat('ceiling', (1, 0.8, 0.5), 0.5, emit=(1, 0.5, 0.18), power=26)
    dark = mat('off', (0.3, 0.3, 0.3), 0.6)
    HX, HY, H = 2.3, 1.7, 0.92

    def storey(x, y, z, turn=0.0, on=0.86):
        root = bpy.data.objects.new('storey', None)
        sc.collection.objects.link(root)
        root.location = (x, y, z)
        root.rotation_euler = (0, 0, turn)

        def put(size, m, loc, bev=0.008):
            box(size, m, loc, bev=bev).parent = root
        put((HX * 2, HY * 2, 0.13), slab, (0, 0, 0.065), 0.015)
        put((HX * 2 + 0.03, HY * 2 + 0.03, 0.055), frame, (0, 0, 0.12), 0.012)
        put((HX * 2 - 0.3, HY * 2 - 0.3, 0.01), floor, (0, 0, 0.15), 0.001)
        put((HX * 2, HY * 2, 0.08), slab, (0, 0, H - 0.04), 0.012)
        put((HX * 2 + 0.03, HY * 2 + 0.03, 0.05), frame, (0, 0, H - 0.05), 0.012)
        gx, gy = HX - 0.16, HY - 0.16
        put((gx * 2, 0.012, H - 0.2), pane, (0, -gy, H / 2 + 0.02), 0.001)
        put((0.012, gy * 2, H - 0.2), pane, (-gx, 0, H / 2 + 0.02), 0.001)
        for i in range(9):
            put((0.028, 0.05, H - 0.2), mull, (-gx + i * gx / 4, -gy, H / 2 + 0.02), 0.004)
        for i in range(7):
            put((0.05, 0.028, H - 0.2), mull, (-gx, -gy + i * gy / 3, H / 2 + 0.02), 0.004)
        put((gx * 2, 0.05, H - 0.2), plaster, (0, 0.25, H / 2 + 0.02), 0.002)
        rooms = [-gx, -gx + random.uniform(0.9, 1.6), random.uniform(0.0, 0.8), gx]
        for a, b in zip(rooms, rooms[1:], strict=False):
            put((0.04, gy + 0.25, H - 0.2), plaster, (b, (0.25 - gy) / 2, H / 2 + 0.02), 0.002)
            put(((b - a) * 0.55, 0.5, 0.012), glow if random.random() < on else dark, ((a + b) / 2, -0.55, H - 0.09), 0.002)
            for _ in range(random.randint(2, 4)):
                w_, d_, h_ = random.uniform(0.12, 0.5), random.uniform(0.12, 0.3), random.choice((0.08, 0.12, 0.16, 0.2, 0.5))
                put((w_, d_, h_), random.choice(stuff), (random.uniform(a + 0.25, max(a + 0.26, b - 0.25)), random.uniform(-gy + 0.25, 0.05), 0.15 + h_ / 2), 0.02)
            if b - a > 0.8:
                put((0.35, 0.015, 0.24), random.choice(stuff), ((a + b) / 2, 0.215, 0.55), 0.003)
        for _sx in (-1, 1):
            for i in range(13):
                put((0.012, 0.012, 0.18), mull, (-HX + 0.05 + i * (HX * 2 - 0.1) / 12, -HY + 0.03, 0.24), 0.002)
        put((HX * 2 - 0.04, 0.02, 0.018), mull, (0, -HY + 0.03, 0.335), 0.004)
        for i in range(10):
            put((0.012, 0.012, 0.18), mull, (-HX + 0.03, -HY + 0.05 + i * (HY * 2 - 0.1) / 9, 0.24), 0.002)
        put((0.02, HY * 2 - 0.04, 0.018), mull, (-HX + 0.03, 0, 0.335), 0.004)
    x = y = 0.0
    for k in range(9):
        storey(x, y, (k - 7) * H)
        x += random.uniform(-0.12, 0.12)
        y += random.uniform(-0.1, 0.1)
    storey(x + 0.95, y, 2 * H + 0.62, 0.0, 1.0)
    lit = [mat(f'always{i}', c, 0.5, emit=c, power=q) for i, (c, q) in enumerate((((1, 0.42, 0.16), 1.7), ((0.7, 0.75, 1), 1.2)))]
    spots = []
    for _i in range(150):
        b = random.uniform(48, 190)
        hi = -17 + random.uniform(4, 13) * (1.7 if random.random() < 0.12 else 1) + b * 0.03
        spots.append((random.uniform(-0.9, 0.9) * b, b, random.uniform(1.8, 4.6), -40, hi))
    city(spots, 40, (0.2, 0.15, 0.42), lit, 0.13, 0.2)
    area((-9, -6, 6), (0, 0, 0), 5, (0.45, 0.6, 1), 700)
    area((9, 6, 2.5), (0, 0, 0.5), 3, (1, 0.42, 0.2), 1500)
    camera((-8.6, -13.4, 2.7), (0.3, 0, 0.95), 48, (-1.6, -1.6, 0.9), 0.5, (-0.19, 0.0))
elif which == 'word_rescue':
    world((0.05, 0.06, 0.12), 0.22)
    FONT_ = bpy.data.fonts.load('/usr/share/fonts/inter/Inter.ttc')
    enamel = mat('enamel', (0.008, 0.10, 0.095), 0.24, 0.1, coat=1, bump=(240, 0.04, 0.002))
    steel = mat('steel', (0.62, 0.6, 0.57), 0.17, 1, bump=(50, 0.05, 0.002))
    iron = mat('iron', (0.03, 0.03, 0.032), 0.35, 0.9)
    ivory = mat('ivory', (0.66, 0.58, 0.44), 0.34, coat=0.6, vary=(3, (0.58, 0.49, 0.35), (0.72, 0.65, 0.5)))
    ink = mat('ink', (0.012, 0.01, 0.01), 0.5)
    paper = mat('paper', (0.78, 0.73, 0.63), 0.85, bump=(90, 0.12, 0.004))
    wood = mat('wood', (0.1, 0.045, 0.02), 0.35, coat=0.3, bump=(14, 0.15, 0.01), vary=(2, (0.06, 0.026, 0.012), (0.15, 0.07, 0.03)))
    box((40, 30, 0.4), wood, (0, 4, -1.1), bev=0.02)

    def letter(ch, size, m, loc, rot, deep=0.004):
        c = bpy.data.curves.new('l', 'FONT')
        c.body = ch
        c.font = FONT_
        c.size = size
        c.align_x = 'CENTER'
        c.align_y = 'CENTER'
        c.extrude = deep
        c.materials.append(m)
        o = bpy.data.objects.new('l', c)
        sc.collection.objects.link(o)
        o.location = loc
        o.rotation_euler = rot
    lean = 0.14
    for r, row in enumerate(('ZXCVBNM,.', 'ASDFGHJKL;', 'QWERTYUIOP', '234567890-')):
        for i, ch in enumerate(row):
            down = 0.16 if ch == 'O' else 0
            q = Vector(((i - 4.6) * 1.08 - r * 0.31 + 0.55, r * 1.05, r * 0.46 - down))
            kids = [lathe('cap', [(0, 0), (0.30, 0.004), (0.36, 0.02), (0.385, 0.03)], ivory, 96),
                    lathe('ring', [(0.37, 0.0), (0.385, 0.045), (0.41, 0.06), (0.435, 0.045), (0.445, 0.0), (0.43, -0.06), (0.36, -0.09), (0, -0.09)], steel, 96)]
            for o in kids:
                o.location = q
                o.rotation_euler = (lean, 0, 0)
            letter(ch, 0.42, ink, q + Vector((0, -0.002, 0.012)), (lean, 0, 0))
            tube([tuple(q + Vector(v)) for v in ((0, 0, -0.08), (0, 0.02, -0.4), (0, 0.5, -0.75), (0, 2.5, -0.9))], 0.045, iron)
    box((13.4, 0.55, 0.7), enamel, (-0.2, -1.05, -0.62), (0.1, 0, 0), 0.2)
    lathe('bar', [(0, -3.1), (0.17, -3.1), (0.21, -3.0), (0.21, 3.0), (0.17, 3.1), (0, 3.1)], ink, 64, (0.2, -0.88, -0.1)).rotation_euler = (0, math.pi / 2, 0)
    for s in (-1, 1):
        box((0.7, 7.5, 2.6), enamel, (s * 6.4 - 0.2, 2.4, -0.1), (0.24, 0, 0), 0.3)
    box((13.4, 2.4, 2.9), enamel, (-0.2, 5.6, 1.0), (0.12, 0, 0), 0.38)
    box((5.6, 0.16, 0.34), iron, (0, 4.42, 2.2), (0.3, 0, 0), 0.06)
    for i in range(41):
        a = math.pi * (0.12 + 0.76 * i / 40)
        tube([(2.5 * math.cos(a), 4.35 - 0.1 * math.sin(a), 2.0 + 0.25 * math.sin(a)), (1.4 * math.cos(a), 5.0, 2.55), (0.55 * math.cos(a), 5.7, 2.75)], 0.028, steel)
    lathe('roll', [(0, -5.6), (0.62, -5.6), (0.62, 5.6), (0, 5.6)], mat('platen', (0.014, 0.013, 0.013), 0.5), 128, (0, 7.4, 3.0)).rotation_euler = (0, math.pi / 2, 0)
    for s in (-1, 1):
        lathe('knob', [(0, 0), (0.55, 0), (0.6, 0.08), (0.6, 0.6), (0.5, 0.7), (0, 0.7)], ink, 40, (s * 5.9, 7.4, 3.0)).rotation_euler = (0, s * math.pi / 2, 0)
    n = 40
    vv = []
    for i in range(n + 1):
        t = i / n
        y_, z_ = 6.76 + 0.02 * t + 0.35 * t * t, 2.95 + 2.05 * t
        vv += [(-3.4, y_, z_), (3.4, y_, z_)]
    me = bpy.data.meshes.new('sheet')
    me.from_pydata(vv, [], [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(n)])
    add(me, 'sheet', paper, smooth=True)
    for i, ch in enumerate('BALL_ON'):
        letter(ch, 0.82, ink, (-2.4 + i * 0.8, 6.872, 4.18), (math.pi / 2 - 0.21, 0, 0), 0.002)
    box((6.4, 0.05, 0.12), steel, (0, 6.72, 3.62), bev=0.02)
    rubber = mat('balloon', (0.5, 0.008, 0.01), 0.12, coat=1, trans=0.12)
    B = (4.35, 4.9, 4.35)
    lathe('balloon', [(0.9 * math.sin(math.pi * t) ** 0.8 * (0.72 + 0.32 * t), -1.09 + 2.1 * t) for t in [i / 60 for i in range(61)]], rubber, 128, B)
    lathe('knot', [(0.02, 0.1), (0.1, 0.0), (0.12, -0.03), (0, -0.02)], rubber, 32, (B[0], B[1], B[2] - 1.15))
    tube([(4.35, 4.9, 3.2), (4.3, 4.8, 2.8), (4.5, 4.2, 2.3), (4.15, 2.6, 1.6), (4.1, 2.1, 0.85)], 0.012, paper)
    bulb = mat('bulbs', (1, 0.7, 0.4), 0.5, emit=(1, 0.5, 0.18), power=60)
    for i in range(26):
        lathe('b', [(0, -0.12), (0.1, -0.06), (0.12, 0), (0.1, 0.06), (0, 0.12)], bulb, 16, (-15 + i * 1.5, 19 + 1.5 * math.sin(i * 1.7), 9.2 - 1.6 * abs(math.sin(i * 0.52))))
    book = [mat(f'book{i}', c, 0.7) for i, c in enumerate(((0.16, 0.03, 0.02), (0.03, 0.08, 0.08), (0.16, 0.1, 0.04), (0.03, 0.03, 0.06)))]
    for z in (1.0, 5.6):
        a = -20.0
        while a < 22:
            q = random.uniform(0.4, 1.0)
            h_ = random.uniform(2.8, 3.8)
            box((q, 2, h_), random.choice(book), (a, 24, z + h_ / 2), bev=0.05)
            a += q + 0.04
    own(area((-3.2, 3.2, 9.5), (1.2, 2.4, 0.5), 1.0, (1, 0.62, 0.3), 1500))
    area((7, -6, 6), (0, 2, 0.5), 4, (0.5, 0.62, 1), 160)
    area((9, 10, 7), (2, 5, 3), 2.5, (0.45, 0.6, 1), 260).visible_glossy = False
    camera((-4.6, -7.9, 7.4), (0.9, 3.9, 2.75), 41, (1.6, 2.6, 1.0), 0.45, (-0.2, 0.015))
elif which == 'block_roll':
    dusk((0.85, 0.22, 0.26), (0.05, 0.045, 0.2), 0.5)
    stone = mat('stone', (0.2, 0.2, 0.2), 0.8, bump=(5, 0.65, 0.05), vary=(2.2, (0.10, 0.085, 0.10), (0.30, 0.26, 0.28)))
    top = mat('top', (0.4, 0.36, 0.38), 0.62, bump=(9, 0.35, 0.02), vary=(2.6, (0.24, 0.2, 0.23), (0.44, 0.39, 0.4)))
    gold = mat('gold', (0.92, 0.5, 0.13), 0.24, 1, bump=(30, 0.1, 0.01), vary=(5, (0.72, 0.34, 0.07), (0.97, 0.6, 0.2)))
    amber = mat('amber', (0.75, 0.3, 0.05), 0.24, 0.35, coat=1, bump=(5, 0.4, 0.03), vary=(3, (0.6, 0.19, 0.02), (0.98, 0.5, 0.09)))
    water = mat('water', (0.006, 0.008, 0.022), 0.035, bump=(2.0, 0.35, 0.06))
    box((400, 400, 0.2), water, (0, 150, -0.1), bev=0.001)
    T = 2.3
    HOLE = (0, -1)
    tiles = [(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1), (3, 1), (1, 2), (2, 2), (3, 2), (0, -1), (-1, 0), (1, -1), (4, 2), (4, 3), (3, 3)]
    for i, j in tiles:
        z = T + random.uniform(-0.012, 0.012)
        lo = -0.6
        if (i, j) == HOLE:
            z -= 0.42
        for a, b in ((lo, 0.35), (0.35, 1.2), (1.2, z - 0.2)):
            box((0.96 + random.uniform(-0.02, 0.01), 0.96 + random.uniform(-0.02, 0.01), b - a - 0.012), stone, (i + random.uniform(-0.008, 0.008), j, (a + b) / 2), bev=0.035)
        box((0.98, 0.98, 0.19), top, (i, j, z - 0.1), bev=0.03)
        if (i, j) != HOLE:
            box((0.70, 0.70, 0.012), top, (i, j, z), bev=0.006)
    heart = mat('heart', (1, 0.6, 0.2), 0.5, emit=(1, 0.36, 0.06), power=1.5)
    box((0.9, 0.9, 0.02), heart, (0, -1, T - 0.42), bev=0.002)
    for q in (0.62, 0.3):
        box((q, q, 0.03), gold, (0, -1, T - 0.4), (0, 0, math.pi / 4), 0.01)
        box((q - 0.1, q - 0.1, 0.04), heart, (0, -1, T - 0.4), (0, 0, math.pi / 4), 0.004)
    for a, b, c, d in ((0.98, 0.05, 0, -0.465), (0.98, 0.05, 0, 0.465), (0.05, 0.98, -0.465, 0), (0.05, 0.98, 0.465, 0)):
        box((a, b, 0.44), gold, (c, -1 + d, T - 0.2), bev=0.012)
    own(area((0, -1, T + 0.06), (0, -1, 9), 0.6, (1, 0.45, 0.14), 22)).visible_camera = False
    own(area((-2.6, -3.4, 2.6), (1, 1, 3.4), 2.6, (1, 0.5, 0.2), 210))
    bx, by = 1.0, 1.0
    box((0.9, 0.9, 1.93), amber, (bx, by, T + 0.995), bev=0.03)
    box((0.34, 0.34, 0.03), gold, (bx, by, T + 1.965), (0, 0, math.pi / 4), 0.01)
    for sx in (-1, 1):
        for sy in (-1, 1):
            box((0.11, 0.11, 1.98), gold, (bx + sx * 0.435, by + sy * 0.435, T + 0.995), bev=0.03)
    for z in (0.06, 0.995, 1.93):
        for s in (-1, 1):
            box((0.98, 0.11, 0.11), gold, (bx, by + s * 0.435, T + z), bev=0.03)
            box((0.11, 0.98, 0.11), gold, (bx + s * 0.435, by, T + z), bev=0.03)
    for z in (0.53, 1.46):
        box((0.3, 0.03, 0.3), gold, (bx, by - 0.46, T + z), (0, math.pi / 4, 0), 0.012)
        box((0.03, 0.3, 0.3), gold, (bx - 0.46, by, T + z), (math.pi / 4, 0, 0), 0.012)
    skin = mat('skin', (1, 0.75, 0.45), 0.6, emit=(1, 0.3, 0.05), power=2.0)
    skin2 = mat('skin low', (1, 0.75, 0.45), 0.6, emit=(1, 0.2, 0.025), power=1.0)
    stick = mat('stick', (0.05, 0.022, 0.012), 0.6)
    spots = [(-1.75, -1.0), (-2.9, 1.2), (-1.7, 3.0), (3.2, -1.2), (-4.6, 3.6), (-0.7, 5.4)]
    while len(spots) < 90:
        q = (random.uniform(-26, 24), random.uniform(3, 60))
        if all((q[0] - a) ** 2 + (q[1] - b) ** 2 > 2.6 for a, b in spots) and not (-1.5 < q[0] < 5 and q[1] < 5):
            spots.append(q)
    for k, (a, b) in enumerate(spots):
        root = bpy.data.objects.new('lantern', None)
        sc.collection.objects.link(root)
        root.location = (a, b, 0)
        root.rotation_euler = (random.uniform(-0.05, 0.05), random.uniform(-0.05, 0.05), random.uniform(0, 1.6))
        parts = [box((0.46, 0.46, 0.3), skin2, (0, 0, 0.42), bev=0.004), box((0.46, 0.46, 0.24), skin, (0, 0, 0.16), bev=0.004), box((0.66, 0.66, 0.05), stick, (0, 0, 0.02), bev=0.01)]
        for sx in (-1, 1):
            for sy in (-1, 1):
                parts.append(box((0.035, 0.035, 0.6), stick, (sx * 0.235, sy * 0.235, 0.3), bev=0.005))
            for z in (0.04, 0.585):
                parts.append(box((0.5, 0.035, 0.035), stick, (0, sx * 0.235, z), bev=0.005))
                parts.append(box((0.035, 0.5, 0.035), stick, (sx * 0.235, 0, z), bev=0.005))
        for o in parts:
            o.parent = root
        if k < 6:
            own(point((a, b, 0.75), (1, 0.42, 0.12), 26, 0.2))
    hill = mat('hill', (0.02, 0.016, 0.035), 0.9)
    for k in range(3):
        vv = []
        n = 160
        for i in range(n + 1):
            x_ = -260 + 520 * i / n
            vv += [(x_, 95 + k * 30, -1), (x_, 95 + k * 30, 0.5 + k * 2.4 + 2.2 * math.sin(i * 0.11 + k * 2) + 1.6 * math.sin(i * 0.31 + k) + random.uniform(0, 0.7))]
        me = bpy.data.meshes.new('hill')
        me.from_pydata(vv, [], [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(n)])
        add(me, 'hill', hill)
    area((6, 8, 7), (1, 0, 2), 3, (1, 0.4, 0.42), 330)
    area((-6, -5, 7), (1, 0, 2), 4, (0.42, 0.45, 1), 300)
    camera((-4.0, -6.9, 4.7), (1.1, 1.0, 2.75), 45, (0.7, 0.4, 3.0), 0.8, (-0.18, 0.02))
elif which == 'hyperdrive':
    dusk((0.30, 0.03, 0.20), (0.012, 0.008, 0.05), 0.35, 0.35)
    ground = mat('ground', (0.006, 0.005, 0.012), 0.13, coat=1)
    box((600, 600, 0.2), ground, (0, 280, -0.1), bev=0.001)
    line = mat('line', (1, 0.05, 0.5), 0.4, emit=(1, 0.02, 0.36), power=1.1)
    for i in range(-40, 41):
        box((0.035, 320, 0.012), line, (i * 2.4 + 0.5, 150, 0.004), bev=0.001)
    for j in range(-2, 90):
        box((200, 0.035, 0.012), line, (0, j * 2.4, 0.004), bev=0.001)
    disc = mat('disc', (1, 0.5, 0.2), 0.5, emit=(1, 0.4, 0.1), power=1.35)
    nt = disc.node_tree
    co, sep, rp = (nt.nodes.new(k) for k in ('ShaderNodeTexCoord', 'ShaderNodeSeparateXYZ', 'ShaderNodeValToRGB'))
    for q, (at, c) in zip((rp.color_ramp.elements[0], rp.color_ramp.elements[1]), ((0.05, (1, 0.015, 0.22)), (0.9, (1, 0.40, 0.06))), strict=False):
        q.position, q.color = at, (*c, 1)
    nt.links.new(co.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs['Y'], rp.inputs[0])
    nt.links.new(rp.outputs[0], nt.nodes['Principled BSDF'].inputs['Emission Color'])
    SX, SZ, SR = 30, 19, 30
    vv, ff = [], []
    z = -SR
    while z < SR:                                    # the sun in bands, thinner towards the bottom
        t = (z + SR) / (2 * SR)
        tall = 0.35 if t < 0.62 else 60
        gap = 2.2 * (0.62 - t) if t < 0.62 else 0
        top = min(SR, z + (2.6 - gap if t < 0.62 else 60))
        n = len(vv)
        k = 40
        for i in range(k + 1):
            u = z + (top - z) * i / k
            hw = math.sqrt(max(0, SR * SR - u * u))
            vv += [(-hw, u, 0), (hw, u, 0)]
        ff += [(n + 2 * i, n + 2 * i + 1, n + 2 * i + 3, n + 2 * i + 2) for i in range(k)]
        z = top + max(0.0, gap)
    me = bpy.data.meshes.new('sun')
    me.from_pydata(vv, [], ff)
    add(me, 'sun', disc, (SX, 190, SZ), (math.pi / 2, 0, 0))
    rock = mat('rock', (0.012, 0.006, 0.02), 0.5)
    edge = mat('edge', (1, 0.05, 0.5), 0.4, emit=(0.6, 0.02, 0.5), power=0.5)
    for s in (-1, 1):
        vv, ff = [], []
        nx, ny = 9, 34
        for j in range(ny):
            for i in range(nx):
                hgt = 0 if i == 0 else random.uniform(0.3, 1.0) * (i / nx) ** 0.8 * 15
                vv.append((s * (36 + i * 6 + random.uniform(-1, 1)), 34 + j * 5 + random.uniform(-1, 1), hgt))
        for j in range(ny - 1):
            for i in range(nx - 1):
                a = j * nx + i
                ff += [(a, a + 1, a + nx), (a + 1, a + nx + 1, a + nx)]
        me = bpy.data.meshes.new('range')
        me.from_pydata(vv, [], ff)
        add(me, 'range', rock)
        o = add(me.copy(), 'wire', edge)
        o.data.materials.clear()
        o.data.materials.append(edge)
        q = o.modifiers.new('w', 'WIREFRAME')
        q.thickness = 0.13
    hull = mat('hull', (0.5, 0.52, 0.58), 0.22, 0.75, coat=1, bump=(3, 0.05, 0.01))
    dark = mat('dark', (0.012, 0.012, 0.018), 0.25, 0.6, coat=1)
    jet = mat('jet', (0.4, 0.9, 1), 0.4, emit=(0.03, 0.4, 1), power=1.5)
    hot = mat('hot', (0.4, 0.9, 1), 0.4, emit=(0.3, 0.8, 1), power=7)
    trim = mat('trim', (0.2, 0.8, 1), 0.4, emit=(0.03, 0.55, 1), power=5)
    ship = bpy.data.objects.new('ship', None)
    sc.collection.objects.link(ship)
    parts = [shell('spine', [(0, 0.34, -0.10, 0.17), (0.3, 0.42, -0.15, 0.25), (1.3, 0.44, -0.16, 0.30), (2.6, 0.32, -0.12, 0.22), (4.0, 0.14, -0.06, 0.08), (4.7, 0.03, -0.02, 0.01)], hull, 2.6),
             shell('canopy', [(1.2, 0.05, 0.2, 0.3), (1.6, 0.2, 0.14, 0.42), (2.2, 0.22, 0.1, 0.42), (3.1, 0.08, 0.05, 0.2)], dark, 2.2)]

    def plate(pts, thick, m):
        me = bpy.data.meshes.new('plate')
        n = len(pts)
        me.from_pydata([(x, y, z - thick / 2) for x, y, z in pts] + [(x, y, z + thick / 2) for x, y, z in pts], [], [tuple(range(n))[::-1], tuple(range(n, 2 * n))] + [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)])
        me.validate()
        return bevel(add(me, 'plate', m), 0.018)
    for s in (-1, 1):
        parts.append(plate([(s * 0.3, 0.25, 0.04), (s * 2.35, -0.35, -0.2), (s * 2.5, 0.35, -0.21), (s * 0.35, 3.0, 0.03)], 0.075, hull))
        parts.append(plate([(s * 0.9, 0.22, 0.03), (s * 2.0, -0.08, -0.1), (s * 2.04, 0.3, -0.1), (s * 0.92, 1.5, 0.04)], 0.02, dark))
        parts.append(tube([(s * 0.95, 0.08, -0.03), (s * 1.6, -0.12, -0.11), (s * 2.32, -0.35, -0.2)], 0.014, trim))
        fin = plate([(0, -0.2, 0), (0.62, -0.42, 0), (0.62, -0.1, 0), (0, 1.0, 0)], 0.05, hull)
        fin.location = (s * 0.66, 0.75, 0.2)
        fin.rotation_euler = (0, -math.pi / 2 + s * 0.42, 0)
        parts.append(fin)
        for m, prof in ((hull, [(0.2, -0.25), (0.27, -0.24), (0.31, 0.1), (0.3, 0.9), (0.2, 1.6), (0.02, 2.0)]), (dark, [(0.2, -0.25), (0.17, 0.1), (0, 0.1)]), (jet, [(0.165, 0.02), (0.1, 0.01), (0, 0.01)]), (hot, [(0.085, 0.0), (0.05, -0.012), (0, -0.015)])):
            o = lathe('engine', prof, m, 64, (s * 0.62, 0, 0.02))
            o.rotation_euler = (-math.pi / 2, 0, 0)
            parts.append(o)
        q = own(area((s * 0.62, -0.35, 0.02), (s * 0.62, -4, -0.8), 0.3, (0.08, 0.6, 1), 26))
        q.visible_camera = q.visible_glossy = False
        parts.append(q)
    for o in parts:
        o.parent = ship
    ship.location = (0, 0, 1.5)
    ship.scale = (0.8,) * 3
    ship.rotation_euler = (0.03, -0.2, -0.1)
    q = own(area((13, 60, 11), (0, 0, 1.4), 16, (1, 0.35, 0.16), 26000))
    q.visible_camera = q.visible_glossy = False
    area((-4, -3, 6), (0, 1, 1.4), 2.5, (0.5, 0.5, 1), 520)
    camera((-1.9, -6.6, 2.5), (0.25, 2.0, 1.7), 37, (0, 0, 1.5), 1.6, (-0.125, 0.0))
elif which == 'dune_runner':
    dusk((1.0, 0.27, 0.11), (0.09, 0.06, 0.26), 0.5, 0.3)
    sand = mat('sand', (0.42, 0.2, 0.09), 0.85, vary=(1.3, (0.36, 0.16, 0.07), (0.50, 0.26, 0.12)))
    nt = sand.node_tree
    b = nt.nodes['Principled BSDF']
    co, wv, gr, ad, bu = (nt.nodes.new(k) for k in ('ShaderNodeTexCoord', 'ShaderNodeTexWave', 'ShaderNodeTexNoise', 'ShaderNodeMath', 'ShaderNodeBump'))
    wv.inputs['Scale'].default_value = 1.15
    wv.inputs['Distortion'].default_value = 5
    wv.inputs['Detail'].default_value = 3
    wv.inputs['Detail Scale'].default_value = 0.5
    gr.inputs['Scale'].default_value = 90
    ad.operation = 'MULTIPLY_ADD'
    ad.inputs[1].default_value = 0.10
    bu.inputs['Strength'].default_value = 0.75
    bu.inputs['Distance'].default_value = 0.05
    nt.links.new(co.outputs['Object'], wv.inputs['Vector'])
    nt.links.new(co.outputs['Object'], gr.inputs['Vector'])
    nt.links.new(gr.outputs[0], ad.inputs[0])
    nt.links.new(wv.outputs[1], ad.inputs[2])
    nt.links.new(ad.outputs[0], bu.inputs['Height'])
    nt.links.new(bu.outputs[0], b.inputs['Normal'])

    def crest(y):
        return 1.2 + 3.1 * np.sin((y - 9.5) * 0.24) + 0.05 * (y - 9.5)

    def high(x, y):
        """How high the sand is: one sharp ridge that winds away, over rolling dunes."""
        d = x - crest(y)
        ridge = 2.5 + 0.5 * np.sin(y * 0.13 + 1) - np.where(d < 0, 0.40, 0.55) * (np.sqrt(d * d + 0.0012) - 0.035)
        roll = 0.55 * np.sin(x * 0.17 + 1.3) * np.sin(y * 0.11) + 0.35 * np.sin(x * 0.07 + y * 0.09) + np.clip((y - 40) / 50, 0, 1) * (1.6 + 1.5 * np.sin(x * 0.055 + 2) + 0.9 * np.sin(x * 0.13 + y * 0.03))
        return np.logaddexp(ridge * 5, roll * 5) / 5
    ys = np.concatenate([np.arange(-9, 26, 0.045), 26 + (np.linspace(0, 1, 260) ** 1.7) * 130])
    xs = np.concatenate([-26 - (np.linspace(1, 0, 90)[:-1] ** 1.7) * 90, np.arange(-26, -5, 0.12), np.arange(-5, 9, 0.03), np.arange(9, 26, 0.12), 26 + (np.linspace(0, 1, 90) ** 1.7) * 90])
    X, Y = np.meshgrid(xs, ys)
    Z = high(X, Y)
    steps = []
    y = -4.0
    k = 0
    while y < 8.4:                                   # paw prints behind the fox
        t = math.atan2(1, 3.1 * 0.24 * math.cos((y - 9.5) * 0.24) + 0.05)
        s = 1 if k % 2 else -1
        px, py = float(crest(y)) - 0.20 + s * 0.09 * math.sin(t), y - s * 0.09 * math.cos(t)
        steps.append((px, py))
        r2 = ((X - px) ** 2 + (Y - py) ** 2)
        Z -= 0.075 * np.exp(-r2 / 0.0042) - 0.022 * np.exp(-(np.sqrt(r2) - 0.125) ** 2 / 0.0016)
        y += 0.36 * math.sin(t) + (0.16 if k % 4 == 3 else 0)
        k += 1
    nx = len(xs)
    vs = np.stack([X, Y, Z], -1).reshape(-1, 3)
    a = (np.arange(len(ys) - 1)[:, None] * nx + np.arange(nx - 1)[None]).ravel()
    me = bpy.data.meshes.new('sand')
    me.from_pydata(vs.tolist(), [], np.stack([a, a + 1, a + nx + 1, a + nx], -1).tolist())
    add(me, 'sand', sand, smooth=True)
    fur = mat('fur', (0.5, 0.14, 0.03), 0.8, bump=(60, 0.5, 0.01))
    pale = mat('pale', (0.7, 0.6, 0.5), 0.8)
    sock = mat('sock', (0.04, 0.02, 0.015), 0.8)
    wool = mat('wool', (0.02, 0.25, 0.24), 0.8)
    fox = bpy.data.objects.new('fox', None)
    sc.collection.objects.link(fox)

    def limb(pts, m):
        """A soft tube through ``(x, z, radius)`` points, ``y`` to the side."""
        o = tube([(x, y, z) for x, y, z, r in pts], 1.0, m)
        for q, p_ in zip(o.data.splines[0].points, pts, strict=False):
            q.radius = p_[3]
        o.data.use_fill_caps = True
        o.parent = fox
        return o
    limb([(-0.36, 0, 0.50, 0.05), (-0.30, 0, 0.51, 0.10), (-0.1, 0, 0.52, 0.105), (0.12, 0, 0.53, 0.12), (0.28, 0, 0.56, 0.105), (0.40, 0, 0.64, 0.07), (0.45, 0, 0.68, 0.05)], fur)
    limb([(0.40, 0, 0.67, 0.04), (0.46, 0, 0.70, 0.085), (0.54, 0, 0.70, 0.075), (0.62, 0, 0.67, 0.036), (0.71, 0, 0.65, 0.018), (0.73, 0, 0.65, 0.008)], fur)
    for s in (-1, 1):
        limb([(0.45, s * 0.045, 0.75, 0.034), (0.44, s * 0.055, 0.81, 0.022), (0.43, s * 0.06, 0.87, 0.003)], fur)
    limb([(-0.33, 0, 0.52, 0.03), (-0.48, 0, 0.55, 0.06), (-0.66, 0, 0.60, 0.092), (-0.82, 0, 0.64, 0.08), (-0.90, 0, 0.66, 0.05)], fur)
    limb([(-0.86, 0, 0.65, 0.06), (-0.95, 0, 0.67, 0.036), (-1.02, 0, 0.685, 0.004)], pale)
    for (hx, hz), (kx, kz), (ax, az), (tx, tz), side in (((0.24, 0.48), (0.40, 0.36), (0.55, 0.30), (0.68, 0.26), 0.05), ((0.22, 0.48), (0.32, 0.31), (0.44, 0.19), (0.54, 0.13), -0.05), ((-0.26, 0.47), (-0.30, 0.31), (-0.46, 0.22), (-0.58, 0.10), 0.05), ((-0.28, 0.47), (-0.36, 0.33), (-0.55, 0.27), (-0.70, 0.18), -0.05)):
        limb([(hx, side, hz, 0.066), ((hx + kx) / 2, side, (hz + kz) / 2, 0.05), (kx, side, kz, 0.03), ((kx + ax) / 2, side, (kz + az) / 2, 0.022)], fur)
        limb([((kx + ax) / 2, side, (kz + az) / 2, 0.021), (ax, side, az, 0.019), (tx, side, tz, 0.019), (tx + 0.04, side, tz - 0.012, 0.008)], sock)
    limb([(0.34, 0.07, 0.62, 0.03), (0.37, 0, 0.54, 0.035), (0.34, -0.07, 0.62, 0.03), (0.33, 0, 0.70, 0.03), (0.34, 0.07, 0.62, 0.03)], wool)
    limb([(0.32, 0, 0.70, 0.024), (0.16, 0.03, 0.75, 0.034), (0.0, -0.03, 0.73, 0.034), (-0.16, 0.03, 0.79, 0.03), (-0.26, 0, 0.78, 0.004)], wool)
    fy = 9.5
    fox.location = (float(crest(fy)), fy, float(high(np.float64(crest(fy)), np.float64(fy))) - 0.02)
    fox.rotation_euler = (0, -0.05, math.atan2(1, 3.1 * 0.24 + 0.05) - 0.45)
    fox.scale = (1.55,) * 3
    disc = mat('disc', (1, 0.6, 0.3), 0.5, emit=(1, 0.36, 0.09), power=1.9)
    q = lathe('sun', [(0, 0), (9.5, 0)], disc, 128, (39, 230, 14.5))
    q.rotation_euler = (math.pi / 2, 0, 0)
    q.visible_shadow = q.visible_diffuse = False
    light = bpy.data.lights.new('s', 'SUN')
    light.energy = 7
    light.angle = 0.02
    light.color = (1, 0.5, 0.2)
    o = own(bpy.data.objects.new('s', light))
    sc.collection.objects.link(o)
    o.rotation_euler = Vector((-0.55, -0.78, -0.2)).to_track_quat('-Z', 'Y').to_euler()
    camera((-3.6, -4.2, 4.35), (0.9, 9.5, 3.15), 47, (1.2, 9.5, 3.2), 1.6, (-0.17, -0.02))
elif which == 'spectre_hunter':
    dusk((0.05, 0.09, 0.19), (0.006, 0.012, 0.045), 0.42)
    brick = mat('brick', (0.1, 0.1, 0.12), 0.8, bump=(9, 0.6, 0.03), vary=(1.7, (0.045, 0.05, 0.065), (0.13, 0.13, 0.15)))
    slate = mat('slate', (0.05, 0.06, 0.08), 0.42, bump=(12, 0.5, 0.02), vary=(2, (0.03, 0.036, 0.05), (0.08, 0.09, 0.12)))
    iron = mat('iron', (0.02, 0.02, 0.024), 0.4, 0.8)
    face = mat('face', (0.9, 0.8, 0.55), 0.6, emit=(1, 0.62, 0.24), power=0.95)
    n = 48
    CX, CY, CZ, CR = 0.5, 12.0, 4.35, 3.4
    q = lathe('face', [(0, 0), (CR, 0)], face, 160, (CX, CY, CZ))
    q.rotation_euler = (math.pi / 2, 0, 0)

    def uneven(m, color, scale, low, high):
        """The light of ``m`` in soft patches."""
        nt = m.node_tree
        co, no, rp, mx = (nt.nodes.new(k) for k in ('ShaderNodeTexCoord', 'ShaderNodeTexNoise', 'ShaderNodeMapRange', 'ShaderNodeVectorMath'))
        no.inputs['Scale'].default_value = scale
        no.inputs['Detail'].default_value = 6
        for k, v in (('From Min', 0.36), ('From Max', 0.64), ('To Min', low), ('To Max', high)):
            rp.inputs[k].default_value = v
        mx.operation = 'SCALE'
        mx.inputs[0].default_value = color
        nt.links.new(co.outputs['Object'], no.inputs['Vector'])
        nt.links.new(no.outputs[0], rp.inputs[0])
        nt.links.new(rp.outputs[0], mx.inputs['Scale'])
        nt.links.new(mx.outputs[0], nt.nodes['Principled BSDF'].inputs['Emission Color'])
    uneven(face, (1, 0.54, 0.17), 0.35, 0.6, 1.3)
    for r_, t_ in ((CR, 0.16), (CR * 0.74, 0.05), (CR * 0.94, 0.035)):
        tube([(CX + r_ * math.cos(i * math.tau / 96), CY - 0.12, CZ + r_ * math.sin(i * math.tau / 96)) for i in range(96)], t_, iron, True)
    for i in range(60):
        a = i * math.tau / 60
        big = i % 5 == 0
        r_ = CR * (0.84 if big else 0.9)
        box((0.17 if big else 0.05, 0.08, CR * (0.17 if big else 0.06)), iron, (CX + r_ * math.sin(a), CY - 0.12, CZ + r_ * math.cos(a)), (0, a, 0), 0.01)
    for a, L, wd in ((-0.62, 1.86, 0.16), (0.30, 2.65, 0.11)):
        box((wd, 0.07, L), iron, (CX + math.sin(a) * L * 0.4, CY - 0.25, CZ + math.cos(a) * L * 0.4), (0, a, 0), 0.02)
        me = bpy.data.meshes.new('tip')
        w2 = wd * 1.7
        me.from_pydata([(-w2, 0, 0), (w2, 0, 0), (0, 0, wd * 4.5), (0, 0.05, 0)], [], [(0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0)])
        add(me, 'tip', iron, (CX + math.sin(a) * L * 0.86, CY - 0.27, CZ + math.cos(a) * L * 0.86), (0, a, 0))
    q = lathe('boss', [(0, 0.12), (0.26, 0.08), (0.3, 0)], iron, 48, (CX, CY - 0.28, CZ))
    q.rotation_euler = (math.pi / 2, 0, 0)
    for i in range(57):                               # the ring of stones round it
        a = i * math.tau / 57
        box((0.52, 0.9, 0.44), brick, (CX + (CR + 0.45) * math.cos(a), CY - 0.05, CZ + (CR + 0.45) * math.sin(a)), (0, -a, 0), 0.03)
    for j in range(-10, 26):
        for i in range(-8, 9):
            x_, z_ = i * 0.86 + 0.43 * (j % 2), j * 0.44
            if math.hypot(x_ - CX, z_ - CZ) > CR + 0.3 and abs(x_) < 6.6:
                box((0.84, 0.6, 0.42), brick, (x_, CY + 0.25 + random.uniform(-0.03, 0.03), z_), bev=0.03)
    box((13, 0.3, 24), iron, (0, CY + 0.5, 4), bev=0.01)
    for s in (-1, 1):
        box((1.3, 1.6, 20), brick, (s * 6.7, CY, 4), bev=0.06)
    box((15.4, 2.2, 0.5), brick, (0, CY, 11.1), bev=0.08)

    def roof(x, y, z, half, long, tilt=0.86, turn=0.0):
        """A ridge with slates on both sides; ``z`` is the ridge."""
        root = bpy.data.objects.new('roof', None)
        sc.collection.objects.link(root)
        root.location = (x, y, z)
        root.rotation_euler = (0, 0, turn)
        rows = int(half / math.cos(tilt) / 0.26)
        for s in (-1, 1):
            for r_ in range(rows):
                for c_ in range(int(long / 0.34)):
                    d = 0.12 + r_ * 0.26
                    o = box((0.33, 0.36, 0.035), slate, (-long / 2 + c_ * 0.34 + 0.17 * (r_ % 2), s * d * math.cos(tilt), -d * math.sin(tilt) + 0.02 + random.uniform(-0.008, 0.008)), (-s * (tilt - 0.09), 0, random.uniform(-0.02, 0.02)), 0.006)
                    o.parent = root
        for c_ in range(int(long / 0.5)):
            o = tube([(-long / 2 + c_ * 0.5, 0, 0.04), (-long / 2 + c_ * 0.5 + 0.48, 0, 0.05)], 0.09, slate)
            o.data.use_fill_caps = True
            o.parent = root
        return root
    roof(0.4, 0, 0, 2.6, 17)
    far = mat('always town', (0.01, 0.014, 0.03), 0.8, emit=(0.05, 0.10, 0.24), power=0.35)
    lit = mat('always lit', (1, 0.6, 0.3), 0.5, emit=(1, 0.36, 0.1), power=0.9)
    for i in range(26):
        x_, y_ = -46 + i * 2.0 + random.uniform(-0.8, 0.8), random.uniform(24, 62)
        hw, top = random.uniform(1.4, 3.0), random.uniform(-2, 3.4) + y_ * 0.05
        spire = random.random() < 0.22
        vv = [(-hw, 0, -20), (hw, 0, -20), (hw, 0, top), (0, 0, top + hw * (3.6 if spire else 1.25)), (-hw, 0, top)]
        me = bpy.data.meshes.new('house')
        me.from_pydata(vv + [(x__, 4, z__) for x__, _, z__ in vv], [], [(0, 1, 2, 3, 4), (2, 7, 8, 3), (3, 8, 9, 4), (0, 4, 9, 5), (1, 6, 7, 2)])
        add(me, 'house', far, (x_, y_, 0))
        for _k in range(random.randint(1, 4)):
            box((0.2, 0.05, 0.4), lit, (x_ + random.uniform(-0.6, 0.6) * hw, y_ - 0.05, top - random.uniform(0.6, 4)), bev=0.01)
    moon = mat('always moon', (0.7, 0.8, 1), 0.8, emit=(0.6, 0.76, 1), power=0.75)
    uneven(moon, (0.62, 0.76, 1), 0.8, 0.3, 1.1)
    q = lathe('moon', [(0, 0), (2.1, 0)], moon, 96, (-31.5, 70, 17.5))
    q.rotation_euler = (math.pi / 2, 0, 0)
    coat = mat('coat', (0.02, 0.03, 0.05), 0.75)
    felt = mat('felt', (0.014, 0.014, 0.02), 0.8)
    brass = mat('brass', (0.8, 0.48, 0.16), 0.25, 1)
    man = bpy.data.objects.new('man', None)
    sc.collection.objects.link(man)

    def limb(pts, m):
        o = tube([(x, y, z) for x, y, z, r in pts], 1.0, m)
        for a_, p_ in zip(o.data.splines[0].points, pts, strict=False):
            a_.radius = p_[3]
        o.data.use_fill_caps = True
        o.parent = man
        return o
    for s, fx in ((-1, -0.34), (1, 0.36)):
        limb([(s * 0.07, 0, 0.92, 0.1), (fx * 0.75, 0, 0.5, 0.078), (fx, 0, 0.12, 0.062), (fx, 0, 0.05, 0.07)], felt)
        limb([(fx - 0.04, 0, 0.05, 0.06), (fx + 0.1, 0, 0.045, 0.055), (fx + 0.2, 0, 0.035, 0.03)], felt)
    vv, ff = [], []
    m_ = 64
    for j in range(17):                               # a long coat, open to the wind behind
        t = j / 16
        for i in range(m_):
            a = i * math.tau / m_
            r_ = 0.17 + 0.05 * math.sin(math.pi * t) + 0.20 * max(0, 0.62 - t) ** 1.0
            back = max(0, -math.cos(a)) * max(0, 0.55 - t) ** 1.4 * 1.75
            fold = 0.035 * math.sin(a * 9 + t * 3) * max(0, 0.7 - t)
            hem = 0.06 * math.sin(a * 5) * (1 - t) ** 3
            vv.append((math.cos(a) * (r_ + fold) - back, math.sin(a) * (r_ * 0.72 + fold), 0.42 + 1.0 * t + hem + back * 0.25))
    ff = [(j * m_ + i, j * m_ + (i + 1) % m_, (j + 1) * m_ + (i + 1) % m_, (j + 1) * m_ + i) for j in range(16) for i in range(m_)]
    me = bpy.data.meshes.new('coat')
    me.from_pydata(vv, [], ff)
    add(me, 'coat', coat, smooth=True).parent = man
    limb([(0, 0, 1.36, 0.17), (0.01, 0, 1.46, 0.13), (0.02, 0, 1.52, 0.07), (0.03, 0, 1.58, 0.06)], coat)
    limb([(0.03, 0, 1.58, 0.07), (0.04, 0, 1.66, 0.098), (0.05, 0, 1.74, 0.09), (0.05, 0, 1.8, 0.05)], felt)
    limb([(0.13, 0, 1.68, 0.02), (0.165, 0, 1.665, 0.008)], felt)
    for prof in ([(0.0, 1.755), (0.27, 1.735), (0.29, 1.755), (0.13, 1.79), (0.12, 1.93), (0.095, 1.965), (0, 1.95)],):
        q = lathe('hat', prof, felt, 64, (0.04, 0, 0))
        q.rotation_euler = (0, 0.05, 0)
        q.parent = man
    limb([(0.05, -0.17, 1.38, 0.075), (0.24, -0.22, 1.24, 0.06), (0.46, -0.12, 1.36, 0.045), (0.52, -0.08, 1.4, 0.04)], coat)
    limb([(0.05, 0.17, 1.38, 0.075), (0.36, 0.16, 1.3, 0.06), (0.68, 0.02, 1.44, 0.042), (0.74, -0.02, 1.47, 0.04)], coat)
    limb([(0.22, -0.05, 1.31, 0.045), (0.42, -0.05, 1.38, 0.03), (0.62, -0.05, 1.45, 0.026), (0.98, -0.05, 1.575, 0.026), (1.06, -0.05, 1.60, 0.04), (1.15, -0.05, 1.632, 0.085)], brass)
    man.location = (-0.55, 0, 0.12)
    man.scale = (1.12,) * 3
    ghost = mat('ghost', (0.05, 0.12, 0.2), 0.3, emit=(0.05, 0.42, 1), power=2.6)
    nt = ghost.node_tree                              # brightest at its edge, almost nothing in the middle
    lw, mp = nt.nodes.new('ShaderNodeLayerWeight'), nt.nodes.new('ShaderNodeMapRange')
    lw.inputs[0].default_value = 0.42
    mp.inputs['To Min'].default_value = 0.07
    mp.inputs['To Max'].default_value = 0.95
    nt.links.new(lw.outputs['Facing'], mp.inputs[0])
    nt.links.new(mp.outputs[0], nt.nodes['Principled BSDF'].inputs['Alpha'])
    vv = []
    up = Vector((0.62, 0, 0.78)).normalized()         # a drop of light: a round head, and a tail blown up and back
    ax, ay = Vector((up.z, 0, -up.x)), Vector((0, 1, 0))
    for j in range(61):
        t = j / 60
        r_ = 0.44 * (math.sqrt(max(0, 1 - ((t - 0.27) / 0.27) ** 2)) if t < 0.27 else (1 - (t - 0.27) / 0.73) ** 1.25 * (1 + 0.5 * (t - 0.27)))
        c_ = up * (1.75 * t) + ax * (0.20 * math.sin(t * 5.5) * t)
        for i in range(64):
            a = i * math.tau / 64
            vv.append(tuple(c_ + (ax * math.cos(a) + ay * math.sin(a)) * r_ * (1 + 0.07 * math.sin(a * 5 + t * 9) * t)))
    me = bpy.data.meshes.new('ghost')
    me.from_pydata(vv, [], [(j * 64 + i, j * 64 + (i + 1) % 64, (j + 1) * 64 + (i + 1) % 64, (j + 1) * 64 + i) for j in range(60) for i in range(64)])
    GX, GZ = 1.95, 2.45
    add(me, 'ghost', ghost, (GX, 0.4, GZ), smooth=True).scale = (0.72,) * 3
    own(point((GX - 0.5, -0.5, GZ - 0.3), (0.12, 0.5, 1), 26, 0.3)).visible_glossy = False
    q = own(area((0, CY - 1.2, CZ), (0, 0, 0.4), 6, (1, 0.6, 0.25), 900))
    q.visible_camera = q.visible_glossy = False
    area((-12, -4, 14), (0, 2, 1), 2.5, (0.45, 0.62, 1), 2900)
    camera((-1.7, -9.4, 1.5), (0.35, 0.5, 2.35), 38, (-0.55, 0, 1.4), 2.0, (-0.24, 0.0))
elif which == 'hex_pulse':
    # the Lacquer Hall from close to its floor: the craft, on its way to the only gap in the ring that comes in
    world((0.03, 0.012, 0.05), 0.05)
    black = mat('black', (0.003, 0.0015, 0.006), 0.07, 0.0, coat=1)
    lacquer = mat('lacquer', (0.022, 0.003, 0.05), 0.24, 0.0, coat=1)
    wall = mat('wall', (0.2, 0.0006, 0.022), 0.16, 0.0, coat=1, emit=(1, 0.004, 0.08), power=0.05)
    pink = mat('pink', (1, 0.1, 0.35), 0.4, emit=(1, 0.02, 0.17), power=3.2)
    thin = mat('thin', (1, 0.1, 0.35), 0.4, emit=(1, 0.02, 0.16), power=0.5)
    core = mat('core', (1, 0.5, 0.7), 0.3, emit=(1, 0.42, 0.62), power=13)
    white = mat('white', (0.92, 0.93, 0.96), 0.2, coat=1)
    flame = mat('flame', (1, 0.1, 0.35), 0.4, emit=(1, 0.12, 0.35), power=14)
    TURN = 0.16

    def side(r, i, z, wd, high, m, bev=0.02):
        """One side of a hexagon whose sides are ``r`` out, standing on ``z``."""
        a = i * math.tau / 6 + TURN
        box((wd, 2 * (r + wd / 2) * math.tan(math.pi / 6), high), m, (r * math.cos(a), r * math.sin(a), z + high / 2), (0, 0, a), bev)

    def ring(r, gaps, wd=0.42, high=0.5):
        for i in range(6):
            if i not in gaps:
                side(r, i, 0.0, wd, high, wall, 0.03)
                side(r - wd / 2 + 0.07, i, high - 0.014, 0.022, 0.03, pink, 0.004)
    for i in range(6):
        for k in range(7):                                   # the steps of the hall, each with its line of light
            side(6.5 + 1.15 * k, i, -0.4, 1.12, 0.62 + 0.46 * k, lacquer, 0.03)
            side(5.965 + 1.15 * k, i, 0.2 + 0.46 * k, 0.022, 0.022, pink, 0.004)
        for r in (1.7, 3.5, 5.2):
            side(r, i, 0.002, 0.014, 0.006, thin, 0.001)
        side(0.62, i, 0.0, 0.028, 0.04, pink, 0.006)
    box((40, 40, 0.1), black, (0, 0, -0.05), bev=0.001)
    ring(2.35, (4,))
    ring(4.7, (1, 2))
    hx = [(0.27 * math.cos(i * math.tau / 6 + TURN), 0.27 * math.sin(i * math.tau / 6 + TURN)) for i in range(6)]
    me = bpy.data.meshes.new('h')
    me.from_pydata([(x, y, 0.12) for x, y in hx] + [(x, y, 0.5) for x, y in hx], [], [(5, 4, 3, 2, 1, 0), (6, 7, 8, 9, 10, 11)] + [(i, (i + 1) % 6, (i + 1) % 6 + 6, i + 6) for i in range(6)])
    bevel(add(me, 'h', core), 0.03)
    a = 4 * math.tau / 6 + TURN - 0.3
    P, d = Vector((1.5 * math.cos(a), 1.5 * math.sin(a), 0.32)), Vector((math.cos(a + 0.2), math.sin(a + 0.2), 0))
    n, up = Vector((-d.y, d.x, 0)), Vector((0, 0, 1))
    T = [P + d * 0.62, P - d * 0.38 + n * 0.4, P - d * 0.06 + up * 0.17, P - d * 0.38 - n * 0.4, P - d * 0.06 - up * 0.07]
    me = bpy.data.meshes.new('ship')
    me.from_pydata([tuple(t) for t in T], [], [(0, 1, 2), (0, 2, 3), (0, 4, 1), (0, 3, 4), (1, 4, 3, 2)])
    bevel(add(me, 'ship', white), 0.012)
    box((0.1, 0.16, 0.05), flame, tuple(P - d * 0.14 + up * 0.02), (0, 0, math.atan2(d.y, d.x)), 0.02)
    point((0, 0, 1.0), (1, 0.08, 0.32), 90, 0.3)
    area((-7, -7, 7), (0, 0, 0), 3.0, (0.45, 0.5, 1), 170)
    area((8, 6, 8), (0, 0, 0), 2.5, (0.6, 0.4, 1), 260)
    area(tuple(P + Vector((-1.2, 1.6, 2.2))), tuple(P), 0.5, (0.9, 0.93, 1), 75)
    for o in bpy.data.objects:                               # no lamp is seen in the lacquer, only what glows
        if o.type == 'LIGHT':
            o.visible_glossy = False
    camera((-1.5, -5.0, 4.5), (0.0, -0.45, 0.1), 28, tuple(P), 1.8, (-0.2, 0))
elif which == 'flutter':
    # a blue night in the drowned colonnade: the moth between two lamps, its own lantern on the marble, the moon behind the arches
    shapes = np.load(f'{out}/flutter.npz')
    dusk((0.05, 0.11, 0.27), (0.004, 0.011, 0.05), 0.5, 0.45)

    def up(p):
        return np.stack([p[:, 0], -p[:, 2], p[:, 1]], axis=1)

    def shape(name, m, loc=(0, 0, 0), turn=0.0, size=1.0, smooth=True, place=None):
        """A shape of the game: metres, and there y is up."""
        key = name + str(m.name)
        me = bpy.data.meshes.get(key)
        if me is None:
            me = bpy.data.meshes.new(key)
            me.from_pydata(up(shapes[name + '.p']).tolist(), [], shapes[name + '.i'].reshape(-1, 3).tolist())
            uv = me.uv_layers.new()
            uv.data.foreach_set('uv', shapes[name + '.u'][shapes[name + '.i']].reshape(-1))
            me.materials.append(m)
            if smooth:
                me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
        o = bpy.data.objects.new(name, me)
        sc.collection.objects.link(o)
        o.location = (loc[0], -loc[2], loc[1])
        o.rotation_euler = (0, 0, turn)
        o.scale = (size,) * 3
        if place is not None:
            o.matrix_world = place
        return o

    def picture(m, name, socket, strength=None, space='sRGB'):
        a = shapes[name].astype(np.float32) / 255
        im = bpy.data.images.new(name, a.shape[1], a.shape[0], float_buffer=False)
        im.colorspace_settings.name = space
        im.pixels.foreach_set(a.reshape(-1))
        im.pack()
        t = m.node_tree.nodes.new('ShaderNodeTexImage')
        t.image = im
        m.node_tree.links.new(t.outputs[0], m.node_tree.nodes['Principled BSDF'].inputs[socket])
        if strength is not None:
            m.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = strength

    def leafy(m, k):
        """Light comes through it."""
        nt = m.node_tree
        b, t, x = nt.nodes['Principled BSDF'], nt.nodes.new('ShaderNodeBsdfTranslucent'), nt.nodes.new('ShaderNodeMixShader')
        x.inputs[0].default_value = k
        c = b.inputs['Base Color']
        if c.is_linked:
            nt.links.new(c.links[0].from_socket, t.inputs[0])
        else:
            t.inputs[0].default_value = c.default_value
        o = nt.nodes['Material Output']
        nt.links.new(b.outputs[0], x.inputs[1])
        nt.links.new(t.outputs[0], x.inputs[2])
        nt.links.new(x.outputs[0], o.inputs['Surface'])
        return m
    marble = mat('marble', rough=0.62, bump=(9, 0.35, 0.03), vary=(2.2, (0.30, 0.285, 0.265), (0.62, 0.60, 0.565)))
    old = mat('old', rough=0.85, bump=(6, 0.6, 0.05), vary=(1.4, (0.16, 0.16, 0.165), (0.36, 0.355, 0.35)))
    bronze = mat('bronze', (0.55, 0.27, 0.10), 0.3, 1.0, bump=(30, 0.15, 0.01))
    lamp = mat('lamp', (0.9, 0.6, 0.35), 0.4, emit=(1, 0.36, 0.085), power=3.4)
    ivy = leafy(mat('ivy', (0.035, 0.085, 0.025), 0.55), 0.35)
    tree = mat('tree', (0.014, 0.034, 0.026), 0.85)
    bark = mat('bark', (0.05, 0.035, 0.025), 0.9)
    reed = leafy(mat('reed', (0.10, 0.13, 0.045), 0.6), 0.4)
    pad = mat('pad', (0.03, 0.075, 0.028), 0.35)
    petal = leafy(mat('petal', (0.85, 0.55, 0.62), 0.45), 0.5)
    hill = mat('hill', (0.02, 0.035, 0.06), 1.0)
    water = mat('water', (0.002, 0.006, 0.012), 0.04, 0.0, ior=1.33, bump=(2.2, 0.16, 0.05))
    water.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value = 1.0
    box((400, 400, 0.02), water, (0, 150, -0.01), bev=0.001)

    def gate(x, top, low, k, z=0.0):
        for y, flip in ((low, 0), (top, 1)):
            q = Matrix.Translation((x, -z, y)) @ Matrix.Rotation(math.pi * flip, 4, 'Y') @ Matrix.Rotation(k * 1.3, 4, 'Z')
            for name, m in ((f'shaft{k % 3}', marble), ('stone', marble), ('bronze', bronze), ('glass', lamp)):
                shape(name, m, place=q, smooth=name != 'stone' and name[:5] != 'shaft')
            own(point((x, -z, y + (-0.32 if flip else 0.32)), (1, 0.46, 0.15), 62, 0.16))
    gate(0.55, 5.75, 2.42, 0)
    gate(3.55, 4.35, 1.75, 1)
    gate(-3.9, 5.5, 1.35, 2, -3.4)
    gate(-9.6, 4.9, 1.7, 1, -5.0)
    for i, k in enumerate((0, 1, 0, 2, 3, 0, 1, 0, 1)):
        shape(f'bay{k}', old, (-21.5 + 4.4 * i, 0, -11.5), smooth=False)
        if k < 2:
            shape(f'ivy{1 + i % 2}', ivy, (-19.6 + 4.4 * i, 5.55, -11.43), size=1.2, smooth=False)
    for i, (x, z, s) in enumerate(((-13, -22, 1.2), (-9.5, -25, 1.0), (-1.4, -21, 1.15), (0.2, -24, 0.85), (8.5, -22, 1.2), (12, -26, 1.1))):
        shape(f'leaf{i % 2}', tree, (x, -0.3, z), i * 1.7, s, False)
        shape(f'trunk{i % 2}', bark, (x, -0.3, z), i * 1.7, s)
    for i, k in enumerate((-1, 0, 1)):
        shape('hills', hill, (k * 250, -1.5 * abs(k), -120 - 6 * i))
    for i in range(130):
        x, z = random.choice(((-6.6, -4.2), (-0.9, -6.0), (2.3, -3.0), (5.2, -4.0), (-9.5, -4.5), (7.6, -2.6)))
        shape(f'reed{i % 2}', reed, (x + random.gauss(0, 0.6), -0.05, z + random.gauss(0, 0.45)), random.random() * 6, random.uniform(0.7, 1.25), False)
    for i in range(120):
        x, z = random.uniform(-10, 9), random.uniform(-8, 2.6)
        lathe('pad', [(0.0, 0.012), (0.93, 0.012), (1.0, 0.03)], pad, 28, (x, -z, random.uniform(0.0, 0.006))).scale = (random.uniform(0.16, 0.36),) * 2 + (0.3,)
        if i % 6 == 0:
            shape('bloom', petal, (x + 0.1, 0.03, z), i, random.uniform(0.35, 0.5))
    for i in range(14):
        shape('rock', old, (random.uniform(-10, 9), -0.05, random.uniform(-9, -3)), i, random.uniform(0.35, 0.8), False)
    # the moth
    silk = {k: mat(f'silk{k}', rough=0.55) for k in ('front', 'back')}
    for k, m in silk.items():
        picture(m, f'{k}.colour', 'Base Color')
        picture(m, f'{k}.light', 'Emission Color', 1.5)
        leafy(m, 0.45)
    belly = mat('belly', rough=0.35, coat=0.4)
    picture(belly, 'belly.colour', 'Base Color')
    picture(belly, 'belly.light', 'Emission Color', 9.0)
    fur = leafy(mat('fur', (0.90, 0.70, 0.46), 0.8, emit=(1, 0.42, 0.14), power=0.10), 0.45)
    P = Vector((-0.55, 0.0, 3.36))
    P.y = -1.15
    body = Matrix.Translation(P) @ Matrix.Rotation(-0.62, 4, 'Z') @ Matrix.Rotation(-0.30, 4, 'Y') @ Matrix.Rotation(0.20, 4, 'X') @ Matrix.Scale(1.8, 4)
    for k in range(3):                                       # a thicker coat than the game needs
        shape('fur', fur, place=body @ Matrix.Translation((0.02, 0, 0.005)) @ Matrix.Rotation(k * 0.9, 4, 'X') @ Matrix.Scale(1 - 0.04 * k, 4) @ Matrix.Translation((-0.02, 0, -0.005)), smooth=False)
    shape('core', mat('core', (0.6, 0.36, 0.2), 0.9), place=body)
    shape('belly', belly, place=body)
    shape('eyes', mat('eyes', (0.01, 0.003, 0.003), 0.05, coat=1), place=body)
    shape('dark', mat('dark', (0.10, 0.03, 0.018), 0.6), place=body)
    for front in (True, False):
        for s in (-1, 1):
            a = math.radians(62) * (1.0 if front else 0.80) - (0.0 if front else 0.06)
            turn = Matrix.Translation((0.03 if front else -0.03, -s * 0.035, 0.045)) @ Matrix.Rotation(-s * a, 4, 'X') @ Matrix.Rotation(s * (0.10 if front else -0.05), 4, 'Z') @ Matrix.Scale(1.25, 4)
            shape(f"{'front' if front else 'back'}{'L' if s < 0 else 'R'}", silk['front' if front else 'back'], place=body @ turn)
    tail = body @ Vector((-0.2, 0, -0.16))
    own(point(tuple(tail), (1, 0.50, 0.18), 48, 0.1))
    spark = mat('spark', (1, 0.8, 0.5), 0.4, emit=(1, 0.55, 0.18), power=26)
    for i in range(9):                                       # the sparks it is on its way to, and scales in its light
        q = lathe('s', [(0.024 * math.sin(j * math.pi / 10), -0.024 * math.cos(j * math.pi / 10)) for j in range(11)], spark, 20, (1.35 + 0.42 * i, 0.4, 3.75 + 0.35 * math.sin(i * 0.7)))
    for _i in range(46):
        lathe('s', [(0.0, -0.004), (0.004, 0.0), (0.0, 0.004)], spark, 6, tuple(P + Vector((-0.3 - abs(random.gauss(0, 0.55)), random.gauss(0, 0.3), -0.25 - abs(random.gauss(0, 0.35)))))).scale = (random.uniform(0.4, 1.5),) * 3
    M = Vector((7.5, 150, 38))
    moon = mat('always moon', (0, 0, 0), 1, emit=(1, 1, 1))
    picture(moon, 'moon.light', 'Emission Color', 1.7)
    me = bpy.data.meshes.new('moon')
    rim = [(math.cos(i * math.tau / 96), math.sin(i * math.tau / 96)) for i in range(96)]
    me.from_pydata([(x, 0, z) for x, z in rim], [], [tuple(range(96))])
    me.uv_layers.new().data.foreach_set('uv', [k for x, z in rim for k in (0.5 + 0.485 * x, 0.5 - 0.485 * z)])
    o = add(me, 'moon', moon, tuple(M))
    o.scale = (9.5,) * 3
    a = area(tuple(M * 0.42), (0, 0, 2.5), 5.0, (0.45, 0.62, 1), 34000)          # its light, from behind: on the rims and on the water
    a.visible_camera = False
    area((-8, -9, 9), (0, 0, 3), 5.0, (0.36, 0.50, 1), 330)
    mist = bpy.data.materials.new('mist')
    mist.use_nodes = True
    nt = mist.node_tree
    v = nt.nodes.new('ShaderNodeVolumePrincipled')
    v.inputs['Density'].default_value = 0.0032
    v.inputs['Color'].default_value = (0.72, 0.82, 1, 1)
    v.inputs['Anisotropy'].default_value = 0.45
    nt.links.new(v.outputs[0], nt.nodes['Material Output'].inputs['Volume'])
    nt.nodes.remove(nt.nodes['Principled BSDF'])
    box((120, 60, 9), mist, (0, 24, 4.6), bev=0.001)
    cy.volume_bounces = 1
    camera((-1.9, -7.9, 2.35), (-1.55, 0, 3.02), 34, tuple(P), 1.8, (0.0, 0))

elif which == 'gem_cascade':
    # dusk in the courtyard: along the wall of stones, a lamp lit beside it, and the prism lifted out of its seat
    shapes = np.load(f'{out}/gem_cascade.npz')
    dusk((0.10, 0.13, 0.26), (0.02, 0.04, 0.12), 0.55, 0.5)

    def shape(name, m, loc=(0, 0, 0), size=1.0, turn=0.0, tip=0.0):
        """A shape of the game, in the wall's own metres: x along it, y up it, z out of it."""
        key = name + m.name
        me = bpy.data.meshes.get(key)
        if me is None:
            p = shapes[name + '.p']
            me = bpy.data.meshes.new(key)
            me.from_pydata(np.stack([p[:, 0], -p[:, 2], p[:, 1]], axis=1).tolist(), [], shapes[name + '.i'].reshape(-1, 3).tolist())
            me.materials.append(m)
        o = bpy.data.objects.new(name, me)
        sc.collection.objects.link(o)
        o.location = (loc[0], -loc[2], loc[1])
        o.scale = (size,) * 3
        o.rotation_euler = (tip, turn, 0)
        return o

    def jewel(name, colour, ior):
        """Clear stone. Light that only passes through is tinted and let by, or its seat would lie in the dark."""
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.remove(nt.nodes['Principled BSDF'])
        g, t, x, path = (nt.nodes.new(k) for k in ('ShaderNodeBsdfGlass', 'ShaderNodeBsdfTransparent', 'ShaderNodeMixShader', 'ShaderNodeLightPath'))
        g.inputs['Color'].default_value = t.inputs[0].default_value = (*colour, 1)
        g.inputs['Roughness'].default_value, g.inputs['IOR'].default_value = 0.0, ior
        nt.links.new(path.outputs['Is Shadow Ray'], x.inputs[0])
        nt.links.new(g.outputs[0], x.inputs[1])
        nt.links.new(t.outputs[0], x.inputs[2])
        nt.links.new(x.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
        return m

    CELL, N = 0.25, 8
    tint = [np.maximum(np.array(c), 0.02) ** 0.62 for c in shapes['colours']]
    stones = [jewel(f'stone{k}', c, 1.77) for k, c in enumerate(tint)] + [jewel('prism', (0.97, 0.98, 1.0), 2.2)]
    wet = mat('wet', (0.030, 0.036, 0.046), 0.10, coat=0.6, bump=(34, 0.10, 0.004))
    foil = mat('foil', (0.80, 0.80, 0.82), 0.34, 1.0)
    marble = mat('marble', rough=0.30, coat=0.25, bump=(20, 0.10, 0.004), vary=(3.0, (0.46, 0.42, 0.37), (0.76, 0.72, 0.65)))
    gold = mat('gold', (0.86, 0.56, 0.20), 0.24, 1.0)
    honey = mat('honey', rough=0.75, bump=(16, 0.5, 0.012), vary=(2.4, (0.24, 0.17, 0.11), (0.46, 0.35, 0.25)))
    grey = mat('grey', rough=0.7, bump=(16, 0.5, 0.012), vary=(2.4, (0.055, 0.045, 0.045), (0.12, 0.10, 0.10)))
    lit = mat('lit', (1, 0.8, 0.55), 0.3, emit=(1, 0.52, 0.19), power=9.0)
    pipe = mat('pipe', (0.9, 0.97, 1.0), 0.02, trans=1.0)
    pool = mat('pool', (0.02, 0.35, 0.42), 0.1, emit=(0.05, 0.62, 0.75), power=0.10)
    dew = mat('dew', (1, 1, 1), 0.0, trans=1.0, ior=1.33)
    for name, m in {'frame.marble': marble, 'frame.basalt': wet, 'frame.gold': gold, 'spout.gold': gold, 'spout.marble': marble, 'foot.marble': marble, 'foot.basalt': wet, 'front.light': honey, 'front.dark': grey}.items():
        shape(name, m, (0, 0, -0.35) if name.startswith('front') else (0, 0, 0))
    box((3.0, 0.05, 6), grey, (0, 0.45, 2.0), bev=0.001)
    shape('gauge.gold', gold, (-1.32, 0, 0.02))
    shape('gauge.glass', pipe, (-1.32, 0, 0.02))
    shape('gauge.water', pool, (-1.32, 0, 0.02)).scale = (1, 1, 1.36)
    LIFT = (4, 3)                                    # the prism's column and row, counted from the foot
    grid = {}
    for r in range(N):
        for c in range(N):
            free = [k for k in range(6) if not (grid.get((c - 1, r)) == k == grid.get((c - 2, r))) and not (grid.get((c, r - 1)) == k == grid.get((c, r - 2)))]
            k = grid[c, r] = random.choice(free)
            x, y = (c + 0.5) * CELL - 1, (r + 0.5) * CELL
            shape('seat', wet, (x, y, 0))
            if (c, r) == LIFT:
                shape('stone6', stones[6], (x, y, 0.20), 0.118, 0.52, -0.10)
            else:
                shape(f'stone{k}', stones[k], (x, y, 0.050), 0.105)
                lathe('foil', [(0.0, 0.0), (0.052, 0.0)], foil, 24, (x, 0.012, y)).rotation_euler = (math.pi / 2, 0, 0)
    for x, y in shapes['studs']:
        me = bpy.data.meshes.new('stud')
        a = 0.028
        me.from_pydata([(a, 0, 0), (0, 0, a), (-a, 0, 0), (0, 0, -a), (0, -0.016, 0)], [], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)])
        add(me, 'stud', gold, (x, 0, y))
    drop = None
    for i in range(46):                              # threads of it that run down between the stones
        x, y = random.uniform(-1, 1), random.uniform(0.9, 2.0)
        k = random.uniform(0.5, 1.2)
        tube([(x + 0.007 * math.sin(j * 1.3 + i), -0.001, y - k * j / 14) for j in range(15)], random.uniform(0.0018, 0.0040), dew)
    for i in range(900):                             # water: beads on the stone, and some of it in the air
        air = i > 700
        x, y, z = random.uniform(-1, 1), random.uniform(0, 2.0), random.uniform(0.10, 0.34) if air else 0.002
        s = random.uniform(0.0020, 0.0046) if air else random.uniform(0.0028, 0.0085)
        if drop is None:
            drop = lathe('dew', [(math.sin(j * math.pi / 12), -math.cos(j * math.pi / 12)) for j in range(13)], dew, 20).data
            bpy.data.objects.remove(bpy.data.objects['dew'])
        o = bpy.data.objects.new('dew', drop)
        sc.collection.objects.link(o)
        o.location, o.scale = (x, -z, y), (s, s * (1.0 if air else 0.6), s * (random.uniform(1.2, 3.2) if air else 1.25))
    L = (-1.30, 1.50, 0.40)
    shape('lamp.gold', gold, L, 1.25)
    shape('lamp.glass', lit, L, 1.25)
    own(point((L[0], -L[2], L[1] - 0.09), (1, 0.50, 0.18), 26, 0.09)).visible_camera = False
    a = own(area((-0.9, -1.5, 2.5), (0.3, 0, 1.0), 0.5, (1, 0.62, 0.30), 62))      # another one like it, above the picture
    a.visible_camera = False
    a = area((2.0, -2.4, 2.2), (0.2, 0, 1.0), 1.6, (0.55, 0.70, 1), 30)
    a.visible_camera = False
    x, y = (LIFT[0] + 0.5) * CELL - 1, (LIFT[1] + 0.5) * CELL
    camera((0.98, -1.06, 0.90), (-0.20, 0, 1.00), 28, (x, -0.22, y), 3.2)

elif which == 'four_up':
    # morning on the potter's bench: the sun comes through the frame and lays the board on the table in circles of light
    shapes = np.load(f'{out}/four_up.npz')
    world((0.62, 0.70, 0.80), 0.11)

    def skin(name, coat=0.0, bumps=1.0):
        """A material with the game's own pictures."""
        m = mat(name, coat=coat)
        nt = m.node_tree
        b = nt.nodes['Principled BSDF']
        for part, space in (('colour', 'sRGB'), ('surface', 'Non-Color'), ('bumps', 'Non-Color')):
            a = shapes[f'{name}.{part}'].astype(np.float32) / 255
            a = a if a.shape[2] == 4 else np.dstack([a, np.ones(a.shape[:2], np.float32)])
            im = bpy.data.images.new(name + part, a.shape[1], a.shape[0])
            im.colorspace_settings.name = space
            im.pixels.foreach_set(a.reshape(-1))
            im.pack()
            t = nt.nodes.new('ShaderNodeTexImage')
            t.image = im
            if part == 'colour':
                nt.links.new(t.outputs[0], b.inputs['Base Color'])
            elif part == 'surface':
                s = nt.nodes.new('ShaderNodeSeparateColor')
                nt.links.new(t.outputs[0], s.inputs[0])
                nt.links.new(s.outputs['Green'], b.inputs['Roughness'])
            else:
                n = nt.nodes.new('ShaderNodeNormalMap')
                n.inputs['Strength'].default_value = bumps
                nt.links.new(t.outputs[0], n.inputs['Color'])
                nt.links.new(n.outputs[0], b.inputs['Normal'])
        b.inputs['Coat Roughness'].default_value = 0.05
        return m

    def shape(name, m, place=None):
        """A shape of the game, in its own metres: x across, y up, z towards the player."""
        key = name + m.name
        me = bpy.data.meshes.get(key)
        if me is None:
            p = shapes[name + '.p']
            me = bpy.data.meshes.new(key)
            me.from_pydata(np.stack([p[:, 0], -p[:, 2], p[:, 1]], axis=1).tolist(), [], shapes[name + '.i'].reshape(-1, 3).tolist())
            uv = me.uv_layers.new()
            uv.data.foreach_set('uv', shapes[name + '.u'][shapes[name + '.i'].reshape(-1)].reshape(-1))
            me.materials.append(m)
            me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
            b = bmesh.new()                                # one normal where the parts meet, or the middle of a disc shines like a ring
            b.from_mesh(me)
            bmesh.ops.remove_doubles(b, verts=b.verts, dist=1e-6)
            b.to_mesh(me)
            b.free()
            me.set_sharp_from_angle(angle=math.radians(40))
        o = bpy.data.objects.new(name, me)
        sc.collection.objects.link(o)
        if place is not None:
            o.matrix_world = place
        return o

    glazes = [skin('glaze0', 1.0), skin('glaze1', 1.0)]
    clay = mat('clay', (0.52, 0.27, 0.155), 0.82, bump=(90, 0.25, 0.002))

    def disc(player, x, y, z, turn=0.0, tip=0.0, yaw=0.0):
        """``tip``: how far it leans back (a quarter turn: it lies)."""
        at = Matrix.Translation((x, -z, y)) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Rotation(-tip, 4, 'X') @ Matrix.Rotation(turn, 4, 'Y')
        shape('glaze', glazes[player], at)
        shape('clay', clay, at)

    for name, m in (('ash', skin('ash', 0.15)), ('oak', skin('oak')), ('table', skin('beech', 0.12))):
        shape(name, m)
    shape('slat', bpy.data.materials['oak'])
    CELL, FLOOR, THICK = 0.1, 0.2, 0.028
    board = ((), (1,), (0, 1, 0), (0, 0, 1, 1), (1, 0, 1), (1, 0), (0,))       # from the left, each from the lowest
    for c, column in enumerate(board):
        for r, player in enumerate(column):
            disc(player, (c - 3) * CELL, FLOOR + r * CELL, 0.0, random.uniform(-0.5, 0.5))
    disc(0, 1 * CELL, FLOOR + 6.0 * CELL, 0.0, 0.16)                  # on its way down
    for i, (p, x, z) in enumerate(((1, 0.30, 0.36), (1, 0.30, 0.36), (1, 0.303, 0.357), (0, 0.13, 0.50))):      # and some that wait
        disc(p, x, THICK * ((i if i < 3 else 0) + 0.5), z, 0.4 * i + 0.3, math.pi / 2)
    wall = mat('wall', rough=0.9, bump=(4, 0.3, 0.02), vary=(1.2, (0.40, 0.31, 0.23), (0.54, 0.44, 0.33)))
    wood = mat('wood', (0.17, 0.085, 0.040), 0.6)
    box((16, 0.1, 5.4), wall, (0, 3.3, -0.1), bev=0.001)           # (the sun comes in over it)
    box((7.0, 0.62, 0.06), wood, (1.0, 2.95, -0.03))
    for y in (0.62, 1.12):
        box((7.0, 0.30, 0.04), wood, (1.0, 3.10, y))
    pots = [mat('celadon', (0.20, 0.34, 0.25), 0.25, coat=0.8), mat('white', (0.72, 0.68, 0.60), 0.35, coat=0.6), mat('slate', (0.045, 0.075, 0.12), 0.3, coat=0.8), mat('bisque', (0.55, 0.27, 0.15), 0.85)]
    for y in (0.0, 0.64, 1.14):
        x = -2.4
        while x < 4.2:
            shape(random.choice(('jar', 'bottle', 'bowl', 'pitcher')), random.choice(pots), Matrix.Translation((x, 3.05, y)) @ Matrix.Scale(random.uniform(0.9, 1.35), 4))
            x += random.uniform(0.30, 0.52)
    rays = bpy.data.lights.new('sun', 'SUN')
    rays.energy, rays.color, rays.angle = 11.0, (1, 0.77, 0.50), math.radians(0.9)
    sun = own(bpy.data.objects.new('sun', rays))
    sc.collection.objects.link(sun)
    sun.rotation_euler = (Vector((0, 0, 0)) - Vector((0.40, 1.0, 1.30))).to_track_quat('-Z', 'Y').to_euler()
    for a in (area((-1.6, -2.2, 2.2), (0, 0, 0.45), 1.6, (0.84, 0.90, 1), 50), area((2.4, -1.4, 1.2), (0.1, 0, 0.4), 0.9, (1, 0.86, 0.70), 14), area((1.6, 1.5, 2.3), (0.9, 3.2, 0.7), 1.0, (1, 0.74, 0.48), 62)):
        a.visible_camera = False
    camera((-0.58, -1.66, 0.74), (-0.30, 0, 0.385), 25.5, (0.0, -0.02, 0.40), 1.1)

elif which == 'serpent':
    # the last sun in the Palm House: somebody has come out from under the leaves, over the edge, and found a strawberry
    shapes = np.load(f'{out}/serpent.npz')
    dusk((1.0, 0.62, 0.34), (0.20, 0.34, 0.52), 0.20, 0.55)

    def skin(name, coat=0.0, bumps=1.0, leaf=False, metal=True):
        """A material with the game's own pictures."""
        m = mat(name, coat=coat)
        nt = m.node_tree
        b = nt.nodes['Principled BSDF']
        for part, space in (('colour', 'sRGB'), ('surface', 'Non-Color'), ('bumps', 'Non-Color')):
            if f'{name}.{part}' not in shapes:
                continue
            a = shapes[f'{name}.{part}'].astype(np.float32) / 255
            im = bpy.data.images.new(name + part, a.shape[1], a.shape[0], alpha=True)
            im.colorspace_settings.name = space
            im.alpha_mode = 'CHANNEL_PACKED'
            im.pixels.foreach_set(a.reshape(-1))
            im.pack()
            t = nt.nodes.new('ShaderNodeTexImage')
            t.image = im
            if part == 'colour':
                nt.links.new(t.outputs[0], b.inputs['Base Color'])
                if leaf:                                   # the sun shines through it, and round it there is nothing
                    nt.links.new(t.outputs['Alpha'], b.inputs['Alpha'])
                    through, both = nt.nodes.new('ShaderNodeBsdfTranslucent'), nt.nodes.new('ShaderNodeMixShader')
                    clear, cut = nt.nodes.new('ShaderNodeBsdfTransparent'), nt.nodes.new('ShaderNodeMixShader')
                    warm = nt.nodes.new('ShaderNodeHueSaturation')
                    warm.inputs['Hue'].default_value, warm.inputs['Saturation'].default_value, warm.inputs['Value'].default_value = 0.47, 1.15, 1.5
                    nt.links.new(t.outputs[0], warm.inputs['Color'])
                    nt.links.new(warm.outputs[0], through.inputs['Color'])
                    nt.links.new(t.outputs['Alpha'], cut.inputs[0])
                    nt.links.new(clear.outputs[0], cut.inputs[1])
                    nt.links.new(through.outputs[0], cut.inputs[2])
                    both.inputs[0].default_value = 0.42
                    nt.links.new(b.outputs[0], both.inputs[1])
                    nt.links.new(cut.outputs[0], both.inputs[2])
                    nt.links.new(both.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
            elif part == 'surface':
                s = nt.nodes.new('ShaderNodeSeparateColor')
                nt.links.new(t.outputs[0], s.inputs[0])
                nt.links.new(s.outputs['Green'], b.inputs['Roughness'])
                if metal:
                    nt.links.new(s.outputs['Blue'], b.inputs['Metallic'])
            else:
                n = nt.nodes.new('ShaderNodeNormalMap')
                n.inputs['Strength'].default_value = bumps
                nt.links.new(t.outputs[0], n.inputs['Color'])
                nt.links.new(n.outputs[0], b.inputs['Normal'])
        b.inputs['Coat Roughness'].default_value = 0.10
        return m

    def shape(name, m, place=None, smoother=0):
        """A shape of the game, in its own metres: x across, y up, z towards the player."""
        me = bpy.data.meshes.get(name)
        if me is None:
            p, n, idx = (shapes[f'{name}/{k}'] for k in 'pni')
            me = bpy.data.meshes.new(name)
            me.from_pydata(np.stack([p[:, 0], -p[:, 2], p[:, 1]], axis=1).tolist(), [], idx.reshape(-1, 3).tolist())
            uv = me.uv_layers.new()
            uv.data.foreach_set('uv', shapes[f'{name}/u'][idx.reshape(-1)].reshape(-1))
            me.materials.append(m)
            me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
            me.normals_split_custom_set_from_vertices(np.stack([n[:, 0], -n[:, 2], n[:, 1]], axis=1).tolist())
        o = bpy.data.objects.new(name, me)
        sc.collection.objects.link(o)
        if place is not None:
            o.matrix_world = place
        return o

    def put(x, y, z, turn=0.0, size=1.0):
        return Matrix.Translation((x, -z, y)) @ Matrix.Rotation(turn, 4, 'Z') @ Matrix.Scale(size, 4)

    green = {k: skin(k, 0.15, leaf=True) for k in ('monstera', 'banana', 'fern', 'striped', 'blade', 'petal')}
    green |= {'stalk': mat('stalk', (0.07, 0.16, 0.03), 0.5), 'stamen': mat('stamen', (0.9, 0.6, 0.06), 0.5)}
    scales, face = skin('scales', 0.30, 0.9), skin('face', 0.35, 0.9)
    for m in (scales, face):                               # they shimmer
        b = m.node_tree.nodes['Principled BSDF']
        b.inputs['Thin Film Thickness'].default_value, b.inputs['Thin Film IOR'].default_value = 420, 1.5
    shape('scales', scales)
    shape('face', face)
    shape('iris', skin('iris', 1.0))
    bpy.data.materials['iris'].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.10
    shape('gum', mat('gum', (0.42, 0.05, 0.09), 0.3))
    shape('fork', mat('fork', (0.60, 0.014, 0.05), 0.35))
    shape('floor', skin('floor', 0.10))
    shape('kerb', skin('kerb'))
    shape('soil', skin('soil'))
    shape('strawberry', skin('strawberry', 0.6))
    shape('stalk', green['stalk'])
    shape('fruit.leaf', green['striped'])

    def plant(kind, k, place):
        for key in [f[:-2] for f in shapes.files if f.startswith(f'{kind}{k}.') and f.endswith('/p')]:
            shape(key, green[key.split('.')[1]], place)
    dice = random.Random(12)
    for kind, count, near, far, low, high in (('striped', 46, 2.56, 3.2, 0.7, 1.0), ('fern', 30, 2.7, 3.8, 0.8, 1.2), ('monstera', 26, 2.9, 4.6, 0.9, 1.3), ('banana', 15, 3.4, 5.4, 1.0, 1.5)):
        for i in range(count):
            x, z = -3.6 + 7.2 * (i + dice.random()) / count, -dice.uniform(near, far)
            if kind in ('striped', 'fern') and 0.25 < x < 1.05 and z > -2.95:       # (somebody has just come this way)
                continue
            plant(kind, i % 3, put(x, 0.03, z, dice.uniform(0, 6.3), dice.uniform(low, high)))
    for x, y, z in ((1.12, 0.33, -2.62), (-0.52, 0.30, -2.66), (1.52, 0.36, -2.70), (-1.25, 0.34, -2.74), (1.90, 0.30, -2.62)):
        for part in ('petal', 'stamen'):
            if f'flower.{part}/p' in shapes:
                shape(f'flower.{part}', green[part], put(x, y, z, dice.uniform(0, 6.3), dice.uniform(0.9, 1.15)))
    iron = mat('iron', (0.055, 0.075, 0.062), 0.45, 0.4)
    box((16, 0.05, 7.0), mat('always evening', (0, 0, 0), 1.0, emit=(1.0, 0.56, 0.27), power=0.85), (0, 8.2, 3.4), bev=0.001)
    for i in range(-9, 10):                                # the glasshouse itself, far behind
        box((0.055, 0.10, 7.0), iron, (i * 0.72, 7.4, 3.4), bev=0.004)
    for z in (0.7, 1.9, 3.1):
        box((14, 0.08, 0.05), iron, (0, 7.38, z), bev=0.004)
    shade = [box((0.07, 9.0, 0.07), iron, (x, 1.0, 3.3), bev=0.004) for x in (-4.9,)]
    shade += [box((9.0, 0.06, 0.06), iron, (-2.0, y, 3.3), bev=0.004) for y in (1.8, 4.0)]
    for i in range(7):                                     # and a palm that leans over it: only its shadow is to be seen
        shade.append(shape('feather.blade', green['blade'], put(-3.55, 2.2, -2.55, i * 0.9 + 0.2, 1.0)))
    for o in shade:
        o.visible_camera = False
    rays = bpy.data.lights.new('sun', 'SUN')
    rays.energy, rays.color, rays.angle = 13.0, (1, 0.72, 0.42), math.radians(1.1)
    sun = own(bpy.data.objects.new('sun', rays))
    sc.collection.objects.link(sun)
    sun.rotation_euler = (Vector((0, 0, 0)) - Vector((-0.95, 0.42, 0.62))).to_track_quat('-Z', 'Y').to_euler()
    for a in (area((1.9, -0.3, 1.7), (0.4, 1.2, 0.05), 1.3, (0.74, 0.86, 1), 16), area((-1.2, 0.2, 1.2), (0.2, 1.1, 0.1), 1.0, (1, 0.88, 0.76), 5)):
        a.visible_camera = False
    camera((-0.12, -0.16, 0.52), (-0.03, 1.2, 0.135), 31, (0.27, 1.00, 0.12), 2.6)

KEYS = {'lantern_maze': lambda o: o.data.energy == 330, 'marble_tilt': lambda o: o.data.energy == 5200, 'hex_pulse': lambda o: o.data.type == 'POINT'}.get(which, lambda o: 'own' in o)
sc.view_settings.view_transform = 'Raw'
f = sc.render.image_settings
f.file_format = 'OPEN_EXR'
f.color_mode = 'RGB'
f.color_depth = '16'
lamps = [o for o in bpy.data.objects if o.type == 'LIGHT']
sky = w.node_tree.nodes['Background'].inputs[1]
day = sky.default_value
shine = [(m.name.startswith('always'), b.inputs['Emission Strength']) for m in bpy.data.materials if m.node_tree and (b := m.node_tree.nodes.get('Principled BSDF'))]
shine = [(always, s, s.default_value) for always, s in shine]
for part in light.split('+'):
    for o in lamps:
        o.hide_render = bool(KEYS(o)) != (part == 'key')
    sky.default_value = 0 if part == 'key' else day
    for always, s, v in shine:                       # the windows of a far city belong to the evening, not to the game
        s.default_value = v if always == (part == 'fill') else 0 if always else v * 0.012
    sc.render.filepath = f'{out}/{which}-{part}.exr'
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(f'{out}/{which}-{part}.exr')
    x, y = im.size
    a = np.empty(x * y * im.channels, np.float32)
    im.pixels.foreach_get(a)
    np.save(f'{out}/{which}-{part}.npy', a.reshape(y, x, im.channels)[::-1, :, :3].astype(np.float16))
