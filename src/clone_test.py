"""Clone the owner's voice (Telegram voice notes) with Chatterbox; best-of-N takes verified by Whisper."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
from telegram_api import call  # noqa: E402
from clone_tts import synth_clone  # noqa: E402

TEXT = ("بِسْمِ اللهِ الرَّحْمَنِ الرَّحِيمِ. قَالَ رَسُولُ اللهِ صلى الله عليه وآله وسلم: "
        "إِنِّي تَارِكٌ فِيكُمُ الثَّقَلَيْنِ: كِتَابَ اللهِ وَعِتْرَتِي أَهْلَ بَيْتِي.")
chat = os.environ["TELEGRAM_CHAT_ID"]
voices = json.load(open(os.path.join(os.path.dirname(__file__), "..", "content", "voice_ref.json")))["voices"]
call("sendMessage", {"chat_id": chat, "text": "⏳ استنساخ صوتك الصافي (بدون Edge) بأخذ عدة محاولات لكل جملة واختيار الأنظف."})
for i, v in enumerate(voices, 1):
    wav, mp3 = f"/tmp/c{i}.wav", f"/tmp/c{i}.mp3"
    synth_clone(TEXT, wav, tone=i, tashkeel=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-af", "adeclick,afftdn=nr=14:nf=-28", mp3], check=True)
    with open(mp3, "rb") as f:
        call("sendAudio", {"chat_id": chat, "title": v["name"], "caption": v["name"] + " - أفضل محاولات"}, files={"audio": f})
