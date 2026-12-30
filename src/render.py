"""Build a vertical (1080x1920) video: Arabic text slides + Arabic voice-over."""
import asyncio
import glob
import json
import math
import os
import shutil
import subprocess
import sys

import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 30
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/amiri/Amiri-Bold.ttf",
    "/usr/share/fonts/truetype/amiri/Amiri-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
GOLD = (212, 175, 90)
CREAM = (245, 238, 220)
GOLD_LIGHT = (240, 208, 130)


def find_font():
    for pat in ("Amiri-Bold.ttf", "Amiri-Regular.ttf"):
        hits = glob.glob(f"/usr/share/fonts/**/{pat}", recursive=True)
        if hits:
            return hits[0]
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    hits = glob.glob("/usr/share/fonts/**/*Naskh*Arabic*.ttf", recursive=True)
    if hits:
        return hits[0]
    raise SystemExit("No Arabic font found")


from PIL import features

HAS_RAQM = features.check("raqm")
_RESHAPER = arabic_reshaper.ArabicReshaper(configuration={"support_ligatures": False})


def shape(text):
    """With libraqm Pillow shapes and orders Arabic itself; otherwise do it by hand."""
    if HAS_RAQM:
        return text
    return get_display(_RESHAPER.reshape(text))


def wrap(text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if font.getlength(shape(trial)) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _star(d, cx, cy, r, color, width=2):
    for rot in (0, math.pi / 4):
        pts = [(cx + r * math.cos(rot + k * math.pi / 2 + math.pi / 4),
                cy + r * math.sin(rot + k * math.pi / 2 + math.pi / 4)) for k in range(4)]
        d.polygon(pts, outline=color, width=width)


def background():
    from PIL import ImageChops, ImageFilter
    # deep midnight-green gradient
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        t = y / H
        c = (int(5 + 6 * t), int(14 + 14 * (1 - abs(2 * t - 1))), int(24 + 10 * (1 - t)))
        for x in range(W):
            px[x, y] = c
    # soft golden "light" glow behind the text
    glow = Image.radial_gradient("L").resize((W * 2, H))
    glow = glow.crop((W // 2, 0, W // 2 + W, H)).point(lambda v: 255 - v)
    warm = Image.new("RGB", (W, H), (120, 92, 40))
    img = Image.composite(warm, img, glow.point(lambda v: int(v * 0.30)))
    d = ImageDraw.Draw(img, "RGBA")
    # faint star lattice
    for gy in range(0, H + 200, 240):
        for gx in range(0, W + 200, 240):
            off = 120 if (gy // 240) % 2 else 0
            _star(d, gx + off, gy, 46, GOLD + (22,), 2)
    # top medallion
    for r, a in ((70, 140), (105, 100), (140, 70), (178, 45)):
        _star(d, W / 2, 330, r, GOLD + (a,), 3)
    d.ellipse([W / 2 - 12, 318, W / 2 + 12, 342], fill=GOLD + (200,))
    # double frame with corner ornaments
    d.rectangle([54, 54, W - 54, H - 54], outline=GOLD + (120,), width=3)
    d.rectangle([78, 78, W - 78, H - 78], outline=GOLD + (55,), width=2)
    for (cx, cy) in ((54, 54), (W - 54, 54), (54, H - 54), (W - 54, H - 54)):
        _star(d, cx, cy, 34, GOLD + (190,), 3)
    # vignette
    vg = Image.radial_gradient("L").resize((W * 2, H)).crop((W // 2, 0, W // 2 + W, H))
    img = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), img, vg.point(lambda v: int(max(0, v - 120) * 1.1)))
    return img


def _divider(d, y):
    d.line([(W / 2 - 260, y), (W / 2 - 30, y)], fill=GOLD + (160,), width=2)
    d.line([(W / 2 + 30, y), (W / 2 + 260, y)], fill=GOLD + (160,), width=2)
    _star(d, W / 2, y, 16, GOLD + (230,), 2)


def draw_slide(bg, text, font_path, channel, series, kind="body", footer=None):
    from PIL import ImageFilter
    img = bg.copy().convert("RGBA")
    d = ImageDraw.Draw(img)
    f_small = ImageFont.truetype(font_path, 46)
    d.text((W / 2, 150), shape(series), font=f_small, fill=GOLD, anchor="mm")
    size = 100 if kind == "title" else 68
    max_w = W - 240
    while True:
        font = ImageFont.truetype(font_path, size)
        lines = wrap(text, font, max_w)
        lh = int(size * 1.75)
        if len(lines) * lh <= 1000 or size <= 44:
            break
        size -= 4
    y0 = H / 2 + 60 - (len(lines) * lh) / 2 + lh / 2
    top, bottom = y0 - lh / 2 - 50, y0 + (len(lines) - 0.5) * lh + 50
    # text shadow layer
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    for i, line in enumerate(lines):
        sd.text((W / 2 + 3, y0 + i * lh + 5), shape(line), font=font, fill=(0, 0, 0, 200), anchor="mm")
    img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(6)))
    d = ImageDraw.Draw(img)
    _divider(d, top)
    _divider(d, bottom)
    color = GOLD_LIGHT if kind == "title" else CREAM
    for i, line in enumerate(lines):
        d.text((W / 2, y0 + i * lh), shape(line), font=font, fill=color, anchor="mm")
    if footer:
        f_src = ImageFont.truetype(font_path, 38)
        y = H - 350
        for line in footer:
            for sub in wrap(line, f_src, W - 220):
                d.text((W / 2, y), shape(sub), font=f_src, fill=GOLD, anchor="mm")
                y += 62
    d.text((W / 2, H - 140), shape(channel), font=f_small, fill=GOLD, anchor="mm")
    return img.convert("RGB")


def polish_filter(deepen=0.94, bass_db=5, echo=0.10, clean=False):
    """Deeper, warmer voice with a light echo. deepen<1 lowers pitch (speed is restored)."""
    parts = ["highpass=f=80", "adeclick", "afftdn=nr=22:nf=-35", "lowpass=f=10000", "agate=threshold=0.012:range=0.15:attack=3:release=150"] if clean else []
    if deepen and deepen != 1:
        parts.append(f"aresample=44100,asetrate=44100*{deepen},aresample=44100,atempo={1/deepen:.4f}")
    parts += [
        "highpass=f=60", "lowpass=f=13000",
        f"bass=g={bass_db}:f=120",
        "equalizer=f=3500:t=q:w=1.2:g=-1.5",
    ]
    if echo and echo >= 0.2:      # strong, spacious echo (salawat)
        parts.append("aecho=0.8:0.85:170|320:0.5|0.35")
    elif echo and echo > 0:       # very light echo
        parts.append(f"aecho=0.85:0.5:90:{echo}")
    parts += ["acompressor=threshold=-18dB:ratio=3", "loudnorm=I=-16:TP=-1.5:LRA=11"]
    return ",".join(parts)


def polish(src, dst, deepen=0.94, bass_db=5, echo=0.10, clean=False):
    run(["ffmpeg", "-y", "-i", src, "-af", polish_filter(deepen, bass_db, echo, clean),
         "-ar", "44100", dst])


async def synth(text, voice, out, rate="-8%", pitch="+0Hz"):
    import edge_tts
    last = None
    for _ in range(4):
        try:
            await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(out)
            if os.path.getsize(out) > 0:
                return
        except Exception as e:  # network hiccup: retry
            last = e
            await asyncio.sleep(2)
    raise RuntimeError(f"TTS failed: {last}")


def duration(path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path], text=True)
    return float(out.strip())


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


_EXPAND = [
    ("ﷺ", " صلى الله عليه وآله وسلم "),
    ("(ص)", " صلى الله عليه وآله وسلم "),
    ("(ع)", " عليه السلام "),
    ("(عج)", " عجل الله فرجه الشريف "),
    ("(رض)", " رضي الله عنه "),
]
_TASH = "[\u064B-\u0652\u0670]"
# fixed honorific phrases: spoken WITHOUT diacritics (read fluently), wherever they appear
_PLAIN_PHRASES = [
    "صلى الله عليه وآله وسلم", "صلى الله عليه وسلم", "صلى الله عليه وآله",
    "اللهم صل على محمد وآل محمد", "اللهم صل على محمد وعلى آل محمد",
    "عجل الله فرجه الشريف", "عجل الله تعالى فرجه الشريف",
    "عليه السلام", "عليها السلام", "عليهم السلام", "عليهما السلام",
    "رضي الله عنه", "رضي الله عنها", "رضي الله عنهم",
]


_CANON = {
    "صلى الله عليه وآله وسلم": "صَلَّى اللَّهُ عَلَيْهِ وَآلِهِ وَسَلَّمَ",
    "صلى الله عليه وسلم": "صَلَّى اللَّهُ عَلَيْهِ وَآلِهِ وَسَلَّمَ",
    "صلى الله عليه وآله": "صَلَّى اللَّهُ عَلَيْهِ وَآلِهِ",
    "اللهم صل على محمد وآل محمد": "اللَّهُمَّ صَلِّ عَلَى مُحَمَّدٍ وَآلِ مُحَمَّدٍ",
    "اللهم صل على محمد وعلى آل محمد": "اللَّهُمَّ صَلِّ عَلَى مُحَمَّدٍ وَعَلَى آلِ مُحَمَّدٍ",
    "عجل الله فرجه الشريف": "عَجَّلَ اللَّهُ فَرَجَهُ الشَّرِيفَ",
    "عليه السلام": "عَلَيْهِ السَّلَامُ", "عليها السلام": "عَلَيْهَا السَّلَامُ",
    "عليهم السلام": "عَلَيْهِمُ السَّلَامُ", "عليهما السلام": "عَلَيْهِمَا السَّلَامُ",
    "رضي الله عنه": "رَضِيَ اللَّهُ عَنْهُ", "رضي الله عنها": "رَضِيَ اللَّهُ عَنْهَا",
    "رضي الله عنهم": "رَضِيَ اللَّهُ عَنْهُمْ",
}


def _phrase_regex(phrase):
    import re
    letters = [re.escape(ch) if ch != " " else r"\s+" for ch in phrase]
    return re.compile((_TASH + "*").join(letters) + _TASH + "*")


_PLAIN_RX = [(_phrase_regex(p), p) for p in sorted(_PLAIN_PHRASES, key=len, reverse=True)]


def plain_isnad(text):
    """Optional: names right after 'عن' spoken without diacritics."""
    import re
    return re.sub(r"(عَنْ|عَنِ|عَنْهُ)\s+((?:\S+\s+){0,2}\S+)",
                  lambda m: m.group(1) + " " + re.sub(_TASH, "", m.group(2)), text)


# words whose long "ā" is not written (هَؤُلَاءِ = hā'ulā'i): the voice reads them short ("hu'ula"), so in
# speech only they get the alif written out. The screen keeps the normal spelling; the word count does not change.
_HIDDEN_ALIF = ["هؤلاء", "هذا", "هذه", "ذلك", "لكن"]


def hidden_alif(text):
    import re
    for plain in _HIDDEN_ALIF:
        rest = (_TASH + "*").join(re.escape(ch) for ch in plain[1:]) + _TASH + "*"
        text = re.sub(r"(?<![\u0621-\u064A])((?:[وفب]" + _TASH + "*)?)" + plain[0] + _TASH + "*(" + rest + r")(?![\u0621-\u064A])",
                      lambda m, f=plain[0]: m.group(1) + f + "\u064eا" + m.group(2), text)
    return text


def say_replace(text, topic):
    """Topic field "say_replace": [[from, to], ...], applied to the spoken text only (e.g. drop a comma so a
    short clause is read together with the next one). Keep the number of words the same."""
    for a, b in topic.get("say_replace", []):
        text = text.replace(a, b)
    return text


def to_spoken(text, isnad_plain=False, honorific="plain", allah_plain=False):
    """What the voice reads: symbols expanded, honorific phrases without diacritics, emoji removed."""
    import re
    for a, b in _EXPAND:
        text = text.replace(a, b)
    text = re.sub(r"[\u0600-\u0605\u06DD\u0000-\u0008]", "", text)
    text = re.sub(r"[^\u0600-\u06FF\u0750-\u077F0-9\s.,:؛،؟!\"«»()-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = _phrase_regex("صلى الله عليه وسلم").sub("صلى الله عليه وآله وسلم", text)
    def _add_wasallam(m):
        rest = re.sub(_TASH, "", text[m.end():m.end() + 14]).lstrip()
        return m.group(0) if rest.startswith("وسلم") else "صلى الله عليه وآله وسلم"
    text = _phrase_regex("صلى الله عليه وآله").sub(_add_wasallam, text)
    for rx, plain in _PLAIN_RX:
        text = rx.sub(plain if honorific == "plain" else _CANON.get(plain, plain), text)
    text = hidden_alif(text)
    if allah_plain:   # the word "الله" is read without diacritics
        text = re.sub("ا" + _TASH + "*ل" + _TASH + "*ل" + _TASH + "*ه" + _TASH + "*", "الله", text)
    return plain_isnad(text) if isnad_plain else text


def ai_background(path):
    """Generated photo background: fit to W x H, darken so the Arabic text stays readable."""
    from PIL import ImageFilter
    im = Image.open(path).convert("RGB")
    s = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((x, y, x + W, y + H)).convert("RGBA")
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(shade)
    for yy in range(H):
        t = abs(yy - H * 0.47) / (H * 0.47)
        a = int(215 - 105 * min(1.0, t))
        d.line([(0, yy), (W, yy)], fill=(6, 4, 2, a))
    return Image.alpha_composite(im, shade).convert("RGB")


def build_video(topic, cfg, out_path, workdir, silent=False):
    os.makedirs(workdir, exist_ok=True)
    font_path = find_font()
    if topic.get("font") == "ruqaa":
        for cand in glob.glob(os.path.join(os.path.dirname(__file__), "..", "fonts", "ArefRuqaa-Bold.ttf")):
            font_path = cand
    if topic.get("style", cfg.get("style")) == "short" and not silent:   # short, retention-first format (see short.py)
        import short
        return short.build_short(topic, cfg, out_path, workdir, font_path, polish_filter)
    bg = background()
    assets = os.path.join(os.path.dirname(__file__), "..", "assets")
    door_src = os.path.join(assets, "door_src.mp4")
    own_bg = topic.get("bg_video_file")        # a clip he made for this topic: played backward then forward, continuing from the intro
    hold = topic.get("paper_hold", cfg.get("paper_hold", False))
    bg_pos = 0.0
    bgvid = None
    if topic.get("bg_video", cfg.get("bg_video")) and cfg.get("anim") and not silent and os.path.exists(door_src):
        # his own door video as the moving background of the whole video: first seconds, played forward then backward (seamless loop)
        bgvid = os.path.join(workdir, "bg_loop.mp4")
        if own_bg:
            one = os.path.join(workdir, "bg_one.mp4")
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(assets, own_bg), "-an", "-vf",
                 "scale=720:1280,fps=24,split[a][b];[b]reverse[r];[r][a]concat=n=2:v=1:a=0",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", one])
            run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "14", "-i", one, "-c", "copy", bgvid])
        else:
            run(["ffmpeg", "-y", "-loglevel", "error", "-t", "2.2", "-i", door_src, "-an", "-vf",
                 "scale=-2:960,crop=540:960,fps=24,split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1:a=0",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", bgvid])
        bg = Image.new("RGB", (W, H), (0, 0, 0))
    if (cfg.get("bg_ai") or bgvid) and not silent:
        root = os.path.join(os.path.dirname(__file__), "..")
        cache_dir = os.path.join(root, "content", "bg")
        cache = os.path.join(cache_dir, f"{topic['id']}.png")
        if bgvid:
            pass
        elif os.path.exists(cache):                      # background pre-generated by make-bg: no Kaggle wait
            bg = ai_background(cache)
        else:
            from kaggle_run import run_kernel
            tpl = open(os.path.join(os.path.dirname(__file__), "kaggle_image_template.py"), encoding="utf-8").read()
            bgc = dict(cfg["bg_ai"]); bgc.update(topic.get("bg_ai", {}))
            tpl = tpl.replace("__SEEDS__", json.dumps([bgc.get("seed", 23)]))
            tpl = tpl.replace("__PROMPT__", repr(bgc.get("prompt")))
            try:
                gout = run_kernel("ya-qaem-img3", tpl, workdir, max_wait_min=60, queue_limit_min=30)
                os.makedirs(cache_dir, exist_ok=True)
                shutil.copy(os.path.join(gout, "bg_0.png"), cache)
                bg = ai_background(cache)
            except Exception as e:          # Kaggle queue is congested: reuse an earlier generated background rather than the plain one
                print("AI background skipped:", repr(e)[:200], flush=True)
                older = sorted(glob.glob(os.path.join(cache_dir, "*.png")))
                if older:
                    import random
                    bg = ai_background(random.choice(older))
        if topic.get("bg_title"):   # big title written over the generated picture
            from PIL import ImageDraw as _ID
            bt = _ID.Draw(bg)
            ft = ImageFont.truetype(font_path, 120)
            bt.text((W / 2 + 3, 330 + 4), shape(topic["bg_title"]), font=ft, fill=(0, 0, 0), anchor="mm")
            bt.text((W / 2, 330), shape(topic["bg_title"]), font=ft, fill=GOLD_LIGHT, anchor="mm")
            if topic.get("bg_subtitle"):
                fs = ImageFont.truetype(font_path, 54)
                bt.text((W / 2, 450), shape(topic["bg_subtitle"]), font=fs, fill=CREAM, anchor="mm")
    channel, voice = cfg["channel"], cfg["voice"]
    series = topic.get("series", cfg["series"])
    slides = []
    texts = list(topic["segments"])
    if cfg.get("basmala"):
        texts.insert(0, "بِسْمِ اللهِ الرَّحْمَنِ الرَّحِيمِ")
    for i, seg in enumerate(texts):
        slides.append((seg, "title" if i == 0 else "body", None))
    src_text = ["الْمَصْدَرُ: " + s for s in topic["sources"]]
    slides.append(("الْمَصَادِرُ", "title", src_text))
    echos = [None] * len(texts)
    if cfg.get("salawat"):
        sal = "اللَّهُمَّ صَلِّ عَلَى مُحَمَّدٍ وَآلِ مُحَمَّدٍ"
        texts.append(sal)
        slides.insert(len(slides) - 1, (sal, "title", None))
        echos.append(cfg.get("salawat_echo", 0.4))
    spoken = [to_spoken(x, cfg.get('isnad_plain', False), cfg.get('clone', {}).get('honorific', 'tashkeel') if cfg.get('engine') in ('clone', 'omnivoice', 'kaggle') else 'plain', cfg.get('allah_plain', False)) for x in texts] + ["الْمَصَادِرُ فِي أَسْفَلِ الشَّاشَةِ."]
    spoken = [say_replace(x, topic) for x in spoken]
    import re as _re
    # the voice clips "اللهم صلِّ" to "صل": ask for the full "صَلِّي" sound in speech only (the screen keeps the normal spelling)
    spoken = [_re.sub("(اللَّهُمَّ\\s+)صَل[\u0650\u0651]{2}(?=\\s)", "\\1صَلِّي", x) for x in spoken]
    echos.append(None)
    rate, pitch = cfg.get("rate", "-8%"), cfg.get("pitch", "+0Hz")

    off = 1 if cfg.get("basmala") else 0
    muted = {i + off for i in topic.get("unvoiced", [])}   # shown on screen, not read aloud
    prefetched = {}
    if cfg.get("engine") == "kaggle" and not silent:
        from kaggle_run import generate as kaggle_generate
        # the voice's tone follows the occasion (his rule): topic "mood" = sad | joyful | calm
        moods = cfg.get("moods", {})
        style = moods.get(topic.get("mood", cfg.get("mood", "calm")))
        prefetched = kaggle_generate([(i, t) for i, t in enumerate(spoken) if i not in muted], cfg.get("clone", {}).get("tone", 2), workdir,
                                     cfg.get("kaggle_model", "omnivoice"), style)
    clips = []
    for i, ((text, kind, footer), say) in enumerate(zip(slides, spoken)):
        png = os.path.join(workdir, f"s{i}.png")
        draw_slide(bg, text, font_path, channel, series, kind, footer).save(png)
        mp3 = os.path.join(workdir, f"s{i}.mp3")
        if silent:
            dur = max(2.5, len(say) / 13)
        elif i in muted:
            tot = sum(len(texts[j]) for j in muted) or 1
            dur = max(4.0, topic.get("unvoiced_seconds", 0) * len(text) / tot, len(text) / 8.5)
            run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{dur:.2f}",
                 "-c:a", "libmp3lame", mp3])
        else:
            raw = mp3 + ".raw.mp3"
            a = cfg.get("audio", {})
            echo = echos[i] if echos[i] is not None else a.get("echo", 0.10)
            if cfg.get("engine") == "kaggle":
                c = cfg.get("clone", {})
                raw = prefetched[i]
                # chatterbox: skip the gate/denoise chain (it makes warbling artifacts); the kernel already trims clips
                polish(raw, mp3, 1.0, c.get("bass_db", 2), echo, clean=cfg.get("kaggle_model") not in ("chatterbox", "voxcpm"))
            elif cfg.get("engine") in ("clone", "omnivoice"):
                c = cfg.get("clone", {})
                raw = mp3 + ".raw.wav"
                if cfg.get("engine") == "omnivoice":
                    from clone_tts import synth_omni
                    synth_omni(say, raw, c.get("tone", 2))
                else:
                    from clone_tts import synth_clone
                    synth_clone(say, raw, c.get("tone", 2), c.get("tashkeel", True),
                                clean_ref=c.get("clean_ref", False), jeem_check=c.get("jeem_check", False))
                polish(raw, mp3, 1.0, c.get("bass_db", 2), echo, clean=True)
            elif cfg.get("polish", True):
                asyncio.run(synth(say, voice, raw, rate, pitch))
                polish(raw, mp3, a.get("deepen", 0.94), a.get("bass_db", 5), echo)
            else:
                asyncio.run(synth(say, voice, raw, rate, pitch))
                shutil.copy(raw, mp3)
            dur = duration(mp3) + 0.7
            if cfg.get("anim"):
                dur = duration(mp3) + ((3.6 if i == 0 else 2.0) if hold else 3.6)      # paper opens (1.4s) -> voice + writing -> short hold -> paper closes (1.1s)
        clip = os.path.join(workdir, f"c{i}.mp4")
        if cfg.get("anim") and not silent:
            import anim
            base = bg.copy().convert("RGB")
            bd = ImageDraw.Draw(base)
            f_small = ImageFont.truetype(font_path, 46)
            bd.text((W / 2, 150), shape(series), font=f_small, fill=GOLD, anchor="mm")
            bd.text((W / 2, H - 140), shape(channel), font=f_small, fill=GOLD, anchor="mm")
            size = 84 if kind == "title" else 64
            box = topic.get("paper_box")
            room = (box[1] - box[0] - 200) if (hold and box) else 900
            while True:
                font = ImageFont.truetype(font_path, size)
                lines = wrap(text, font, W - 240 - 130)
                lh = int(size * 1.7)
                if len(lines) * lh <= ((room - 62 * 2 * len(footer) if hold and box else 700) if footer else room) or size <= 40:
                    break
                size -= 4
            anim.render_clip(base, lines, font, lh, None, footer, ImageFont.truetype(font_path, 36), dur, mp3, clip,
                             W, H, FPS, shape, wrap, bg_video=bgvid,
                             hold=hold, first=(i == 0), box=box, dim=topic.get("bg_dim", 0.62), bg_start=bg_pos)
            bg_pos += dur
            clips.append(clip)
            continue
        vf = (f"scale=2160:-1,zoompan=z='min(1+0.0003*on,1.05)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},"
              f"fade=t=in:st=0:d=0.5,fade=t=out:st={dur-0.5:.2f}:d=0.5,format=yuv420p")
        if silent:
            audio = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
        else:
            audio = ["-i", mp3]
        run(["ffmpeg", "-y", "-loop", "1", "-framerate", str(FPS), "-i", png, *audio,
             "-t", f"{dur:.2f}", "-vf", vf, "-af", "apad", "-c:v", "libx264",
             "-preset", "veryfast", "-crf", "23", "-r", str(FPS), "-c:a", "aac",
             "-ar", "44100", "-ac", "2", "-shortest", clip])
        clips.append(clip)
    intro_kind = topic.get("intro", cfg.get("intro"))
    if intro_kind == "door_video":     # his own door clip exactly as made
        src_intro = os.path.join(os.path.dirname(__file__), "..", "assets", "intro_door.mp4")
        clips[:0] = [src_intro]            # his clip exactly as made, then straight into the scroll (no extra transition)
    elif intro_kind and os.path.exists(os.path.join(assets, intro_kind)):   # a clip made for this topic
        clips[:0] = [os.path.join(assets, intro_kind)]
    lst = os.path.join(workdir, "list.txt")
    with open(lst, "w") as f:
        f.write("".join(f"file '{os.path.abspath(c)}'\n" for c in clips))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
         "-movflags", "+faststart", out_path])
    return out_path


if __name__ == "__main__":
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    tid = sys.argv[2]
    topic = next(t for t in data["topics"] if t["id"] == tid)
    out = sys.argv[3]
    build_video(topic, data, out, "build_tmp", silent="--silent" in sys.argv)
    shutil.rmtree("build_tmp", ignore_errors=True)
    print("OK", out)
