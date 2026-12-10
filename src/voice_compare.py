"""Generate the same sentences on Kaggle GPU with OmniVoice and Chatterbox; send all to Telegram."""
import base64, glob, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
from kaggle_run import run_kernel
from telegram_api import call, download

work = "/tmp/vcmp"
os.makedirs(work, exist_ok=True)
voices = json.load(open(os.path.join(os.path.dirname(__file__), "..", "content", "voice_ref.json")))["voices"]
tone = int(os.environ.get("TONE", "2"))
ref = os.path.join(work, "ref.oga"); download(voices[tone - 1]["file_id"], ref)
small = os.path.join(work, "ref_small.ogg")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", ref, "-t", "20", "-ac", "1", "-ar", "24000",
                "-c:a", "libopus", "-b:a", "32k", small], check=True)
texts = [
    "قَالَ رَسُولُ اللهِ صَلَّى اللهُ عَلَيْهِ وَآلِهِ وَسَلَّمَ: إِنَّمَا الأَعْمَالُ بِالنِّيَّاتِ",
    "رُوِيَ عَنْ عُمَرَ أَنَّهُ قَالَ فِي خُطْبَتِهِ إِنَّ بَيْعَةَ أَبِي بَكْرٍ كَانَتْ فَلْتَةً فَتَمَّتْ",
]
tpl = open(os.path.join(os.path.dirname(__file__), "kaggle_compare_template.py"), encoding="utf-8").read()
tpl = tpl.replace("__REF_B64__", base64.b64encode(open(small, "rb").read()).decode())
tpl = tpl.replace("__TEXTS_B64__", base64.b64encode(json.dumps(texts, ensure_ascii=False).encode()).decode())
out = run_kernel("ya-qaem-cmp", tpl, work)
chat = os.environ["TELEGRAM_CHAT_ID"]
call("sendMessage", {"chat_id": chat, "text": "مقارنة أصوات (نفس الجملتين): A = OmniVoice عادي، B = OmniVoice بدون تشكيل، C = Chatterbox على كرت Kaggle. قلّي أي حرف أحسن."})
for p in sorted(glob.glob(os.path.join(out, "*.wav"))):
    mp3 = p[:-4] + ".mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", p, "-b:a", "128k", mp3], check=True)
    name = os.path.basename(p)[:-4]
    with open(mp3, "rb") as f:
        call("sendAudio", {"chat_id": chat, "title": name, "caption": name}, files={"audio": f})
