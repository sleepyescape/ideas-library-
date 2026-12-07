#!/usr/bin/env python3
"""«Ночной эдит» — 30-секундный рисованный ролик 9:16 (720×1280, 12 fps «на двойках»).

Плоская cel-заливка без обводки (свет + тень), закат, пальмы, кабриолет, неон, погоня.
Каждый план — сцена rasterpen: рисунки кадр за кадром. Python здесь только раскладывает
мазки по кадрам (повторы, циклы шага, бегущий фон); сами формы нарисованы по точкам.

  python3 build.py [-o out] [--only sunset,radio] [--scale 0.5]

Результат: out/<план>/frames, out/edit.mp4 (склейка с монтажными эффектами), out/sheet.png.
Звук не добавляется: трек накладывается отдельно (ffmpeg -i edit.mp4 -i track.mp3 ...).
"""
import argparse
import json
import math
import random
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parents[1] / "scripts" / "rasterpen.py"
W, H, FPS = 720, 1280, 12

PAL = {
    "skin": "#eea27c", "skin_sh": "#c0674f", "skin_hi": "#f7c3a0", "crease": "#7a3a2c",
    "hair": "#f4cf86", "hair_sh": "#c98f45",
    "pink": "#ff4fa3", "pink_d": "#c22d7c", "cyan": "#38e1ff", "teal": "#1fb5a8", "teal_d": "#127772",
    "navy": "#0e1330", "night": "#120a24", "red": "#d1204a", "white": "#fff6ee", "gold": "#ffd36e",
}


# ------------------------------------------------------------------ кисти-помощники

def R(v):
    return round(float(v), 1)


def P(pts):
    return [[R(x), R(y)] for x, y in pts]


def shape(pts, c, smooth=False, **kw):
    return {"op": "shape", "pts": P(pts), "closed": True, "smooth": smooth, "color": c, **kw}


def blob(pts, c, **kw):
    return shape(pts, c, smooth=True, **kw)


def ell(cx, cy, rx, ry, c, rot=0, **kw):
    return {"op": "shape", "ellipse": [R(cx), R(cy), R(rx), R(ry), R(rot)], "color": c, **kw}


def rect(x, y, w, h, c, **kw):
    return {"op": "shape", "rect": [R(x), R(y), R(w), R(h)], "color": c, **kw}


def line(pts, c, size, brush="pen", **kw):
    kw.setdefault("layer", "paint")
    return {"op": "stroke", "pts": P(pts), "brush": brush, "size": size, "color": c, **kw}


def grad(colors, rect_=None, pts=None, angle=0, **kw):
    d = {"op": "gradient", "colors": colors, "angle": angle, **kw}
    if rect_ is not None:
        d["rect"] = [R(v) for v in rect_]
    if pts is not None:
        d.update(pts=P(pts), closed=True, smooth=kw.pop("smooth", False))
    return d


def text(s, x, y, size, c, **kw):
    return {"op": "text", "text": s, "at": [R(x), R(y)], "size": size, "color": c, **kw}


def glow(x, y, size, c, op=0.6, **kw):
    kw.setdefault("layer", "paint")
    return {"op": "stroke", "brush": "airbrush", "pts": [[R(x), R(y)], [R(x + 0.5), R(y)]],
            "size": size, "color": c, "opacity": op, **kw}


def group(ops, at=(0, 0), rot=0, scale=1, pivot=(0, 0), **kw):
    return {"op": "group", "ops": ops, "at": [R(at[0]), R(at[1])], "rot": R(rot), "scale": scale,
            "pivot": [R(pivot[0]), R(pivot[1])], **kw}


def circle_pts(cx, cy, r, n=72):
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]


def rrect_pts(x, y, w, h, r, n=6):
    out = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def rects_path(rs):
    """Много прямоугольников одним мазком (окна домов, клавиатура) — быстрее, чем по одному."""
    return " ".join(f"M{R(x)} {R(y)} h{R(w)} v{R(h)} h{R(-w)} Z" for x, y, w, h in rs)


def ribbon(spine, w0, w1):
    """Лента вдоль линии: ширина от w0 к w1 (стволы, пряди, руки)."""
    sp = np.asarray(spine, float)
    n = len(sp)
    left, right = [], []
    for k in range(n):
        a, b = sp[max(k - 1, 0)], sp[min(k + 1, n - 1)]
        d = b - a
        L = math.hypot(*d) or 1
        nx, ny = -d[1] / L, d[0] / L
        w = w0 + (w1 - w0) * k / (n - 1)
        left.append((sp[k][0] + nx * w, sp[k][1] + ny * w))
        right.append((sp[k][0] - nx * w, sp[k][1] - ny * w))
    return left + right[::-1]


def capsule(a, b, w1, w2, n=8):
    ax, ay = a
    bx, by = b
    ang = math.atan2(by - ay, bx - ax)
    pts = []
    for k in range(n + 1):  # полукруг у b
        t = ang - math.pi / 2 + math.pi * k / n
        pts.append((bx + w2 * math.cos(t), by + w2 * math.sin(t)))
    for k in range(n + 1):  # полукруг у a
        t = ang + math.pi / 2 + math.pi * k / n
        pts.append((ax + w1 * math.cos(t), ay + w1 * math.sin(t)))
    return pts


def leaf(bx, by, ang, length, droop, width, n=14):
    spine = []
    x, y = bx, by
    for k in range(n + 1):
        s = k / n
        spine.append((x, y))
        a = math.radians(ang + droop * s)
        x += math.cos(a) * length / n
        y += math.sin(a) * length / n
    left, right = [], []
    for k, (x, y) in enumerate(spine):
        s = k / n
        x2, y2 = spine[min(k + 1, n)]
        x1, y1 = spine[max(k - 1, 0)]
        L = math.hypot(x2 - x1, y2 - y1) or 1
        nx, ny = -(y2 - y1) / L, (x2 - x1) / L
        w = width * math.sin(math.pi * min(s, 0.999)) ** 0.8
        jag = 1.0 if k % 2 == 0 else 0.45  # зубчатый край листа пальмы
        left.append((x + nx * w * jag, y + ny * w * jag))
        right.append((x - nx * w * 0.6, y - ny * w * 0.6))
    return left + right[::-1]


def palm(base, top, c, sway=0.0, s=1.0, bend=60):
    bx, by = base
    tx, ty = top
    cx, cy = (bx + tx) / 2 + bend, (by + ty) / 2
    spine = [((1 - t) ** 2 * bx + 2 * (1 - t) * t * cx + t * t * tx, (1 - t) ** 2 * by + 2 * (1 - t) * t * cy + t * t * ty)
             for t in np.linspace(0, 1, 18)]
    ops = [shape(ribbon(spine, 20 * s, 9 * s), c)]
    for ang, ln in ((-170, 190), (-140, 215), (-108, 165), (-72, 200), (-38, 220), (-8, 190), (165, 160),
                    (-125, 120), (-55, 135)):
        a = ang + sway * (1.4 if abs(ang + 90) > 60 else 0.8)
        droop = 75 if math.cos(math.radians(a)) >= 0 else -75
        ops.append(shape(leaf(tx, ty, a, ln * s, droop, 22 * s), c))
    ops.append(ell(tx, ty, 18 * s, 13 * s, c))
    return ops


def ease_out(t):
    return 1 - (1 - t) ** 3


def ease_inout(t):
    return t * t * (3 - 2 * t)


def clamp01(t):
    return max(0.0, min(1.0, t))


def scene(drawings, hold=2, wobble=0.35, boil=False):
    holds = hold if isinstance(hold, list) else [hold] * len(drawings)
    return {
        "canvas": {"w": W, "h": H, "fps": FPS, "paper": "#000000", "texture": 0.0, "wobble": wobble, "boil": boil},
        "palette": PAL,
        "keys": {f"d{i}": ops for i, ops in enumerate(drawings)},
        "timeline": [{"key": f"d{i}", "hold": h} for i, h in enumerate(holds)],
    }


# ------------------------------------------------------------------ 1. закат над океаном

SKY_SUNSET = ["#1d0f45", "#5b1a6e", "#c2306f", "#f2604f", "#ffb05c"]


def shot_sunset(n=24):
    D = []
    for i in range(n):
        t = i / (n - 1)
        ops = [grad(SKY_SUNSET, [0, 0, W, 850])]
        cy, r = 660 + 80 * t, 190
        ops.append(glow(360, cy, 760, "#ff7a59", 0.35))
        ops.append(grad(["#fff2a6", "#ffb35a", "#ff5a7a"], pts=circle_pts(360, cy, r), bands=8))
        for k in range(7):  # ретро-полосы на солнце — тем же градиентом, что небо
            y = cy + 20 + k * 24 + (i * 3) % 24
            hh = 2.5 + k * 1.8
            dy = y - cy
            if abs(dy) < r:
                hw = math.sqrt(r * r - dy * dy) + 3
                ops.append(grad(SKY_SUNSET, pts=[(360 - hw, y), (360 + hw, y), (360 + hw, y + hh), (360 - hw, y + hh)],
                                span=[0, 850]))
        ops.append(grad(["#3b2a6e", "#1a1d4a", "#0b0f2a"], [0, 840, W, 440]))
        ops.append(rect(0, 838, W, 4, "#ffa070", opacity=0.85))
        for k in range(11):
            y = 856 + k * 30
            w = (175 - k * 12) * (0.72 + 0.3 * math.sin(i * 1.4 + k * 1.7))
            ops.append(ell(360 + 12 * math.sin(i * 0.8 + k * 2.1), y, max(w, 8), 3 + k * 0.5, "#ff9a5c",
                           opacity=max(0.15, 0.9 - k * 0.07)))
        sw = 5 * math.sin(2 * math.pi * t * 2)
        ops += palm((50, 1320), (190, 560), "#150b22", sway=sw)
        ops += palm((720, 1320), (590, 730), "#150b22", sway=5 * math.sin(2 * math.pi * t * 2 + 1.3), s=0.8, bend=-50)
        for b in range(3):
            x, y = 110 + b * 46 + 15 * i, 330 + b * 22 - 3 * i
            wg = 9 * math.sin(i * 1.9 + b)
            ops.append(line([(x - 15, y - wg), (x, y), (x + 15, y - wg)], "#1a0b26", 3, smooth=False))
        D.append(ops)
    return scene(D)


# ------------------------------------------------------------------ 2. рука крутит ручку радио

def radio_hand():
    sk, sh, cr = "skin", "skin_sh", "crease"
    return [
        blob([(450, -60), (730, -60), (730, 110), (610, 170), (470, 130)], "#1f3f9e"),           # рукав
        blob([(560, 40), (680, 30), (700, 90), (600, 140)], "#2b56c6"),                          # блик рукава
        blob([(430, 60), (610, 100), (570, 260), (480, 320), (395, 260)], sk),                   # запястье
        blob([(320, 300), (400, 238), (500, 250), (545, 330), (505, 420), (400, 452), (318, 410)], sk),  # ладонь
        blob([(468, 425), (452, 470), (450, 496), (466, 502), (484, 466), (504, 420)], sh),      # безымянный
        blob([(512, 398), (505, 438), (512, 454), (528, 440), (538, 396)], sh),                  # мизинец
        blob([(418, 438), (398, 488), (384, 520), (399, 532), (424, 505), (460, 448)], sk),      # средний
        blob([(405, 470), (392, 500), (384, 520), (399, 532), (420, 505)], sh),
        blob([(470, 330), (540, 330), (505, 420), (430, 448), (470, 400)], sh),                  # тень ладони
        blob([(368, 420), (328, 470), (300, 515), (292, 545), (305, 557), (321, 546), (345, 502), (405, 446)], sk),  # указательный
        blob([(350, 470), (318, 515), (306, 553), (321, 546), (340, 505), (372, 470)], sh),
        blob([(330, 330), (290, 390), (245, 470), (222, 525), (228, 553), (251, 551), (268, 506), (305, 440), (356, 380)], sk),  # большой
        blob([(300, 440), (268, 506), (251, 551), (262, 548), (285, 502), (320, 446)], sh),
        blob([(227, 530), (240, 521), (251, 536), (241, 549)], "skin_hi"),                       # ноготь
        line([(330, 482), (344, 490)], cr, 2, "pencil"),
        line([(312, 515), (324, 520)], cr, 2, "pencil"),
        line([(262, 478), (277, 488)], cr, 2, "pencil"),
        line([(430, 300), (470, 290), (500, 300)], cr, 2, "pencil", opacity=0.6),
        line([(395, 470), (410, 478)], cr, 2, "pencil"),
    ]


def shot_radio(n=18):
    D = []
    for i in range(n):
        ops = [grad(["#140d28", "#2a1a40"], [0, 0, W, H]), glow(620, 160, 620, "#ff4fa3", 0.3),
               shape([(0, 900), (720, 830), (720, 1280), (0, 1280)], "#1b1330"),
               line([(0, 900), (720, 830)], "pink", 3, opacity=0.6, smooth=False)]
        # радио
        ops += [shape([(110, 600), (170, 520), (650, 520), (610, 600)], "#ece7f2"),
                shape([(610, 600), (650, 520), (650, 815), (610, 905)], "#8f88a3"),
                grad(["#d6cfe0", "#a8a0b8"], pts=[(110, 600), (610, 600), (610, 905), (110, 905)]),
                shape([(110, 600), (170, 520), (175, 524), (118, 602)], "#ffffff", opacity=0.6)]
        ops += [line([(150 + k * 22, 632), (150 + k * 22, 872)], "#3a3346", 6, smooth=False) for k in range(7)]
        rot = 0.0
        dx = dy = 0.0
        if i < 6:
            e = ease_out(i / 5)
            dx, dy = (1 - e) * 240, -(1 - e) * 360
        elif i < 15:
            rot = 24 * ease_inout((i - 6) / 8)
        else:
            rot = 24
            dx, dy = (i - 14) * 14, -(i - 14) * 22
        k = clamp01((i - 6) / 8)
        freq = 98.1 + (103.5 - 98.1) * ease_inout(k)
        done = i >= 14
        ops += [rect(330, 630, 245, 115, "#0b2124"), rect(336, 636, 233, 103, "#0f2d31")]
        ops.append(glow(452, 688, 260, "#ff4fa3" if done else "#38e1ff", 0.35 if done else 0.22))
        ops.append(text(("♫ " if done else "FM ") + f"{freq:.1f}", 452, 688, 38,
                        "#ff7cc0" if done else "#7ff3ff", anchor="mm", font="condensed"))
        for b in range(5):
            ops += [ell(350 + b * 55, 820, 19, 19, "#2c2638"), ell(350 + b * 55, 817, 17, 15, "#3b3449"),
                    text(str(b + 1), 350 + b * 55, 818, 18, "#e8e2f0", anchor="mm")]
        ops.append(line([(625, 528), (720, 390)], "#c9c3d8", 7, smooth=False))
        # ручка настройки на верхней грани
        ops += [shape([(225, 545), (295, 545), (295, 577), (225, 577)], "#241f2e"),
                ell(260, 577, 35, 11, "#241f2e"), ell(260, 545, 35, 12, "#3e3650")]
        th = math.radians(-90 + rot * 4)
        ops.append(line([(260, 545), (260 + 26 * math.cos(th), 545 + 8 * math.sin(th))], "#f2eef8", 3, smooth=False))
        ops.append(glow(330 + dx * 0.5, 525 + dy * 0.2, 220, "#0a0612", 0.35))   # тень руки на радио
        ops.append(group(radio_hand(), at=(260 + dx, 545 + dy), pivot=(260, 545), rot=rot))
        D.append(ops)
    return scene(D)


# ------------------------------------------------------------------ 3. кабриолет вдоль набережной

def skyline(shift):
    rnd = random.Random(4)
    blds, wins_p, wins_y = [], [], []
    x = -40
    while x < 1500:
        w, h = rnd.randint(45, 95), rnd.randint(110, 360)
        xx = (x + shift) % 1500 - 120
        blds.append((xx, 760 - h, w, h + 4))
        for wy in range(760 - h + 14, 750, 18):
            for wx in range(int(xx) + 8, int(xx + w) - 8, 14):
                r = rnd.random()
                if r < 0.18:
                    wins_p.append((wx, wy, 6, 8))
                elif r < 0.32:
                    wins_y.append((wx, wy, 6, 8))
        x += w + rnd.randint(2, 14)
    return [{"op": "shape", "path": rects_path(blds), "color": "#1c1446"},
            {"op": "shape", "path": rects_path(wins_p), "color": "#ff6fb5"},
            {"op": "shape", "path": rects_path(wins_y), "color": "#ffd58a"}]


def car(i):
    ops = [
        blob([(118, 982), (114, 940), (140, 921), (250, 909), (288, 917), (425, 917), (447, 905), (560, 912),
              (630, 928), (654, 952), (650, 980), (626, 992), (118, 992)], "pink"),
        shape([(116, 958), (653, 958), (650, 981), (626, 993), (118, 993)], "pink_d"),
        line([(130, 945), (642, 945)], "white", 3, smooth=False),
        line([(300, 924), (300, 986)], "#8a1d5a", 2, smooth=False),
        shape([(258, 909), (440, 909), (432, 918), (262, 918)], "#2a0f2a"),
        blob([(298, 918), (300, 878), (318, 868), (330, 918)], "#2a0f2a"),
        blob([(335, 919), (338, 882), (364, 878), (374, 919)], "teal"),
        line([(358, 888), (404, 874)], "skin", 9),
        line([(398, 858), (412, 892)], "#1a1020", 5, smooth=False),
        ell(352, 858, 19, 22, "skin"),
        blob([(334, 852), (340, 836), (356, 832), (370, 840), (371, 850), (352, 846)], "hair"),
        shape(ribbon([(338, 846), (310, 846 + 5 * math.sin(i * 1.3)), (280, 850 + 8 * math.sin(i * 1.3 + 1)),
                      (250, 845 + 10 * math.sin(i * 1.3 + 2))], 9, 2), "hair"),
        line([(358, 855), (371, 855)], "#140a1a", 4, smooth=False),
        line([(447, 908), (414, 858)], "#9fe8ff", 6, smooth=False),
        ell(647, 948, 6, 8, "#fff1b0"), ell(118, 946, 5, 8, "#ff2a3a"), glow(112, 946, 70, "#ff2a3a", 0.7),
        grad(["#fff4c0", "#ff9fd0"], pts=[(652, 940), (720, 888), (720, 1012)], angle=90, opacity=0.3),
    ]
    for wx in (230, 545):
        ops += [ell(wx, 986, 49, 31, "#1a0f22"), ell(wx, 993, 38, 38, "#0c0a12"), ell(wx, 993, 24, 24, "#c9c3d6"),
                ell(wx, 993, 7, 7, "#2a2436")]
        for sp in range(5):
            a = math.radians(i * 41 + sp * 72)
            ops.append(line([(wx + 7 * math.cos(a), 993 + 7 * math.sin(a)), (wx + 22 * math.cos(a), 993 + 22 * math.sin(a))],
                            "#5a5470", 4, smooth=False))
    return ops


def shot_drive(n=24):
    D = []
    for i in range(n):
        ops = [grad(["#0a0b2a", "#25155a", "#6a1e6e", "#c93b77"], [0, 0, W, 770]),
               glow(560, 220, 240, "#fff1d6", 0.25), ell(560, 220, 46, 46, "#fff1d6")]
        rs = random.Random(9)
        ops += [ell(rs.randint(0, W), rs.randint(30, 480), 1.6, 1.6, "#ffffff", opacity=0.5 + 0.5 * ((i + k) % 3 == 0))
                for k in range(26)]
        ops += skyline(-5 * i)
        ops += [grad(["#2a1855", "#120d2e"], [0, 760, W, 90])]
        ops += [rect(((k * 97 - 5 * i) % 760) - 20, 775 + (k * 13) % 60, 18 + k % 3 * 8, 2, "#ff8fc8", opacity=0.6)
                for k in range(14)]
        ops.append(rect(0, 846, W, 12, "#2c2350"))
        for k in range(4):
            x = ((k * 300 - i * 26) % 1200) - 200
            ops += palm((x, 862), (x + 30, 520), "#120a24", sway=3 * math.sin(i * 0.5 + k), s=0.75, bend=20)
        ops += [rect(0, 857, W, 210, "#231c38"), rect(0, 857, W, 4, "#3a2f58")]
        ops += [rect(((k * 140 - i * 70) % 1120) - 140, 958, 72, 7, "#f3d27a", opacity=0.9) for k in range(8)]
        ops += [rect(0, 1062, W, 10, "#3a2f58"), rect(0, 1072, W, 210, "#17122a")]
        bob = 2.5 * math.sin(i * 1.7)
        ops.append(group(car(i), at=(0, bob)))
        ops.append(ell(385, 1048, 270, 10, "#0a0716", opacity=0.6))
        for k in range(2):  # фонари на переднем плане проносятся мимо
            x = ((k * 560 - i * 95) % 1120) - 200
            ops += [line([(x, 1290), (x, 560)], "#0b0817", 12, smooth=False),
                    line([(x, 566), (x + 66, 560)], "#0b0817", 8, smooth=False),
                    glow(x + 66, 572, 190, "#ffd58a", 0.5), ell(x + 66, 568, 14, 6, "#fff0c4")]
        for k in range(5):
            x, y = ((k * 233 - i * 160) % 1100) - 200, 880 + k * 42
            ops.append(line([(x, y), (x + 150, y)], "white", 2, opacity=0.35, layer="over", smooth=False))
        D.append(ops)
    return scene(D)


# ------------------------------------------------------------------ 4. профиль за рулём

def shot_profile(n=24):
    D = []
    cols = ["#ff4fa3", "#38e1ff", "#ffd36e", "#ff7a59"]
    for i in range(n):
        ops = [grad(["#0b0f30", "#251450", "#4a1660"], [0, 0, W, H])]
        for k in range(14):
            x = ((k * 173 - i * 48) % 900) - 90
            ops.append(ell(x, 150 + (k * 97) % 900, 26 + (k * 7) % 36, 26 + (k * 7) % 36, cols[k % 4], opacity=0.28))
        # куртка и шея
        ops += [shape([(282, 730), (408, 700), (432, 940), (262, 950)], "skin"),
                blob([(290, 735), (405, 704), (412, 790), (320, 812)], "skin_sh"),
                blob([(60, 1300), (100, 1010), (220, 905), (300, 930), (420, 900), (520, 970), (600, 1300)], "teal"),
                blob([(70, 1300), (110, 1020), (210, 925), (190, 1100), (170, 1300)], "teal_d"),
                shape([(300, 930), (360, 1010), (420, 900), (440, 912), (365, 1040)], "teal_d")]
        # волосы сзади — развеваются
        for s in range(5):
            y0 = 430 + s * 38
            spine = [(260 - k * 34, y0 + k * 6 + 22 * math.sin(k * 0.8 - i * 1.1 + s)) for k in range(9)]
            ops.append(shape(ribbon(spine, 24, 3), "hair" if s % 2 else "hair_sh"))
        # голова в профиль (смотрит вправо)
        ops.append(blob([(330, 380), (430, 420), (468, 470), (476, 520), (506, 560), (500, 578), (480, 590),
                         (490, 612), (478, 626), (486, 642), (470, 690), (420, 725), (380, 730), (300, 760),
                         (240, 640), (225, 520), (250, 430)], "skin"))
        ops.append(blob([(296, 520), (346, 556), (356, 650), (330, 722), (292, 745), (262, 640)], "skin_sh"))
        ops.append(blob([(318, 548), (342, 552), (348, 600), (326, 612), (312, 590)], "#e08c6a"))
        ops.append(blob([(240, 610), (222, 480), (262, 395), (342, 366), (425, 382), (460, 425), (442, 452),
                         (380, 438), (330, 470), (300, 540), (288, 620)], "hair"))
        ops.append(blob([(262, 600), (250, 490), (290, 420), (330, 410), (300, 470), (285, 560)], "hair_sh"))
        # очки, бровь, губы
        ops += [line([(436, 512), (330, 548)], "#140a1a", 5, smooth=False),
                grad(["#ff4fa3", "#2b0f40", "#38e1ff"], pts=[(428, 505), (506, 499), (514, 520), (502, 549),
                                                           (452, 553), (432, 534)], angle=25, smooth=True),
                line([(428, 504), (508, 498)], "#140a1a", 5),
                line([(446, 488), (474, 482), (500, 484)], "#5a3020", 5, "brush"),
                blob([(478, 610), (493, 616), (490, 627), (478, 633), (475, 621)], "red"),
                line([(492, 582), (482, 590)], "skin_sh", 3, smooth=False)]
        # блик пролетающего фонаря
        bx = 980 - (i % 12) * 115
        ops.append(shape([(bx, 0), (bx + 120, 0), (bx - 160, H), (bx - 280, H)], "#ffd9a0", opacity=0.22, layer="over"))
        D.append(ops)
    return scene(D)


# ------------------------------------------------------------------ 5. телефон в руках

MSGS = [(2, "left", "ты где?"), (6, "right", "еду к тебе"), (10, "left", "за тобой хвост"), (14, "right", "знаю. держись")]


def bubble(side, msg, y, pop):
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20) if Path(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").exists() else None
    tw = f.getlength(msg) if f else len(msg) * 11
    w, h = tw + 30, 40
    x = 250 if side == "left" else 480 - w
    col = "#3a3550" if side == "left" else "pink"
    inner = [shape(rrect_pts(x, y, w, h, 16), col), text(msg, x + 15, y + h / 2, 20, "white", anchor="lm", font="regular")]
    cx = x if side == "left" else x + w
    return group(inner, at=(cx, y + h), pivot=(cx, y + h), scale=pop)


def shot_phone(n=18):
    D = []
    for i in range(n):
        ops = [grad(["#1a1033", "#3b1550"], [0, 0, W, H]), glow(120, 300, 500, "#38e1ff", 0.18),
               glow(620, 1000, 600, "#ff4fa3", 0.22)]
        inner = [blob([(140, 830), (260, 760), (330, 860), (320, 1060), (200, 1160), (110, 1050)], "skin"),
                 blob([(140, 1000), (230, 1010), (310, 960), (320, 1060), (200, 1160), (120, 1060)], "skin_sh"),
                 shape(rrect_pts(220, 280, 290, 600, 42), "#0d0c12"),
                 grad(["#1b1f3b", "#2b1650"], pts=rrect_pts(233, 296, 264, 568, 30)),
                 text("23:47", 262, 314, 15, "white", font="bold"),
                 text("Мия", 365, 352, 22, "white", anchor="mm", font="bold"),
                 rect(245, 375, 240, 1, "#ffffff", opacity=0.25)]
        y = 395
        for at, side, msg in MSGS:
            if i >= at:
                inner.append(bubble(side, msg, y, 0.8 if i == at else 1.0))
                y += 52
            elif side == "left" and i >= at - 2:
                inner += [ell(270 + 12 * k, y + 20, 4, 4, "white", opacity=0.4 + 0.6 * ((i + k) % 3 == 0)) for k in range(3)]
                break
        keys = [(242 + c * 24, 700 + r * 36, 20, 30) for r in range(4) for c in range(10) if not (r == 3 and c in (0, 9))]
        inner += [rect(233, 690, 264, 174, "#15132a"), {"op": "shape", "path": rects_path(keys), "color": "#2c2848"}]
        inner += [blob([(206, 560), (232, 552), (240, 586), (210, 590)], "skin"),
                  blob([(204, 622), (232, 612), (240, 646), (208, 652)], "skin"),
                  blob([(206, 684), (232, 676), (238, 708), (210, 712)], "skin_sh")]
        tap = any(i == at - 1 for at, side, _ in MSGS if side == "right")
        thumb = [blob([(560, 1030), (520, 960), (470, 880), (440, 800), (452, 780), (480, 790), (530, 860), (600, 950)], "skin"),
                 blob([(452, 782), (470, 776), (484, 800), (462, 808)], "skin_hi"),
                 line([(500, 880), (515, 870)], "crease", 2, "pencil")]
        inner += [blob([(430, 1300), (470, 1010), (560, 950), (650, 1050), (640, 1300)], "skin"),
                  blob([(560, 950), (650, 1050), (640, 1300), (590, 1300), (600, 1060)], "skin_sh"),
                  group(thumb, at=(560, 1030), pivot=(560, 1030), rot=7 if tap else 0)]
        ops.append(group(inner, at=(360, 640), pivot=(360, 640), rot=-8 + 1.2 * math.sin(i * 0.7)))
        D.append(ops)
    return scene(D)


# ------------------------------------------------------------------ 6. мигалки в зеркале заднего вида

def police(phase):
    red, blue = ("#ff2a3a", "#2a6bff") if phase else ("#5a1520", "#152a66")
    return [
        glow(-40, -48, 280, "#ff2a3a", 0.75 if phase else 0.15), glow(40, -48, 280, "#2a6bff", 0.15 if phase else 0.75),
        shape([(-150, 40), (-130, -10), (-90, -40), (90, -40), (130, -10), (150, 40), (150, 72), (-150, 72)], "#1b1d2e"),
        shape([(-120, -8), (120, -8), (138, 36), (-138, 36)], "#e8e8f0"),
        shape([(-86, -38), (86, -38), (106, -12), (-106, -12)], "#3a4a7a"),
        rect(-72, -56, 144, 14, "#222233"), ell(-38, -49, 30, 7, red), ell(38, -49, 30, 7, blue),
        rect(-52, 40, 104, 16, "#111118"), glow(-108, 18, 130, "#ffffff", 0.55), glow(108, 18, 130, "#ffffff", 0.55),
        ell(-108, 18, 20, 9, "#ffffff"), ell(108, 18, 20, 9, "#ffffff"),
    ]


def shot_mirror(n=24):
    D = []
    gx, gy, gw, gh = 50, 330, 620, 300           # стекло зеркала
    for i in range(n):
        t = i / (n - 1)
        ph = i % 2 == 0
        light = "#ff2a3a" if ph else "#2a6bff"
        ops = [grad(["#0b0d2e", "#2a1550"], pts=[(0, 0), (720, 0), (720, 760), (0, 820)]),
               glow(360, 790, 900, "#ff4f7b", 0.22),
               shape([(0, 810), (720, 750), (720, 1280), (0, 1280)], "#0d0a16"),
               line([(0, 812), (720, 752)], "#ff4fa3", 3, opacity=0.5, smooth=False),
               shape([(0, 0), (70, 0), (20, 820), (0, 820)], "#07060d"), shape([(720, 0), (650, 0), (700, 760), (720, 760)], "#07060d"),
               line([(360, -10), (360, 330)], "#0a0910", 24, smooth=False),
               shape(rrect_pts(gx - 18, gy - 16, gw + 36, gh + 32, 40), "#0a090f"),
               line([(gx - 6, gy - 6), (gx + gw + 6, gy - 6)], "#3a3150", 3, opacity=0.8, smooth=False)]
        glass = [grad(["#241b55", "#0a0917"], [gx, gy, gw, gh]),
                 shape([(150, gy + gh), (570, gy + gh), (380, 450), (340, 450)], "#15121f"),
                 line([(360, 458), (360, gy + gh)], "#f3d27a", 4, opacity=0.6, smooth=False)]
        glass += [ell(80 + k * 82, 445 - (k % 3) * 10, 38, 50, "#0c0a18") for k in range(8) if k not in (3, 4)]
        glass += [glow(80 + k * 82, 440, 60, "#ffd58a", 0.25) for k in (1, 6)]
        s = 0.35 + 1.15 * t * t
        glass.append(group(police(ph), at=(360 + 10 * math.sin(i * 0.9), 470 + 60 * t), scale=s))
        ops.append(group(glass, clip=[gx, gy, gw, gh]))
        ops.append(shape([(gx + 30, gy), (gx + 150, gy), (gx + 60, gy + gh), (gx - 10, gy + gh)], "#ffffff", opacity=0.05))
        ops.append(rect(0, 0, W, H, light, opacity=0.14, layer="over"))
        # руль и руки
        ops += [line([(10, 1330), (90, 1150), (360, 1075), (630, 1150), (710, 1330)], "#1c1628", 80),
                line([(50, 1215), (130, 1110), (360, 1042), (590, 1110), (670, 1215)], "#3a3150", 6)]
        for sx in (1, -1):
            cx = 360 - sx * 205
            jit = 2.5 * math.sin(i * 2.3 + sx)
            hand = [blob([(-78, 40), (-70, -10), (-30, -40), (40, -40), (78, -6), (70, 50), (0, 66)], "skin")]
            for k in range(4):  # пальцы обхватывают руль
                fx = -48 + k * 31
                hand += [ell(fx, -30 + abs(k - 1.5) * 4, 16, 22, "skin"), ell(fx + 3, -18 + abs(k - 1.5) * 4, 12, 9, "skin_sh"),
                         ell(fx - 4, -44 + abs(k - 1.5) * 4, 7, 4, "skin_hi")]
            hand += [blob([(-78, 30), (70, 40), (66, 54), (0, 68), (-76, 50)], "skin_sh"),
                     blob([(40, -10), (88, -30), (100, -10), (70, 20)], "skin"),
                     glow(0, -20, 170, light, 0.3)]
            ops.append(group(hand, at=(cx, 1095 + jit), scale=[sx, 1]))
        D.append(ops)
    return scene(D)


# ------------------------------------------------------------------ 7. силуэт идёт на фоне солнца

SKY_WALK = ["#2b0f4f", "#7a1a6a", "#e2386d", "#ff8a4a", "#ffd07a"]


def walk_figure(p, near, far, rim):
    def leg(q, hip):
        th = 26 * math.sin(2 * math.pi * q)
        swing = math.cos(2 * math.pi * q)
        kn = 6 + 52 * max(0.0, swing) ** 1.2
        a = math.radians(th)
        knee = (hip[0] + 140 * math.sin(a), hip[1] + 140 * math.cos(a))
        b = math.radians(th - kn)
        ank = (knee[0] + 134 * math.sin(b), knee[1] + 134 * math.cos(b))
        f = math.radians(6 + 30 * max(0.0, swing))
        toe = (ank[0] + 40 * math.cos(f), ank[1] + 40 * math.sin(f))
        return knee, ank, toe

    hip0 = (360, 0)
    legs = [leg(p + 0.5, hip0), leg(p, hip0)]  # дальняя, ближняя
    low = max(l[1][1] for l in legs)
    hy = 1140 - low
    hip = (360, hy)
    legs = [leg(p + 0.5, hip), leg(p, hip)]
    lean = math.radians(5)
    sh = (hip[0] + 150 * math.sin(lean), hip[1] - 150 * math.cos(lean) + 3 * math.cos(4 * math.pi * p))

    def arm(q):
        ua = math.radians(-24 * math.sin(2 * math.pi * q))
        el = (sh[0] + 100 * math.sin(ua), sh[1] + 100 * math.cos(ua))
        fa = ua + math.radians(18 + 22 * max(0.0, -math.sin(2 * math.pi * q)))
        wr = (el[0] + 92 * math.sin(fa), el[1] + 92 * math.cos(fa))
        return el, wr

    def limb_ops(lg, c):
        knee, ank, toe = lg
        return [shape(capsule(hip, knee, 33, 21), c), shape(capsule(knee, ank, 20, 11), c),
                shape(capsule(ank, toe, 10, 6), c)]

    def arm_ops(am, c):
        el, wr = am
        return [shape(capsule(sh, el, 13, 10), c), shape(capsule(el, wr, 9, 7), c), ell(wr[0] + 3, wr[1] + 6, 8, 12, c)]

    hx, hy_ = hip
    sx, sy = sh
    ux, uy = sx - hx, sy - hy_
    L = math.hypot(ux, uy)
    fx, fy = -uy / L, ux / L  # «вперёд» поперёк спины
    if fx < 0:
        fx, fy = -fx, -fy
    prof = [(1.02, 12), (0.86, 30), (0.74, 35), (0.63, 22), (0.45, 17), (0.25, 26), (0.04, 30), (-0.06, 14),
            (-0.04, -36), (0.2, -32), (0.5, -19), (0.8, -22), (1.0, -16)]
    torso = [(hx + u * ux + o * fx, hy_ + u * uy + o * fy) for u, o in prof]
    hc = (sx + 10, sy - 58)
    tail = [(hc[0] - 22, hc[1] - 4)] + [(hc[0] - 22 - k * 17, hc[1] - 2 + k * 22 + 9 * math.sin(2 * math.pi * p * 2 - k * 0.7))
                                         for k in range(1, 6)]
    head = [shape(capsule((sx + 2, sy + 4), (hc[0] + 2, hc[1] + 20), 14, 12), near),
            ell(hc[0], hc[1], 27, 32, near),
            shape([(hc[0] + 24, hc[1] - 6), (hc[0] + 40, hc[1] + 10), (hc[0] + 26, hc[1] + 16)], near),
            shape(ribbon(tail, 13, 3), near)]
    body = [blob(torso, near)] + head + limb_ops(legs[1], near) + arm_ops(arm(p), near)

    far_ops = limb_ops(legs[0], far) + arm_ops(arm(p + 0.5), far)
    rim_ops = group([blob(torso, rim)] + [dict(h) for h in head[:2]] + limb_ops(legs[1], rim) + arm_ops(arm(p), rim), at=(-5, -3))
    for o in rim_ops["ops"]:
        o["color"] = rim
    return far_ops + [rim_ops] + body


def shot_walk(n=24):
    D = []
    for i in range(n):
        p = (i % 8) / 8
        ops = [grad(SKY_WALK, [0, 0, W, 905], bands=11),
               grad(["#ffe58a", "#ff6f7a"], pts=circle_pts(360, 800, 250), bands=6)]
        for k in range(6):
            y = 740 + k * 28
            ops.append(grad(SKY_WALK, pts=[(100, y), (620, y), (620, y + 3 + k * 2), (100, y + 3 + k * 2)],
                            span=[0, 905], bands=11))
        ops += palm((95, 908), (130, 640), "#1a0b2e", sway=3 * math.sin(i * 0.4), s=0.7, bend=15)
        ops += palm((650, 908), (600, 610), "#1a0b2e", sway=3 * math.sin(i * 0.4 + 1), s=0.8, bend=-25)
        ops += [rect(0, 900, W, 380, "#1a0b2e"), rect(0, 898, W, 4, "#ff7ab8")]
        ph = (i * 0.25) % 1
        for k in range(12):
            z = (k + 1 - ph) / 12
            y = 900 + 380 * z * z
            ops.append(line([(0, y), (W, y)], "#ff4fa3", 1.5 + 2 * z, opacity=0.35 + 0.5 * z, smooth=False))
        ops += [line([(360 + k * 34, 900), (360 + k * 300, 1290)], "#ff4fa3", 2, opacity=0.55, smooth=False)
                for k in range(-7, 8)]
        ops.append(ell(370, 1190, 150, 14, "#070310", opacity=0.7))
        ops.append(group(walk_figure(p, "#0c0614", "#26113a", "#ff5fa0"), at=(360, 1185), pivot=(360, 1140), scale=1.3))
        D.append(ops)
    return scene(D)


# ------------------------------------------------------------------ 8. крупный план: очки вниз, подмигнуть

def eye(cx, cy, closed, look):
    if closed:
        return [line([(cx - 30, cy), (cx, cy + 9), (cx + 30, cy)], "#1a0e10", 6, "brush")]
    return [blob([(cx - 34, cy + 2), (cx - 10, cy - 14), (cx + 18, cy - 12), (cx + 34, cy + 2), (cx + 8, cy + 12),
                  (cx - 18, cy + 11)], "#fbf1ea"),
            ell(cx + look, cy, 12, 13, "#6b3a22"), ell(cx + look, cy, 5, 6, "#140a0a"),
            ell(cx + look + 4, cy - 4, 3, 3, "#ffffff"),
            line([(cx - 38, cy + 2), (cx - 12, cy - 15), (cx + 18, cy - 14), (cx + 38, cy)], "#1a0e10", 6, "brush"),
            line([(cx - 20, cy + 12), (cx + 14, cy + 12)], "#a0563f", 2, "pencil")]


def shot_face(n=18):
    D = []
    for i in range(n):
        g = ease_inout(clamp01((i - 3) / 6))            # очки сползают
        brow = ease_out(clamp01((i - 9) / 2)) * 12      # бровь вверх
        smirk = ease_out(clamp01((i - 10) / 2))
        wink = i in (13, 14)
        ops = [rect(0, 0, W, H, "#a8001a"), glow(360, 560, 900, "#e0203a", 0.5 + 0.1 * math.sin(i * 2.1))]
        ops += [blob([(190, 720), (180, 520), (230, 380), (360, 320), (490, 380), (540, 520), (530, 720),
                      (480, 780), (240, 780)], "hair_sh"),
                blob([(60, 1300), (110, 1070), (280, 995), (440, 995), (610, 1070), (660, 1300)], "teal"),
                blob([(280, 995), (360, 1100), (440, 995), (420, 1300), (300, 1300)], "white"),
                blob([(60, 1300), (110, 1070), (220, 1020), (200, 1300)], "teal_d"),
                shape([(300, 790), (420, 790), (440, 1010), (280, 1010)], "skin"),
                blob([(300, 780), (420, 780), (416, 860), (306, 870)], "skin_sh"),
                blob([(250, 520), (270, 440), (360, 410), (450, 440), (470, 520), (462, 640), (430, 732),
                      (360, 790), (290, 732), (258, 640)], "skin"),
                blob([(452, 450), (470, 520), (462, 640), (430, 732), (384, 776), (422, 650), (432, 540)], "skin_sh"),
                glow(300, 660, 70, "#ff6f7a", 0.35), glow(430, 660, 70, "#ff6f7a", 0.3)]
        ops += eye(315, 572, wink, 2)
        ops += eye(405, 572, False, 2)
        ops += [line([(282, 528 - brow * 0.2), (318, 516 - brow * 0.3), (346, 524 - brow * 0.2)], "#6a3a1e", 8, "brush"),
                line([(376, 524 - brow), (404, 512 - brow * 1.2), (440, 522 - brow)], "#6a3a1e", 8, "brush"),
                blob([(366, 590), (374, 646), (388, 660), (362, 664)], "skin_sh"),
                line([(346, 662), (354, 666)], "crease", 3, smooth=False), line([(372, 666), (380, 662)], "crease", 3, smooth=False),
                blob([(318, 704), (344, 692), (360, 698), (376, 692), (402 + 4 * smirk, 700 - 8 * smirk), (360, 712)], "red"),
                blob([(324, 707), (398 + 3 * smirk, 703 - 6 * smirk), (382, 726), (340, 726)], "#a3122f"),
                line([(328, 707), (360, 711), (398 + 3 * smirk, 703 - 6 * smirk)], "#5a0a1a", 3)]
        ops += [blob([(238, 540), (232, 440), (300, 362), (400, 352), (482, 412), (488, 510), (452, 454), (380, 430),
                      (320, 446), (272, 488)], "hair"),
                blob([(250, 470), (300, 400), (360, 386), (330, 430), (280, 470)], "#ffe2a8"),
                ell(360, 332, 74, 46, "hair"), ell(372, 322, 40, 20, "#ffe2a8"),
                line([(395, 300), (452, 248)], "#e0103a", 6, smooth=False),
                shape(ribbon([(252, 480), (238, 560), (244, 650), (232, 730)], 14, 4), "hair"),
                shape(ribbon([(470, 480), (484, 560), (478, 650), (490, 720)], 14, 4), "hair_sh")]
        lens = []
        for cx in (315, 405):
            pts = [(cx - 46, 548), (cx + 42, 546), (cx + 44, 580), (cx + 24, 604), (cx - 26, 606), (cx - 46, 584)]
            lens += [grad(["#ff4fa3", "#1a0a2a", "#38e1ff"], pts=pts, angle=30, smooth=True),
                     line(pts + [pts[0]], "#120812", 5)]
            lens.append(line([(cx - 30, 560), (cx - 14, 556)], "#ffffff", 3, opacity=0.6, smooth=False))
        lens.append(line([(357, 560), (363, 556)], "#120812", 5, smooth=False))
        ops.append(group(lens, at=(360, 572 + 78 * g), pivot=(360, 572), rot=-4 * g))
        D.append(ops)
    return scene(D)


# ------------------------------------------------------------------ 9. финальная надпись

def shot_title(n=4):
    D = []
    for i in range(n):
        ops = [grad(SKY_WALK, [0, 0, W, H], bands=14), glow(360, 900, 900, "#ffd07a", 0.4)]
        words = ["НОЧЬ.", "НЕОН.", "СВОБОДА."]
        for k, w in enumerate(words):
            y = 470 + k * 120 + (i % 2) * 2
            ops.append(text(w, 368 + 6, y + 6, 104, "#2b0f4f", anchor="mm", font="condensed", rot=-6, opacity=0.8))
            ops.append(text(w, 360 + (i % 2), y, 104, "#fff6ee", anchor="mm", font="condensed", rot=-6))
        ops.append(text("♪ flower is a hurricane", 360, 1120, 30, "#fff6ee", anchor="mm", font="regular", opacity=0.9))
        D.append(ops)
    return scene(D, hold=3)


# ------------------------------------------------------------------ монтаж

SHOTS = [  # имя, функция, камера (масштаб от→до, сдвиг y), вспышка, тряска
    ("sunset", shot_sunset, (1.0, 1.1, 0), False, 0),
    ("radio", shot_radio, (1.06, 1.0, 0), True, 0),
    ("drive", shot_drive, (1.03, 1.03, 0), True, 2),
    ("profile", shot_profile, (1.0, 1.07, -20), False, 1),
    ("phone", shot_phone, (1.0, 1.06, 0), True, 0),
    ("mirror", shot_mirror, (1.04, 1.12, 0), True, 7),
    ("walk", shot_walk, (1.0, 1.05, 0), True, 0),
    ("face", shot_face, (1.1, 1.0, 0), True, 0),
    ("title", shot_title, (1.0, 1.04, 0), True, 0),
]


def render_shot(name, fn, out, scale):
    d = out / name
    d.mkdir(parents=True, exist_ok=True)
    sc = d / "scene.json"
    sc.write_text(json.dumps(fn(), ensure_ascii=False))
    r = subprocess.run([sys.executable, str(ENGINE), "render", str(sc), "-o", str(d), "--sheet", "--scale", str(scale)],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode:
        raise SystemExit(f"{name}: {r.stderr.strip()}")
    return name, r.stdout.strip().splitlines()[0]


def post(out, scale):
    """Монтажные эффекты: наезд камеры, «удар» на склейке, вспышка, тряска, хроматика, зерно, виньетка."""
    fdir = out / "edit"
    if fdir.exists():
        shutil.rmtree(fdir)
    fdir.mkdir()
    rng = np.random.default_rng(3)
    Wf, Hf = int(W * scale), int(H * scale)
    yy, xx = np.mgrid[0:Hf, 0:Wf]
    vig = 1 - 0.45 * (((xx - Wf / 2) / (Wf / 2)) ** 2 + ((yy - Hf / 2) / (Hf / 2)) ** 2) ** 1.4 / 2
    vig = np.clip(vig, 0.5, 1)[..., None]
    n = 0
    for name, _, (s0, s1, py), flash, shake in SHOTS:
        frames = sorted((out / name / "frames").glob("*.png"))
        for k, fp in enumerate(frames):
            t = k / max(len(frames) - 1, 1)
            s = s0 + (s1 - s0) * ease_inout(t)
            s *= (1.12, 1.06, 1.02)[k] if k < 3 else 1.0
            ox, oy = (rng.uniform(-shake, shake) * scale, rng.uniform(-shake, shake) * scale) if shake else (0, 0)
            im = Image.open(fp).convert("RGB")
            cw, ch = Wf / s, Hf / s
            x0, y0 = (Wf - cw) / 2 + ox, (Hf - ch) / 2 + oy + py * scale * t
            x0, y0 = min(max(x0, 0), Wf - cw), min(max(y0, 0), Hf - ch)
            im = im.resize((Wf, Hf), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))
            a = np.asarray(im, float) / 255
            ca = max(1, int(2 * scale))
            a[..., 0] = np.roll(a[..., 0], ca, 1)
            a[..., 2] = np.roll(a[..., 2], -ca, 1)
            a = a * vig + rng.normal(0, 0.025, (Hf, Wf, 1))
            if flash and k == 0:
                a = a * 0.35 + 0.65
            n += 1
            Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(fdir / f"{n:04d}.png")
    mp4 = out / "edit.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(fdir / "%04d.png"),
                    "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-crf", "26", "-preset", "slow", str(mp4)], check=True, stdin=subprocess.DEVNULL)
    return n, mp4


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", default="out")
    ap.add_argument("--only", help="через запятую: " + ",".join(s[0] for s in SHOTS))
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--no-edit", action="store_true", help="только планы, без склейки")
    ap.add_argument("--edit-only", action="store_true", help="только склейка уже отрисованных планов")
    a = ap.parse_args()
    out = Path(a.out)
    todo = [] if a.edit_only else [s for s in SHOTS if not a.only or s[0] in a.only.split(",")]
    with ThreadPoolExecutor(4) as ex:
        for name, msg in ex.map(lambda s: render_shot(s[0], s[1], out, a.scale), todo):
            print(f"{name}: {msg}")
    if not a.no_edit and not a.only:
        n, mp4 = post(out, a.scale)
        print(f"монтаж: {n} кадров = {n / FPS:.1f} с → {mp4}")


if __name__ == "__main__":
    main()
