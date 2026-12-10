"""stock3d — анимированные 3D-сцены для презентации про фондовый рынок и поведенческие искажения.

    python stock3d.py <scene> --out frames/ [--res 960x540] [--samples 20] [--still 60]

Сцены: candles (обложка: свечной график растёт и обваливается), herd (толпа фигур
разворачивается за лидером — информационный каскад), dice (кубики — иллюзия контроля),
scales (весы: прибыльные кубики уходят, убыточные остаются — эффект диспозиции),
lens (лупа скользит по зелёным карточкам — эффект подтверждения), anchor (якорь на цепи
качается — эффект якоря), rocket (столбики цен GME в январе 2021 — FOMO),
coins (стопки монет 2024 → 2025 — капитализация мирового рынка).

Кадры потом склеиваются ffmpeg в MP4. Все сцены на тёмной студии одного цвета (BG).
"""
import argparse
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Euler, Vector  # noqa: E402
from atlas3d import (hex2rgba, reset, world_color, mat, assign, smooth, area_light, camera,  # noqa: E402
                     cyclorama, add, text_obj, look_at)

BG = '#15171B'
GREEN = '#1FA35B'
RED = '#E3342F'
PAPER = '#ECE9E2'
INK = '#15171A'
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts', 'Onest-800.ttf')


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def back(t, s=1.6):
    t = max(0.0, min(1.0, t)) - 1
    return t * t * ((s + 1) * t + s) + 1


def key_all(obj, frames, fn):
    """fn(f) -> dict(location=..., rotation=..., scale=...) ставит ключ на каждом кадре."""
    for f in range(1, frames + 1):
        d = fn(f)
        for k, v in d.items():
            if k == 'rot':
                obj.rotation_euler = Euler([math.radians(a) for a in v])
                obj.keyframe_insert('rotation_euler', frame=f)
            elif k == 'loc':
                obj.location = v
                obj.keyframe_insert('location', frame=f)
            elif k == 'scale':
                obj.scale = v
                obj.keyframe_insert('scale', frame=f)
            elif k == 'hide':
                obj.hide_render = v
                obj.keyframe_insert('hide_render', frame=f)


TRANSPARENT = False


def studio(floor=BG, strength=0.12):
    if TRANSPARENT:
        # прозрачный фон: только «ловец теней» — объект ложится на фон слайда с настоящей тенью
        pl = add('plane', size=60)
        pl.is_shadow_catcher = True
        world_color('#9AA0A8', 0.35)   # нейтральное окружение для отражений
        return
    cyclorama(floor, rough=0.55)
    world_color(floor, strength)


def lights(key=1100, rim=700, warm='#FFE9CF', cool='#CFE0FF', strip=380):
    for o in (area_light('Key', (-4.5, -5, 6), (45, 0, -38), 3.5, key, warm),
              area_light('Strip', (5, -2.5, 2.5), (75, 0, 60), 0.5, strip, '#FFFFFF', size_y=6),
              area_light('Rim', (0, 6, 4.5), (-60, 0, 180), 5, rim, cool)):
        o.visible_camera = False


# ───────────────────────── сцены ─────────────────────────

def scene_candles(F):
    """Свечной график: 22 свечи растут слева направо (бум), последние 6 — обвал."""
    studio()
    random.seed(7)
    g = mat('g', GREEN, rough=0.32, coat=0.4, bump=0.05, bump_scale=80)
    r = mat('r', RED, rough=0.32, coat=0.4, bump=0.05, bump_scale=80)
    wick = mat('w', '#9AA0A8', rough=0.4, metal=0.6)
    # траектория: рост ~в 6 раз, затем обвал
    path = [1.0]
    for i in range(15):
        path.append(path[-1] * random.uniform(1.06, 1.17))
    for i in range(6):
        path.append(path[-1] * random.uniform(0.62, 0.8))
    mx = max(path)
    n = len(path) - 1
    for i in range(n):
        o, c = path[i] / mx * 4.2, path[i + 1] / mx * 4.2
        lo, hi = min(o, c), max(o, c)
        x = (i - n / 2) * 0.42
        body_h = max(0.08, hi - lo)
        m = g if c >= o else r
        b = add('cube', loc=(x, 0, 0), size=1)
        b.dimensions = (0.26, 0.26, body_h)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        assign(smooth(b, bevel=0.025, segments=3), m)
        w = add('cylinder', loc=(x, 0, 0), radius=0.018, depth=body_h + random.uniform(0.25, 0.6), vertices=16)
        assign(w, wick)
        cz = lo + body_h / 2 + 0.3
        start = 6 + i * 3.2
        for obj in (b, w):
            def fn(f, obj=obj, cz=cz, start=start):
                t = back((f - start) / 14)
                s = max(0.001, t)
                return {'loc': (obj.location.x, 0, cz - (1 - min(t, 1)) * 0.6), 'scale': (1, 1, s), 'hide': f < start}
            key_all(obj, F, fn)
    lights()
    cam = camera((4.3, -15.5, 4.2), (0.9, 0, 2.0), lens=34, dof=13.6, fstop=5)
    key_all(cam, F, lambda f: {'loc': (3.5 - 1.6 * ease(f / F), -13.5 + 1.0 * ease(f / F), 4.0)})
    for f in range(1, F + 1):
        pass


def pawn(m, loc, face=None):
    """Фигура с «лицом»: тёмный визор и нос смотрят вперёд по +X — разворот хорошо читается."""
    body = add('cone', loc=loc, radius1=0.26, radius2=0.1, depth=0.7, vertices=32)
    body.location.z = 0.35
    head = add('uv_sphere', loc=(0, 0, 0.47), radius=0.15, segments=32, ring_count=16)
    visor = add('uv_sphere', loc=(0.1, 0, 0.5), radius=0.085, segments=24, ring_count=12)
    visor.scale = (0.55, 1.25, 0.6)
    nose = add('cone', loc=(0.2, 0, 0.44), rot=(0, 90, 0), radius1=0.05, depth=0.12, vertices=16)
    for o in (head, visor, nose):
        o.parent = body
    for o in (body, head, nose):
        assign(smooth(o), m)
    assign(smooth(visor), face or m)
    return body


def scene_herd(F):
    """Толпа: каждая фигура смотрит в свою сторону; лидер (красный) поворачивается,
    остальные повторяют с задержкой по расстоянию — информационный каскад, затем все идут."""
    studio()
    random.seed(4)
    clay = mat('clay', PAPER, rough=0.6, sss=0.05, bump=0.06, bump_scale=60)
    lead = mat('lead', RED, rough=0.45, coat=0.3)
    cols, rows = 8, 6
    leader_pos = (2.6, -0.2)
    figs = []
    for i in range(cols):
        for j in range(rows):
            x = (i - cols / 2) * 0.78 + random.uniform(-.18, .18)
            y = (j - rows / 2) * 0.78 + random.uniform(-.18, .18)
            figs.append((x, y))
    face = mat('face', '#1C1E22', rough=0.25, coat=0.6)
    L = pawn(lead, (leader_pos[0], leader_pos[1], 0), face)
    L.location = (leader_pos[0], leader_pos[1], 0.35)
    L.scale = (1.15, 1.15, 1.15)
    key_all(L, F, lambda f: {'rot': (0, 0, 150 - 150 * ease((f - 8) / 14)),
                             'loc': (leader_pos[0] + 1.3 * ease((f - 60) / 40), leader_pos[1], 0.35)})
    c0 = hex2rgba(PAPER)
    c1 = hex2rgba('#F07A5E')
    for n, (x, y) in enumerate(figs):
        m = mat('clay%d' % n, PAPER, rough=0.6, sss=0.05, bump=0.06, bump_scale=60)
        p = pawn(m, (x, y, 0), face)
        p.location = (x, y, 0.35)
        y0 = random.uniform(-180, 180)
        d = math.hypot(x - leader_pos[0], y - leader_pos[1])
        t0 = 18 + d * 6 + random.uniform(-2, 3)
        def fn(f, x=x, y=y, y0=y0, t0=t0):
            t = ease((f - t0) / 12)
            yaw = y0 * (1 - t)
            walk = 1.3 * ease((f - 60 - (t0 - 18) * 0.3) / 40)
            hop = 0.05 * abs(math.sin((f - t0) * 0.5)) if 0 < f - t0 < 12 else 0
            return {'rot': (0, 0, yaw), 'loc': (x + walk, y, 0.35 + hop)}
        key_all(p, F, fn)
        bc = m.node_tree.nodes['Principled BSDF'].inputs['Base Color']
        for f in range(1, F + 1, 2):
            t = ease((f - t0) / 12)
            bc.default_value = tuple(c0[i] + (c1[i] - c0[i]) * t for i in range(4))
            bc.keyframe_insert('default_value', frame=f)
    lights(key=1200, strip=90)
    camera((-6.2, -9.6, 8.0), (0.9, 0, 0.0), lens=38, dof=13.0, fstop=6)


def die(m, pip, size=1.0):
    d = add('cube', size=size)
    assign(smooth(d, bevel=0.14 * size, segments=6), m)
    h = size / 2 + 0.003
    q = size * 0.26
    faces = {  # грань: (ось, знак, точки)
        1: ((0, 0, 1), [(0, 0)]),
        6: ((0, 0, -1), [(-q, -q), (-q, 0), (-q, q), (q, -q), (q, 0), (q, q)]),
        2: ((1, 0, 0), [(-q, -q), (q, q)]),
        5: ((-1, 0, 0), [(-q, -q), (q, q), (0, 0), (-q, q), (q, -q)]),
        3: ((0, 1, 0), [(-q, -q), (0, 0), (q, q)]),
        4: ((0, -1, 0), [(-q, -q), (q, q), (-q, q), (q, -q)]),
    }
    for n, (ax, pts) in faces.items():
        for a, b in pts:
            if ax[2]:
                loc = (a, b, ax[2] * h)
            elif ax[0]:
                loc = (ax[0] * h, a, b)
            else:
                loc = (a, ax[1] * h, b)
            s = add('uv_sphere', loc=loc, radius=size * 0.085, segments=24, ring_count=12)
            s.scale = (1, 1, 1)
            if ax[2]:
                s.scale.z = 0.35
            elif ax[0]:
                s.scale.x = 0.35
            else:
                s.scale.y = 0.35
            assign(smooth(s), pip)
            s.parent = d
    return d


def scene_dice(F):
    """Два кубика выкатываются, кувыркаются и встают шестёрками вверх (верхняя грань — 1→ развернём)."""
    studio()
    ivory = mat('ivory', '#F1EEE6', rough=0.25, coat=0.6, sss=0.04, bump=0.02, bump_scale=120)
    pip = mat('pip', INK, rough=0.5)
    redm = mat('reddie', RED, rough=0.25, coat=0.6, bump=0.02, bump_scale=120)
    pipw = mat('pipw', '#F6F3EC', rough=0.5)
    d1 = die(ivory, pip, 1.0)
    d2 = die(redm, pipw, 1.0)
    # финал: грань 6 вверх → поворот X 180
    plans = [(d1, (-0.9, 0.45), (-7, 2.6), (180, 0, 25), 3), (d2, (0.9, -0.55), (-6.5, -2.4), (180, 0, -18), 2)]
    for d, end, start, final, spins in plans:
        def fn(f, end=end, start=start, final=final, spins=spins):
            t = min(1.0, (f - 1) / 48)
            e = 1 - (1 - t) ** 2.4
            x = start[0] + (end[0] - start[0]) * e
            y = start[1] + (end[1] - start[1]) * e
            bounce = abs(math.sin(e * math.pi * 3)) * (1 - e) * 1.6
            k = 1 - e
            rot = (final[0] + 360 * spins * k, final[1] + 270 * k, final[2] + 200 * k)
            # высота = нижний угол повёрнутого куба ровно на полу (кубик со скруглением ≈ 0.47)
            R = Euler([math.radians(a) for a in rot]).to_matrix()
            low = min((R @ Vector((sx * .5, sy * .5, sz * .5))).z
                      for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1))
            z = max(0.5, -low) + bounce
            return {'loc': (x, y, z), 'rot': rot}
        key_all(d, F, fn)
    lights(key=1300)
    camera((3.6, -6.2, 4.4), (0, 0, 0.4), lens=50, dof=7.6, fstop=3.2)


def scene_scales(F):
    """Весы: на левой чаше зелёные (прибыль), на правой красные (убыток).
    Зелёные по одному улетают (их «продают»), красные остаются — коромысло клонится к убыткам."""
    studio()
    brass = mat('brass', '#C9A45C', rough=0.3, metal=1.0, bump=0.05, bump_scale=120)
    dark = mat('base', '#2A2D33', rough=0.4, metal=0.3)
    g = mat('g', GREEN, rough=0.35, coat=0.5)
    r = mat('r', RED, rough=0.35, coat=0.5)
    base = add('cylinder', loc=(0, 0, 0.08), radius=0.9, depth=0.16, vertices=64)
    assign(smooth(base, bevel=0.04), dark)
    post = add('cylinder', loc=(0, 0, 1.5), radius=0.07, depth=2.8, vertices=32)
    assign(smooth(post), brass)
    top = add('uv_sphere', loc=(0, 0, 2.95), radius=0.14)
    assign(smooth(top), brass)
    beam = add('cube', loc=(0, 0, 2.8), size=1)
    beam.dimensions = (3.6, 0.1, 0.1)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign(smooth(beam, bevel=0.03), brass)
    pans = []
    for side in (-1, 1):
        hanger = bpy.data.objects.new('H%d' % side, None)
        bpy.context.collection.objects.link(hanger)
        hanger.parent = beam
        hanger.location = (side * 1.7, 0, 0)
        pan = add('uv_sphere', loc=(0, 0, 0), radius=0.62, segments=48, ring_count=24)
        pan.scale = (1, 1, 0.28)
        pan.parent = hanger
        pan.location = (0, 0, -1.25)
        assign(smooth(pan), brass)
        for k in range(3):
            a = math.radians(90 + k * 120)
            sx, sy = 0.5 * math.cos(a), 0.5 * math.sin(a)
            ln = math.sqrt(sx * sx + sy * sy + 1.2 * 1.2)
            c = add('cylinder', loc=(sx / 2, sy / 2, -0.6), radius=0.008, depth=ln, vertices=8)
            c.rotation_euler = Vector((-sx, -sy, 1.2)).to_track_quat('Z', 'Y').to_euler()
            c.parent = hanger
            assign(c, brass)
        pans.append((hanger, pan))
    cubes_g, cubes_r = [], []
    for side, lst, m in ((-1, cubes_g, g), (1, cubes_r, r)):
        hanger = pans[0 if side < 0 else 1][0]
        spots = [(-0.2, -0.12, 0), (0.2, -0.1, 0), (0, 0.18, 0), (-0.05, 0.0, 0.3)]
        for (x, y, z) in spots:
            c = add('cube', size=0.3)
            assign(smooth(c, bevel=0.04, segments=4), m)
            c.parent = hanger
            c.location = (x, y, -1.25 + 0.27 + z)
            c.rotation_euler.z = random.uniform(-0.4, 0.4)
            lst.append(c)
    # улёт зелёных: по одному
    for k, c in enumerate(reversed(cubes_g)):
        base_loc = c.location.copy()
        t0 = 12 + k * 16
        def fn(f, c=c, base_loc=base_loc, t0=t0):
            t = ease((f - t0) / 14)
            # улетают к камере, между нитями подвеса, потом вверх
            return {'loc': (base_loc.x, base_loc.y - 1.3 * ease(t * 1.6), base_loc.z + 0.25 * t + 2.6 * ease((t - 0.35) / 0.65)),
                    'scale': (max(0.001, 1 - t),) * 3}
        key_all(c, F, fn)
    # наклон коромысла: чем меньше зелёных, тем сильнее к красным
    def tilt(f):
        gone = sum(ease((f - (12 + k * 16)) / 14) for k in range(4))
        ang = -2 - gone * 4.5  # отрицательный угол по Y — правая чаша вниз
        return {'rot': (0, -ang, 0)}
    key_all(beam, F, tilt)
    for hanger, _ in pans:
        key_all(hanger, F, lambda f: {'rot': (0, (2 + sum(ease((f - (12 + k * 16)) / 14) for k in range(4)) * 4.5) * -1 * -1 * -1, 0)})
    lights(key=1200)
    camera((0, -8.6, 2.6), (0, 0, 1.75), lens=42, dof=8.6, fstop=4)


def scene_lens(F):
    """Лупа лежит низко над рядом карточек-новостей и задерживается только над зелёными."""
    studio()
    random.seed(11)
    cols = [GREEN, RED, GREEN, RED, RED, GREEN]
    gm = mat('g', GREEN, rough=0.45)
    rm = mat('r', RED, rough=0.45)
    paper = mat('p', PAPER, rough=0.7, bump=0.08, bump_scale=40)
    xs = []
    for i, c in enumerate(cols):
        x = (i - (len(cols) - 1) / 2) * 0.98
        xs.append(x)
        rz = math.radians(random.uniform(-4, 4))
        card = add('cube', loc=(x, 0, 0.02), size=1)
        card.dimensions = (0.82, 1.15, 0.03)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        card.rotation_euler.z = rz
        assign(smooth(card, bevel=0.008), paper)
        parts = [((0, 0.38), (0.62, 0.17), gm if c == GREEN else rm)]
        for k in range(3):
            parts.append(((0, 0.1 - k * 0.16), (0.62 - k * 0.12, 0.05), mat('ink%d%d' % (i, k), '#8E949B', rough=0.7)))
        for (ox, oy), (w, h), m in parts:
            o = add('cube', loc=(x + ox * math.cos(rz) - oy * math.sin(rz), ox * math.sin(rz) + oy * math.cos(rz), 0.04), size=1)
            o.dimensions = (w, h, 0.01)
            o.rotation_euler.z = rz
            assign(o, m)
        arrow = add('cone', loc=(x, -0.38, 0.045), radius1=0.09, depth=0.01, vertices=3)
        arrow.rotation_euler = (0, 0, math.radians(90 if c == GREEN else -90))
        assign(arrow, gm if c == GREEN else rm)
    glass = mat('glass', '#FFFFFF', rough=0.0, transmission=1.0, ior=1.45)
    metal = mat('rim', '#2B2E34', rough=0.25, metal=1.0)
    wood = mat('wood', '#7A4A2B', rough=0.5, bump=0.1, bump_scale=30)
    root = bpy.data.objects.new('Lens', None)
    bpy.context.collection.objects.link(root)
    ln = add('uv_sphere', radius=0.5, segments=64, ring_count=32)
    ln.scale = (1, 1, 0.14)
    assign(smooth(ln), glass)
    rim = add('torus', major_radius=0.51, minor_radius=0.04, major_segments=64, minor_segments=16)
    assign(smooth(rim), metal)
    hd = add('cylinder', loc=(-0.72, -0.52, 0), radius=0.055, depth=0.7, vertices=24)
    hd.rotation_euler = (math.radians(90), 0, math.radians(-54))
    assign(smooth(hd, bevel=0.02), wood)
    for o in (ln, rim, hd):
        o.parent = root
    greens = [xs[i] for i, c in enumerate(cols) if c == GREEN]
    stops = [xs[0] - 0.6] + greens + [greens[-1]]
    def fn(f):
        n = len(stops) - 1
        t = (f - 1) / (F - 1) * n
        i = min(int(t), n - 1)
        local = ease(min(1, (t - i) * 1.7))   # быстро переезжает, потом стоит над зелёной
        x = stops[i] + (stops[i + 1] - stops[i]) * local
        return {'loc': (x, 0.05, 0.42 + 0.03 * math.sin(f * 0.2)), 'rot': (0, 0, 0)}
    key_all(root, F, fn)
    lights(key=1500)
    area_light('Top', (0, -0.5, 5), (0, 0, 0), 4, 600, '#FFFFFF').visible_camera = False
    camera((0, -3.4, 5.9), (0, 0.1, 0), lens=30, dof=6.8, fstop=5)


def scene_anchor(F):
    """Якорь на цепи мягко качается (бесшовная петля)."""
    studio()
    iron = mat('iron', '#3A3F46', rough=0.42, metal=1.0, bump=0.25, bump_scale=60)
    rust = mat('rust', '#8C4A2F', rough=0.8, bump=0.3, bump_scale=40)
    pivot = bpy.data.objects.new('Pivot', None)
    bpy.context.collection.objects.link(pivot)
    pivot.location = (0, 0, 5.2)
    parts = []
    shaft = add('cylinder', loc=(0, 0, -2.4), radius=0.11, depth=2.6, vertices=32)
    parts.append((shaft, iron))
    ring = add('torus', loc=(0, 0, -0.95), rot=(90, 0, 0), major_radius=0.26, minor_radius=0.06)
    parts.append((ring, iron))
    stock = add('cylinder', loc=(0, 0, -1.5), rot=(0, 90, 0), radius=0.07, depth=1.6, vertices=24)
    parts.append((stock, iron))
    for s in (-1, 1):
        ball = add('uv_sphere', loc=(s * 0.82, 0, -1.5), radius=0.1)
        parts.append((ball, iron))
    # дуга рогов: часть тора
    arc = add('torus', loc=(0, 0, -2.7), rot=(90, 0, 0), major_radius=1.0, minor_radius=0.1,
              major_segments=64, minor_segments=16)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(arc.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.y > 0.15], context='VERTS')
    bm.to_mesh(arc.data)
    parts.append((arc, iron))
    for s in (-1, 1):
        fl = add('cone', loc=(s * 0.98, 0, -2.55), rot=(0, 0, 0), radius1=0.24, radius2=0.0, depth=0.55, vertices=4)
        fl.rotation_euler = (0, math.radians(-s * 25), 0)
        fl.scale = (1, 0.35, 1)
        parts.append((fl, rust))
    crown = add('uv_sphere', loc=(0, 0, -3.7), radius=0.14)
    parts.append((crown, iron))
    for o, m in parts:
        assign(smooth(o, bevel=0.0), m)
        o.parent = pivot
    # цепь
    for k in range(9):
        lk = add('torus', loc=(0, 0, -0.8 + 0.3 * (9 - k) - 0.0), major_radius=0.14, minor_radius=0.035,
                 major_segments=32, minor_segments=12)
        lk.scale = (1, 1, 1.4)
        lk.rotation_euler = (math.radians(90), 0, math.radians(90 if k % 2 else 0))
        lk.location = (0, 0, -0.75 + 0.27 * (k + 1))
        assign(smooth(lk), iron)
        lk.parent = pivot
    key_all(pivot, F, lambda f: {'rot': (3 * math.sin(2 * math.pi * f / F + 1), 7 * math.sin(2 * math.pi * f / F), 12 * math.sin(2 * math.pi * f / F * 1))})
    lights(key=1400, rim=1100)
    camera((0, -9.5, 3.4), (0, 0, 2.4), lens=45, dof=9.3, fstop=4)


GME = [17.25, 17.37, 18.36, 18.08, 17.69, 19.94, 19.95, 31.40, 39.91, 35.50, 39.36, 39.12, 43.03, 65.01, 76.79,
       147.98, 347.51, 193.60, 325.00]


def scene_rocket(F):
    """Цены закрытия GME, 4–29 января 2021: столбики растут по очереди, камера наезжает."""
    studio()
    n = len(GME)
    mx = max(GME)
    g = mat('g', GREEN, rough=0.3, coat=0.5, bump=0.04, bump_scale=80)
    r = mat('r', RED, rough=0.3, coat=0.5, bump=0.04, bump_scale=80)
    grey = mat('grey', '#5B616A', rough=0.4, coat=0.3)
    for i, v in enumerate(GME):
        x = (i - (n - 1) / 2) * 0.42
        h = max(0.06, v / mx * 5.0)
        prev = GME[i - 1] if i else v
        m = grey if v < 30 else (g if v >= prev else r)
        b = add('cube', size=1)
        b.dimensions = (0.32, 0.32, h)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        assign(smooth(b, bevel=0.03, segments=3), m)
        t0 = 4 + i * 3.5
        def fn(f, x=x, h=h, t0=t0):
            t = back((f - t0) / 14, 1.2)
            s = max(0.001, t)
            return {'loc': (x, 0, h * s / 2), 'scale': (1, 1, s)}
        key_all(b, F, fn)
    lbl = text_obj('$347,51', FONT, size=0.42, extrude=0.04, bevel=0.006, loc=(2.95, 0, 5.4), rot=(90, 0, 0))
    assign(lbl, mat('lbl', PAPER, rough=0.5))
    key_all(lbl, F, lambda f: {'scale': (max(0.001, back((f - 74) / 12)),) * 3})
    lights(key=1200)
    cam = camera((-5.5, -11, 3.0), (0.5, 0, 2.2), lens=44, dof=11.5, fstop=5)
    def cf(f):
        t = ease(f / F)
        return {'loc': (-5.5 + 4.5 * t, -11 + 1.5 * t, 3.0 + 0.6 * t)}
    key_all(cam, F, cf)
    trk = bpy.data.objects.new('T', None)
    bpy.context.collection.objects.link(trk)
    trk.location = (0.8, 0, 2.2)
    c = cam.constraints.new('TRACK_TO')
    c.target = trk
    c.track_axis = 'TRACK_NEGATIVE_Z'
    c.up_axis = 'UP_Y'


def scene_coins(F):
    """Две стопки золотых монет: 2024 (≈128 трлн $) и 2025 (151,94 трлн $), монеты падают по одной."""
    studio()
    random.seed(5)
    gold = mat('gold', '#D9B45A', rough=0.28, metal=1.0, bump=0.08, bump_scale=150)
    dim = mat('dim', '#8E7A4A', rough=0.4, metal=1.0, bump=0.08, bump_scale=150)
    stacks = [(-0.9, 16, dim), (0.9, 19, gold)]
    k_all = 0
    for x, cnt, m in stacks:
        for k in range(cnt):
            c = add('cylinder', radius=0.6, depth=0.09, vertices=64)
            assign(smooth(c, bevel=0.014, segments=3), m)
            zz = 0.05 + k * 0.097
            jx, jy, rz = random.uniform(-.04, .04), random.uniform(-.04, .04), random.uniform(0, 360)
            t0 = 2 + k_all * 2.1
            k_all += 1
            def fn(f, x=x, zz=zz, jx=jx, jy=jy, rz=rz, t0=t0):
                t = min(1.0, max(0.0, (f - t0) / 9))
                fall = (1 - t * t) * 2.5
                tilt = (1 - t) * 30
                return {'loc': (x + jx, jy, zz + fall), 'rot': (tilt, tilt * 0.5, rz), 'hide': f < t0}
            key_all(c, F, fn)
    for x, txt in ((-0.9, '2024'), (0.9, '2025')):
        lbl = text_obj(txt, FONT, size=0.38, extrude=0.03, bevel=0.005, loc=(x, -1.0, 0.25), rot=(70, 0, 0))
        assign(lbl, mat('l' + txt, PAPER, rough=0.6))
    area_light('Key', (-4, -5, 6), (45, 0, -35), 3, 1400, '#FFE9C9')
    area_light('Strip', (4, -3, 2.5), (75, 0, 55), 0.4, 380, '#FFFFFF', size_y=6)
    area_light('Rim', (0, 5, 4), (-60, 0, 180), 5, 700, '#CFE3FF')
    camera((2.4, -8.6, 3.6), (0, 0, 1.0), lens=48, dof=8.9, fstop=4)


def box(name, size, loc, m, bevel=0.02):
    o = add('cube', loc=loc, size=1)
    o.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.name = name
    return assign(smooth(o, bevel=bevel, segments=2), m)


def scene_vorsino(F):
    """Ворсино: грузовик EKZA подъехал к рефконтейнеру на ж/д платформе, 8 паллет переезжают в контейнер.
    Контейнер и поезд — участок покупателя. Боковые стенки контейнера и фургона сняты (разрез)."""
    studio()
    white = mat('white', '#EEF0EE', rough=0.45, bump=0.03, bump_scale=40)
    rib = mat('rib', '#DADDDB', rough=0.5)
    dark = mat('dark', '#2A2D32', rough=0.5, metal=0.2)
    steel = mat('steel', '#8E949A', rough=0.3, metal=1.0)
    deck = mat('deck', '#3B3F45', rough=0.6, metal=0.3)
    sleeper = mat('sleeper', '#4A3B30', rough=0.8)
    red = mat('red', '#B8262F', rough=0.4, coat=0.3)
    grey = mat('grey', '#9AA0A6', rough=0.45)
    glass = mat('glass', '#1A2430', rough=0.1, metal=0.4)
    blue = mat('blue', '#2D6FB5', rough=0.4)
    cab = mat('cab', '#F4F4F1', rough=0.35, coat=0.4)
    kraft = mat('kraft', '#C9925A', rough=0.7, bump=0.05, bump_scale=60)
    wood = mat('wood', '#B08A5A', rough=0.8)
    label = mat('label', '#F1E6C8', rough=0.6)
    # путь
    for side in (-0.76, 0.76):
        box('rail', (31, 0.08, 0.14), (-8.3, side, 0.07), steel, 0)
    for k in range(-36, 11):
        box('sl', (0.25, 2.5, 0.12), (k * 0.65, 0, 0.0), sleeper, 0.01)
    # упор в конце пути и бетонная площадка под грузовиком
    box('stop', (0.5, 2.6, 0.9), (7.35, 0, 0.45), red, 0.05)
    # платформа с тележками
    box('deck', (13.2, 2.7, 0.3), (0, 0, 1.15), deck)
    for x in (-5.0, 5.0):
        box('bogie', (2.6, 1.9, 0.45), (x, 0, 0.62), dark)
        for dx in (-0.85, 0.85):
            for y in (-0.76, 0.76):
                w = add('cylinder', loc=(x + dx, y, 0.45), rot=(90, 0, 0), radius=0.45, depth=0.14, vertices=32)
                assign(smooth(w), steel)
    # локомотив (без логотипов), слева
    box('loco', (12.5, 3.0, 3.4), (-13.6, 0, 2.95), red, 0.12)
    box('locoroof', (12.3, 2.8, 0.35), (-13.6, 0, 4.8), grey, 0.08)
    box('stripe', (12.55, 3.05, 0.22), (-13.6, 0, 2.2), grey, 0.02)
    box('loco_under', (11.5, 2.2, 0.9), (-13.6, 0, 0.95), dark)
    for x in (-18.0, -9.2):
        box('lbogie', (3.2, 1.9, 0.5), (x, 0, 0.6), dark)
    for i in range(5):
        box('win', (0.9, 0.04, 0.7), (-18.5 + i * 1.6, -1.51, 3.6), glass, 0.02)
    box('cabwin', (0.05, 2.4, 0.9), (-19.86, 0, 3.7), glass, 0.02)
    # рефконтейнер 20' на платформе: x 0.2..6.26, разрез со стороны камеры (y-)
    cx0, L, W, H, z0 = 0.2, 6.06, 2.44, 2.59, 1.3
    box('c_floor', (L, W, 0.08), (cx0 + L / 2, 0, z0 + 0.04), steel, 0.01)
    box('c_back', (L, 0.06, H), (cx0 + L / 2, W / 2, z0 + H / 2), white, 0.01)
    box('c_roof', (L, W, 0.08), (cx0 + L / 2, 0, z0 + H - 0.04), white, 0.01)
    for k in range(14):
        box('c_rib', (0.12, 0.05, H - 0.2), (cx0 + 0.3 + k * 0.42, W / 2 + 0.05, z0 + H / 2), rib, 0.01)
    box('c_reefer', (0.32, W, H), (cx0 - 0.16, 0, z0 + H / 2), dark, 0.03)
    box('c_blue', (0.34, W + 0.02, 0.12), (cx0 - 0.16, 0, z0 + H - 0.25), blue, 0.01)
    for y in (-W / 2, W / 2):
        box('c_post', (0.14, 0.14, H), (cx0 + L, y, z0 + H / 2), white, 0.02)
        box('c_rail_top', (L, 0.12, 0.14), (cx0 + L / 2, y, z0 + H - 0.07), white, 0.02)
        box('c_rail_bot', (L, 0.12, 0.14), (cx0 + L / 2, y, z0 + 0.07), white, 0.02)
    # створки дверей распахнуты вдоль боковин
    for y, sgn in ((W / 2, 1), (-W / 2, -1)):
        box('c_door', (0.06, W / 2, H - 0.1), (cx0 + L + 0.08, y + sgn * W / 4 + sgn * 0.02, z0 + H / 2), white, 0.01)
    # грузовик EKZA: кузов x 7.4..14.4 (разрез со стороны камеры), кабина дальше
    tz = 1.3
    box('t_floor', (7.0, 2.45, 0.12), (11.7, 0, tz - 0.06), grey, 0.01)
    box('t_back', (7.0, 0.06, 2.5), (11.7, 1.2, tz + 1.25), cab, 0.01)
    area_light('TruckFill', (11.7, -4.0, 3.2), (75, 0, 0), 5, 260, '#FFFFFF').visible_camera = False
    box('t_roof', (7.0, 2.45, 0.08), (11.7, 0, tz + 2.5), white, 0.01)
    box('t_front', (0.08, 2.45, 2.5), (15.2, 0, tz + 1.25), white, 0.01)
    box('t_chassis', (9.4, 1.6, 0.5), (12.8, 0, 0.85), dark)
    box('t_cab', (2.2, 2.45, 2.4), (16.5, 0, 2.0), cab, 0.12)
    box('t_cabwin', (0.05, 2.1, 0.9), (17.62, 0, 2.6), glass, 0.02)
    box('t_cabside', (1.0, 0.04, 0.7), (16.7, -1.24, 2.6), glass, 0.02)
    box('t_stripe', (7.0, 0.03, 0.18), (11.7, 1.24, tz + 0.4), blue, 0.0)
    for x in (9.1, 10.4, 16.4):
        for y in (-1.0, 1.0):
            w = add('cylinder', loc=(x, y, 0.5), rot=(90, 0, 0), radius=0.5, depth=0.35, vertices=32)
            assign(smooth(w), dark)
    # пандус-мост между фургоном и контейнером
    box('ramp', (2.0, 2.2, 0.06), (7.3, 0, tz + 0.02), steel, 0.01)
    # 8 паллет: из фургона (x 8..14) — в контейнер (x 0.9..5.4), два ряда
    starts, finals = [], []
    for i in range(8):
        row = -0.5 if i % 2 == 0 else 0.5
        finals.append((cx0 + 0.75 + (i // 2) * 1.25, row))
        starts.append((9.0 + (i // 2) * 1.45, row))
    for i in range(8):
        root = bpy.data.objects.new('pal%d' % i, None)
        bpy.context.collection.objects.link(root)
        parts = [box('pb', (1.2, 0.8, 0.14), (0, 0, 0.07), wood, 0.01),
                 box('pc', (1.16, 0.76, 1.25), (0, 0, 0.14 + 0.625), kraft, 0.03),
                 box('pl', (0.36, 0.02, 0.5), (0.2, -0.39, 0.85), label, 0.0)]
        for o in parts:
            o.parent = root
        (sx, sy), (fx, fy) = starts[i], finals[i]
        t0 = 6 + i * 10
        def fn(f, sx=sx, sy=sy, fx=fx, fy=fy, t0=t0):
            t = ease((f - t0) / 14)
            lift = 0.06 * math.sin(math.pi * t)
            return {'loc': (sx + (fx - sx) * t, sy + (fy - sy) * t, tz + lift)}
        key_all(root, F, fn)
    lights(key=1500, rim=900)
    camera((11.0, -17.0, 5.6), (6.3, 0.6, 3.3), lens=21, dof=18.0, fstop=11)


SCENES = {'candles': scene_candles, 'herd': scene_herd, 'dice': scene_dice, 'scales': scene_scales,
          'lens': scene_lens, 'anchor': scene_anchor, 'rocket': scene_rocket, 'coins': scene_coins, 'vorsino': scene_vorsino}


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('scene', choices=SCENES)
    ap.add_argument('--out', required=True)
    ap.add_argument('--res', default='960x540')
    ap.add_argument('--samples', type=int, default=20)
    ap.add_argument('--frames', type=int, default=96)
    ap.add_argument('--still', type=int, default=0, help='отрендерить один кадр в PNG')
    ap.add_argument('--transparent', action='store_true', help='прозрачный фон + тень (для наложения на слайд)')
    a = ap.parse_args(argv)
    global TRANSPARENT
    TRANSPARENT = a.transparent
    w, h = map(int, a.res.lower().split('x'))
    s = reset((w, h), a.samples, transparent=a.transparent)
    if a.transparent:
        s.render.image_settings.color_mode = 'RGBA'
    s.render.fps = 24
    s.cycles.max_bounces = 6
    SCENES[a.scene](a.frames)
    s.frame_start, s.frame_end = 1, a.frames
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
