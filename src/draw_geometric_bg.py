"""Draw a clean, ordered background: an eight-fold Islamic star lattice in fine gold on deep emerald,
a mihrab arch frame with double gold lines, and a glowing star rosette in the middle.
No AI model, no people, no text. Usage: python src/draw_geometric_bg.py OUT.png [seed]"""
import math
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SS = 2                     # supersampling for smooth lines
W, H = 1620, 2880          # 1.5 x the 1080x1920 video, so zoom and pan stay sharp
w, h = W * SS, H * SS
GOLD = (222, 184, 104)
PALE = (246, 226, 170)


def base():
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    top = np.array((6, 30, 33), np.float32)       # deep emerald
    bot = np.array((4, 12, 24), np.float32)       # midnight blue
    t = (yy / h)[..., None]
    img = top * (1 - t) + bot * t
    r = np.sqrt(((xx - w / 2) / w) ** 2 + ((yy - h * 0.47) / (h * 0.62)) ** 2)
    glow = np.clip(1 - r * 1.9, 0, 1) ** 2.2
    img += glow[..., None] * np.array((70, 56, 24), np.float32)
    vig = np.clip(1.08 - 0.75 * (((xx - w / 2) / (w * 0.6)) ** 2 + ((yy - h / 2) / (h * 0.62)) ** 2), 0.25, 1)
    img *= vig[..., None]
    return img


def star_outline(cx, cy, R, rot=0.0, depth=0.54):
    """Outline of an eight-pointed star: 16 corners, inner ones at depth x R."""
    ri = R * depth
    pts = []
    for k in range(16):
        r = R if k % 2 == 0 else ri
        ang = rot + k * math.pi / 8
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def star_lattice(d, a, width, color, color2):
    """Star-and-cross tiling: eight-pointed stars on a square grid, their points touching; the crosses form
    between them by themselves. A smaller star inside each one gives the double line of the old tile work."""
    for gy in range(-1, int(h / a) + 2):
        for gx in range(-1, int(w / a) + 2):
            cx, cy = w / 2 + (gx - int(w / a / 2)) * a, h / 2 + (gy - int(h / a / 2)) * a
            o = star_outline(cx, cy, a / 2)
            d.line(o + [o[0]], fill=color, width=width)
            i = star_outline(cx, cy, a * 0.36)
            d.line(i + [i[0]], fill=color2, width=max(1, width // 2))
            r = a * 0.07
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color2, width=max(1, width // 2))


def rosette(d, cx, cy, R, color, width):
    """A traditional sixteen-petal rosette around an eight-pointed star."""
    def ring(r, al, wd=width):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color + (al,), width=wd)
    ring(R, 230); ring(R * 0.955, 120, max(1, width // 2))
    n = 16
    for k in range(n):                               # petals: pointed arches standing on the inner ring
        a0 = 2 * math.pi * k / n - math.pi / 2
        a1 = a0 + 2 * math.pi / n
        base0 = (cx + R * 0.58 * math.cos(a0), cy + R * 0.58 * math.sin(a0))
        base1 = (cx + R * 0.58 * math.cos(a1), cy + R * 0.58 * math.sin(a1))
        tip = (cx + R * 0.9 * math.cos((a0 + a1) / 2), cy + R * 0.9 * math.sin((a0 + a1) / 2))
        mid0 = (cx + R * 0.78 * math.cos(a0 + 0.2 * (a1 - a0)), cy + R * 0.78 * math.sin(a0 + 0.2 * (a1 - a0)))
        mid1 = (cx + R * 0.78 * math.cos(a1 - 0.2 * (a1 - a0)), cy + R * 0.78 * math.sin(a1 - 0.2 * (a1 - a0)))
        d.line([base0, mid0, tip, mid1, base1], fill=color + (190,), width=width, joint="curve")
        bead = (cx + R * 0.93 * math.cos(a0), cy + R * 0.93 * math.sin(a0))
        rb = R * 0.012
        d.ellipse([bead[0] - rb, bead[1] - rb, bead[0] + rb, bead[1] + rb], fill=color + (220,))
    ring(R * 0.58, 200)
    s1 = star_outline(cx, cy, R * 0.52, -math.pi / 2)
    d.line(s1 + [s1[0]], fill=color + (230,), width=width)
    s2 = star_outline(cx, cy, R * 0.52, -math.pi / 2 + math.pi / 8)
    d.line(s2 + [s2[0]], fill=color + (140,), width=max(1, width // 2))
    ring(R * 0.2, 200)
    s3 = star_outline(cx, cy, R * 0.17, -math.pi / 2)
    d.line(s3 + [s3[0]], fill=color + (210,), width=max(1, width // 2))


def arch(d, m, color, width, apex=None):
    """A pointed (mihrab) arch from bottom to top, inset m from the edges, its tip at height apex."""
    x0, x1, yb = m, w - m, h - m
    apex = m + 60 * SS if apex is None else apex
    rad = (x1 - x0) * 0.78
    cxl = x0 + rad                                   # centre of the left arc (on the spring line)
    spring = apex + math.sqrt(rad ** 2 - (cxl - w / 2) ** 2)
    apex_ang = math.acos((w / 2 - cxl) / rad)
    pts = [(x0, yb), (x0, spring)]
    for i in range(1, 81):
        t = math.pi - (math.pi - apex_ang) * i / 80
        pts.append((cxl + rad * math.cos(t), spring - rad * math.sin(t)))
    for i in range(80, -1, -1):
        t = math.pi - (math.pi - apex_ang) * i / 80
        pts.append((w - (cxl + rad * math.cos(t)), spring - rad * math.sin(t)))
    pts += [(x1, yb), (x0, yb)]
    d.line(pts, fill=color, width=width, joint="curve")
    return pts


def main(out, seed=1):
    img = base()
    canvas = Image.fromarray(img.clip(0, 255).astype(np.uint8)).convert("RGBA")

    # the arch shape decides where the pattern is strong: rich outside (the spandrels), faint inside
    frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(frame)
    pts = arch(fd, 70 * SS, GOLD + (235,), 5 * SS, 110 * SS)
    inside = Image.new("L", (w, h), 0)
    ImageDraw.Draw(inside).polygon(pts, fill=255)
    inside_soft = np.asarray(inside.filter(ImageFilter.GaussianBlur(6 * SS)), np.float32) / 255

    pat = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    star_lattice(ImageDraw.Draw(pat), 240 * SS, 2 * SS, GOLD + (150,), GOLD + (90,))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((xx - w / 2) / (w * 0.55)) ** 2 + ((yy - h * 0.5) / (h * 0.42)) ** 2)
    fade_in = np.clip((r - 0.45) / 0.55, 0.0, 1) * 0.22     # inside: barely there, gone behind the words
    a = np.asarray(pat, np.float32)
    a[..., 3] *= inside_soft * fade_in + (1 - inside_soft) * 0.85
    canvas = Image.alpha_composite(canvas, Image.fromarray(a.astype(np.uint8)))

    # inside of the arch a touch darker, so the frame reads clearly
    dark = Image.new("RGBA", (w, h), (3, 14, 18, 0))
    dark.putalpha(inside.filter(ImageFilter.GaussianBlur(40 * SS)).point(lambda v: v * 90 // 255))
    canvas = Image.alpha_composite(canvas, dark)
    pts2 = arch(fd, 104 * SS, GOLD + (150,), 2 * SS, 156 * SS)
    # a band of small gold beads between the two arch lines
    band = arch(ImageDraw.Draw(Image.new("L", (8, 8))), 87 * SS, 0, 1, 133 * SS)
    seg = [(band[i], band[i + 1]) for i in range(len(band) - 2)]
    lens = [math.dist(p, q) for p, q in seg]
    step, acc, k = 34 * SS, 0.0, 0
    tot = sum(lens)
    while acc < tot:
        while k < len(lens) - 1 and acc > sum(lens[:k + 1]):
            k += 1
        p, q = seg[k]
        f = (acc - sum(lens[:k])) / max(lens[k], 1e-6)
        x, y = p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f
        rb = 3.2 * SS
        fd.ellipse([x - rb, y - rb, x + rb, y + rb], fill=GOLD + (170,))
        acc += step
    # small eight-pointed stars at the arch's feet and at its tip
    for (x, y) in ((70 * SS, h - 70 * SS), (w - 70 * SS, h - 70 * SS), (w / 2, 110 * SS)):
        st = star_outline(x, y, 30 * SS, -math.pi / 2, 0.45)
        fd.polygon(st, fill=PALE + (235,))
    glow_frame = frame.filter(ImageFilter.GaussianBlur(9 * SS))
    canvas = Image.alpha_composite(canvas, glow_frame)
    canvas = Image.alpha_composite(canvas, frame)

    # rosette: soft halo, then the fine lines
    ros = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rosette(ImageDraw.Draw(ros), w / 2, h * 0.5, 600 * SS, GOLD, 3 * SS)
    halo = ros.filter(ImageFilter.GaussianBlur(14 * SS))
    canvas = Image.alpha_composite(canvas, halo)
    canvas = Image.alpha_composite(canvas, ros)

    # a soft pool of light at the top of the arch
    yy2 = (yy - h * 0.13) / (h * 0.16)
    xx2 = (xx - w / 2) / (w * 0.35)
    beam = np.clip(1 - np.sqrt(xx2 ** 2 + yy2 ** 2), 0, 1) ** 2 * 60
    arr = np.asarray(canvas.convert("RGB"), np.float32) + beam[..., None] * np.array((1.0, 0.85, 0.5))
    final = Image.fromarray(arr.clip(0, 255).astype(np.uint8)).resize((W, H), Image.LANCZOS)
    final.save(out, optimize=True)
    print("saved", out, final.size)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1)
