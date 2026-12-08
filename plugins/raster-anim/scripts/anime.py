#!/usr/bin/env python3
"""anime — аниме-персонаж, нарисованный с нуля, который поворачивается под любыми углами.

Голова — опорные точки с глубиной (2.5D, как модельный лист в студии): повороты yaw/pitch/roll
перерисовывают контур, глаза сжимаются на дальней стороне, центр лица уходит в сторону взгляда,
дальняя щека выходит за линию подбородка. Тени — нарисованные формы, линия — с нажимом.
Анимация по правилам рисованного аниме: ключевые позы с удержаниями, замах перед движением,
моргание на повороте головы, пряди догоняют голову, кадры «на двойках», рисунок «кипит».

  anime.py turnaround -o out            # лист поворотов (проверка модели)
  anime.py act -o out --dur 8           # сыгранная сцена: поворот, речь, наклон, улыбка → out/anime.mp4
  anime.py act -o out --audio voice.wav # рот по голосу
"""
import argparse
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np

from cel import Cel, View, boil, mix, rgb, spl, to8

PAL = {
    "day": dict(skin="#fbe4d6", skin_sh="#e9b3a6", skin_sh2="#d99a92", blush="#f08f8f", line="#5a3236",
                hair="#3a3352", hair_sh="#26213a", hair_hi="#6d6a9a", hair_line="#1c1828",
                iris="#3d7fb8", iris_dk="#1f3f6e", iris_lt="#8fd0ee", pupil="#14203a", sclera="#ffffff", lash="#2a1c26",
                shirt="#f4f1ec", shirt_sh="#c9c3d6", collar="#2f3f6e", tie="#c8414b", mouth="#8a3a44", tongue="#e5807f",
                rim="#fff6e8", bg_top="#9fc8e8", bg_bot="#f6e7cf"),
    "dusk": dict(skin="#f7cdb8", skin_sh="#c98f98", skin_sh2="#a8748a", blush="#f07a7a", line="#4a2632",
                 hair="#5a2f45", hair_sh="#3a1c30", hair_hi="#c0708a", hair_line="#22101e",
                 iris="#d0803a", iris_dk="#7a3a20", iris_lt="#ffd080", pupil="#301018", sclera="#fff2ea", lash="#2a1420",
                 shirt="#efe2dc", shirt_sh="#b89aae", collar="#3a2a4e", tie="#e0a040", mouth="#7a2f3e", tongue="#e0707a",
                 rim="#ffd8a0", bg_top="#5a4a8a", bg_bot="#f6b88a"),
}


# палитры под стили (поверх базовой): западный мульт — тёплые насыщенные цвета
STYLE_PAL = {
    "cartoon": dict(hair="#8a4422", hair_sh="#5e2a14", hair_hi="#c9753e", hair_line="#111111", skin="#ffd8b4", skin_sh="#f0a684",
                    iris="#2f9e57", iris_dk="#18603a", iris_lt="#8fe0a0", shirt="#ffd23f", shirt_sh="#e0a020", collar="#e04a3a",
                    tie="#2f6fd0", bg_top="#6ec6ff", bg_bot="#c8f0ff"),
    "film": dict(hair="#4a3a40", hair_sh="#33262f", hair_hi="#8a7480", line="#5a3a30", hair_line="#2e2026",
                 bg_top="#8fb8d8", bg_bot="#f3dcae"),
    "watercolor": dict(hair="#4c4a78", hair_sh="#353258", hair_hi="#8c8ac0", bg_top="#f4efe4", bg_bot="#f4efe4"),
    "pencil": dict(bg_top="#f3efe6", bg_bot="#f3efe6"),
    "manga": dict(bg_top="#fbfaf7", bg_bot="#fbfaf7", hair="#1a1a1e", hair_sh="#0a0a0c", hair_hi="#ffffff"),
}


def zf(x):  # кривизна лба: чем дальше от центра, тем глубже
    return 74 - x * x / 105.0


class Girl:
    def __init__(self, pal="day", seed=3, style="anime"):
        d = dict(PAL[pal])
        d.update(STYLE_PAL.get(style, {}))
        self.C = {k: rgb(v) for k, v in d.items()}
        self.style = style
        self.seed = seed
        # внешность: длина волос, своя чёлка, колючая макушка, глаза, брови, румянец
        self.hair_len = 1.0
        self.bang_spec = None
        self.spikes = []          # [(угол по кругу, высота, длина, ширина)] — колючие пряди на черепе
        self.eye_h = 1.0
        self.eye_w = 1.0
        self.brow_w = 1.0
        self.blush = True
        self.collar = "sailor"
        self.side_locks = True
        self.lashes = True
        self.hi_count = 13
        self.cap_rx = 104          # ширина черепа с волосами
        self.cap_low = 0           # до какой высоты спускаются волосы по бокам (меньше — короче)

    # ------------------------------------------------------------ модель
    @staticmethod
    def face_ring():
        R = [(0, -64, 74), (40, -58, 60), (70, -40, 36), (80, -10, 18), (79, 18, 12), (74, 42, 16), (62, 62, 28),
             (44, 79, 46), (22, 90, 62), (0, 95, 70)]
        L = [(-x, y, z) for x, y, z in R[::-1]][1:-1]
        return np.array(R + L, float)

    def bangs(self):
        if self.bang_spec:
            return self.bang_spec
        return self._bangs()

    @staticmethod
    def _bangs():
        # (корень x, кончик x, полуширина, кончик y)
        return [(-70, -84, 16, 36), (-50, -58, 14, -4), (-30, -34, 15, 2), (-10, -6, 14, -12), (10, 16, 15, -2),
                (30, 38, 14, -10), (50, 60, 14, 0), (70, 86, 16, 40)]

    def draw(self, cel, P, ox, oy, s, drawing=0, key=-1):
        """P — поза: yaw pitch roll (голова), body (поворот тела), blink, look(u,v), mouth, smile, brow, lag (пряди)."""
        C = self.C
        yaw, pitch, roll = P["yaw"], P["pitch"], P["roll"]
        V = View(yaw, pitch, roll, s, ox, oy, pivot=(0, 80, 0))
        VB = View(P.get("body", yaw * 0.4), 0, roll * 0.3, s, ox, oy, pivot=(0, 80, 0))
        sd = self.seed * 1000 + drawing
        B = lambda Q, a=0.5, k=0: boil(np.asarray(Q, float), a, sd + k)
        lw = 2.4 * s / 1.6
        lag = P.get("lag", 0.0)

        # --- волосы сзади (за телом)
        back = [(0, -124, -12), (52, -118, -22), (94, -90, -30), (112, -40, -40), (118, 40, -50), (122 + lag * 8, 130, -60),
                (114 + lag * 14, 200, -60), (88 + lag * 14, 214, -70), (60 + lag * 12, 196, -70), (30 + lag * 10, 214, -75), (0, 200, -80)]
        backL = [(-x if i else x, y, z) for i, (x, y, z) in enumerate(back)][::-1]
        hl_ = self.hair_len
        kx_ = self.cap_rx / 104 * (1 if hl_ > 0.5 else 0.82)
        back = [(x * kx_, y if y < -40 else -40 + (y + 40) * hl_, z) for x, y, z in back]
        bl = [(-x + lag * 20 * (y > 100), y, z) for x, y, z in back[1:]][::-1]
        ring = np.array(back + bl, float)
        hb = spl(V(B(ring, 0.6, 1)), closed=True, corners=(6, 8, 10, 12, 14), n=8)
        cel.fill(hb, C["hair_sh"])
        cel.line(hb, lw * 1.1, C["hair_line"], seed=sd + 2, closed=True, taper=(0, 0))

        # --- тело: плечи и рубашка
        torso = [(0, 150, 44), (34, 146, 30), (80, 166, 8), (122, 196, -6), (142, 250, -14), (150, 330, -18), (150, 420, -18),
                 (-150, 420, -18), (-150, 330, -18), (-142, 250, -14), (-122, 196, -6), (-80, 166, 8), (-34, 146, 30)]
        tb = spl(VB(B(torso, 0.5, 3)), closed=True, corners=(6, 7), n=8)
        neck = [(-25, 40, 10), (-26, 120, 14), (-30, 160, 18), (30, 160, 18), (26, 120, 14), (25, 40, 10)]
        nk = spl(V(B(neck, 0.4, 4)), closed=True, corners=(2, 3), n=6)
        cel.fill(nk, C["skin"])
        # тень на шее под подбородком (нарисованная форма)
        nsh = [(-30, 40, 12), (30, 40, 12), (30, 100 - 10 * pitch, 14), (8, 112, 16), (-14, 106, 16), (-30, 98, 14)]
        cel.shade(spl(V(nsh), closed=True, n=6), C["skin_sh"], nk)
        cel.line(nk[: len(nk) // 2], lw * 0.8, C["line"], seed=sd + 5)
        cel.line(nk[len(nk) // 2:], lw * 0.8, C["line"], seed=sd + 6)
        cel.fill(tb, C["shirt"])
        if self.collar == "jacket":
            # куртка нараспашку: футболка в вырезе, высокий воротник-стойка, лацканы, полоса на плече
            tee = [(-40, 148, 30), (0, 168, 46), (40, 148, 30), (46, 420, 30), (-46, 420, 30)]
            cel.shade(spl(VB(B(tee, 0.4, 7)), closed=True, corners=(0, 2, 3, 4), n=5), C["collar"], tb)
            cel.line(spl(VB([(-30, 160, 36), (0, 178, 46), (30, 160, 36)]), n=8), lw * 0.7, C["line"], seed=sd + 8, alpha=0.7)
            for sdx in (-1, 1):
                lap = [(sdx * 32, 132, 26), (sdx * 54, 140, 18), (sdx * 52, 200, 30), (sdx * 46, 420, 32), (sdx * 30, 420, 34), (sdx * 34, 190, 38), (sdx * 30, 150, 34)]
                lp_ = spl(VB(B(lap, 0.4, 8 + sdx)), closed=True, corners=(0, 1, 3, 4), n=5)
                cel.shade(lp_, C["shirt"], tb)
                cel.line(lp_, lw * 0.8, C["line"], closed=True, seed=sd + 14 + sdx, taper=(0, 0))
                st_ = [(sdx * 96, 172, 4), (sdx * 128, 210, -8), (sdx * 140, 260, -14)]
                cel.clip(tb)
                cel.line(spl(VB(st_), n=8), lw * 3.2, C["tie"], taper=(0, 0), seed=sd + 16 + sdx)
                cel.unclip()
            tsh = [(-key * 60, 150, 20), (-key * 90, 220, 0), (-key * 96, 300, 0), (-key * 90, 420, 0), (-key * 200, 420, 0), (-key * 200, 150, 0)]
            cel.shade(spl(VB(tsh), closed=True, corners=(3, 4, 5), n=6), C["shirt_sh"], tb, 0.85)
            cel.line(tb[: len(tb) // 2 + 2], lw, C["line"], seed=sd + 11)
            cel.line(tb[len(tb) // 2 - 2:], lw, C["line"], seed=sd + 12)
        else:
            # воротник-матроска
            col = [(-34, 146, 30), (0, 214, 46), (34, 146, 30), (80, 166, 8), (100, 210, 4), (0, 262, 40), (-100, 210, 4), (-80, 166, 8)]
            cs = spl(VB(B(col, 0.5, 7)), closed=True, corners=(0, 1, 2, 4, 5, 6), n=6)
            cel.shade(cs, C["collar"], tb)
            stripe = [(-90, 186, 6), (0, 244, 42), (90, 186, 6)]
            cel.clip(cs)
            cel.line(spl(VB(stripe), n=8), lw * 1.2, C["shirt"], taper=(0, 0), seed=sd + 8)
            cel.unclip()
            # тень на теле с дальней от света стороны
            tsh = [(-key * 60, 150, 20), (-key * 90, 220, 0), (-key * 96, 300, 0), (-key * 90, 420, 0), (-key * 200, 420, 0), (-key * 200, 150, 0)]
            cel.shade(spl(VB(tsh), closed=True, corners=(3, 4, 5), n=6), C["shirt_sh"], tb, 0.85)
            tie = [(-12, 214, 46), (0, 210, 47), (12, 214, 46), (18, 236, 46), (0, 250, 47), (-18, 236, 46)]
            tt = spl(VB(B(tie, 0.4, 9)), closed=True, corners=(0, 2, 4), n=5)
            cel.fill(tt, C["tie"], kind="detail")
            cel.line(tt, lw * 0.7, C["line"], closed=True, seed=sd + 10, taper=(0, 0))
            cel.line(tb[: len(tb) // 2 + 2], lw, C["line"], seed=sd + 11)
            cel.line(tb[len(tb) // 2 - 2:], lw, C["line"], seed=sd + 12)
            cel.line(cs, lw * 0.8, C["line"], closed=True, seed=sd + 13, taper=(0, 0), alpha=0.8)

        # --- лицо
        fr = self.face_ring()
        sil = spl(V(B(fr, 0.45, 20)), closed=True, n=7)
        # объём головы сбоку: челюсть, угол челюсти и место уха — в повороте ближняя сторона становится шире,
        # лицо перестаёт быть плоской маской
        pts = [fr]
        for sdx in (-1, 1):
            pts.append(np.array([(sdx * 60, -44, 42), (sdx * 80, -30, 2), (sdx * 84, 0, -14), (sdx * 80, 30, -18), (sdx * 68, 54, -8),
                                 (sdx * 50, 72, 16), (sdx * 36, 84, 44)], float))
        allp = V(B(np.vstack(pts), 0.4, 22))
        # лицо в аниме выпуклое: силуэт = выпуклая оболочка овала и объёма головы, сглаженная сплайном
        hull = cv2.convexHull(np.float32(allp)).reshape(-1, 2)
        fm = cel.mask(spl(hull, closed=True, n=4))
        cel.fill_mask(fm, C["skin"])
        # ухо — на ближней стороне в повороте
        for sdx in (-1, 1):
            if V.facing((sdx, 0, 0.15)) > 0.35:
                ear = [(sdx * 82, -8, -2), (sdx * 92, -6, -12), (sdx * 95, 12, -18), (sdx * 90, 30, -16), (sdx * 82, 30, -8)]
                es = spl(V(B(ear, 0.3, 24 + sdx)), closed=True, n=6)
                cel.fill(es, C["skin"])
                cel.line(spl(V([(sdx * 88, 0, -10), (sdx * 91, 12, -15), (sdx * 86, 24, -12)]), n=6), lw * 0.6, C["skin_sh2"], seed=sd + 25)
                cel.line(es, lw * 0.9, C["line"], closed=True, taper=(0, 0), seed=sd + 26)
        # тень на дальней от света стороне лица — нарисованная граница по форме щеки
        k = -key
        edge = [(k * 30, -70, 70), (k * 50, -30, 58), (k * 54, 10, 52), (k * 52, 44, 46), (k * 40, 70, 50), (k * 20, 88, 64), (0, 100, 72),
                (k * 140, 140, 0), (k * 160, -100, 0)]
        sh = spl(V(B(edge, 0.6, 21)), closed=True, corners=(6, 7, 8), n=6)
        cel.shade(sh, C["skin_sh"], fm, 0.95)
        # тень от чёлки на лбу: силуэты прядей, сдвинутые вниз и от света
        cel.clip(m=fm)
        for i, (xr, xt, w, yt) in enumerate(self.bangs()):
            cel.fill(V(self._lock(xr + 4 * k, xt + 5 * k, w, yt + 12, lag, i, B, sd)), C["skin_sh"], 0.95, kind="shade")
        cel.unclip()
        # румянец — штрихи
        for sdx in ((-1, 1) if self.blush else ()):
            if V.facing((sdx * 0.6, 0, 1)) < 0.1:
                continue
            cel.clip(m=fm)
            for j in range(4):
                x0 = sdx * 40 - 10 + j * 6
                st = V([(x0, 44, zf(x0) - 20), (x0 + 5, 36, zf(x0) - 20)])
                cel.line(st, lw * 0.55, C["blush"], taper=(0.4, 0.4), seed=sd + 30 + j, alpha=0.8)
            m = cel.mask(spl(V([(sdx * 40 + dx, 42 + dy, zf(sdx * 40) - 22) for dx, dy in ((-14, 0), (0, -6), (14, 0), (0, 6))]), closed=True, n=6))
            cel.fill_mask(cv2.GaussianBlur(m, (0, 0), cel.ss * 3 * s), C["blush"], 0.35, kind="hi")
            cel.unclip()

        # --- глаза
        cel.clip(m=fm)
        for sdx in (-1, 1):
            self._eye(cel, V, sdx, P, B, lw, sd)
        cel.unclip()
        # брови (под чёлкой — видны в просветах)
        cel.clip(m=fm)
        for sdx in (-1, 1):
            br = P.get("brow", 0)
            pts = [(sdx * 14, -26 - br * 6 + 4 * br * 0, zf(14) - 6), (sdx * 32, -32 - br * 8, zf(32) - 8), (sdx * 54, -26 - br * 3, zf(54) - 12)]
            cel.line(spl(V(B(pts, 0.3, 40 + sdx)), n=8), lw * 0.9 * self.brow_w, C["hair_sh"], taper=(0.5, 0.2), seed=sd + 41 + sdx)
        cel.unclip()
        # нос: кончик — тень-штрих; в повороте видна линия спинки
        cel.clip(m=fm)
        a = min(1, abs(yaw) * 3)
        if a > 0.05:
            sgn = 1 if yaw > 0 else -1
            cel.line(V([(sgn * 2, 26, 82), (sgn * 5, 44, 90), (sgn * 1, 50, 84)]), lw * 0.7, C["line"], taper=(0.6, 0.3), seed=sd + 45, alpha=a * 0.9)
        cel.line(V([(-k * 2, 50, 84), (-k * 6, 52, 82)]), lw * 0.8, C["skin_sh2"], taper=(0.3, 0.3), seed=sd + 46)
        cel.unclip()
        # рот
        cel.clip(m=fm)
        self._mouth(cel, V, P, lw, sd)
        cel.unclip()
        fc, _ = cv2.findContours((fm > 0.5).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        for c_ in fc:
            if len(c_) > 20:
                cel.line(c_.reshape(-1, 2)[::3] / cel.ss, lw * 1.1, C["line"], closed=True, taper=(0, 0), seed=sd + 50, breaks=0.05)

        # --- волосы спереди: шапка, чёлка, боковые пряди
        # объём черепа: силуэт эллипсоида (всегда круглый при любом повороте) минус лицо ниже линии роста волос
        th, ph = np.meshgrid(np.linspace(0, 2 * np.pi, 40), np.linspace(-np.pi / 2, np.pi / 2, 20))
        E = np.stack([self.cap_rx * np.cos(ph) * np.sin(th), -38 + 94 * np.sin(ph), -8 + 100 * np.cos(ph) * np.cos(th)], -1).reshape(-1, 3)
        E = E[(E[:, 1] < self.cap_low) | ((E[:, 2] < -30) & (E[:, 1] < self.cap_low + 40))]
        hull = cv2.convexHull(np.float32(V(E))).reshape(-1, 2)
        hairline = [(-104, -10, -10), (-96, -30, 10), (-82, -44, 40), (-44, -64, 64), (0, -68, 74), (44, -64, 64), (82, -44, 40), (96, -30, 10), (104, -10, -10)]
        below = np.vstack([spl(V(hairline), n=6), V([(140, 40, -10), (140, 200, 60), (-140, 200, 60), (-140, 40, -10)])])
        cm = cel.mask(hull) * (1 - cel.mask(below))
        locks = [V(self._lock(xr, xt, w, yt, lag, i, B, sd)) for i, (xr, xt, w, yt) in enumerate(self.bangs())]
        sides = []
        for sdx in (-1, 1):
            q = [(sdx * 74, -50, 24), (sdx * 94, -10, 8), (sdx * (98 + lag * 6), 60, 2), (sdx * (90 + lag * 12), 140, 2),
                 (sdx * (80 + lag * 14), 176, 2), (sdx * (76 + lag * 10), 120, 6), (sdx * 72, 40, 12), (sdx * 66, -20, 26)]
            q = [(x, y if y < 30 else 30 + (y - 30) * self.hair_len, z) for x, y, z in q]
            sides.append((sdx, spl(V(B(q, 0.5, 70 + sdx)), closed=True, corners=(4,), n=8)))
        hm = cm.copy()
        for j, (ang, h_, ln, wd) in enumerate(self.spikes):   # колючки: основание на черепе, кончик наружу по нормали
            th_ = math.radians(ang)
            def on(a_, hh):
                ph_ = math.asin(max(-1, min(1, hh)))
                return np.array([104 * math.cos(ph_) * math.sin(a_), -38 - 94 * math.sin(ph_), -8 + 100 * math.cos(ph_) * math.cos(a_)])
            c0 = on(th_, h_)
            nrm = (c0 - np.array([0, -38, -8])) / np.array([104, 94, 100]) ** 2
            nrm /= np.linalg.norm(nrm)
            tip = c0 + nrm * ln + np.array([lag * 6, 0, 0])
            a0, a1 = on(th_ - wd, h_ - 0.06), on(th_ + wd, h_ - 0.06)
            mid = (c0 + tip) / 2 + nrm * 4
            poly = spl(V(B([a0, mid - (a1 - a0) * 0.15, tip, mid + (a1 - a0) * 0.15, a1], 0.4, 140 + j)), closed=True, corners=(0, 2, 4), n=5)
            hm = np.maximum(hm, cel.mask(poly))
        for poly in locks:
            hm = np.maximum(hm, cel.mask(poly))
        far = 1 if yaw > 0.12 else (-1 if yaw < -0.12 else 0)
        if not self.side_locks:
            sides = []
        for sdx, poly in sides:   # дальняя прядь уходит за щеку
            m_ = cel.mask(poly)
            if sdx == far:
                m_ = m_ * (1 - fm)
            hm = np.maximum(hm, m_)
        cel.fill_mask(hm, C["hair"])
        # тень на волосах: нижняя часть прядей и затылок — неровная граница
        # тень на волосах — со стороны, дальней от света, неровной кромкой по прядям
        hs = [(k * 20, -140, 40), (k * 40, -100, 50), (k * 30, -70, 76), (k * 44, -40, 80), (k * 56, 0, 70), (k * 64, 60, 50), (k * 70, 200, 40),
              (k * 200, 200, 0), (k * 200, -140, 0)]
        m = cel.mask(spl(V(B(hs, 1.0, 61)), closed=True, corners=(6, 7, 8), n=6))
        cel.fill_mask(m * hm, C["hair_sh"], 0.9, kind="shade")
        # блик: ряд узких штрихов-«чешуек» по дуге макушки (а не одна линия)
        if V.facing((0, -0.5, 0.8)) > 0:
            hlm = np.zeros((cel.H, cel.W), np.float32)
            for j, x in enumerate(np.linspace(-78, 78, self.hi_count)):
                y = -98 + (x / 80) ** 2 * 24 + (3 if j % 2 else -2)
                ln = 11 + 6 * ((j * 7) % 3)
                z = zf(x) * 0.4 + 36
                q = [(x - 1, y - ln * 0.4, z), (x + 3.2, y, z + 2), (x + 1, y + ln * 0.6, z), (x - 3.2, y, z + 2)]
                hlm = np.maximum(hlm, cel.mask(spl(V(q), closed=True, corners=(0, 2), n=5)))
            cel.fill_mask(hlm * hm, C["hair_hi"], 0.95, kind="hi")
        # линии волос
        cs_, _ = cv2.findContours((hm > 0.5).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        for c_ in cs_:
            if len(c_) > 20:
                cel.line(c_.reshape(-1, 2)[::3] / cel.ss, lw * 1.1, C["hair_line"], closed=True, taper=(0, 0), seed=sd + 80)
        for i, (xr, xt, w, yt) in enumerate(self.bangs()):   # линия только по краям и кончику пряди, корень уходит в массу
            q = self._lock(xr, xt, w, yt, lag, i, B, sd, open_=True)
            cel.line(V(q), lw * 0.9, C["hair_line"], taper=(0.5, 0.5), seed=sd + 81 + i)
        for i, (sdx, sp_) in enumerate(sides):
            if sdx == far:
                continue
            cel.line(sp_, lw * 0.9, C["hair_line"], closed=True, taper=(0, 0), seed=sd + 91 + i)

    def _lock(self, xr, xt, w, yt, lag, i, B, sd, open_=False):
        yr = -70
        zr = zf(xr) + 4
        zt = zf(xt) + 8
        xm = (xr + xt) / 2
        tip = (xt + lag * (4 + (yt + 70) * 0.06), yt, zt)
        q = [(xr - w, yr, zr), (xm - w * 0.75, (yr + yt) / 2, zf(xm) + 10), tip, (xm + w * 0.8, (yr + yt) / 2 - 4, zf(xm) + 10), (xr + w, yr, zr),
             (xr, yr - 20, zr - 4)]
        q = B(q, 0.45, 100 + i)
        if open_:
            return spl(q[:5], corners=(2,), n=7)[3:-3]
        return spl(q, closed=True, corners=(2, 4, 0), n=7)

    def _eye(self, cel, V, sdx, P, B, lw, sd):
        C = self.C
        n = np.array([sdx * 0.42, 0.0, 1.0])
        n /= np.linalg.norm(n)
        fac = V.facing(n)
        if fac < 0.08:
            return
        U = np.array([n[2], 0, -n[0]])
        U /= np.linalg.norm(U)
        Vv = np.array([0, 1.0, 0])
        c = np.array([sdx * 33, 16, 58.0])
        lu, lv = P.get("look", (0, 0))
        opn = 1 - P.get("blink", 0)
        smile = P.get("smile", 0)

        def L(pts, dz=0.0):
            pts = np.asarray(pts, float)
            return V(c + pts[:, :1] * U + pts[:, 1:2] * Vv + n * dz)

        # верх/низ века: s — внешний угол
        top = np.array([(-sdx * 21, -1), (-sdx * 14, -14), (0, -18), (sdx * 15, -14), (sdx * 25, 0)], float) * [self.eye_w, self.eye_h]
        bot = np.array([(sdx * 25, 0), (sdx * 9, 14), (-sdx * 7, 14), (-sdx * 21, -1)], float) * [self.eye_w, self.eye_h]
        top[:, 1] = top[:, 1] * opn + (1 - opn) * 6 - smile * 3 * (1 - opn)
        bot[:, 1] = bot[:, 1] - smile * 5
        opening = spl(L(np.vstack([top, bot[1:-1]])), closed=True, corners=(0, 4), n=8)
        if opn > 0.15:
            cel.fill(opening, C["sclera"], kind="detail")
            cel.clip(opening)
            ic = np.array([lu * 6 - sdx * 1, 1 + lv * 4])
            ring = [(ic[0] + 12 * self.eye_w * math.cos(a), ic[1] + 16 * self.eye_h * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
            ir = spl(L(ring, 1), closed=True, n=5)
            cel.fill(ir, C["iris"], kind="detail")
            # тёмный верх радужки и тень от века
            cel.shade(spl(L([(ic[0] - 14, ic[1] - 16), (ic[0] + 14, ic[1] - 16), (ic[0] + 12, ic[1] - 2), (ic[0], ic[1] - 5), (ic[0] - 12, ic[1] - 2)], 1),
                          closed=True, corners=(0, 1), n=5), C["iris_dk"], ir)
            cel.shade(spl(L([(ic[0] - 8, ic[1] + 5), (ic[0], ic[1] + 12), (ic[0] + 8, ic[1] + 5), (ic[0], ic[1] + 8)], 1), closed=True, n=5), C["iris_lt"], ir, 0.9)
            pu = [(ic[0] + 3.2 * math.cos(a), ic[1] + 1 + 6 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 10, endpoint=False)]
            cel.fill(spl(L(pu, 1.5), closed=True, n=4), C["pupil"], kind="detail")
            cel.line(ir, lw * 0.6, C["iris_dk"], closed=True, taper=(0, 0), seed=sd + 200 + sdx)
            cel.shade(spl(L([(-30, -20), (30, -20), (30, -9), (0, -11), (-30, -9)], 2), closed=True, corners=(0, 1), n=5), mix(C["sclera"], C["skin_sh"], 0.6), opening, 0.5)
            # блики
            for hx_, hy_, r_ in ((ic[0] - sdx * 4, ic[1] - 6, 3.4), (ic[0] + sdx * 4, ic[1] + 6, 1.6)):
                hp = [(hx_ + r_ * math.cos(a), hy_ + r_ * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 8, endpoint=False)]
                cel.fill(spl(L(hp, 2), closed=True, n=4), C["sclera"], kind="detail")
            cel.unclip()
        # верхнее веко — толстая линия, к внешнему углу толще, со «стрелкой»
        tl = spl(L(top), n=10)
        wing = L(np.array([(sdx * 25, 0), (sdx * 32, -5)]))
        cel.line(np.vstack([tl, wing[1:]]), lw * 2.0 * (0.7 + 0.3 * fac), C["lash"], taper=(0.35, 0.15), press=0.15, seed=sd + 210 + sdx)
        # ресницы-пучки у внешнего угла
        for j, (u0, v0, du, dv) in enumerate(((sdx * 16, -9, sdx * 7, -4), (sdx * 20, -5, sdx * 8, -1))):
            if opn > 0.3 and self.lashes:
                cel.line(L([(u0, v0), (u0 + du, v0 + dv)]), lw * 1.0, C["lash"], taper=(0.1, 0.8), seed=sd + 220 + j)
        if opn > 0.15:
            cel.line(spl(L(bot[:3]), n=6), lw * 0.7, C["line"], taper=(0.2, 0.7), seed=sd + 230 + sdx, alpha=0.8)
        # складка века
        cel.line(spl(L([(-sdx * 8, -19), (sdx * 6, -21), (sdx * 18, -16)]), n=6), lw * 0.5, C["skin_sh2"], taper=(0.5, 0.5), seed=sd + 240 + sdx, alpha=0.8)

    def _mouth(self, cel, V, P, lw, sd):
        C = self.C
        o = P.get("mouth", 0)
        sm = P.get("smile", 0)
        c = np.array([0, 70, 70.0])

        def L(pts):
            pts = np.asarray(pts, float)
            return V(c + np.c_[pts, np.zeros(len(pts))])
        w = 9 + sm * 3 + o * 1
        if o < 0.08:
            pts = [(-w, -sm * 3), (0, 1 + sm * 1.5), (w, -sm * 3)]
            cel.line(spl(L(pts), n=8), lw * 0.8, C["line"], taper=(0.4, 0.4), seed=sd + 300)
            return
        h = 3 + o * 12
        up = [(-w, -sm * 3), (-w * 0.4, -1), (w * 0.4, -1), (w, -sm * 3)]
        lo = [(w * 0.7, h * 0.6), (0, h), (-w * 0.7, h * 0.6)]
        m = spl(L(up + lo), closed=True, corners=(0, 3), n=6)
        cel.fill(m, C["mouth"], kind="detail")
        cel.clip(m)
        cel.fill(spl(L([(-w, h * 0.55), (0, h * 0.35), (w, h * 0.55), (w, h + 4), (-w, h + 4)]), closed=True, n=5), C["tongue"], kind="detail")
        if o > 0.45:
            cel.fill(spl(L([(-w, -4), (w, -4), (w * 0.8, 1.8), (-w * 0.8, 1.8)]), closed=True, corners=(0, 1, 2, 3), n=3), C["sclera"], kind="detail")
        cel.unclip()
        cel.line(m, lw * 0.8, C["line"], closed=True, taper=(0, 0), seed=sd + 301, breaks=0.15)


# ------------------------------------------------------------ фон
def backdrop(w, h, C, t=0.0, seed=1, style="anime"):
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    img = C["bg_top"] * (1 - yy) + C["bg_bot"] * yy
    img = np.repeat(img, w, axis=1).astype(np.float32)
    r = np.random.default_rng(seed)
    if style in ("pencil", "manga"):
        return img
    if style == "watercolor":          # мокрое пятно неба за персонажем
        m = np.zeros((h, w), np.float32)
        cv2.ellipse(m, (int(w * 0.5), int(h * 0.4)), (int(w * 0.38), int(h * 0.36)), 0, 0, 360, 1.0, -1)
        n = cv2.resize(r.normal(0, 1, (12, 20)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
        m = np.clip(cv2.GaussianBlur(m, (0, 0), w * 0.03) + n * 0.25 - 0.1, 0, 1) * 0.45
        return img * (1 - m[..., None]) + rgb("#9cc3e0") * m[..., None]
    if style == "cartoon":
        for _ in range(5):
            cx, cy, rr = r.uniform(0, w), r.uniform(0, h * 0.5), r.uniform(w * 0.05, w * 0.1)
            cx = (cx + t * 10) % (w + 2 * rr) - rr
            for dx in (-0.8, 0, 0.8):
                cv2.circle(img, (int(cx + dx * rr), int(cy + (0 if dx == 0 else rr * 0.3))), int(rr * (1 if dx == 0 else 0.7)), (1, 1, 1), -1, cv2.LINE_AA)
        return img
    if style == "film":                # гуашь: мазки по небу, каждый своего оттенка
        out = img.copy()
        for _ in range(int(w * h / 900)):
            x, y = r.uniform(0, w), r.uniform(0, h)
            c = out[int(y), int(x)] * (1 + r.normal(0, 0.03, 3)) + (r.random() < 0.15) * 0.06
            ang = r.normal(-12, 8)
            cv2.ellipse(out, (int(x), int(y)), (int(r.uniform(6, 16)), int(r.uniform(2, 4))), ang, 0, 360, tuple(float(v) for v in c), -1, cv2.LINE_AA)
        img = out
    for _ in range(14):   # мягкие облачные пятна, медленно плывут
        cx, cy, rr = r.uniform(0, w), r.uniform(0, h * 0.6), r.uniform(w * 0.06, w * 0.16)
        cx = (cx + t * 6 * (1 + rr / w * 10)) % (w + 2 * rr) - rr
        m = np.zeros((h, w), np.float32)
        cv2.circle(m, (int(cx), int(cy)), int(rr), 1.0, -1, cv2.LINE_AA)
        m = cv2.GaussianBlur(m, (0, 0), rr * 0.25)
        img += (np.ones(3, np.float32) - img) * (m * 0.35)[..., None]
    return img


# ------------------------------------------------------------ анимация
def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def ease_out(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def keyed(keys, t, field, default=0.0):
    """Ключи: [(время, {поле: значение}), ...]; между ключами — ease in/out; после последнего — удержание."""
    pts = [(k, d[field]) for k, d in keys if field in d]
    if not pts:
        return default
    if t <= pts[0][0]:
        return pts[0][1]
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t0 <= t <= t1:
            e = ease((t - t0) / max(t1 - t0, 1e-6))
            if isinstance(v0, tuple):
                return tuple(a + (b - a) * e for a, b in zip(v0, v1))
            return v0 + (v1 - v0) * e
    return pts[-1][1]


# Сцена: смотрит в сторону → замах → поворот к зрителю с морганием → говорит → наклон, улыбка → взгляд вниз → снова на зрителя
SCENE = [
    (0.0, dict(yaw=-0.75, pitch=0.05, roll=0.0, look=(-0.6, 0.1), smile=0.0, brow=0.0)),
    (1.1, dict(yaw=-0.75, look=(-0.6, 0.1))),
    (1.3, dict(yaw=-0.85, pitch=0.08, look=(0.2, 0))),                          # замах в обратную сторону
    (1.75, dict(yaw=0.08, pitch=-0.04, roll=0.04, look=(0, 0))),                # поворот с перелётом
    (2.0, dict(yaw=0.0, pitch=0.0, roll=0.0)),
    (3.6, dict(yaw=0.05, roll=0.0, brow=0.0, smile=0.0)),
    (4.1, dict(yaw=0.32, pitch=0.06, roll=0.16, brow=0.6, smile=0.6, look=(-0.3, -0.1))),   # наклон головы, улыбка
    (5.4, dict(yaw=0.32, roll=0.16, smile=0.7)),
    (5.8, dict(yaw=0.2, pitch=0.22, roll=0.05, smile=0.2, look=(0.1, 0.8), brow=-0.3)),      # взгляд вниз
    (6.6, dict(yaw=0.2, pitch=0.22)),
    (7.0, dict(yaw=-0.05, pitch=-0.02, roll=-0.03, look=(0, 0), brow=0.2, smile=0.4)),
    (8.0, dict(yaw=-0.05)),
]
BLINKS = [1.45, 3.2, 5.75, 7.4]   # моргание на повороте головы — классический приём


def pose_at(t, fps, mouth_env):
    P = {f: keyed(SCENE, t, f, 0.0) for f in ("yaw", "pitch", "roll", "smile", "brow")}
    P["look"] = keyed(SCENE, t, "look", (0, 0))
    b = 0.0
    for tb in BLINKS:
        d = (t - tb) * fps
        if 0 <= d < 4:
            b = [0.5, 1.0, 1.0, 0.4][int(d)]
    P["blink"] = b
    # пряди догоняют голову: отставание ~ скорость поворота
    dt = 2.0 / fps
    v = keyed(SCENE, t, "yaw") - keyed(SCENE, max(0, t - dt * 2), "yaw")
    P["lag"] = float(np.clip(-v * 6, -1.5, 1.5))
    P["body"] = P["yaw"] * 0.35
    P["mouth"] = mouth_env(t)
    return P


def render_frame(girl, P, W, H, drawing, t):
    bg = backdrop(W, H, girl.C, t, style=girl.style)
    cel = Cel(W, H, ss=2, bg=bg, style=girl.style)
    girl.draw(cel, P, W * 0.5, H * 0.47, H / 400.0, drawing)
    img, _ = cel.result()
    return img


def talk_env(fps, dur, rng, start=2.0, stop=3.9, start2=4.3, stop2=5.4):
    """Слоги на двойках: открыт/закрыт, разная высота; паузы между фразами."""
    n = int(dur * fps) + 1
    m = np.zeros(n)
    for a, b in ((start, stop), (start2, stop2), (7.05, 7.8)):
        i = int(a * fps)
        while i < int(b * fps):
            k = int(rng.integers(2, 4))
            m[i:i + k] = rng.choice([0.25, 0.5, 0.85], p=[0.35, 0.45, 0.2])
            i += k + int(rng.integers(1, 3))
    return lambda t: float(m[min(n - 1, int(t * fps))])


def audio_env(path, fps):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    hop = int(16000 / fps)
    e = np.array([np.sqrt(np.mean(a[i:i + hop] ** 2)) for i in range(0, len(a) - hop, hop)])
    e = np.clip(e / (np.percentile(e, 95) + 1e-6), 0, 1)
    e = np.where(e < 0.15, 0, e)
    return lambda t: float(e[min(len(e) - 1, int(t * fps))])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["turnaround", "act", "styles"])
    ap.add_argument("--style", default="anime", choices=["anime", "film", "pencil", "watercolor", "cartoon", "manga", "action"])
    ap.add_argument("-o", "--out", default="anime_out")
    ap.add_argument("--pal", default="day", choices=list(PAL))
    ap.add_argument("--dur", type=float, default=8.0)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--size", type=int, default=720, help="высота кадра")
    ap.add_argument("--audio")
    ap.add_argument("--frames", help="только эти кадры для проверки: 0,12,40")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    girl = Girl(a.pal, style=a.style)
    Hh = a.size
    Ww = int(Hh * 16 / 9) if a.cmd == "act" else Hh

    if a.cmd == "styles":                # один и тот же кадр во всех стилях
        cells = []
        P = dict(yaw=0.45, pitch=0.05, roll=0.08, look=(-0.3, 0), blink=0, mouth=0.4, smile=0.5, brow=0.2, lag=0, body=0.15)
        for st in ("anime", "film", "pencil", "watercolor", "cartoon", "manga"):
            g = Girl(a.pal, style=st)
            sz = Hh // 2
            cel = Cel(sz, sz, ss=2, bg=backdrop(sz, sz, g.C, style=st), style=st)
            g.draw(cel, P, sz / 2, sz * 0.5, sz / 330.0, 0)
            im = to8(cel.result()[0])
            cv2.putText(im, st, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (40, 40, 40), 2, cv2.LINE_AA)
            cells.append(im)
        sheet = np.vstack([np.hstack(cells[:3]), np.hstack(cells[3:])])
        cv2.imwrite(str(out / "styles.png"), cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR))
        print("стили:", out / "styles.png")
        return

    if a.cmd == "turnaround":
        cells = []
        for pitch in (-0.35, 0.0, 0.35):
            row = []
            for yaw in (-0.9, -0.5, -0.2, 0.0, 0.3, 0.6, 0.9):
                cel = Cel(Hh // 2, Hh // 2, ss=2, bg=backdrop(Hh // 2, Hh // 2, girl.C, style=a.style), style=a.style)
                P = dict(yaw=yaw, pitch=pitch, roll=0.0, look=(0, 0), blink=0, mouth=0, smile=0, brow=0, lag=0, body=yaw * 0.35)
                girl.draw(cel, P, Hh / 4, Hh / 4 * 0.86, Hh / 2 / 520.0, 0)
                row.append(to8(cel.result()[0]))
            cells.append(np.hstack(row))
        sheet = np.vstack(cells)
        cv2.imwrite(str(out / "turnaround.png"), cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR))
        print("лист:", out / "turnaround.png")
        return

    rng = np.random.default_rng(5)
    env = audio_env(a.audio, a.fps) if a.audio else talk_env(a.fps, a.dur, rng)
    n = int(a.dur * a.fps)
    fdir = out / "frames"
    fdir.mkdir(exist_ok=True)
    only = [int(x) for x in a.frames.split(",")] if a.frames else None
    cache = {}
    for f in range(n):
        if only is not None and f not in only:
            continue
        d = f // 2                          # «на двойках»: персонаж меняется раз в 2 кадра
        t_draw = d * 2 / a.fps
        if d not in cache:
            cache.clear()
            P = pose_at(t_draw, a.fps, env)
            cache[d] = render_frame(girl, P, Ww, Hh, d, f / a.fps)
        cv2.imwrite(str(fdir / f"{f:05d}.png"), cv2.cvtColor(to8(cache[d]), cv2.COLOR_RGB2BGR))
    if only is not None:
        print("кадры:", fdir)
        return
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(a.fps), "-i", str(fdir / "%05d.png")]
    if a.audio:
        cmd += ["-i", a.audio, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-shortest"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", str(out / "anime.mp4")]
    subprocess.run(cmd, check=True)
    print("готово:", out / "anime.mp4")


if __name__ == "__main__":
    main()
