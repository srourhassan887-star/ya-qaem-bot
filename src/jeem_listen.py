"""Print phonemes heard in each test wav, and the noise floor (quietest frames) before/after denoise."""
import glob, subprocess, sys
import numpy as np, torch, torchaudio as ta
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

proc = Wav2Vec2Processor.from_pretrained("facebook/wav2vec2-lv-60-espeak-cv-ft")
model = Wav2Vec2ForCTC.from_pretrained("facebook/wav2vec2-lv-60-espeak-cv-ft").eval()


def floor_db(x):
    f = x[: len(x) // 400 * 400].reshape(-1, 400)
    r = np.sqrt((f ** 2).mean(1) + 1e-12)
    return 20 * np.log10(np.percentile(r, 10) + 1e-9), 20 * np.log10(np.percentile(r, 90) + 1e-9)


CHAIN = sys.argv[1] if len(sys.argv) > 1 else "highpass=f=80,adeclick,afftdn=nr=18:nf=-30,agate=threshold=0.012:range=0.15:attack=3:release=150"
for p in sorted(glob.glob("/tmp/jt/*.wav")):
    w, sr = ta.load(p)
    x = ta.functional.resample(w.mean(0), sr, 16000)
    with torch.no_grad():
        ids = model(proc(x.numpy(), sampling_rate=16000, return_tensors="pt").input_values).logits.argmax(-1)
    ph = proc.batch_decode(ids)[0]
    q = p.replace(".wav", ".polished.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", p, "-af", CHAIN, "-ar", "16000", q], check=True)
    y, _ = ta.load(q)
    a, b = floor_db(x.numpy()), floor_db(y.mean(0).numpy())
    print(f"{p.split('/')[-1]:40s} | {ph} | floor raw {a[0]:.0f}dB (speech {a[1]:.0f}) -> polished {b[0]:.0f}dB", flush=True)
