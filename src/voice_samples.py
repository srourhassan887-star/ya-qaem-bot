"""Send Fahed-voice variants (light / medium / thick) to Telegram so you can pick the depth."""
import asyncio
import os
import sys

import edge_tts

sys.path.insert(0, os.path.dirname(__file__))
from render import polish  # noqa: E402
from telegram_api import call  # noqa: E402

VOICE = "ar-KW-FahedNeural"
TEXT = ("بِسْمِ اللهِ الرَّحْمَنِ الرَّحِيمِ. قَالَ رَسُولُ اللهِ صَلَّى اللهُ عَلَيْهِ وَآلِهِ وَسَلَّمَ: "
        "إِنِّي تَارِكٌ فِيكُمُ الثَّقَلَيْنِ: كِتَابَ اللهِ وَعِتْرَتِي أَهْلَ بَيْتِي.")
# (label, edge pitch, deepen, bass dB, echo)
VARIANTS = [
    ("A خفيف", "-3Hz", 0.97, 3, 0.10),
    ("B متوسط", "-8Hz", 0.94, 5, 0.10),
    ("C ثخين", "-14Hz", 0.90, 7, 0.10),
    ("D ثخين بدون صدى", "-14Hz", 0.90, 7, 0.0),
]


async def main():
    chat = os.environ["TELEGRAM_CHAT_ID"]
    call("sendMessage", {"chat_id": chat, "text": f"🎙 صوت {VOICE}: اسمع الدرجات A و B و C و D واخبرني أيها تريد."})
    for i, (label, pitch, deepen, bass, echo) in enumerate(VARIANTS, 1):
        raw, out = f"/tmp/f{i}_raw.mp3", f"/tmp/f{i}.mp3"
        await edge_tts.Communicate(TEXT, VOICE, rate="-10%", pitch=pitch).save(raw)
        polish(raw, out, deepen, bass, echo)
        with open(out, "rb") as f:
            call("sendAudio", {"chat_id": chat, "title": label, "caption": label}, files={"audio": f})


asyncio.run(main())
