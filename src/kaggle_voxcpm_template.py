# Runs INSIDE a private Kaggle GPU notebook. Voice-over with VoxCPM2 (openbmb), cloned from his cleaned voice note.
# Each clause is generated up to 4 times; Whisper picks the take that matches the text best (catches slips like
# "مولاءا" for "مولاي"), overlong takes lose (stray sounds), and the tail after the last word is cut.
import base64, difflib, json, os, re, subprocess, sys
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "voxcpm", "soundfile", "faster-whisper"], check=True)
import numpy as np
import soundfile as sf
import torch
import voxcpm.model.voxcpm2 as vm
vm.pick_runtime_dtype = lambda device, dtype: "float32"   # Kaggle T4 has no native bfloat16; float32 fits in 16 GB
from voxcpm import VoxCPM
from faster_whisper import WhisperModel

JOB = json.loads(base64.b64decode("__JOB_B64__").decode("utf-8"))
open("/tmp/ref.ogg", "wb").write(base64.b64decode("__REF_B64__"))
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/ref.ogg", "-ar", "16000", "-ac", "1",
                "-af", "afftdn=nr=20:nf=-35,highpass=f=80,lowpass=f=7500,silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18",
                "-t", "15", "/tmp/ref.wav"], check=True)
model = VoxCPM.from_pretrained("openbmb/VoxCPM2", load_denoiser=False, optimize=False)
SR = model.tts_model.sample_rate
asr = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=4)
STYLE = JOB.get("style") or ""


def strip(t): return re.sub(r"[\u064B-\u065F\u0670\u0640]", "", t)
def norm(t):
    t = re.sub(r"[^\u0621-\u064A\s]", " ", strip(t))
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه").replace("ء", "")
    return re.sub(r"\s+", " ", t).strip()
def clauses(t):
    """Split at punctuation, but keep a short piece (like "فقال:" or "مولاي،") joined to the next one:
    alone, the model garbles one or two words."""
    out, buf = [], ""
    for c in [c.strip() for c in re.split(r"(?<=[.:،؛؟!])\s+", t) if c.strip()]:
        buf = (buf + " " + c).strip()
        if len(buf.split()) >= 4:
            out.append(buf); buf = ""
    if buf:
        if out and len(buf.split()) < 3:
            out[-1] += " " + buf
        else:
            out.append(buf)
    return [p for c in out for p in split_long(c)]


MAX_WORDS = 13
NOJOIN = {"صلى", "وآله", "وسلم", "الله", "عليه", "عليهم", "السلام", "تعالى", "بن", "ابن", "أبي", "ابي", "طالب"}
NOPREV = {"صلى", "عليه", "عليهم", "رسول", "قال", "بن", "ابن", "أبي", "ابي", "الإمام", "الامام"}
def split_long(c):
    """A long clause (a whole verse, or a sentence with no comma) comes out with cuts and noise near its end:
    split it into pieces of at most MAX_WORDS words, at a word that starts with و / ف / ثم when there is one."""
    w = c.split()
    if len(w) <= MAX_WORDS:
        return [c]
    n = -(-len(w) // MAX_WORDS)                  # pieces needed
    size = len(w) / n
    cuts, last = [], 0
    def ok(j):                                   # never inside an honorific, a name or «رسول الله»
        if not (last + 4 <= j <= len(w) - 4):
            return False
        here, prev = strip(w[j]).strip("«»،.:"), strip(w[j - 1]).strip("«»،.:")
        return here not in NOJOIN and prev not in NOPREV
    for k in range(1, n):
        target = round(k * size)
        best = None
        for d in range(0, 5):                    # first a joining word (و / ف / ثم) near the even cut
            for j in (target - d, target + d):
                if ok(j) and re.match(r"^(و|ف|ثم)", strip(w[j])):
                    best = j; break
            if best is not None:
                break
        if best is None:                         # else the nearest allowed place
            for d in range(0, 6):
                for j in (target - d, target + d):
                    if ok(j):
                        best = j; break
                if best is not None:
                    break
        if best is None:
            continue
        cuts.append(best); last = best
    bounds = [0] + cuts + [len(w)]
    return [" ".join(w[a:b]) for a, b in zip(bounds, bounds[1:]) if b > a]


def trim(x):
    env = np.abs(x)
    if not len(env) or env.max() == 0:
        return x
    win = int(0.02 * SR)
    e = np.convolve(env, np.ones(win) / win, mode="same")
    idx = np.nonzero(e > 0.05 * e.max())[0]       # lower threshold: soft first/last sounds are kept, not clipped
    a = max(idx[0] - int(0.06 * SR), 0)
    b = min(idx[-1] + int(0.12 * SR), len(x))
    y = x[a:b].copy()
    fi = min(int(0.015 * SR), len(y))               # short fade-in: no click where the take starts
    y[:fi] *= np.linspace(0, 1, fi)
    fo = min(int(0.09 * SR), len(y))
    y[-fo:] *= np.linspace(1, 0, fo)
    return y


def score(x, text):
    import librosa
    y = librosa.resample(x.astype(np.float32), orig_sr=SR, target_sr=16000)
    segs, _ = asr.transcribe(y, language="ar", beam_size=1)
    heard = norm(" ".join(s.text for s in segs))
    r = difflib.SequenceMatcher(None, heard, norm(text)).ratio()
    if len(heard.split()) > 1.3 * max(len(norm(text).split()), 1):
        r -= 0.3
    return r, heard


LOG = []
os.makedirs("/kaggle/working", exist_ok=True)
gap = np.zeros(int(SR * 0.28), dtype=np.float32)
for it in JOB["items"]:
    parts = []
    style_now = it.get("style") or STYLE        # a Quran verse has its own calm, reverent style
    for c in clauses(it["text"]):
        best, bs, bh = None, -9, ""
        letters = max(len(re.sub(r"\s", "", strip(c))), 3)
        expect = max(1.0, letters * 0.11 + 0.6)       # mournful pace is slow; much longer than this = stray sounds
        for seed in (7, 11, 23, 41, 59, 73):
            torch.manual_seed(seed)
            w = model.generate(text=(f"({style_now})" if style_now else "") + c, reference_wav_path="/tmp/ref.wav",
                               cfg_value=2.0, inference_timesteps=16)   # more steps: cleaner sound
            x = trim(np.asarray(w, dtype=np.float32))
            try:
                sc, heard = score(x, c)
            except Exception as e:
                print("score failed:", repr(e)[:120], flush=True); sc, heard = 0.5, ""
            if len(x) / SR > 1.8 * expect:
                sc -= 0.3
            if sc > bs:
                best, bs, bh = x, sc, heard
            if sc >= 0.95:
                break
        print(f"clause {bs:.2f}: {c[:30]} | heard: {bh[:40]}", flush=True)
        LOG.append({"text": c, "score": round(bs, 3), "heard": bh, "sec": round(len(best) / SR, 2)})
        parts += [best, gap]
    sf.write(f"/kaggle/working/slide_{it['i']}.wav", np.concatenate(parts), SR)
json.dump(LOG, open("/kaggle/working/chunks.json", "w"), ensure_ascii=False)
print("DONE")
