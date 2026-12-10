# Runs INSIDE a private Kaggle GPU notebook. Generates the voice-over with Chatterbox (multilingual), cloned voice.
import base64, json, os, re, subprocess, sys
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "faster-whisper"], check=True)
# chatterbox pins old numpy (unbuildable on py3.13): install without deps, then its light runtime deps
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "chatterbox-tts"], check=False)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "conformer", "diffusers", "resemble-perth", "s3tokenizer",
                "pykakasi", "omegaconf", "safetensors", "transformers", "librosa"], check=False)
import difflib
import torch
import torchaudio as ta
from chatterbox.mtl_tts import ChatterboxMultilingualTTS

JOB = json.loads(base64.b64decode("__JOB_B64__").decode("utf-8"))
open("/tmp/ref.ogg", "wb").write(base64.b64decode("__REF_B64__"))
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/ref.ogg", "-ar", "24000", "-ac", "1",
                "-af", "highpass=f=70,silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18",
                "-t", "15", "/tmp/ref.wav"], check=True)
SR = 24000
cb = ChatterboxMultilingualTTS.from_pretrained(device="cuda")
from faster_whisper import WhisperModel
asr = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=4)

def strip(t): return re.sub(r"[ً-ٰٟـ]", "", t)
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
def score(w, text):
    x = ta.functional.resample(w.float().cpu(), SR, 16000).squeeze(0).numpy()
    segs, _ = asr.transcribe(x, language="ar", beam_size=1)
    heard = norm(" ".join(s.text for s in segs))
    r = difflib.SequenceMatcher(None, heard, norm(text)).ratio()
    if len(heard.split()) > 1.3 * max(len(norm(text).split()), 1): r -= 0.3
    return r
def trim(w):
    x = w.squeeze(0); env = x.abs(); peak = float(env.max()) or 1.0
    idx = (env > 0.06 * peak).nonzero()
    if len(idx) == 0: return w
    a = max(int(idx[0]) - int(0.02 * SR), 0); b = min(int(idx[-1]) + int(0.04 * SR), len(x))
    y = x[a:b].clone(); fi, fo = int(0.01 * SR), int(0.05 * SR)
    if len(y) > fi + fo:
        y[:fi] *= torch.linspace(0, 1, fi); y[-fo:] *= torch.linspace(1, 0, fo)
    return y.unsqueeze(0)

LOG = []
os.makedirs("/kaggle/working", exist_ok=True)
gap = torch.zeros(1, int(SR * 0.22))
for item in JOB["items"]:
    parts = []
    for c in chunks(item["text"]):
        best, bs = None, -1
        for seed in (7, 11, 23, 41, 59, 73):
            torch.manual_seed(seed)
            w = cb.generate(c, language_id="ar", audio_prompt_path="/tmp/ref.wav",
                            exaggeration=0.4, cfg_weight=0.5, temperature=0.6)
            w = torch.as_tensor(w).float().cpu()
            if w.dim() == 1: w = w.unsqueeze(0)
            if cb.sr != SR: w = ta.functional.resample(w, cb.sr, SR)
            w = trim(w)
            try: sc = score(w, c)
            except Exception as e:
                print("score failed:", repr(e)[:120], flush=True); sc = 0.5
            letters = max(len(re.sub(r"\s", "", strip(c))), 3)
            exp = max(1.2, letters * 0.085 + 0.5)
            if w.shape[1] / SR > 1.5 * exp: sc -= 0.3     # stretched clip = stray noises/hallucinated tail
            if sc > bs: best, bs = w, sc
            if sc >= 0.92: break
        print(f"chunk {bs:.2f}: {c[:30]}", flush=True)
        LOG.append({"text": c, "score": round(bs, 3), "got_sec": round(best.shape[1] / SR, 2)})
        parts += [best, gap]
    ta.save(f"/kaggle/working/slide_{item['i']}.wav", torch.cat(parts, dim=1), SR)
json.dump(LOG, open("/kaggle/working/chunks.json", "w"), ensure_ascii=False)
print("DONE")
