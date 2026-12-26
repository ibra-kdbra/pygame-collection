"""The launcher's pictures: one scene for each game, rendered in Blender once for each of its lights.

    blender -b --factory-startup -P tools/launcher_art.py -- lantern_maze OUT 96 100 key
    blender -b --factory-startup -P tools/launcher_art.py -- lantern_maze OUT 96 100 fill
    python tools/launcher_pack.py OUT

``key`` is the light that belongs to the game (a flame, the sun, neon), ``fill`` everything else; ``96`` is the samples and
``100`` the size in percent of 2560x1440. Everything in the scenes is made here, from nothing.
"""

import math
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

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
        if any((d.type == t for d in p.devices)):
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
    for q, a in zip(s.points, pts):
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
    l = bpy.data.lights.new('a', 'AREA')
    l.energy = power
    l.color = color
    l.size = size
    if sy:
        l.shape = 'RECTANGLE'
        l.size_y = sy
    o = bpy.data.objects.new('a', l)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(to) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return o


def point(loc, color, power, r=0.1):
    l = bpy.data.lights.new('p', 'POINT')
    l.energy = power
    l.color = color
    l.shadow_soft_size = r
    o = bpy.data.objects.new('p', l)
    sc.collection.objects.link(o)
    o.location = loc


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
    greens = [mat('g%d' % i, c, 0.42, trans=0, coat=0.15) for i, c in enumerate([(0.07, 0.23, 0.02), (0.11, 0.32, 0.03), (0.17, 0.38, 0.05)])]
    protos = []
    for g in greens:
        vv = []
        ff = []
        for q in range(420):
            a = random.uniform(0, math.tau)
            x, y = (random.uniform(-0.25, 0.25), random.uniform(-0.25, 0.25))
            s = random.uniform(0.55, 1.15)
            n = len(vv)
            vv += [(x + (px * math.cos(a) - py * math.sin(a)) * s, y + (px * math.sin(a) + py * math.cos(a)) * s, pz * s) for px, py, pz in vs]
            ff += [tuple((n + i for i in f)) for f in fs]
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
    leaf = [mat('leaf%d' % i, c, 0.45, trans=0.25) for i, c in enumerate([(0.03, 0.08, 0.015), (0.05, 0.12, 0.02), (0.1, 0.15, 0.02)])]
    crowns = []
    for lm in leaf:
        vv = []
        ff = []
        for q in range(5200):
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
    fl = [mat('f%d' % i, c, 0.5) for i, c in enumerate([(1, 0.85, 0.75), (1, 0.55, 0.08), (0.75, 0.2, 0.55)])]
    for i in range(46):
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
        add(me, 'rib', mat('rib%d' % k, col, 0.25, coat=0.5), c, (0.9, 0.5, 0.3), True)
    gold = mat('gold', (0.95, 0.58, 0.16), 0.16, 1)
    lathe('cup', [(0.34, -0.2), (0.36, 0.02), (0.4, 0.1), (0.47, 0.13), (0.52, 0.1), (0.53, 0.0)], gold, 96, cup)
    lathe('in', [(0, -0.05), (0.36, -0.05)], mat('in', (0.02, 0.015, 0.01), 0.6), 64, cup)
    q = area((-6, 6.5, 3.6), (0, 0, 0.2), 0.7, (1, 0.55, 0.24), 5200)
    q.visible_camera = False
    area((4, -3, 4), (0, 0, 0.4), 5, (0.62, 0.78, 1), 110)
    camera((-0.25, -4.3, 0.92), (0.35, 0, 0.56), 60, (-0.0, -0.3, 0.45), 1.2, (-0.27, 0.05))
else:
    world((0.02, 0.01, 0.02), 0.05)
    blk = mat('black', (0.012, 0.01, 0.014), 0.12, 0.0, coat=1)
    pink = mat('pink', (1, 0.1, 0.35), 0.4, emit=(1, 0.018, 0.17), power=3.6)
    core = mat('core', (1, 0.1, 0.35), 0.3, emit=(1, 0.03, 0.2), power=1.3)
    white = mat('white', (1, 1, 1), 0.25, emit=(1, 0.9, 0.95), power=5)

    def side(r, i, z, wd, dp, turn, strip=True):
        a = i * math.tau / 6 + turn
        L = 2 * r * math.tan(math.pi / 6)
        q = (r * math.cos(a), z, r * math.sin(a))
        box((wd, dp, L + wd * 1.12), blk, q, (0, -a, 0), 0.025)
        if strip:
            for e in (-1,):
                rr = r - wd / 2 - 0.004
                LL = 2 * rr * math.tan(math.pi / 6)
                box((0.022, 0.03, LL + 0.01), pink, (rr * math.cos(a), z - dp / 2 + 0.03, rr * math.sin(a)), (0, -a, 0), 0.004)
    gaps = [1, 1, 4, 2, 5, 0, 3, 1, 4]
    for k in range(9):
        r = 1.02 + k * 0.0
        z = -0.6 + k * 1.25
        for i in range(6):
            if i != gaps[k]:
                side(1.25 + 0.02 * k, i, z, 0.42, 0.34, 0.05 * k + 0.09)
    for i in range(6):
        side(0.36, i, 0.4, 0.05, 0.2, 0.09, True)
    hx = [(0.24 * math.cos(i * math.tau / 6 + 0.09 + math.pi / 6), 0, 0.24 * math.sin(i * math.tau / 6 + 0.09 + math.pi / 6)) for i in range(6)]
    me = bpy.data.meshes.new('h')
    me.from_pydata([(x, 0.3, z) for x, _, z in hx] + [(x, 0.5, z) for x, _, z in hx], [], [(5, 4, 3, 2, 1, 0), (6, 7, 8, 9, 10, 11)] + [(i, (i + 1) % 6, (i + 1) % 6 + 6, i + 6) for i in range(6)])
    bevel(add(me, 'h', core), 0.02)
    a = math.tau / 6 + 0.09 - 0.35
    r = 0.62
    P = Vector((r * math.cos(a), 0.15, r * math.sin(a)))
    d = Vector((math.cos(a), 0, math.sin(a)))
    n = Vector((-d.z, 0, d.x))
    T = [P + d * 0.12, P - d * 0.055 + n * 0.1, P - d * 0.02, P - d * 0.055 - n * 0.1]
    me = bpy.data.meshes.new('ship')
    me.from_pydata([tuple(t) for t in T] + [tuple(t + Vector((0, 0.06, 0))) for t in T], [], [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)])
    bevel(add(me, 'ship', white), 0.008)
    point((0, 11, 0), (1, 0.1, 0.35), 2600, 1.2)
    area((-3, -4.5, 3), (0, 1, 0), 2.2, (0.4, 0.5, 1), 420)
    area((3.2, -4, -2), (0, 1, 0), 1.6, (0.55, 0.4, 1), 160)
    camera((0.0, -5.2, -0.0), (0.0, 0, 0.0), 42, tuple(P), 1.4, (-0.2, 0))

# ---------------------------------------------------------------------------- one light at a time
KEYS = {'lantern_maze': lambda o: o.data.energy == 330, 'marble_tilt': lambda o: o.data.energy == 5200, 'hex_pulse': lambda o: o.data.type == 'POINT'}[which]
for o in list(bpy.data.objects):
    if o.type == 'LIGHT' and KEYS(o) != (light == 'key'):
        o.hide_render = True
if light == 'key':
    w.node_tree.nodes['Background'].inputs[1].default_value = 0
else:
    for m in bpy.data.materials:
        b = m.node_tree.nodes.get('Principled BSDF') if m.node_tree else None
        if b:
            b.inputs['Emission Strength'].default_value *= 0.012
sc.view_settings.view_transform = 'Raw'
f = sc.render.image_settings
f.file_format = 'OPEN_EXR'
f.color_mode = 'RGB'
f.color_depth = '16'
sc.render.filepath = f'{out}/{which}-{light}.exr'
bpy.ops.render.render(write_still=True)
im = bpy.data.images.load(f'{out}/{which}-{light}.exr')
x, y = im.size
a = np.empty(x * y * im.channels, np.float32)
im.pixels.foreach_get(a)
np.save(f'{out}/{which}-{light}.npy', a.reshape(y, x, im.channels)[::-1, :, :3].astype(np.float16))
