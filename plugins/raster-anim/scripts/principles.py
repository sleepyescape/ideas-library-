"""12 принципов анимации как код + упражнения с проверкой «луковой кожей».

Упражнения (как в школах анимации):
  ball   — прыгающий мяч: тайминг, спейсинг, дуги, сжатие/растяжение с сохранением объёма
  weight — три мяча разного веса: один и тот же отскок, разный тайминг (вес = тайминг)
  tail   — мяч с хвостом: захлёст и сквозное движение (хвост отстаёт и догоняет)
  jump   — мешок муки (персонаж без лица): подготовка → прыжок → приземление → отдача
Запуск: principles.py ball|weight|tail|jump|all -o out   → out/<имя>.mp4 и out/<имя>_onion.png
"""
import argparse
import os
import subprocess
import numpy as np
import cv2

W, H, FPS = 960, 540, 24
SS = 4
f32 = np.float32


# ---------------- принципы как функции
def ease_in_out(u, p=2.0):
    """Смягчение начала и конца: медленно → быстро → медленно (спейсинг сгущается у крайних поз)."""
    u = np.clip(u, 0, 1)
    return np.where(u < 0.5, 0.5 * (2 * u) ** p, 1 - 0.5 * (2 - 2 * u) ** p)


def ease_out(u, p=2.0):
    return 1 - (1 - np.clip(u, 0, 1)) ** p


def ease_in(u, p=2.0):
    return np.clip(u, 0, 1) ** p


def keys(t, K):
    """От позы к позе: K = [(время, значение, сглаживание)], сглаживание 'io'|'i'|'o'|'lin'|'hold'."""
    for (t0, v0, e), (t1, v1, _) in zip(K, K[1:]):
        if t0 <= t <= t1:
            u = (t - t0) / max(1e-6, t1 - t0)
            u = {"io": ease_in_out, "i": ease_in, "o": ease_out}.get(e, lambda x: x)(u) if e != "hold" else 0.0
            return v0 + (v1 - v0) * float(u)
    return K[-1][1] if t > K[-1][0] else K[0][1]


def squash_stretch(vx, vy, impact=0.0, k=0.0011, kmax=0.28):
    """Растяжение вдоль скорости, сжатие при ударе; площадь сохраняется: sx*sy = 1."""
    v = np.hypot(vx, vy)
    st = 1 + min(kmax, v * k)          # растяжение по направлению движения
    st = st * (1 - impact) + (1 - 0.45 * impact) * impact if impact > 0 else st
    ang = np.arctan2(vy, vx) if v > 1e-3 and impact == 0 else np.pi / 2
    return st, 1 / st, ang             # вдоль, поперёк, угол оси «вдоль»


class Spring:
    """Захлёст: точка тянется за целью пружиной с затуханием — отстаёт, перелетает, успокаивается."""

    def __init__(self, x, k=180.0, damp=11.0):
        self.x = np.array(x, f32); self.v = np.zeros_like(self.x); self.k, self.d = k, damp

    def step(self, target, dt):
        for _ in range(4):
            h = dt / 4
            a = self.k * (np.asarray(target, f32) - self.x) - self.d * self.v
            self.v += a * h; self.x += self.v * h
        return self.x.copy()


class Follow:
    """Захлёст «как рисуют аниматоры»: звено i повторяет угол корня с задержкой i*lag кадров.
    Даёт плавную волну без изломов (в отличие от физики верёвки на 24 к/с)."""

    def __init__(self, n=9, seg=11.0, lag=0.9, amp=1.0):
        self.n, self.seg, self.lag, self.amp = n, seg, lag, amp
        self.hist = []

    def step(self, root, ang):
        if self.hist:                                 # непрерывный угол (без скачка через ±pi)
            prev = self.hist[-1]
            ang = prev + (ang - prev + np.pi) % (2 * np.pi) - np.pi
        self.hist.append(ang)
        h = np.array(self.hist)
        P = [np.asarray(root, f32)]
        for i in range(1, self.n):
            d = i * self.lag
            j = len(h) - 1 - d
            j0 = int(np.clip(np.floor(j), 0, len(h) - 1)); j1 = min(len(h) - 1, j0 + 1)
            fr = np.clip(j - j0, 0, 1)
            a = h[j0] * (1 - fr) + h[j1] * fr
            a = h[-1] + (a - h[-1]) * self.amp
            P.append(P[-1] + self.seg * np.array([np.cos(a), np.sin(a)], f32))
        return np.array(P, f32)


class Chain:
    """Хвост/волосы/ткань: цепочка звеньев постоянной длины, каждое отстаёт от предыдущего (сквозное движение)."""

    def __init__(self, root, n=8, seg=14.0, stiff=0.0, grav=900.0, drag=0.9):
        self.P = np.array([root + np.array([-seg * i, 0.0]) for i in range(n)], f32)
        self.O = self.P.copy(); self.seg, self.g, self.drag, self.stiff = seg, grav, drag, stiff

    def step(self, root, dt, rest_dir=(-1, 0), sub=4):
        """Подшаги: на 24 к/с один шаг слишком груб — цепь ломается «крючками»."""
        r0 = self.P[0].copy()
        for k in range(1, sub + 1):
            self._step(r0 + (np.asarray(root, f32) - r0) * k / sub, dt / sub, rest_dir)
        return self.P.copy()

    def _step(self, root, dt, rest_dir):
        P, O = self.P, self.O
        vel = (P - O) * self.drag
        O[:] = P
        P += vel
        P[:, 1] += self.g * dt * dt
        P[0] = root
        rd = np.asarray(rest_dir, f32)
        for _ in range(6):
            for i in range(1, len(P)):
                if self.stiff > 0:    # упругость: тянется к «форме покоя»
                    P[i] += (P[i - 1] + rd * self.seg - P[i]) * self.stiff
                d = P[i] - P[i - 1]
                L = np.hypot(*d) + 1e-6
                P[i] = P[i - 1] + d / L * self.seg


# ---------------- рисование
def canvas(col=(0.95, 0.93, 0.88)):
    return np.full((H * SS, W * SS, 3), col, f32)


def ellipse(img, c, rx, ry, ang, col, line=(0.1, 0.09, 0.12), lw=2.5, alpha=1.0):
    c = (int(c[0] * SS), int(c[1] * SS))
    ax = (max(1, int(rx * SS)), max(1, int(ry * SS)))
    lay = img.copy()
    cv2.ellipse(lay, c, ax, np.degrees(ang), 0, 360, col, -1, cv2.LINE_AA)
    if line is not None:
        cv2.ellipse(lay, c, ax, np.degrees(ang), 0, 360, line, int(lw * SS), cv2.LINE_AA)
    img[:] = img * (1 - alpha) + lay * alpha


def polyline(img, P, col, lw, alpha=1.0):
    lay = img.copy()
    cv2.polylines(lay, [np.round(np.asarray(P) * SS).astype(np.int32)], False, col, max(1, int(lw * SS)), cv2.LINE_AA)
    img[:] = img * (1 - alpha) + lay * alpha


def taper(img, P, w0, w1, col):
    """Сужающаяся лента (хвост): полигон из нормалей."""
    P = np.asarray(P, f32)
    n = len(P)
    d = np.gradient(P, axis=0)
    nrm = np.stack([-d[:, 1], d[:, 0]], 1) / (np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-6)
    w = np.linspace(w0, w1, n)[:, None]
    Q = np.concatenate([P + nrm * w, (P - nrm * w)[::-1]])
    cv2.fillPoly(img, [np.round(Q * SS).astype(np.int32)], col, cv2.LINE_AA)
    cv2.polylines(img, [np.round(Q * SS).astype(np.int32)], True, (0.1, 0.09, 0.12), int(2 * SS), cv2.LINE_AA)


def ground(img, y):
    cv2.line(img, (0, int(y * SS)), (W * SS, int(y * SS)), (0.55, 0.5, 0.45), int(2 * SS), cv2.LINE_AA)


def down(img):
    return (np.clip(cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA), 0, 1) * 255).astype(np.uint8)


_FONT = {}


def label(img8, txt, y=14, x=20, size=22):
    """Подпись (кириллица — через PIL, cv2 её не рисует)."""
    from PIL import Image, ImageDraw, ImageFont
    if size not in _FONT:
        _FONT[size] = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
    im = Image.fromarray(img8)
    ImageDraw.Draw(im).text((x, y), txt, font=_FONT[size], fill=(40, 36, 44))
    img8[:] = np.asarray(im)


def write_video(frames, path):
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", path], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(f.tobytes())
    p.stdin.close(); p.wait()


# ---------------- упражнения
GY = 470          # линия земли


def ball_path(T=3.0, x0=90, x1=880, h0=330, R=34, bounce=0.62, g=2600.0):
    """Физика даёт правильный спейсинг сама: у вершины кадры густо, у земли — редко.
    Возвращает функцию t → (x, y, vx, vy, impact)."""
    # последовательность парабол: время полёта от высоты h: sqrt(2h/g)
    segs = []
    h = h0
    t = 0.0
    first = True
    while h > 3 and t < T:
        up = 0.0 if first else np.sqrt(2 * h / g)
        dn = np.sqrt(2 * h / g)
        segs.append((t, up, dn, h))
        t += up + dn + 2 / FPS     # 2 кадра на контакт с землёй (сжатие)
        h *= bounce ** 2 * 1.0
        first = False
    vx = (x1 - x0) / t

    def at(tt):
        x = x0 + vx * min(tt, t)
        for (ts, up, dn, hh) in segs:
            if tt < ts + up + dn:
                u = tt - ts
                vy0 = np.sqrt(2 * g * hh)
                if u < up:   # вверх
                    y = GY - R - (vy0 * u - 0.5 * g * u * u)
                    vy = -(vy0 - g * u)
                else:
                    uu = u - up
                    y = GY - R - (hh - 0.5 * g * uu * uu)
                    vy = g * uu
                return x, y, vx, vy, 0.0
            if tt < ts + up + dn + 2 / FPS:
                k = (tt - (ts + up + dn)) / (2 / FPS)
                return x, GY - R, vx, 0.0, float(np.sin(np.pi * (0.5 + 0.5 * k)) * min(1, hh / 120 + 0.25))
        return x, GY - R, 0.0, 0.0, 0.0
    return at, t


def draw_ball(img, x, y, vx, vy, impact, R, col, alpha=1.0, k=0.0011):
    if impact > 0:
        sq = 1 - 0.38 * impact
        ellipse(img, (x, GY - R * sq), R / sq, R * sq, 0, col, alpha=alpha)
    else:
        a, b, ang = squash_stretch(vx, vy, k=k)
        ellipse(img, (x, y), R * a, R * b, ang, col, alpha=alpha)


def ex_ball(out):
    R = 34
    at, T = ball_path()
    N = int((T + 0.6) * FPS)
    frames, onion = [], canvas()
    ground(onion, GY)
    for i in range(N):
        t = i / FPS
        x, y, vx, vy, imp = at(t)
        img = canvas(); ground(img, GY)
        draw_ball(img, x, y, vx, vy, imp, R, (0.85, 0.35, 0.25))
        f = down(img); label(f, "мяч: тайминг, спейсинг, дуга, сжатие/растяжение"); frames.append(f)
        if t <= T:
            draw_ball(onion, x, y, vx, vy, imp, R, (0.85, 0.35, 0.25), alpha=0.35)
    write_video(frames, f"{out}/ball.mp4")
    o = down(onion); label(o, "луковая кожа: кадры густо у вершин (замедление), редко у земли (скорость)")
    cv2.imwrite(f"{out}/ball_onion.png", cv2.cvtColor(o, cv2.COLOR_RGB2BGR))


def ex_weight(out):
    """Одинаковый путь, разный материал: шарик — лёгкий, упругий; мяч — средний; ядро — тяжёлое, почти не скачет."""
    specs = [("пинг-понг", 16, 0.78, 3600, (0.95, 0.8, 0.3), 0.0020, 150),
             ("мяч", 30, 0.6, 2600, (0.85, 0.35, 0.25), 0.0016, 310),
             ("ядро", 40, 0.18, 2600, (0.25, 0.25, 0.3), 0.0003, 470)]
    paths = []
    for name, R, b, g, col, k, xo in specs:
        at, T = ball_path(T=3.0, x0=xo - 60, x1=xo + 150, h0=300, R=R, bounce=b, g=g)
        paths.append((at, T, R, col, k, name, xo))
    N = int(3.6 * FPS)
    frames = []
    for i in range(N):
        t = i / FPS
        img = canvas(); ground(img, GY)
        for at, T, R, col, k, name, xo in paths:
            x, y, vx, vy, imp = at(t)
            draw_ball(img, x, y, vx, vy, imp * (0.15 if k < 0.001 else 1), R, col, k=k)
        f = down(img); label(f, "вес = тайминг: лёгкое скачет долго и тянется, тяжёлое падает и сразу замирает")
        for at, T, R, col, k, name, xo in paths:
            label(f, name, y=GY + 20, x=xo - 60, size=18)
        frames.append(f)
    write_video(frames, f"{out}/weight.mp4")
    cv2.imwrite(f"{out}/weight_onion.png", cv2.cvtColor(frames[30], cv2.COLOR_RGB2BGR))


def ex_tail(out):
    R = 30
    at, T = ball_path(h0=300, bounce=0.6)
    ch = Follow(n=10, seg=10, lag=0.8, amp=1.3)
    N = int((T + 0.8) * FPS)
    frames, onion = [], canvas()
    ground(onion, GY)
    for i in range(N):
        t = i / FPS
        x, y, vx, vy, imp = at(t)
        cy = GY - R * (1 - 0.38 * imp) if imp > 0 else y
        sp_ = np.hypot(vx, vy) + 1e-6
        back = np.array([-vx, -vy]) / sp_ if sp_ > 50 else np.array([-0.8, -0.6])
        back = 0.5 * back + 0.5 * np.array([-0.8, -0.6]); back /= np.hypot(*back)
        P = ch.step(np.array([x, cy]) + back * R * 0.85, np.arctan2(back[1], back[0]))
        img = canvas(); ground(img, GY)
        taper(img, P, 9, 2, (0.95, 0.75, 0.3))
        draw_ball(img, x, y, vx, vy, imp, R, (0.3, 0.55, 0.85))
        f = down(img); label(f, "захлёст: хвост отстаёт, перелетает и догоняет (на каждом отскоке)"); frames.append(f)
        if i % 3 == 0 and t <= T:
            lay = onion.copy(); taper(lay, P, 9, 2, (0.95, 0.75, 0.3)); draw_ball(lay, x, y, vx, vy, imp, R, (0.3, 0.55, 0.85))
            onion[:] = onion * 0.6 + lay * 0.4
    write_video(frames, f"{out}/tail.mp4")
    o = down(onion); label(o, "каждый 3-й кадр: кончик хвоста описывает дугу с запаздыванием")
    cv2.imwrite(f"{out}/tail_onion.png", cv2.cvtColor(o, cv2.COLOR_RGB2BGR))


def sack(img, x, base_y, h, w, lean, col, alpha=1.0, corners=None):
    """«Мешок муки» — классическое упражнение: тело без лица, вся игра — силуэтом. Объём сохраняется: h*w = const."""
    top = (x + lean, base_y - h)
    P = []
    for k in np.linspace(0, 2 * np.pi, 40, endpoint=False):
        u = (np.sin(k) + 1) / 2            # 0 — низ, 1 — верх
        rx = w / 2 * (1.0 - 0.25 * u ** 2)
        P.append((x + lean * u + np.cos(k) * rx * (1 if np.cos(k) > 0 else 1), base_y - h * u))
    P = np.array(P, f32)
    lay = img.copy()
    cv2.fillPoly(lay, [np.round(P * SS).astype(np.int32)], col, cv2.LINE_AA)
    cv2.polylines(lay, [np.round(P * SS).astype(np.int32)], True, (0.1, 0.09, 0.12), int(2.5 * SS), cv2.LINE_AA)
    # «уши» мешка — завязки, отстают (передаются снаружи)
    if corners is not None:
        for c in corners:
            taper(lay, c, 7, 3, col)
    img[:] = img * (1 - alpha) + lay * alpha
    return top


def ex_jump(out):
    """От позы к позе: стойка → подготовка (присед, наклон назад) → толчок (растяжение) → дуга полёта →
    приземление (сжатие сильнее подготовки) → отдача и успокоение."""
    V = 160 * 120                 # объём (площадь силуэта) — постоянен
    K_h = [(0.0, 160, "io"), (0.35, 160, "io"), (0.75, 105, "o"), (0.86, 215, "o"), (1.05, 180, "io"),
           (1.38, 195, "i"), (1.5, 92, "o"), (1.8, 175, "io"), (2.0, 152, "io"), (2.2, 160, "io"), (3.0, 160, "lin")]
    K_lean = [(0.0, 0, "io"), (0.35, 0, "io"), (0.75, -22, "o"), (0.86, 34, "o"), (1.2, 10, "io"),
              (1.5, -18, "o"), (1.8, 8, "io"), (2.2, 0, "io"), (3.0, 0, "lin")]
    x0, x1 = 230, 700
    t_off, t_land = 0.86, 1.5
    g = 2600.0
    Tf = t_land - t_off
    vy0 = g * Tf / 2
    sp = [Spring((x0 - 30, GY - 160), k=260, damp=12), Spring((x0 + 30, GY - 160), k=200, damp=10)]
    frames, onion = [], canvas()
    ground(onion, GY)
    N = int(3.0 * FPS)
    for i in range(N):
        t = i / FPS
        tq = np.floor(t * 12) / 12 if t < t_off or t > t_land + 0.4 else t   # подготовку и отдых — на двойках, полёт — на единицах
        h = keys(tq, K_h)
        w = V / h
        lean = keys(tq, K_lean)
        if t < t_off:
            x, by = x0, GY
        elif t < t_land:
            u = t - t_off
            x = x0 + (x1 - x0) * u / Tf
            by = GY - (vy0 * u - 0.5 * g * u * u)
        else:
            x, by = x1, GY
        tops = [np.array([x - w * 0.22 + lean, by - h]), np.array([x + w * 0.22 + lean, by - h])]
        ends = [s.step(tp + np.array([-14 + k * 28, -34]), 1 / FPS) for k, (s, tp) in enumerate(zip(sp, tops))]
        cor = [np.array([tops[k], (tops[k] + ends[k]) / 2 + np.array([0, -4]), ends[k]]) for k in range(2)]
        img = canvas(); ground(img, GY)
        # тень на земле: меньше и светлее, когда высоко
        hgt = GY - by
        ellipse(img, (x + lean * 0.3, GY + 2), w * 0.55 * (1 - hgt / 600), 7, 0, (0.75, 0.72, 0.66), line=None)
        sack(img, x, by, h, w, lean, (0.86, 0.78, 0.6), corners=cor)
        f = down(img); label(f, "прыжок: подготовка → толчок → дуга → приземление → отдача"); frames.append(f)
        if i % 2 == 0 and i <= int((t_land + 0.6) * FPS):
            sack(onion, x, by, h, w, lean, (0.86, 0.78, 0.6), alpha=0.25)
    write_video(frames, f"{out}/jump.mp4")
    o = down(onion); label(o, "каждый 2-й кадр: присед, растяжение на толчке, дуга, сильное сжатие на приземлении")
    cv2.imwrite(f"{out}/jump_onion.png", cv2.cvtColor(o, cv2.COLOR_RGB2BGR))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["ball", "weight", "tail", "jump", "all"])
    ap.add_argument("-o", "--out", default="principles_out")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for name, fn in (("ball", ex_ball), ("weight", ex_weight), ("tail", ex_tail), ("jump", ex_jump)):
        if a.what in (name, "all"):
            fn(a.out)
            print("готово:", name)
