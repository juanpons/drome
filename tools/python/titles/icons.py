# SPDX-License-Identifier: Apache-2.0
"""Draws the owl (academia) and the eye (android-phone) on a disc in the colours of drome's runner.
Writes icon-owl.png and icon-eye.png (600 px) beside this file."""
import math, os, random
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
S = 2400                      # drawn large, then reduced
C = S / 2
TERRA = (212, 92, 42, 255)
BLACK = (26, 22, 20, 255)
CREAM = (236, 214, 176, 255)


def circle(d, cx, cy, r, fill=None, outline=None, width=1):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill, outline=outline, width=width)


def disc():
    """The rim, the black band with two fine lines, and the terracotta field."""
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    R = C - 4
    circle(d, C, C, R, fill=TERRA)
    circle(d, C, C, R * 0.955, fill=BLACK)
    circle(d, C, C, R * 0.895, outline=CREAM, width=7)
    circle(d, C, C, R * 0.845, outline=CREAM, width=7)
    circle(d, C, C, R * 0.78, fill=TERRA)
    return im, d, R * 0.78


def leaf(d, x, y, length, angle, fill=BLACK):
    """An olive leaf: a narrow pointed oval from (x, y) along `angle` (degrees)."""
    a = math.radians(angle)
    w = length * 0.2
    pts = []
    for i in range(0, 21):
        t = i / 20
        pts.append((t * length, math.sin(math.pi * t) * w))
    for i in range(20, -1, -1):
        t = i / 20
        pts.append((t * length, -math.sin(math.pi * t) * w))
    rot = [(x + px * math.cos(a) - py * math.sin(a), y + px * math.sin(a) + py * math.cos(a)) for px, py in pts]
    d.polygon(rot, fill=fill)


def owl():
    im, d, field = disc()
    cx = C
    # The branch it stands on, with leaves.
    by = C + field * 0.60
    d.line((cx - field * 0.80, by + 26, cx + field * 0.80, by - 18), fill=BLACK, width=34)
    for x, ang in ((-0.66, -150), (-0.52, 150), (-0.36, -140), (0.38, -40), (0.54, 35), (0.68, -35)):
        px = cx + field * x
        py = by + 26 - (x + 0.8) / 1.6 * 44
        leaf(d, px, py, field * 0.26, ang)
    # The body: an egg, a little lower than the head.
    bw, bh = field * 0.40, field * 0.50
    d.ellipse((cx - bw, C - field * 0.18, cx + bw, C - field * 0.18 + 2 * bh * 0.82), fill=BLACK)
    # The tail, behind the branch.
    d.polygon([(cx - bw * 0.35, by - 30), (cx + bw * 0.35, by - 30), (cx + bw * 0.18, by + field * 0.20), (cx - bw * 0.18, by + field * 0.20)], fill=BLACK)
    # The head: wide and round, as the little owl's.
    hy = C - field * 0.34
    hw, hh = field * 0.50, field * 0.40
    d.ellipse((cx - hw, hy - hh, cx + hw, hy + hh), fill=BLACK)
    # Lines cut through the black: drawn on a layer of their own and kept only over the figure.
    figure = im.copy()
    px = figure.split()
    dark = Image.eval(px[0], lambda v: 255 if v < 60 else 0)
    inner = Image.new("L", (S, S), 0)
    ImageDraw.Draw(inner).ellipse((C - field, C - field, C + field, C + field), fill=255)
    from PIL import ImageChops
    mask = ImageChops.multiply(dark, inner)
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    base_d = d
    d = ImageDraw.Draw(layer)
    # The brow lines and the beak.
    d.arc((cx - hw * 0.92, hy - hh * 0.98, cx - 6, hy + hh * 0.50), 195, 318, fill=CREAM, width=9)
    d.arc((cx + 6, hy - hh * 0.98, cx + hw * 0.92, hy + hh * 0.50), 222, 345, fill=CREAM, width=9)
    # The breast's feathers: rows of short strokes, as lines cut through the black.
    top = hy + hh * 0.98
    for row in range(5):
        y = top + row * field * 0.092
        half = bw * (0.50 - 0.06 * abs(row - 1.5))
        n = 5 - (row % 2)
        for i in range(n):
            x = cx - half + (2 * half) * (i / (n - 1) if n > 1 else 0.5)
            d.arc((x - 26, y - 30, x + 26, y + 30), 20, 160, fill=CREAM, width=8)
    # The wings: one line down each side.
    d.arc((cx - bw * 1.02, C - field * 0.20, cx - bw * 0.10, by + 30), 100, 250, fill=CREAM, width=9)
    d.arc((cx + bw * 0.10, C - field * 0.20, cx + bw * 1.02, by + 30), 290, 80, fill=CREAM, width=9)
    im.paste(layer, (0, 0), ImageChops.multiply(layer.split()[3], mask))
    d = base_d
    # The eyes: large, the field's colour, ringed.
    er = field * 0.185
    for sx in (-1, 1):
        ex = cx + sx * field * 0.225
        circle(d, ex, hy, er, fill=CREAM)
        circle(d, ex, hy, er * 0.84, fill=TERRA)
        circle(d, ex, hy, er * 0.46, fill=BLACK)
        circle(d, ex - er * 0.14, hy - er * 0.16, er * 0.11, fill=CREAM)
    d.polygon([(cx - er * 0.26, hy + er * 0.42), (cx + er * 0.26, hy + er * 0.42), (cx, hy + er * 1.25)], fill=CREAM)
    # The feet on the branch.
    for sx in (-1, 1):
        fx = cx + sx * bw * 0.34
        for dx in (-22, 0, 22):
            d.line((fx + dx, by - 26, fx + dx * 1.5, by + 22), fill=CREAM, width=9)
    return im


def eye():
    im, d, field = disc()
    # android-phone's mark (its launcher's path, 24 units wide): an almond, an iris, a pupil.
    k = field * 1.62 / 22.0
    ox, oy = C - 12 * k, C - 12 * k

    def bez(p0, p1, p2, p3, n=60):
        out = []
        for i in range(n + 1):
            t = i / n
            u = 1 - t
            out.append((ox + k * (u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]),
                        oy + k * (u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1])))
        return out

    pts = []
    pts += bez((12, 6), (6.5, 6), (2.7, 9.6), (1, 12))
    pts += bez((1, 12), (2.7, 14.4), (6.5, 18), (12, 18))
    pts += bez((12, 18), (17.5, 18), (21.3, 14.4), (23, 12))
    pts += bez((23, 12), (21.3, 9.6), (17.5, 6), (12, 6))
    d.polygon(pts, fill=BLACK)
    circle(d, C, C, 4.0 * k, fill=CREAM)
    circle(d, C, C, 3.45 * k, fill=TERRA)
    circle(d, C, C, 1.8 * k, fill=BLACK)
    circle(d, C - 0.55 * k, C - 0.6 * k, 0.36 * k, fill=CREAM)
    return im


def grain(im):
    """A little unevenness, as fired clay has, so the flat colours sit beside the runner's."""
    random.seed(7)
    small = Image.new("L", (S // 16, S // 16))
    small.putdata([random.randint(112, 144) for _ in range((S // 16) ** 2)])
    tex = small.resize((S, S), Image.BICUBIC).filter(ImageFilter.GaussianBlur(6))
    r, g, b, a = im.split()
    rgb = Image.merge("RGB", (r, g, b))
    lit = Image.merge("RGB", [Image.eval(tex, lambda v: v)] * 3)
    out = Image.blend(rgb, Image.composite(Image.new("RGB", (S, S), (255, 255, 255)), Image.new("RGB", (S, S), (0, 0, 0)), tex), 0.045)
    out.putalpha(a)
    return out


for name, fn in (("owl", owl), ("eye", eye)):
    grain(fn()).resize((600, 600), Image.LANCZOS).save(os.path.join(HERE, f"icon-{name}.png"))
    print("wrote", name)
