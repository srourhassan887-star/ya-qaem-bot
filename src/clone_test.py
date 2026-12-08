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
fid = json.load(open(ref_json))["file_id"]
download(fid, "/tmp/ref.oga")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/ref.oga", "-ar", "24000", "-ac", "1", "/tmp/ref.wav"], check=True)
call("sendMessage", {"chat_id": chat, "text": "⏳ بدأ استنساخ صوتك (Chatterbox). قد يستغرق عدة دقائق."})

import torch  # noqa: E402
import torchaudio as ta  # noqa: E402
from chatterbox.mtl_tts import ChatterboxMultilingualTTS  # noqa: E402

model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
for i, (label, exag, cfg) in enumerate([("صوتك - هادئ", 0.4, 0.5), ("صوتك - أكثر خشوعاً", 0.7, 0.3)], 1):
    wav = model.generate(TEXT, language_id="ar", audio_prompt_path="/tmp/ref.wav", exaggeration=exag, cfg_weight=cfg)
    ta.save(f"/tmp/c{i}.wav", wav, model.sr)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"/tmp/c{i}.wav", f"/tmp/c{i}.mp3"], check=True)
    with open(f"/tmp/c{i}.mp3", "rb") as f:
        call("sendAudio", {"chat_id": chat, "title": label, "caption": label}, files={"audio": f})
