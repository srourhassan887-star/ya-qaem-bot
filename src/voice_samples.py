"""Send a short sample from every Arabic male Edge voice to Telegram, so you can pick one."""
import asyncio
import os
import sys

import edge_tts

sys.path.insert(0, os.path.dirname(__file__))
from render import polish  # noqa: E402
from telegram_api import call  # noqa: E402

TEXT = ("بِسْمِ اللهِ الرَّحْمَنِ الرَّحِيمِ. قَالَ رَسُولُ اللهِ صَلَّى اللهُ عَلَيْهِ وَآلِهِ وَسَلَّمَ: "
        "إِنِّي تَارِكٌ فِيكُمُ الثَّقَلَيْنِ: كِتَابَ اللهِ وَعِتْرَتِي أَهْلَ بَيْتِي.")


async def main():
    chat = os.environ["TELEGRAM_CHAT_ID"]
    voices = [v for v in await edge_tts.list_voices()
              if v["Locale"].startswith("ar-") and v["Gender"] == "Male"]
    call("sendMessage", {"chat_id": chat, "text": f"🎙 {len(voices)} أصوات عربية. اسمعها واخبرني برقم أو اسم الأفضل."})
    for i, v in enumerate(voices, 1):
        raw, out = f"/tmp/v{i}_raw.mp3", f"/tmp/v{i}.mp3"
        try:
            await edge_tts.Communicate(TEXT, v["ShortName"], rate="-10%", pitch="-3Hz").save(raw)
            polish(raw, out)
            with open(out, "rb") as f:
                call("sendAudio", {"chat_id": chat, "title": f"{i}. {v['ShortName']}",
                                   "caption": f"{i}. {v['ShortName']}"}, files={"audio": f})
        except Exception as e:
            print("skip", v["ShortName"], e)


asyncio.run(main())
