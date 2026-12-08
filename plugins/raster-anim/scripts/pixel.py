#!/usr/bin/env python3
"""pixel — картинка, видео или кадры → пиксель-арт.

Пиксель-арт — это не «уменьшить и увеличить». Это:
  • маленькое разрешение (100–270 px по ширине) и целые «пиксели» при увеличении;
  • ограниченная палитра (8–16 цветов) со сдвигом оттенка в тенях (тени холоднее, свет теплее);
  • дизеринг шахматкой/Байером только в плавных переходах (небо, свет, градиенты);
  • чистые пятна: без одиночных случайных пикселей;
  • тёмный контур по силуэтам и самым резким краям.

  pixel.py photo.jpg -o out.png --res 200 --palette surgeon
  pixel.py scene_out/frames -o px_out --res 240 --palette swamp           папка кадров → mp4
  pixel.py video.mp4 -o px_out --start 0:10 --dur 4 --palette auto16      видео → mp4
  pixel.py palettes                                                        список палитр
  pixel.py ref.png --extract 16                                            палитра из картинки-референса

Палитра: имя, `auto12`/`auto16` (из самих кадров — одна на всё видео, без мерцания),
путь к картинке-референсу (цвета возьмутся из неё) или «#цвет,#цвет,…».
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

try:
    import cv2
except ImportError:
    sys.exit("pixel: нужен OpenCV — pip install opencv-contrib-python-headless")

PALETTES = {
    # тёмные ночные болота, фиолетово-серые сумерки
    "swamp": ["#07050a", "#141117", "#1f1a24", "#2d2932", "#3a3644", "#50404a", "#404f5c", "#5b5352", "#6d7074",
              "#76808b", "#8590ad", "#a9a2c6", "#d9c27a", "#f2e9b0"],
    # бирюзовый портрет с тёплыми бликами
    "surgeon": ["#0d1f27", "#112e38", "#183c54", "#523c44", "#165d6c", "#285764", "#69575c", "#238a84", "#1ca68b",
                "#45b0a7", "#67dda8", "#9fe0d3", "#e8eab2", "#f4fcf6", "#a8333a"],
    # монохром бирюза: ночь, луна, силуэты
    "moon": ["#050606", "#0b2a27", "#342f2d", "#0a4541", "#075752", "#196a65", "#01746c", "#358c87", "#00a99e",
             "#45ada8", "#3fdcd5", "#76ddd8", "#9feee9", "#d8fffb"],
    # тёплое кафе, лампы, дерево
    "cafe": ["#100804", "#2a110e", "#2b2a19", "#43271a", "#62391a", "#8a4e23", "#894d3d", "#a46043", "#bd7040",
             "#9c8c73", "#c19d62", "#cdb581", "#d4d59a", "#f3ecc8", "#5d1b1b", "#3c5a3a"],
    # аниме-портрет в листве: зелень, тёплая кожа, тёмные волосы
    "forest": ["#1d212d", "#223141", "#672752", "#2b4d54", "#6b4e59", "#406463", "#437050", "#5f9472", "#8fc479",
               "#a88281", "#d7ab99", "#c4d494", "#adaea4", "#f4e6c9", "#b8303e"],
    # универсальные
    "pico": ["#000000", "#1d2b53", "#7e2553", "#008751", "#ab5236", "#5f574f", "#c2c3c7", "#fff1e8", "#ff004d",
             "#ffa300", "#ffec27", "#00e436", "#29adff", "#83769c", "#ff77a8", "#ffccaa"],
    "gameboy": ["#0f380f", "#306230", "#8bac0f", "#9bbc0f"],
}

BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16 - 0.47
CHECKER = np.array([[0, 1], [1, 0]], np.float32) - 0.5


def fail(msg):
    sys.exit(f"pixel: {msg}")


def hexc(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def to_lab(rgb_u8):
    return cv2.cvtColor(rgb_u8.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)


def kmeans_palette(pixels_rgb, k, seed=1):
    """Палитра k цветов в пространстве Lab (ближе к восприятию), отсортирована по яркости."""
    lab = to_lab(pixels_rgb)
    cv2.setRNGSeed(seed)
    _, lbl, cen = cv2.kmeans(lab, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 60, 0.3), 3,
                             cv2.KMEANS_PP_CENTERS)
    rgb = cv2.cvtColor(np.clip(cen, 0, 255).astype(np.uint8).reshape(-1, 1, 3), cv2.COLOR_LAB2RGB).reshape(-1, 3)
    return rgb[np.argsort(cen[:, 0])]


def hue_shift(pal):
    """Классический приём: тёмные цвета — холоднее (к синему/фиолетовому), светлые — теплее."""
    lab = to_lab(pal)
    L = lab[:, 0] / 255
    lab[:, 1] += (L - 0.5) * 6        # a*: светлые чуть краснее
    lab[:, 2] += (L - 0.5) * 18       # b*: светлые желтее, тёмные синее
    return cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8).reshape(-1, 1, 3), cv2.COLOR_LAB2RGB).reshape(-1, 3)


def load_palette(spec, sample_frames=None):
    if spec in PALETTES:
        return np.array([hexc(c) for c in PALETTES[spec]], np.uint8)
    if spec.startswith("auto"):
        k = int(spec[4:] or 16)
        if not sample_frames:
            fail("auto-палитре нужны кадры")
        px = np.concatenate([f.reshape(-1, 3) for f in sample_frames])
        px = px[np.random.default_rng(0).choice(len(px), min(len(px), 60000), replace=False)]
        return hue_shift(kmeans_palette(px, k))
    if spec.startswith("#"):
        return np.array([hexc(c) for c in spec.split(",") if c.strip()], np.uint8)
    p = Path(spec)
    if p.exists():  # референс: цвета из картинки
        im = cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB)
        s = 200 / max(im.shape[:2])
        im = cv2.resize(im, (max(1, int(im.shape[1] * s)), max(1, int(im.shape[0] * s))), interpolation=cv2.INTER_AREA)
        return kmeans_palette(im.reshape(-1, 3), 16)
    fail(f"нет палитры {spec!r}: {', '.join(PALETTES)}, auto16, #цвета или путь к картинке")


class Pixelizer:
    def __init__(self, palette, res, dither=0.45, pattern="bayer", outline=0.5, clean=True, sat=1.1, contrast=1.05):
        self.pal = palette.astype(np.float32)
        self.pal_lab = to_lab(palette)
        self.res = res
        self.dither = dither
        self.pattern = BAYER4 if pattern == "bayer" else CHECKER
        self.outline = outline
        self.clean = clean
        self.sat, self.contrast = sat, contrast
        d = np.linalg.norm(self.pal_lab[:, None] - self.pal_lab[None], axis=2)
        np.fill_diagonal(d, 1e9)
        self.spread = float(np.median(d.min(1)))   # шаг между соседними цветами палитры
        self.dark = int(np.argmin(self.pal_lab[:, 0]))

    def prep(self, rgb):
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).astype(np.float32)
        hsv[..., 1] = np.clip(hsv[..., 1] * self.sat, 0, 255)
        x = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)
        x = 128 + (x - 128) * self.contrast
        return np.clip(x, 0, 255).astype(np.uint8)

    def quantize(self, small):
        h, w = small.shape[:2]
        lab = to_lab(small).reshape(h, w, 3)
        # дизеринг только там, где переход плавный (на резких краях — чистые пятна)
        gx = cv2.Sobel(lab[..., 0], cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(lab[..., 0], cv2.CV_32F, 0, 1, ksize=3)
        smooth = np.clip(1 - np.hypot(gx, gy) / 120, 0, 1)
        t = self.pattern
        thr = np.tile(t, (h // t.shape[0] + 1, w // t.shape[1] + 1))[:h, :w]
        lab_d = lab.copy()
        lab_d[..., 0] += thr * self.spread * 1.6 * self.dither * smooth
        flat = lab_d.reshape(-1, 3)
        idx = np.empty(len(flat), np.int32)
        for i in range(0, len(flat), 65536):
            chunk = flat[i:i + 65536]
            d = ((chunk[:, None, :] - self.pal_lab[None]) ** 2 * np.array([1.0, 1.4, 1.4])).sum(2)
            idx[i:i + 65536] = d.argmin(1)
        return idx.reshape(h, w), smooth

    def cleanup(self, idx, smooth):
        """Убрать одиночные пиксели (не трогая дизеринг в плавных местах)."""
        h, w = idx.shape
        pad = np.pad(idx, 1, mode="edge")
        neigh = np.stack([pad[1 + dy:1 + dy + h, 1 + dx:1 + dx + w] for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                          if dy or dx])
        same = (neigh == idx[None]).sum(0)
        lonely = (same == 0) & (smooth < 0.7)
        if lonely.any():
            ys, xs = np.nonzero(lonely)
            for y, x in zip(ys, xs):
                v, c = np.unique(neigh[:, y, x], return_counts=True)
                idx[y, x] = v[c.argmax()]
        return idx

    def outlines(self, idx, small_alpha=None):
        """Тёмный контур: по краю прозрачности (персонаж) и по самым сильным перепадам яркости."""
        L = self.pal_lab[idx][..., 0]
        h, w = idx.shape
        edge = np.zeros((h, w), bool)
        if small_alpha is not None:
            a = small_alpha > 127
            er = cv2.erode(a.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
            edge |= a & ~er
        else:
            up = np.pad(L, 1, mode="edge")
            # пиксель светлее соседа на большой шаг → сосед (тёмная сторона) становится контуром
            for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
                nb = up[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
                edge |= (nb - L) > 255 * 0.35 * (1.2 - self.outline)
        out = idx.copy()
        darker = np.argsort(self.pal_lab[:, 0])
        rank = np.empty_like(darker)
        rank[darker] = np.arange(len(darker))
        # контур — на 2 ступени темнее своего цвета (не чисто чёрный: выглядит мягче, как у художников)
        out[edge] = darker[np.maximum(rank[idx[edge]] - 2, 0)]
        return out

    def __call__(self, rgb, alpha=None):
        h, w = rgb.shape[:2]
        rh = max(8, int(round(self.res * h / w)))
        x = self.prep(rgb)
        # уменьшаем через медиану блоков: края остаются резкими, без «каши»
        small = cv2.resize(cv2.medianBlur(x, 3), (self.res, rh), interpolation=cv2.INTER_AREA)
        idx, smooth = self.quantize(small)
        if self.clean:
            idx = self.cleanup(idx, smooth)
        sa = cv2.resize(alpha, (self.res, rh), interpolation=cv2.INTER_AREA) if alpha is not None else None
        if self.outline > 0:
            idx = self.outlines(idx, sa)
        out = self.pal[idx].astype(np.uint8)
        return out, sa


def upscale(img, width):
    k = max(1, width // img.shape[1])
    return cv2.resize(img, (img.shape[1] * k, img.shape[0] * k), interpolation=cv2.INTER_NEAREST)


def read_input(src, start, dur, fps):
    p = Path(src)
    if p.is_dir():
        files = sorted(list(p.glob("*.png")) + list(p.glob("*.jpg")))
        if not files:
            fail(f"в папке {p} нет кадров")
        frames, alphas = [], []
        for f in files:
            im = cv2.imread(str(f), cv2.IMREAD_UNCHANGED)
            frames.append(cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2RGB))
            alphas.append(im[..., 3] if im.ndim == 3 and im.shape[2] == 4 else None)
        return frames, alphas, True
    if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        im = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
        if im is None:
            fail(f"не открывается {p}")
        if im.ndim == 2:
            im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
        a = im[..., 3] if im.shape[2] == 4 else None
        return [cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2RGB)], [a], False
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from roto import read_frames, parse_time
    fr = read_frames(str(p), parse_time(start), dur, fps, 960, None)
    return list(fr), [None] * len(fr), True


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "palettes":
        for k, v in PALETTES.items():
            print(f"{k} ({len(v)}): {' '.join(v)}")
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", help="картинка, видео или папка кадров (например scene_out/frames, toon_out/alpha)")
    ap.add_argument("-o", "--out", default="pixel_out")
    ap.add_argument("--res", type=int, default=200, help="ширина в «пикселях» (100 — крупно, 270 — детально)")
    ap.add_argument("--palette", default="auto16")
    ap.add_argument("--dither", type=float, default=0.45, help="0 — без дизеринга, 1 — сильный")
    ap.add_argument("--pattern", default="bayer", choices=["bayer", "checker"])
    ap.add_argument("--outline", type=float, default=0.5, help="0 — без контура, 1 — много контура")
    ap.add_argument("--no-clean", action="store_true", help="оставить одиночные пиксели")
    ap.add_argument("--sat", type=float, default=1.1)
    ap.add_argument("--contrast", type=float, default=1.05)
    ap.add_argument("--width", type=int, default=960, help="ширина итоговой картинки/видео (целое увеличение)")
    ap.add_argument("--start", default="0")
    ap.add_argument("--dur", type=float, default=4)
    ap.add_argument("--fps", type=float, default=12)
    ap.add_argument("--audio", help="звук для итогового mp4")
    ap.add_argument("--extract", type=int, help="только напечатать палитру из картинки (N цветов)")
    a = ap.parse_args()

    if a.extract:
        im = cv2.cvtColor(cv2.imread(a.src), cv2.COLOR_BGR2RGB)
        s = 200 / max(im.shape[:2])
        im = cv2.resize(im, (int(im.shape[1] * s), int(im.shape[0] * s)), interpolation=cv2.INTER_AREA)
        print(",".join("#%02x%02x%02x" % tuple(int(v) for v in c) for c in kmeans_palette(im.reshape(-1, 3), a.extract)))
        return
    frames, alphas, is_seq = read_input(a.src, a.start, a.dur, a.fps)
    sample = [cv2.resize(f, (a.res, max(8, a.res * f.shape[0] // f.shape[1])), interpolation=cv2.INTER_AREA)
              for f in frames[:: max(1, len(frames) // 8)]]
    pal = load_palette(a.palette, sample)
    px = Pixelizer(pal, a.res, a.dither, a.pattern, a.outline, not a.no_clean, a.sat, a.contrast)
    if not is_seq:
        img, sa = px(frames[0], alphas[0])
        big = upscale(img, a.width)
        if sa is not None:
            big = np.dstack([big, upscale((sa > 127).astype(np.uint8) * 255, a.width)])
            cv2.imwrite(a.out, cv2.cvtColor(big, cv2.COLOR_RGBA2BGRA))
        else:
            cv2.imwrite(a.out, cv2.cvtColor(big, cv2.COLOR_RGB2BGR))
        small = Path(a.out).with_name(Path(a.out).stem + "_1x.png")
        cv2.imwrite(str(small), cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
        print(f"{a.out} ({img.shape[1]}×{img.shape[0]} px, {len(pal)} цветов)\nв размере 1:1: {small}")
        return
    out = Path(a.out)
    fd = out / "frames"
    if fd.exists():
        shutil.rmtree(fd)
    fd.mkdir(parents=True)
    for k, (f, al) in enumerate(zip(frames, alphas)):
        img, _ = px(f, al)
        cv2.imwrite(str(fd / f"{k + 1:04d}.png"), cv2.cvtColor(upscale(img, a.width), cv2.COLOR_RGB2BGR))
        print(f"\rкадр {k + 1}/{len(frames)}", end="", file=sys.stderr)
    print(file=sys.stderr)
    mp4 = out / "pixel.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(a.fps), "-i", str(fd / "%04d.png")]
    if a.audio:
        cmd += ["-i", a.audio, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-shortest"]
    # без размытия пикселей: yuv444 и высокий битрейт
    cmd += ["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "14",
            "-tune", "animation", str(mp4)]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
    (out / "palette.json").write_text(json.dumps(["#%02x%02x%02x" % tuple(int(v) for v in c) for c in pal]))
    print(f"{len(frames)} кадров → {mp4}")


if __name__ == "__main__":
    main()
