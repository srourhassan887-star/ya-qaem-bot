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
    base *= (0.80 + 0.20 * edge)[..., None]          # darker, aged edges
    im = Image.fromarray(base.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle([14, 14, w - 15, h - 15], outline=(150, 110, 50), width=3)
    d.rectangle([26, 26, w - 27, h - 27], outline=(176, 138, 70), width=1)
    import math
    gold, gl = (150, 110, 50), (186, 146, 76)
    for cx, cy, sx, sy in ((40, 40, 1, 1), (w - 41, 40, -1, 1), (40, h - 41, 1, -1), (w - 41, h - 41, -1, -1)):
        for k, r in enumerate((34, 24, 14)):          # small eight-point star motif in every corner
            pts = [(cx + sx * r * math.cos(a * math.pi / 4) * (1 if a % 2 == 0 else 0.55),
                    cy + sy * r * math.sin(a * math.pi / 4) * (1 if a % 2 == 0 else 0.55)) for a in range(8)]
            d.polygon(pts, outline=gold if k != 1 else gl)
        d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=gold)
    for yy in (44, h - 45):                            # slim ornamented rule at top and bottom
        d.line([(w // 2 - 190, yy), (w // 2 - 24, yy)], fill=gold, width=2)
        d.line([(w // 2 + 24, yy), (w // 2 + 190, yy)], fill=gold, width=2)
        d.polygon([(w // 2, yy - 9), (w // 2 + 9, yy), (w // 2, yy + 9), (w // 2 - 9, yy)], fill=gold)
    return im


def _rod(w, color=ROD):
    """Cylindrical scroll rod: dark edges, bright highlight, round end caps."""
    hh = 30
    col = np.zeros((hh, 1, 3), np.float32)
    for i in range(hh):
        t = i / (hh - 1)
        lit = 0.75 + 1.1 * np.exp(-((t - 0.30) / 0.20) ** 2) - 0.45 * t
        col[i, 0] = np.array(color, np.float32) * lit + np.array((120, 85, 40), np.float32) * max(0, lit - 1.0)
    img = Image.fromarray(np.repeat(col, w, axis=1).clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, 1], fill=(30, 18, 8)); d.rectangle([0, hh - 2, w - 1, hh - 1], fill=(30, 18, 8))
    return img


def render_clip(base_img, lines, font, lh, color_hint, footer_lines, f_src, dur, audio, out, W, H, FPS, shape, wrap, bg_video=None,
                hold=False, first=True, box=None, dim=0.62, bg_start=0.0):
    """base_img: background with series/channel already drawn. lines: pre-wrapped text lines (logical order).
    hold: one page for the whole video - it opens on the first slide only and never closes; the words fade out between slides.
    box: (top, bottom) fixed page rows. dim: brightness of the moving background. bg_start: where this slide starts in it."""
    margin_x = 120
    pw = W - 2 * margin_x
    n = len(lines)
    foot = []
    for line in footer_lines or []:
        foot += wrap(line, f_src, pw - 120)
    text_h = n * lh + (len(foot) * 62 + 40 if foot else 0)
    ph = int(min(text_h + 220, H - 520))
    cy = H // 2 + 20
    if hold:
        top_, bot_ = box or (cy - 560, cy + 560)
        ph, cy = bot_ - top_, (top_ + bot_) // 2
    x0 = margin_x
    paper = _parchment(pw, ph)
    rod_img = _rod(pw + 68)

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

    t_open, t_close = 1.4, 1.1
    if hold:
        t_open, t_close = (1.4 if first else 0.0), 0.0
    t_w0 = t_open + 0.15
    t_w1 = max(t_w0 + 1.0, dur - t_close - 0.9)
    total = sum(s[4] for s in spans)
    wins, acc = [], 0
    for s in spans:
        a = t_w0 + (t_w1 - t_w0) * acc / total
        acc += s[4]
        wins.append((a, t_w0 + (t_w1 - t_w0) * acc / total))

    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-i", audio, "-t", f"{dur:.2f}", "-af", f"adelay={int(t_w0 * 1000)}:all=1,apad", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-shortest", out],
        stdin=subprocess.PIPE)
    nfr = int(round(dur * FPS))
    base_np = np.array(base_img.convert("RGB"))
    dec = None
    if bg_video:      # moving background: decode a looped video; the title/series text in base_img is screened on top
        dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-stream_loop", "-1", "-ss", f"{bg_start:.3f}", "-i", bg_video, "-t", f"{dur:.2f}",
                                "-vf", f"scale={W}:{H}:flags=bicubic,fps={FPS}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                               stdout=subprocess.PIPE)
        fsz = W * H * 3
    gy, gx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    gx -= pw / 2; gy -= ph / 2
    R0 = min(pw, ph) * 0.42

    def morph(q):
        """q 0..1: a paper circle grows from the centre, then turns into the normal rectangular page."""
        if q < 0.45:
            r = R0 * _ease(q / 0.45)
            return r, r, 2.0, 0.0
        s_ = _ease((q - 0.45) / 0.55)
        return R0 + (pw / 2 - R0) * s_, R0 + (ph / 2 - R0) * s_, 2.0 + 22.0 * s_, s_

    for fi in range(nfr):
        t = fi / FPS
        if t < t_open: q = t / t_open
        elif t_close and t > dur - t_close: q = (dur - t) / t_close
        else: q = 1.0
        if dec is not None:
            buf = dec.stdout.read(fsz)
            if len(buf) < fsz:
                buf = last_buf
            last_buf = buf
            vid = np.frombuffer(buf, np.uint8).reshape(H, W, 3).astype(np.float32) * dim
            frame = Image.fromarray(np.maximum(vid, base_np.astype(np.float32)).astype(np.uint8))
        else:
            frame = Image.fromarray(base_np.copy())
        if q > 0.01:
            a_, b_, n_, s_ = morph(min(q, 1.0))
            full = q >= 0.999
            arr = np.array(paper, np.float32)
            if full:
                fade = _ease((dur - t) / 0.45) if hold else 1.0      # hold: old words fade away, the page stays
                for (r0, r1, xa, xb, ch), (ta, tb) in zip(spans, wins):
                    f = _ease((t - ta) / max(tb - ta, 1e-3))
                    if f <= 0: continue
                    cut = int(xb - f * (xb - xa))           # reveal from the right edge to the left
                    m = ink_a[r0:r1, cut:xb].astype(np.float32)[..., None] / 255.0 * fade
                    arr[r0:r1, cut:xb] = arr[r0:r1, cut:xb] * (1 - m) + inkcol[r0:r1, cut:xb] * m
            dist = (np.abs(gx / max(a_, 1)) ** n_ + np.abs(gy / max(b_, 1)) ** n_) ** (1.0 / n_)
            alpha = np.clip((1.0 - dist) * min(a_, b_) / 2.0, 0, 1)
            pap = Image.fromarray(arr.astype(np.uint8)).convert("RGBA")
            pap.putalpha(Image.fromarray((alpha * 255).astype(np.uint8)))
            x0, y0 = margin_x, cy - ph // 2
            sh = Image.new("RGBA", (pw + 120, ph + 120), (0, 0, 0, 0))
            sh.putalpha(Image.fromarray((np.pad(alpha, 60) * 150).astype(np.uint8)))
            sh = sh.filter(ImageFilter.GaussianBlur(16))
            frame.paste(sh, (x0 - 60, y0 - 50), sh)
            frame.paste(pap, (x0, y0), pap)
            ra = 0.0 if s_ <= 0.7 else min(1.0, (s_ - 0.7) / 0.3)
            if q >= 0.999: ra = 1.0
            if ra > 0.01:
                lay = Image.new("RGBA", frame.size, (0, 0, 0, 0))
                ld = ImageDraw.Draw(lay)
                for ry in (y0 - 18, y0 + ph - 10):       # scroll rods with round gold knobs
                    lay.paste(rod_img, (x0 - 34, ry))
                    for kx in (x0 - 50, x0 + pw + 34):
                        ld.ellipse([kx - 4, ry - 3, kx + 24, ry + 33], fill=(120, 86, 38), outline=(40, 24, 10), width=2)
                        ld.ellipse([kx + 2, ry + 3, kx + 12, ry + 13], fill=ROD_HI)
                if ra < 1.0:
                    lay.putalpha(lay.getchannel("A").point(lambda v: int(v * ra)))
                frame.paste(lay, (0, 0), lay)
        proc.stdin.write(frame.convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()
