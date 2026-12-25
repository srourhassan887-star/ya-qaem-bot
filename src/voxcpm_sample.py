"""VoxCPM2 samples (his cloned voice, mournful tone) on Kaggle, tail trimmed, sent to Telegram."""
import base64, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
from kaggle_run import run_kernel
from telegram_api import call, download
from render import polish

HERE = os.path.dirname(__file__)
chat = os.environ["TELEGRAM_CHAT_ID"]
WD = "/tmp/vx"
os.makedirs(WD, exist_ok=True)
T = "عَظَّمَ اللَّهُ أُجُورَكُمْ. جَاءَ أَبُو حَمْزَةَ الثُّمَالِيُّ إِلَى الْإِمَامِ السَّجَّادِ عَلَيْهِ السَّلَامُ ذَاتَ لَيْلَةٍ، فَقَالَ: مَوْلَايَ، أَمَا آنَ لِحُزْنِكَ أَنْ يَنْقَضِيَ؟"
import re
PLAIN = re.sub(r"[\u064B-\u0652\u0670]", "", T)
SAD = "sad, slow, mournful and heartfelt tone, a grieving man narrating"
items = [
    {"i": 1, "text": T, "style": SAD, "label": "VoxCPM2 أ - صوتك بنبرة حزينة (نص مشكّل)"},
    {"i": 2, "text": PLAIN, "style": SAD, "label": "VoxCPM2 ب - صوتك بنبرة حزينة (نص بلا تشكيل)"},
    {"i": 3, "text": PLAIN, "style": SAD, "cfg": 2.5, "steps": 16, "label": "VoxCPM2 ج - نبرة حزينة، جودة أعلى"},
]
voices = json.load(open(os.path.join(HERE, "..", "content", "voice_ref.json")))["voices"]
ref = os.path.join(WD, "ref.oga")
download(voices[1]["file_id"], ref)
small = os.path.join(WD, "ref_small.ogg")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", ref, "-t", "20", "-ac", "1", "-ar", "24000",
                "-c:a", "libopus", "-b:a", "48k", small], check=True)
tpl = open(os.path.join(HERE, "kaggle_voxcpm_template.py"), encoding="utf-8").read()
tpl = tpl.replace("__JOB_B64__", base64.b64encode(json.dumps({"items": items}, ensure_ascii=False).encode()).decode())
tpl = tpl.replace("__REF_B64__", base64.b64encode(open(small, "rb").read()).decode())
out = run_kernel("ya-qaem-voxcpm", tpl, WD, max_wait_min=80, queue_limit_min=40)
call("sendMessage", {"chat_id": chat, "text": "🎧 عيّنات VoxCPM2 بصوتك وبنبرة حزينة، وقصّيت آخر كل مقطع لشيل الأصوات الغريبة. قلّي أي حرف أحلى."})
for it in items:
    src = os.path.join(out, f"slide_{it['i']}.wav")
    trimmed = os.path.join(WD, f"t{it['i']}.wav")
    # cut the tail after the last speech (the stray sounds), fade out
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-af",
                    "silenceremove=start_periods=1:start_threshold=-40dB,areverse,silenceremove=start_periods=1:start_threshold=-38dB,afade=t=in:d=0.08,areverse",
                    trimmed], check=True)
    fin = os.path.join(WD, f"f{it['i']}.wav")
    polish(trimmed, fin, 1.0, 2, 0.08, clean=False)
    mp3 = fin + ".mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", fin, "-b:a", "160k", mp3], check=True)
    with open(mp3, "rb") as f:
        call("sendAudio", {"chat_id": chat, "title": it["label"], "caption": it["label"]}, files={"audio": f})
print("sent")
