"""Send Fahed-voice variants (light / medium / thick) to Telegram so you can pick the depth."""
import asyncio
import os
import sys

import edge_tts

sys.path.insert(0, os.path.dirname(__file__))
from render import polish  # noqa: E402
from telegram_api import call  # noqa: E402

TEXT = ("بِسْمِ اللهِ الرَّحْمَنِ الرَّحِيمِ. قَالَ رَسُولُ اللهِ صَلَّى اللهُ عَلَيْهِ وَآلِهِ وَسَلَّمَ: "
        "إِنِّي تَارِكٌ فِيكُمُ الثَّقَلَيْنِ: كِتَابَ اللهِ وَعِتْرَتِي أَهْلَ بَيْتِي.")
# (label, voice, edge pitch, deepen, bass dB, echo)
VARIANTS = [
    ("A فهد ثخين", "ar-KW-FahedNeural", "-10Hz", 0.86, 7, 0.08),
    ("B فهد ثخين جداً", "ar-KW-FahedNeural", "-12Hz", 0.80, 9, 0.08),
    ("C حامد (سعودي) ثخين", "ar-SA-HamedNeural", "-10Hz", 0.86, 7, 0.08),
    ("D شاكر (مصري) ثخين", "ar-EG-ShakirNeural", "-10Hz", 0.86, 7, 0.08),
    ("E حمدان (إماراتي) ثخين", "ar-AE-HamdanNeural", "-10Hz", 0.86, 7, 0.08),
    ("F عمر (لبناني) ثخين", "ar-LB-RamiNeural", "-10Hz", 0.86, 7, 0.08),
]


async def main():
    chat = os.environ["TELEGRAM_CHAT_ID"]
    call("sendMessage", {"chat_id": chat, "text": "🎙 عينات جديدة (تم إصلاح خلل كان يرفع الصوت ويجعله رفيعاً). اسمع A إلى F وأخبرني أيها تريد."})
    for i, (label, voice, pitch, deepen, bass, echo) in enumerate(VARIANTS, 1):
        raw, out = f"/tmp/f{i}_raw.mp3", f"/tmp/f{i}.mp3"
        try:
            await edge_tts.Communicate(TEXT, voice, rate="-10%", pitch=pitch).save(raw)
        except Exception as e:
            print("skip", voice, e); continue
        polish(raw, out, deepen, bass, echo)
        with open(out, "rb") as f:
            call("sendAudio", {"chat_id": chat, "title": label, "caption": label}, files={"audio": f})


asyncio.run(main())
