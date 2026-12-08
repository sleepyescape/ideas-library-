#!/usr/bin/env python3
"""roto — ротоскоп: живое видео → рисованная анимация (плоские заливки, линия, фактура).

Движение берётся из настоящей съёмки (поэтому оно живое: вес, анатомия, мимика), а каждый
кадр перерисовывается в стиль: пятна сглаживаются, свет раскладывается на 3–5 плоских тонов
(cel-shading), поверх — чистая линия, снизу — бумага. Чтобы заливки не мерцали, каждый кадр
опирается на предыдущий через поток движения (optical flow). Анимация «на двойках» — 12 fps.

  roto.py video.mp4 -o out --start 0:40 --dur 4 --style poster --palette vice
  roto.py video.mp4 -o out --start 0:40 --dur 4 --preview      # 4 пробных кадра, быстро
  roto.py video.mp4 -o out --style anime --alpha                # + out/alpha/*.png для scene.py
  roto.py styles                                                # стили и палитры

Стили:  poster  — плоские тона без линии (как постерная анимация)
        anime   — чистая тонкая линия, 3 тона, яркий блик
        pencil  — карандашная линия, штриховка в тенях, бумага (иллюстрация)
        ink     — графика тушью: 2 тона, жирная линия, зерно
Цвет:   --palette <имя или #цвета через запятую от тёмного к светлому> — карта тонов;
        --keep-color — сохранить цвета видео (плоские пятна своего цвета, тени темнее).

Нужны: numpy, Pillow, opencv-contrib-python-headless, ffmpeg.
"""
import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

try:
    import cv2
except ImportError:
    sys.exit("roto: нужен OpenCV — pip install opencv-contrib-python-headless")

PALETTES = {  # char — персонаж (от тёмного к светлому), bg — фон
    "vice":   {"char": ["#2a0f24", "#9c3b3a", "#e07a5c", "#f6b896", "#fff0e4"],
               "bg": ["#1a0b2e", "#4a1450", "#8a1d5c", "#c8385f", "#f07a6a"]},
    "redpop": {"char": ["#3a0a14", "#b0402e", "#ec8a62", "#f8c6a4", "#fff5ec"],
               "bg": ["#4a000c", "#7a0014", "#a8001a", "#c41a2a"]},
    "neon":   {"char": ["#140a26", "#6a2a8a", "#ff4fa3", "#ffb3d6", "#fff4fa"],
               "bg": ["#0b0820", "#1d1450", "#3a1f7a", "#5a2a9a", "#7a3ab0"]},
    "anime":  {"char": ["#2a2030", "#7a5a6a", "#e8a98e", "#fbd9c6", "#ffffff"],
               "bg": ["#1e2440", "#38507a", "#6f8fb5", "#a9c3dc", "#e6eef5"]},
    "teal":   {"char": ["#1c1418", "#8a4a3c", "#e39a76", "#f8d2b6", "#fffaf2"],
               "bg": ["#08161c", "#123a46", "#1f5c62", "#2f7a7a", "#5fa39a"]},
    "sunset": {"char": ["#1d0f30", "#7a2a4a", "#e0705a", "#f8b48a", "#fff0d8"],
               "bg": ["#1d0f45", "#5b1a6e", "#c2306f", "#f2604f", "#ffb05c"]},
    "noir":   {"char": ["#0c0c10", "#3e3b44", "#8a8490", "#d2ccc6", "#f7f3ec"],
               "bg": ["#0a0a0d", "#25242a", "#4a4850", "#7a7680"]},
    "sepia":  {"char": ["#2a1a12", "#6e4630", "#b07c52", "#e2c09a", "#f8ecd6"],
               "bg": ["#1e130d", "#3e2a1e", "#6a4a32", "#97724e"]},
}

STYLES = {
    # tones — тонов у персонажа, bg_tones — у фона, ms — сила упрощения пятен (mean shift),
    # line — линия (clean — ровная, pencil — карандаш, None — без), lw — толщина, hatch — штриховка теней,
    # paper — фактура бумаги, inertia — устойчивость заливок между кадрами
    "poster": dict(tones=5, bg_tones=3, ms=(10, 24), line="clean", lw=1.3, outline=False, hatch=0.0, paper=0.05,
                   inertia=0.55, blur_edges=1.4),
    "anime":  dict(tones=3, bg_tones=4, ms=(10, 22), line="clean", lw=2.0, hatch=0.0, paper=0.03, inertia=0.55,
                   blur_edges=1.2, highlight=True),
    "pencil": dict(tones=4, bg_tones=3, ms=(8, 18), line="pencil", lw=1.4, hatch=0.6, paper=0.18, inertia=0.5,
                   blur_edges=1.0),
    "ink":    dict(tones=2, bg_tones=2, ms=(10, 26), line="clean", lw=3.0, hatch=0.35, paper=0.1, inertia=0.55,
                   blur_edges=1.0),
}


def fail(msg):
    sys.exit(f"roto: {msg}")


def hex2rgb(h):
    h = h.strip().lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float) / 255


def parse_time(t):
    if t is None:
        return 0.0
    parts = [float(p) for p in str(t).split(":")]
    s = 0.0
    for p in parts:
        s = s * 60 + p
    return s


# ------------------------------------------------------------------ чтение видео

def read_frames(video, start, dur, fps, width, crop):
    """Кадры через ffmpeg: нужный кусок, частота, кадрирование (9:16, 1:1, 4:5, 16:9) и размер."""
    import tempfile
    vf = [f"fps={fps}"]
    if crop:
        a, b = (float(x) for x in crop.split(":"))
        vf.append(f"crop='min(iw,ih*{a}/{b})':'min(ih,iw*{b}/{a})'")
    vf.append(f"scale={width}:-2:flags=lanczos")
    with tempfile.TemporaryDirectory() as td:
        cmd = ["ffmpeg", "-loglevel", "error", "-ss", str(start), "-i", str(video)]
        if dur:
            cmd += ["-t", str(dur)]
        cmd += ["-vf", ",".join(vf), str(Path(td) / "%05d.png")]
        r = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL)
        if r.returncode:
            fail("не удалось прочитать видео: " + r.stderr.decode(errors="replace").strip()[:300])
        files = sorted(Path(td).glob("*.png"))
        if not files:
            fail("в выбранном куске нет кадров (проверьте --start/--dur)")
        return np.stack([cv2.cvtColor(cv2.imread(str(f)), cv2.COLOR_BGR2RGB) for f in files])


# ------------------------------------------------------------------ обработка

class Roto:
    """Перерисовка кадра в два слоя: персонаж (детально, с линией) и фон (крупные пятна)."""

    def __init__(self, style, char_pal, bg_pal, keep_color, tones, line_scale, subject=True, seed=5, seg="best"):
        self.st = dict(STYLES[style])
        if tones:
            self.st["tones"] = tones
        self.st["lw"] *= line_scale
        self.keep_color = keep_color
        self.char_pal = np.array([hex2rgb(c) for c in char_pal])
        self.bg_pal = np.array([hex2rgb(c) for c in bg_pal])
        self.rng = np.random.default_rng(seed)
        self.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        self.clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(6, 6))
        self.prev = None
        self.thr = {}
        self.paper = None
        self.seg = None
        if subject:
            try:
                from rembg import new_session, remove
                model = {"best": "birefnet-general-lite", "fast": "u2net", "human": "u2net_human_seg"}[seg]
                import onnxruntime as ort
                so = ort.SessionOptions()
                so.enable_cpu_mem_arena = False   # иначе пул памяти onnxruntime дорастает до 10+ ГБ
                so.enable_mem_pattern = False
                self.seg, self._remove = new_session(model, sess_opts=so), remove
            except Exception as e:  # без сегментации всё рисуется одним слоем
                print(f"roto: без отделения персонажа ({e.__class__.__name__}); pip install 'rembg[cpu]'", file=sys.stderr)

    # --- маска персонажа
    def mask(self, rgb):
        h, w = rgb.shape[:2]
        if self.seg is None:
            return np.ones((h, w), np.float32)
        from PIL import Image
        m = self._remove(Image.fromarray(rgb), session=self.seg, only_mask=True)
        m = np.asarray(m, np.float32) / 255
        return np.clip((m - 0.5) * 3 + 0.5, 0, 1)

    def smooth(self, rgb, sp, sr, down=1):
        if down > 1:
            small = cv2.resize(rgb, (rgb.shape[1] // down, rgb.shape[0] // down), interpolation=cv2.INTER_AREA)
            small = cv2.pyrMeanShiftFiltering(small, sp, sr, maxLevel=1)
            small = cv2.medianBlur(small, 5)
            return cv2.resize(small, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_CUBIC)
        return cv2.pyrMeanShiftFiltering(rgb, sp, sr, maxLevel=1)

    # --- инерция по потоку движения: прошлый кадр, сдвинутый туда, куда всё уехало
    def stabilize(self, gray, stack):
        if self.prev is None:
            self.prev = (gray, stack)
            return stack
        pg, ps = self.prev
        flow = self.dis.calc(gray, pg, None)
        h, w = gray.shape
        gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        mx, my = gx + flow[..., 0], gy + flow[..., 1]
        warped = cv2.remap(ps, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        wsrc = cv2.remap(pg, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        err = np.abs(wsrc.astype(np.float32) - gray.astype(np.float32)) / 255
        base_t = cv2.GaussianBlur(np.clip(1 - err * 7, 0, 1), (0, 0), 2)
        trust = np.repeat((base_t * self.st["inertia"])[..., None], stack.shape[2], 2)
        if self.st["inertia"] > 0:
            trust[..., -1] = np.clip(base_t * 0.8, 0, 0.8)   # маска персонажа — самая устойчивая
        out = warped * trust + stack * (1 - trust)
        self.prev = (gray, out)
        return out

    def thresholds(self, key, values, n):
        """Границы тонов по перцентилям; плавно подстраиваются, чтобы тона не прыгали."""
        if values.size < 400:
            return self.thr.get(key, np.linspace(0.2, 0.8, n - 1))
        new = np.percentile(values, np.linspace(0, 100, n + 1)[1:-1])
        old = self.thr.get(key)
        self.thr[key] = new if old is None else old * 0.85 + new * 0.15
        return self.thr[key]

    @staticmethod
    def tone_index(lum, thr, width=0.01):
        t = np.zeros_like(lum)
        for th in thr:
            t += np.clip((lum - th) / width + 0.5, 0, 1)
        return t

    @staticmethod
    def ramp(pal, tidx, n):
        pos = tidx / max(n - 1, 1) * (len(pal) - 1)
        lo = np.clip(np.floor(pos).astype(int), 0, len(pal) - 1)
        hi = np.clip(lo + 1, 0, len(pal) - 1)
        f = (pos - lo)[..., None]
        return pal[lo] * (1 - f) + pal[hi] * f

    def keep_colors(self, lab_s, tidx, n):
        """Цвета видео, но плоско: яркость — ступенями, оттенок — округлённый."""
        L = (0.12 + 0.82 * tidx / max(n - 1, 1)) * 255
        a = np.round((lab_s[..., 1] - 128) / 10) * 10 + 128
        b = np.round((lab_s[..., 2] - 128) / 10) * 10 + 128
        lab = np.dstack([L, a, b]).clip(0, 255).astype(np.uint8)
        return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB).astype(np.float32) / 255

    # --- линия: края форм → скелет → ровная линия заданной толщины
    def line_layer(self, L01, region, silhouette, lw, kind, outline=True):
        g = L01.astype(np.float32)
        s = 1.2
        g1 = cv2.GaussianBlur(g, (0, 0), s)
        g2 = cv2.GaussianBlur(g, (0, 0), s * 1.6)
        D = g1 - 0.98 * g2
        E = np.where(D >= -0.006, 1.0, 1 + np.tanh(120 * (D + 0.006)))
        ink = ((E < 0.5) & (region > 0.5)).astype(np.uint8)
        n, lbl, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
        keep = np.zeros(n, bool)
        keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= max(14, int(g.size / 7000))
        ink = keep[lbl].astype(np.uint8)
        if kind == "pencil":
            soft = cv2.GaussianBlur(ink.astype(np.float32), (0, 0), 0.8)
            sil = cv2.morphologyEx(silhouette, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)).astype(np.float32)
            return np.clip(np.maximum(soft, sil * 0.9) * 1.4, 0, 1)
        skel = cv2.ximgproc.thinning(ink * 255) > 0
        n, lbl, stats, _ = cv2.connectedComponentsWithStats(skel.astype(np.uint8), connectivity=8)
        keep = np.zeros(n, bool)
        keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= 10   # короткие обрывки — мусор
        skel = keep[lbl]
        edge = cv2.morphologyEx(silhouette, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
        dist_in = cv2.distanceTransform((~skel).astype(np.uint8), cv2.DIST_L2, 3)
        dist_sil = cv2.distanceTransform((~edge).astype(np.uint8), cv2.DIST_L2, 3)
        inner = np.clip(lw / 2 + 0.5 - dist_in, 0, 1)
        if not outline:
            return inner
        outer = np.clip(lw * 0.85 + 0.5 - dist_sil, 0, 1)   # контур силуэта толще
        return np.maximum(inner, outer)

    def hatch(self, shape_hw, dark):
        h, w = shape_hw
        yy, xx = np.mgrid[0:h, 0:w]
        stripes = np.clip((np.sin((xx * 0.8 + yy) * 2 * math.pi / 6) - 0.35) * 3, 0, 1)
        noise = cv2.resize(self.rng.random((h // 3 + 1, w // 3 + 1)).astype(np.float32), (w, h))
        return stripes * dark * (noise > 0.3)

    def make_paper(self, h, w):
        g = np.zeros((h, w), np.float32)
        for cell, amp in ((48, 0.4), (8, 0.3), (1, 0.3)):
            small = self.rng.random((max(2, h // cell), max(2, w // cell))).astype(np.float32)
            g += amp * cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)
        return (g - g.min()) / max(g.max() - g.min(), 1e-6)

    def boil(self, img, amp):
        h, w = img.shape[:2]
        f = [cv2.resize(self.rng.standard_normal((h // 40 + 2, w // 40 + 2)).astype(np.float32), (w, h),
                        interpolation=cv2.INTER_CUBIC) * amp for _ in range(2)]
        gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        return cv2.remap(img, gx + f[0], gy + f[1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def frame(self, rgb):
        st = self.st
        h, w = rgb.shape[:2]
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        m = self.mask(rgb)
        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
        lab[..., 0] = self.clahe.apply(lab[..., 0])           # локальный контраст — черты лица не тонут
        pre = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
        cs = cv2.cvtColor(self.smooth(pre, *st["ms"]), cv2.COLOR_RGB2LAB).astype(np.float32)
        bs = cv2.cvtColor(self.smooth(pre, 18, 44, down=3), cv2.COLOR_RGB2LAB).astype(np.float32)
        stack = np.dstack([cs, bs[..., :1], m[..., None]])
        stack = self.stabilize(gray, stack)
        Lc, Lb, m = stack[..., 0] / 255, stack[..., 3] / 255, np.clip(stack[..., 4], 0, 1)
        m = np.clip((cv2.GaussianBlur(m, (0, 0), 0.8) - 0.5) * 5 + 0.5, 0, 1)  # без полупрозрачных «призраков»
        mb = (m > 0.5).astype(np.uint8)
        n = st["tones"]
        Lc_b = cv2.GaussianBlur(Lc, (0, 0), st["blur_edges"])
        tc = cv2.medianBlur(self.tone_index(Lc_b, self.thresholds("c", Lc_b[mb > 0], n)).astype(np.float32), 5)
        tc = cv2.medianBlur(tc, 5)
        nb = max(2, st.get("bg_tones", 3))
        Lb_b = cv2.GaussianBlur(Lb, (0, 0), 4)
        tb = cv2.medianBlur(self.tone_index(Lb_b, self.thresholds("b", Lb_b[mb == 0] if (mb == 0).sum() > 400 else Lb_b.ravel(), nb),
                                            0.02).astype(np.float32), 5)
        tb = cv2.GaussianBlur(cv2.medianBlur(tb, 5), (0, 0), 1.2)
        tb = np.round(tb * 4) / 4
        if self.keep_color:
            col_c = self.keep_colors(stack[..., :3], tc, n)
            col_b = self.keep_colors(np.dstack([stack[..., 3], stack[..., 1], stack[..., 2]]), tb, nb) * 0.85
        else:
            col_c = self.ramp(self.char_pal, tc, n)
            col_b = self.ramp(self.bg_pal, tb, nb)
        if st.get("highlight"):
            hi = np.clip((Lc_b - np.percentile(Lc_b[mb > 0], 96) if mb.sum() > 100 else 1) * 40, 0, 1)
            col_c = col_c * (1 - hi[..., None] * 0.5) + hi[..., None] * 0.5
        if st["hatch"] > 0:
            dark = np.clip((self.thr["c"][0] - Lc_b) / 0.03 + 0.5, 0, 1)
            hz = (self.hatch((h, w), dark) * st["hatch"])[..., None]
            col_c = col_c * (1 - hz * 0.7) + col_c * 0.35 * hz * 0.7
        comp = col_b * (1 - m[..., None]) + col_c * m[..., None]
        if st["line"]:
            region = cv2.dilate(mb, np.ones((5, 5), np.uint8)) if st.get("outline", True) else cv2.erode(mb, np.ones((7, 7), np.uint8))
            ink = self.line_layer(Lc, region, mb, st["lw"], st["line"], st.get("outline", True))
            if st["line"] == "pencil":
                if self.paper is None or self.paper.shape != (h, w):
                    self.paper = self.make_paper(h, w)
                ink = ink * (0.5 + 0.5 * self.paper)
            ink_col = self.char_pal[0] * 0.7
            comp = comp * (1 - ink[..., None]) + ink_col * ink[..., None]
        if self.paper is None or self.paper.shape != (h, w):
            self.paper = self.make_paper(h, w)
        p = st["paper"]
        comp = comp * ((1 - p) + p * (0.6 + 0.4 * self.paper[..., None]))
        # прозрачность персонажа (с контуром) — для вставки в сцену (scene.py); «дрожит» вместе с рисунком
        a = cv2.dilate(m.astype(np.float32), np.ones((3, 3), np.uint8), iterations=max(1, int(round(st["lw"]))))
        both = self.boil(np.dstack([np.clip(comp, 0, 1), cv2.GaussianBlur(a, (0, 0), 0.7)]).astype(np.float32), 0.5)
        out, self.alpha = both[..., :3], both[..., 3]
        return (out * 255 + 0.5).astype(np.uint8)


# ------------------------------------------------------------------ CLI

def sheet(paths, out, cols=4, width=1200):
    from PIL import Image, ImageDraw
    ims = [Image.open(p) for p in paths]
    tw = width // cols
    th = int(tw * ims[0].height / ims[0].width)
    rows = math.ceil(len(ims) / cols)
    s = Image.new("RGB", (cols * tw, rows * th), "white")
    for k, im in enumerate(ims):
        s.paste(im.convert("RGB").resize((tw, th)), ((k % cols) * tw, (k // cols) * th))
        ImageDraw.Draw(s).text(((k % cols) * tw + 4, (k // cols) * th + 2), str(k + 1), fill="yellow")
    s.save(out)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "styles":
        print("стили:", ", ".join(STYLES))
        for k, v in PALETTES.items():
            print(f"  {k}: персонаж {', '.join(v['char'])} | фон {', '.join(v['bg'])}")
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("-o", "--out", default="roto_out")
    ap.add_argument("--start", default="0")
    ap.add_argument("--dur", type=float, default=4)
    ap.add_argument("--fps", type=float, default=12, help="12 — «на двойках», 8 — дёрганее, 24 — плавно")
    ap.add_argument("--width", type=int, default=720)
    ap.add_argument("--crop", help="соотношение сторон: 9:16, 1:1, 4:5, 16:9")
    ap.add_argument("--style", default="poster", choices=list(STYLES))
    ap.add_argument("--palette", default="noir", help="имя (roto.py styles) или #цвета персонажа через запятую")
    ap.add_argument("--bg-palette", help="#цвета фона через запятую (по умолчанию — из --palette)")
    ap.add_argument("--no-subject", action="store_true", help="не отделять персонажа от фона")
    ap.add_argument("--seg", default="best", choices=["best", "fast", "human"],
                    help="отделение персонажа: best — чисто, ~6 с/кадр; fast — быстро, грубее")
    ap.add_argument("--keep-color", action="store_true")
    ap.add_argument("--tones", type=int)
    ap.add_argument("--line", type=float, default=1.0, help="толщина линии (множитель)")
    ap.add_argument("--preview", action="store_true", help="только 4 кадра и лист")
    ap.add_argument("--audio", action="store_true", help="взять звук из этого же куска видео")
    ap.add_argument("--alpha", action="store_true", help="ещё и персонаж с прозрачностью → out/alpha/*.png (для scene.py)")
    a = ap.parse_args()

    def colors(txt):
        c = [x.strip() for x in txt.split(",") if x.strip()]
        if len(c) < 2:
            fail(f"в палитре нужно минимум 2 цвета: {txt}")
        return c
    if a.palette in PALETTES:
        char_pal, bg_pal = PALETTES[a.palette]["char"], PALETTES[a.palette]["bg"]
    else:
        char_pal = colors(a.palette)
        bg_pal = char_pal
    if a.bg_palette:
        bg_pal = PALETTES[a.bg_palette]["bg"] if a.bg_palette in PALETTES else colors(a.bg_palette)
    start = parse_time(a.start)
    frames = read_frames(a.video, start, a.dur, a.fps, a.width, a.crop)
    if a.preview:
        frames = frames[np.linspace(0, len(frames) - 1, min(4, len(frames))).astype(int)]
    out = Path(a.out)
    fdir = out / "frames"
    if fdir.exists():
        shutil.rmtree(fdir)
    fdir.mkdir(parents=True)
    r = Roto(a.style, char_pal, bg_pal, a.keep_color, a.tones, a.line, subject=not a.no_subject, seg=a.seg)
    if a.preview:
        r.st["inertia"] = 0.0
    from PIL import Image
    paths = []
    adir = out / "alpha"
    if a.alpha:
        if adir.exists():
            shutil.rmtree(adir)
        adir.mkdir(parents=True)
    for k, fr in enumerate(frames):
        img = r.frame(fr)
        p = fdir / f"{k + 1:04d}.png"
        Image.fromarray(img).save(p)
        if a.alpha:
            al = (np.clip(r.alpha, 0, 1) * 255 + 0.5).astype(np.uint8)
            Image.fromarray(np.dstack([img, al]), "RGBA").save(adir / p.name)
        paths.append(p)
        print(f"\rкадр {k + 1}/{len(frames)}", end="", file=sys.stderr)
    print(file=sys.stderr)
    sheet(paths if len(paths) <= 16 else [paths[i] for i in np.linspace(0, len(paths) - 1, 16).astype(int)],
          out / "sheet.png")
    if a.preview:
        both = []
        for k, fr in enumerate(frames):  # было → стало
            both += [Image.fromarray(fr), Image.open(paths[k])]
        tmp = []
        for k, im in enumerate(both):
            q = out / f"_cmp{k}.png"
            im.save(q)
            tmp.append(q)
        sheet(tmp, out / "compare.png", cols=4, width=1600)
        for q in tmp:
            q.unlink()
        print(f"проба: {out / 'compare.png'} (слева видео, справа рисунок)")
        return
    mp4 = out / "roto.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(a.fps), "-i", str(fdir / "%04d.png")]
    if a.audio:
        cmd += ["-ss", str(start), "-t", str(a.dur), "-i", str(a.video), "-map", "0:v", "-map", "1:a?", "-c:a", "aac",
                "-shortest"]
    cmd += ["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-crf", "20", str(mp4)]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
    (out / "settings.json").write_text(json.dumps(vars(a), ensure_ascii=False, indent=1))
    print(f"{len(frames)} кадров → {mp4}\nлист: {out / 'sheet.png'}")


if __name__ == "__main__":
    main()
