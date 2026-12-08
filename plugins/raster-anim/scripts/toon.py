#!/usr/bin/env python3
"""toon — живой актёр → аниме-персонаж, который говорит и двигается.

Движение тела, повороты головы, мимика и речь берутся из видео (как ротоскоп), а лицо рисуется
заново по канону аниме: большие глаза с бликами, моргание, брови, маленький нос, рот,
который открывается вместе с ртом актёра (или по звуку --voice). Тело и одежда — cel-заливка
в 2–3 тона с контуром, волосы — с бликом, фон — живописный или своя картинка.

  toon.py video.mp4 -o out --start 3:33 --dur 6 --audio            чистовик со звуком
  toon.py video.mp4 -o out --start 3:33 --dur 6 --preview          4 кадра: было → стало
  toon.py video.mp4 -o out --voice line.wav                        рот — по этой озвучке
  toon.py video.mp4 -o out --alpha                                 + out/alpha/*.png для scene.py
  toon.py looks                                                    наборы цветов

Нужны: opencv-contrib-python-headless, rembg[cpu], mediapipe (модели скачаются сами).
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import numpy as np

try:
    import cv2
except ImportError:
    sys.exit("toon: нужен OpenCV — pip install opencv-contrib-python-headless")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from roto import read_frames, parse_time, sheet  # noqa: E402

CACHE = Path.home() / ".cache" / "roto"
FACE_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
POSE_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task"

# ------------------------------------------------------------------ наборы цветов

LOOKS = {
    "anime":  dict(skin="#f7d9c4", skin_sh="#e0a99a", blush="#f08a8a", hair="#3b2c3e", hair_hi="#6e5a80",
                   iris="#3d6fc2", iris_dk="#1b2f66", line="#2b1b24", mouth="#7a2632", tongue="#d9707a",
                   cloth=["#2e3350", "#56658f", "#9fb0d6", "#eef0f7"], bg_look="ghibli",
                   bg_ramp=["#4a3a3a", "#8a6f62", "#cfb59a", "#f3e6d2"]),
    "warm":   dict(skin="#ffdcc2", skin_sh="#e9a585", blush="#ff8a7a", hair="#5a2e1c", hair_hi="#a35b33",
                   iris="#8a4a1e", iris_dk="#3d1c0a", line="#3a1e14", mouth="#7d2a2a", tongue="#e07a6e",
                   cloth=["#5a2430", "#a2434a", "#e8a06a", "#fff1dc"], bg_look="dusk",
                   bg_ramp=["#1f3a44", "#3f6f78", "#8fb8b0", "#e6efe0"]),
    "cool":   dict(skin="#f3dccf", skin_sh="#c9a3a8", blush="#e9899c", hair="#1f2a44", hair_hi="#4b6a9a",
                   iris="#2fa5a0", iris_dk="#11444a", line="#1a1f2e", mouth="#6a2438", tongue="#cf6f86",
                   cloth=["#1b2238", "#344a72", "#7f9cc6", "#e6eef8"], bg_look="night",
                   bg_ramp=["#24183a", "#4d3570", "#9a7fbf", "#e2d6f0"]),
    "pop":    dict(skin="#ffe0cc", skin_sh="#f2a28f", blush="#ff6f8f", hair="#e04a6a", hair_hi="#ff9fb5",
                   iris="#7d3cd6", iris_dk="#2c0f5a", line="#2a1030", mouth="#8a1f3a", tongue="#ff7f9a",
                   cloth=["#2a1440", "#5f2f99", "#ffb14a", "#fff4e0"], bg_look="neon",
                   bg_ramp=["#0e1a3a", "#1f4a8a", "#3fa0d0", "#c8f0ff"]),
}

# индексы точек лица (MediaPipe Face Mesh)
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149,
        150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
JAW = [234, 93, 132, 58, 172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397, 288, 361, 323, 454]
EYES = {  # внешний угол, внутренний угол, верхнее веко, нижнее веко, центр радужки
    "r": dict(outer=33, inner=133, up=[246, 161, 160, 159, 158, 157, 173], lo=[7, 163, 144, 145, 153, 154, 155], iris=468),
    "l": dict(outer=263, inner=362, up=[466, 388, 387, 386, 385, 384, 398], lo=[249, 390, 373, 374, 380, 381, 382], iris=473),
}
BROWS = {"r": [46, 53, 52, 65, 55], "l": [276, 283, 282, 295, 285]}
BROWS_TOP = {"r": [70, 63, 105, 66, 107], "l": [300, 293, 334, 296, 336]}
LIPS_IN = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95]


def fail(msg):
    sys.exit(f"toon: {msg}")


def hexc(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


# ------------------------------------------------------------------ распознавание

class FaceTracker:
    """Точки лица и мимика (моргание, рот) по кадрам, со сглаживанием дрожи."""

    def __init__(self, fps):
        model = CACHE / "face_landmarker.task"
        if not model.exists():
            CACHE.mkdir(parents=True, exist_ok=True)
            print("toon: скачиваю модель лица (~4 МБ)…", file=sys.stderr)
            urllib.request.urlretrieve(FACE_URL, model)
        try:
            import mediapipe as mp
            from mediapipe.tasks.python.core import base_options as bo
            from mediapipe.tasks.python.vision import face_landmarker as fl
            from mediapipe.tasks.python.vision.core import vision_task_running_mode as rm
        except Exception as e:
            fail(f"нужен mediapipe ({e.__class__.__name__}: {e}) — pip install mediapipe; "
                 "в Linux ещё apt-get install libegl1 libgles2")
        self.mp = mp
        opt = fl.FaceLandmarkerOptions(base_options=bo.BaseOptions(model_asset_path=str(model)),
                                       running_mode=rm.VisionTaskRunningMode.VIDEO,
                                       output_face_blendshapes=True, num_faces=4,
                                       min_face_detection_confidence=0.4, min_tracking_confidence=0.4)
        self.det = fl.FaceLandmarker.create_from_options(opt)
        self.dt = 1000.0 / fps
        self.t = 0.0
        self.prev = []

    def __call__(self, rgb):
        h, w = rgb.shape[:2]
        up = 2 if max(h, w) < 1100 else 1      # мелкие лица на общих планах ищем на увеличенном кадре
        big = cv2.resize(rgb, (w * up, h * up), interpolation=cv2.INTER_CUBIC) if up > 1 else rgb
        r = self.det.detect_for_video(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(big)),
                                      int(self.t))
        self.t += self.dt
        faces = []
        for k, lm in enumerate(r.face_landmarks):
            p = np.array([[q.x * w, q.y * h] for q in lm], np.float32)  # доли кадра → пиксели исходника
            bs = {b.category_name: b.score for b in r.face_blendshapes[k]} if r.face_blendshapes else {}
            faces.append(dict(p=p, bs=bs))
        out = []
        for f in faces:  # сгладить с ближайшим лицом прошлого кадра (меньше дрожи)
            c = f["p"][1]
            best = min(self.prev, key=lambda g: np.linalg.norm(g["p"][1] - c), default=None)
            if best is not None:
                size = np.linalg.norm(f["p"][234] - f["p"][454])
                d = np.linalg.norm(best["p"][1] - c)
                if d < size * 0.5:
                    k = 0.45 if d < size * 0.05 else 0.15
                    f["p"] = f["p"] * (1 - k) + best["p"] * k
            out.append(f)
        self.prev = out
        return out


def _model(name, url):
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        print(f"toon: скачиваю {name}…", file=sys.stderr)
        urllib.request.urlretrieve(url, path)
    return path


class PoseTracker:
    """Позы людей (33 точки) и их маски: отделяют людей от мебели, дают головы на общих планах."""

    def __init__(self, fps):
        import mediapipe as mp
        from mediapipe.tasks.python.core import base_options as bo
        from mediapipe.tasks.python.vision import pose_landmarker as pl
        from mediapipe.tasks.python.vision.core import vision_task_running_mode as rm
        opt = pl.PoseLandmarkerOptions(base_options=bo.BaseOptions(model_asset_path=str(_model("pose_landmarker_full.task", POSE_URL))),
                                       running_mode=rm.VisionTaskRunningMode.VIDEO, num_poses=4,
                                       output_segmentation_masks=True, min_pose_detection_confidence=0.35,
                                       min_tracking_confidence=0.35)
        self.mp, self.det, self.dt, self.t = mp, pl.PoseLandmarker.create_from_options(opt), 1000.0 / fps, 0.0

    def __call__(self, rgb):
        h, w = rgb.shape[:2]
        r = self.det.detect_for_video(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)),
                                      int(self.t))
        self.t += self.dt
        out = []
        for k, lm in enumerate(r.pose_landmarks):
            pts = np.array([[q.x * w, q.y * h] for q in lm], np.float32)
            vis = np.array([q.visibility for q in lm], np.float32)
            seg = None
            if r.segmentation_masks and k < len(r.segmentation_masks):
                seg = cv2.resize(np.asarray(r.segmentation_masks[k].numpy_view(), np.float32).squeeze(), (w, h))
            out.append(dict(p=pts, vis=vis, seg=seg))
        return out


def draw_small_face(ink, k, vis, look, hs):
    """Голова на общем плане: аниме-глаза (тёмные, высокие, с бликом) и рот, по точкам позы."""
    lc = hexc(look["line"])
    for i in (2, 5):
        if vis[i] < 0.5:
            continue
        e = k[i] + np.array([0, hs * 0.03])
        ink.ellipse(e, (hs * 0.075, hs * 0.115), 0, hexc(look["iris_dk"]) * 0.8)
        ink.ellipse(e + np.array([0, hs * 0.03]), (hs * 0.05, hs * 0.06), 0, hexc(look["iris"]))
        ink.ellipse(e - np.array([hs * 0.025, hs * 0.045]), (hs * 0.03, hs * 0.03), 0, (1, 1, 1))
        ink.stroke([e + np.array([-hs * 0.1, -hs * 0.1]), e + np.array([hs * 0.1, -hs * 0.12])], lc, hs * 0.04, hs * 0.05)
    if vis[9] > 0.5 and vis[10] > 0.5:
        a, b = k[9], k[10]
        c = (a + b) / 2
        ink.stroke([c + (a - c) * 0.6, c + (b - c) * 0.6], lc, max(1, hs * 0.03), max(1, hs * 0.03))


class Segmenter:
    def __init__(self, seg):
        try:
            from rembg import new_session, remove
        except Exception:
            fail("нужен rembg — pip install 'rembg[cpu]'")
        model = {"best": "birefnet-general-lite", "fast": "u2net", "human": "u2net_human_seg"}[seg]
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.enable_cpu_mem_arena = False        # иначе пул памяти onnxruntime дорастает до 10+ ГБ
        so.enable_mem_pattern = False
        self.s, self.rm = new_session(model, sess_opts=so), remove

    def __call__(self, rgb):
        from PIL import Image
        m = np.asarray(self.rm(Image.fromarray(rgb), session=self.s, only_mask=True), np.float32) / 255
        return np.clip((cv2.GaussianBlur(m, (0, 0), 0.8) - 0.5) * 5 + 0.5, 0, 1)


def voice_envelope(path, fps, n):
    """Громкость озвучки по кадрам 0..1 (для --voice)."""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, stdin=subprocess.DEVNULL)
    if raw.returncode:
        fail(f"не читается звук {path}")
    a = np.frombuffer(raw.stdout, np.int16).astype(np.float32) / 32768
    hop = int(16000 / fps)
    env = np.array([np.sqrt(np.mean(a[i * hop:(i + 1) * hop] ** 2) + 1e-9) for i in range(n)])
    env = env / max(np.percentile(env, 95), 1e-4)
    return np.clip((env - 0.12) / 0.8, 0, 1)


# ------------------------------------------------------------------ рисование черт лица (на холсте ×2)

class Ink:
    """Холст черт лица с удвоенным разрешением: гладкие линии после уменьшения."""
    S = 2

    def __init__(self, h, w):
        self.c = np.zeros((h * self.S, w * self.S, 3), np.float32)
        self.a = np.zeros((h * self.S, w * self.S), np.float32)

    def P(self, pts):
        return (np.asarray(pts, np.float32) * self.S * 16).round().astype(np.int32).reshape(-1, 1, 2)

    def poly(self, pts, col, alpha=1.0):
        m = np.zeros_like(self.a)
        cv2.fillPoly(m, [self.P(pts)], 1.0, cv2.LINE_AA, shift=4)
        self.put(m * alpha, col)
        return m

    def line(self, pts, col, width, closed=False, alpha=1.0):
        m = np.zeros_like(self.a)
        cv2.polylines(m, [self.P(pts)], closed, 1.0, max(1, int(round(width * self.S))), cv2.LINE_AA, shift=4)
        self.put(m * alpha, col)

    def stroke(self, pts, col, w0, w1, alpha=1.0):
        """Штрих с переменной толщиной (как кисть: от w0 к w1)."""
        pts = np.asarray(pts, np.float32)
        m = np.zeros_like(self.a)
        n = len(pts)
        for i in range(n - 1):
            t = i / max(n - 2, 1)
            wd = w0 + (w1 - w0) * t
            cv2.line(m, tuple(self.P(pts[i:i + 1])[0, 0]), tuple(self.P(pts[i + 1:i + 2])[0, 0]), 1.0,
                     max(1, int(round(wd * self.S))), cv2.LINE_AA, shift=4)
        self.put(m * alpha, col)

    def ellipse(self, c, ax, ang, col, clip=None, alpha=1.0):
        m = np.zeros_like(self.a)
        cv2.ellipse(m, tuple(self.P([c])[0, 0]), (max(1, int(ax[0] * self.S * 16)), max(1, int(ax[1] * self.S * 16))),
                    ang, 0, 360, 1.0, -1, cv2.LINE_AA, shift=4)
        if clip is not None:
            m *= clip
        self.put(m * alpha, col)
        return m

    def put(self, m, col):
        self.c = self.c * (1 - m[..., None]) + np.asarray(col, np.float32) * m[..., None]
        self.a = np.maximum(self.a, m) if m.max() > 0 else self.a

    def down(self):
        h, w = self.a.shape
        c = cv2.resize(self.c * self.a[..., None], (w // self.S, h // self.S), interpolation=cv2.INTER_AREA)
        a = cv2.resize(self.a, (w // self.S, h // self.S), interpolation=cv2.INTER_AREA)
        return c / np.maximum(a, 1e-4)[..., None], a


def eye_shape(c, u, n, W, H, up_k=0.62, lo_k=0.38, steps=24):
    """Аниме-глаз: высокое верхнее веко, плоское нижнее. u — ось глаза (наружу), n — вверх."""
    xs = np.linspace(-1, 1, steps)
    up = [c + u * x * W / 2 + n * H * up_k * (1 - x * x) ** 0.55 * (1 + 0.18 * x) for x in xs]
    lo = [c + u * x * W / 2 - n * H * lo_k * (1 - x * x) ** 1.3 for x in xs[::-1]]
    return np.array(up), np.array(lo)


FOREHEAD = [54, 103, 67, 109, 10, 338, 297, 332, 284]


def draw_hair(ink, p, look, hair_mask, seed=0):
    """Аниме-причёска поверх силуэта волос: чёлка прядями и острые пряди по контуру.
    Положения заданы в координатах головы — пряди не «прыгают» от кадра к кадру."""
    rng = np.random.default_rng(seed)
    oval = p[OVAL]
    hc = oval.mean(0)
    fh = np.ptp(oval[:, 1])
    if fh < 20:
        return
    eyes_axis = p[263] - p[33]
    ang0 = math.atan2(eyes_axis[1], eyes_axis[0])
    ca, sa = math.cos(ang0), math.sin(ang0)
    rot = lambda v: np.array([v[0] * ca - v[1] * sa, v[0] * sa + v[1] * ca])
    hcol, hhi, lc = hexc(look["hair"]), hexc(look["hair_hi"]), hexc(look["line"])
    lw = max(1.0, fh * 0.012)
    h, w = hair_mask.shape
    # пряди по контуру: луч из центра головы до края волос → острый клин наружу
    for k in range(9):
        t = -math.pi * (0.1 + 0.8 * k / 8) + rng.normal(0, 0.05)
        d = rot(np.array([math.cos(t), math.sin(t)]))
        edge = None
        for r in np.linspace(fh * 0.4, fh * 1.25, 40):
            q = hc + d * r
            x, y = int(q[0]), int(q[1])
            if 0 <= x < w and 0 <= y < h and hair_mask[y, x] > 0.5:
                edge = q
        if edge is None:
            continue
        L = fh * (0.05 + 0.13 * rng.random() ** 1.5)           # разная длина — не «корона»
        side = np.array([-d[1], d[0]])
        tip = edge + d * L * 0.8 + side * L * 0.9               # все пряди зачёсаны в одну сторону
        base_w = fh * 0.09
        tri = [edge - d * fh * 0.06 - side * base_w, tip, edge - d * fh * 0.06 + side * base_w]
        ink.poly(tri, hcol)
        ink.line([tri[0], tri[1], tri[2]], lc, lw)
    # чёлка: пряди от линии лба вниз, кончики — к середине лица, не ниже бровей
    fore = p[FOREHEAD]
    brow_y = np.mean(p[[105, 334]], 0)
    n_str = 6
    for k in range(n_str):
        t = (k + 0.5) / n_str
        i = t * (len(fore) - 1)
        a = fore[int(i)] * (1 - (i % 1)) + fore[min(int(i) + 1, len(fore) - 1)] * (i % 1)
        down = rot(np.array([0.0, 1.0]))
        base = a - down * fh * 0.1
        toward = (hc[0] - a[0]) * 0.25
        depth = fh * (0.16 + 0.1 * math.sin(math.pi * t) + 0.04 * rng.random())
        tip = a + down * depth + rot(np.array([toward * 0.6, 0]))
        tip[1] = min(tip[1], brow_y[1] - fh * 0.03)
        half = fh * (0.07 + 0.02 * rng.random())
        side = rot(np.array([1.0, 0]))
        strand = [base - side * half, base + side * half, a + side * half * 0.6 + down * depth * 0.3, tip, a - side * half * 0.4 + down * depth * 0.4]
        ink.poly(strand, hcol)
        ink.line([strand[1], strand[2], strand[3], strand[4], strand[0]], lc, lw)
        ink.stroke([a + down * fh * 0.0 + side * half * 0.1, (a + tip) / 2 + side * half * 0.05], hhi, lw * 1.4, lw * 0.4, alpha=0.8)
    # блик на волосах — дуга-«ангельское кольцо»
    top = p[10] - rot(np.array([0, 1.0])) * fh * 0.22
    xs = np.linspace(-1, 1, 12)
    arc = [top + rot(np.array([x * fh * 0.3, abs(x) ** 1.5 * fh * 0.05])) for x in xs]
    ink.stroke(arc, hhi, lw * 2.2, lw * 0.8, alpha=0.85)


def draw_eye(ink, p, e, look, blink, scale, light):
    outer, inner = p[e["outer"]], p[e["inner"]]
    w = np.linalg.norm(outer - inner)
    if w < 2:
        return
    u = (outer - inner) / w
    n = np.array([u[1], -u[0]]) if u[0] >= 0 else np.array([-u[1], u[0]])
    if n[1] > 0:
        n = -n
    c = (outer + inner) / 2 + n * w * 0.05
    real_open = np.linalg.norm(np.mean(p[e["up"][2:5]], 0) - np.mean(p[e["lo"][2:5]], 0)) / w
    o = np.clip(1 - blink * 1.15, 0, 1) * np.clip((real_open - 0.04) / 0.18, 0.5, 1.1)
    W, H = w * 1.6 * scale, w * 1.5 * scale
    lc, lw = hexc(look["line"]), max(1.2, w * 0.11)
    if o < 0.22:  # закрытый глаз — дуга вниз (улыбчивая) с ресницей
        xs = np.linspace(-1, 1, 16)
        arc = [c + u * x * W / 2 - n * H * 0.12 * (1 - x * x) for x in xs]
        ink.stroke(arc[::-1], lc, lw * 0.6, lw * 1.3)
        return
    up, lo = eye_shape(c, u, n, W, H * o)
    sclera = np.vstack([up, lo])
    m = ink.poly(sclera, (1, 1, 1))
    # радужка: положение — по взгляду актёра
    ir = p[e["iris"]]
    rel = np.clip(np.dot(ir - (outer + inner) / 2, u) / (w / 2), -0.7, 0.7)
    relv = np.clip(np.dot(ir - (outer + inner) / 2, n) / (w / 3), -0.5, 0.5)
    ic = c + u * rel * W * 0.32 + n * (relv * H * 0.12 - H * 0.04)
    ax = (W * 0.27, H * 0.47)
    ang = math.degrees(math.atan2(u[1], u[0]))
    ink.ellipse(ic, ax, ang, hexc(look["iris_dk"]), clip=m)
    ink.ellipse(ic - n * H * 0.1, (ax[0] * 0.85, ax[1] * 0.72), ang, hexc(look["iris"]), clip=m)
    ink.ellipse(ic - n * H * 0.22, (ax[0] * 0.55, ax[1] * 0.3), ang, np.clip(hexc(look["iris"]) * 1.45 + 0.08, 0, 1),
                clip=m, alpha=0.7)                                      # светлый низ радужки
    ink.ellipse(ic + n * H * 0.02, (ax[0] * 0.42, ax[1] * 0.45), ang, hexc(look["iris_dk"]) * 0.6, clip=m)  # зрачок
    shade = np.zeros_like(ink.a)                                        # тень от века на белке
    cv2.fillPoly(shade, [ink.P(np.vstack([up, up[::-1] - n * H * o * 0.16]))], 1.0, cv2.LINE_AA, shift=4)
    ink.put(shade * m * 0.55, hexc(look["iris_dk"]) * 0.5 + 0.35)
    hs = -1 if light < 0 else 1                                         # блики — со стороны света
    ink.ellipse(ic + u * hs * ax[0] * 0.38 + n * ax[1] * 0.38, (ax[0] * 0.3, ax[1] * 0.22), ang, (1, 1, 1), clip=m)
    ink.ellipse(ic - u * hs * ax[0] * 0.35 - n * ax[1] * 0.42, (ax[0] * 0.12, ax[1] * 0.08), ang, (1, 1, 1), clip=m)
    # верхнее веко с ресницами — толще к внешнему углу, с «хвостиком»
    tail = up[-1] + u * W * 0.1 + n * H * 0.12
    ink.stroke(np.vstack([up[2:], tail])[::-1][::-1], lc, lw * 0.9, lw * 2.2)
    ink.stroke([up[-3], up[-1] + u * W * 0.06 + n * H * 0.02], lc, lw * 2.0, lw * 1.2)
    ink.stroke(lo[: len(lo) // 2 + 2][::-1][::-1], lc, lw * 0.15, lw * 0.6, alpha=0.85)   # нижнее веко — тонко
    ink.line(up[3:-2] + n * H * o * 0.2 + n * w * 0.08, lc, lw * 0.5, alpha=0.6)          # складка века


def draw_brow(ink, p, side, look, scale, lift):
    top, bot = p[BROWS_TOP[side]], p[BROWS[side]]
    mid = (top * 0.6 + bot * 0.4)
    c = mid.mean(0)
    mid = c + (mid - c) * np.array([0.95 * scale, 0.6])
    mid = mid + np.array([0, -1]) * lift
    order = np.argsort(np.abs(mid[:, 0] - p[1][0]))[::-1]               # от внешнего края к переносице
    w = np.linalg.norm(p[EYES[side]["outer"]] - p[EYES[side]["inner"]])
    ink.stroke(mid[order], hexc(look["line"]) * 0.5 + hexc(look["hair"]) * 0.5, w * 0.08, w * 0.16)


def draw_nose(ink, p, look, light):
    tip, base = p[4], p[2]
    side = p[98] if light > 0 else p[327]                                # тень носа — с теневой стороны
    w = np.linalg.norm(p[98] - p[327])
    pts = [tip * 0.35 + base * 0.65, side * 0.35 + base * 0.65]
    ink.stroke(pts, hexc(look["skin_sh"]) * 0.75, w * 0.07, w * 0.04)


def draw_mouth(ink, p, look, open_override=None, scale=0.78):
    cl, cr = p[61], p[291]
    mw = np.linalg.norm(cr - cl)
    if mw < 2:
        return
    inner = p[LIPS_IN]
    c = (p[13] + p[14]) / 2
    gap = np.linalg.norm(p[14] - p[13]) / mw
    if open_override is not None:
        gap = open_override * 0.45
    u = (cr - cl) / mw
    n = np.array([u[1], -u[0]])
    if n[1] > 0:
        n = -n
    smile = np.dot((cl + cr) / 2 - c, n) / mw                           # уголки выше центра — улыбка
    lc = hexc(look["line"])
    W = mw * scale
    if gap < 0.06:
        xs = np.linspace(-1, 1, 12)
        pts = [c + u * x * W / 2 + n * (smile * mw * 0.6 * x * x - mw * 0.02) for x in xs]
        ink.stroke(pts[:6][::-1], lc, mw * 0.035, mw * 0.05)
        ink.stroke(pts[5:], lc, mw * 0.05, mw * 0.035)
        return
    if open_override is not None:   # форма по звуку: овал, ширина чуть меньше при «о»
        xs = np.linspace(0, 2 * math.pi, 24)
        H = mw * gap
        shape = np.array([c + u * math.cos(t) * W * (0.42 - 0.1 * gap) + n * (math.sin(t) * H * 0.5 - H * 0.3) for t in xs])
    else:
        shape = c + (inner - c) * np.array([scale, scale * 1.05])
        k = np.array([np.dot(q - c, n) for q in shape])
        shape = shape + n * np.where(k > 0, -k * 0.25, 0)[:, None]       # верхняя губа ровнее — как рисуют
    m = ink.poly(shape, hexc(look["mouth"]))
    lo = np.zeros_like(ink.a)
    tc = c - n * mw * gap * 0.35
    cv2.ellipse(lo, tuple(ink.P([tc])[0, 0]), (int(W * 0.36 * ink.S * 16), int(mw * gap * 0.32 * ink.S * 16)),
                math.degrees(math.atan2(u[1], u[0])), 0, 360, 1.0, -1, cv2.LINE_AA, shift=4)
    ink.put(lo * m, hexc(look["tongue"]))                               # язык
    if gap > 0.16:                                                        # верхние зубы
        tm = np.zeros_like(ink.a)
        top = c + n * mw * gap * 0.62
        cv2.ellipse(tm, tuple(ink.P([top])[0, 0]), (int(W * 0.4 * ink.S * 16), int(mw * gap * 0.22 * ink.S * 16)),
                    math.degrees(math.atan2(u[1], u[0])), 0, 360, 1.0, -1, cv2.LINE_AA, shift=4)
        ink.put(tm * m, (1, 1, 1))
    ink.line(shape, lc, max(1.0, mw * 0.03), closed=True)


# ------------------------------------------------------------------ кадр

class Toon:
    def __init__(self, look, fps, seg="best", bg="paint", lw=1.0, eye=1.0, seed=5, people_only=False):
        self.people_only = people_only
        self.hair_style = True
        self.look = LOOKS[look]
        self.faces = FaceTracker(fps)
        self.poses = PoseTracker(fps)
        self.seg = Segmenter(seg)
        self.bg_mode = bg
        self.bg_img = None
        self.lw = lw
        self.eye = eye
        self.rng = np.random.default_rng(seed)
        self.clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(6, 6))
        self.prev_gray = None
        self.prev_mask = None
        self.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        self.blink_t = 0
        self.alpha = None

    def background(self, rgb):
        h, w = rgb.shape[:2]
        if self.bg_mode not in ("paint", "flat") and self.bg_img is None:
            from scene import load_rgb
            self.bg_img = load_rgb(self.bg_mode, (w, h)).astype(np.float32) / 255
        if self.bg_img is not None:
            return self.bg_img
        from scene import painterly, grade, LOOKS as SL
        small = cv2.resize(rgb, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
        p = painterly(small, 1.0)
        p = cv2.pyrMeanShiftFiltering(p, 8, 24)
        p = cv2.resize(p, (w, h), interpolation=cv2.INTER_CUBIC).astype(np.float32) / 255
        lum = p.mean(2)
        if rgb.std(2).mean() < 4:   # чёрно-белое видео — раскрасить по тону
            ramp = [hexc(c) for c in self.look["bg_ramp"]]
            t = np.clip(lum, 0, 1) * (len(ramp) - 1)
            i = np.clip(t.astype(int), 0, len(ramp) - 2)
            f = (t - i)[..., None]
            p = np.take(np.array(ramp), i, 0) * (1 - f) + np.take(np.array(ramp), i + 1, 0) * f
        p = grade(p, SL[self.look["bg_look"]])
        return cv2.GaussianBlur(p, (0, 0), max(2.0, w / 260)) * 0.9                     # фон мягче и темнее персонажа

    def frame(self, rgb, voice=None):
        h, w = rgb.shape[:2]
        L = self.look
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        Lc = self.clahe.apply(gray).astype(np.float32) / 255
        m = self.seg(rgb)
        poses = self.poses(rgb)
        segs = [q["seg"] for q in poses if q["seg"] is not None]
        if segs and self.people_only:   # только люди: мебель и предметы, прилипшие к силуэту, отрезаются маской позы
            people = cv2.dilate((np.maximum.reduce(segs) > 0.4).astype(np.uint8), np.ones((9, 9), np.uint8))
            people = cv2.GaussianBlur(people.astype(np.float32), (0, 0), max(2, w / 200))
            m = m * np.clip(people * 1.5, 0, 1)
        if self.prev_mask is not None:   # маска без мерцания: сдвиг по оптическому потоку + инерция
            fl = self.dis.calc(gray, self.prev_gray, None)
            gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
            pm = cv2.remap(self.prev_mask, gx + fl[..., 0], gy + fl[..., 1], cv2.INTER_LINEAR)
            m = np.clip(m * 0.7 + pm * 0.3, 0, 1)
            m = np.clip((m - 0.5) * 4 + 0.5, 0, 1)
        self.prev_gray, self.prev_mask = gray, m
        mb = (m > 0.5).astype(np.uint8)
        faces = self.faces(rgb)

        # --- области: кожа лица, волосы, одежда/тело
        skin = np.zeros((h, w), np.float32)
        hair = np.zeros((h, w), np.float32)
        light = 1.0
        for f in faces:
            p = f["p"]
            fm = np.zeros((h, w), np.uint8)
            cv2.fillPoly(fm, [p[OVAL].astype(np.int32)], 1)
            fw = np.linalg.norm(p[234] - p[454])
            # шея: ниже подбородка, тон как у лица
            med = np.median(Lc[fm > 0]) if fm.sum() > 20 else 0.6
            neck = np.zeros((h, w), np.uint8)
            chin = p[152]
            cv2.ellipse(neck, (int(chin[0]), int(chin[1] + fw * 0.35)), (int(fw * 0.32), int(fw * 0.5)), 0, 0, 360, 1, -1)
            neck = neck * (Lc < med + 0.2) * mb
            skin = np.maximum(skin, np.maximum(fm.astype(np.float32), neck.astype(np.float32)))
            # волосы: всё в силуэте вокруг лица выше линии ушей (уши в аниме обычно под причёской)
            hz = np.zeros((h, w), np.uint8)
            fc = p[OVAL].mean(0)
            fh = np.ptp(p[OVAL][:, 1])                        # высота лица (не зависит от поворота головы)
            cv2.ellipse(hz, (int(fc[0]), int(fc[1] - fh * 0.15)), (int(fh * 0.8), int(fh * 0.8)), 0, 0, 360, 1, -1)
            ear_y = (p[234][1] + p[454][1]) / 2 + fw * 0.12
            hz[max(0, int(ear_y)):] = 0
            hr = hz * mb * (1 - fm)
            hr = cv2.morphologyEx(hr.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            hair = np.maximum(hair, hr.astype(np.float32))
            # откуда свет: какая щека светлее
            lcheek, rcheek = Lc[int(p[50][1]), int(np.clip(p[50][0], 0, w - 1))], Lc[int(p[280][1]), int(np.clip(p[280][0], 0, w - 1))]
            light = 1.0 if rcheek >= lcheek else -1.0
        small = []   # головы без найденного лица (общий план): кожа и волосы по точкам позы
        for q in poses:
            k, vis = q["p"], q["vis"]
            if vis[0] < 0.5 or any(cv2.pointPolygonTest(f["p"][OVAL].astype(np.float32), tuple(map(float, k[0])), False) >= 0
                                   for f in faces):
                continue
            hs = max(np.linalg.norm(k[7] - k[8]) * 1.3, np.linalg.norm(k[2] - k[5]) * 3.2, np.linalg.norm(k[9] - k[10]) * 3.5)
            if hs < 8:
                continue
            small.append((k, vis, hs))
            hm = np.zeros((h, w), np.uint8)
            cv2.ellipse(hm, (int(k[0][0]), int(k[0][1] - hs * 0.1)), (int(hs * 0.55), int(hs * 0.75)), 0, 0, 360, 1, -1)
            eye_y = (k[2][1] + k[5][1]) / 2
            hr = hm.copy()
            hr[max(0, int(eye_y - hs * 0.18)):] = 0
            sk = hm * (1 - hr)
            sk[min(h, int(k[0][1] + hs * 0.55)):] = 0
            skin = np.maximum(skin, (sk * mb).astype(np.float32))
            hair = np.maximum(hair, (hr * mb).astype(np.float32))
        skin = cv2.GaussianBlur(skin, (0, 0), 1.0) * m
        hair = cv2.medianBlur((hair * 255).astype(np.uint8), 5).astype(np.float32) / 255 * (1 - skin)
        body = np.clip(m - skin - hair, 0, 1)

        # --- заливки (cel): по реальному свету кадра, но ровными пятнами
        Ls = cv2.GaussianBlur(Lc, (0, 0), max(2, w / 220))
        sk_med = np.median(Ls[skin > 0.5]) if (skin > 0.5).sum() > 30 else 0.6
        Lk = cv2.GaussianBlur(Lc, (0, 0), max(4, w / 70))           # тени кожи — крупными формами, как рисуют
        sh = ((Lk < sk_med - 0.1) * 255).astype(np.uint8)
        sh = cv2.morphologyEx(sh, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
        sh = cv2.medianBlur(sh, 15).astype(np.float32) / 255
        col_skin = hexc(L["skin"]) * (1 - sh[..., None]) + hexc(L["skin_sh"]) * sh[..., None]
        hmed = np.median(Ls[hair > 0.5]) if (hair > 0.5).sum() > 30 else 0.2
        Lh = cv2.GaussianBlur(Lc, (0, 0), max(5, w / 60))
        hq = np.percentile(Lh[hair > 0.5], 78) if (hair > 0.5).sum() > 30 else 1.0
        hh = cv2.medianBlur(((Lh > hq) * (hair > 0.5) * 255).astype(np.uint8), 11).astype(np.float32) / 255
        col_hair = hexc(L["hair"]) * (1 - hh[..., None]) + hexc(L["hair_hi"]) * hh[..., None]
        cl = np.array([hexc(c) for c in L["cloth"]])
        bvals = Ls[body > 0.5]
        thr = np.percentile(bvals, [22, 55, 85]) if len(bvals) > 50 else np.array([0.25, 0.5, 0.75])
        Lb2 = cv2.GaussianBlur(Lc, (0, 0), max(3, w / 140))         # одежда без мелкого узора ткани
        ti = np.digitize(cv2.medianBlur((Lb2 * 255).astype(np.uint8), 11).astype(np.float32) / 255, thr)
        ti = cv2.medianBlur(ti.astype(np.uint8), 9)
        col_body = cl[np.clip(ti, 0, len(cl) - 1)]

        bg = self.background(rgb)
        out = bg.copy()
        for a, col in ((body, col_body), (hair, col_hair), (skin, col_skin)):
            out = out * (1 - a[..., None]) + col * a[..., None]

        # румянец
        ink = Ink(h, w)
        for f in faces:
            p = f["p"]
            fw = np.linalg.norm(p[234] - p[454])
            for ck in (p[50], p[280]):
                ink.ellipse(ck + np.array([0, fw * 0.02]), (fw * 0.09, fw * 0.035), 0, hexc(L["blush"]), alpha=0.35)
        # --- линии: контур силуэта, челюсть, складки одежды
        lw = max(1.5, w / 380) * self.lw
        k = max(3, int(round(lw * 2)) | 1)
        sil = cv2.morphologyEx(mb, cv2.MORPH_GRADIENT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))).astype(np.float32)
        Lb = cv2.GaussianBlur(Lc, (0, 0), 1.4)
        edges = cv2.Canny((Lb * 255).astype(np.uint8), 30, 80).astype(np.float32) / 255
        far_face = 1 - cv2.dilate(skin, np.ones((9, 9), np.uint8))
        folds = edges * (body > 0.5) * far_face
        folds = cv2.morphologyEx(folds, cv2.MORPH_OPEN, np.ones((1, 1), np.uint8))
        n_lab, lbl, st, _ = cv2.connectedComponentsWithStats((folds > 0).astype(np.uint8), 8)
        keep = np.isin(lbl, np.flatnonzero(st[:, cv2.CC_STAT_AREA] > w / 30))
        folds = (folds * keep).astype(np.float32)
        hair_edge = cv2.morphologyEx((hair > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)).astype(np.float32)
        lines = np.clip(np.maximum.reduce([sil, folds * 0.8, hair_edge * 0.9]), 0, 1)
        lines = cv2.GaussianBlur(lines, (0, 0), 0.6)
        lc = hexc(L["line"])
        out = out * (1 - lines[..., None]) + lc * lines[..., None]

        # --- лицо: черты заново
        for f in faces:
            p, bs = f["p"], f["bs"]
            fw = np.linalg.norm(p[234] - p[454])
            ink.line(p[JAW], lc, max(1.2, fw * 0.012) * self.lw)
            if self.hair_style:
                draw_hair(ink, p, L, hair, seed=7)
            br_lift = fw * 0.03 * (bs.get("browInnerUp", 0) + bs.get("browOuterUpLeft", 0)) - fw * 0.02 * bs.get("browDownLeft", 0)
            for side, bk in (("r", "eyeBlinkLeft"), ("l", "eyeBlinkRight")):   # зеркально: «левый» у модели — с её стороны
                draw_eye(ink, p, EYES[side], L, bs.get(bk, 0.0), self.eye, light)
                draw_brow(ink, p, side, L, self.eye, br_lift + fw * 0.015)
            draw_nose(ink, p, L, light)
            draw_mouth(ink, p, L, voice)
        for k, vis, hs in small:
            draw_small_face(ink, k, vis, L, hs)
        fc, fa = ink.down()
        out = out * (1 - fa[..., None]) + fc * fa[..., None]
        self.alpha = np.clip(np.maximum(m, cv2.dilate(lines, np.ones((3, 3), np.uint8)) * (m > 0.02)), 0, 1)
        return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)


# ------------------------------------------------------------------ CLI

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "looks":
        for k, v in LOOKS.items():
            print(f"{k}: кожа {v['skin']}, волосы {v['hair']}, глаза {v['iris']}, одежда {', '.join(v['cloth'])}")
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("-o", "--out", default="toon_out")
    ap.add_argument("--start", default="0")
    ap.add_argument("--dur", type=float, default=4)
    ap.add_argument("--fps", type=float, default=12, help="12 — «на двойках», как в аниме; 24 — плавно")
    ap.add_argument("--width", type=int, default=720)
    ap.add_argument("--crop", help="9:16, 1:1, 4:5, 16:9")
    ap.add_argument("--look", default="anime", choices=list(LOOKS))
    ap.add_argument("--bg", default="paint", help="paint — живописный фон из видео, или путь к картинке")
    ap.add_argument("--eyes", type=float, default=1.0, help="размер глаз (1.2 — крупнее, «моэ»)")
    ap.add_argument("--line", type=float, default=1.0)
    ap.add_argument("--seg", default="best", choices=["best", "fast", "human"])
    ap.add_argument("--voice", help="озвучка: рот открывается по ней, звук идёт в ролик")
    ap.add_argument("--audio", action="store_true", help="звук из этого же куска видео")
    ap.add_argument("--alpha", action="store_true", help="+ out/alpha/*.png (персонаж с прозрачностью) для scene.py")
    ap.add_argument("--preview", action="store_true", help="4 кадра, сравнение было → стало")
    ap.add_argument("--people-only", action="store_true", help="срезать предметы, прилипшие к людям (по маске позы)")
    a = ap.parse_args()

    start = parse_time(a.start)
    frames = read_frames(a.video, start, a.dur, a.fps, a.width, a.crop)
    voice = voice_envelope(a.voice, a.fps, len(frames)) if a.voice else None
    pick = list(range(len(frames)))
    if a.preview:
        pick = list(np.linspace(0, len(frames) - 1, min(4, len(frames))).astype(int))
    out = Path(a.out)
    fdir, adir = out / "frames", out / "alpha"
    for d in (fdir, adir):
        if d.exists():
            shutil.rmtree(d)
    fdir.mkdir(parents=True)
    if a.alpha:
        adir.mkdir()
    t = Toon(a.look, a.fps, a.seg, a.bg, a.line, a.eyes, people_only=a.people_only)
    from PIL import Image
    paths = []
    for j, i in enumerate(pick):
        img = t.frame(frames[i], None if voice is None else float(voice[i]))
        p = fdir / f"{j + 1:04d}.png"
        Image.fromarray(img).save(p)
        if a.alpha:
            Image.fromarray(np.dstack([img, (t.alpha * 255).astype(np.uint8)]), "RGBA").save(adir / p.name)
        paths.append(p)
        print(f"\rкадр {j + 1}/{len(pick)}", end="", file=sys.stderr)
    print(file=sys.stderr)
    for d in (t.faces.det, t.poses.det):
        try:
            d.close()
        except Exception:
            pass
    if a.preview:
        tmp = []
        for j, i in enumerate(pick):
            q1, q2 = out / f"_a{j}.png", out / f"_b{j}.png"
            Image.fromarray(frames[i]).save(q1)
            shutil.copy(paths[j], q2)
            tmp += [q1, q2]
        sheet(tmp, out / "compare.png", cols=4, width=1600)
        for q in tmp:
            q.unlink()
        print(f"проба: {out / 'compare.png'} (слева видео, справа рисунок)")
        return
    sheet([paths[i] for i in np.linspace(0, len(paths) - 1, min(12, len(paths))).astype(int)], out / "sheet.png")
    mp4 = out / "toon.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(a.fps), "-i", str(fdir / "%04d.png")]
    if a.voice:
        cmd += ["-i", str(a.voice), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-shortest"]
    elif a.audio:
        cmd += ["-ss", str(start), "-t", str(a.dur), "-i", str(a.video), "-map", "0:v", "-map", "1:a?", "-c:a", "aac", "-shortest"]
    cmd += ["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-r", "24", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(mp4)]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
    (out / "settings.json").write_text(json.dumps(vars(a), ensure_ascii=False, indent=1))
    print(f"{len(paths)} кадров → {mp4}\nлист: {out / 'sheet.png'}")


if __name__ == "__main__":
    main()
