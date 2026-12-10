"""Animated scroll/page: a closed scroll opens over the book background, the words are written on it
(right to left, line by line, following the voice), and it closes at the end of the slide."""
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

INK = (52, 30, 14)
ROD = (70, 42, 20)
ROD_HI = (150, 110, 55)


def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def _parchment(w, h, seed=3):
    rng = np.random.default_rng(seed)
    base = np.zeros((h, w, 3), np.float32)
    base[:] = (228, 206, 160)
    noise = rng.normal(0, 1, (h // 8 + 1, w // 8 + 1)).astype(np.float32)
    noise = np.array(Image.fromarray(((noise - noise.min()) / (np.ptp(noise) + 1e-6) * 255).astype(np.uint8))
                     .resize((w, h), Image.BICUBIC), np.float32) / 255.0
    base *= (0.90 + 0.14 * noise)[..., None]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ex = np.minimum(xx, w - 1 - xx) / (w * 0.5)
    ey = np.minimum(yy, h - 1 - yy) / (h * 0.5)
    edge = np.minimum(ex * 4, ey * 4).clip(0, 1)
    base *= (0.62 + 0.38 * edge)[..., None]          # darker, aged edges
    im = Image.fromarray(base.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle([14, 14, w - 15, h - 15], outline=(150, 110, 50), width=3)
    d.rectangle([26, 26, w - 27, h - 27], outline=(176, 138, 70), width=1)
    return im


def render_clip(base_img, lines, font, lh, color_hint, footer_lines, f_src, dur, audio, out, W, H, FPS, shape, wrap):
    """base_img: background with series/channel already drawn. lines: pre-wrapped text lines (logical order)."""
    margin_x = 120
    pw = W - 2 * margin_x
    n = len(lines)
    foot = []
    for line in footer_lines or []:
        foot += wrap(line, f_src, pw - 120)
    text_h = n * lh + (len(foot) * 62 + 40 if foot else 0)
    ph = int(min(text_h + 220, H - 520))
    cy = H // 2 + 20
    x0 = margin_x
    paper = _parchment(pw, ph)

    # ink layer: alpha mask + rows per line
    ink = Image.new("L", (pw, ph), 0)
    idr = ImageDraw.Draw(ink)
    top = (ph - text_h) // 2 + lh // 2
    spans = []  # (row0,row1,xmin,xmax,chars)
    for i, line in enumerate(lines):
        y = top + i * lh
        s = shape(line)
        idr.text((pw / 2, y), s, font=font, fill=255, anchor="mm")
        bb = idr.textbbox((pw / 2, y), s, font=font, anchor="mm")
        spans.append((int(max(y - lh // 2, 0)), int(min(y + lh // 2, ph)), int(max(bb[0] - 4, 0)), int(min(bb[2] + 4, pw)), max(len(line), 1)))
    y = top + (n - 1) * lh + lh // 2 + 40
    for sub in foot:
        s = shape(sub)
        idr.text((pw / 2, y), s, font=f_src, fill=255, anchor="mm")
        bb = idr.textbbox((pw / 2, y), s, font=f_src, anchor="mm")
        spans.append((int(max(y - 31, 0)), int(min(y + 31, ph)), int(max(bb[0] - 4, 0)), int(min(bb[2] + 4, pw)), max(len(sub), 1)))
        y += 62
    ink_a = np.array(ink, np.uint8)
    inkcol = np.zeros((ph, pw, 3), np.float32); inkcol[:] = INK

    t_open, t_close = 0.9, 0.8
    t_w0 = t_open + 0.15
    t_w1 = max(t_w0 + 1.0, dur - t_close - 0.6)
    total = sum(s[4] for s in spans)
    wins, acc = [], 0
    for s in spans:
        a = t_w0 + (t_w1 - t_w0) * acc / total
        acc += s[4]
        wins.append((a, t_w0 + (t_w1 - t_w0) * acc / total))

    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-i", audio, "-t", f"{dur:.2f}", "-af", "apad", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-shortest", out],
        stdin=subprocess.PIPE)
    nfr = int(round(dur * FPS))
    base_np = np.array(base_img.convert("RGB"))
    for fi in range(nfr):
        t = fi / FPS
        if t < t_open: p = _ease(t / t_open)
        elif t > dur - t_close: p = _ease((dur - t) / t_close)
        else: p = 1.0
        frame = Image.fromarray(base_np.copy())
        if p > 0.01:
            h = max(10, int(ph * p))
            y0 = cy - h // 2
            if p >= 0.999:
                pap = paper.copy()
                arr = np.array(pap, np.float32)
                for (r0, r1, xa, xb, ch), (ta, tb) in zip(spans, wins):
                    f = _ease((t - ta) / max(tb - ta, 1e-3))
                    if f <= 0: continue
                    cut = int(xb - f * (xb - xa))           # reveal from the right edge to the left
                    m = ink_a[r0:r1, cut:xb].astype(np.float32)[..., None] / 255.0
                    arr[r0:r1, cut:xb] = arr[r0:r1, cut:xb] * (1 - m) + inkcol[r0:r1, cut:xb] * m
                pap = Image.fromarray(arr.astype(np.uint8))
            else:
                pap = paper.resize((pw, h), Image.BILINEAR)
            sh = Image.new("RGBA", (pw + 80, pap.height + 80), (0, 0, 0, 0))
            ImageDraw.Draw(sh).rectangle([40, 50, pw + 40, pap.height + 50], fill=(0, 0, 0, 150))
            sh = sh.filter(ImageFilter.GaussianBlur(14))
            frame.paste(sh, (x0 - 40, y0 - 40), sh)
            frame.paste(pap, (x0, y0))
            d = ImageDraw.Draw(frame)
            for ry in (y0 - 14, y0 + pap.height - 6):       # scroll rods
                d.rounded_rectangle([x0 - 34, ry, x0 + pw + 34, ry + 22], radius=11, fill=ROD)
                d.rounded_rectangle([x0 - 28, ry + 3, x0 + pw + 28, ry + 8], radius=3, fill=ROD_HI)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
