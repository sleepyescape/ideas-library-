#!/usr/bin/env python3
"""Фото -> 3D (Apple FLiTo) через открытые демо на Hugging Face + превью-ролик.

python3 flito.py ФОТО [--out папка] [--seed 42] [--keep-bg] [--no-preview]

Своей видеокарты не нужно: картинка уходит в одно из демо (Spaces) с FLiTo.
Демо чужие, анонимная квота ZeroGPU маленькая, поэтому перебираем по очереди.
С токеном HF_TOKEN квота больше (если он задан в окружении).
Результат: model.ply (3D-гауссианы), model.spz (сжатые) или model.glb, preview.mp4.
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

# Порядок: сначала демо, отдающие гауссианы (ply/spz), потом GLB.
SPACES = [
    "townbox/FLiTo",
    "mianmian7/FLiTo",
    "javipercor/FLiTo-Studio",
    "mikeaskew4/FLiTo-direct",
]


def prepare(img: Path, tmp: Path) -> Path:
    """Квадрат 518x518 с полями: так ждёт модель, и большие фото не гоняем по сети."""
    from PIL import Image, ImageOps

    im = ImageOps.exif_transpose(Image.open(img)).convert("RGB")
    im.thumbnail((1024, 1024))
    side = max(im.size)
    sq = Image.new("RGB", (side, side), "white")
    sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    out = tmp / "input.png"
    sq.save(out)
    return out


def run_space(space: str, img: Path, seed: int, remove_bg: bool):
    from gradio_client import Client, handle_file

    kw = {"verbose": False}
    tok = os.environ.get("HF_TOKEN")
    if tok:
        kw["hf_token"] = tok
    c = Client(space, **kw)
    return c.predict(handle_file(str(img)), remove_bg, seed, api_name="/generate")


def read_ply(path: Path, limit=400_000):
    """Позиции, цвета и непрозрачность гауссиан из binary PLY."""
    import numpy as np

    with open(path, "rb") as f:
        props, n = [], 0
        while True:
            line = f.readline().decode("ascii", "replace").strip()
            if line.startswith("element vertex"):
                n = int(line.split()[-1])
            elif line.startswith("property"):
                props.append(line.split()[-1])
            elif line == "end_header":
                break
        data = np.fromfile(f, dtype="<f4", count=n * len(props)).reshape(n, len(props))
    col = {p: i for i, p in enumerate(props)}
    xyz = data[:, [col["x"], col["y"], col["z"]]]
    c0 = 0.28209479177387814
    rgb = np.clip(0.5 + c0 * data[:, [col["f_dc_0"], col["f_dc_1"], col["f_dc_2"]]], 0, 1)
    op = 1 / (1 + np.exp(-data[:, col["opacity"]])) if "opacity" in col else np.ones(n)
    keep = op > 0.2
    xyz, rgb, op = xyz[keep], rgb[keep], op[keep]
    if len(xyz) > limit:
        idx = np.random.default_rng(0).choice(len(xyz), limit, replace=False)
        xyz, rgb, op = xyz[idx], rgb[idx], op[idx]
    return xyz, rgb


def preview(ply: Path, out: Path, frames=72, size=640):
    """Простой поворотный ролик: точки с z-буфером (для проверки, не финальный рендер)."""
    import numpy as np
    from PIL import Image

    xyz, rgb = read_ply(ply)
    xyz = xyz - np.median(xyz, axis=0)
    # FLiTo отдаёт объект с осью Y вверх (как glTF); если перевёрнут — видно на превью.
    scale = 0.42 * size / np.percentile(np.abs(xyz), 99.5)
    tmp = Path(tempfile.mkdtemp())
    for k in range(frames):
        a = 2 * np.pi * k / frames
        ca, sa = np.cos(a), np.sin(a)
        x = ca * xyz[:, 0] + sa * xyz[:, 2]
        z = -sa * xyz[:, 0] + ca * xyz[:, 2]
        y = xyz[:, 1]
        u = (size / 2 + x * scale).astype(int)
        v = (size / 2 - y * scale).astype(int)
        ok = (u >= 1) & (u < size - 1) & (v >= 1) & (v < size - 1)
        u, v, zz, c = u[ok], v[ok], z[ok], rgb[ok]
        order = np.argsort(-zz)  # дальние первыми, ближние перезаписывают
        img = np.full((size, size, 3), 0.96)
        for du in (0, 1):
            for dv in (0, 1):
                img[v[order] + dv, u[order] + du] = c[order]
        Image.fromarray((img * 255).astype("uint8")).save(tmp / f"{k:03d}.png")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-framerate", "24", "-i", str(tmp / "%03d.png"),
         "-pix_fmt", "yuv420p", str(out)],
        check=True,
    )
    shutil.copy(tmp / "000.png", out.with_name("front.png"))
    shutil.copy(tmp / f"{frames // 4:03d}.png", out.with_name("side.png"))
    shutil.rmtree(tmp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--out", default="flito_out")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--keep-bg", action="store_true", help="не вырезать фон")
    ap.add_argument("--no-preview", action="store_true")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    img = prepare(Path(args.image), tmp)

    result, used = None, None
    for space in SPACES:
        try:
            print(f"-> {space}", file=sys.stderr)
            result, used = run_space(space, img, args.seed, not args.keep_bg), space
            break
        except Exception as e:  # квота, очередь, демо спит — пробуем следующее
            print(f"   не вышло: {str(e).splitlines()[0][:160]}", file=sys.stderr)
    if result is None:
        sys.exit("Все демо отказали (обычно кончилась анонимная квота ZeroGPU). "
                 "Подождать ~час или задать HF_TOKEN.")

    saved = []
    for item in result:
        if isinstance(item, str) and os.path.isfile(item):
            dst = out / ("model" + Path(item).suffix)
            shutil.copy(item, dst)
            saved.append(dst)
    print(f"демо: {used}")
    for s in saved:
        print(f"{s}  {s.stat().st_size / 1e6:.1f} МБ")
    ply = out / "model.ply"
    if not args.no_preview and ply.exists():
        preview(ply, out / "preview.mp4")
        print(out / "preview.mp4")


if __name__ == "__main__":
    main()
