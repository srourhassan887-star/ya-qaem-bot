# Runs INSIDE a private Kaggle GPU notebook (script kernel). Generates the voice-over with OmniVoice.
import base64, json, os, re, subprocess, sys

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "omnivoice", "faster-whisper"], check=True)
import difflib
import torch
import torchaudio as ta
from omnivoice import OmniVoice

JOB = json.loads(base64.b64decode("__JOB_B64__").decode("utf-8"))
open("/tmp/ref.ogg", "wb").write(base64.b64decode("__REF_B64__"))
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/ref.ogg", "-ar", "24000", "-ac", "1",
                "-af", "highpass=f=70,silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18",
                "-t", "15", "/tmp/ref.wav"], check=True)
SR = 24000
dev = "cuda" if torch.cuda.is_available() else "cpu"
model = OmniVoice.from_pretrained("k2-fsa/OmniVoice", device_map=dev, dtype=torch.float16 if dev == "cuda" else torch.float32)
from faster_whisper import WhisperModel
asr = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=4)  # GPU build needs libcublas12, missing on Kaggle


def strip(t): return re.sub(r"[ً-ٰٟـ]", "", t)
def norm(t):
    t = re.sub(r"[^ء-ي\s]", " ", strip(t))
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")
    return re.sub(r"\s+", " ", t).strip()
def clauses(t): return [c.strip() for c in re.split(r"(?<=[.:،؟!])\s+", t) if c.strip()]
def chunks(t, n=9):
    out = []
    for c in clauses(t):
        w = c.split()
        out += [" ".join(w[k:k + n]) for k in range(0, len(w), n)]
    return out
def hear(w):
    # w: (1, N) tensor at SR. Pass a numpy array so faster-whisper never needs PyAV (broken on Kaggle).
    x = ta.functional.resample(w.float().cpu(), SR, 16000).squeeze(0).numpy()
    return asr.transcribe(x, language="ar", beam_size=1)
def score(w, text):
    segs, _ = hear(w)
    heard = norm(" ".join(s.text for s in segs))
    r = difflib.SequenceMatcher(None, heard, norm(text)).ratio()
    if len(heard.split()) > 1.3 * max(len(norm(text).split()), 1): r -= 0.3  # extra filler words
    return r
def trim(w):
    x = w.squeeze(0); env = x.abs(); peak = float(env.max()) or 1.0
    idx = (env > 0.03 * peak).nonzero()
    if len(idx) == 0: return w
    a = max(int(idx[0]) - int(0.02 * SR), 0); b = min(int(idx[-1]) + int(0.05 * SR), len(x))
    y = x[a:b].clone(); fi, fo = int(0.01 * SR), int(0.05 * SR)
    if len(y) > fi + fo:
        y[:fi] *= torch.linspace(0, 1, fi); y[-fo:] *= torch.linspace(1, 0, fo)
    return y.unsqueeze(0)

# Measure how fast the reference voice speaks (seconds per letter, diacritics ignored) so we can
# give OmniVoice an explicit duration: its own estimate counts harakat as letters and stretches
# the clip, which makes it pad each word with extra syllables ("la la").
_rw, _ = ta.load("/tmp/ref.wav")
REF_DUR = _rw.shape[1] / SR
_segs, _ = hear(_rw)
REF_TEXT = " ".join(x.text for x in _segs).strip()
REF_LEN = max(len(re.sub(r"\s", "", strip(REF_TEXT))), 8)
RATE = REF_DUR / REF_LEN
print("ref:", REF_TEXT[:60], "| sec/letter", round(RATE, 3), flush=True)
LOG = []

os.makedirs("/kaggle/working", exist_ok=True)
gap = torch.zeros(1, int(SR * 0.22))
for item in JOB["items"]:
    parts = []
    for c in chunks(item["text"]):
        best, bs = None, -1
        letters = max(len(re.sub(r"\s", "", strip(c))), 3)
        for k, f in enumerate((1.0, 1.12, 0.9, 1.05)):
            dur = RATE * letters * f + 0.25
            a = model.generate(text=c, ref_audio="/tmp/ref.wav", ref_text=REF_TEXT, language="ar", duration=dur)
            w = torch.as_tensor(a[0] if isinstance(a, (list, tuple)) else a).float().cpu()
            if w.dim() == 1: w = w.unsqueeze(0)
            w = trim(w)
            try: sc = score(w, c)
            except Exception as e:
                print("score failed:", repr(e)[:120], flush=True); sc = 0.5
            if w.shape[1] / SR > dur * 1.5: sc -= 0.3
            if sc > bs: best, bs = w, sc
            if sc >= 0.92: break
        print(f"chunk {bs:.2f} dur~{dur:.1f}s: {c[:30]}", flush=True)
        LOG.append({"text": c, "score": round(bs, 3), "target_sec": round(dur, 2), "got_sec": round(best.shape[1] / SR, 2)})
        parts += [best, gap]
    ta.save(f"/kaggle/working/slide_{item['i']}.wav", torch.cat(parts, dim=1), SR)
json.dump(LOG, open("/kaggle/working/chunks.json", "w"), ensure_ascii=False)
print("DONE")
