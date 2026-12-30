# SPDX-License-Identifier: Apache-2.0
"""Makes the four title images in the form of drome-title.png: the icon's disc, then the name in
Palatino Linotype Bold, terracotta, with the D as a triangle pointing right, and a line under it.
The triangle and the line are taken from the existing image; the letters are set anew."""
import os
from PIL import Image, ImageDraw, ImageFont
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = Image.open("C:/Projects/drome-coord/drome-title.png").convert("RGBA")
OLD_DROMOS = Image.open("C:/Projects/dromos/dromos-title.png").convert("RGBA")
FONT = "C:/Windows/Fonts/palab.ttf"
COLOUR = (212, 89, 41)
K = 4                 # letters are drawn K times larger, then reduced
CAP = 97              # the height of a flat capital, rows 18 to 114
BASE = 115            # the row under the letters' feet
GAP = 27              # from one letter's last column to the next one's first
START = 190
H = 150


def font_for_cap():
    for size in range(200, 900):
        f = ImageFont.truetype(FONT, size)
        l, t, r, b = f.getbbox("R", anchor="ls")
        if b - t >= CAP * K:
            return f
    raise SystemExit("no size")


F = font_for_cap()


def glyph(ch):
    """The letter as an image H rows high, its ink starting at column 0."""
    w = 400 * K
    im = Image.new("L", (w, H * K), 0)
    ImageDraw.Draw(im).text((100 * K, BASE * K), ch, font=F, fill=255, anchor="ls")
    a = np.array(im)
    cols = np.where(a.max(axis=0) > 0)[0]
    im = im.crop((cols[0] // K * K, 0, (cols[-1] // K + 1) * K, H * K))
    return im.resize((im.width // K, H), Image.LANCZOS)


def triangle():
    return OLD.crop((START, 0, 257, 130)).split()[3]


def compose(icon, letters, out):
    parts = [triangle() if ch == "Δ" else glyph(ch) for ch in letters]
    x = START
    spans = []
    for p in parts:
        spans.append((x, p))
        x += p.width + GAP - 1
    end = spans[-1][0] + spans[-1][1].width - 1
    width = end + 5
    im = Image.new("RGBA", (width, H), (0, 0, 0, 0))
    im.alpha_composite(icon.resize((153, H), Image.LANCZOS), (0, 0))
    ink = Image.new("RGBA", (width, H), COLOUR + (0,))
    alpha = Image.new("L", (width, H), 0)
    for x, p in spans:
        alpha.paste(p, (x, 0))
    # The line under the name: the old one's column, repeated from the name's start to its end.
    column = OLD.crop((300, 130, 301, H)).split()[3]
    for x in range(START - 2, end + 4):
        alpha.paste(column, (x, 130))
    ink.putalpha(alpha)
    im.alpha_composite(ink)
    im.save(os.path.join(HERE, out))
    return [(x, x + p.width - 1) for x, p in spans], width


def letter_alone(ch, out):
    g = triangle() if ch == "Δ" else glyph(ch)
    a = np.array(g)
    rows = np.where(a.max(axis=1) > 0)[0]
    g = g.crop((0, rows[0], g.width, rows[-1] + 1))
    im = Image.new("RGBA", g.size, COLOUR + (0,))
    im.putalpha(g)
    im.save(os.path.join(HERE, out))
    return im.size


runner = OLD.crop((0, 0, 153, H))
owl = Image.open(os.path.join(HERE, "icon-owl.png")).convert("RGBA")
eye = Image.open(os.path.join(HERE, "icon-eye.png")).convert("RGBA")

print("drome   ", compose(runner, "ΔROME", "title-drome.png"))
print("dromos  ", compose(runner, "ΔROMOΣ", "title-dromos.png"))
print("academia", compose(owl, "ACAΔEMIA", "title-academia.png"))
print("android-phone", compose(eye, "ANDROID-PHONE", "title-android-phone.png"))
print("A", letter_alone("A", "sep-academia.png"), "A", letter_alone("A", "sep-android-phone.png"))

# One sheet to look at them together, on white and on a dark page; the old titles first.
names = ["title-drome.png", "title-dromos.png", "title-academia.png", "title-android-phone.png"]
tiles = [("old drome", OLD), ("old dromos", OLD_DROMOS)] + [(n, Image.open(os.path.join(HERE, n))) for n in names]
W = max(t.width for _, t in tiles) + 40
for bg, colour in (("white", (255, 255, 255, 255)), ("dark", (13, 17, 23, 255))):
    sheet = Image.new("RGBA", (W, len(tiles) * (H + 30) + 30), colour)
    for i, (_, t) in enumerate(tiles):
        sheet.alpha_composite(t, (20, 30 + i * (H + 30)))
    sheet.save(os.path.join(HERE, f"sheet-{bg}.png"))
