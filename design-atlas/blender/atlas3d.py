"""atlas3d — сцены Blender для слайдов и роликов, которые рендерятся в облаке без GPU.

Запуск (нужен модуль bpy: `pip install bpy==5.3.0` на Python 3.13):

    python atlas3d.py clay   --out clay.png
    python atlas3d.py iso    --out iso.png --seed 7
    python atlas3d.py glass  --out glass.png
    python atlas3d.py type   --out type.png --text "СПЕЙС" --font fonts/Unbounded-900.ttf
    python atlas3d.py bars   --out bars.png --data "12,18,9,27,35,22"
    python atlas3d.py paper  --out paper.png
    python atlas3d.py clay   --out turn/ --frames 48      # кадры для ролика (потом ffmpeg)

Общие флаги: --res 1920x1080, --samples 96, --palette "#F2EDE4,#E5392C,#121319,#F2B33D".
После рендера post.py добавляет зерно, виньетку и лёгкую хроматическую аберрацию —
это главное, что убирает «стерильный» вид.
"""
import argparse
import math
import os
import random
import sys

import bpy
import bmesh
from mathutils import Vector, Euler

# ───────────────────────── базовая настройка ─────────────────────────


def hex2rgba(h, a=1.0):
    h = h.lstrip('#')
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, a)


def reset(res=(1920, 1080), samples=96, transparent=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.cycles.samples = samples
    s.cycles.use_adaptive_sampling = True
    s.cycles.use_denoising = True
    s.cycles.denoiser = 'OPENIMAGEDENOISE'
    s.cycles.max_bounces = 8
    s.cycles.transmission_bounces = 8
    s.cycles.caustics_reflective = False
    s.cycles.caustics_refractive = False
    s.render.resolution_x, s.render.resolution_y = res
    s.render.film_transparent = transparent
    s.render.image_settings.file_format = 'PNG'
    s.view_settings.view_transform = 'AgX'
    s.view_settings.look = 'AgX - Base Contrast'
    w = bpy.data.worlds.new('World')
    s.world = w
    w.use_nodes = True
    return s


def world_color(col, strength=1.0):
    bg = bpy.context.scene.world.node_tree.nodes.get('Background')
    bg.inputs['Color'].default_value = hex2rgba(col)
    bg.inputs['Strength'].default_value = strength


def mat(name, color, rough=0.5, metal=0.0, coat=0.0, transmission=0.0, ior=1.45,
        sss=0.0, emission=None, bump=0.0, bump_scale=40.0):
    """Principled BSDF + необязательный шумовой рельеф (мелкие неровности — анти-«пластик»)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = hex2rgba(color)
    p.inputs['Roughness'].default_value = rough
    p.inputs['Metallic'].default_value = metal
    p.inputs['Coat Weight'].default_value = coat
    p.inputs['Transmission Weight'].default_value = transmission
    p.inputs['IOR'].default_value = ior
    if sss:
        p.inputs['Subsurface Weight'].default_value = sss
        p.inputs['Subsurface Radius'].default_value = (0.3, 0.15, 0.1)
    if emission:
        p.inputs['Emission Color'].default_value = hex2rgba(emission[0])
        p.inputs['Emission Strength'].default_value = emission[1]
    if bump:
        tex = nt.nodes.new('ShaderNodeTexNoise')
        tex.inputs['Scale'].default_value = bump_scale
        tex.inputs['Detail'].default_value = 8
        b = nt.nodes.new('ShaderNodeBump')
        b.inputs['Strength'].default_value = bump
        b.inputs['Distance'].default_value = 0.02
        nt.links.new(tex.outputs['Fac'], b.inputs['Height'])
        nt.links.new(b.outputs['Normal'], p.inputs['Normal'])
        # лёгкая вариация шероховатости: отпечатки/неровная полировка
        rr = nt.nodes.new('ShaderNodeMapRange')
        rr.inputs['To Min'].default_value = max(0.0, rough - 0.08)
        rr.inputs['To Max'].default_value = min(1.0, rough + 0.08)
        nt.links.new(tex.outputs['Fac'], rr.inputs['Value'])
        nt.links.new(rr.outputs['Result'], p.inputs['Roughness'])
    return m


def assign(obj, m):
    obj.data.materials.clear()
    obj.data.materials.append(m)
    return obj


def smooth(obj, bevel=0.0, segments=4, subsurf=0):
    if bevel:
        b = obj.modifiers.new('Bevel', 'BEVEL')
        b.width = bevel
        b.segments = segments
        b.limit_method = 'ANGLE'
    if subsurf:
        s = obj.modifiers.new('Sub', 'SUBSURF')
        s.levels = s.render_levels = subsurf
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def area_light(name, loc, rot, size, power, color='#FFFFFF', shape='RECTANGLE', size_y=None):
    d = bpy.data.lights.new(name, 'AREA')
    d.energy = power
    d.shape = shape
    d.size = size
    if size_y:
        d.size_y = size_y
    d.color = hex2rgba(color)[:3]
    o = bpy.data.objects.new(name, d)
    bpy.context.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = Euler([math.radians(a) for a in rot])
    return o


def sun(rot, strength=3.0, angle=2.0, color='#FFF4E0'):
    d = bpy.data.lights.new('Sun', 'SUN')
    d.energy = strength
    d.angle = math.radians(angle)
    d.color = hex2rgba(color)[:3]
    o = bpy.data.objects.new('Sun', d)
    bpy.context.collection.objects.link(o)
    o.rotation_euler = Euler([math.radians(a) for a in rot])
    return o


def camera(loc, target=(0, 0, 0), lens=50, ortho=None, dof=None, fstop=2.8):
    d = bpy.data.cameras.new('Cam')
    o = bpy.data.objects.new('Cam', d)
    bpy.context.collection.objects.link(o)
    o.location = loc
    look_at(o, target)
    if ortho:
        d.type = 'ORTHO'
        d.ortho_scale = ortho
    else:
        d.lens = lens
    if dof:
        d.dof.use_dof = True
        d.dof.focus_distance = dof
        d.dof.aperture_fstop = fstop
    bpy.context.scene.camera = o
    return o


def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()


def cyclorama(color, width=60, depth=30, height=20, radius=6, rough=0.6):
    """Бесшовная «бумажная» студийная подложка: пол, плавно уходящий в стену."""
    bm = bmesh.new()
    steps = 16
    # профиль: пол от y=-depth до y=0, дуга радиуса radius, стена до height
    prof = [(-depth, 0.0)]
    for i in range(steps + 1):
        a = math.pi / 2 * i / steps
        prof.append((radius * math.sin(a), radius - radius * math.cos(a)))
    prof.append((radius, height))
    left = [bm.verts.new((-width / 2, y, z)) for y, z in prof]
    right = [bm.verts.new((width / 2, y, z)) for y, z in prof]
    for i in range(len(prof) - 1):
        bm.faces.new((left[i], right[i], right[i + 1], left[i + 1]))
    me = bpy.data.meshes.new('Cyc')
    bm.to_mesh(me)
    o = bpy.data.objects.new('Cyc', me)
    bpy.context.collection.objects.link(o)
    o.location.y = 4
    for p in me.polygons:
        p.use_smooth = True
    assign(o, mat('cyc', color, rough=rough, bump=0.05, bump_scale=8))
    return o


def add(prim, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), **kw):
    getattr(bpy.ops.mesh, 'primitive_' + prim + '_add')(location=loc, **kw)
    o = bpy.context.active_object
    o.rotation_euler = Euler([math.radians(a) for a in rot])
    o.scale = scale
    return o


def text_obj(body, font, size=1.0, extrude=0.15, bevel=0.02, loc=(0, 0, 0), rot=(90, 0, 0)):
    cu = bpy.data.curves.new('T', 'FONT')
    cu.body = body
    cu.font = bpy.data.fonts.load(font)
    cu.size = size
    cu.extrude = extrude
    cu.bevel_depth = bevel
    cu.bevel_resolution = 4
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.space_character = 0.98
    o = bpy.data.objects.new('T', cu)
    bpy.context.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = Euler([math.radians(a) for a in rot])
    return o


# ───────────────────────── сцены ─────────────────────────

PAL_DEFAULT = ['#F2EDE4', '#E5392C', '#121319', '#F2B33D', '#3D7BE0']


def scene_clay(a):
    """Пастельная «глина»: абстрактная композиция для обложки/разделителя."""
    pal = a.palette or ['#EFE6DA', '#E86A4F', '#2F3A56', '#F2B33D', '#8FB3C9']
    cyclorama(pal[0], rough=0.75)
    world_color('#F3EEE8', 0.25)
    random.seed(a.seed)
    clay = lambda n, c, r=0.55: mat(n, c, rough=r, sss=0.08, bump=0.08, bump_scale=60)
    m1, m2, m3, m4 = clay('c1', pal[1]), clay('c2', pal[2], 0.45), clay('c3', pal[3]), clay('c4', pal[4])
    # арка
    arch = add('torus', loc=(-1.2, 0.4, 0), rot=(90, 0, 0), major_radius=1.2, minor_radius=0.42)
    bm = bmesh.new()
    bm.from_mesh(arch.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.y < -0.05], context='VERTS')
    bm.to_mesh(arch.data)
    assign(smooth(arch, subsurf=1), m1)
    # сфера
    assign(smooth(add('uv_sphere', loc=(1.25, -0.2, 0.75), radius=0.75, segments=64, ring_count=32)), m3)
    # капсула
    cap = add('cylinder', loc=(0.15, -0.9, 0.32), rot=(0, 90, 25), radius=0.32, depth=1.4, vertices=64)
    assign(smooth(cap, bevel=0.3, segments=8), m2)
    # кубик со скруглением
    cube = add('cube', loc=(2.6, 0.9, 0.55), rot=(0, 0, 18), size=1.1)
    assign(smooth(cube, bevel=0.12, segments=6), m4)
    # маленькие шарики-акценты
    for i in range(5):
        r = random.uniform(0.08, 0.16)
        s = add('uv_sphere', loc=(random.uniform(-3, 3.5), random.uniform(-2.2, -1.2), r), radius=r)
        assign(smooth(s), random.choice([m1, m2, m3, m4]))
    area_light('Key', (-4, -4, 5), (50, 0, -40), 4, 900, '#FFF1E0')
    area_light('Fill', (5, -3, 2), (75, 0, 55), 6, 300, '#DDE8FF')
    area_light('Rim', (0, 5, 4), (-60, 0, 180), 5, 400, '#FFFFFF')
    camera((0.6, -9.5, 2.6), (0.6, 0, 0.55), lens=55, dof=9.6, fstop=4)


def scene_iso(a):
    """Изометрическая диорама города (как в «Яндекс Спейс»): кварталы, дороги, деревья, река."""
    pal = a.palette or ['#EEE6D8', '#FFDB4D', '#B5DDF8', '#7DB46C', '#FFFFFF']
    random.seed(a.seed)
    world_color('#DDE8F0', 0.7)
    floor = add('plane', loc=(0, 0, -1.2), size=200)
    assign(floor, mat('floorbg', '#E7EEF3', rough=0.9))
    # «подставка» диорамы: травяной/асфальтовый верх и земляной срез по бокам
    slab = add('cube', loc=(0, 0, -0.6), size=1, scale=(12, 12, 1.2))
    assign(smooth(slab, bevel=0.1, segments=4), mat('soil', '#B9A48A', rough=0.9, bump=0.3, bump_scale=25))
    top = add('cube', loc=(0, 0, 0.0), size=1, scale=(12.02, 12.02, 0.12))
    assign(smooth(top, bevel=0.05, segments=3), mat('ground', pal[0], rough=0.85, bump=0.05, bump_scale=10))
    road = mat('road', '#CFC7B8', rough=0.95, bump=0.05, bump_scale=60)
    mark = mat('mark', '#FFFFFF', rough=0.7)
    water = mat('water', pal[2], rough=0.08, coat=0.6)
    leaf = mat('leaf', pal[3], rough=0.75, bump=0.25, bump_scale=30)
    leaf2 = mat('leaf2', '#5E9A57', rough=0.75, bump=0.25, bump_scale=30)
    trunk = mat('trunk', '#8A6A4F', rough=0.8)
    roofm = mat('roof', '#D8D2C8', rough=0.7)
    glassm = mat('win', '#8FB7D6', rough=0.15, coat=0.5)
    wall_cols = ['#FFFFFF', '#F6F1E9', '#EDE6DA', '#F4EEE3', '#F2E3D3']
    river = add('cube', loc=(0, 4.7, 0.05), size=1, scale=(12.03, 2.0, 0.06))
    assign(river, water)
    bridge = add('cube', loc=(-2.6, 4.7, 0.18), size=1, scale=(0.9, 2.4, 0.08))
    assign(smooth(bridge, bevel=0.02), mat('bridge', '#C9B9A3', rough=0.7))
    for x in (-2.6, 2.6):
        assign(add('cube', loc=(x, -1.2, 0.07), size=1, scale=(0.8, 9.6, 0.03)), road)
        for k in range(9):
            assign(add('cube', loc=(x, -5.4 + k * 1.05, 0.087), size=1, scale=(0.05, 0.4, 0.01)), mark)
    assign(add('cube', loc=(0, -1.0, 0.071), size=1, scale=(12, 0.8, 0.03)), road)

    def tree(x, y):
        h = random.uniform(0.25, 0.4)
        assign(add('cylinder', loc=(x, y, 0.06 + h / 2), radius=0.04, depth=h, vertices=8), trunk)
        c = add('ico_sphere', loc=(x, y, 0.1 + h + 0.18), radius=random.uniform(0.22, 0.34), subdivisions=2)
        c.scale.z = random.uniform(1.0, 1.3)
        assign(smooth(c), random.choice([leaf, leaf2]))

    hero = None
    blocks = [(-5.0, -4.6), (-5.0, 1.6), (0.0, -4.6), (0.0, 1.6), (5.0, -4.6), (5.0, 1.6),
              (-5.0, -1.6 + 0.0), (0.0, -1.6 + 0.0)]
    blocks = [(-4.9, -4.0), (-4.9, 1.7), (0.0, -4.0), (0.0, 1.7), (4.9, -4.0), (4.9, 1.7)]
    for bi, (cx, cy) in enumerate(blocks):
        if bi == 4:  # парк
            for _ in range(14):
                tree(cx + random.uniform(-1.6, 1.6), cy + random.uniform(-1.8, 1.8))
            continue
        for (dx, dy) in ((-0.95, -1.0), (0.95, -1.0), (-0.95, 1.0), (0.95, 1.0)):
            if random.random() < 0.15:
                tree(cx + dx, cy + dy)
                continue
            h = random.choice([0.5, 0.8, 0.8, 1.1, 1.5])
            w, d = random.uniform(1.2, 1.6), random.uniform(1.3, 1.7)
            b = add('cube', loc=(cx + dx, cy + dy, 0.06 + h / 2), size=1, scale=(w, d, h))
            smooth(b, bevel=0.03, segments=3)
            assign(b, mat('w%d%d' % (bi, int(dx * 10)), random.choice(wall_cols), rough=0.6, bump=0.04))
            # окна-полосы на двух видимых гранях
            for fl in range(max(1, int(h / 0.35))):
                z = 0.06 + 0.22 + fl * 0.33
                if z > h - 0.05:
                    break
                assign(add('cube', loc=(cx + dx, cy + dy - d / 2 - 0.005, z), size=1,
                           scale=(w * 0.78, 0.02, 0.1)), glassm)
                assign(add('cube', loc=(cx + dx + w / 2 + 0.005, cy + dy, z), size=1,
                           scale=(0.02, d * 0.78, 0.1)), glassm)
            # крыша: бортик и техблок
            r = add('cube', loc=(cx + dx + random.uniform(-.2, .2), cy + dy + random.uniform(-.2, .2),
                                 0.06 + h + 0.08), size=1, scale=(0.35, 0.3, 0.16))
            assign(smooth(r, bevel=0.02), roofm)
            if hero is None and bi == 2 and dx > 0 and dy < 0:
                hero = b
    if hero:
        assign(hero, mat('hero', pal[1], rough=0.4, coat=0.3))
    sun((50, 0, 30), strength=3.5, angle=4, color='#FFF1D6')
    area_light('Sky', (0, 0, 14), (0, 0, 0), 24, 700, '#DCE8FF')
    camera((20, -20, 18), (0, 0, -0.2), ortho=21)


def scene_glass(a):
    """Матовое стекло на ярком фоне: «иконки» для слайдов про продукт/сервис."""
    pal = a.palette or ['#0F1020', '#FF5C4D', '#8341EF', '#3F68F9', '#FFDB4D']
    world_color(pal[0], 0.2)
    back = add('plane', loc=(0, 3, 2), rot=(90, 0, 0), size=30)
    nt_m = bpy.data.materials.new('grad')
    nt_m.use_nodes = True
    nt = nt_m.node_tree
    nt.nodes.remove(nt.nodes['Principled BSDF'])
    em = nt.nodes.new('ShaderNodeEmission')
    em.inputs['Strength'].default_value = 1.4
    coord = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    nt.links.new(coord.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs['X'], ramp.inputs['Fac'])
    cr = ramp.color_ramp
    cr.interpolation = 'B_SPLINE'
    cr.elements[0].position, cr.elements[0].color = 0.40, hex2rgba(pal[2])
    cr.elements[1].position, cr.elements[1].color = 0.60, hex2rgba(pal[1])
    e = cr.elements.new(0.5)
    e.color = hex2rgba(pal[3])
    nt.links.new(ramp.outputs['Color'], em.inputs['Color'])
    nt.links.new(em.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
    assign(back, nt_m)
    # цветные «пятна» за стеклом
    for i, (x, c) in enumerate([(-2.2, pal[1]), (0.2, pal[4]), (2.4, pal[3])]):
        s = add('uv_sphere', loc=(x, 1.2, 1.2 + (i % 2) * 0.5), radius=0.7)
        assign(smooth(s), mat('blob%d' % i, c, rough=0.4, emission=(c, 2.5)))
    frost = mat('frost', '#FFFFFF', rough=0.28, transmission=1.0, ior=1.45, bump=0.03, bump_scale=200)
    for i, x in enumerate((-2.4, 0, 2.4)):
        t = add('cube', loc=(x, -0.2, 1.4), rot=(0, 0, 0), size=1, scale=(1.8, 0.25, 1.8))
        assign(smooth(t, bevel=0.22, segments=10), frost)
    floor = add('plane', loc=(0, 0, 0), size=40)
    assign(floor, mat('floor', pal[0], rough=0.25, coat=0.5))
    area_light('Top', (0, -2, 6), (20, 0, 0), 8, 600)
    camera((0, -9, 1.6), (0, 0, 1.4), lens=60)


def scene_type(a):
    """Объёмное слово (кириллица) на подложке: обложка, «стоп-кадр» темы."""
    pal = a.palette or ['#121319', '#F2B33D', '#E5392C', '#F2EDE4']
    font = a.font or os.path.join(os.path.dirname(__file__), 'fonts', 'Unbounded-900.ttf')
    cyclorama(pal[0], rough=0.5)
    world_color('#0B0C10', 0.1)
    t = text_obj(a.text, font, size=1.6, extrude=0.35, bevel=0.03, loc=(0, 0, 1.15), rot=(90, 0, 0))
    material = {
        'ceramic': mat('cer', pal[1], rough=0.35, coat=0.6, bump=0.04, bump_scale=120),
        'chrome': mat('chr', '#D8DCE2', rough=0.12, metal=1.0, bump=0.02, bump_scale=200),
        'clay': mat('cl', pal[3], rough=0.7, sss=0.05, bump=0.1, bump_scale=60),
    }[a.material]
    assign(t, material)
    t.data.materials.append(material)
    # тень-«подставка»: брусок под словом
    plinth = add('cube', loc=(0, 0.2, 0.15), size=1, scale=(len(a.text) * 1.25 + 1, 1.4, 0.3))
    assign(smooth(plinth, bevel=0.03), mat('pl', pal[2], rough=0.55, bump=0.05))
    area_light('Key', (-5, -5, 6), (45, 0, -45), 3, 1400, '#FFE6C7')
    area_light('Rim', (5, 3, 4), (-55, 0, 130), 4, 900, '#9CC3FF')
    area_light('Strip', (0, -6, 1.2), (90, 0, 0), 12, 200, '#FFFFFF', size_y=0.3)
    camera((1.6, -13.5, 3.0), (0, 0, 1.0), lens=50, dof=13.5, fstop=5.6)


def scene_bars(a):
    """Данные как предметы: столбики-бруски с подписями, «жёлтый» лидер."""
    pal = a.palette or ['#E7EEF3', '#FFDB4D', '#FFFFFF', '#21201F']
    vals = [float(v) for v in a.data.split(',')]
    font = a.font or os.path.join(os.path.dirname(__file__), 'fonts', 'Onest-800.ttf')
    cyclorama(pal[0], rough=0.7)
    world_color('#E7EEF3', 0.4)
    mx = max(vals)
    n = len(vals)
    for i, v in enumerate(vals):
        h = 3.2 * v / mx
        x = (i - (n - 1) / 2) * 1.25
        b = add('cube', loc=(x, 0, h / 2), size=1, scale=(0.9, 0.9, h))
        smooth(b, bevel=0.06, segments=5)
        lead = v == mx
        assign(b, mat('b%d' % i, pal[1] if lead else pal[2], rough=0.35 if lead else 0.55,
                      coat=0.3 if lead else 0.0, bump=0.03))
        lbl = text_obj(('%g' % v), font, size=0.42, extrude=0.03, bevel=0.005,
                       loc=(x, 0, h + 0.36), rot=(90, 0, 0))
        assign(lbl, mat('l%d' % i, pal[3], rough=0.5))
    area_light('Key', (-4, -6, 7), (45, 0, -30), 5, 1100, '#FFF3E2')
    area_light('Fill', (6, -4, 3), (70, 0, 55), 6, 350, '#E2ECFF')
    camera((3.5, -11, 4.8), (0, 0, 1.4), lens=50)


def scene_paper(a):
    """Слои бумаги (paper-cut): холмы/волны из вырезанных листов — «ручной» вид."""
    pal = a.palette or ['#F4EBDD', '#E9C9A8', '#D9906A', '#B85C44', '#5B3A3A', '#2E2430']
    random.seed(a.seed)
    world_color('#F4EBDD', 0.4)
    layers = len(pal)
    for li in range(layers):
        bm = bmesh.new()
        pts = []
        base = 0.2 + (layers - 1 - li) * 0.42
        ph = random.uniform(0, 6)
        for i in range(121):
            x = -9 + 18 * i / 120
            z = base + 0.55 * math.sin(x * 0.55 + ph) + 0.25 * math.sin(x * 1.7 + ph * 2) \
                + random.uniform(-0.015, 0.015)
            pts.append((x, z))
        top = [bm.verts.new((x, 0, z)) for x, z in pts]
        bot = [bm.verts.new((x, 0, -4)) for x, _ in pts]
        for i in range(len(pts) - 1):
            bm.faces.new((bot[i], bot[i + 1], top[i + 1], top[i]))
        me = bpy.data.meshes.new('L%d' % li)
        bm.to_mesh(me)
        o = bpy.data.objects.new('L%d' % li, me)
        bpy.context.collection.objects.link(o)
        o.location = (0, (layers - 1 - li) * 0.9, 0)
        sol = o.modifiers.new('S', 'SOLIDIFY')
        sol.thickness = 0.04
        assign(o, mat('p%d' % li, pal[min(li + 1, layers - 1)], rough=0.85, sss=0.04, bump=0.25, bump_scale=90))
    back = add('plane', loc=(0, 2, 2), rot=(90, 0, 0), size=40)
    assign(back, mat('sky', '#F7EFE3', rough=0.9, bump=0.2, bump_scale=60))
    s = add('uv_sphere', loc=(2.8, 1.6, 3.4), radius=0.8)
    assign(smooth(s), mat('sunball', '#F2B33D', rough=0.8, bump=0.2, bump_scale=90))
    area_light('Key', (-6, -4, 7), (40, 0, -55), 2.5, 1300, '#FFF0DA')
    area_light('Fill', (6, -6, 2), (80, 0, 45), 8, 200, '#E9F0FF')
    camera((0, -13, 2.4), (0, 2, 1.3), lens=50)


def image_mat(name, path, strength=1.0, rough=0.08):
    """Экран: картинка светится сама (emission) + глянцевое стекло сверху (coat)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes['Principled BSDF']
    tex = nt.nodes.new('ShaderNodeTexImage')
    if path and os.path.isfile(path):
        tex.image = bpy.data.images.load(os.path.abspath(path))
    nt.links.new(tex.outputs['Color'], p.inputs['Base Color'])
    nt.links.new(tex.outputs['Color'], p.inputs['Emission Color'])
    p.inputs['Emission Strength'].default_value = strength
    p.inputs['Roughness'].default_value = rough
    p.inputs['Coat Weight'].default_value = 1.0
    p.inputs['Coat Roughness'].default_value = 0.02
    return m


def scene_phone(a):
    """Телефон с настоящим скриншотом (--image, портрет ~9:19.5) на студийной подложке."""
    pal = a.palette or ['#E7EEF3', '#FFDB4D', '#21201F', '#FFFFFF']
    cyclorama(pal[0], rough=0.7)
    world_color(pal[0], 0.35)
    W, H, T = 0.78, 1.64, 0.085
    piv = bpy.data.objects.new('PhonePivot', None)
    bpy.context.collection.objects.link(piv)
    body = add('cube', loc=(0, 0, 0), size=1, scale=(W, T, H))
    smooth(body, bevel=0.1, segments=10)
    assign(body, mat('alu', '#2A2B2F', rough=0.32, metal=1.0, bump=0.02, bump_scale=300))
    glass = add('cube', loc=(0, -T / 2 - 0.001, 0), size=1, scale=(W - 0.02, 0.004, H - 0.02))
    smooth(glass, bevel=0.002, segments=2)
    assign(glass, mat('black', '#050506', rough=0.05, coat=1.0))
    scr = add('plane', loc=(0, -T / 2 - 0.004, 0), rot=(90, 0, 0), size=1, scale=(W - 0.06, H - 0.06, 1))
    assign(scr, image_mat('screen', a.image, strength=0.55))
    isl = add('cube', loc=(0, -T / 2 - 0.0065, H / 2 - 0.07), size=1, scale=(0.2, 0.002, 0.055))
    smooth(isl, bevel=0.027, segments=8)
    assign(isl, mat('isl', '#000000', rough=0.2))
    for o in (body, glass, scr, isl):
        o.parent = piv
    piv.location = (0, 0, H / 2 + 0.25)
    piv.rotation_euler = Euler((math.radians(-8), math.radians(4), math.radians(-18)))
    # подставка-шайба и предметы-акценты
    disc = add('cylinder', loc=(0, 0.1, 0.12), radius=1.1, depth=0.24, vertices=96)
    assign(smooth(disc, bevel=0.03, segments=4), mat('disc', pal[1], rough=0.45, bump=0.03))
    s = add('uv_sphere', loc=(1.25, -0.6, 0.28), radius=0.28, segments=48, ring_count=24)
    assign(smooth(s), mat('ball', pal[3], rough=0.35, coat=0.4))
    area_light('Key', (-3.5, -4, 4.5), (50, 0, -40), 3, 650, '#FFF1E0')
    area_light('Strip', (2.5, -2.5, 2.2), (70, 0, 45), 4, 250, '#FFFFFF', size_y=0.25)
    area_light('Rim', (0, 4, 3.5), (-60, 0, 180), 4, 500, '#DDE8FF')
    camera((0.7, -5.9, 1.75), (0.2, 0, 1.12), lens=60, dof=5.9, fstop=4)


def lathe(profile, name, segments=96):
    """Тело вращения по профилю [(радиус, высота), …] — бутылки, вазы, чашки."""
    bm = bmesh.new()
    vs = [bm.verts.new((r, 0, z)) for r, z in profile]
    for i in range(len(vs) - 1):
        bm.edges.new((vs[i], vs[i + 1]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    sc = o.modifiers.new('Screw', 'SCREW')
    sc.steps = sc.render_steps = segments
    sc.use_merge_vertices = True
    sc.use_normal_calculate = True
    o.modifiers.new('Sub', 'SUBSURF').render_levels = 2
    return o


def scene_product(a):
    """Студийный предмет (product shot): бутылка/ваза с полосами света на глазури."""
    pal = a.palette or ['#D9D4CC', '#B98A5E', '#2B2A28', '#F2EDE4']
    cyclorama(pal[0], rough=0.8)
    world_color(pal[0], 0.2)
    prof = [(0.0, 0.0), (0.55, 0.0), (0.62, 0.05), (0.64, 0.9), (0.6, 1.25), (0.38, 1.6), (0.22, 1.85),
            (0.21, 2.25), (0.25, 2.3), (0.25, 2.38), (0.0, 2.38)]
    b = lathe(prof, 'Bottle')
    b.location = (0.2, 0, 0.4)
    assign(b, mat('glaze', pal[1], rough=0.18, coat=0.8, bump=0.03, bump_scale=60))
    for p in b.data.polygons:
        p.use_smooth = True
    plinth = add('cylinder', loc=(0.2, 0, 0.2), radius=1.15, depth=0.4, vertices=128)
    assign(smooth(plinth, bevel=0.02, segments=4), mat('stone', pal[3], rough=0.7, bump=0.15, bump_scale=30))
    cup = lathe([(0.0, 0.0), (0.38, 0.0), (0.42, 0.04), (0.44, 0.55), (0.40, 0.55), (0.38, 0.06), (0.0, 0.06)], 'Cup')
    cup.location = (-1.25, -0.55, 0.0)
    assign(cup, mat('cupm', pal[2], rough=0.45, coat=0.3, bump=0.05, bump_scale=80))
    for p in cup.data.polygons:
        p.use_smooth = True
    area_light('StripL', (-2.2, -1.6, 1.8), (90, 0, -55), 0.35, 260, '#FFFFFF', size_y=4)
    area_light('StripR', (2.6, -1.4, 1.8), (90, 0, 60), 0.35, 200, '#FFF1E0', size_y=4)
    area_light('Top', (0, -1, 5), (10, 0, 0), 3, 300, '#FFFFFF')
    area_light('Rim', (0, 4, 3), (-65, 0, 180), 3, 400, '#FFE9D2')
    camera((0.4, -13.5, 2.2), (-0.3, 0, 1.45), lens=70, dof=13.5, fstop=8)


def scene_coins(a):
    """Данные стопками монет: значения --data = число монет; подпись под стопкой."""
    pal = a.palette or ['#1E2A25', '#D9B45A', '#F2EDE4', '#2E4A3A']
    vals = [int(float(v)) for v in a.data.split(',')]
    font = a.font or os.path.join(os.path.dirname(__file__), 'fonts', 'Onest-800.ttf')
    random.seed(a.seed)
    cyclorama(pal[0], rough=0.6)
    world_color(pal[0], 0.15)
    gold = mat('gold', pal[1], rough=0.28, metal=1.0, bump=0.08, bump_scale=150)
    n, mx = len(vals), max(vals)
    scale = min(1.0, 22 / mx)
    for i, v in enumerate(vals):
        x = (i - (n - 1) / 2) * 1.35
        cnt = max(1, round(v * scale))
        for k in range(cnt):
            c = add('cylinder', loc=(x + random.uniform(-.03, .03), random.uniform(-.03, .03), 0.04 + k * 0.081),
                    rot=(random.uniform(-1.2, 1.2), random.uniform(-1.2, 1.2), random.uniform(0, 360)),
                    radius=0.5, depth=0.075, vertices=64)
            assign(smooth(c, bevel=0.012, segments=3), gold)
        lbl = text_obj('%g' % v, font, size=0.5, extrude=0.03, bevel=0.005, loc=(x, -0.95, 0.3), rot=(70, 0, 0))
        assign(lbl, mat('lbl%d' % i, pal[2], rough=0.6))
    area_light('Key', (-4, -5, 6), (45, 0, -35), 3, 1200, '#FFE9C9')
    area_light('Strip', (4, -3, 2.5), (75, 0, 55), 0.4, 300, '#FFFFFF', size_y=6)
    area_light('Rim', (0, 5, 4), (-60, 0, 180), 5, 600, '#CFE3FF')
    camera((2.2, -9.5, 4.6), (0, 0, 0.9), lens=55, dof=9.8, fstop=4)


SCENES = {'clay': scene_clay, 'iso': scene_iso, 'glass': scene_glass,
          'type': scene_type, 'bars': scene_bars, 'paper': scene_paper,
          'phone': scene_phone, 'product': scene_product, 'coins': scene_coins}


def turntable(frames):
    """Медленный облёт камеры вокруг центра: 8–12° за ролик — «дорого», без укачивания."""
    cam = bpy.context.scene.camera
    pivot = bpy.data.objects.new('Pivot', None)
    bpy.context.collection.objects.link(pivot)
    loc = cam.matrix_world.copy()
    cam.parent = pivot
    cam.matrix_world = loc
    s = bpy.context.scene
    s.frame_start, s.frame_end = 1, frames
    pivot.rotation_euler.z = math.radians(-5)
    pivot.keyframe_insert('rotation_euler', frame=1)
    pivot.rotation_euler.z = math.radians(5)
    pivot.keyframe_insert('rotation_euler', frame=frames)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('scene', choices=SCENES)
    ap.add_argument('--out', required=True)
    ap.add_argument('--res', default='1920x1080')
    ap.add_argument('--samples', type=int, default=96)
    ap.add_argument('--seed', type=int, default=3)
    ap.add_argument('--palette', default=None)
    ap.add_argument('--text', default='СПЕЙС')
    ap.add_argument('--font', default=None)
    ap.add_argument('--material', default='ceramic', choices=['ceramic', 'chrome', 'clay'])
    ap.add_argument('--data', default='12,18,9,27,35,22')
    ap.add_argument('--image', default=None, help='картинка для экрана (сцена phone)')
    ap.add_argument('--frames', type=int, default=0)
    ap.add_argument('--transparent', action='store_true')
    a = ap.parse_args(argv)
    a.palette = a.palette.split(',') if a.palette else None
    w, h = map(int, a.res.lower().split('x'))
    s = reset((w, h), a.samples, a.transparent)
    SCENES[a.scene](a)
    if a.frames:
        turntable(a.frames)
        os.makedirs(a.out, exist_ok=True)
        s.render.filepath = os.path.join(a.out, 'f_')
        bpy.ops.render.render(animation=True)
    else:
        s.render.filepath = a.out
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main(sys.argv[1:])
