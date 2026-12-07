#!/usr/bin/env python3
"""rasterpen — растровый «планшет» для рисованной покадровой анимации.

Claude не пишет анимацию кодом (CSS/JS-движение), а РИСУЕТ кадры: ведёт кистью линии
по точкам, заливает области ведром, кладёт акварельные заливки, как аниматор на планшете.
Сцена описывается в JSON (см. SKILL.md): ключевые рисунки, фазовки между ними,
выдержки кадров и «дрожание линии» (line boil). Результат — PNG-кадры, GIF, MP4
и контактные листы, которые Claude открывает и проверяет глазами.

Команды:
  rasterpen.py render scene.json -o out/ [--gif] [--mp4] [--sheet] [--onion] [--scale 0.5]
  rasterpen.py key    scene.json KEY -o key.png [--grid]      один рисунок (для проверки)
  rasterpen.py frame  scene.json N   -o f.png  [--grid]       один кадр итоговой ленты
  rasterpen.py grid   picture.png    -o grid.png              сетка координат поверх картинки

Нужны только Pillow и numpy (ffmpeg — для MP4).
"""
import argparse
import bisect
import copy
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ------------------------------------------------------------------ кисти

BRUSHES = {
    #          мягкость края, нижний нажим, зерно бумаги, прозрачность, дрожь (px), слой
    "ink":     dict(soft=1.0, floor=0.18, grain=0.0, opacity=1.0, wobble=0.9, taper=(0.12, 0.2)),
    "pen":     dict(soft=0.9, floor=0.85, grain=0.0, opacity=1.0, wobble=0.6, taper=(0.03, 0.03)),
    "pencil":  dict(soft=1.6, floor=0.45, grain=0.55, opacity=0.85, wobble=0.8, taper=(0.08, 0.12)),
    "chalk":   dict(soft=1.8, floor=0.6, grain=1.0, opacity=0.95, wobble=1.0, taper=(0.05, 0.08)),
    "brush":   dict(soft=1.2, floor=0.1, grain=0.35, opacity=1.0, wobble=1.2, taper=(0.18, 0.3)),
    "marker":  dict(soft=1.0, floor=0.9, grain=0.1, opacity=0.55, wobble=0.5, taper=(0.02, 0.02)),
    "airbrush": dict(soft=0.0, floor=0.7, grain=0.0, opacity=0.35, wobble=0.0, taper=(0.1, 0.1)),
}
EASES = {
    "linear": lambda t: t,
    "in": lambda t: t * t,
    "out": lambda t: 1 - (1 - t) ** 2,
    "inout": lambda t: t * t * (3 - 2 * t),
    "in3": lambda t: t ** 3,
    "out3": lambda t: 1 - (1 - t) ** 3,
}
LAYERS = ("paint", "ink", "over")


def fail(msg):
    sys.exit(f"rasterpen: {msg}")


# ------------------------------------------------------------------ цвета

def parse_color(c, palette):
    if isinstance(c, str) and c in palette:
        c = palette[c]
    if isinstance(c, (list, tuple)):
        v = [float(x) for x in c[:3]]
        return [x / 255 for x in v] if max(v) > 1 else v
    if isinstance(c, str) and c.startswith("#"):
        h = c[1:]
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    fail(f"не понимаю цвет {c!r} (нужно #rrggbb, [r,g,b] или имя из palette)")


# ------------------------------------------------------------------ геометрия

TOK = re.compile(r"[MmLlHhVvCcSsQqTtZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def bezier(p0, p1, p2, p3, n):
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3


def parse_path(d):
    """SVG path (M L H V C S Q T Z, абсолютные и относительные) → список подпутей."""
    toks = TOK.findall(d)
    subs, pts = [], []
    cur = np.zeros(2)
    start = np.zeros(2)
    last_ctrl = None
    cmd = None
    i = 0

    def nums(k):
        nonlocal i
        if i + k > len(toks) or any(t.isalpha() for t in toks[i:i + k]):
            fail(f"в пути не хватает чисел у команды {cmd}: {d[:60]}")
        v = [float(t) for t in toks[i:i + k]]
        i += k
        return v

    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                if pts:
                    pts.append(start.copy())
                    subs.append((np.array(pts), True))
                    pts = []
                cur = start.copy()
                continue
        elif cmd is None:
            fail(f"путь должен начинаться с M: {d[:60]}")
        rel = cmd.islower()
        C = cmd.upper()
        base = cur if rel else np.zeros(2)
        if C == "M":
            x, y = nums(2)
            if len(pts) > 1:
                subs.append((np.array(pts), False))
            cur = base + (x, y)
            start = cur.copy()
            pts = [cur.copy()]
            cmd = "l" if rel else "L"
            last_ctrl = None
            continue
        if not pts:
            pts = [cur.copy()]
        if C == "L":
            x, y = nums(2)
            cur = base + (x, y)
            pts.append(cur.copy())
            last_ctrl = None
        elif C == "H":
            (x,) = nums(1)
            cur = np.array([(cur[0] if rel else 0) + x, cur[1]])
            pts.append(cur.copy())
            last_ctrl = None
        elif C == "V":
            (y,) = nums(1)
            cur = np.array([cur[0], (cur[1] if rel else 0) + y])
            pts.append(cur.copy())
            last_ctrl = None
        elif C in "CS":
            if C == "C":
                v = nums(6)
                c1, c2, e = base + v[0:2], base + v[2:4], base + v[4:6]
            else:
                v = nums(4)
                c1 = 2 * cur - last_ctrl if last_ctrl is not None else cur.copy()
                c2, e = base + v[0:2], base + v[2:4]
            n = max(8, int(np.linalg.norm(e - cur) / 3))
            pts.extend(bezier(cur, c1, c2, e, n)[1:])
            last_ctrl, cur = c2, e
        elif C in "QT":
            if C == "Q":
                v = nums(4)
                q, e = base + v[0:2], base + v[2:4]
            else:
                v = nums(2)
                q = 2 * cur - last_ctrl if last_ctrl is not None else cur.copy()
                e = base + v[0:2]
            n = max(8, int(np.linalg.norm(e - cur) / 3))
            pts.extend(bezier(cur, cur + 2 / 3 * (q - cur), e + 2 / 3 * (q - e), e, n)[1:])
            last_ctrl, cur = q, e
        else:
            fail(f"команда пути {cmd} не поддерживается (есть M L H V C S Q T Z)")
    if len(pts) > 1:
        subs.append((np.array(pts), False))
    return subs


def catmull(points, closed, per=10):
    """Плавная линия через точки — как рука ведёт перо через опорные места."""
    P = np.asarray(points, float)
    if len(P) < 3:
        return P
    if closed:
        P = np.vstack([P[-1], P, P[0], P[1]])
    else:
        P = np.vstack([P[0], P, P[-1]])
    out = []
    t = np.linspace(0, 1, per, endpoint=False)[:, None]
    for k in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[k - 1], P[k], P[k + 1], P[k + 2]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-2][None])
    return np.vstack(out)


def ellipse_pts(cx, cy, rx, ry, rot=0.0, n=72):
    # начинаем сверху и идём по часовой — одинаково у всех эллипсов, чтобы фазовки не крутились
    a = np.linspace(-math.pi / 2, 1.5 * math.pi, n + 1)
    x, y = rx * np.cos(a), ry * np.sin(a)
    r = math.radians(rot)
    return np.stack([cx + x * math.cos(r) - y * math.sin(r), cy + x * math.sin(r) + y * math.cos(r)], 1)


def geometry(op):
    """Любое описание формы → список (точки Nx2, замкнут?)."""
    closed = bool(op.get("closed", False))
    if "path" in op:
        return parse_path(op["path"])
    if "pts" in op:
        pts = op["pts"]
        if len(pts) < 2:
            fail("в pts нужно минимум 2 точки")
        smooth = op.get("smooth", True)
        P = catmull(pts, closed) if smooth else np.asarray(pts, float)
        if closed and not smooth:
            P = np.vstack([P, P[:1]])
        return [(P, closed)]
    if "ellipse" in op:
        e = op["ellipse"]
        return [(ellipse_pts(*e[:4], e[4] if len(e) > 4 else 0), True)]
    if "circle" in op:
        cx, cy, r = op["circle"]
        return [(ellipse_pts(cx, cy, r, r), True)]
    if "rect" in op:
        x, y, w, h = op["rect"]
        return [(np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]], float), True)]
    if "line" in op:
        x0, y0, x1, y1 = op["line"]
        return [(np.array([[x0, y0], [x1, y1]], float), False)]
    return []


def resample(P, step=None, count=None):
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    L = s[-1]
    if L <= 1e-9:
        return np.repeat(P[:1], max(2, count or 2), 0), 0.0
    if count is None:
        count = max(2, int(L / step) + 1)
    u = np.linspace(0, L, count)
    return np.stack([np.interp(u, s, P[:, 0]), np.interp(u, s, P[:, 1])], 1), L


# ------------------------------------------------------------------ сцена → дерево рисунка

GEOM_KEYS = ("path", "pts", "ellipse", "circle", "rect", "line")


def compile_ops(ops, scene, depth=0):
    """Готовит операции к фазовке: формы → массивы точек, цвета → числа, символы → группы."""
    if depth > 12:
        fail("слишком глубокая вложенность групп/символов")
    out = []
    for raw in ops:
        op = dict(raw)
        kind = op.get("op") or ("use" if "use" in op else "group" if "ops" in op else "stroke")
        op["op"] = kind
        if kind == "use":
            name = op["use"]
            if name not in scene.get("symbols", {}):
                fail(f"символ {name!r} не найден в symbols")
            op["op"] = "group"
            op["ops"] = scene["symbols"][name]
            kind = "group"
        if kind == "group":
            op["ops"] = compile_ops(op.get("ops", []), scene, depth + 1)
        else:
            if any(k in op for k in GEOM_KEYS):
                op["P"] = geometry(op)
                for k in GEOM_KEYS:
                    op.pop(k, None)
            if "color" in op:
                op["color"] = parse_color(op["color"], scene.get("palette", {}))
        out.append(op)
    return out


def lerp_P(a, b, t):
    if len(a) != len(b):
        return a if t < 0.5 else b
    res = []
    for (pa, ca), (pb, cb) in zip(a, b):
        n = max(len(pa), len(pb), 2)
        ra, _ = resample(pa, count=n)
        rb, _ = resample(pb, count=n)
        res.append((ra + (rb - ra) * t, ca if t < 0.5 else cb))
    return res


def lerp_val(a, b, t):
    if isinstance(a, bool) or isinstance(b, bool):
        return a if t < 0.5 else b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a + (b - a) * t
    if (isinstance(a, list) and isinstance(b, list) and len(a) == len(b)
            and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in a + b)):
        return [x + (y - x) * t for x, y in zip(a, b)]
    return a if t < 0.5 else b


def lerp_op(a, b, t):
    if a["op"] != b["op"]:
        return copy.deepcopy(a if t < 0.5 else b)
    r = {}
    for k in set(a) | set(b):
        if k not in a or k not in b:
            r[k] = (a if t < 0.5 else b).get(k)
            if r[k] is None:
                r.pop(k)
        elif k == "P":
            r[k] = lerp_P(a[k], b[k], t)
        elif k == "ops":
            r[k] = lerp_ops(a[k], b[k], t)
        else:
            r[k] = lerp_val(a[k], b[k], t)
    return r


def match_keys(ops):
    seen, keys = {}, []
    for op in ops:
        if "id" in op:
            keys.append(("id", op["id"]))
        else:
            n = seen.get(op["op"], 0)
            seen[op["op"]] = n + 1
            keys.append((op["op"], n))
    return keys


def lerp_ops(A, B, t):
    """Фазовка между двумя рисунками: линии сопоставляются по id, иначе по порядку."""
    kb = dict(zip(match_keys(B), B))
    ka = match_keys(A)
    out = []
    for key, a in zip(ka, A):
        if key in kb:
            out.append(lerp_op(a, kb[key], t))
        elif t < 0.5:
            out.append(copy.deepcopy(a))
    if t >= 0.5:
        sa = set(ka)
        out.extend(copy.deepcopy(b) for k, b in zip(match_keys(B), B) if k not in sa)
    return out


def flatten(ops, M=None, sc=1.0, opacity=1.0, out=None, clip=None):
    """Раскрывает группы: применяет сдвиг/поворот/масштаб, получает плоский список мазков."""
    if out is None:
        out = []
    if M is None:
        M = np.eye(3)
    for op in ops:
        if op["op"] == "group":
            at = op.get("at", [0, 0])
            pv = op.get("pivot", [0, 0])
            s = op.get("scale", 1.0)
            sx, sy = (s, s) if isinstance(s, (int, float)) else s
            r = math.radians(op.get("rot", 0.0))
            fx = -1 if op.get("flip") else 1
            L = (np.array([[1, 0, at[0]], [0, 1, at[1]], [0, 0, 1]])
                 @ np.array([[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0], [0, 0, 1]])
                 @ np.diag([sx * fx, sy, 1])
                 @ np.array([[1, 0, -pv[0]], [0, 1, -pv[1]], [0, 0, 1]]))
            flatten(op["ops"], M @ L, sc * math.sqrt(abs(sx * sy)), opacity * op.get("opacity", 1.0), out,
                    op.get("clip", clip))
            continue
        o = dict(op)
        if "P" in o:
            o["P"] = [(P @ M[:2, :2].T + M[:2, 2], c) for P, c in o["P"]]
        if "at" in o:
            o["at"] = list(np.array([*o["at"], 1.0]) @ M.T)[:2]
        for k in ("size", "gap", "wobble", "soft"):
            if k in o:
                o[k] = o[k] * sc
        o["_scale"] = sc
        o["opacity"] = o.get("opacity", 1.0) * opacity
        if clip is not None and "clip" not in o:
            o["clip"] = clip
        out.append(o)
    return out


# ------------------------------------------------------------------ холст

class Canvas:
    def __init__(self, scene, scale=1.0):
        c = scene.get("canvas", {})
        self.scale = scale
        self.W = max(8, int(round(c.get("w", 1080) * scale)))
        self.H = max(8, int(round(c.get("h", 1080) * scale)))
        self.fps = c.get("fps", 12)
        self.palette = scene.get("palette", {})
        self.wobble_k = c.get("wobble", 1.0)
        self.boil = c.get("boil", False)
        seed = c.get("seed", 7)
        self.grain = self.make_grain(seed)
        paper = parse_color(c.get("paper", "#f6f1e7"), self.palette)
        tex = c.get("texture", 0.07)
        base = np.ones((self.H, self.W, 3)) * np.array(paper)
        base *= (1 - tex) + tex * self.grain[..., None] * 1.0
        self.paper = base
        self.bg = None

    def make_grain(self, seed):
        rng = np.random.default_rng(seed)
        g = np.zeros((self.H, self.W))
        for cell, amp in ((64, 0.35), (16, 0.3), (4, 0.25), (1.5, 0.35)):
            w, h = max(2, int(self.W / cell)), max(2, int(self.H / cell))
            small = Image.fromarray((rng.random((h, w)) * 255).astype(np.uint8))
            g += amp * np.asarray(small.resize((self.W, self.H), Image.BICUBIC), float) / 255
        g -= g.min()
        return g / max(g.max(), 1e-6)

    def empty_layer(self):
        return [np.zeros((self.H, self.W, 3)), np.zeros((self.H, self.W))]


def composite(layer, mask, color, mode="normal"):
    """Кладёт цвет с маской покрытия на слой (премультиплицированный RGBA)."""
    a = np.clip(mask, 0, 1)
    rows, cols = np.flatnonzero(a.any(1)), np.flatnonzero(a.any(0))
    if not len(rows):
        return
    ys = slice(rows[0], rows[-1] + 1)
    xs = slice(cols[0], cols[-1] + 1)
    rgb, A, a = layer[0][ys, xs], layer[1][ys, xs], a[ys, xs]
    col = np.asarray(color)
    if col.ndim == 3:  # цвет по пикселям (градиент)
        col = col[ys, xs]
    if mode == "multiply":
        rgb[:] = col * a[..., None] * (1 - A[..., None]) + rgb * (1 - a[..., None]) + a[..., None] * col * rgb
    else:
        rgb[:] = rgb * (1 - a[..., None]) + col * a[..., None]
    A[:] = A * (1 - a) + a


def over(dst_rgb, layer):
    rgb, A = layer
    return dst_rgb * (1 - A[..., None]) + rgb


# ------------------------------------------------------------------ мазки

def smooth_noise(s, amp, rng, lengths=(140, 55, 23)):
    out = np.zeros_like(s)
    for lam, w in zip(lengths, (0.55, 0.3, 0.15)):
        out += w * np.sin(2 * math.pi * s / lam + rng.uniform(0, 2 * math.pi))
    return out * amp


def wobble_pts(P, amp, rng, closed):
    if amp <= 0 or len(P) < 3:
        return P
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    d = np.gradient(P, axis=0)
    nrm = np.stack([-d[:, 1], d[:, 0]], 1)
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    off = smooth_noise(s, amp, rng)
    if closed:  # стык замкнутой линии не должен расходиться
        off = off - (off[-1] - off[0]) * (s / max(s[-1], 1e-9))
    return P + nrm * off[:, None]


def stroke_mask(cv, P, op, rng, closed):
    b = BRUSHES.get(op.get("brush", "ink"))
    if b is None:
        fail(f"нет кисти {op.get('brush')!r}; есть: {', '.join(BRUSHES)}")
    sc = cv.scale
    size = op.get("size", 4) * sc
    amp = op.get("wobble", b["wobble"] * op.get("_scale", 1)) * sc * cv.wobble_k
    pts, L = resample(P * sc, step=max(0.35, size * 0.1))
    pts = wobble_pts(pts, amp, rng, closed)
    n = len(pts)
    t = np.linspace(0, 1, n)
    if "pressure" in op:
        pr = np.asarray(op["pressure"], float)
        press = np.interp(t, np.linspace(0, 1, len(pr)), pr)
    else:
        t0, t1 = op.get("taper", b["taper"]) if not closed else (0, 0)
        ramp = np.minimum(1, np.minimum(t / max(t0, 1e-6), (1 - t) / max(t1, 1e-6)))
        press = b["floor"] + (1 - b["floor"]) * np.sqrt(np.clip(ramp, 0, 1))
        if L > 0:  # рука давит неровно
            press *= 1 + 0.08 * smooth_noise(t * L, 1, rng, (90, 37, 15))
    radius = np.maximum(size / 2 * press, 0.35)
    soft = op.get("soft", b["soft"])
    pad = int(radius.max() + soft * 2 + 3)
    x0 = max(0, int(pts[:, 0].min()) - pad)
    y0 = max(0, int(pts[:, 1].min()) - pad)
    x1 = min(cv.W, int(pts[:, 0].max()) + pad + 1)
    y1 = min(cv.H, int(pts[:, 1].max()) + pad + 1)
    if x1 <= x0 or y1 <= y0:
        return None, None
    m = np.zeros((y1 - y0, x1 - x0))
    airbrush = op.get("brush") == "airbrush"
    for (px, py), r in zip(pts, radius):
        rr = int(r + soft * 2 + 2)
        ax, ay = int(px) - rr, int(py) - rr
        bx, by = ax + 2 * rr + 1, ay + 2 * rr + 1
        cx0, cy0 = max(ax, x0), max(ay, y0)
        cx1, cy1 = min(bx, x1), min(by, y1)
        if cx1 <= cx0 or cy1 <= cy0:
            continue
        yy, xx = np.mgrid[cy0:cy1, cx0:cx1]
        dist = np.sqrt((xx + 0.5 - px) ** 2 + (yy + 0.5 - py) ** 2)
        if airbrush:
            a = np.exp(-(dist / max(r, 0.5)) ** 2 * 2.2)
        else:
            a = np.clip((r - dist) / max(soft, 0.5) + 0.5, 0, 1)
        sub = m[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
        np.maximum(sub, a, out=sub)
    g = op.get("grain", b["grain"])
    if g > 0:
        gr = cv.grain[y0:y1, x0:x1]
        if op.get("brush") == "chalk":
            m = m * np.clip((gr - 0.25) * 2.2, 0, 1)
        else:
            m = m * (1 - g + g * np.clip(gr * 1.5 - 0.1, 0, 1))
    return m * b["opacity"], (x0, y0, x1, y1)


def poly_mask(cv, subs, aa=2):
    """Заливка многоугольников со сглаживанием; рисуется только в их рамке — мелкие формы быстрые."""
    m = np.zeros((cv.H, cv.W))
    subs = [P for P, _ in subs if len(P) >= 3]
    if not subs:
        return m
    allp = np.vstack(subs)
    x0, y0 = max(0, int(math.floor(allp[:, 0].min())) - 2), max(0, int(math.floor(allp[:, 1].min())) - 2)
    x1, y1 = min(cv.W, int(math.ceil(allp[:, 0].max())) + 2), min(cv.H, int(math.ceil(allp[:, 1].max())) + 2)
    if x1 <= x0 or y1 <= y0:
        return m
    img = Image.new("L", ((x1 - x0) * aa, (y1 - y0) * aa), 0)
    d = ImageDraw.Draw(img)
    for P in subs:
        d.polygon([tuple(p) for p in (P - (x0, y0)) * aa], fill=255)
    m[y0:y1, x0:x1] = np.asarray(img.resize((x1 - x0, y1 - y0), Image.BOX), float) / 255
    return m


# ------------------------------------------------------------------ заливка ведром

def flood(open_mask, sx, sy):
    """Заливка по связной области: обход по горизонтальным отрезкам (быстро на больших кадрах)."""
    H, W = open_mask.shape
    if not (0 <= sx < W and 0 <= sy < H) or not open_mask[sy, sx]:
        return None
    runs = []
    for y in range(H):
        row = open_mask[y].astype(np.int8)
        d = np.diff(np.concatenate([[0], row, [0]]))
        st, en = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        runs.append((st, en))
    region = np.zeros_like(open_mask, bool)
    st, en = runs[sy]
    k = int(np.searchsorted(st, sx, side="right") - 1)
    stack = [(sy, k)]
    done = set(stack)
    while stack:
        y, k = stack.pop()
        s, e = runs[y][0][k], runs[y][1][k]
        region[y, s:e] = True
        for ny in (y - 1, y + 1):
            if 0 <= ny < H:
                ns, ne = runs[ny]
                lo = bisect.bisect_right(ne.tolist(), s) if len(ne) else 0
                j = lo
                while j < len(ns) and ns[j] < e:
                    if (ny, j) not in done:
                        done.add((ny, j))
                        stack.append((ny, j))
                    j += 1
    return region


def bucket_mask(cv, barrier, op):
    at = op.get("at")
    if at is None:
        fail("у заливки fill нужна точка at: [x, y] внутри замкнутого контура")
    gap = max(0, int(round(op.get("gap", 2) * cv.scale)))
    bar = Image.fromarray(((barrier > op.get("threshold", 0.3)) * 255).astype(np.uint8))
    if gap:
        bar = bar.filter(ImageFilter.MaxFilter(2 * gap + 1))
    open_mask = np.asarray(bar) == 0
    sx, sy = int(at[0] * cv.scale), int(at[1] * cv.scale)
    region = flood(open_mask, sx, sy)
    if region is None:
        print(f"rasterpen: заливка в точке {at} попала на линию или за холст — пропущена", file=sys.stderr)
        return None
    if region.mean() > 0.6 and not op.get("allow_big"):
        print(f"rasterpen: заливка в {at} утекла на {region.mean():.0%} кадра — контур не замкнут? "
              f"(увеличьте gap или закройте линию)", file=sys.stderr)
    img = Image.fromarray((region * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * gap + 3))
    return np.asarray(img, float) / 255


def wash_mask(cv, subs, op, rng):
    """Акварель: неровный край, затёк к краю, зерно бумаги."""
    sc = cv.scale
    amp = op.get("wobble", 3.0) * sc * cv.wobble_k
    ws = []
    for P, c in subs:
        R, _ = resample(P * sc, step=2)
        ws.append((wobble_pts(R, amp, rng, True), True))
    m = poly_mask(cv, ws)
    img = Image.fromarray((m * 255).astype(np.uint8))
    soft = img.filter(ImageFilter.GaussianBlur(max(0.6, op.get("soft", 1.5) * sc)))
    m = np.asarray(soft, float) / 255
    wide = np.asarray(img.filter(ImageFilter.GaussianBlur(7 * sc)), float) / 255
    edge = np.clip(m - wide, 0, 1) * op.get("edge", 1.4)
    gran = op.get("granulation", 0.35)
    return np.clip(m * (1 - gran + gran * cv.grain) + edge, 0, 1)


# ------------------------------------------------------------------ рисунок

def draw_ops(cv, ops, seed, base_rgb):
    layers = {k: cv.empty_layer() for k in LAYERS}
    flat = flatten(ops)
    # линии слоя ink рисуются первыми: по ним считается заливка ведром
    order = sorted(range(len(flat)), key=lambda i: 0 if flat[i].get("layer", default_layer(flat[i])) == "ink" else 1)
    for idx in order:
        op = flat[idx]
        rng = np.random.default_rng(int(hashlib.md5(f"{seed}:{op.get('id', idx)}:{idx}".encode()).hexdigest()[:8], 16))
        kind = op["op"]
        lay = layers.get(op.get("layer", default_layer(op)))
        if lay is None:
            fail(f"слой {op.get('layer')!r} не существует; есть: {', '.join(LAYERS)}")
        color = op.get("color", parse_color(cv.palette.get("ink", "#1d1b1a"), cv.palette))
        opacity = op.get("opacity", 1.0)
        clipm = clip_mask(cv, op)
        if clipm is not None:
            opacity = clipm * opacity
        if kind in ("stroke", "erase"):
            for P, closed in op.get("P", []):
                m, box = stroke_mask(cv, P, op, rng, closed)
                if m is None:
                    continue
                x0, y0, x1, y1 = box
                if clipm is not None:
                    m = m * clipm[y0:y1, x0:x1]
                if kind == "erase":
                    rgb, A = lay
                    k = 1 - np.clip(m, 0, 1)
                    rgb[y0:y1, x0:x1] *= k[..., None]
                    A[y0:y1, x0:x1] *= k
                    continue
                sub = [lay[0][y0:y1, x0:x1], lay[1][y0:y1, x0:x1]]
                composite(sub, m * op.get("opacity", 1.0), color, op.get("blend", "normal"))
        elif kind == "shape":
            subs = op.get("P", [])
            if op.get("wobble", 0):
                subs = [(wobble_pts(resample(P, step=2)[0], op["wobble"], rng, True), True) for P, _ in subs]
            sc_subs = [(P * cv.scale, c) for P, c in subs]
            composite(lay, poly_mask(cv, sc_subs) * opacity, color, op.get("blend", "normal"))
        elif kind == "gradient":
            subs = op.get("P") or [(np.array([[0, 0], [cv.W, 0], [cv.W, cv.H], [0, cv.H]], float) / cv.scale, True)]
            m = poly_mask(cv, [(P * cv.scale, c) for P, c in subs])
            composite(lay, m * opacity, gradient_colors(cv, op, subs), op.get("blend", "normal"))
        elif kind == "text":
            composite(lay, text_mask(cv, op) * opacity, color, op.get("blend", "normal"))
        elif kind == "fill":
            m = bucket_mask(cv, layers["ink"][1], op)
            if m is not None:
                composite(lay, m * opacity, color, op.get("blend", "normal"))
        elif kind == "wash":
            m = wash_mask(cv, op.get("P", []), op, rng)
            composite(lay, m * op.get("opacity", 0.6) * (1 if clipm is None else clipm), color,
                      op.get("blend", "multiply"))
        else:
            fail(f"неизвестная операция {kind!r}; есть stroke, fill, shape, wash, gradient, text, erase, group, use")
    rgb = base_rgb.copy()
    for k in LAYERS:
        rgb = over(rgb, layers[k])
    return rgb


def clip_mask(cv, op):
    """clip: [x, y, w, h] в координатах кадра — рисовать только внутри рамки (у группы — для всех внутри)."""
    c = op.get("clip")
    if c is None:
        return None
    x, y, w, h = (v * cv.scale for v in c)
    m = np.zeros((cv.H, cv.W))
    m[max(0, int(y)):max(0, int(y + h)), max(0, int(x)):max(0, int(x + w))] = 1
    return m


def gradient_colors(cv, op, subs):
    """Цвета градиента по пикселям: colors — список цветов, angle — 0 сверху вниз, 90 слева направо."""
    cols = op.get("colors")
    if not cols or len(cols) < 2:
        fail("у gradient нужен список colors минимум из двух цветов")
    cols = np.array([parse_color(c, cv.palette) for c in cols])
    allp = np.vstack([P for P, _ in subs]) * cv.scale
    a = math.radians(op.get("angle", 0))
    d = np.array([math.sin(a), math.cos(a)])
    proj = allp @ d
    lo, hi = proj.min(), proj.max()
    if "span" in op:  # общий отрезок градиента для нескольких форм (полосы на фоне неба)
        lo, hi = op["span"][0] * cv.scale, op["span"][1] * cv.scale
    yy, xx = np.mgrid[0:cv.H, 0:cv.W]
    t = np.clip(((xx + 0.5) * d[0] + (yy + 0.5) * d[1] - lo) / max(hi - lo, 1e-6), 0, 1)
    stops = np.asarray(op.get("stops", np.linspace(0, 1, len(cols))), float)
    if op.get("bands"):  # ретро-полосы вместо плавного перехода
        t = np.floor(t * op["bands"]) / max(op["bands"] - 1, 1)
    out = np.stack([np.interp(t, stops, cols[:, k]) for k in range(3)], -1)
    return out


FONT_FILES = {
    "regular": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf",
                "/System/Library/Fonts/Supplemental/Arial.ttf"],
    "bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
             "/System/Library/Fonts/Supplemental/Arial Bold.ttf"],
    "condensed": ["/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"],
    "serif": ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", "C:/Windows/Fonts/georgiab.ttf"],
}


def text_mask(cv, op):
    """Надпись: text, at [x,y] (левый верх; anchor "mm" — центр), size, font, rot, spacing."""
    sc = cv.scale
    name = op.get("font", "bold")
    path = next((p for p in FONT_FILES.get(name, [name]) if Path(p).exists()), None)
    f = ImageFont.truetype(path, max(4, int(op.get("size", 32) * sc))) if path else ImageFont.load_default()
    img = Image.new("L", (cv.W, cv.H), 0)
    d = ImageDraw.Draw(img)
    x, y = op.get("at", [0, 0])
    d.multiline_text((x * sc, y * sc), str(op.get("text", "")), font=f, fill=255, anchor=op.get("anchor", "la"),
                     spacing=int(op.get("spacing", 6) * sc), align=op.get("align", "left"))
    if op.get("rot"):
        img = img.rotate(-op["rot"], resample=Image.BICUBIC, center=(x * sc, y * sc))
    return np.asarray(img, float) / 255


def default_layer(op):
    return "ink" if op["op"] in ("stroke", "erase") else "paint"


def to_image(rgb):
    return Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8))


# ------------------------------------------------------------------ лента кадров

def load_scene(path):
    try:
        scene = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        fail(f"{path}: ошибка JSON в строке {e.lineno}: {e.msg}")
    scene.setdefault("keys", {})
    return scene


def replace_ids(ops, repl, used):
    """Заменяет операции с теми же id (в том числе внутри групп)."""
    out = []
    for op in ops:
        if op.get("id") in repl:
            used.add(op["id"])
            new = repl[op["id"]]
            if new is not None:
                out.append(new)
        elif "ops" in op:
            out.append(dict(op, ops=replace_ids(op["ops"], repl, used)))
        else:
            out.append(op)
    return out


def raw_key(scene, name, stack=()):
    """Ключ — список операций или {"from": другой ключ, "set": [...], "add": [...], "remove": [id]}."""
    if name in stack:
        fail(f"ключи ссылаются друг на друга по кругу: {' → '.join(stack + (name,))}")
    v = scene["keys"].get(name)
    if v is None:
        fail(f"ключа {name!r} нет в keys")
    if isinstance(v, list):
        return v
    ops = copy.deepcopy(raw_key(scene, v["from"], stack + (name,)))
    repl = {op["id"]: op for op in v.get("set", [])}
    if any("id" not in op for op in v.get("set", [])):
        fail(f"ключ {name!r}: у каждой операции в set нужен id")
    repl.update({i: None for i in v.get("remove", [])})
    used = set()
    ops = replace_ids(ops, repl, used)
    missing = set(repl) - used
    if missing:
        fail(f"ключ {name!r}: в {v['from']!r} нет id {', '.join(sorted(missing))}")
    return ops + v.get("add", [])


def compiled_keys(scene):
    return {k: compile_ops(raw_key(scene, k), scene) for k in scene["keys"]}


def timeline(scene, keys):
    """Разворачивает timeline в список рисунков: (ops, сколько кадров держать, метка)."""
    out = []
    tl = scene.get("timeline") or [{"key": k} for k in keys]
    default_hold = scene.get("canvas", {}).get("hold", 2)
    for i, item in enumerate(tl):
        hold = int(item.get("hold", default_hold))
        if "key" in item:
            k = item["key"]
            if k not in keys:
                fail(f"timeline[{i}]: ключа {k!r} нет в keys")
            out.append((keys[k], hold, k, item.get("boil")))
        elif "tween" in item:
            a, b = item["tween"]
            for k in (a, b):
                if k not in keys:
                    fail(f"timeline[{i}]: ключа {k!r} нет в keys")
            n = int(item.get("n", 1))
            ease = EASES.get(item.get("ease", "inout"))
            if ease is None:
                fail(f"timeline[{i}]: нет кривой {item.get('ease')!r}; есть {', '.join(EASES)}")
            for j in range(1, n + 1):
                t = ease(j / (n + 1))
                out.append((lerp_ops(keys[a], keys[b], t), hold, f"{a}>{b} {j}/{n}", item.get("boil")))
        else:
            fail(f"timeline[{i}]: нужен key или tween")
    return out


def base_for(cv, scene):
    if cv.bg is None:
        bg_ops = compile_ops(scene.get("background", []), scene)
        cv.bg = draw_ops(cv, bg_ops, "bg", cv.paper) if bg_ops else cv.paper
    return cv.bg


def render_all(scene, scale, only=None):
    cv = Canvas(scene, scale)
    keys = compiled_keys(scene)
    base = base_for(cv, scene)
    frames, labels = [], []
    for di, (ops, hold, label, boil) in enumerate(timeline(scene, keys)):
        boil = cv.boil if boil is None else boil
        img = None
        for h in range(hold):
            if img is None or boil:
                img = to_image(draw_ops(cv, ops, f"{di}:{h if boil else 0}", base))
            frames.append(img)
            labels.append(label)
    return cv, frames, labels


# ------------------------------------------------------------------ просмотр

def font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/crosextra/Carlito-Regular.ttf",
              "/System/Library/Fonts/Supplemental/Arial.ttf", "C:/Windows/Fonts/arial.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def add_grid(img, step=50, scale=1.0):
    """Сетка координат сцены — чтобы, глядя на кадр, точно назвать, куда сдвинуть точку."""
    img = img.convert("RGB").copy()
    d = ImageDraw.Draw(img, "RGBA")
    f = font(max(10, int(13 * max(scale, 0.6))))
    W, H = img.size
    k = 0
    while k * step * scale < max(W, H):
        v = k * step * scale
        strong = k % 2 == 0
        col = (40, 110, 255, 110 if strong else 45)
        d.line([(v, 0), (v, H)], fill=col)
        d.line([(0, v), (W, v)], fill=col)
        if strong and k:
            d.text((v + 2, 2), str(k * step), fill=(30, 80, 220, 230), font=f)
            d.text((2, v + 1), str(k * step), fill=(30, 80, 220, 230), font=f)
        k += 1
    return img


def contact_sheet(frames, labels, cols=4, tile=300, onion=False):
    W, H = frames[0].size
    th = int(tile * H / W)
    rows = math.ceil(len(frames) / cols)
    sheet = Image.new("RGB", (cols * tile, rows * (th + 22)), "white")
    d = ImageDraw.Draw(sheet)
    f = font(14)
    for i, fr in enumerate(frames):
        im = fr.convert("RGB")
        if onion and i > 0:  # прошлый кадр розовой «калькой»
            prev = np.asarray(frames[i - 1].convert("L"), float) / 255
            cur = np.asarray(im, float) / 255
            ghost = np.stack([np.ones_like(prev), 0.55 + 0.45 * prev, 0.6 + 0.4 * prev], -1)
            im = Image.fromarray((np.minimum(cur, ghost) * 255).astype(np.uint8))
        x, y = (i % cols) * tile, (i // cols) * (th + 22)
        sheet.paste(im.resize((tile, th), Image.LANCZOS), (x, y + 20))
        d.text((x + 4, y + 2), f"{i + 1}  {labels[i]}", fill="black", font=f)
        d.rectangle([x, y + 20, x + tile - 1, y + 20 + th - 1], outline=(200, 200, 200))
    return sheet


def save_video(out, frames, fps, gif, mp4):
    fdir = out / "frames"
    if gif:
        frames[0].save(out / "anim.gif", save_all=True, append_images=frames[1:],
                       duration=int(1000 / fps), loop=0, optimize=False)
        print(f"GIF: {out / 'anim.gif'}")
    if mp4:
        if not shutil.which("ffmpeg"):
            print("rasterpen: нет ffmpeg — MP4 не собран (GIF и PNG есть)", file=sys.stderr)
            return
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
                        "-i", str(fdir / "%04d.png"), "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(out / "anim.mp4")],
                       check=True, stdin=subprocess.DEVNULL)
        print(f"MP4: {out / 'anim.mp4'}")


# ------------------------------------------------------------------ CLI

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("render", help="все кадры + GIF/MP4/листы")
    r.add_argument("scene")
    r.add_argument("-o", "--out", default="out")
    r.add_argument("--gif", action="store_true")
    r.add_argument("--mp4", action="store_true")
    r.add_argument("--sheet", action="store_true", help="контактный лист всех кадров")
    r.add_argument("--onion", action="store_true", help="лист с калькой прошлого кадра")
    r.add_argument("--scale", type=float, default=1.0, help="0.5 — быстрый черновик")
    k = sp.add_parser("key", help="один ключевой рисунок")
    k.add_argument("scene")
    k.add_argument("name")
    k.add_argument("-o", "--out", default="key.png")
    k.add_argument("--grid", action="store_true")
    k.add_argument("--scale", type=float, default=1.0)
    f = sp.add_parser("frame", help="один кадр ленты (с 1)")
    f.add_argument("scene")
    f.add_argument("n", type=int)
    f.add_argument("-o", "--out", default="frame.png")
    f.add_argument("--grid", action="store_true")
    f.add_argument("--scale", type=float, default=1.0)
    g = sp.add_parser("grid", help="сетка координат поверх картинки")
    g.add_argument("image")
    g.add_argument("-o", "--out", default="grid.png")
    g.add_argument("--step", type=int, default=50)
    a = ap.parse_args()

    if a.cmd == "grid":
        add_grid(Image.open(a.image), a.step).save(a.out)
        print(a.out)
        return
    scene = load_scene(a.scene)
    if a.cmd == "key":
        cv = Canvas(scene, a.scale)
        keys = compiled_keys(scene)
        if a.name not in keys:
            fail(f"ключа {a.name!r} нет; есть: {', '.join(keys)}")
        img = to_image(draw_ops(cv, keys[a.name], "key", base_for(cv, scene)))
        (add_grid(img, scale=a.scale) if a.grid else img).save(a.out)
        print(a.out)
        return
    cv, frames, labels = render_all(scene, a.scale)
    if a.cmd == "frame":
        if not 1 <= a.n <= len(frames):
            fail(f"кадров {len(frames)}, номер {a.n} вне диапазона")
        img = frames[a.n - 1]
        (add_grid(img, scale=a.scale) if a.grid else img).save(a.out)
        print(f"{a.out}  ({labels[a.n - 1]})")
        return
    out = Path(a.out)
    fdir = out / "frames"
    if fdir.exists():
        shutil.rmtree(fdir)
    fdir.mkdir(parents=True)
    for i, fr in enumerate(frames):
        fr.save(fdir / f"{i + 1:04d}.png")
    print(f"{len(frames)} кадров ({len(frames) / cv.fps:.1f} с при {cv.fps} fps) → {fdir}")
    if a.sheet:
        contact_sheet(frames, labels).save(out / "sheet.png")
        print(f"лист: {out / 'sheet.png'}")
    if a.onion:
        contact_sheet(frames, labels, onion=True).save(out / "onion.png")
        print(f"калька: {out / 'onion.png'}")
    save_video(out, frames, cv.fps, a.gif, a.mp4)


if __name__ == "__main__":
    main()
