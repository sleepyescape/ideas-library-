#!/usr/bin/env python3
"""pxchar — пиксельный персонаж, нарисованный с нуля на сетке (без съёмки и без фильтров).

Правила взяты из разбора настоящих пиксельных работ и спрайтовых анимаций:
  • холст 160×160 — лицо занимает почти половину кадра;
  • кожа — почти один ровный тон; объём даёт свет (пятна солнца сквозь листву), румянец шахматкой,
    тень под чёлкой и на шее, а не «фотографическая» светотень;
  • волосы — плоская тёмная масса, пряди — линии в 1 px, чёлка — острые клинья с просветами кожи;
  • глаз ~15×9 px: толстое верхнее веко со «стрелкой», радужка темнее сверху и светлее снизу,
    два блика, белок не чисто белый; нос 1–2 px, рот 4–6 px;
  • анимация как в спрайтах: 12 кадров/с, кадры держатся по 2 («на двойках»), дыхание — сдвиг на 1 px,
    моргание 3 кадра (полу/закрыт/полу), пряди догоняют голову с запаздыванием к кончикам,
    свет и листва движутся медленно и ступеньками.

  pxchar.py -o out --dur 6                       # out/pxchar.mp4 + out/sheet.png + out/frame_1x.png
  pxchar.py -o out --audio line.wav              # рот по громкости голоса, звук в ролике
  pxchar.py -o out --look dusk --eyes amber --hair-accent "#3f8f8a"
"""
import argparse
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np

W = H = 160


def hx(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (4, 2, 0)], np.uint8)  # BGR


LOOKS = {
    # палитры сняты с референсов (лес днём), сумерки и ночь — со сдвигом оттенка тени в холод
    "forest": dict(
        bg=["#1c212d", "#223141", "#2b4d55", "#3e6562", "#5ba065", "#8ec675", "#c3d590", "#f4ebc7"],
        skin=["#5a4a55", "#68575f", "#766a6c", "#957a7a", "#a88583", "#d8ab99", "#fadfd0"],
        hair=["#16181f", "#1c212d", "#223141", "#2b4d55", "#3e6562"],
        blush="#b07877", mouth="#6c4e5a", mouth_in="#4a2c38", tongue="#b0606a",
        sclera="#f2dcd6", sclera_sh="#a8a2a6", lash="#16181f", strap="#b2aca7",
        sun=1.0),
    "dusk": dict(
        bg=["#1a1424", "#2a1f3a", "#40305a", "#6a4a78", "#a0607a", "#d88a78", "#f0b48a", "#ffe0b0"],
        skin=["#4a3048", "#5e3c58", "#7a4e66", "#a0687a", "#c08884", "#eab494", "#ffd8b8"],
        hair=["#141020", "#1e1630", "#2c2044", "#46305e", "#6a4a78"],
        blush="#d07a80", mouth="#7a3c50", mouth_in="#3e1e30", tongue="#c0606a",
        sclera="#f6dccc", sclera_sh="#a890a0", lash="#141020", strap="#c8a8b0",
        sun=0.8),
    "night": dict(
        bg=["#05070d", "#0b1220", "#122036", "#1a3350", "#26506e", "#3a7890", "#6ab0b8", "#c8f0e8"],
        skin=["#1e2236", "#2a3048", "#3a4460", "#52607e", "#6e7c9a", "#9aaec4", "#d0e4ee"],
        hair=["#05070d", "#0b0f1c", "#141c30", "#1e2c48", "#2e4a6a"],
        blush="#7a7aa0", mouth="#3a3a58", mouth_in="#14142a", tongue="#6a5a80",
        sclera="#c8d8e8", sclera_sh="#6a7a98", lash="#05070d", strap="#7a8aa8",
        sun=0.45),
}
EYES = {
    "red": ["#4a2032", "#7a2c3a", "#b54448", "#e0705f"],
    "amber": ["#4a2a1a", "#8a4a20", "#c8802c", "#f0c060"],
    "teal": ["#14303a", "#1e5a60", "#2e8a86", "#7ad0c0"],
    "violet": ["#2a1a40", "#4a2a6a", "#7a4aa0", "#c09ae0"],
}


S, CX, CY, OY = 1.25, 80.0, 60.0, 46.0   # рисуем в «эскизных» координатах, укрупняем голову на холсте


def T(x, y):
    return (x - CX) * S + CX, (y - CY) * S + OY


def bez(p0, p1, p2, n=24):
    t = np.linspace(0, 1, n)[:, None]
    c = (1 - t) ** 2 * np.array(p0, float) + 2 * (1 - t) * t * np.array(p1, float) + t ** 2 * np.array(p2, float)
    return np.stack(T(c[:, 0], c[:, 1]), 1)


def poly(mask, pts, v=1, raw=False):
    pts = np.array(pts, float)
    if not raw:
        pts = np.stack(T(pts[:, 0], pts[:, 1]), 1)
    cv2.fillPoly(mask, [np.round(pts).astype(np.int32)], v, lineType=cv2.LINE_8)


def ti(x, y):
    a, b = T(x, y)
    return int(round(a)), int(round(b))


def value_noise(h, w, cell, rng, aniso=(1.0, 1.0)):
    gh, gw = int(h / cell / aniso[1]) + 3, int(w / cell / aniso[0]) + 3
    g = rng.random((gh, gw)).astype(np.float32)
    return cv2.resize(g, (int(gw * cell * aniso[0]), int(gh * cell * aniso[1])), interpolation=cv2.INTER_CUBIC)


class PxChar:
    def __init__(self, look="forest", eyes="red", accent="#6d2555", seed=7):
        L = LOOKS[look]
        self.L = L
        self.bg = np.array([hx(c) for c in L["bg"]])
        self.sk = np.array([hx(c) for c in L["skin"]])
        self.hr = np.array([hx(c) for c in L["hair"]])
        self.iris = [hx(c) for c in EYES[eyes]]
        a = hx(accent).astype(np.float32)
        self.acc = [np.clip(a * 0.65, 0, 255).astype(np.uint8), a.astype(np.uint8), np.clip(a * 1.35 + 20, 0, 255).astype(np.uint8)]
        rng = np.random.default_rng(seed)
        # листва: крупные «гроздья» + мелкая листва, вытянутые по диагонали; большой запас для движения
        P = 40
        n1 = value_noise(H + P, W + P, 22, rng, (1.4, 0.8))[:H + P, :W + P]
        n2 = value_noise(H + P, W + P, 7, rng)[:H + P, :W + P]
        n3 = value_noise(H + P, W + P, 3, rng)[:H + P, :W + P]
        self.leaf = n1 * 0.6 + n2 * 0.3 + n3 * 0.1
        self.dap = value_noise(H + P, W * 2 + P, 9, rng, (2.4, 0.7))[:H + P, :W * 2 + P]
        self.spark = rng.random((H, W))
        self.P = P

    # --- тон по лесенке: шахматка только в узкой полосе на стыке
    @staticmethod
    def steps(v, n, band=0.1):
        x = np.clip(v, 0, 0.999) * n
        i = np.floor(x).astype(np.int32)
        f = x - i
        yy, xx = np.mgrid[0:v.shape[0], 0:v.shape[1]]
        chk = ((yy + xx) & 1).astype(bool)
        up = (f > 1 - band) & chk
        dn = (f < band) & chk
        return np.clip(i + up - dn, 0, n - 1)

    def background(self, t):
        P = self.P
        sx = int(round(P / 2 + 3 * math.sin(t * 0.35)))          # листва качается ступеньками по 1 px
        sy = int(round(P / 2 + 1.5 * math.sin(t * 0.27 + 1)))
        lf = self.leaf[sy:sy + H, sx:sx + W]
        lit = self.leaf[sy - 2:sy - 2 + H, sx - 2:sx - 2 + W]
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        glow = np.exp(-(((xx - 8) / 55) ** 2 + ((yy - 120) / 60) ** 2))   # светлое пятно неба/поляны слева внизу
        v = (lf - 0.15) * 1.25 + (lf - lit) * 2.4 * self.L["sun"] + glow * 0.9 - yy / H * 0.1
        n = len(self.bg)
        idx = self.steps(v, n, 0.06)
        idx = cv2.medianBlur(idx.astype(np.uint8), 3).astype(np.int32)
        # блики на листьях — мерцают
        tw = (self.spark > 0.985) & (idx >= n - 4) & (((self.spark * 1000).astype(int) + int(t * 3)) % 5 == 0)
        idx[tw] = n - 1
        return idx

    def frame(self, t, mouth=0.0, blink=1.0, look=(0, 0), bob=0, sway=0.0):
        """t — время, с; mouth 0..1; blink 1=открыт; look — сдвиг радужки (px); bob — 0/1 px; sway — ветер в волосах."""
        mat = np.zeros((H, W), np.uint8)   # 0 фон 1 волосы сзади 2 лицо 3 тело 4 волосы спереди 5 акцент 6 бретелька
        b = bob
        hb = bob + (1 if sway > 0.6 else 0) * 0          # голова и тело двигаются вместе
        dx_t = lambda k: sway * k                         # кончики прядей отстают сильнее

        # волосы сзади: масса за головой и до плеч, справа длинная волна
        w1, w2, w3 = dx_t(1), dx_t(2.5), dx_t(4)
        # силуэт из кривых: слева прядями вниз, справа волна по ветру, кончики острые и неровные
        back = np.vstack([
            bez((50, 40 + b), (28, 60 + b), (27, 100 + b)),
            bez((27, 100 + b), (25 + w1, 130), (22 + w2, 156)),
            np.array([T(28 + w2, 150), T(31 + w2, 158), T(36 + w2, 149), T(42 + w2, 156), T(48 + w1, 146)]),
            bez((48 + w1, 146), (52, 124 + b), (56, 112 + b)),
            bez((104, 112 + b), (112 + w1, 128), (116 + w2, 150)),
            np.array([T(120 + w3, 156), T(126 + w3, 150), T(134 + w3, 158), T(142 + w3, 150), T(152 + w3, 156)]),
            bez((152 + w3, 156), (146 + w2, 110), (132 + w1, 78 + b)),
            bez((132 + w1, 78 + b), (124, 46 + b), (100, 34 + b)),
        ])
        poly(mat, back, 1, raw=True)
        poly(mat, [(50, 100 + b), (110, 100 + b), (118 + dx_t(2), 160), (44 + dx_t(1), 160)], 1)   # за шеей — волосы
        # выбившиеся пряди на фоне (ветер)
        for (r0, c1, tp, wd) in (((128, 70), (150, 92), (166, 112), 3), ((134, 96), (154, 118), (170, 138), 2.5),
                                 ((32, 80), (20, 104), (12, 128), 2)):
            tp = (tp[0] + dx_t(5), tp[1] + b)
            a1 = bez((r0[0], r0[1] + b), (c1[0] + dx_t(2), c1[1] + b), tp, 18)
            a2 = bez(tp, (c1[0] + dx_t(2) + wd, c1[1] + b - wd), (r0[0] + wd, r0[1] + b - wd), 18)
            poly(mat, np.vstack([a1, a2]), 1, raw=True)
        # тело: плечи, шея
        body = np.vstack([bez((8, 165), (20, 150), (50, 144)), bez((50, 144), (62, 141), (68, 134)),
                          bez((92, 134), (98, 141), (112, 144)), bez((112, 144), (140, 150), (152, 165))])
        poly(mat, body, 3, raw=True)
        neck_p = np.vstack([bez((70, 110 + b), (72, 126), (68, 140)), bez((92, 140), (88, 126), (91, 108 + b))])
        poly(mat, neck_p, 3, raw=True)
        # лицо: скулы, острый подбородок, лёгкий поворот 3/4 влево
        face = [(47, 58 + b), (46, 76 + b), (48, 90 + b), (53, 102 + b), (61, 112 + b), (71, 119 + b), (77, 122 + b),
                (83, 120 + b), (93, 112 + b), (102, 100 + b), (108, 86 + b), (110, 70 + b), (108, 54 + b), (78, 44 + b)]
        poly(mat, face, 2)
        # макушка
        crown = np.vstack([bez((42, 66 + b), (38, 30 + b), (78, 27 + b)), bez((78, 27 + b), (120, 28 + b), (116, 66 + b)),
                           bez((116, 66 + b), (80, 50 + b), (42, 66 + b))])
        poly(mat, crown, 4, raw=True)

        # чёлка: острые клинья разной длины, кончики качаются
        bangs = [  # (корень x, ширина, кончик x, кончик y)
            (46, 14, 44, 100), (54, 12, 53, 84), (61, 10, 60, 77), (68, 10, 67, 82), (75, 9, 75, 74),
            (82, 9, 83, 79), (89, 10, 90, 75), (96, 11, 98, 82), (103, 10, 106, 78), (110, 13, 112, 98)]
        for i, (rx, wd, tx, ty) in enumerate(bangs):
            L = (ty - 50) / 50
            sx = dx_t(1.2 * L) * (1 if i % 2 else 0.8)
            left = bez((rx - wd / 2, 48 + b), (rx - wd / 2 + (tx - rx) * 0.3, (48 + ty) / 2 + b), (tx + sx, ty + b), 16)
            right = bez((tx + sx, ty + b), (rx + wd / 2 + (tx - rx) * 0.5, (48 + ty) / 2 + b), (rx + wd / 2, 48 + b), 16)
            poly(mat, np.vstack([left, right]), 4, raw=True)
        # пряди у лица до ключиц
        for side, x0 in ((-1, 47), (1, 108)):
            tip = (x0 + side * 12 + dx_t(3), 146 + b)
            pts = np.vstack([bez((x0 - 6, 56 + b), (x0 - 4 - side * 3, 104 + b), tip, 24),
                             bez(tip, (x0 + 2 - side * 1, 104 + b), (x0 + 5, 56 + b), 24)])
            poly(mat, pts, 4, raw=True)
        # акцентная прядь: тонкий клин от макушки в чёлку
        acc = np.vstack([bez((70, 28 + b), (66, 50 + b), (69 + dx_t(0.8), 72 + b), 16),
                         bez((69 + dx_t(0.8), 72 + b), (70, 50 + b), (75, 28 + b), 16)])
        poly(mat, acc, 5, raw=True)

        # --- цвет
        img = self.bg[self.background(t)].copy()
        yy, xx = np.mgrid[0:H, 0:W]
        chk = ((yy + xx) & 1).astype(bool)
        sk, hr = self.sk, self.hr

        img[mat == 1] = hr[1]
        cy_ = T(0, 118 + b)[1]          # изнанка волос за шеей светлее и холоднее (как в референсе)
        img[(mat == 1) & (yy > cy_ + 1)] = hr[2]
        img[(mat == 1) & (np.abs(yy - cy_) <= 1) & chk] = hr[2]
        img[mat == 4] = hr[1]
        img[mat == 5] = self.acc[1]
        # кожа: один ровный тон
        skin = (mat == 2) | (mat == 3)
        img[skin] = sk[4]
        # тень на теневой стороне лица (свет слева сверху): полоса у правой щеки, шахматный стык
        ff = np.zeros((H, W), np.uint8)
        poly(ff, face, 1)
        dist = cv2.distanceTransform(ff, cv2.DIST_L1, 3)
        gy = (yy - T(0, 60 + b)[1]) / S
        shade = (mat == 2) & (xx > T(88, 0)[0]) & (dist < 4 + gy * 0.06)
        img[shade & (dist < 2.5 + gy * 0.06)] = sk[3]
        img[shade & chk & (dist >= 2.5 + gy * 0.06)] = sk[3]
        # шея в тени, под подбородком темнее
        nm = np.zeros((H, W), np.uint8)
        poly(nm, neck_p, 1, raw=True)
        neck = (mat == 3) & nm.astype(bool) & (yy < T(0, 138)[1])
        img[neck] = sk[3]
        jaw = cv2.dilate(ff, np.ones((6, 3), np.uint8), anchor=(1, 0)).astype(bool) & neck & ~ff.astype(bool)
        img[jaw] = sk[2]
        jaw = cv2.dilate(ff, np.ones((3, 3), np.uint8), anchor=(1, 0)).astype(bool) & neck & ~ff.astype(bool)
        img[jaw] = sk[1]
        under = cv2.dilate(ff, np.ones((10, 1), np.uint8), anchor=(0, 0)).astype(bool) & neck & (img[..., 0] == sk[3][0]) & chk
        img[under] = sk[2]
        # тень от чёлки на коже: 1–2 px под волосами
        hairf = ((mat == 4) | (mat == 1) | (mat == 5)).astype(np.uint8)
        hs = cv2.dilate(hairf, np.array([[1], [1], [1]], np.uint8), anchor=(0, 0)).astype(bool) & (mat == 2)
        img[hs] = sk[3]
        hs2 = cv2.dilate(hairf, np.array([[1], [1], [1], [1]], np.uint8), anchor=(0, 0)).astype(bool) & (mat == 2) & ~hs & chk
        img[hs2] = sk[3]

        # румянец шахматкой
        for cx, cy in (ti(62, 97 + b), ti(99, 97 + b)):
            e = ((xx - cx) / (9.0 * S)) ** 2 + ((yy - cy) / (4.5 * S)) ** 2
            img[(e < 1) & chk & (mat == 2)] = hx(self.L["blush"])
            img[(e < 0.45) & (mat == 2)] = hx(self.L["blush"])
        # контур лица в 1 px там, где кожа встречает шею — темнее своего тона
        er = cv2.erode(ff, np.ones((3, 3), np.uint8))
        edge = ff.astype(bool) & ~er.astype(bool) & (yy > T(0, 92 + b)[1]) & neck.__or__(mat == 2)
        img[edge & (mat == 2)] = sk[2]

        # пятна солнца сквозь листву: косые полосы, медленно плывут ступеньками
        if self.L["sun"] > 0:
            P = self.P
            ox = int(t * 2) % P
            hairm0 = (mat == 1) | (mat == 4)
            d = self.dap[P // 2:P // 2 + H, ox:ox + W]
            # одна косая полоса света через лицо (сверху-слева вниз-вправо) + пятно на плече — как в референсе
            drift = 3 * math.sin(t * 0.4)
            u = (xx - T(60 + drift, 0)[0]) * 0.75 - (yy - T(0, 70)[1]) * 0.66
            band = np.abs(u) < 9 + d * 8
            u2 = (xx - T(40, 0)[0]) * 0.6 - (yy - T(0, 150)[1]) * 0.8
            band2 = np.abs(u2) < 10 + d * 6
            sh = ((xx * 0.7 - yy * 0.7).astype(int) // 3) % 3 != 0      # ступенчатые «листья» внутри полосы
            hot = (band | band2) & (d > 0.42) & sh
            core = (band | band2) & (d > 0.58) & sh
            img[hot & skin] = sk[5]
            img[core & skin & (mat == 2)] = sk[6]
            img[core & (mat == 3) & ~neck] = sk[6]
            hsp = (d > 0.74) & sh & hairm0 & (self.spark > 0.55)
            img[hsp] = hr[2]
        # брови (видны в просветах чёлки)
        for x0, x1, y0 in ((56, 70, 70), (88, 101, 70)):
            for xd in np.linspace(x0, x1, int((x1 - x0) * S) + 1):
                x, y = ti(xd, y0 + b - 1.5 * math.sin((xd - x0) / (x1 - x0) * math.pi))
                if mat[y, x] == 2:
                    img[y, x] = sk[1]
        # нос и рот
        nx, ny = ti(81, 101 + b)
        img[ny, nx] = sk[2]
        img[ny + 1, nx - 1:nx + 1] = sk[3]
        img[ny - 1, nx - 2] = sk[5]
        self.draw_mouth(img, *ti(79, 110 + b), mouth)
        # глаза: ближний крупнее, дальний чуть уже
        self.draw_eye(img, *ti(63, 85 + b), 17 * S, blink, look, -1)
        self.draw_eye(img, *ti(95, 85 + b), 15 * S, blink, look, +1)

        # пряди: тонкие линии в волосах и блик-дуга на макушке
        hairm = (mat == 1) | (mat == 4)
        lines = []
        for i, (rx, wd, tx, ty) in enumerate(bangs):
            if i % 2 == 0:
                L = (ty - 50) / 50
                lines.append(bez((rx, 46 + b), (rx + (tx - rx) * 0.4, (46 + ty) / 2 + b), (tx + dx_t(1.2 * L) * 0.8, ty - 6 + b), 20))
        lines += [bez((124, 64 + b), (140 + dx_t(1), 100), (148 + dx_t(3), 146), 30),
                  bez((116, 80 + b), (124 + dx_t(1), 116), (128 + dx_t(4), 154), 30),
                  bez((34, 70 + b), (29, 110), (30 + dx_t(2), 150), 30),
                  bez((40, 84 + b), (36, 118), (40 + dx_t(1), 150), 30)]
        lm = np.zeros((H, W), np.uint8)
        for ln in lines:
            cv2.polylines(lm, [np.round(ln).astype(np.int32)], False, 1, 1, cv2.LINE_8)
        img[lm.astype(bool) & hairm] = hr[3]
        arc = bez((50, 40 + b), (78, 24 + b), (108, 38 + b), 60)
        for k, (x, y) in enumerate(np.round(arc).astype(int)):
            if 0 <= y < H and hairm[y, x] and (k % 9 > 1):
                img[y, x] = hr[3]
                if 16 < k < 44 and hairm[y + 1, x]:
                    img[y + 1, x] = hr[2]
        # акцент: светлая середина
        am = mat == 5
        e5 = am & ~cv2.erode(am.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        img[e5] = self.acc[0]
        cl = bez((72, 30 + b), (68, 50 + b), (69 + dx_t(0.8), 66 + b), 20)
        for x, y in np.round(cl).astype(int):
            if am[y, x]:
                img[y, x] = self.acc[2]

        # бретелька
        for p in bez((54, 160), (52, 150), (58, 140), 20):
            x, y = np.round(p).astype(int)
            if y < H and mat[y, x] == 3:
                img[y, x] = hx(self.L["strap"])

        return img

    def draw_eye(self, img, cx, cy, w, opn, look, side):
        """Глаз по разбору референса: серый белок со светлыми уголками, радужка на всю высоту (тёмная сверху),
        толстое веко с пучками ресниц и «стрелкой», складка века, короткое нижнее веко."""
        lash, scl, scl_sh = hx(self.L["lash"]), hx(self.L["sclera"]), hx(self.L["sclera_sh"])
        r = w / 2
        crease = self.sk[2]
        if opn < 0.3:   # закрыт: дуга вниз, ресницы к внешнему углу
            for x in range(int(cx - r), int(cx + r + 1)):
                u = (x - cx) / r
                y = int(round(cy + 1 + 1.6 * (1 - u * u) - side * u * 0.8))
                img[y, x] = lash
                if side * u > 0.2:
                    img[y - 1, x] = lash
            ox = int(round(cx + side * (r + 1)))
            img[int(cy), ox] = lash
            img[int(cy) - 1, ox + side] = lash
            return
        hh = 4.4 * opn * (w / 20)
        top = lambda u: cy - hh * math.sqrt(max(0, 1 - u * u)) - side * u * 1.4
        bot = lambda u: cy + 3.4 * (w / 20) * max(0, 1 - u * u) ** 0.6 - side * u * 0.4
        ix, iy = cx + look[0] - side * 0.8, cy + look[1] + 0.5
        rx, ry = r * 0.5, hh + 3.0
        for x in range(int(cx - r), int(cx + r + 1)):
            u = (x - cx) / r
            if abs(u) > 1:
                continue
            y0, y1 = int(round(top(u))), int(round(bot(u)))
            for y in range(y0, y1 + 1):
                # белок: серый, светлее в нижних уголках
                c = scl if (abs(u) > 0.62 and y >= y1 - 1) or (abs(u) > 0.78) else scl_sh
                if y <= y0:
                    c = scl_sh
                e = ((x - ix) / rx) ** 2 + ((y - iy) / ry) ** 2
                if e <= 1:
                    k = (y - top(u)) / max(1, y1 - top(u))
                    c = self.iris[0] if k < 0.35 else self.iris[1] if k < 0.55 else self.iris[2] if k < 0.85 else self.iris[3]
                    if abs(x - ix) < 1.0 and 0.2 < k < 0.7:      # вертикальный зрачок
                        c = self.iris[0]
                img[y, x] = c
        hx0, hy0 = int(round(ix - rx * 0.45)), int(round(top(0) + 2))
        img[hy0:hy0 + 2, hx0:hx0 + 2] = (250, 250, 255)
        img[int(round(iy + 2)), int(round(ix + rx * 0.5))] = (225, 225, 240)
        # верхнее веко 2 px, к внешнему углу 3 px; пучки ресниц сверху; «стрелка»
        for x in range(int(cx - r - 1), int(cx + r + 2)):
            u = max(-1, min(1, (x - cx) / r))
            y = int(round(top(u))) - 1
            out = side * u
            th = 3 if out > 0.3 else 2
            img[y:y + th, x] = lash
            if out > 0.1 and (x % 2 == 0):
                img[y - 1, x] = lash
            if -0.6 < u < 0.6:                                    # складка века
                img[int(round(top(u))) - 4, x] = crease
        ox = int(round(cx + side * (r + 1)))
        oy = int(round(top(side * 1.0)))
        for k in range(1, 5):
            img[oy - 1 + (k > 2), ox + side * k] = lash
        # нижнее веко: короткая линия у внешнего угла, через 1 px от белка
        for x in range(int(round(cx + side * r * 0.2)), int(round(cx + side * r)) + side, side):
            u = (x - cx) / r
            img[int(round(bot(u))) + 1, x] = self.sk[2]
        img[int(round(bot(side * 0.95))), int(round(cx + side * r))] = lash

    def draw_mouth(self, img, mx, my, m):
        c, cin, tg = hx(self.L["mouth"]), hx(self.L["mouth_in"]), hx(self.L["tongue"])
        if m < 0.15:
            img[my, mx - 2:mx + 3] = c
            img[my + 1, mx] = self.sk[3]
        elif m < 0.4:
            img[my, mx - 2:mx + 2] = cin
            img[my + 1, mx - 1:mx + 2] = tg
            img[my - 1, mx - 2:mx + 2] = c
        elif m < 0.7:
            img[my - 1, mx - 2:mx + 3] = c
            img[my:my + 2, mx - 2:mx + 3] = cin
            img[my + 2, mx - 1:mx + 2] = tg
            img[my + 3, mx - 1:mx + 2] = c
        else:
            img[my - 1, mx - 3:mx + 3] = c
            img[my, mx - 2:mx + 2] = (230, 228, 240)       # зубы
            img[my + 1:my + 3, mx - 3:mx + 3] = cin
            img[my + 3, mx - 2:mx + 2] = tg
            img[my + 4, mx - 2:mx + 2] = c


def envelope(path, fps, n):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    hop = int(16000 / fps)
    e = np.array([np.sqrt(np.mean(a[i * hop:(i + 1) * hop] ** 2)) if i * hop < len(a) else 0 for i in range(n)])
    return np.clip(e / (np.percentile(e, 95) + 1e-6), 0, 1)


def scripted_talk(n, fps, rng):
    """Слоги 2–4 кадра, паузы между фразами — как в разборе речи в анимации."""
    m = np.zeros(n)
    i = int(fps * 0.5)
    while i < n:
        for _ in range(rng.integers(3, 8)):
            if i >= n:
                break
            k = rng.integers(2, 4)
            m[i:i + k] = rng.choice([0.3, 0.55, 0.85], p=[0.4, 0.4, 0.2])
            i += k + rng.integers(0, 2)
        i += int(fps * rng.uniform(0.5, 1.2))
    return m


def upscale(img, s):
    return cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", default="pxchar_out")
    ap.add_argument("--dur", type=float, default=6)
    ap.add_argument("--fps", type=int, default=12)
    ap.add_argument("--look", default="forest", choices=list(LOOKS))
    ap.add_argument("--eyes", default="red", choices=list(EYES))
    ap.add_argument("--hair-accent", default="#6d2555")
    ap.add_argument("--audio", help="голос: рот по громкости, звук в ролик")
    ap.add_argument("--silent", action="store_true", help="не говорит, только живёт (дыхание, моргание, ветер)")
    ap.add_argument("--scale", type=int, default=6)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    out = Path(a.out)
    (out / "frames").mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    n = int(a.dur * a.fps)
    if a.audio:
        mouth = envelope(a.audio, a.fps, n)
        mouth = np.where(mouth < 0.12, 0, mouth)
    elif a.silent:
        mouth = np.zeros(n)
    else:
        mouth = scripted_talk(n, a.fps, rng)
    # моргания: каждые 2–4 с, 3 кадра
    blink = np.ones(n)
    i = int(a.fps * rng.uniform(0.8, 1.6))
    while i < n:
        blink[i:i + 3] = [0.5, 0.0, 0.5][:len(blink[i:i + 3])]
        i += int(a.fps * rng.uniform(2.0, 4.0))
    # взгляд: держится, потом резкий перевод (саккада)
    look = np.zeros((n, 2))
    cur = (0, 0)
    for i in range(n):
        if rng.random() < 0.04:
            cur = (int(rng.integers(-1, 2)), int(rng.integers(-1, 1)))
        look[i] = cur
    char = PxChar(a.look, a.eyes, a.hair_accent, a.seed)
    imgs = []
    for i in range(n):
        t = i / a.fps
        held = (i // 2) * 2 / a.fps                         # «на двойках»: тело и волосы меняются раз в 2 кадра
        bob = 1 if math.sin(held * 2 * math.pi / 3.2) > 0.3 else 0
        sway = 2.2 * math.sin(held * 2 * math.pi / 2.6) + 0.8 * math.sin(held * 2 * math.pi / 1.1)
        img = char.frame(t, mouth[i], blink[i], tuple(look[i]), bob, sway)
        imgs.append(img)
        cv2.imwrite(str(out / "frames" / f"{i:04d}.png"), img)
    cv2.imwrite(str(out / "frame_1x.png"), imgs[0])
    big = [upscale(im, a.scale) for im in imgs]
    pick = [big[k] for k in np.linspace(0, n - 1, 8).astype(int)]
    sheet = np.vstack([np.hstack([upscale(imgs[k], 3) for k in np.linspace(0, n - 1, 8).astype(int)[r * 4:(r + 1) * 4]]) for r in range(2)])
    cv2.imwrite(str(out / "sheet.png"), sheet)
    cv2.imwrite(str(out / "frame.png"), big[0])
    del pick
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(a.fps), "-i", str(out / "frames" / "%04d.png")]
    if a.audio:
        cmd += ["-i", a.audio, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-shortest"]
    cmd += ["-vf", f"scale=iw*{a.scale}:ih*{a.scale}:flags=neighbor", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-crf", "16", "-r", "24", str(out / "pxchar.mp4")]
    subprocess.run(cmd, check=True)
    print("готово:", out / "pxchar.mp4", out / "sheet.png")


if __name__ == "__main__":
    main()
