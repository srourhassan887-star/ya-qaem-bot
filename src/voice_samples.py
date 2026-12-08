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
    ("A حامد (سعودي)", "ar-SA-HamedNeural", "-10Hz", 0.80, 8, 0.10),
    ("B باسل (عراقي)", "ar-IQ-BasselNeural", "-10Hz", 0.80, 8, 0.10),
    ("C معاذ (قطري)", "ar-QA-MoazNeural", "-10Hz", 0.80, 8, 0.10),
    ("D عبدالله (عُماني)", "ar-OM-AbdullahNeural", "-10Hz", 0.80, 8, 0.10),
    ("E تيم (أردني)", "ar-JO-TaimNeural", "-10Hz", 0.80, 8, 0.10),
    ("F فهد (كويتي)", "ar-KW-FahedNeural", "-10Hz", 0.80, 8, 0.10),
]


async def main():
    chat = os.environ["TELEGRAM_CHAT_ID"]
    call("sendMessage", {"chat_id": chat, "text": "🎙 عينات جديدة بدون لكنة لبنانية، أبطأ وأثخن وبصدى خفيف. اسمع A إلى F وأخبرني أيها تريد."})
    for i, (label, voice, pitch, deepen, bass, echo) in enumerate(VARIANTS, 1):
        raw, out = f"/tmp/f{i}_raw.mp3", f"/tmp/f{i}.mp3"
        try:
            await edge_tts.Communicate(TEXT, voice, rate="-16%", pitch=pitch).save(raw)
        except Exception as e:
            print("skip", voice, e); continue
        polish(raw, out, deepen, bass, echo)
        with open(out, "rb") as f:
            call("sendAudio", {"chat_id": chat, "title": label, "caption": label}, files={"audio": f})


asyncio.run(main())
