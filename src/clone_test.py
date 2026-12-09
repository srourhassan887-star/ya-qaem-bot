"""Pronunciation test for honorific phrases (especially 'الله') with the owner's cloned voice."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
from telegram_api import call  # noqa: E402
from clone_tts import synth_clone  # noqa: E402
from render import to_spoken  # noqa: E402

BASE = "قَالَ رَسُولُ اللهِ صلى الله عليه وآله وسلم. اللهم صل على محمد وآل محمد. عجل الله فرجه الشريف."
chat = os.environ["TELEGRAM_CHAT_ID"]
voices = json.load(open(os.path.join(os.path.dirname(__file__), "..", "content", "voice_ref.json")))["voices"]
variants = [
    ("أ مشكّلة بالكامل", to_spoken(BASE, honorific="tashkeel")),
    ("ب بدون تشكيل", to_spoken(BASE, honorific="plain")),
    ("ج الله بحركة مفتوحة", to_spoken(BASE, honorific="tashkeel").replace("اللَّهُ", "اللّٰهُ").replace("اللَّهُمَّ", "اللّٰهُمَّ")),
]
call("sendMessage", {"chat_id": chat, "text": "⏳ اختبار نطق كلمة الله والصلوات بصوتك: 3 صيغ مكتوبة لكل نبرة."})
for i, v in enumerate(voices, 1):
    for tag, text in variants:
        wav, mp3 = "/tmp/t.wav", "/tmp/t.mp3"
        synth_clone(text, wav, tone=i, tashkeel=True, takes=4, good=0.92)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-af", "adeclick,afftdn=nr=14:nf=-28", mp3], check=True)
        label = f"{v['name']} - {tag}"
        with open(mp3, "rb") as f:
            call("sendAudio", {"chat_id": chat, "title": label, "caption": label}, files={"audio": f})
