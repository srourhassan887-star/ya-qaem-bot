"""Pick the next pending topic, build the video, send it to Telegram for approval."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from render import build_video  # noqa: E402
from telegram_api import call  # noqa: E402

TOPICS = os.path.join(os.path.dirname(__file__), "..", "content", "topics.json")


def caption(topic, cfg):
    lines = [f"📌 {topic['title']}", ""]
    lines += [s for s in topic["segments"][1:]]
    lines += ["", "📚 المصادر:"] + [f"• {s}" for s in topic["sources"]]
    if topic.get("note"):
        lines += ["", f"⚠️ {topic['note']}"]
    lines += ["", cfg["hashtags"]]
    text = "\n".join(lines)
    return text[:1000]


def clean_source(src):
    """Drop review-only remarks such as "(حسب ما أرسلتَه)" so the TikTok caption stays publishable."""
    import re
    return re.sub(r"\s*\((?:حسب|من)[^)]*\)", "", src).strip()


def tiktok_caption(topic, cfg):
    """Ready-to-paste TikTok description: basmala, title, text, sources, hashtags. No review notes."""
    lines = ["✨ بِسْمِ اللهِ الرَّحْمَنِ الرَّحِيمِ ✨", "", f"📌 {topic['title']}", ""] + list(topic["segments"])
    lines += ["", "📚 المصادر:"] + [f"• {clean_source(x)}" for x in topic["sources"]]
    lines += ["", cfg["hashtags"]]
    return "\n".join(lines)


def review_note(topic):
    return "⚠️ ملاحظات المراجعة (للاطلاع فقط، لا تنسخها للوصف):\n\n" + topic.get("note", "—")


def full_text(topic, cfg):
    """Kept for compatibility: the caption followed by the review note."""
    return tiktok_caption(topic, cfg) + "\n\n" + review_note(topic)


def send_long(chat_id, text):
    while text:
        cut = text[:4000]
        if len(text) > 4000 and "\n" in cut:
            cut = cut[:cut.rindex("\n")]
        call("sendMessage", {"chat_id": chat_id, "text": cut})
        text = text[len(cut):].lstrip("\n")


def main():
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    with open(TOPICS, encoding="utf-8") as f:
        cfg = json.load(f)
    topic = next((t for t in cfg["topics"] if t["status"] == "pending"), None)
    if not topic:
        call("sendMessage", {"chat_id": chat_id,
                             "text": "لا توجد مواضيع جديدة في القائمة. أضف مواضيع جديدة لتستمر الفيديوهات."})
        return
    out = f"/tmp/{topic['id']}.mp4"
    build_video(topic, cfg, out, f"/tmp/build_{topic['id']}", silent=bool(os.environ.get("SILENT")))
    keyboard = {"inline_keyboard": [[
        {"text": "✅ موافقة", "callback_data": f"ok:{topic['id']}"},
        {"text": "❌ رفض", "callback_data": f"no:{topic['id']}"},
    ]]}
    import time
    print("video size MB:", round(os.path.getsize(out) / 1e6, 1), flush=True)
    for attempt in range(4):                    # the upload can time out on a slow link: try again, do not lose the render
        try:
            with open(out, "rb") as v:
                call("sendVideo",
                     {"chat_id": chat_id, "caption": caption(topic, cfg),
                      "reply_markup": json.dumps(keyboard), "supports_streaming": "true",
                      "width": 1080, "height": 1920},
                     files={"video": v}, timeout=600)
            break
        except Exception as e:
            print("sendVideo attempt", attempt + 1, "failed:", repr(e)[:200], flush=True)
            if attempt == 3:
                raise
            time.sleep(20 * (attempt + 1))
    send_long(chat_id, "📝 وصف تيك توك (انسخه جاهزًا):")
    send_long(chat_id, tiktok_caption(topic, cfg))
    send_long(chat_id, review_note(topic))
    topic["status"] = "sent"
    with open(TOPICS, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    print("sent", topic["id"])


if __name__ == "__main__":
    main()
