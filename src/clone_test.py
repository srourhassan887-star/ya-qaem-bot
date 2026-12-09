"""Clone the owner's voice (from the Telegram voice note) with Chatterbox Multilingual and send a test clip."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
from telegram_api import call, download  # noqa: E402

TEXT = ("بِسْمِ اللهِ الرَّحْمَنِ الرَّحِيمِ. قَالَ رَسُولُ اللهِ صَلَّى اللهُ عَلَيْهِ وَآلِهِ وَسَلَّمَ: "
        "إِنِّي تَارِكٌ فِيكُمُ الثَّقَلَيْنِ: كِتَابَ اللهِ وَعِتْرَتِي أَهْلَ بَيْتِي.")
chat = os.environ["TELEGRAM_CHAT_ID"]
ref_json = os.path.join(os.path.dirname(__file__), "..", "content", "voice_ref.json")
voices = json.load(open(ref_json))["voices"]
call("sendMessage", {"chat_id": chat, "text": f"⏳ بدأ الاستنساخ لـ {len(voices)} نبرة (Chatterbox). قد يستغرق عدة دقائق."})

import torch  # noqa: E402
import torchaudio as ta  # noqa: E402
from chatterbox.mtl_tts import ChatterboxMultilingualTTS  # noqa: E402

model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
for i, v in enumerate(voices, 1):
    download(v["file_id"], f"/tmp/ref{i}.oga")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"/tmp/ref{i}.oga", "-ar", "24000", "-ac", "1", f"/tmp/ref{i}.wav"], check=True)
    wav = model.generate(TEXT, language_id="ar", audio_prompt_path=f"/tmp/ref{i}.wav", exaggeration=0.5, cfg_weight=0.4)
    ta.save(f"/tmp/c{i}.wav", wav, model.sr)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"/tmp/c{i}.wav", f"/tmp/c{i}.mp3"], check=True)
    with open(f"/tmp/c{i}.mp3", "rb") as f:
        call("sendAudio", {"chat_id": chat, "title": v["name"], "caption": v["name"]}, files={"audio": f})
