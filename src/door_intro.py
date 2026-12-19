"""Intro clip: a carved door in the dark; light spills from its seam, rays grow, and
'أنا مدينة العلم وعلي بابها' appears in gold on the door. Then it fades out into the video."""
import math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(__file__)
DOOR = os.path.join(HERE, "..", "assets", "door.png")
TEXT = ["أَنَا مَدِينَةُ الْعِلْمِ", "وَعَلِيٌّ بَابُهَا"]


def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def make_intro(out, font_path, shape, W=1080, H=1920, FPS=30, dur=5.0, text=TEXT):
    im = Image.open(DOOR).convert("RGB")
    s = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    base = np.array(im.crop((x, y, x + W, y + H)), np.float32)
    dark = base * 0.45                                   # door starts in the dark
    cx, cy = W * 0.50, H * 0.615                         # the door seam
    # light layers (precomputed at half size)
    h2, w2 = H // 2, W // 2
    yy, xx = np.mgrid[0:h2, 0:w2].astype(np.float32)
    dx, dy = xx - cx / 2, yy - cy / 2
    r = np.sqrt(dx * dx + dy * dy) + 1e-3
    ang = np.arctan2(dy, dx)
    glow = np.exp(-(r / 330.0) ** 1.3)
    seam = np.exp(-(np.abs(dx) / 6.0) ** 1.5) * np.exp(-(np.abs(dy) / 280.0) ** 2)   # thin vertical slit of light
    rng = np.random.default_rng(7)
    ph = rng.uniform(0, 6.28, 14); fr = rng.integers(3, 17, 14)
    gold = np.array((255, 205, 120), np.float32)
    # text layer
    tl = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(tl)
    size = 96
    f = ImageFont.truetype(font_path, size)
    while max(f.getlength(shape(t)) for t in text) > W - 190 and size > 50:
        size -= 4; f = ImageFont.truetype(font_path, size)
    y0 = H * 0.255
    for i, t in enumerate(text):
        d.text((W / 2, y0 + i * size * 1.7), shape(t), font=f, fill=255, anchor="mm")
    tmask = np.array(tl, np.float32)[..., None] / 255.0
    tglow = np.array(tl.filter(ImageFilter.GaussianBlur(14)), np.float32)[..., None] / 255.0
    scrim = np.array(Image.new("L", (W, H), 0).filter(ImageFilter.GaussianBlur(1)), np.float32)
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
         "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-ar", "44100", "-ac", "2", "-shortest", out],
        stdin=subprocess.PIPE)
    for fi in range(int(round(dur * FPS))):
        t = fi / FPS
        inten = _ease(t / 3.4)                           # light grows
        door_lit = 0.0 + _ease(t / 2.6)                   # door reveals as the light rises
        rays = np.zeros((h2, w2), np.float32)
        for k in range(14):
            rays += np.clip(np.cos(fr[k] * ang + ph[k] + t * (0.25 + 0.04 * k) * (1 if k % 2 else -1)), 0, 1) ** 6
        rays = rays / rays.max()
        lay = (glow * (0.55 + 0.45 * rays) * inten * 1.15 + seam * (0.4 + 1.2 * inten)).clip(0, 1.6)
        lay = np.array(Image.fromarray((lay * 160).clip(0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), np.float32) / 160.0
        frame = dark * (1 - door_lit) + base * (0.55 + 0.45 * door_lit)
        frame = frame * (1 - 0.35 * tglow * _ease((t - 1.0) / 1.2)) + lay[..., None] * gold * 0.85 * (1 if True else 0)
        ta = _ease((t - 1.1) / 1.3)
        frame = frame * (1 - tmask * ta) + tmask * ta * np.array((246, 214, 140), np.float32)
        frame += tglow * ta * 0.35 * gold
        fade = 1.0 - _ease((t - (dur - 0.6)) / 0.6)
        frame *= fade
        proc.stdin.write(frame.clip(0, 255).astype(np.uint8).tobytes())
    proc.stdin.close(); proc.wait()
    return out


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    import render
    make_intro(sys.argv[1], render.find_font(), render.shape)


def flood_iris(out, last_frame, base_img, W=1080, H=1920, FPS=30, dur=2.0):
    """From the last intro frame the light floods the whole screen, then a circle opens in it
    (a glowing ring) and shows the video background where the scroll will unfold."""
    a = np.array(last_frame.convert("RGB").resize((W, H)), np.float32)
    b = np.array(base_img.convert("RGB").resize((W, H)), np.float32)
    flood = np.zeros((H, W, 3), np.float32); flood[:] = (255, 226, 160)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rr = np.sqrt((xx - W / 2) ** 2 + (yy - H / 2) ** 2)
    rmax = math.hypot(W / 2, H / 2) + 40
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
         "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-ar", "44100", "-ac", "2", "-shortest", out],
        stdin=subprocess.PIPE)
    t1, t2 = 0.7, 0.9                                   # flood duration, hold before the circle opens
    for fi in range(int(round(dur * FPS))):
        t = fi / FPS
        if t < t1:
            f = a * (1 - _ease(t / t1)) + flood * _ease(t / t1)
        else:
            R = rmax * _ease((t - t2) / (dur - t2)) if t > t2 else 0.0
            inside = (rr < R)[..., None]
            ring = np.exp(-((rr - R) / 26.0) ** 2)[..., None] * (1.0 if R > 0 else 0.0)
            f = np.where(inside, b, flood)
            f = f + ring * np.array((255, 215, 140), np.float32) * 0.9
        proc.stdin.write(f.clip(0, 255).astype(np.uint8).tobytes())
    proc.stdin.close(); proc.wait()
    return out
