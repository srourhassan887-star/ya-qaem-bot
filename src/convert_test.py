"""Edge TTS (clean fusha pronunciation) -> OpenVoice tone-color conversion to the owner's voice."""
import asyncio
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
from telegram_api import call, download  # noqa: E402

TEXT = ("بِسْمِ اللهِ الرَّحْمَنِ الرَّحِيمِ. قَالَ رَسُولُ اللهِ صلى الله عليه وآله وسلم: "
        "إِنِّي تَارِكٌ فِيكُمُ الثَّقَلَيْنِ: كِتَابَ اللهِ وَعِتْرَتِي أَهْلَ بَيْتِي.")
chat = os.environ["TELEGRAM_CHAT_ID"]
voices = json.load(open(os.path.join(os.path.dirname(__file__), "..", "content", "voice_ref.json")))["voices"]
call("sendMessage", {"chat_id": chat, "text": "⏳ تجربة جديدة: نطق نظيف من Edge + تحويل لنبرة صوتك (OpenVoice)."})

from huggingface_hub import snapshot_download  # noqa: E402
ck = snapshot_download("myshell-ai/OpenVoiceV2", local_dir="/tmp/ov")
from openvoice.api import ToneColorConverter  # noqa: E402
tcc = ToneColorConverter(f"{ck}/converter/config.json", device="cpu")
tcc.load_ckpt(f"{ck}/converter/checkpoint.pth")

import edge_tts  # noqa: E402
SRC = [("حامد", "ar-SA-HamedNeural"), ("فهد", "ar-KW-FahedNeural")]
for n, (label, v) in enumerate(SRC, 1):
    asyncio.run(edge_tts.Communicate(TEXT, v, rate="-12%", pitch="-4Hz").save(f"/tmp/e{n}.mp3"))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"/tmp/e{n}.mp3", "-ar", "22050", "-ac", "1", f"/tmp/e{n}.wav"], check=True)
    src_se = tcc.extract_se([f"/tmp/e{n}.wav"])
    for i, vo in enumerate(voices, 1):
        ref = f"/tmp/ref{i}"
        download(vo["file_id"], ref + ".oga")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", ref + ".oga", "-ar", "22050", "-ac", "1",
                        "-af", "highpass=f=70,loudnorm=I=-18", ref + ".wav"], check=True)
        tgt_se = tcc.extract_se([ref + ".wav"])
        out = f"/tmp/o{n}_{i}.wav"
        tcc.convert(audio_src_path=f"/tmp/e{n}.wav", src_se=src_se, tgt_se=tgt_se, output_path=out, message="@MyShell")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", out, f"/tmp/o{n}_{i}.mp3"], check=True)
        title = f"نطق {label} بنبرة {vo['name']}"
        with open(f"/tmp/o{n}_{i}.mp3", "rb") as f:
            call("sendAudio", {"chat_id": chat, "title": title, "caption": title}, files={"audio": f})
