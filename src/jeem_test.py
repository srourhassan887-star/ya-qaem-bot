"""Test: how the cloned voice says ج (hard Egyptian g vs Levantine j/zh) and how much hiss is left.
Writes wavs to /tmp/jt and prints the phonemes a phoneme recognizer hears. Sends nothing to Telegram."""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
import clone_tts

ENGINE = sys.argv[1]           # clone | omnivoice
OUT = "/tmp/jt"
os.makedirs(OUT, exist_ok=True)
TEXTS = {"sajjad": "الْإِمَامُ السَّجَّادُ", "jaa": "جَاءَ أَبُو حَمْزَةَ", "ajr": "عَظَّمَ اللَّهُ أُجُورَكُمْ"}
SUBS = {"j": "ج", "dj": "دْج", "zh": "ژ", "ch": "چ"}


def ref_variant(tone, clean):
    """Reference voice note, optionally denoised before cloning."""
    w = clone_tts._ref(tone)
    if not clean:
        return w
    out = w.replace(".wav", "_clean.wav")
    if not os.path.exists(out):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", w, "-af",
                        "afftdn=nr=20:nf=-35,highpass=f=80,lowpass=f=9000", out], check=True)
    return out


jobs = []
for tk, t in TEXTS.items():
    for sk, s in SUBS.items():
        if sk != "j" and "ج" not in t:
            continue
        jobs.append((f"{tk}_{sk}_raw", t.replace("ج", s), False))
    jobs.append((f"{tk}_j_cleanref", t, True))

if ENGINE == "clone":
    import torch, torchaudio as ta
    m = clone_tts._load()
    for name, text, clean in jobs:
        ref = ref_variant(2, clean)
        torch.manual_seed(7)
        w = m.generate(text, language_id="ar", audio_prompt_path=ref, exaggeration=0.4, cfg_weight=0.5, temperature=0.6).cpu()
        ta.save(f"{OUT}/{ENGINE}_{name}.wav", w, m.sr)
        print("made", name, flush=True)
else:
    import torch, torchaudio as ta
    m = clone_tts._omni_model()
    for name, text, clean in jobs:
        ref = ref_variant(2, clean)
        a = m.generate(text=text, ref_audio=ref)
        w = a[0] if isinstance(a, (list, tuple)) else a
        w = torch.as_tensor(w).float().cpu()
        if w.dim() == 1:
            w = w.unsqueeze(0)
        ta.save(f"{OUT}/{ENGINE}_{name}.wav", w, 24000)
        print("made", name, flush=True)
