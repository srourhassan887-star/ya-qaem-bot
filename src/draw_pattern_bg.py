"""Two more clean, ordered backgrounds (no AI model, no people, no text), unlike the mihrab-arch one:
  illumination : a Quran-page style frame (tazhib) on deep indigo: double gold border with a woven guilloche
                 band, corner fans, a faint ten-pointed star lattice and a large ten-pointed medallion.
  bands        : deep teal-blue with gold bands of six-pointed stars and hexagons at top and bottom, double
                 rules with beads, a calm middle and a twelve-petal medallion.
Usage: python src/draw_pattern_bg.py STYLE OUT.png"""
import math
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SS = 2
W, H = 1620, 2880
w, h = W * SS, H * SS
GOLD = (222, 184, 104)
PALE = (246, 226, 170)


def gradient(top, bot, glow_col, glow_y=0.5):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (yy / h)[..., None]
    img = np.array(top, np.float32) * (1 - t) + np.array(bot, np.float32) * t
    r = np.sqrt(((xx - w / 2) / w) ** 2 + ((yy - h * glow_y) / (h * 0.6)) ** 2)
    img += (np.clip(1 - r * 1.9, 0, 1) ** 2.2)[..., None] * np.array(glow_col, np.float32)
    vig = np.clip(1.08 - 0.75 * (((xx - w / 2) / (w * 0.6)) ** 2 + ((yy - h / 2) / (h * 0.62)) ** 2), 0.25, 1)
    return img * vig[..., None], xx, yy


def star(cx, cy, R, n, depth, rot=-math.pi / 2):
    return [(cx + (R if k % 2 == 0 else R * depth) * math.cos(rot + k * math.pi / n),
             cy + (R if k % 2 == 0 else R * depth) * math.sin(rot + k * math.pi / n)) for k in range(2 * n)]


def closed(d, pts, fill, width):
    d.line(pts + [pts[0]], fill=fill, width=width, joint="curve")


def ring(d, cx, cy, r, fill, width):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=fill, width=width)


def rosette(d, cx, cy, R, n, col, width):
    """n-fold rosette: rings, pointed petals, a star and a small inner star."""
    ring(d, cx, cy, R, col + (220,), width)
    ring(d, cx, cy, R * 0.95, col + (110,), max(1, width // 2))
    for k in range(n):
        a0 = 2 * math.pi * k / n - math.pi / 2
        a1 = a0 + 2 * math.pi / n
        p = lambda r, a: (cx + r * math.cos(a), cy + r * math.sin(a))
        d.line([p(R * 0.6, a0), p(R * 0.8, a0 + 0.22 * (a1 - a0)), p(R * 0.9, (a0 + a1) / 2),
                p(R * 0.8, a1 - 0.22 * (a1 - a0)), p(R * 0.6, a1)], fill=col + (185,), width=width, joint="curve")
        b = p(R * 0.925, a0)
        rb = R * 0.013
        d.ellipse([b[0] - rb, b[1] - rb, b[0] + rb, b[1] + rb], fill=col + (220,))
    ring(d, cx, cy, R * 0.6, col + (200,), width)
    closed(d, star(cx, cy, R * 0.55, n, 0.62), col + (225,), width)
    closed(d, star(cx, cy, R * 0.55, n, 0.62, -math.pi / 2 + math.pi / n), col + (120,), max(1, width // 2))
    ring(d, cx, cy, R * 0.22, col + (200,), width)
    closed(d, star(cx, cy, R * 0.19, n, 0.5), col + (210,), max(1, width // 2))


def beads_on_rect(d, x0, y0, x1, y1, step, rb, col):
    for x in np.arange(x0, x1 + 1, step):
        for y in (y0, y1):
            d.ellipse([x - rb, y - rb, x + rb, y + rb], fill=col)
    for y in np.arange(y0 + step, y1, step):
        for x in (x0, x1):
            d.ellipse([x - rb, y - rb, x + rb, y + rb], fill=col)


def guilloche(d, x0, y0, x1, y1, amp, period, col, width):
    """Two waves woven along each side of a rectangle, small circles where they cross."""
    def side(p, q):
        L = math.dist(p, q)
        ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        nx, ny = -uy, ux
        n = max(2, int(round(L / period)))
        per = L / n
        for sgn in (1, -1):
            pts = []
            for i in range(int(L / (4 * SS)) + 1):
                s = i * 4 * SS
                o = sgn * amp * math.sin(2 * math.pi * s / per)
                pts.append((p[0] + ux * s + nx * o, p[1] + uy * s + ny * o))
            d.line(pts, fill=col + (200,), width=width, joint="curve")
        for i in range(n + 1):
            s = i * per
            cx, cy = p[0] + ux * s, p[1] + uy * s
            rr = amp * 0.32
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col + (210,), width=max(1, width // 2))
            if i < n:
                mx, my = p[0] + ux * (s + per / 2), p[1] + uy * (s + per / 2)
                closed(d, star(mx, my, amp * 0.42, 4, 0.45, 0), col + (200,), max(1, width // 2))
    side((x0, y0), (x1, y0)); side((x0, y1), (x1, y1)); side((x0, y0), (x0, y1)); side((x1, y0), (x1, y1))


def finish(canvas, out):
    canvas.convert("RGB").resize((W, H), Image.LANCZOS).save(out, optimize=True)
    print("saved", out)


def illumination(out):
    img, xx, yy = gradient((12, 18, 48), (4, 6, 20), (58, 46, 22))
    canvas = Image.fromarray(img.clip(0, 255).astype(np.uint8)).convert("RGBA")
    m1, m2, m3 = 64 * SS, 96 * SS, 196 * SS          # outer line, inner line of the band, inner field

    # faint ten-pointed star lattice in the field, gone behind the words
    pat = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pat)
    a = 220 * SS
    for gy in range(-1, int(h / a) + 2):
        for gx in range(-1, int(w / a) + 2):
            cx = w / 2 + (gx - int(w / a / 2)) * a + (a / 2 if gy % 2 else 0)
            cy = h / 2 + (gy - int(h / a / 2)) * a * 0.866
            closed(pd, star(cx, cy, a * 0.46, 10, 0.72), GOLD + (150,), 2 * SS)
            ring(pd, cx, cy, a * 0.2, GOLD + (90,), SS)
    r = np.sqrt(((xx - w / 2) / (w * 0.5)) ** 2 + ((yy - h * 0.5) / (h * 0.40)) ** 2)
    pa = np.asarray(pat, np.float32)
    pa[..., 3] *= np.clip((r - 0.55) / 0.6, 0, 1) * 0.55
    canvas = Image.alpha_composite(canvas, Image.fromarray(pa.astype(np.uint8)))

    frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(frame)
    fd.rectangle([m1, m1, w - m1, h - m1], outline=GOLD + (235,), width=5 * SS)
    fd.rectangle([m3, m3, w - m3, h - m3], outline=GOLD + (235,), width=4 * SS)
    fd.rectangle([m3 + 14 * SS, m3 + 14 * SS, w - m3 - 14 * SS, h - m3 - 14 * SS], outline=GOLD + (120,), width=SS)
    beads_on_rect(fd, m2 - 14 * SS, m2 - 14 * SS, w - m2 + 14 * SS, h - m2 + 14 * SS, 30 * SS, 2.6 * SS, GOLD + (170,))
    mid = (m2 + m3) / 2 + 6 * SS
    guilloche(fd, mid, mid, w - mid, h - mid, 34 * SS, 120 * SS, GOLD, 2 * SS)
    # corner fans inside the field
    for (cx, cy, a0) in ((m3, m3, 0), (w - m3, m3, 90), (w - m3, h - m3, 180), (m3, h - m3, 270)):
        for k, rr in enumerate((150, 210, 270)):
            fd.arc([cx - rr * SS, cy - rr * SS, cx + rr * SS, cy + rr * SS], a0, a0 + 90,
                   fill=GOLD + (200 - 40 * k,), width=(3 - k // 2) * SS)
        for j in range(7):
            ang = math.radians(a0 + 7.5 + j * 12.5)
            p0 = (cx + 150 * SS * math.cos(ang), cy + 150 * SS * math.sin(ang))
            p1 = (cx + 210 * SS * math.cos(ang), cy + 210 * SS * math.sin(ang))
            fd.line([p0, p1], fill=GOLD + (150,), width=SS)
            tip = (cx + 240 * SS * math.cos(ang), cy + 240 * SS * math.sin(ang))
            rb = 5 * SS
            fd.ellipse([tip[0] - rb, tip[1] - rb, tip[0] + rb, tip[1] + rb], fill=GOLD + (170,))
        fd.polygon(star(cx + (1 if a0 in (0, 270) else -1) * 70 * SS, cy + (1 if a0 in (0, 90) else -1) * 70 * SS,
                        30 * SS, 8, 0.45), fill=PALE + (230,))
    # small stars at the middle of each side of the band
    for (x, y) in ((w / 2, mid), (w / 2, h - mid), (mid, h / 2), (w - mid, h / 2)):
        fd.polygon(star(x, y, 26 * SS, 10, 0.5), fill=PALE + (235,))
    canvas = Image.alpha_composite(canvas, frame.filter(ImageFilter.GaussianBlur(8 * SS)))
    canvas = Image.alpha_composite(canvas, frame)

    # the field a touch darker, then the ten-pointed medallion
    dark = Image.new("RGBA", (w, h), (4, 6, 20, 0))
    msk = Image.new("L", (w, h), 0)
    ImageDraw.Draw(msk).rectangle([m3, m3, w - m3, h - m3], fill=80)
    dark.putalpha(msk.filter(ImageFilter.GaussianBlur(50 * SS)))
    canvas = Image.alpha_composite(canvas, dark)
    ros = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ros)
    rosette(rd, w / 2, h * 0.5, 610 * SS, 10, GOLD, 3 * SS)
    for k in range(20):                               # a ring of small circles round the medallion
        ang = 2 * math.pi * k / 20
        cx, cy = w / 2 + 680 * SS * math.cos(ang), h * 0.5 + 680 * SS * math.sin(ang)
        ring(rd, cx, cy, 26 * SS, GOLD + (150,), 2 * SS)
    canvas = Image.alpha_composite(canvas, ros.filter(ImageFilter.GaussianBlur(14 * SS)))
    canvas = Image.alpha_composite(canvas, ros)
    finish(canvas, out)


def hex_band(d, y0, y1, col):
    """Six-pointed stars with hexagons between them, filling a horizontal band."""
    a = 150 * SS
    rows = int((y1 - y0) / (a * 0.866)) + 2
    for gy in range(rows):
        cy = y0 + a * 0.433 + gy * a * 0.866
        for gx in range(-1, int(w / a) + 2):
            cx = gx * a + (a / 2 if gy % 2 else 0)
            closed(d, star(cx, cy, a * 0.5, 6, 0.58, 0), col + (200,), 2 * SS)
            hexa = [(cx + a * 0.25 * math.cos(math.pi / 3 * k), cy + a * 0.25 * math.sin(math.pi / 3 * k)) for k in range(6)]
            closed(d, hexa, col + (130,), SS)
            rb = 4 * SS
            d.ellipse([cx - rb, cy - rb, cx + rb, cy + rb], fill=col + (200,))


def bands(out):
    img, xx, yy = gradient((6, 34, 48), (2, 9, 16), (52, 44, 22))
    canvas = Image.fromarray(img.clip(0, 255).astype(np.uint8)).convert("RGBA")
    top0, top1 = 70 * SS, 470 * SS
    bot0, bot1 = h - 470 * SS, h - 70 * SS
    pat = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pat)
    hex_band(pd, top0, top1, GOLD)
    hex_band(pd, bot0, bot1, GOLD)
    clip = Image.new("L", (w, h), 0)
    cd = ImageDraw.Draw(clip)
    cd.rectangle([0, top0, w, top1], fill=255)
    cd.rectangle([0, bot0, w, bot1], fill=255)
    pat.putalpha(Image.fromarray(np.minimum(np.asarray(pat.split()[3]), np.asarray(clip))))
    canvas = Image.alpha_composite(canvas, pat)

    # very faint diamond grid in the middle field, fading out behind the words
    grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    s = 160 * SS
    for k in range(-int(h / s) - 2, int((w + h) / s) + 2):
        gd.line([(k * s, 0), (k * s + h, h)], fill=GOLD + (60,), width=SS)
        gd.line([(k * s, 0), (k * s - h, h)], fill=GOLD + (60,), width=SS)
    r = np.sqrt(((xx - w / 2) / (w * 0.5)) ** 2 + ((yy - h * 0.5) / (h * 0.36)) ** 2)
    ga = np.asarray(grid, np.float32)
    inside = ((yy > top1) & (yy < bot0)).astype(np.float32)
    ga[..., 3] *= np.clip((r - 0.5) / 0.6, 0, 1) * inside
    canvas = Image.alpha_composite(canvas, Image.fromarray(ga.astype(np.uint8)))

    frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(frame)
    for y in (top1, bot0):                            # double rules with a line of beads between
        off = 1 if y == top1 else -1
        fd.line([(60 * SS, y), (w - 60 * SS, y)], fill=GOLD + (235,), width=4 * SS)
        fd.line([(60 * SS, y + off * 44 * SS), (w - 60 * SS, y + off * 44 * SS)], fill=GOLD + (170,), width=2 * SS)
        for x in np.arange(80 * SS, w - 70 * SS, 32 * SS):
            rb = 3 * SS
            fd.ellipse([x - rb, y + off * 22 * SS - rb, x + rb, y + off * 22 * SS + rb], fill=GOLD + (170,))
        fd.polygon(star(w / 2, y + off * 22 * SS, 34 * SS, 6, 0.5, 0), fill=PALE + (240,))
    for y in (top0, bot1):
        fd.line([(60 * SS, y), (w - 60 * SS, y)], fill=GOLD + (200,), width=3 * SS)
    fd.line([(60 * SS, top0), (60 * SS, bot1)], fill=GOLD + (150,), width=2 * SS)
    fd.line([(w - 60 * SS, top0), (w - 60 * SS, bot1)], fill=GOLD + (150,), width=2 * SS)
    canvas = Image.alpha_composite(canvas, frame.filter(ImageFilter.GaussianBlur(8 * SS)))
    canvas = Image.alpha_composite(canvas, frame)

    ros = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ros)
    rosette(rd, w / 2, h * 0.5, 560 * SS, 12, GOLD, 3 * SS)
    closed(rd, star(w / 2, h * 0.5, 720 * SS, 12, 0.9), GOLD + (90,), 2 * SS)
    canvas = Image.alpha_composite(canvas, ros.filter(ImageFilter.GaussianBlur(14 * SS)))
    canvas = Image.alpha_composite(canvas, ros)
    finish(canvas, out)


if __name__ == "__main__":
    {"illumination": illumination, "bands": bands}[sys.argv[1]](sys.argv[2])
