"""cel — рисованный «целлулоид» кодом: сплайны, заливки, клип по силуэту, линия с нажимом, проекция 2.5D.

Приёмы взяты из разбора рисованных аниме и мультфильмов, сделанных кодом:
  • форма = опорные точки с глубиной (x, y, z); поворот головы = те же точки, повёрнутые и спроецированные,
    затем контур заново проводится сплайном → поворот выглядит как новый рисунок, а не как вращение картинки;
  • заливка плоская + ОДНА жёсткая тень, нарисованная формой (а не посчитанная светом) + каёмка света;
  • линия — лента с нажимом: тоньше к концам, дрожит, может прерываться;
  • «кипение»: опорные точки чуть сдвигаются на каждом новом рисунке (кадры на двойках/тройках).
Всё рисуется в увеличении SS и уменьшается — края мягкие, как у отсканированного рисунка.
"""
import math

import cv2
import numpy as np

f32 = np.float32


def rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], f32)


def mix(a, b, t):
    return np.asarray(a, f32) * (1 - t) + np.asarray(b, f32) * t


# ---------------------------------------------------------------- сплайны
def spl(P, closed=False, corners=(), n=8):
    """Центростремительный Катмулл-Ром через точки; corners — индексы острых углов (кривая там ломается)."""
    P = np.asarray(P, float)
    m = len(P)
    if m < 2:
        return P
    if m == 2 and not closed:
        t = np.linspace(0, 1, n * 2)[:, None]
        return P[0] * (1 - t) + P[1] * t
    cs = set(i % m for i in corners)
    out = []
    segs = m if closed else m - 1
    for i in range(segs):
        i1, i2 = i, (i + 1) % m
        p1, p2 = P[i1], P[i2]
        if closed:
            p0, p3 = P[(i - 1) % m], P[(i + 2) % m]
        else:
            p0 = P[i - 1] if i > 0 else 2 * p1 - p2
            p3 = P[i + 2] if i + 2 < m else 2 * p2 - p1
        if i1 in cs:
            p0 = 2 * p1 - p2
        if i2 in cs:
            p3 = 2 * p2 - p1
        d1 = max(np.hypot(*(p1 - p0)[:2]), 1e-4) ** 0.5
        d2 = max(np.hypot(*(p2 - p1)[:2]), 1e-4) ** 0.5
        d3 = max(np.hypot(*(p3 - p2)[:2]), 1e-4) ** 0.5
        m1 = (p2 - p1) + d2 * ((p1 - p0) / d1 - (p2 - p0) / (d1 + d2))
        m2 = (p2 - p1) + d2 * ((p3 - p2) / d3 - (p3 - p1) / (d2 + d3))
        t = np.linspace(0, 1, n, endpoint=False)[:, None]
        h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
        out.append(h00 * p1 + h10 * m1 + h01 * p2 + h11 * m2)
    if not closed:
        out.append(P[-1:])
    return np.vstack(out)


def resample(P, step=2.0):
    P = np.asarray(P, float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    if d[-1] < 1e-6:
        return P
    k = max(2, int(d[-1] / step) + 1)
    s = np.linspace(0, d[-1], k)
    return np.stack([np.interp(s, d, P[:, j]) for j in range(P.shape[1])], 1)


def noise1(n, scale, rng):
    k = max(2, int(n / max(scale, 1)) + 2)
    g = rng.normal(0, 1, k)
    x = np.linspace(0, k - 1, n)
    return np.interp(x, np.arange(k), g)


def boil(P, amp, seed):
    """Дрожание опорных точек: у каждого рисунка своё, держится, пока держится рисунок."""
    r = np.random.default_rng(seed)
    P = np.asarray(P, float).copy()
    P[:, :2] += r.normal(0, amp, (len(P), 2))
    return P


# ---------------------------------------------------------------- 2.5D
def rot(yaw, pitch, roll):
    cy, sy, cp, sp, cr, sr = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch), math.cos(roll), math.sin(roll)
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    Rz = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
    return Rz @ Rx @ Ry


class View:
    """Поворот + слабая перспектива. Координаты модели: x вправо, y вниз, z к зрителю."""

    def __init__(self, yaw=0.0, pitch=0.0, roll=0.0, s=1.0, cx=0.0, cy=0.0, persp=0.0006, pivot=(0, 0, 0)):
        self.R = rot(yaw, -pitch, roll)
        self.s, self.cx, self.cy, self.persp = s, cx, cy, persp
        self.pivot = np.array(pivot, float)

    def world(self, P):
        P = np.asarray(P, float)
        if P.shape[-1] == 2:
            P = np.concatenate([P, np.zeros(P.shape[:-1] + (1,))], -1)
        return (P - self.pivot) @ self.R.T + self.pivot

    def __call__(self, P):
        W = self.world(P)
        k = 1 + W[..., 2] * self.persp
        return np.stack([W[..., 0] * k * self.s + self.cx, W[..., 1] * k * self.s + self.cy], -1)

    def facing(self, n):
        """z-компонента нормали после поворота: >0 — смотрит на зрителя."""
        return float((self.R @ np.asarray(n, float))[2])


# ---------------------------------------------------------------- холст
class Cel:
    def __init__(self, w, h, ss=3, bg=None):
        self.w, self.h, self.ss = w, h, ss
        self.W, self.H = w * ss, h * ss
        self.img = np.zeros((self.H, self.W, 3), f32) if bg is None else cv2.resize(bg.astype(f32), (self.W, self.H), interpolation=cv2.INTER_CUBIC)
        self.alpha = np.zeros((self.H, self.W), f32)
        self.clips = []

    def _mask(self, P):
        m = np.zeros((self.H, self.W), np.uint8)
        P = np.asarray(P, float)
        if len(P) < 3:
            return m.astype(f32)
        cv2.fillPoly(m, [np.round(P * self.ss * 4).astype(np.int32)], 255, cv2.LINE_AA, shift=2)
        return m.astype(f32) / 255

    def mask(self, P):
        return self._mask(P)

    def _apply(self, m, col, a):
        if self.clips:
            m = m * self.clips[-1]
        m = m * a
        self.img += (np.asarray(col, f32) - self.img) * m[..., None]
        self.alpha = np.maximum(self.alpha, m)
        return m

    def fill(self, P, col, a=1.0):
        return self._apply(self._mask(P), col, a)

    def fill_mask(self, m, col, a=1.0):
        return self._apply(m, col, a)

    def clip(self, P=None, m=None):
        m = self._mask(P) if m is None else m
        if self.clips:
            m = m * self.clips[-1]
        self.clips.append(m)

    def unclip(self):
        if self.clips:
            self.clips.pop()

    def shade(self, P, col, within, a=1.0):
        self.clip(within)
        self.fill(P, col, a)
        self.unclip()

    def line(self, P, w, col, taper=(0.25, 0.25), press=0.25, seed=0, alpha=1.0, closed=False, breaks=0.0, tremor=0.25):
        """Линия-лента: ширина w (в пикселях итога), нажим и сужение к концам, дрожание, разрывы."""
        P = np.asarray(P, float)
        if closed:
            P = np.vstack([P, P[:1]])
        P = resample(P, 1.2)
        n = len(P)
        if n < 2:
            return
        r = np.random.default_rng(seed)
        t = np.linspace(0, 1, n)
        wv = np.ones(n)
        if taper[0] > 0:
            wv *= np.clip(t / taper[0], 0, 1) ** 0.7
        if taper[1] > 0:
            wv *= np.clip((1 - t) / taper[1], 0, 1) ** 0.7
        wv *= 1 + press * noise1(n, 18, r)
        wv = np.clip(wv, 0.12 if not closed else 0.35, 2) * w
        d = np.gradient(P, axis=0)
        nrm = np.stack([-d[:, 1], d[:, 0]], 1) / (np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-9)
        P = P + nrm * (tremor * noise1(n, 10, r))[:, None]
        keep = np.ones(n, bool)
        if breaks > 0:
            keep = noise1(n, 30, r) > -2.2 + breaks * 3
        m = np.zeros((self.H, self.W), np.uint8)
        seg_start = None
        for i in range(n + 1):
            on = i < n and keep[i]
            if on and seg_start is None:
                seg_start = i
            if (not on) and seg_start is not None:
                sl = slice(seg_start, i)
                L = P[sl] + nrm[sl] * wv[sl, None] / 2
                R = P[sl] - nrm[sl] * wv[sl, None] / 2
                poly = np.vstack([L, R[::-1]])
                if len(poly) >= 3:
                    cv2.fillPoly(m, [np.round(poly * self.ss * 4).astype(np.int32)], 255, cv2.LINE_AA, shift=2)
                seg_start = None
        self._apply(m.astype(f32) / 255, col, alpha)

    def result(self):
        out = cv2.resize(self.img, (self.w, self.h), interpolation=cv2.INTER_AREA)
        a = cv2.resize(self.alpha, (self.w, self.h), interpolation=cv2.INTER_AREA)
        return out, a


def to8(img):
    return (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)
