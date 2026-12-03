"""post.py — «плёночная» доводка рендера: зерно, виньетка, лёгкая хроматическая аберрация.

    python post.py in.png out.jpg [--grain 0.035] [--vignette 0.25] [--ca 1.0]

Зерно — по яркости, мельче в светах (как у плёнки), поэтому картинка не выглядит
«пластиковой» и не похожа на генерацию. Значения по умолчанию подобраны для 1920×1080.
"""
import argparse

import numpy as np
from PIL import Image, ImageFilter

ap = argparse.ArgumentParser()
ap.add_argument('src')
ap.add_argument('dst')
ap.add_argument('--grain', type=float, default=0.035)
ap.add_argument('--vignette', type=float, default=0.25)
ap.add_argument('--ca', type=float, default=1.0, help='сдвиг красного/синего в пикселях на краю кадра')
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()

im = Image.open(a.src).convert('RGB')
x = np.asarray(im).astype(np.float32) / 255.0
h, w, _ = x.shape

# хроматическая аберрация: радиально масштабируем R и B каналы на доли процента
if a.ca:
    def scale_channel(c, k):
        ch = Image.fromarray((c * 255).astype(np.uint8))
        nw, nh = int(w * k), int(h * k)
        ch = ch.resize((nw, nh), Image.BICUBIC)
        left, top = (nw - w) // 2, (nh - h) // 2
        return np.asarray(ch.crop((left, top, left + w, top + h))).astype(np.float32) / 255.0
    # все масштабы ≥ 1, чтобы по краю кадра не появлялась цветная кайма
    k = 1 + a.ca * 2 / w
    x[..., 0] = scale_channel(x[..., 0], k * k)
    x[..., 1] = scale_channel(x[..., 1], k)

# виньетка
yy, xx = np.mgrid[0:h, 0:w]
r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / np.sqrt(2)
x *= (1 - a.vignette * np.clip(r, 0, 1) ** 2.2)[..., None]

# зерно: гауссов шум чуть размытый (1 px), сильнее в тенях и полутонах
rng = np.random.default_rng(a.seed)
n = rng.normal(0, 1, (h, w)).astype(np.float32)
n = np.asarray(Image.fromarray(((n * 40) + 128).clip(0, 255).astype(np.uint8)).filter(
    ImageFilter.GaussianBlur(0.6))).astype(np.float32)
n = (n - 128) / 40
lum = x.mean(axis=2, keepdims=True)
x += a.grain * n[..., None] * (1.2 - lum)

Image.fromarray((x.clip(0, 1) * 255).astype(np.uint8)).save(a.dst, quality=92)
