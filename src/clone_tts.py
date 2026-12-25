"""Voice-cloned TTS (Chatterbox Multilingual) using the owner's saved Telegram voice notes."""
import json
import os
import re
import subprocess

_HERE = os.path.dirname(__file__)
_model = None
_refs = {}


def strip_tashkeel(t):
    return re.sub(r"[ً-ٰٟـ]", "", t)


def clauses(t):
    return [c.strip() for c in re.split(r"(?<=[.:،؟!])\s+", t) if c.strip()]


def _load():
    global _model
    if _model is None:
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        _model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    return _model


def _ref(tone, clean=False):
    key = (tone, clean)
    if key not in _refs:
        from telegram_api import download
        voices = json.load(open(os.path.join(_HERE, "..", "content", "voice_ref.json")))["voices"]
        raw, wav = f"/tmp/ref{tone}.oga", f"/tmp/ref{tone}{'_clean' if clean else ''}.wav"
        if not os.path.exists(raw):
            download(voices[tone - 1]["file_id"], raw)
        # clean=True: denoise the voice note first, so the clone copies less hiss (and, in tests, said ج as j, not g)
        af = "highpass=f=70,lowpass=f=10000,silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18"
        if clean:
            af = "afftdn=nr=20:nf=-35,highpass=f=80,lowpass=f=9000,silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-ar", "24000", "-ac", "1",
                        "-af", af, "-t", "20", wav], check=True)
        _refs[key] = wav
    return _refs[key]


_asr = None


def _norm(t):
    t = strip_tashkeel(t)
    t = re.sub(r"[^\u0621-\u064A\s]", " ", t)
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")
    return re.sub(r"\s+", " ", t).strip()


def _score(wav_path, text):
    """Similarity (0-1) between what the model said (Whisper) and the intended text."""
    global _asr
    import difflib
    from faster_whisper import WhisperModel
    if _asr is None:
        _asr = WhisperModel("small", device="cpu", compute_type="int8")
    segs, _ = _asr.transcribe(wav_path, language="ar", beam_size=1, vad_filter=False)
    heard = _norm(" ".join(x.text for x in segs))
    return difflib.SequenceMatcher(None, heard, _norm(text)).ratio()


_ph = None


def _phonemes(wav_path):
    """IPA phonemes a phoneme recognizer hears (used to catch the Egyptian hard g for ج)."""
    global _ph
    import torch
    import torchaudio as ta
    if _ph is None:
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        name = "facebook/wav2vec2-lv-60-espeak-cv-ft"
        _ph = (Wav2Vec2Processor.from_pretrained(name), Wav2Vec2ForCTC.from_pretrained(name).eval())
    proc, m = _ph
    w, sr = ta.load(wav_path)
    x = ta.functional.resample(w.mean(0), sr, 16000)
    with torch.no_grad():
        ids = m(proc(x.numpy(), sampling_rate=16000, return_tensors="pt").input_values).logits.argmax(-1)
    return proc.batch_decode(ids)[0]


def _jeem_ok(wav_path, text):
    """True when a clause with ج is not said with a hard g (Egyptian). Clauses without ج always pass."""
    if "ج" not in text:
        return True
    try:
        ph = _phonemes(wav_path).split()
    except Exception as e:      # recognizer unavailable: don't block the video
        print("jeem check skipped:", repr(e)[:120], flush=True)
        return True
    if "ق" not in text and "ɡ" in ph:
        return False
    return any(p in ("dʒ", "ʒ", "ʃ", "d͡ʒ") for p in ph)


def synth_clone(text, out_wav, tone=2, tashkeel=True, takes=4, good=0.9, clean_ref=False, jeem_check=False):
    """Generate each clause up to `takes` times and keep the one Whisper hears most like the text
    (this filters out glitchy/garbled takes). With jeem_check, a take that says ج as a hard g loses."""
    import torch
    import torchaudio as ta
    model = _load()
    ref = _ref(tone, clean_ref)
    if not tashkeel:
        text = strip_tashkeel(text)
    gap = torch.zeros(1, int(model.sr * 0.3))
    parts = []
    seeds = (7, 11, 13, 17, 19, 23, 29, 31)
    for c in clauses(text):
        best, best_s = None, -1.0
        check = jeem_check and "ج" in c
        n = len(seeds) if check else takes
        for k, seed in enumerate(seeds[:n]):
            torch.manual_seed(seed)
            # last resort for a stubborn g: spell a mid-word ج as "دْج" (heard as dj in tests)
            say = c
            if check and k >= 6:
                say = re.sub(r"(?<=[\u0621-\u064A\u064B-\u0652])ج", "دْج", c)
            w = model.generate(say, language_id="ar", audio_prompt_path=ref,
                               exaggeration=0.4, cfg_weight=0.5, temperature=0.6).cpu()
            tmp = f"/tmp/take_{tone}.wav"
            ta.save(tmp, w, model.sr)
            sc = _score(tmp, c)
            ok = _jeem_ok(tmp, c) if check else True
            total = sc + (0.0 if ok else -0.5)
            if total > best_s:
                best, best_s = w, total
            if sc >= good and ok:
                break
        print(f"clause score {best_s:.2f}{' (jeem checked)' if check else ''}: {c[:30]}", flush=True)
        parts += [best, gap]
    ta.save(out_wav, torch.cat(parts, dim=1), model.sr)


_omni = None


def _omni_model():
    global _omni
    if _omni is None:
        import torch
        from omnivoice import OmniVoice
        _omni = OmniVoice.from_pretrained("k2-fsa/OmniVoice", device_map="cpu", dtype=torch.float32)
    return _omni


def _chunks(text, max_words=9):
    """Short chunks (sentence/clause, then <= max_words) keep the model steady and avoid stray noises."""
    out = []
    for c in clauses(text):
        words = c.split()
        for k in range(0, len(words), max_words):
            out.append(" ".join(words[k:k + max_words]))
    return out


def _trim(w, sr):
    """Cut leading/trailing low-level noise (the little 'whoosh' at chunk edges) and fade the edges."""
    import torch
    x = w.squeeze(0)
    env = x.abs()
    peak = float(env.max()) or 1.0
    idx = (env > 0.03 * peak).nonzero()
    if len(idx) == 0:
        return w
    a = max(int(idx[0]) - int(0.02 * sr), 0)
    b = min(int(idx[-1]) + int(0.05 * sr), len(x))
    y = x[a:b].clone()
    fi, fo = int(0.01 * sr), int(0.05 * sr)
    if len(y) > fi + fo:
        y[:fi] *= torch.linspace(0, 1, fi)
        y[-fo:] *= torch.linspace(1, 0, fo)
    return y.unsqueeze(0)


def synth_omni(text, out_wav, tone=2, takes=2, good=0.9):
    import torch
    import torchaudio as ta
    model = _omni_model()
    ref = _ref(tone)
    sr = 24000
    gap = torch.zeros(1, int(sr * 0.22))
    parts = []
    for c in _chunks(text):
        best, best_s = None, -1.0
        for _ in range(takes):
            a = model.generate(text=c, ref_audio=ref)
            w = a[0] if isinstance(a, (list, tuple)) else a
            w = torch.as_tensor(w).float().cpu()
            if w.dim() == 1:
                w = w.unsqueeze(0)
            w = _trim(w, sr)
            ta.save(f"/tmp/take_o.wav", w, sr)
            try:
                sc = _score("/tmp/take_o.wav", c)
            except Exception:
                sc = 1.0
            if sc > best_s:
                best, best_s = w, sc
            if sc >= good:
                break
        print(f"omni chunk score {best_s:.2f}: {c[:30]}", flush=True)
        parts += [best, gap]
    ta.save(out_wav, torch.cat(parts, dim=1), sr)
