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


def _ref(tone):
    if tone not in _refs:
        from telegram_api import download
        voices = json.load(open(os.path.join(_HERE, "..", "content", "voice_ref.json")))["voices"]
        raw, wav = f"/tmp/ref{tone}.oga", f"/tmp/ref{tone}.wav"
        download(voices[tone - 1]["file_id"], raw)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-ar", "24000", "-ac", "1",
                        "-af", "highpass=f=70,lowpass=f=10000,silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18",
                        "-t", "20", wav], check=True)
        _refs[tone] = wav
    return _refs[tone]


def synth_clone(text, out_wav, tone=2, tashkeel=True):
    import torch
    import torchaudio as ta
    model = _load()
    ref = _ref(tone)
    if not tashkeel:
        text = strip_tashkeel(text)
    gap = torch.zeros(1, int(model.sr * 0.3))
    parts = []
    for c in clauses(text):
        torch.manual_seed(7)
        w = model.generate(c, language_id="ar", audio_prompt_path=ref,
                           exaggeration=0.4, cfg_weight=0.5, temperature=0.7)
        parts += [w.cpu(), gap]
    ta.save(out_wav, torch.cat(parts, dim=1), model.sr)
