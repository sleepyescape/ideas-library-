#!/usr/bin/env python3
"""scene — аниме-сцена: живописный фон из фото, глубина, камера с параллаксом, свет и частицы.

Кадр аниме — это слои: нарисованный фон (небо, облака, свет, воздушная перспектива),
персонажи (cel-заливка и линия — делает roto.py --alpha), и композитинг: свечение, лучи,
блик объектива, частицы, глубина резкости, цветокоррекция, многоплановая камера.

  scene.py bg photo.jpg -o bg.png --look shinkai          живописный фон из фото (+ bg_depth.png)
  scene.py render scene.json -o out                       сцена → out/scene.mp4 + лист кадров
  scene.py frame scene.json 2.5 -o f.png                   один кадр на секунде 2.5 (проверка)
  scene.py looks                                           список «видов»

Сцена (JSON):
{
  "size": [1280, 720], "fps": 24, "dur": 6,
  "background": {"image": "photo.jpg", "look": "shinkai", "sky": "replace", "clouds": 0.5,
                 "sun": [0.75, 0.25], "paint": 1.0},
  "camera": {"from": {"x": 0, "y": 0, "zoom": 1.0}, "to": {"x": 40, "y": -10, "zoom": 1.08},
             "ease": "inout", "parallax": 1.0, "shake": 0},
  "characters": [{"frames": "roto_out/alpha", "at": [0.5, 0.95], "height": 0.7, "depth": 0.8, "fps": 12}],
  "fx": {"bloom": 0.6, "rays": 0.4, "flare": 0.5, "dof": {"focus": 0.8, "amount": 6},
         "particles": [{"type": "petals", "count": 50}], "grain": 0.04, "vignette": 0.35, "aberration": 1.0}
}
Нужны: numpy, Pillow, opencv-contrib-python-headless, onnxruntime (модель глубины скачается сама).
"""
import argparse
import json
import math
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import numpy as np

try:
    import cv2
except ImportError:
    sys.exit("scene: нужен OpenCV — pip install opencv-contrib-python-headless")

CACHE = Path.home() / ".cache" / "roto"
DEPTH_URL = "https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx"

LOOKS = {
    # небо сверху → к горизонту, облака, тень облаков, солнце, дымка, насыщенность, тепло света, цвет теней
    "shinkai": dict(sky=["#1d4fae", "#3f8be0", "#8cc8ff", "#e2f3ff"], cloud="#ffffff", cloud_sh="#8fb0de",
                    sun="#fff3d2", haze="#b9d9ff", haze_k=0.5, sat=1.4, warm=0.1, shadow="#28307a", contrast=1.12,
                    bloom=0.55, rays=0.35),
    "ghibli":  dict(sky=["#4f86cf", "#86bbea", "#c6e3f4", "#f3efdc"], cloud="#fffdf4", cloud_sh="#a9bfd6",
                    sun="#fff6dc", haze="#dbe8e2", haze_k=0.45, sat=1.15, warm=0.08, shadow="#34505e", contrast=1.02,
                    bloom=0.3, rays=0.15),
    "dusk":    dict(sky=["#24185a", "#6d358a", "#e2667a", "#ffb276", "#ffe0a0"], cloud="#ffd2a8", cloud_sh="#9a6aa6",
                    sun="#ffd79a", haze="#ff9f86", haze_k=0.55, sat=1.3, warm=0.3, shadow="#3a1c5e", contrast=1.1,
                    bloom=0.75, rays=0.5),
    "night":   dict(sky=["#03060f", "#0a1430", "#16285a", "#2c4278"], cloud="#33456f", cloud_sh="#141e3a",
                    sun="#dfe8ff", haze="#1b2d5c", haze_k=0.5, sat=1.1, warm=0.0, shadow="#0b0c2a", contrast=1.15,
                    bloom=0.85, rays=0.2, darken=0.5, stars=True),
    "neon":    dict(sky=["#070414", "#1c0b3a", "#4a1460", "#a8236e"], cloud="#4a2a6a", cloud_sh="#1a0d30",
                    sun="#ff8fd0", haze="#7a2a8a", haze_k=0.55, sat=1.45, warm=0.0, shadow="#14063a", contrast=1.2,
                    bloom=0.9, rays=0.2, darken=0.6, tint="#ff4fa3", stars=True),
    "summer":  dict(sky=["#0f5fd0", "#2f9bf0", "#7fd0ff", "#d8f4ff"], cloud="#ffffff", cloud_sh="#9fc2ea",
                    sun="#fffbe6", haze="#cfeaff", haze_k=0.4, sat=1.5, warm=0.12, shadow="#204a8a", contrast=1.15,
                    bloom=0.6, rays=0.45),
}


def fail(msg):
    sys.exit(f"scene: {msg}")


def hexc(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def smoothstep(a, b, x):
    t = np.clip((x - a) / max(b - a, 1e-6), 0, 1)
    return t * t * (3 - 2 * t)


def ease(t, kind="inout"):
    t = min(max(t, 0.0), 1.0)
    return {"linear": t, "in": t * t, "out": 1 - (1 - t) ** 2, "inout": t * t * (3 - 2 * t)}.get(kind, t)


def load_rgb(path, size=None):
    img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if img is None:
        fail(f"не открывается картинка {path}")
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    if img.shape[2] == 4:
        img = img[..., :3]
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    img = trim_bars(img)
    if size:
        img = cover(img, size)
    return img


def trim_bars(img, thr=24):
    """Срезать чёрные поля (letterbox/pillarbox) у кадров из видео."""
    lum = img.max(2)
    rows = np.flatnonzero(np.percentile(lum, 90, axis=1) > thr)
    cols = np.flatnonzero(np.percentile(lum, 90, axis=0) > thr)
    if len(rows) < img.shape[0] * 0.5 or len(cols) < img.shape[1] * 0.5:
        return img
    pad = 2
    return img[rows[0] + pad:rows[-1] + 1 - pad, cols[0] + pad:cols[-1] + 1 - pad]


def cover(img, size):
    """Вписать с обрезкой (как background-size: cover)."""
    W, H = size
    h, w = img.shape[:2]
    s = max(W / w, H / h)
    r = cv2.resize(img, (max(W, int(round(w * s))), max(H, int(round(h * s)))), interpolation=cv2.INTER_LANCZOS4)
    y0, x0 = (r.shape[0] - H) // 2, (r.shape[1] - W) // 2
    return r[y0:y0 + H, x0:x0 + W]


# ------------------------------------------------------------------ глубина

_DEPTH = None


def depth_map(rgb):
    """Относительная близость 0 (даль, небо) … 1 (ближний план). Depth Anything v2 small."""
    global _DEPTH
    import onnxruntime as ort
    model = CACHE / "depth_anything_v2_small.onnx"
    if not model.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        print("scene: скачиваю модель глубины (~100 МБ)…", file=sys.stderr)
        urllib.request.urlretrieve(DEPTH_URL, model)
    if _DEPTH is None:
        _DEPTH = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
    h, w = rgb.shape[:2]
    s = 518 / max(h, w)
    th, tw = max(14, int(h * s) // 14 * 14), max(14, int(w * s) // 14 * 14)
    x = cv2.resize(rgb, (tw, th), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    x = ((x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]).transpose(2, 0, 1)[None].astype(np.float32)
    d = _DEPTH.run(None, {_DEPTH.get_inputs()[0].name: x})[0][0]
    d = cv2.resize(d, (w, h), interpolation=cv2.INTER_CUBIC)
    d = (d - d.min()) / max(d.max() - d.min(), 1e-6)
    return cv2.ximgproc.guidedFilter(rgb, d.astype(np.float32), 8, 1e-3).clip(0, 1)


# ------------------------------------------------------------------ шум, облака, небо

def fbm(h, w, rng, base=0.25, octaves=6, aspect=1.0):
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        cells = base * 2 ** o
        gh, gw = max(2, int(h / max(h, w) * 8 * cells) + 2), max(2, int(w / max(h, w) * 8 * cells * aspect) + 2)
        g = rng.random((gh, gw)).astype(np.float32)
        out += amp * cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC)
        tot += amp
        amp *= 0.5
    out /= tot
    return (out - out.min()) / max(out.max() - out.min(), 1e-6)


def paint_sky(h, w, horizon, look, rng, clouds=0.5, sun=None):
    cols = [hexc(c) for c in look["sky"]]
    y = np.clip(np.arange(h, dtype=np.float32) / max(horizon, 1), 0, 1) ** 0.9
    stops = np.linspace(0, 1, len(cols))
    grad = np.stack([np.interp(y, stops, [c[k] for c in cols]) for k in range(3)], -1)
    sky = np.repeat(grad[:, None, :], w, 1)
    if look.get("stars"):
        st = rng.random((h, w)) > 0.9985
        sky = np.maximum(sky, st[..., None] * (0.6 + 0.4 * rng.random((h, w, 1))) * (1 - y[:, None, None]))
    if sun is not None:
        sx, sy = sun[0] * w, sun[1] * h
        yy, xx = np.mgrid[0:h, 0:w]
        r = np.sqrt((xx - sx) ** 2 + (yy - sy) ** 2) / max(w, h)
        sc = hexc(look["sun"])
        g = (np.exp(-(r / 0.2) ** 2) * 0.5 + np.exp(-(r / 0.035) ** 2))[..., None]
        sky = 1 - (1 - sky) * (1 - np.clip(sc * g, 0, 1))      # «экран»: свет, а не пересвеченный циан
    if clouds > 0:
        sky = draw_cumulus(sky, horizon, look, rng, clouds, sun)
    return np.clip(sky, 0, 1)


def cumulus(w, h, rng, L):
    """Одно кучевое облако h×w: клубы-шары, каждый освещён как сфера (L — направление на свет).
    Возвращает (маска, освещённость 0..1, кромка к свету) — холст с запасом, дно на 86% высоты."""
    ow, oh = w, h
    w, h = int(ow * 1.3), int(oh * 1.7)
    m = np.zeros((h, w), np.float32)
    lt = np.zeros((h, w), np.float32)
    base = int(h * 0.9)
    h0, w0, sx0 = oh, ow, ow * 0.15
    puffs = []
    n = int(6 + 6 * ow / oh)
    for k in range(n):                                          # нижний ряд — широкий
        t = (k + rng.random() * 0.5) / n
        hump = math.sin(math.pi * t) ** 0.7
        r = h0 * (0.1 + 0.18 * hump) * (0.7 + 0.6 * rng.random())
        puffs.append((sx0 + w0 * (0.06 + 0.88 * t), base - r * 0.55, r))
    for k in range(int(6 + 4 * w0 / h0)):                         # верхние клубы — «шапка»
        t = 0.2 + 0.6 * rng.random()
        hump = math.sin(math.pi * t)
        r = h0 * (0.1 + 0.2 * hump) * (0.6 + 0.6 * rng.random())
        puffs.append((sx0 + w0 * t, base - h0 * (0.25 + 0.4 * hump) * (0.7 + 0.5 * rng.random()), r))
    puffs.sort(key=lambda p: -p[1] + p[2] * 0.3)                # сначала нижние, верхние ложатся сверху
    lx, ly, lz = L
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for cx, cy, r in puffs:
        x0, x1, y0, y1 = max(0, int(cx - r)), min(w, int(cx + r) + 1), max(0, int(cy - r)), min(h, int(cy + r) + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        dx, dy = (xx[y0:y1, x0:x1] - cx) / r, (yy[y0:y1, x0:x1] - cy) / r
        rr = dx * dx + dy * dy
        inside = np.clip((1 - rr) * r * 0.6, 0, 1)              # мягкий край в ~1 пиксель
        nz = np.sqrt(np.clip(1 - rr, 0, 1))
        sh = np.clip(dx * lx + dy * ly + nz * lz, 0, 1)
        sh = sh * (0.75 + 0.25 * (1 - (cy / h)))                # нижние клубы чуть темнее
        sub_m, sub_l = m[y0:y1, x0:x1], lt[y0:y1, x0:x1]
        lt[y0:y1, x0:x1] = sub_l * (1 - inside) + sh * inside
        m[y0:y1, x0:x1] = np.maximum(sub_m, inside)
    m[base:] = 0
    lt = lt * np.clip((base - yy) / (h0 * 0.25), 0.55, 1)       # плоское дно в тени
    edge = np.clip(m - cv2.GaussianBlur(m, (0, 0), max(1.0, h * 0.025)), 0, 1)
    return m, lt, edge


def draw_cumulus(sky, horizon, look, rng, amount, sun):
    """Аниме-облака: силуэт из клубов, свет со стороны солнца, 3 тона, светящаяся кромка."""
    H, W = sky.shape[:2]
    n = int(2 + amount * 7)
    lit, shade = hexc(look["cloud"]), hexc(look["cloud_sh"])
    mid = shade * 0.4 + lit * 0.6
    sun_c = hexc(look["sun"])
    items = []
    for _ in range(n):
        depth = rng.random() ** 0.8                             # 0 — у горизонта, 1 — над головой
        cy = horizon * (0.9 - 0.72 * depth) + rng.normal(0, horizon * 0.03)
        cw = W * (0.08 + 0.22 * depth) * (0.7 + 0.6 * rng.random())
        ch = cw * (0.42 + 0.25 * rng.random()) * (0.6 + 0.4 * depth)
        items.append((depth, rng.random() * W, cy, cw, ch))
    items.sort()
    sx = sun[0] * W if sun is not None else W * 0.6
    sy = sun[1] * H if sun is not None else -H * 0.5
    for depth, cx, cy, cw, ch in items:
        w, h = max(10, int(cw)), max(8, int(ch))
        lx, ly = sx - cx, sy - cy
        ln = math.hypot(lx, ly) or 1
        L = np.array([lx / ln * 0.75, ly / ln * 0.75, 0.55])
        m, lt, edge = cumulus(w, h, rng, L / np.linalg.norm(L))
        q = np.digitize(lt, [0.22, 0.5]).astype(np.float32)    # 3 тона: тень / полутон / свет
        col = np.where((q == 0)[..., None], shade, np.where((q == 1)[..., None], mid, lit))
        col = col + sun_c * (edge * (lt > 0.6))[..., None] * 0.5
        haze = (1 - depth) * 0.35
        h, w = m.shape
        cy = max(cy, h * 0.8)                                    # не обрезать шапку облака краем кадра
        x0, y0 = int(cx - w / 2), int(cy - h * 0.9)
        X0, Y0, X1, Y1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
        if X1 <= X0 or Y1 <= Y0:
            continue
        sm, sc = m[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0], col[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
        bg = sky[Y0:Y1, X0:X1]
        sc = sc * (1 - haze) + cv2.GaussianBlur(bg, (0, 0), 3) * haze
        sky[Y0:Y1, X0:X1] = bg * (1 - sm[..., None]) + sc * sm[..., None]
    return sky


# ------------------------------------------------------------------ живописный фон

def grade(f, look, lum=None):
    if lum is None:
        lum = f @ np.array([0.299, 0.587, 0.114], np.float32)
    hsv = cv2.cvtColor(np.clip(f, 0, 1).astype(np.float32), cv2.COLOR_RGB2HSV)
    hsv[..., 1] = np.clip(hsv[..., 1] * look["sat"], 0, 1)
    f = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
    sh = hexc(look["shadow"])
    f = f + (sh - f) * ((1 - lum) ** 2.2 * 0.45)[..., None]
    f = f + (hexc(look["sun"]) - f) * (lum ** 3 * look["warm"])[..., None]
    f = 0.5 + (f - 0.5) * look["contrast"]
    if look.get("darken"):
        f = f * (1 - look["darken"] * (0.55 + 0.45 * (1 - lum[..., None])))
    if look.get("tint"):
        f = f + (hexc(look["tint"]) - f) * 0.12
    return np.clip(f, 0, 1)


def painterly(rgb, amount=1.0):
    """Фото → живопись: упрощённые мазки, чистые цветовые пятна, ровные края."""
    x = rgb
    for _ in range(2):
        x = cv2.bilateralFilter(x, 9, 30, 7)
    x = cv2.pyrMeanShiftFiltering(x, 4, 12)
    try:
        oil = cv2.xphoto.oilPainting(x, 3, 1)
        x = cv2.addWeighted(x, 0.6, oil, 0.4, 0)
    except Exception:
        pass
    x = cv2.edgePreservingFilter(x, flags=cv2.RECURS_FILTER, sigma_s=20, sigma_r=0.2)
    # вернуть рисунок мелких форм (скалы, листва) — как прорисовка кистью на фоне
    det = rgb.astype(np.float32) - cv2.GaussianBlur(rgb, (0, 0), 2).astype(np.float32)
    x = np.clip(x.astype(np.float32) + det * 0.6, 0, 255).astype(np.uint8)
    return cv2.addWeighted(rgb, 1 - amount, x, amount, 0) if amount < 1 else x


def build_background(bgcfg, size, seed=3):
    """Готовит фон: (картинка 0..1, близость 0..1). Кэширует результат рядом с исходником."""
    W, H = size
    rng = np.random.default_rng(seed)
    look = dict(LOOKS[bgcfg.get("look", "shinkai")])
    src = load_rgb(bgcfg["image"], (W, H))
    d = depth_map(src)
    paint = bgcfg.get("paint", 1.0)
    base = painterly(src, paint).astype(np.float32) / 255 if paint > 0 else src.astype(np.float32) / 255
    f = grade(base, look)
    sky_mode = bgcfg.get("sky", "replace")
    if sky_mode != "keep":
        far = np.percentile(d, 1)
        cand = (d < far + bgcfg.get("sky_depth", 0.025)).astype(np.uint8)
        n, lbl, stats, _ = cv2.connectedComponentsWithStats(cand, connectivity=4)
        top = set(np.unique(lbl[:max(2, H // 40)])) - {0}
        sky_m = np.isin(lbl, list(top)).astype(np.float32)
        sky_m = cv2.ximgproc.guidedFilter(src, sky_m, 4, 1e-4).clip(0, 1)
        rows = np.flatnonzero(sky_m.mean(1) > 0.02)
        horizon = int(rows.max()) if len(rows) else int(H * 0.5)
        sky = paint_sky(H, W, horizon, look, rng, bgcfg.get("clouds", 0.5), bgcfg.get("sun"))
        f = f * (1 - sky_m[..., None]) + sky * sky_m[..., None]
    else:
        sky_m = np.zeros((H, W), np.float32)
    haze = smoothstep(0.55, 1.0, 1 - d) ** 1.5 * look["haze_k"] * (1 - sky_m)
    f = f + (hexc(look["haze"]) - f) * haze[..., None]
    return np.clip(f, 0, 1).astype(np.float32), d.astype(np.float32), sky_m, look


# ------------------------------------------------------------------ камера 2.5D

def camera_warp(img, depth, cam, parallax, extra=None):
    """Сдвиг/наезд камеры: ближнее (depth→1) смещается сильнее дальнего — объём из одного фото."""
    H, W = depth.shape
    cx, cy = W / 2, H / 2
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = depth
    for _ in range(2):  # уточняем глубину в точке-источнике
        k = 0.25 + d * parallax
        z = 1 + (cam["zoom"] - 1) * (0.35 + 0.65 * d * parallax)
        mx = cx + (xx - cx) / z - cam["x"] * k
        my = cy + (yy - cy) / z - cam["y"] * k
        d = cv2.remap(depth, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    out = cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    outs = [cv2.remap(e, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT) for e in (extra or [])]
    return out, d, outs


# ------------------------------------------------------------------ частицы

class Particles:
    KINDS = ("dust", "petals", "rain", "snow", "fireflies", "embers", "leaves")

    def __init__(self, cfg, size, dur, rng):
        self.kind = cfg.get("type", "dust")
        if self.kind not in self.KINDS:
            fail(f"частицы {self.kind!r}: есть {', '.join(self.KINDS)}")
        self.n = int(cfg.get("count", 40))
        self.W, self.H = size
        self.color = hexc(cfg["color"]) if "color" in cfg else None
        self.wind = cfg.get("wind", 0.3)
        r = rng
        self.p = dict(x=r.random(self.n), y=r.random(self.n), z=r.random(self.n) ** 1.5, ph=r.random(self.n) * 6.28,
                      rot=r.random(self.n) * 6.28, spin=(r.random(self.n) - 0.5) * 6)

    def draw(self, t, out, dof_near=True):
        W, H = self.W, self.H
        p = self.p
        layer = np.zeros((H, W, 3), np.float32)
        alpha = np.zeros((H, W), np.float32)
        kind = self.kind
        for i in range(self.n):
            z = p["z"][i]                      # 0 — далеко, 1 — у самой камеры
            sc = 0.3 + 1.7 * z
            if kind == "rain":
                vy, vx = 2.6 * sc, self.wind * 0.6 * sc
            elif kind == "snow":
                vy, vx = 0.12 * sc, self.wind * 0.1 * sc
            elif kind in ("petals", "leaves"):
                vy, vx = 0.16 * sc, self.wind * 0.2 * sc
            elif kind == "embers":
                vy, vx = -0.12 * sc, self.wind * 0.05
            else:
                vy, vx = 0.01, self.wind * 0.03
            x = (p["x"][i] + vx * t + 0.02 * math.sin(t * 1.3 + p["ph"][i]) * (kind != "rain")) % 1.1 - 0.05
            y = (p["y"][i] + vy * t + 0.015 * math.cos(t * 0.9 + p["ph"][i])) % 1.1 - 0.05
            X, Y = x * W, y * H
            s = sc * min(W, H)
            blur = max(0.0, (z - 0.75) * 14) if dof_near else 0.0   # ближние — не в фокусе
            if kind == "rain":
                col = self.color if self.color is not None else np.array([0.8, 0.85, 1.0], np.float32)
                L = 0.05 * s
                cv2.line(layer, (int(X), int(Y)), (int(X - vx / vy * L), int(Y - L)), col.tolist(), max(1, int(z * 2)),
                         cv2.LINE_AA)
                cv2.line(alpha, (int(X), int(Y)), (int(X - vx / vy * L), int(Y - L)), 0.35 + 0.3 * z, max(1, int(z * 2)),
                         cv2.LINE_AA)
                continue
            if kind in ("petals", "leaves"):
                col = self.color if self.color is not None else (np.array([1.0, 0.78, 0.86], np.float32) if kind == "petals"
                                                                  else np.array([0.85, 0.55, 0.2], np.float32))
                ang = math.degrees(p["rot"][i] + p["spin"][i] * t)
                ax = (max(1, int(0.012 * s)), max(1, int(0.006 * s * (0.4 + 0.6 * abs(math.sin(t * 2 + p["ph"][i]))))))
                cv2.ellipse(layer, (int(X), int(Y)), ax, ang, 0, 360, (col * (0.85 + 0.15 * math.sin(t * 3 + i))).tolist(), -1,
                            cv2.LINE_AA)
                cv2.ellipse(alpha, (int(X), int(Y)), ax, ang, 0, 360, 0.95, -1, cv2.LINE_AA)
            elif kind in ("dust", "fireflies", "embers", "snow"):
                col = self.color if self.color is not None else {
                    "dust": np.array([1.0, 0.97, 0.88]), "fireflies": np.array([0.85, 1.0, 0.5]),
                    "embers": np.array([1.0, 0.6, 0.25]), "snow": np.array([1, 1, 1])}[kind].astype(np.float32)
                flick = 0.5 + 0.5 * math.sin(t * (4 if kind == "fireflies" else 1.5) + p["ph"][i] * 3)
                rad = max(1, int({"fireflies": 0.005, "embers": 0.004, "snow": 0.004}.get(kind, 0.003) * s))
                a = (0.35 + 0.65 * flick) if kind != "snow" else 0.9
                if kind in ("fireflies", "embers", "dust"):  # мягкое свечение под ярким ядром
                    g = np.zeros((rad * 10 + 1, rad * 10 + 1), np.float32)
                    cv2.circle(g, (rad * 5, rad * 5), rad * 2, 1.0, -1, cv2.LINE_AA)
                    g = cv2.GaussianBlur(g, (0, 0), rad * 1.2) * (0.6 if kind == "fireflies" else 0.3) * a
                    gx0, gy0 = int(X) - rad * 5, int(Y) - rad * 5
                    X0, Y0 = max(0, gx0), max(0, gy0)
                    X1, Y1 = min(W, gx0 + g.shape[1]), min(H, gy0 + g.shape[0])
                    if X1 > X0 and Y1 > Y0:
                        gg = g[Y0 - gy0:Y1 - gy0, X0 - gx0:X1 - gx0]
                        sub = layer[Y0:Y1, X0:X1]
                        sub[gg > 0.01] = col
                        alpha[Y0:Y1, X0:X1] = np.maximum(alpha[Y0:Y1, X0:X1], gg)
                core = col if kind == "snow" else np.minimum(col * 0.4 + 0.75, 1.0)
                cv2.circle(layer, (int(X), int(Y)), rad, core.tolist(), -1, cv2.LINE_AA)
                cv2.circle(alpha, (int(X), int(Y)), rad, a, -1, cv2.LINE_AA)
        if self.kind in ("petals", "leaves", "snow", "dust", "fireflies", "embers"):
            soft = cv2.GaussianBlur(alpha, (0, 0), 0.8)
            alpha = np.maximum(alpha * 0.6, soft)
        out[:] = out * (1 - alpha[..., None]) + layer * alpha[..., None] if kind not in ("fireflies", "embers", "dust") \
            else np.clip(out + layer * alpha[..., None], 0, 1)


# ------------------------------------------------------------------ свет и плёнка

def bloom(img, amount, thr=0.72):
    if amount <= 0:
        return img
    lum = img @ np.array([0.299, 0.587, 0.114], np.float32)
    bright = img * smoothstep(thr, 1.0, lum)[..., None]
    h, w = lum.shape
    acc = np.zeros_like(img)
    for s in (0.004, 0.012, 0.035):
        acc += cv2.GaussianBlur(bright, (0, 0), max(1, s * max(h, w)))
    return 1 - (1 - img) * (1 - np.clip(acc * amount * 0.6, 0, 1))


def god_rays(img, center, amount, sky_mask=None):
    """Лучи света от солнца: радиальное размытие ярких мест."""
    if amount <= 0 or center is None:
        return img
    h, w = img.shape[:2]
    small = cv2.resize(img, (w // 3, h // 3), interpolation=cv2.INTER_AREA)
    lum = small @ np.array([0.299, 0.587, 0.114], np.float32)
    src = small * smoothstep(0.65, 0.95, lum)[..., None]
    if sky_mask is not None:
        src *= cv2.resize(sky_mask, (w // 3, h // 3))[..., None] * 0.7 + 0.3
    cx, cy = center[0] * w / 3, center[1] * h / 3
    acc = np.zeros_like(src)
    N = 28
    for k in range(N):
        s = 1 - 0.35 * k / N
        M = np.float32([[s, 0, cx * (1 - s)], [0, s, cy * (1 - s)]])
        acc += cv2.warpAffine(src, M, (w // 3, h // 3), borderMode=cv2.BORDER_CONSTANT) * (1 - k / N)
    acc = cv2.resize(acc / N * 2.2, (w, h), interpolation=cv2.INTER_LINEAR)
    return 1 - (1 - img) * (1 - np.clip(acc * amount, 0, 1))


def lens_flare(img, center, amount, color):
    if amount <= 0 or center is None:
        return img
    h, w = img.shape[:2]
    layer = np.zeros_like(img)
    sx, sy = center[0] * w, center[1] * h
    cx, cy = w / 2, h / 2
    for k, (t, r, c) in enumerate(((0.35, 0.03, (1.0, 0.7, 0.5)), (0.6, 0.06, (0.5, 0.8, 1.0)), (1.25, 0.09, (0.7, 1.0, 0.7)),
                                   (1.6, 0.04, (1.0, 0.5, 0.8)), (1.9, 0.13, (0.6, 0.6, 1.0)))):
        x, y = sx + (cx - sx) * t, sy + (cy - sy) * t
        cv2.circle(layer, (int(x), int(y)), int(r * h), c, -1, cv2.LINE_AA)
    layer = cv2.GaussianBlur(layer, (0, 0), h * 0.01) * 0.12
    streak = np.zeros_like(img)   # горизонтальная полоса — «анаморфный» блик
    cv2.ellipse(streak, (int(sx), int(sy)), (int(w * 0.45), max(2, int(h * 0.004))), 0, 0, 360, tuple(color.tolist()), -1, cv2.LINE_AA)
    streak = cv2.GaussianBlur(streak, (0, 0), h * 0.006) * 0.8
    return 1 - (1 - img) * (1 - np.clip((layer + streak) * amount, 0, 1))


def dof(img, depth, focus, amount):
    if amount <= 0:
        return img
    coc = np.clip(np.abs(depth - focus) * 2.2, 0, 1)
    out = img.copy()
    for lvl in (0.33, 0.66, 1.0):
        b = cv2.GaussianBlur(img, (0, 0), max(0.5, amount * lvl))
        m = smoothstep(lvl - 0.33, lvl, coc)[..., None]
        out = out * (1 - m) + b * m
    return out


def film(img, rng, grain, vignette, aberration):
    h, w = img.shape[:2]
    if aberration:
        s = max(1, int(aberration * w / 900))
        img = img.copy()
        img[..., 0] = np.roll(img[..., 0], s, 1)
        img[..., 2] = np.roll(img[..., 2], -s, 1)
    if vignette:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        r = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2
        img = img * (1 - vignette * np.clip(r - 0.3, 0, 1.5) / 1.5)[..., None]
    if grain:
        g = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 0.7) * grain * 1.8
        img = img + g[..., None] * (0.4 + 0.6 * (1 - np.abs(img.mean(2, keepdims=True) - 0.5) * 2))
    return np.clip(img, 0, 1)


# ------------------------------------------------------------------ персонажи

class Character:
    """Слой персонажа: RGBA-кадры (roto.py --alpha) или одна картинка с прозрачностью."""

    def __init__(self, cfg, size, base_dir):
        self.cfg = cfg
        p = Path(cfg["frames"])
        if not p.is_absolute():
            p = base_dir / p
        files = sorted(p.glob("*.png")) if p.is_dir() else [p]
        if not files:
            fail(f"персонаж: нет кадров в {p}")
        self.files = files
        self.cache = {}
        self.W, self.H = size

    def get(self, i):
        f = self.files[i % len(self.files)] if self.cfg.get("loop", True) else self.files[min(i, len(self.files) - 1)]
        if f not in self.cache:
            im = cv2.imread(str(f), cv2.IMREAD_UNCHANGED)
            if im is None or im.shape[2] != 4:
                fail(f"персонажу нужен PNG с прозрачностью: {f}")
            self.cache = {f: im}
        return self.cache[f]

    def composite(self, frame, t, depth_layer, look):
        c = self.cfg
        i = int(t * c.get("fps", 12))
        im = self.get(i)
        rgb = cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2RGB).astype(np.float32) / 255
        a = im[..., 3].astype(np.float32) / 255
        ys, xs = np.nonzero(a > 0.1)
        if len(ys) == 0:
            return
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        rgb, a = rgb[y0:y1, x0:x1], a[y0:y1, x0:x1]
        H, W = self.H, self.W
        s = c.get("height", 0.7) * H / max(rgb.shape[0], 1)
        nh, nw = max(2, int(rgb.shape[0] * s)), max(2, int(rgb.shape[1] * s))
        rgb = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_AREA)
        a = cv2.resize(a, (nw, nh), interpolation=cv2.INTER_AREA)
        ax, ay = c.get("at", [0.5, 0.95])
        X0, Y0 = int(ax * W - nw / 2), int(ay * H - nh)
        # свет сцены на персонаже: лёгкий тон сцены и подсветка краёв фоном (light wrap)
        bx0, by0, bx1, by1 = max(0, X0), max(0, Y0), min(W, X0 + nw), min(H, Y0 + nh)
        if bx1 <= bx0 or by1 <= by0:
            return
        sub_rgb = rgb[by0 - Y0:by1 - Y0, bx0 - X0:bx1 - X0]
        sub_a = a[by0 - Y0:by1 - Y0, bx0 - X0:bx1 - X0]
        bg = frame[by0:by1, bx0:bx1]
        tone = cv2.GaussianBlur(frame, (0, 0), 25)[by0:by1, bx0:bx1]
        sub_rgb = sub_rgb * (1 - 0.18) + sub_rgb * tone * 0.18 * 2
        edge = np.clip(sub_a - cv2.GaussianBlur(sub_a, (0, 0), max(2, nh * 0.01)), 0, 1) * c.get("wrap", 0.8)
        sub_rgb = 1 - (1 - sub_rgb) * (1 - cv2.GaussianBlur(bg, (0, 0), 6) * edge[..., None])
        if c.get("rim"):
            rc = hexc(c["rim"])
            sh = np.roll(sub_a, int(max(2, nw * 0.02)) * (1 if c.get("rim_dir", "left") == "left" else -1), 1)
            band = cv2.GaussianBlur(np.clip(sub_a - sh, 0, 1), (0, 0), 1.2)
            sub_rgb = sub_rgb * (1 - band[..., None] * 0.85) + rc * band[..., None] * 0.85
        # тень под ногами
        if c.get("shadow", 0.5):
            sh_layer = np.zeros(frame.shape[:2], np.float32)
            cv2.ellipse(sh_layer, (int(ax * W), int(ay * H)), (int(nw * 0.45), max(3, int(nh * 0.025))), 0, 0, 360, 1, -1)
            sh_layer = cv2.GaussianBlur(sh_layer, (0, 0), max(2, nh * 0.02)) * c.get("shadow", 0.5)
            frame[:] = frame * (1 - sh_layer[..., None] * 0.7)
        frame[by0:by1, bx0:bx1] = bg * (1 - sub_a[..., None]) + sub_rgb * sub_a[..., None]
        depth_layer[by0:by1, bx0:bx1] = np.maximum(depth_layer[by0:by1, bx0:bx1], sub_a * c.get("depth", 0.8))


# ------------------------------------------------------------------ сцена

class Scene:
    def __init__(self, cfg, base_dir):
        self.cfg = cfg
        self.base = base_dir
        self.W, self.H = cfg.get("size", [1280, 720])
        self.fps = cfg.get("fps", 24)
        self.dur = cfg.get("dur", 5)
        bg = dict(cfg["background"])
        p = Path(bg["image"])
        bg["image"] = str(p if p.is_absolute() else base_dir / p)
        margin = 1.12  # запас под движение камеры
        self.BW, self.BH = int(self.W * margin) // 2 * 2, int(self.H * margin) // 2 * 2
        self.bg, self.depth, self.sky, self.look = build_background(bg, (self.BW, self.BH), cfg.get("seed", 3))
        self.sun = bg.get("sun")
        self.chars = [Character(c, (self.W, self.H), base_dir) for c in cfg.get("characters", [])]
        rng = np.random.default_rng(cfg.get("seed", 3) + 1)
        fx = cfg.get("fx", {})
        self.fx = fx
        self.parts = [Particles(pc, (self.W, self.H), self.dur, rng) for pc in fx.get("particles", [])]
        self.rng = np.random.default_rng(11)

    def cam(self, t):
        c = self.cfg.get("camera", {})
        a, b = c.get("from", {}), c.get("to", c.get("from", {}))
        e = ease(t / max(self.dur, 1e-6), c.get("ease", "inout"))
        cam = {k: a.get(k, d) + (b.get(k, d) - a.get(k, d)) * e for k, d in (("x", 0), ("y", 0), ("zoom", 1.0))}
        sh = c.get("shake", 0)
        if sh:
            cam["x"] += sh * (math.sin(t * 13.1) + 0.5 * math.sin(t * 27.3))
            cam["y"] += sh * (math.cos(t * 11.7) + 0.5 * math.sin(t * 23.9))
        return cam

    def frame(self, t):
        fx, look = self.fx, self.look
        cam = self.cam(t)
        img, d, (sky,) = camera_warp(self.bg, self.depth, cam, self.cfg.get("camera", {}).get("parallax", 1.0), [self.sky])
        y0, x0 = (self.BH - self.H) // 2, (self.BW - self.W) // 2
        img, d, sky = img[y0:y0 + self.H, x0:x0 + self.W].copy(), d[y0:y0 + self.H, x0:x0 + self.W].copy(), \
            sky[y0:y0 + self.H, x0:x0 + self.W]
        sun = None
        if self.sun is not None:  # солнце — в дальнем плане, двигается слабо
            sun = ((self.sun[0] * self.BW - x0 - cam["x"] * 0.25) / self.W, (self.sun[1] * self.BH - y0 - cam["y"] * 0.25) / self.H)
        far_parts = [p for p in self.parts if p.kind in ("rain", "snow")]
        for p in far_parts:
            p.draw(t, img, dof_near=False)
        for ch in self.chars:
            ch.composite(img, t, d, look)
        if "dof" in fx:
            img = dof(img, d, fx["dof"].get("focus", 0.8), fx["dof"].get("amount", 5))
        img = god_rays(img, sun, fx.get("rays", look.get("rays", 0)), sky)
        for p in self.parts:
            if p not in far_parts:
                p.draw(t, img)
        img = bloom(img, fx.get("bloom", look.get("bloom", 0.5)))
        img = lens_flare(img, sun, fx.get("flare", 0), hexc(look["sun"]))
        img = film(img, self.rng, fx.get("grain", 0.015), fx.get("vignette", 0.3), fx.get("aberration", 0.8))
        return (img * 255 + 0.5).astype(np.uint8)


def contact(paths, out, cols=4, width=1600):
    from PIL import Image
    ims = [Image.open(p) for p in paths]
    tw = width // cols
    th = int(tw * ims[0].height / ims[0].width)
    s = Image.new("RGB", (cols * tw, math.ceil(len(ims) / cols) * th))
    for k, im in enumerate(ims):
        s.paste(im.resize((tw, th)), ((k % cols) * tw, (k // cols) * th))
    s.save(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("bg", help="живописный фон из фото")
    b.add_argument("image")
    b.add_argument("-o", "--out", default="bg.png")
    b.add_argument("--look", default="shinkai", choices=list(LOOKS))
    b.add_argument("--width", type=int, default=1280)
    b.add_argument("--clouds", type=float, default=0.5)
    b.add_argument("--sky", default="replace", choices=["replace", "keep"])
    b.add_argument("--sun", help="x,y в долях кадра, например 0.8,0.2")
    r = sp.add_parser("render", help="сцена → mp4")
    r.add_argument("scene")
    r.add_argument("-o", "--out", default="scene_out")
    r.add_argument("--scale", type=float, default=1.0, help="0.5 — быстрый черновик")
    f = sp.add_parser("frame", help="один кадр")
    f.add_argument("scene")
    f.add_argument("t", type=float)
    f.add_argument("-o", "--out", default="frame.png")
    sp.add_parser("looks")
    a = ap.parse_args()

    if a.cmd == "looks":
        for k, v in LOOKS.items():
            print(f"{k}: небо {' → '.join(v['sky'])}")
        return
    if a.cmd == "bg":
        src = cv2.imread(a.image)
        if src is None:
            fail(f"не открывается {a.image}")
        h, w = src.shape[:2]
        size = (a.width, int(a.width * h / w) // 2 * 2)
        sun = [float(x) for x in a.sun.split(",")] if a.sun else None
        img, d, _, _ = build_background({"image": a.image, "look": a.look, "clouds": a.clouds, "sky": a.sky, "sun": sun}, size)
        if sun:
            img = god_rays(img, sun, LOOKS[a.look]["rays"])
        img = bloom(img, LOOKS[a.look]["bloom"] * 0.6)
        cv2.imwrite(a.out, cv2.cvtColor((img * 255).astype(np.uint8), cv2.COLOR_RGB2BGR))
        dp = Path(a.out).with_name(Path(a.out).stem + "_depth.png")
        cv2.imwrite(str(dp), (d * 255).astype(np.uint8))
        print(f"{a.out}\nглубина: {dp}")
        return
    cfg = json.loads(Path(a.scene).read_text(encoding="utf-8"))
    base = Path(a.scene).resolve().parent
    if a.cmd == "render" and a.scale != 1.0:
        cfg["size"] = [int(cfg.get("size", [1280, 720])[0] * a.scale) // 2 * 2, int(cfg.get("size", [1280, 720])[1] * a.scale) // 2 * 2]
    sc = Scene(cfg, base)
    if a.cmd == "frame":
        cv2.imwrite(a.out, cv2.cvtColor(sc.frame(a.t), cv2.COLOR_RGB2BGR))
        print(a.out)
        return
    out = Path(a.out)
    fd = out / "frames"
    if fd.exists():
        shutil.rmtree(fd)
    fd.mkdir(parents=True)
    n = int(round(sc.dur * sc.fps))
    paths = []
    for k in range(n):
        p = fd / f"{k + 1:04d}.png"
        cv2.imwrite(str(p), cv2.cvtColor(sc.frame(k / sc.fps), cv2.COLOR_RGB2BGR))
        paths.append(p)
        print(f"\rкадр {k + 1}/{n}", end="", file=sys.stderr)
    print(file=sys.stderr)
    contact([paths[i] for i in np.linspace(0, n - 1, min(8, n)).astype(int)], out / "sheet.png")
    mp4 = out / "scene.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(sc.fps), "-i", str(fd / "%04d.png")]
    if cfg.get("audio"):
        ap_ = Path(cfg["audio"])
        cmd += ["-i", str(ap_ if ap_.is_absolute() else base / ap_), "-map", "0:v", "-map", "1:a", "-shortest", "-c:a", "aac"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "slow", str(mp4)]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
    print(f"{n} кадров → {mp4}\nлист: {out / 'sheet.png'}")


if __name__ == "__main__":
    main()
