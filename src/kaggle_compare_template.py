# Runs INSIDE Kaggle GPU: same sentences with OmniVoice (2 settings) and Chatterbox, for A/B listening.
import base64, json, os, re, subprocess, sys
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "omnivoice"], check=True)
# chatterbox pins old numpy (unbuildable on py3.13): install without deps, then its light runtime deps
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "chatterbox-tts"], check=False)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "conformer", "diffusers", "resemble-perth", "s3tokenizer",
                "pykakasi", "omegaconf", "safetensors", "transformers", "librosa"], check=False)
import torch, torchaudio as ta

open("/tmp/ref.ogg", "wb").write(base64.b64decode("__REF_B64__"))
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/ref.ogg", "-ar", "24000", "-ac", "1",
                "-af", "highpass=f=70,silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18",
                "-t", "15", "/tmp/ref.wav"], check=True)
TEXTS = json.loads(base64.b64decode("__TEXTS_B64__").decode("utf-8"))
os.makedirs("/kaggle/working", exist_ok=True)
def strip(t): return re.sub(r"[ً-ٰٟـ]", "", t)
def save(name, w, sr):
    w = torch.as_tensor(w).float().cpu()
    if w.dim() == 1: w = w.unsqueeze(0)
    ta.save(f"/kaggle/working/{name}.wav", w, sr)

try:
    from omnivoice import OmniVoice
    m = OmniVoice.from_pretrained("k2-fsa/OmniVoice", device_map="cuda", dtype=torch.float16)
    for i, t in enumerate(TEXTS):
        a = m.generate(text=t, ref_audio="/tmp/ref.wav")  # plain defaults, diacritics kept
        save(f"A{i}_omni_default", a[0] if isinstance(a, (list, tuple)) else a, 24000)
        a = m.generate(text=strip(t), ref_audio="/tmp/ref.wav")  # no diacritics at all
        save(f"B{i}_omni_nodiacritics", a[0] if isinstance(a, (list, tuple)) else a, 24000)
    del m; torch.cuda.empty_cache()
except Exception as e:
    print("omnivoice failed", repr(e)[:300], flush=True)

try:
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    cb = ChatterboxMultilingualTTS.from_pretrained(device="cuda")
    for i, t in enumerate(TEXTS):
        for tag, txt in (("nodiacritics", strip(t)), ("diacritics", t)):
            torch.manual_seed(7)
            w = cb.generate(txt, language_id="ar", audio_prompt_path="/tmp/ref.wav",
                            exaggeration=0.4, cfg_weight=0.5, temperature=0.6)
            save(f"C{i}_chatterbox_{tag}", w, cb.sr)
except Exception as e:
    print("chatterbox failed", repr(e)[:300], flush=True)
print("DONE")
