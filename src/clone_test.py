"""Clone the owner's voice (Telegram voice notes) with Chatterbox Multilingual; short clauses to avoid glitches."""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
from telegram_api import call, download  # noqa: E402

TEXT = ("بِسْمِ اللهِ الرَّحْمَنِ الرَّحِيمِ. قَالَ رَسُولُ اللهِ صَلَّى اللهُ عَلَيْهِ وَآلِهِ وَسَلَّمَ: "
        "إِنِّي تَارِكٌ فِيكُمُ الثَّقَلَيْنِ: كِتَابَ اللهِ وَعِتْرَتِي أَهْلَ بَيْتِي.")
SKIP = {1}  # tones the owner rejected
chat = os.environ["TELEGRAM_CHAT_ID"]
ref_json = os.path.join(os.path.dirname(__file__), "..", "content", "voice_ref.json")
voices = [(i, v) for i, v in enumerate(json.load(open(ref_json))["voices"], 1) if i not in SKIP]


def strip_tashkeel(t):
    return re.sub(r"[ً-ٰٟـ]", "", t)


def clauses(t):
    return [c.strip() for c in re.split(r"(?<=[.:،؟!])\s+", t) if c.strip()]


call("sendMessage", {"chat_id": chat, "text": f"⏳ بدأ الاستنساخ لـ {len(voices)} نبرة بنسختين (مع التشكيل / بدونه) وبمقاطع قصيرة لتفادي الأصوات الغريبة."})

import torch  # noqa: E402
import torchaudio as ta  # noqa: E402
from chatterbox.mtl_tts import ChatterboxMultilingualTTS  # noqa: E402

model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
gap = torch.zeros(1, int(model.sr * 0.35))
for i, v in voices:
    download(v["file_id"], f"/tmp/ref{i}.oga")
    # clean reference: mono 24k, trim silence, light denoise-ish filtering, normalize
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"/tmp/ref{i}.oga", "-ar", "24000", "-ac", "1",
                    "-af", "highpass=f=70,lowpass=f=10000,silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18",
                    "-t", "20", f"/tmp/ref{i}.wav"], check=True)
    for tag, text in (("بتشكيل", TEXT), ("بدون تشكيل", strip_tashkeel(TEXT))):
        parts = []
        for c in clauses(text):
            torch.manual_seed(7)
            w = model.generate(c, language_id="ar", audio_prompt_path=f"/tmp/ref{i}.wav",
                               exaggeration=0.4, cfg_weight=0.5, temperature=0.7)
            parts += [w.cpu(), gap]
        ta.save(f"/tmp/c{i}.wav", torch.cat(parts, dim=1), model.sr)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"/tmp/c{i}.wav", f"/tmp/c{i}.mp3"], check=True)
        label = f'{v["name"]} - {tag}'
        with open(f"/tmp/c{i}.mp3", "rb") as f:
            call("sendAudio", {"chat_id": chat, "title": label, "caption": label}, files={"audio": f})
