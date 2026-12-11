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


def full_text(topic, cfg):
    """Complete text, sources and review note: sent as separate messages (Telegram caps captions at 1024)."""
    lines = [f"📌 {topic['title']}", ""] + list(topic["segments"])
    lines += ["", "📚 المصادر:"] + [f"• {s}" for s in topic["sources"]]
    if topic.get("note"):
        lines += ["", f"⚠️ {topic['note']}"]
    lines += ["", cfg["hashtags"]]
    return "\n".join(lines)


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
    with open(out, "rb") as v:
        call("sendVideo",
             {"chat_id": chat_id, "caption": caption(topic, cfg),
              "reply_markup": json.dumps(keyboard), "supports_streaming": "true",
              "width": 1080, "height": 1920},
             files={"video": v}, timeout=300)
    send_long(chat_id, "📝 النص الكامل (للنسخ كمنشور):\n\n" + full_text(topic, cfg))
    topic["status"] = "sent"
    with open(TOPICS, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    print("sent", topic["id"])


if __name__ == "__main__":
    main()
