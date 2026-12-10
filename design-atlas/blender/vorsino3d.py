"""vorsino3d — детальная сцена «Ворсино»: тепловоз + платформа с 20-футовым рефконтейнером + седельный тягач
с полуприцепом-фургоном. Восемь европаллет с коробами «Алёнки» переезжают из фургона в контейнер.

    python vorsino3d.py --out frames/ [--res 1280x720] [--samples 8] [--frames 84] [--still N] [--transparent]

Модели процедурные: гофра, фитинги, тележки, колёсные пары, автосцепка, решётки, поручни, диски колёс.
Боковая стенка контейнера и фургона со стороны камеры снята — разрез, чтобы было видно погрузку.
Логотипов и надписей реальных компаний нет.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import bmesh  # noqa: E402
from mathutils import Euler  # noqa: E402
from atlas3d import reset, world_color, mat, assign, smooth, area_light, camera, add, hex2rgba, look_at  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
import json  # noqa: E402

CAM = ((-5.0, -23.0, 9.0), (-7.6, 0.0, 2.4), 20, 24.0)
HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(HERE, 'tex', 'alenka-wrapper.png')


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def box(size, loc, m, bevel=0.015, rot=(0, 0, 0), name='b'):
    o = add('cube', loc=loc, size=1)
    o.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.rotation_euler = Euler([math.radians(a) for a in rot])
    o.name = name
    assign(smooth(o, bevel=bevel, segments=2) if bevel else o, m)
    if not bevel:
        for p in o.data.polygons:
            p.use_smooth = False
    return o


def cyl(r, depth, loc, m, rot=(0, 0, 0), verts=32, bevel=0.0):
    o = add('cylinder', loc=loc, rot=rot, radius=r, depth=depth, vertices=verts)
    assign(smooth(o, bevel=bevel, segments=2) if bevel else smooth(o), m)
    return o


def corrugated(length, height, m, pitch=0.28, depth=0.04, loc=(0, 0, 0), axis='xz', thick=0.012):
    """Гофрированный лист. axis='xz': длина по X, высота по Z, гофра по Y (стенка).
    axis='xy': длина по X, ширина по Y, гофра по Z (крыша)."""
    bm = bmesh.new()
    us = []
    n = max(1, int(length / pitch))
    step = length / n
    for k in range(n):
        u0 = k * step
        for fu, off in ((0.0, 0), (0.35, 0), (0.45, 1), (0.85, 1), (0.95, 0)):
            us.append((u0 + fu * step, off))
    us.append((length, 0))
    rows = []
    for v in (0.0, height):
        row = []
        for u, off in us:
            w = off * depth
            if axis == 'xz':
                co = (u - length / 2, w, v - height / 2)
            else:
                co = (u - length / 2, v - height / 2, w)
            row.append(bm.verts.new(co))
        rows.append(row)
    for i in range(len(us) - 1):
        bm.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
    me = bpy.data.meshes.new('corr')
    bm.to_mesh(me)
    o = bpy.data.objects.new('corr', me)
    bpy.context.collection.objects.link(o)
    o.location = loc
    sol = o.modifiers.new('S', 'SOLIDIFY')
    sol.thickness = thick
    assign(o, m)
    return o


def image_mat(name, path, rough=0.55):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes['Principled BSDF']
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(path)
    nt.links.new(tex.outputs['Color'], p.inputs['Base Color'])
    p.inputs['Roughness'].default_value = rough
    return m


def label_plane(w, h, loc, rot, m):
    o = add('plane', loc=loc, rot=rot, size=1)
    o.scale = (w, h, 1)
    assign(o, m)
    return o


# ───────────────────────── материалы ─────────────────────────

def materials():
    M = {}
    M['white'] = mat('white', '#EDEFEC', rough=0.38, bump=0.02, bump_scale=80)
    M['white2'] = mat('white2', '#E2E5E2', rough=0.42, bump=0.02, bump_scale=80)
    M['inner'] = mat('inner', '#F3F4F2', rough=0.5)
    M['alu'] = mat('alu', '#B8BCBF', rough=0.35, metal=1.0, bump=0.03, bump_scale=200)
    M['steel'] = mat('steel', '#8D9297', rough=0.32, metal=1.0, bump=0.04, bump_scale=150)
    M['dark'] = mat('dark', '#2A2D31', rough=0.5, metal=0.3)
    M['black'] = mat('black', '#151618', rough=0.6)
    M['rubber'] = mat('rubber', '#1B1C1E', rough=0.85, bump=0.08, bump_scale=60)
    M['frame'] = mat('frame', '#33373C', rough=0.55, metal=0.4, bump=0.05, bump_scale=60)
    M['rust'] = mat('rust', '#5A4234', rough=0.8, bump=0.1, bump_scale=40)
    M['concrete'] = mat('concrete', '#A7A6A2', rough=0.9, bump=0.08, bump_scale=30)
    M['ballast'] = mat('ballast', '#7D786F', rough=1.0, bump=0.35, bump_scale=18)
    M['red'] = mat('red', '#B5222C', rough=0.35, coat=0.4, bump=0.02, bump_scale=80)
    M['grey'] = mat('grey', '#8F959B', rough=0.4, coat=0.2)
    M['lgrey'] = mat('lgrey', '#C9CDD0', rough=0.4, coat=0.2)
    M['glass'] = mat('glass', '#1C2733', rough=0.05, metal=0.6)
    M['blue'] = mat('blue', '#2D6FB5', rough=0.4)
    M['green'] = mat('green', '#3DD27A', rough=0.3, emission=('#3DD27A', 1.5))
    M['lamp'] = mat('lamp', '#FFF6DA', rough=0.2, emission=('#FFF6DA', 2.0))
    M['tail'] = mat('tail', '#C0281E', rough=0.3, emission=('#C0281E', 0.6))
    M['amber'] = mat('amber', '#E8A23A', rough=0.3)
    M['cab'] = mat('cab', '#F4F4F1', rough=0.3, coat=0.6)
    M['kraft'] = mat('kraft', '#C9925A', rough=0.75, bump=0.05, bump_scale=60)
    M['wood'] = mat('wood', '#B48D5B', rough=0.85, bump=0.15, bump_scale=25)
    M['floor'] = mat('floor', '#9EA3A6', rough=0.45, metal=0.7, bump=0.06, bump_scale=40)
    M['label'] = image_mat('label', TEX) if os.path.exists(TEX) else mat('label', '#E8D7A8', rough=0.6)
    return M


# ───────────────────────── путь ─────────────────────────

def track(M, x0=-34, x1=8.0):
    L = x1 - x0
    cx = (x0 + x1) / 2
    # балластная призма (трапеция)
    bm = bmesh.new()
    for x in (x0, x1):
        for y, z in ((-2.2, -0.05), (-1.55, 0.28), (1.55, 0.28), (2.2, -0.05)):
            bm.verts.new((x, y, z))
    bm.verts.ensure_lookup_table()
    v = bm.verts
    for a, b in ((0, 1), (1, 2), (2, 3)):
        bm.faces.new((v[a], v[b], v[b + 4], v[a + 4]))
    me = bpy.data.meshes.new('ballast')
    bm.to_mesh(me)
    o = bpy.data.objects.new('ballast', me)
    bpy.context.collection.objects.link(o)
    assign(o, M['ballast'])
    # шпалы (бетон)
    k = 0
    x = x0 + 0.3
    while x < x1 - 0.2:
        box((0.26, 2.7, 0.18), (x, 0, 0.37), M['concrete'], 0.02, name='sl')
        x += 0.55
        k += 1
    # рельсы: подошва, шейка, головка
    for y in (-0.76, 0.76):
        box((L, 0.15, 0.03), (cx, y, 0.475), M['steel'], 0)
        box((L, 0.03, 0.12), (cx, y, 0.55), M['steel'], 0)
        box((L, 0.075, 0.05), (cx, y, 0.635), M['steel'], 0.005)
    # упор в конце пути
    box((0.35, 3.0, 0.5), (x1 + 0.1, 0, 0.95), M['red'], 0.04)
    box((0.9, 0.16, 0.9), (x1 + 0.2, -0.9, 0.7), M['frame'], 0.03, rot=(0, 25, 0))
    box((0.9, 0.16, 0.9), (x1 + 0.2, 0.9, 0.7), M['frame'], 0.03, rot=(0, 25, 0))
    for y in (-0.8, 0.8):
        cyl(0.17, 0.18, (x1 - 0.05, y, 0.95), M['dark'], rot=(0, 90, 0))
    # площадка под грузовиком


# ───────────────────────── тележки и сцепка ─────────────────────────

def wheelset(M, x, z=0.66, r=0.475):
    for y in (-0.76, 0.76):
        cyl(r, 0.13, (x, y, z), M['steel'], rot=(90, 0, 0), verts=48)
        cyl(r + 0.03, 0.025, (x, y - 0.075 * (1 if y < 0 else -1), z), M['steel'], rot=(90, 0, 0), verts=48)
        cyl(0.13, 0.2, (x, y * 1.28, z), M['dark'], rot=(90, 0, 0), verts=24, bevel=0.01)   # букса
    cyl(0.08, 1.9, (x, 0, z), M['steel'], rot=(90, 0, 0), verts=24)


def bogie(M, x, axles=2, spacing=1.85, z=0.66):
    xs = [x + (i - (axles - 1) / 2) * spacing for i in range(axles)]
    for ax in xs:
        wheelset(M, ax, z)
    span = spacing * (axles - 1) + 1.1
    for y in (-1.02, 1.02):
        box((span, 0.18, 0.32), (x, y, z + 0.05), M['frame'], 0.04)
        box((span * 0.55, 0.2, 0.22), (x, y, z - 0.22), M['frame'], 0.04)
        for dx in (-0.22, 0.0, 0.22):   # пружины
            o = add('torus', loc=(x + dx, y, z + 0.32), major_radius=0.075, minor_radius=0.02,
                    major_segments=24, minor_segments=8)
            o.scale = (1, 1, 1.0)
            assign(smooth(o), M['steel'])
            cyl(0.06, 0.22, (x + dx, y, z + 0.3), M['rust'], verts=16)
    box((0.45, 2.3, 0.28), (x, 0, z + 0.3), M['frame'], 0.03)   # надрессорная балка


def coupler(M, x, z, dirn):
    box((0.7, 0.28, 0.24), (x + dirn * 0.35, 0, z), M['frame'], 0.03)
    box((0.22, 0.34, 0.3), (x + dirn * 0.75, 0, z), M['dark'], 0.04)
    box((0.12, 0.12, 0.2), (x + dirn * 0.84, 0.1, z), M['steel'], 0.02)


# ───────────────────────── платформа ─────────────────────────

def flatcar(M, x0=-2.9, x1=6.7, z=1.22):
    L = x1 - x0
    cx = (x0 + x1) / 2
    for y in (-1.28, 1.28):                     # боковые балки (двутавр)
        box((L, 0.06, 0.42), (cx, y, z - 0.18), M['frame'], 0.01)
        box((L, 0.24, 0.04), (cx, y, z + 0.02), M['frame'], 0.01)
        box((L, 0.24, 0.04), (cx, y, z - 0.38), M['frame'], 0.01)
    box((L, 0.5, 0.5), (cx, 0, z - 0.22), M['frame'], 0.02)      # хребтовая балка
    x = x0 + 0.4
    while x < x1:                                  # поперечины
        box((0.12, 2.5, 0.25), (x, 0, z - 0.1), M['frame'], 0.01)
        x += 1.05
    for xe in (x0, x1):
        box((0.3, 2.8, 0.45), (xe, 0, z - 0.15), M['frame'], 0.02)  # концевые балки
    for xx in (0.06, 6.0):
        for y in (-1.22, 1.22):
            box((0.18, 0.18, 0.12), (xx, y, z + 0.08), M['amber'], 0.01)   # упоры-фитинги
    bogie(M, x0 + 2.0)
    bogie(M, x1 - 2.0)
    coupler(M, x0, z - 0.3, -1)
    coupler(M, x1, z - 0.3, 1)
    # стояночный тормоз
    o = add('torus', loc=(x0 + 0.25, -1.2, z + 0.35), rot=(0, 90, 0), major_radius=0.22, minor_radius=0.025)
    assign(smooth(o), M['dark'])


# ───────────────────────── рефконтейнер ─────────────────────────

def reefer(M, x0, z0, L=6.06, W=2.44, H=2.59):
    """Задняя (y+) стенка, крыша, рефустановка в торце x0, двери в торце x0+L. Сторона y- — разрез."""
    x1 = x0 + L
    cx = x0 + L / 2
    # пол (алюминиевый Т-профиль)
    box((L - 0.1, W - 0.1, 0.06), (cx, 0, z0 + 0.03), M['floor'], 0.005)
    for k in range(18):
        box((L - 0.2, 0.02, 0.015), (cx, -W / 2 + 0.15 + k * 0.125, z0 + 0.068), M['alu'], 0)
    # гофрированная стенка y+ и крыша
    corrugated(L - 0.3, H - 0.3, M['white'], pitch=0.29, depth=0.045, loc=(cx, -W / 2 + 0.03, z0 + H / 2))
    roof = corrugated(L - 0.3, W - 0.3, M['white2'], pitch=0.31, depth=0.03, loc=(cx, 0, z0 + H - 0.05), axis='xy')
    # внутренняя обшивка y+ (гладкая) для читаемости разреза
    box((L - 0.4, 0.02, H - 0.35), (cx, -W / 2 + 0.1, z0 + H / 2), M['inner'], 0)
    # рама: угловые стойки, верхние и нижние брусья, фитинги
    for xx in (x0, x1):
        for yy in (-W / 2, W / 2):
            box((0.16, 0.16, H), (xx, yy, z0 + H / 2), M['white'], 0.02)
            for zz in (z0 + 0.09, z0 + H - 0.09):
                box((0.18, 0.17, 0.12), (xx, yy, zz), M['steel'], 0.015)
                box((0.08, 0.02, 0.05), (xx, yy - 0.09 if yy < 0 else yy + 0.09, zz), M['black'], 0)
    for yy in (-W / 2, W / 2):
        box((L, 0.12, 0.16), (cx, yy, z0 + H - 0.08), M['white'], 0.015)
        box((L, 0.14, 0.18), (cx, yy, z0 + 0.09), M['white2'], 0.015)
    for xx in (x0, x1):
        box((0.12, W, 0.16), (xx, 0, z0 + H - 0.08), M['white'], 0.015)
        box((0.12, W, 0.2), (xx, 0, z0 + 0.1), M['white2'], 0.015)
    # рефустановка в торце x0 (наружу -x)
    rx = x0 - 0.12
    box((0.24, W - 0.08, H - 0.2), (rx, 0, z0 + H / 2), M['white'], 0.02)
    box((0.06, W - 0.4, H - 0.6), (rx - 0.12, 0, z0 + H / 2 + 0.05), M['dark'], 0.02)
    box((0.07, W - 0.1, 0.12), (rx - 0.12, 0, z0 + H - 0.2), M['blue'], 0.01)
    fan = (rx - 0.16, -0.38, z0 + 1.65)
    o = add('torus', loc=fan, rot=(0, 90, 0), major_radius=0.42, minor_radius=0.035, major_segments=48)
    assign(smooth(o), M['steel'])
    cyl(0.4, 0.02, (fan[0] + 0.02, fan[1], fan[2]), M['black'], rot=(0, 90, 0), verts=48)
    for k in range(5):
        blade = box((0.01, 0.07, 0.34), (fan[0] - 0.01, fan[1], fan[2]), M['frame'], 0.005,
                    rot=(k * 72, 0, 0))
        blade.location.y += 0.17 * math.sin(math.radians(k * 72))
        blade.location.z += 0.17 * math.cos(math.radians(k * 72))
    for k in range(7):   # решётка конденсатора
        box((0.02, 0.9, 0.025), (rx - 0.16, 0.45, z0 + 0.55 + k * 0.12), M['steel'], 0)
    box((0.04, 0.42, 0.3), (rx - 0.16, 0.45, z0 + 1.65), M['dark'], 0.01)
    box((0.02, 0.24, 0.12), (rx - 0.19, 0.45, z0 + 1.68), M['green'], 0)
    for k in range(4):
        box((0.02, 0.05, 0.05), (rx - 0.19, 0.33 + k * 0.08, z0 + 1.55), M['lamp'] if k == 0 else M['dark'], 0)
    # двери в торце x1: створка y+ открыта на ~100° наружу; створка y- снята (разрез)
    hinge = bpy.data.objects.new('hingeR', None)
    bpy.context.collection.objects.link(hinge)
    hinge.location = (x1 + 0.08, -W / 2, z0)
    leaf = corrugated(W / 2 - 0.04, H - 0.2, M['white'], pitch=0.2, depth=0.03, loc=(0, 0, 0))
    leaf.rotation_euler = (0, 0, math.radians(90))
    leaf.parent = hinge
    leaf.location = (0, W / 4, H / 2)
    for dy in (0.42, 0.16):
        bar = cyl(0.025, H - 0.15, (0.05, dy, H / 2), M['steel'], verts=12)
        bar.parent = hinge
        h = box((0.04, 0.05, 0.25), (0.08, dy, H / 2 - 0.3), M['steel'], 0.01)
        h.parent = hinge
    for dz in (0.35, H / 2, H - 0.35):
        hg = box((0.06, 0.12, 0.14), (0.02, 0.03, dz), M['steel'], 0.01)
        hg.parent = hinge
    hinge.rotation_euler = (0, 0, math.radians(-100))
    return roof


# ───────────────────────── электровоз ─────────────────────────

def prism(name, profile, width, m, bevel=0.0, seg=3, y=0.0):
    """Тело из профиля (x, z), вытянутого по Y на width."""
    bm = bmesh.new()
    a = [bm.verts.new((x, y - width / 2, z)) for x, z in profile]
    b = [bm.verts.new((x, y + width / 2, z)) for x, z in profile]
    n = len(profile)
    bm.faces.new(a[::-1])
    bm.faces.new(b)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    if bevel:
        bv = o.modifiers.new('B', 'BEVEL')
        bv.width = bevel
        bv.segments = seg
        bv.limit_method = 'ANGLE'
    for p in o.data.polygons:
        p.use_smooth = True
    o.data.shade_auto_smooth if hasattr(o.data, 'shade_auto_smooth') else None
    assign(o, m)
    return o


def decal(path, w, loc, rot):
    """Плоская наклейка с альфой (логотип)."""
    m = bpy.data.materials.new(os.path.basename(path))
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes['Principled BSDF']
    t = nt.nodes.new('ShaderNodeTexImage')
    t.image = bpy.data.images.load(path)
    t.extension = 'CLIP'
    nt.links.new(t.outputs['Color'], p.inputs['Base Color'])
    nt.links.new(t.outputs['Alpha'], p.inputs['Alpha'])
    p.inputs['Roughness'].default_value = 0.35
    try:
        m.surface_render_method = 'DITHERED'
    except Exception:
        pass
    iw, ih = t.image.size
    o = add('plane', loc=loc, rot=rot, size=1)
    o.scale = (w, w * ih / iw, 1)
    assign(o, m)
    return o


def locomotive(M, x1=-4.25, length=17.0, z=1.32):
    """Секция грузового электровоза, кабиной к платформе (+x). Красно-серая окраска."""
    x0 = x1 - length
    zb = z + 0.16                          # низ кузова
    zt = z + 3.15                          # крыша кузова
    W = 3.12
    box((length, 3.0, 0.32), ((x0 + x1) / 2, 0, z), M['frame'], 0.02)
    box((length - 1.2, 3.0, 0.5), ((x0 + x1) / 2 - 0.3, 0, z - 0.35), M['dark'], 0.03)   # оборудование под рамой
    # кузов: серый, верхняя половина красная у кабины, красный диагональный клин
    cab = 3.3
    cream = mat('locoCream', '#F2EEE4', rough=0.35, coat=0.3)
    yel = mat('locoYellow', '#F2B705', rough=0.35, coat=0.3)
    blu = mat('locoBlue', '#1C4E9C', rough=0.35, coat=0.3)
    prism('body', [(x0, zb), (x1 - cab, zb), (x1 - cab, zt), (x0, zt)], W, cream, bevel=0.22)
    box((length - cab, W + 0.014, 0.16), ((x0 + x1 - cab) / 2, 0, z + 2.12), yel, 0.01)
    box((length - cab, W + 0.014, 0.06), ((x0 + x1 - cab) / 2, 0, z + 1.97), M['red'], 0.005)
    prism('redband', [(x1 - cab - 6.0, z + 1.75), (x1 - cab + 0.02, z + 1.75), (x1 - cab + 0.02, zt - 0.32),
                      (x1 - cab - 4.0, zt - 0.32)], W + 0.012, yel, bevel=0.0)
    box((length - cab, W + 0.01, 0.42), ((x0 + x1 - cab) / 2, 0, zb + 0.21), blu, 0.01)     # низ
    # кабина: профиль носа
    u = lambda d: x1 - d
    nose = [(u(cab), zb), (u(0.0), zb), (u(0.0), z + 1.3), (u(0.12), z + 1.55), (u(0.5), z + 2.75),
            (u(1.0), zt), (u(cab), zt)]
    prism('cab', nose, W, M['red'], bevel=0.16, seg=4)
    prism('cabroof', [(u(cab), zt - 0.05), (u(0.95), zt - 0.05), (u(1.25), zt + 0.12), (u(cab), zt + 0.12)],
          W - 0.25, M['grey'], bevel=0.08)
    prism('cabskirt', [(u(cab), zb), (u(0.0), zb), (u(0.0), zb + 0.42), (u(cab), zb + 0.42)], W + 0.014,
          M['grey'], bevel=0.02)
    # лобовое стекло на наклоне, с центральной стойкой
    sl = math.degrees(math.atan2(0.38, 1.2))
    for yy in (-0.66, 0.66):
        g = box((0.02, 1.2, 0.95), (u(0.3) + 0.03, yy, z + 2.13), M['glass'], 0.01, rot=(0, -sl, 0))
    box((0.04, 0.08, 1.0), (u(0.3) + 0.05, 0, z + 2.13), M['red'], 0.01, rot=(0, -sl, 0))
    # буферный щит, фары, путеочиститель
    box((0.08, 2.4, 0.26), (u(-0.03), 0, z + 0.62), M['red'], 0.02)
    for yy in (-1.05, 1.05):
        box((0.06, 0.42, 0.18), (u(-0.01), yy, z + 1.02), M['dark'], 0.02)
        cyl(0.065, 0.04, (u(-0.04), yy - 0.1, z + 1.02), M['lamp'], rot=(0, 90, 0), verts=20)
        cyl(0.05, 0.04, (u(-0.04), yy + 0.1, z + 1.02), M['tail'], rot=(0, 90, 0), verts=20)
    cyl(0.11, 0.05, (u(0.8) + 0.06, 0, zt - 0.08), M['lamp'], rot=(0, 75, 0), verts=24)        # прожектор
    prism('plow', [(u(0.0), z - 0.3), (u(-0.35), z - 0.62), (u(-0.35), z - 0.75), (u(0.4), z - 0.75),
                   (u(0.4), z - 0.3)], 2.6, M['steel'], bevel=0.02)
    for yy in (-0.75, 0.75):                                                                    # поручни
        cyl(0.02, 0.7, (u(-0.08), yy, z + 0.25), M['lgrey'], verts=8)
    # логотипы
    decal(os.path.join(HERE, 'tex', 'cr_white.png'), 0.5, (u(-0.006), 0, z + 1.05), (90, 0, 90))
    for side in (-1, 1):
        decal(os.path.join(HERE, 'tex', 'cr_white.png'), 0.62, (u(1.9), side * (W / 2 + 0.016), z + 1.3),
              (90, 0, 0 if side < 0 else 180))
        decal(os.path.join(HERE, 'tex', 'cr_red.png'), 2.3, (x0 + 4.0, side * (W / 2 + 0.016), z + 1.25),
              (90, 0, 0 if side < 0 else 180))
    # окна кабины сбоку, дверь, окна машинного отделения, жалюзи
    for side in (-1, 1):
        yy = side * (W / 2 + 0.006)
        box((0.9, 0.02, 0.7), (u(1.6), yy, z + 2.45), M['glass'], 0.02)
        box((0.7, 0.02, 1.9), (u(cab) - 0.6, yy, z + 1.35), M['dark'], 0.01)
        box((0.5, 0.02, 1.7), (u(cab) - 0.6, yy * 1.002, z + 1.38), M['lgrey'], 0.01)
        box((0.18, 0.02, 0.28), (u(cab) - 0.6, yy * 1.004, z + 2.0), M['glass'], 0.01)
        for k in range(3):
            box((0.5, 0.02, 0.45), (x1 - cab - 2.2 - k * 1.6, yy, z + 2.5), M['glass'], 0.02)
        for k in range(6):
            gx = x0 + 1.2 + k * 1.25
            box((1.0, 0.02, 0.55), (gx, yy, z + 2.55), M['dark'], 0.01)
            for j in range(4):
                box((0.98, 0.03, 0.025), (gx, yy * 1.002, z + 2.35 + j * 0.13), M['grey'], 0)
        for k in range(8):
            cyl(0.02, 0.5, (x0 + 1.0 + k * 1.7, side * (W / 2 + 0.06), z + 0.95), M['lgrey'], verts=8)
    # крыша: оборудование, изоляторы, пантограф (опущен)
    rx = x1 - cab - 2.6
    box((length - cab - 1.0, 2.0, 0.18), ((x0 + x1 - cab) / 2, 0, zt + 0.1), M['grey'], 0.04)
    box((2.2, 1.4, 0.32), (x0 + 3.5, 0, zt + 0.32), M['grey'], 0.05)
    box((2.6, 1.6, 0.28), (x0 + 8.0, 0, zt + 0.3), M['grey'], 0.05)
    for dx in (-0.6, 0.6):
        for dy in (-0.55, 0.55):
            cyl(0.06, 0.28, (rx + dx, dy, zt + 0.33), M['lamp'] if False else M['amber'], verts=16)
    box((1.6, 1.3, 0.08), (rx, 0, zt + 0.5), M['dark'], 0.02)
    arm1 = box((1.5, 0.06, 0.06), (rx - 0.2, 0, zt + 0.75), M['dark'], 0.01, rot=(0, -14, 0))
    arm2 = box((1.4, 0.05, 0.05), (rx + 0.35, 0, zt + 0.82), M['dark'], 0.01, rot=(0, 10, 0))
    box((0.12, 1.9, 0.06), (rx + 1.0, 0, zt + 0.72), M['steel'], 0.02)
    for k in range(3):
        cyl(0.03, 3.0, (x0 + 4.0 + k * 3.0, 0.9, zt + 0.25), M['steel'], rot=(0, 90, 0), verts=10)
    for bx in (x0 + 3.0, x1 - 3.0):
        bogie(M, bx, axles=2, spacing=2.6, z=0.66)
    coupler(M, x1 - 0.35, z - 0.35, 1)
    # задний торец: переходная дверь, буферные фонари, сцепка
    coupler(M, x0 + 0.35, z - 0.35, -1)
    box((0.04, 0.8, 2.0), (x0 - 0.01, 0, z + 1.3), M['grey'], 0.02)
    box((0.03, 0.3, 0.4), (x0 - 0.03, 0, z + 1.9), M['glass'], 0.01)
    for yy in (-1.05, 1.05):
        cyl(0.06, 0.04, (x0 - 0.03, yy, z + 0.95), M['tail'], rot=(0, 90, 0), verts=20)
        cyl(0.02, 1.4, (x0 - 0.06, yy * 0.62, z + 1.1), M['lgrey'], verts=8)


# ───────────────────────── тягач и полуприцеп ─────────────────────────

HUBS = []
ANCH = []
CATCHER = [None]


def adopt(objs, parent):
    """Привязать объекты без родителя к parent, сохранив их положение."""
    bpy.context.view_layer.update()
    inv = parent.matrix_world.inverted()
    for o in objs:
        if o.parent is None and o is not parent:
            o.parent = parent
            o.matrix_parent_inverse = inv


def empty(name, loc):
    e = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(e)
    e.location = loc
    return e


def truck_wheel(M, x, y, r=0.52, dual=False):
    before = set(bpy.data.objects)
    _truck_wheel(M, x, y, r, dual)
    hub = empty('hub', (x, y, r))
    adopt(set(bpy.data.objects) - before, hub)
    HUBS.append((hub, r))


def _truck_wheel(M, x, y, r=0.52, dual=False):
    w = 0.33 if dual else 0.3
    cyl(r, w, (x, y, r), M['rubber'], rot=(90, 0, 0), verts=40, bevel=0.06)
    side = -1 if y < 0 else 1
    cyl(r * 0.58, 0.03, (x, y + side * (w / 2 + 0.005), r), M['alu'], rot=(90, 0, 0), verts=32)
    cyl(r * 0.2, 0.05, (x, y + side * (w / 2 + 0.02), r), M['steel'], rot=(90, 0, 0), verts=20)
    for k in range(8):
        a = math.radians(k * 45)
        cyl(0.03, 0.04, (x + r * 0.4 * math.cos(a), y + side * (w / 2 + 0.02), r + r * 0.4 * math.sin(a)),
            M['dark'], rot=(90, 0, 0), verts=10)


def semitrailer(M, xr=8.9, L=10.0, W=2.55, H=2.75, fz=1.37):
    """Сухой фургон с алюминиевыми стойками. Задний торец у xr, двери распахнуты к бортам."""
    xf = xr + L
    cx = (xr + xf) / 2
    box((L, W, 0.1), (cx, 0, fz - 0.05), M['wood'], 0.005)
    for yy in (-W / 2, W / 2):
        box((L, 0.03, H), (cx, yy, fz + H / 2), M['white'], 0.004)
        k = 0
        while xr + 0.25 + k * 0.62 < xf - 0.1:                       # стойки-рёбра
            box((0.05, 0.03, H - 0.05), (xr + 0.25 + k * 0.62, yy * 1.008, fz + H / 2), M['white2'], 0.004)
            k += 1
        box((L, 0.06, 0.14), (cx, yy * 1.01, fz + H - 0.05), M['alu'], 0.01)
        box((L, 0.07, 0.2), (cx, yy * 1.01, fz - 0.02), M['alu'], 0.01)
        for k in range(6):
            box((0.05, 0.02, 0.05), (xr + 0.6 + k * 1.7, yy * 1.03, fz - 0.02), M['amber'], 0.005)
    box((L, W - 0.06, 0.05), (cx, 0, fz + H + 0.02), M['white'], 0.01)
    prism('nose', [(xf - 0.05, fz - 0.1), (xf + 0.05, fz - 0.1), (xf + 0.05, fz + H + 0.04),
                   (xf - 0.05, fz + H + 0.04)], W, M['white'], bevel=0.03)
    for yy in (-W / 2, W / 2):
        box((0.12, 0.12, H + 0.12), (xr, yy, fz + H / 2), M['alu'], 0.01)
    box((0.12, W, 0.14), (xr, 0, fz + H + 0.04), M['alu'], 0.01)
    for side in (-1, 1):                                              # створки прижаты к бортам
        box((W / 2, 0.05, H - 0.08), (xr + W / 4 + 0.04, side * (W / 2 + 0.06), fz + H / 2), M['white'], 0.01)
        for dz in (0.4, H - 0.4):
            box((0.12, 0.03, 0.06), (xr + 0.1, side * (W / 2 + 0.09), fz + dz), M['steel'], 0.005)
    box((L - 3.0, 0.9, 0.22), (xr + (L - 3.0) / 2 + 0.2, 0, fz - 0.27), M['frame'], 0.02)
    box((3.0, 1.4, 0.12), (xf - 1.5, 0, fz - 0.17), M['frame'], 0.02)           # плита седла
    for ax in (xr + 1.25, xr + 2.5):
        for y in (-0.98, 0.98):
            truck_wheel(M, ax, y, dual=True)
        cyl(0.07, 2.0, (ax, 0, 0.52), M['steel'], rot=(90, 0, 0), verts=16)
    box((2.0, 0.6, 0.3), (xr + 1.9, 0, 0.98), M['frame'], 0.02)
    for y in (-1.22, 1.22):
        box((2.5, 0.06, 0.04), (xr + 1.9, y, 1.1), M['dark'], 0)
    box((0.1, W - 0.3, 0.12), (xr - 0.05, 0, 0.62), M['frame'], 0.01)
    for y in (-0.95, 0.95):
        box((0.05, 0.28, 0.12), (xr - 0.04, y, fz - 0.15), M['tail'], 0.01)
    for y in (-0.8, 0.8):
        box((0.12, 0.12, 0.85), (xf - 3.2, y, 0.68), M['frame'], 0.01)
        box((0.3, 0.25, 0.04), (xf - 3.2, y, 0.25), M['frame'], 0.01)
    return xf


def tractor(M, xb):
    """Капотный седельный тягач со спальником, мордой по +x. xb — задний край рамы."""
    box((7.4, 0.95, 0.28), (xb + 3.7, 0, 0.7), M['frame'], 0.02)
    cyl(0.5, 0.06, (xb + 1.4, 0, 0.87), M['dark'], verts=32)
    for ax in (xb + 0.75, xb + 2.05):
        for y in (-0.98, 0.98):
            truck_wheel(M, ax, y, dual=True)
    for y in (-1.22, 1.22):
        box((2.4, 0.05, 0.05), (xb + 1.4, y, 1.15), M['dark'], 0)
    c = xb + 2.85                                                     # задняя стенка спальника
    u = lambda d: c + d
    W = 2.45
    prism('sleeper', [(u(0), 1.15), (u(2.6), 1.15), (u(2.6), 2.5), (u(2.45), 3.45), (u(2.2), 3.6),
                      (u(1.7), 3.62), (u(1.35), 4.05), (u(0), 4.05)], W, M['cab'], bevel=0.14, seg=4)
    prism('hood', [(u(2.5), 1.18), (u(5.15), 1.18), (u(5.3), 1.5), (u(5.25), 2.05), (u(4.9), 2.3),
                   (u(2.5), 2.55)], 1.85, M['cab'], bevel=0.22, seg=5)
    for side in (-1, 1):                                              # крылья над передними колёсами
        prism('fender', [(u(3.35), 1.25), (u(3.6), 1.4), (u(4.4), 1.48), (u(5.2), 1.3), (u(5.25), 1.12),
                         (u(4.95), 1.12), (u(4.6), 1.22), (u(3.85), 1.22), (u(3.55), 1.12), (u(3.3), 1.12)],
              0.42, M['cab'], bevel=0.05, y=side * 1.02)
    for y in (-0.98, 0.98):
        truck_wheel(M, u(4.3), y)
    # решётка радиатора
    box((0.08, 1.15, 0.95), (u(5.3), 0, 1.72), M['alu'], 0.03)
    for k in range(9):
        box((0.04, 1.05, 0.035), (u(5.35), 0, 1.33 + k * 0.095), M['dark'], 0)
    for side in (-1, 1):
        box((0.22, 0.42, 0.2), (u(5.18), side * 0.78, 1.6), M['glass'], 0.04, rot=(0, 0, side * 18))
        box((0.06, 0.18, 0.1), (u(5.3), side * 0.74, 1.6), M['lamp'], 0.02)
    box((0.28, 2.45, 0.38), (u(5.35), 0, 1.0), M['alu'], 0.06)             # бампер
    # лобовое и боковые стёкла
    sl = math.degrees(math.atan2(0.25, 0.85))
    for y in (-0.6, 0.6):
        box((0.02, 1.08, 0.75), (u(2.35) + 0.02, y, 3.02), M['glass'], 0.02, rot=(0, -sl, 0))
    for side in (-1, 1):
        yy = side * (W / 2 + 0.005)
        box((0.75, 0.02, 0.6), (u(1.95), yy, 3.0), M['glass'], 0.02)
        box((0.02, 0.02, 1.7), (u(1.4), yy, 2.0), M['dark'], 0)
        box((0.02, 0.02, 1.4), (u(2.4), yy, 2.0), M['dark'], 0)
        box((0.15, 0.03, 0.04), (u(1.55), yy * 1.01, 2.4), M['dark'], 0)
        box((0.45, 0.02, 0.6), (u(0.55), yy, 2.2), M['white2'], 0.02)      # люк багажника
        box((0.03, 0.4, 0.03), (u(2.45), side * 1.35, 2.85), M['dark'], 0)
        box((0.08, 0.12, 0.42), (u(2.5), side * 1.53, 2.75), M['dark'], 0.02)  # зеркала
        box((2.4, 0.06, 0.55), (u(1.2), side * 1.2, 0.78), M['cab'], 0.03)      # обтекатели рамы
        for k in range(2):
            box((0.42, 0.28, 0.04), (u(2.75), side * 1.17, 0.55 + k * 0.33), M['steel'], 0.01)
    cyl(0.3, 1.2, (u(1.2), -0.98, 0.82), M['alu'], rot=(0, 90, 0), verts=32, bevel=0.02)
    for k in range(5):
        cyl(0.035, 0.05, (u(2.1) + (k - 2) * 0.16 * 0, (k - 2) * 0.22, 3.62), M['amber'], verts=12)
    cyl(0.07, 2.9, (u(-0.08), 1.0, 2.6), M['alu'], verts=16)                  # выхлопная труба
    box((0.12, 2.3, 0.6), (u(-0.05), 0, 3.7), M['white2'], 0.03)


# ───────────────────────── паллеты ─────────────────────────

def pallet(M, name):
    """Европаллета 1200×800 + 4 яруса коробов (3×2), этикетки «Алёнки» снаружи."""
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    parts = []
    for y in (-0.33, 0.0, 0.33):                                   # нижние доски
        parts.append(box((1.2, 0.1, 0.022), (0, y, 0.011), M['wood'], 0.003))
    for x in (-0.52, 0.0, 0.52):                                   # шашки
        for y in (-0.33, 0.0, 0.33):
            parts.append(box((0.145, 0.1, 0.078), (x, y, 0.061), M['wood'], 0.004))
    for x in (-0.52, 0.0, 0.52):
        parts.append(box((0.145, 0.8, 0.022), (x, 0, 0.111), M['wood'], 0.003))
    for y in (-0.35, -0.175, 0.0, 0.175, 0.35):                    # верхний настил
        parts.append(box((1.2, 0.1, 0.022), (0, y, 0.133), M['wood'], 0.003))
    bw, bd, bh = 0.39, 0.39, 0.29
    for lz in range(4):
        for ix in range(3):
            for iy in range(2):
                x = (ix - 1) * 0.4
                y = (iy - 0.5) * 0.4
                z = 0.145 + bh / 2 + lz * (bh + 0.004)
                parts.append(box((bw, bd, bh), (x, y, z), M['kraft'], 0.012))
                if iy == 0:
                    parts.append(label_plane(0.11, 0.23, (x, y - bd / 2 - 0.002, z), (90, 0, 0), M['label']))
                if iy == 1:
                    parts.append(label_plane(0.11, 0.23, (x, y + bd / 2 + 0.002, z), (90, 0, 180), M['label']))
                if ix == 2:
                    parts.append(label_plane(0.11, 0.23, (x + bw / 2 + 0.002, y, z), (90, 0, 90), M['label']))
    parts.append(box((1.21, 0.81, 0.005), (0, 0, 0.145 + 4 * (bh + 0.004) + 0.003), M['inner'], 0))  # плёнка сверху
    for o in parts:
        o.parent = root
    return root


def key(o, F, fn):
    for f in range(1, F + 1):
        o.location = fn(f)
        o.keyframe_insert('location', frame=f)


# ───────────────────────── сцена ─────────────────────────

def scene(F, transparent):
    if transparent:
        pl = add('plane', size=80)
        pl.is_shadow_catcher = True
        CATCHER[:] = [pl]
        world_color('#AEB4BA', 0.45)
    else:
        world_color('#E9ECEC', 0.6)
    M = materials()
    track(M)
    flatcar(M)
    z_deck = 1.22 + 0.08
    reefer(M, x0=0.0, z0=z_deck)
    # локомотив развёрнут кабиной от состава: строим и поворачиваем на 180° вокруг середины
    before = set(bpy.data.objects)
    ll = 17.0
    lx1 = -4.25        # после поворота бывший x0 = lx1 - ll встаёт к x = 2*mid - x0 = lx1
    locomotive(M, x1=lx1, length=ll)
    piv = empty('locoPivot', ((lx1 + lx1 - ll) / 2, 0, 0))
    adopt(set(bpy.data.objects) - before, piv)
    piv.rotation_euler = (0, 0, math.pi)   # x' = 2*mid - x: задний торец встаёт к платформе
    ANCH.clear()
    ANCH.append(empty('aLoco', (-8.25, 1.6, 3.35)))
    ANCH.append(empty('aCont', (3.0, 1.22, 3.45)))
    # грузовик: всё собирается на «риге», который сдаёт задом
    before = set(bpy.data.objects)
    HUBS.clear()
    xf = semitrailer(M, xr=8.9, fz=1.37)
    tractor(M, xb=xf - 2.6)
    aTruck = empty('aTruck', (xf - 2.6 + 2.85 + 1.75, 1.26, 2.75))
    # откидной мостик у заднего торца фургона
    hinge = empty('rampHinge', (8.95, 0, 1.33))
    rb = set(bpy.data.objects)
    aRamp = empty('aRamp', (7.5, 0.6, 1.37))
    box((2.9, 2.1, 0.05), (7.5, 0, 1.33), M['steel'], 0.01)
    for k in range(10):
        box((0.12, 2.0, 0.012), (6.2 + k * 0.28, 0, 1.36), M['alu'], 0)
    adopt(set(bpy.data.objects) - rb, hinge)
    rig = empty('truckRig', (0, 0, 0))
    adopt(set(bpy.data.objects) - before, rig)
    ANCH.extend([aRamp, aTruck])
    D = 15.0
    T_IN, T_RAMP = 36, (37, 44)
    def off(f):
        return D * (1 - ease((f - 1) / (T_IN - 1)))
    for f in range(1, F + 1):
        d = off(f)
        rig.location = (d, 0, 0)
        rig.keyframe_insert('location', frame=f)
        for hub, r in HUBS:
            hub.rotation_euler = (0, -(D - d) / r, 0)
            hub.keyframe_insert('rotation_euler', frame=f)
        t = ease((f - T_RAMP[0]) / (T_RAMP[1] - T_RAMP[0]))
        hinge.rotation_euler = (0, math.radians(88) * (1 - t), 0)
        hinge.keyframe_insert('rotation_euler', frame=f)
    # паллеты: из фургона в контейнер, по две в ряд
    fz = 1.372
    for i in range(8):
        row = -0.48 if i % 2 == 0 else 0.48
        fx = 0.85 + (i // 2) * 1.28
        sx = 9.6 + (i // 2) * 1.35
        p = pallet(M, 'pal%d' % i)
        t0 = 46 + i * 6
        def fn(f, sx=sx, fx=fx, row=row, t0=t0):
            t = ease((f - t0) / 11)
            return (sx + off(f) + (fx - sx) * t, row, fz + 0.04 * math.sin(math.pi * t))
        key(p, F, fn)
    # весь мир поворачиваем на 180°: грузовик слева, поезд справа, локомотив смотрит вправо
    world = empty('worldRoot', (0, 0, 0))
    adopt([o for o in bpy.data.objects if o is not CATCHER[0]], world)
    world.rotation_euler = (0, 0, math.pi)
    # свет: мягкий ключ, контровой, заполняющий
    for o in (area_light('Key', (-2, -10, 12), (40, 0, -12), 9, 2600, '#FFF2E2'),
              area_light('Fill', (14, -12, 5), (70, 0, 40), 8, 900, '#E6EEFF'),
              area_light('Rim', (2, 10, 9), (-55, 0, 180), 10, 1300, '#FFFFFF'),
              area_light('Inside', (-3.0, -3.5, 2.6), (85, 0, 0), 4, 350, '#FFFFFF')):
        o.visible_camera = False
    cam = camera(CAM[0], CAM[1], lens=CAM[2], dof=CAM[3], fstop=11)
    # плавный проезд камеры вправо вдоль состава, пока грузовик сдаёт задом
    PAN, T_PAN = -15.0, 46
    for f in range(1, F + 1):
        k = (1 - ease((f - 1) / (T_PAN - 1))) * PAN
        cam.location = (CAM[0][0] - k, CAM[0][1], CAM[0][2])
        look_at(cam, (CAM[1][0] - k, CAM[1][1], CAM[1][2]))
        cam.keyframe_insert('location', frame=f)
        cam.keyframe_insert('rotation_euler', frame=f)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--res', default='1280x720')
    ap.add_argument('--samples', type=int, default=8)
    ap.add_argument('--frames', type=int, default=84)
    ap.add_argument('--still', type=int, default=0)
    ap.add_argument('--transparent', action='store_true')
    ap.add_argument('--cam', default='')
    ap.add_argument('--pts', default='', help='json с экранными координатами якорей подписей')
    ap.add_argument('--band', default='', help='горизонтальная полоса кадра снизу/сверху, например 0.17,0.76')
    a = ap.parse_args(argv)
    w, h = map(int, a.res.lower().split('x'))
    s = reset((w, h), a.samples, transparent=a.transparent)
    if a.transparent:
        s.render.image_settings.color_mode = 'RGBA'
    s.render.fps = 24
    if a.cam:
        v = list(map(float, a.cam.split(',')))
        global CAM
        CAM = (tuple(v[0:3]), tuple(v[3:6]), v[6], v[7])
    if a.band:
        lo, hi = map(float, a.band.split(','))
        s.render.use_border = True
        s.render.use_crop_to_border = True
        s.render.border_min_x, s.render.border_max_x = 0.0, 1.0
        s.render.border_min_y, s.render.border_max_y = lo, hi
    s.cycles.max_bounces = 6
    scene(a.frames, a.transparent)
    s.frame_start, s.frame_end = 1, a.frames
    if a.pts:
        lo, hi = map(float, a.band.split(',')) if a.band else (0.0, 1.0)
        out = []
        for f in range(1, a.frames + 1):
            s.frame_set(f)
            row = []
            for e in ANCH:
                v = world_to_camera_view(s, s.camera, e.matrix_world.translation)
                row.append([round(v.x * w, 1), round((hi - v.y) * h, 1)])
            out.append(row)
        json.dump({'w': w, 'h': round((hi - lo) * h), 'names': [e.name for e in ANCH], 'f': out},
                  open(a.pts, 'w'))
        return
    if a.still:
        s.frame_set(a.still)
        s.render.filepath = a.out
        bpy.ops.render.render(write_still=True)
    else:
        os.makedirs(a.out, exist_ok=True)
        s.render.filepath = os.path.join(a.out, 'f_')
        bpy.ops.render.render(animation=True)


if __name__ == '__main__':
    main(sys.argv[1:])
