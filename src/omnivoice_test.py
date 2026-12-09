"""Test OmniVoice (k2-fsa) zero-shot cloning of the owner's voice on CPU."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
from telegram_api import call, download  # noqa: E402
from render import to_spoken  # noqa: E402

BASE = ("بسم الله الرحمن الرحيم. قال رسول الله صلى الله عليه وآله وسلم: "
        "إني تارك فيكم الثقلين: كتاب الله وعترتي أهل بيتي. اللهم صل على محمد وآل محمد.")
TASH = ("بِسْمِ اللهِ الرَّحْمَنِ الرَّحِيمِ. قَالَ رَسُولُ اللهِ صلى الله عليه وآله وسلم: "
        "إِنِّي تَارِكٌ فِيكُمُ الثَّقَلَيْنِ: كِتَابَ اللهِ وَعِتْرَتِي أَهْلَ بَيْتِي. اللهم صل على محمد وآل محمد.")
chat = os.environ["TELEGRAM_CHAT_ID"]
voices = json.load(open(os.path.join(os.path.dirname(__file__), "..", "content", "voice_ref.json")))["voices"]
call("sendMessage", {"chat_id": chat, "text": "⏳ تجربة OmniVoice (استنساخ بدون Edge) على نبرتيك."})

import torch  # noqa: E402
import torchaudio as ta  # noqa: E402
from omnivoice import OmniVoice  # noqa: E402

model = OmniVoice.from_pretrained("k2-fsa/OmniVoice", device_map="cpu", dtype=torch.float32)
for i, v in enumerate(voices, 1):
    ref = f"/tmp/ref{i}.wav"
    download(v["file_id"], f"/tmp/ref{i}.oga")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"/tmp/ref{i}.oga", "-ar", "24000", "-ac", "1",
                    "-af", "highpass=f=70,silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18",
                    "-t", "15", ref], check=True)
    for tag, text in (("بدون تشكيل", BASE), ("بتشكيل", TASH)):
        audio = model.generate(text=text, ref_audio=ref)
        wav = audio[0] if isinstance(audio, (list, tuple)) else audio
        ta.save("/tmp/o.wav", wav.cpu(), 24000)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/o.wav", "-af", "adeclick,afftdn=nr=12:nf=-28", "/tmp/o.mp3"], check=True)
        label = f"OmniVoice {v['name']} - {tag}"
        with open("/tmp/o.mp3", "rb") as f:
            call("sendAudio", {"chat_id": chat, "title": label, "caption": label}, files={"audio": f})
