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
asr = WhisperModel("small", device=dev, compute_type="float16" if dev == "cuda" else "int8")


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
def score(path, text):
    segs, _ = asr.transcribe(path, language="ar", beam_size=1)
    return difflib.SequenceMatcher(None, norm(" ".join(s.text for s in segs)), norm(text)).ratio()
def trim(w):
    x = w.squeeze(0); env = x.abs(); peak = float(env.max()) or 1.0
    idx = (env > 0.03 * peak).nonzero()
    if len(idx) == 0: return w
    a = max(int(idx[0]) - int(0.02 * SR), 0); b = min(int(idx[-1]) + int(0.05 * SR), len(x))
    y = x[a:b].clone(); fi, fo = int(0.01 * SR), int(0.05 * SR)
    if len(y) > fi + fo:
        y[:fi] *= torch.linspace(0, 1, fi); y[-fo:] *= torch.linspace(1, 0, fo)
    return y.unsqueeze(0)

os.makedirs("/kaggle/working", exist_ok=True)
gap = torch.zeros(1, int(SR * 0.22))
for item in JOB["items"]:
    parts = []
    for c in chunks(item["text"]):
        best, bs = None, -1
        for _ in range(3):
            a = model.generate(text=c, ref_audio="/tmp/ref.wav")
            w = torch.as_tensor(a[0] if isinstance(a, (list, tuple)) else a).float().cpu()
            if w.dim() == 1: w = w.unsqueeze(0)
            w = trim(w); ta.save("/tmp/t.wav", w, SR)
            try: sc = score("/tmp/t.wav", c)
            except Exception: sc = 1.0
            if sc > bs: best, bs = w, sc
            if sc >= 0.9: break
        print(f"chunk {bs:.2f}: {c[:30]}", flush=True)
        parts += [best, gap]
    ta.save(f"/kaggle/working/slide_{item['i']}.wav", torch.cat(parts, dim=1), SR)
print("DONE")
