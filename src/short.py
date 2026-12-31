"""Short-format video ("style": "short"), built for viewers who leave after the first seconds:
- no intro, basmala or title card: the first frame already shows the narration and the voice starts at once;
- each word appears on screen as it is spoken (many people watch without sound), the spoken word in gold;
- the background picture moves all the time and changes framing every few seconds;
- the last segment is a short question to the viewer; the source stays small at the bottom of the screen.
Timing of words: the Kaggle voice kernel reports how long each clause took (chunks.json); inside a clause
words are timed by their length. Can become the default later by setting "style": "short" in the global config."""
import json
import os
import re
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
GOLD = (240, 200, 110)
CREAM = (250, 244, 230)
DIM_GOLD = (212, 175, 90)
TASH = r"[\u064B-\u065F\u0670\u0640]"
GAP = 0.28           # silence the kernel puts after each clause
SEG_PAUSE = 0.35     # silence added between segments
TAIL = 1.6           # the last screen (the question) stays this long after the voice ends


def _letters(w):
    return max(len(re.sub(TASH, "", re.sub(r"[^\w]", "", w))), 1)


def _clauses(t):
    """Same split as kaggle_voxcpm_template.clauses, so clause durations line up with the words."""
    out, buf = [], ""
    for c in [c.strip() for c in re.split(r"(?<=[.:،؟!])\s+", t) if c.strip()]:
        buf = (buf + " " + c).strip()
        if len(buf.split()) >= 4:
            out.append(buf); buf = ""
    if buf:
        if out and len(buf.split()) < 3:
            out[-1] += " " + buf
        else:
            out.append(buf)
    return out


def _spread(words, t0, t1):
    """Word start times inside [t0, t1], by word length; a word after a comma waits a little."""
    wts = [_letters(w) + (2 if re.search(r"[،,:؛.]$", words[k - 1]) else 0) if k else _letters(w) for k, w in enumerate(words)]
    tot = float(sum(wts)) or 1.0
    acc, out = 0.0, []
    for wt in wts:
        out.append(t0 + (t1 - t0) * acc / tot)
        acc += wt
    return out


def word_times(display, spoken, seg_dur, chunk_secs):
    """display/spoken: the screen text and the read text of one segment (same words, honorifics may differ in marks).
    chunk_secs: clause lengths from the kernel for this segment, or None. Returns a start time per screen word."""
    words = display.split()
    cls = _clauses(spoken)
    if chunk_secs and len(chunk_secs) == len(cls):
        times, t, k = [], 0.0, 0
        for c, sec in zip(cls, chunk_secs):
            n = len(c.split())
            part = words[k:k + n] if k < len(words) else []
            if part:
                times += _spread(part, t, t + sec)
            k += n
            t += sec + GAP
        while len(times) < len(words):          # word counts drifted (expanded symbols): spread the rest
            times.append(min(times[-1] + 0.3, seg_dur) if times else 0.0)
        return times[:len(words)]
    return _spread(words, 0.05, max(seg_dur - 0.2, 0.5))


def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


class Background:
    """A photo that is always moving: a new framing (zoom / pan) every few seconds, with a quick zoom punch at each change."""

    def __init__(self, path, total, every=3.2, seed=5, motion="lively"):
        im = Image.open(path).convert("RGB") if path and os.path.exists(path) else _fallback()
        self.motion, self.total = motion, max(total, 1.0)
        self.glint = motion == "calm"
        if motion == "soft":       # a photo (clouds, night sky): the same slow breath of zoom, no light over lines, darker middle
            motion = self.motion = "calm"
        if motion == "calm":       # a framed design (arch, border): keep all of it on screen, only a slow breath of zoom
            s = max(W / im.width, H / im.height) * 1.06
            self.big = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
            self.bw, self.bh = self.big.size
            yy = np.arange(H, dtype=np.float32)[:, None]
            sh = np.zeros((H, W), np.float32)
            sh[:] = (0.62 + 0.38 * np.clip(np.abs(yy - H * 0.5) / (H * 0.5), 0, 1)) if self.glint else \
                (0.40 + 0.35 * np.clip(np.abs(yy - H * 0.5) / (H * 0.5), 0, 1))
            self.shade = sh[..., None]
            yy2, xx2 = np.mgrid[0:H, 0:W].astype(np.float32)
            self.diag = (xx2 * 0.5 + yy2 * 0.866)              # a soft light runs slowly over the gold lines
            return
        s = max(W * 1.45 / im.width, H * 1.45 / im.height)
        self.big = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
        self.bw, self.bh = self.big.size
        rng = np.random.default_rng(seed)
        n = int(total / every) + 2
        self.every = every
        self.moves = []
        for k in range(n):
            z0 = rng.uniform(1.0, 1.18); z1 = z0 + (0.10 if k % 2 == 0 else -0.08)
            cx0, cy0 = rng.uniform(0.38, 0.62), rng.uniform(0.38, 0.62)
            dx, dy = rng.uniform(-0.06, 0.06), rng.uniform(-0.05, 0.05)
            self.moves.append((z0, max(z1, 1.0), cx0, cy0, cx0 + dx, cy0 + dy))
        sh = np.zeros((H, W), np.float32)            # darker behind the text, lighter at top and bottom
        yy = np.arange(H, dtype=np.float32)[:, None]
        sh[:] = 0.42 + 0.33 * np.clip(np.abs(yy - H * 0.5) / (H * 0.5), 0, 1)
        self.shade = sh[..., None]

    def frame(self, t):
        if self.motion == "calm":
            q = 0.5 - 0.5 * np.cos(np.pi * min(t / self.total, 1.0))     # eased, start to end of the video
            z = 1.0 + 0.035 * q                                          # from the whole picture, slowly a little closer
            cw, ch = self.bw / 1.06 / z, self.bh / 1.06 / z
            x0, y0 = (self.bw - cw) / 2, (self.bh - ch) / 2
            crop = self.big.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
            arr = np.asarray(crop, np.float32)
            period = 7.0
            pos = ((t % period) / period) * (self.diag.max() + 900) - 450
            band = np.exp(-((self.diag - pos) / 160.0) ** 2)
            lum = arr.mean(axis=2)
            gold = np.clip((lum - 45) / 90, 0, 1)            # only the lines catch the light, not the dark ground
            if self.glint:
                arr = arr * (1 + (0.9 * band * gold)[..., None])
            arr = arr * self.shade
            return Image.fromarray(arr.clip(0, 255).astype(np.uint8))
        k = min(int(t / self.every), len(self.moves) - 1)
        q = (t - k * self.every) / self.every
        z0, z1, ax, ay, bx, by = self.moves[k]
        z = z0 + (z1 - z0) * q
        if t - k * self.every < 0.25 and k > 0:        # zoom punch on each change of framing
            z += 0.05 * (1 - (t - k * self.every) / 0.25)
        cx, cy = ax + (bx - ax) * q, ay + (by - ay) * q
        cw, ch = self.bw / (1.45 * z), self.bh / (1.45 * z)
        x0 = min(max(cx * self.bw - cw / 2, 0), self.bw - cw)
        y0 = min(max(cy * self.bh - ch / 2, 0), self.bh - ch)
        crop = self.big.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
        arr = np.asarray(crop, np.float32) * self.shade
        return Image.fromarray(arr.clip(0, 255).astype(np.uint8))


def _fallback():
    """No picture: a dark gold-green gradient with soft light."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - W / 2) / W) ** 2 + ((yy - H * 0.42) / H) ** 2)
    glow = np.clip(1 - r * 1.8, 0, 1)[..., None]
    base = np.array((8, 22, 26), np.float32) + glow * np.array((120, 90, 40), np.float32)
    return Image.fromarray(base.clip(0, 255).astype(np.uint8))


class Words:
    """Lays out one segment's words right to left, line by line, and draws them as they are spoken."""

    def __init__(self, text, font_path, size, max_w, y_mid, max_lines):
        self.words = text.split()
        while True:
            self.font = ImageFont.truetype(font_path, size)
            self.space = self.font.getlength(" ") * 1.1
            self.wid = [self.font.getlength(w, direction="rtl") for w in self.words]
            lines, cur, cw = [], [], 0.0
            for i, wd in enumerate(self.wid):
                add = wd + (self.space if cur else 0)
                if cur and cw + add > max_w:
                    lines.append(cur); cur, cw = [], 0.0; add = wd
                cur.append(i); cw += add
            if cur:
                lines.append(cur)
            self.lh = int(size * 1.85)
            if len(lines) <= max_lines or size <= 52:
                break
            size -= 4
        self.pages = [lines[i:i + max_lines] for i in range(0, len(lines), max_lines)]
        self.pos = {}
        for pi, page in enumerate(self.pages):
            top = y_mid - (len(page) - 1) * self.lh / 2
            for li, line in enumerate(page):
                lw = sum(self.wid[i] for i in line) + self.space * (len(line) - 1)
                x = W / 2 + lw / 2
                for i in line:
                    self.pos[i] = (pi, x - self.wid[i] / 2, top + li * self.lh)
                    x -= self.wid[i] + self.space
        self.cache = {}

    def _img(self, i, color):
        key = (i, color)
        if key not in self.cache:
            w = self.words[i]
            pad = 40
            bw, bh = int(self.wid[i] + 2 * pad), int(self.lh + 2 * pad)
            im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.text((bw / 2 + 3, bh / 2 + 5), w, font=self.font, fill=(0, 0, 0, 230), anchor="mm", direction="rtl")
            im = im.filter(ImageFilter.GaussianBlur(5))
            d = ImageDraw.Draw(im)
            d.text((bw / 2, bh / 2), w, font=self.font, fill=color + (255,), anchor="mm", direction="rtl",
                   stroke_width=2, stroke_fill=(20, 12, 4, 255))
            self.cache[key] = im
        return self.cache[key]

    def draw(self, frame, t, times, done_color=CREAM, now_color=GOLD):
        """times: start time of each word (relative to the segment)."""
        cur = max([i for i, s in enumerate(times) if s <= t] or [0])
        page = self.pos[cur][0]
        for i in range(len(self.words)):
            pi, x, y = self.pos[i]
            if pi != page or times[i] > t:
                continue
            age = t - times[i]
            a = _ease(age / 0.14)
            nxt = times[i + 1] if i + 1 < len(times) else times[i] + 0.6
            col = now_color if t < nxt else done_color
            im = self._img(i, col)
            if a < 1:
                sc = 0.82 + 0.18 * a
                im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.BILINEAR)
                al = im.getchannel("A").point(lambda v: int(v * a))
                im = im.copy(); im.putalpha(al)
            yy = y + (1 - a) * 18
            frame.alpha_composite(im, (int(x - im.width / 2), int(yy - im.height / 2)))


def _label(frame, text, font, y, color, stroke=2):
    d = ImageDraw.Draw(frame)
    d.text((W / 2 + 2, y + 3), text, font=font, fill=(0, 0, 0, 200), anchor="mm", direction="rtl")
    d.text((W / 2, y), text, font=font, fill=color + (255,), anchor="mm", direction="rtl",
           stroke_width=stroke, stroke_fill=(15, 10, 4, 255))


def _dur(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "default=nw=1:nk=1", p], text=True).strip())


def render(topic, cfg, font_path, bg_path, seg_wavs, chunk_log, out_path, workdir, polish_af):
    """seg_wavs: one wav per segment, in order. chunk_log: the kernel's per-clause log (list) or None."""
    from render import say_replace, to_spoken
    segs = list(topic["segments"])
    c = cfg.get("clone", {})
    spoken = [to_spoken(x, cfg.get("isnad_plain", False), c.get("honorific", "plain"), cfg.get("allah_plain", False)) for x in segs]
    spoken = [say_replace(x, topic) for x in spoken]
    # audio: segments one after the other with a short pause
    durs = [_dur(p) for p in seg_wavs]
    starts, t = [], 0.12
    for d in durs:
        starts.append(t); t += d + SEG_PAUSE
    total = starts[-1] + durs[-1] + TAIL
    lst = os.path.join(workdir, "short_audio.txt")
    sil = os.path.join(workdir, "sil.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{SEG_PAUSE}", sil], check=True)
    lead = os.path.join(workdir, "lead.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.12", lead], check=True)
    norm = []
    for k, p in enumerate(seg_wavs):
        q = os.path.join(workdir, f"seg{k}.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", p, "-ar", "44100", "-ac", "1", q], check=True)
        norm.append(q)
    with open(lst, "w") as f:
        f.write(f"file '{lead}'\n")
        for k, q in enumerate(norm):
            f.write(f"file '{q}'\n")
            if k < len(norm) - 1:
                f.write(f"file '{sil}'\n")
    joined = os.path.join(workdir, "short_joined.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined], check=True)
    voice = os.path.join(workdir, "short_voice.m4a")
    af = (polish_af + ",") if polish_af else ""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", joined, "-af", af + "apad", "-t", f"{total:.2f}",
                    "-ar", "44100", "-ac", "2", "-c:a", "aac", "-b:a", "160k", voice], check=True)

    # word timings per segment
    log = list(chunk_log or [])
    per_seg = []
    muted = set(topic.get("unvoiced", []))
    for k, sp in enumerate(spoken):
        if k in muted:                          # Quran verse: on screen whole, no voice (he adds a reciter himself)
            per_seg.append([starts[k]] * len(segs[k].split()))
            continue
        n = len(_clauses(sp))
        secs = [x["sec"] for x in log[:n]] if len(log) >= n else None
        log = log[n:]
        per_seg.append([starts[k] + x for x in word_times(segs[k], sp, durs[k], secs)])

    f_label = ImageFont.truetype(font_path, 58)
    f_small = ImageFont.truetype(font_path, 38)
    last = len(segs) - 1
    # topic "closing_question": false -> no question for the viewers at the end (text only from his file),
    # so the last segment is drawn like the others and the source stays on screen
    q = last if topic.get("closing_question", True) else None
    layouts = []
    for k, s in enumerate(segs):
        big = k == 0 or k == q                 # the narration and the closing question are large
        layouts.append(Words(s, font_path, 92 if big else 74, W - 170, H * 0.50, 6 if big else 7))
    bg = Background(bg_path, total, motion=topic.get("bg_motion", "lively"))
    label = topic.get("short_label") or topic.get("title", "")
    source = topic.get("short_source") or (topic.get("sources") or [""])[0]
    channel = cfg.get("channel", "")

    proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-i", voice, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
                             "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest",
                             "-movflags", "+faststart", out_path], stdin=subprocess.PIPE)
    nfr = int(round(total * FPS))
    for fi in range(nfr):
        t = fi / FPS
        frame = bg.frame(t).convert("RGBA")
        k = max([i for i, s in enumerate(starts) if s - 0.05 <= t] or [0])
        _label(frame, label, f_label, 250, GOLD)
        if source and k != q:
            _label(frame, source, f_small, H - 330, DIM_GOLD)
        _label(frame, channel, f_small, H - 230, DIM_GOLD)
        layouts[k].draw(frame, t, per_seg[k], now_color=GOLD, done_color=GOLD if (k == q or k in muted) else CREAM)
        proc.stdin.write(frame.convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode:
        raise RuntimeError("ffmpeg failed while writing the short video")
    return out_path


def build_short(topic, cfg, out_path, workdir, font_path, polish_filter):
    """Voice on Kaggle (VoxCPM, mood from the topic), then render."""
    from kaggle_run import generate
    from render import say_replace, to_spoken
    os.makedirs(workdir, exist_ok=True)
    c = cfg.get("clone", {})
    spoken = [to_spoken(x, cfg.get("isnad_plain", False), c.get("honorific", "plain"), cfg.get("allah_plain", False)) for x in topic["segments"]]
    spoken = [say_replace(x, topic) for x in spoken]
    style = cfg.get("moods", {}).get(topic.get("mood", cfg.get("mood", "calm")))
    muted = set(topic.get("unvoiced", []))
    # Quran verses (topic "verse": segment numbers) are read by the voice in a calm, reverent tone (his rule since
    # 30/12: no silent gap for a reciter any more, so the video stays short)
    vstyle = cfg.get("moods", {}).get("verse")
    item_styles = {i: vstyle for i in topic.get("verse", []) if vstyle}
    for k, m in topic.get("seg_mood", {}).items():       # one segment in another tone, e.g. {"3": "calm"}
        if cfg.get("moods", {}).get(m):
            item_styles[int(k)] = cfg["moods"][m]
    root = os.path.join(os.path.dirname(__file__), "..")
    log = None
    if topic.get("voice_dir"):                   # a voice-over kept in the repo (keep-voice): same voice, no Kaggle
        vd = os.path.join(root, topic["voice_dir"])
        kept = {i: os.path.join(vd, f"slide_{i}.wav") for i in range(len(spoken)) if i not in muted}
        kept = {i: p for i, p in kept.items() if os.path.exists(p)}
        kept_log = json.load(open(os.path.join(vd, "chunks.json"), encoding="utf-8"))
        seg_logs = {i: json.load(open(os.path.join(vd, f"chunks_{i}.json"), encoding="utf-8"))
                    for i in kept if os.path.exists(os.path.join(vd, f"chunks_{i}.json"))}
        todo = [i for i in range(len(spoken)) if i not in muted and i not in kept]
        new_log = []
        wavs = dict(kept)
        if todo:                                 # only the segments that have no kept voice go to Kaggle
            got = generate([(i, spoken[i]) for i in todo], c.get("tone", 2), workdir, cfg.get("kaggle_model", "voxcpm"), style,
                           item_styles)
            wavs.update(got)
            new_log = json.load(open(os.path.join(os.path.dirname(got[todo[0]]), "chunks.json"), encoding="utf-8"))
        log, ki, ni = [], 0, 0                   # the clause log, in segment order, from both sources
        for i in range(len(spoken)):
            if i in muted:
                continue
            n = len(_clauses(spoken[i]))
            if i in seg_logs:                    # this segment's own clause log (a voice put together from several runs)
                log += seg_logs[i][:n]
            elif i in kept:
                log += kept_log[ki:ki + n]; ki += n
            else:
                log += new_log[ni:ni + n]; ni += n
    else:
        wavs = generate([(i, x) for i, x in enumerate(spoken) if i not in muted], c.get("tone", 2), workdir,
                        cfg.get("kaggle_model", "voxcpm"), style, item_styles)
    for i in muted:                              # silent gap of the asked length for the reciter's voice
        q = os.path.join(workdir, f"muted_{i}.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                        "-t", f"{float(topic.get('unvoiced_seconds', 12)) / len(muted):.2f}", q], check=True)
        wavs[i] = q
    cj = os.path.join(os.path.dirname(next(wavs[i] for i in range(len(spoken)) if i not in muted)), "chunks.json")
    if log is None and os.path.exists(cj):
        log = json.load(open(cj, encoding="utf-8"))
    bg_path = os.path.join(root, "content", "bg", f"{topic.get('bg_from', topic['id'])}.png")
    af = polish_filter(1.0, c.get("bass_db", 2), cfg.get("audio", {}).get("echo", 0.08), False)
    return render(topic, cfg, font_path, bg_path, [wavs[i] for i in range(len(spoken))], log, out_path, workdir, af)
