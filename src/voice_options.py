"""Send him short voice samples of one sentence made different ways, to pick the one without strange sounds."""
import asyncio, os, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
import clone_tts
from render import polish, synth, to_spoken
from telegram_api import call

ENGINE = sys.argv[1]
chat = os.environ["TELEGRAM_CHAT_ID"]
TEXT = to_spoken("جَاءَ أَبُو حَمْزَةَ الثُّمَالِيُّ إِلَى الْإِمَامِ زَيْنِ الْعَابِدِينَ عَلَيْهِ السَّلَامُ ذَاتَ لَيْلَةٍ، فَقَالَ: مَوْلَايَ، أَمَا آنَ لِحُزْنِكَ أَنْ يَنْقَضِيَ؟",
                 honorific="plain")


def send(path, label):
    mp3 = path + ".mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-b:a", "160k", mp3], check=True)
    with open(mp3, "rb") as f:
        call("sendAudio", {"chat_id": chat, "title": label, "caption": label}, files={"audio": f})


if ENGINE == "clone":
    call("sendMessage", {"chat_id": chat, "text": "🎧 عيّنات صوت لفيديو السيدة زينب: نفس الجملة بأكتر من طريقة. اسمعهن وقلّي أي رقم أنضف."})
    # 1: cloned voice, the cleaned reference, no denoise filter at all (the denoise/gate chain can warble)
    clone_tts.synth_clone(TEXT, "/tmp/c.wav", tone=2, tashkeel=True, clean_ref=True, jeem_check=True)
    polish("/tmp/c.wav", "/tmp/o1.wav", 1.0, 2, 0.08, clean=False)
    send("/tmp/o1.wav", "1 - صوتك المستنسخ بدون فلتر تنظيف")
    # 2: same take, the filter used in the last video (for comparison)
    polish("/tmp/c.wav", "/tmp/o2.wav", 1.0, 2, 0.08, clean=True)
    send("/tmp/o2.wav", "2 - صوتك المستنسخ مع فلتر التنظيف (متل آخر فيديو)")
    # 3: cloned voice, calmer settings (lower temperature, less expressive) to cut glitches
    import torch, torchaudio as ta
    m = clone_tts._load()
    ref = clone_tts._ref(2, True)
    parts = []
    for c in clone_tts.clauses(TEXT):
        torch.manual_seed(7)
        parts += [m.generate(c, language_id="ar", audio_prompt_path=ref, exaggeration=0.3, cfg_weight=0.6, temperature=0.45).cpu(),
                  torch.zeros(1, int(m.sr * 0.3))]
    ta.save("/tmp/c3.wav", torch.cat(parts, dim=1), m.sr)
    polish("/tmp/c3.wav", "/tmp/o3.wav", 1.0, 2, 0.08, clean=False)
    send("/tmp/o3.wav", "3 - صوتك المستنسخ بإعدادات أهدى، بدون فلتر")
    # 5: ready-made Lebanese voice, no cloning
    asyncio.run(synth(TEXT, "ar-LB-RamiNeural", "/tmp/e.mp3", "-10%", "-10Hz"))
    polish("/tmp/e.mp3", "/tmp/o5.wav", 0.94, 5, 0.08)
    send("/tmp/o5.wav", "5 - صوت جاهز لبناني (مش صوتك)")
else:
    clone_tts._ref(2, True)
    import torch, torchaudio as ta
    m = clone_tts._omni_model()
    ref = clone_tts._ref(2, True)
    parts = []
    for c in clone_tts._chunks(TEXT):
        a = m.generate(text=c, ref_audio=ref)
        w = a[0] if isinstance(a, (list, tuple)) else a
        w = torch.as_tensor(w).float().cpu()
        if w.dim() == 1:
            w = w.unsqueeze(0)
        parts += [clone_tts._trim(w, 24000), torch.zeros(1, int(24000 * 0.22))]
    ta.save("/tmp/om.wav", torch.cat(parts, dim=1), 24000)
    polish("/tmp/om.wav", "/tmp/o4.wav", 1.0, 2, 0.08, clean=False)
    send("/tmp/o4.wav", "4 - صوتك بمحرّك استنساخ تاني، بدون فلتر")
