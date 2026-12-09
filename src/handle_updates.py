"""Process the approve/reject button presses that arrived on Telegram."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from telegram_api import call  # noqa: E402

TOPICS = os.path.join(os.path.dirname(__file__), "..", "content", "topics.json")
OWNER = os.environ.get("TELEGRAM_CHAT_ID", "")


def set_status(topic_id, status):
    with open(TOPICS, encoding="utf-8") as f:
        cfg = json.load(f)
    for t in cfg["topics"]:
        if t["id"] == topic_id:
            t["status"] = status
    with open(TOPICS, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def main():
    updates = call("getUpdates", {"timeout": 0, "allowed_updates": json.dumps(["callback_query", "message"])})
    last = None
    for u in updates:
        last = u["update_id"]
        if "message" in u:
            chat = str(u["message"]["chat"]["id"])
            if OWNER and chat != OWNER:
                continue
            media = u["message"].get("voice") or u["message"].get("audio")
            if media:
                # only the Telegram file_id is stored (useless without the bot token); the audio itself never enters the public repo
                path = os.path.join(os.path.dirname(__file__), "..", "content", "voice_ref.json")
                try:
                    with open(path, encoding="utf-8") as f:
                        data = json.load(f)
                except FileNotFoundError:
                    data = {"voices": []}
                data["voices"].append({"name": f"نبرة {len(data['voices']) + 1}", "file_id": media["file_id"]})
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                call("sendMessage", {"chat_id": chat, "text": f"🎙 تم حفظ عينتك باسم: {data['voices'][-1]['name']}"})
                continue
            if u["message"].get("text", "").startswith("/start"):
                call("sendMessage", {"chat_id": chat, "text": "أهلًا بك. سأرسل لك فيديو كل يوم للمراجعة."})
            continue
        cq = u.get("callback_query")
        if not cq:
            continue
        msg = cq["message"]
        chat = str(msg["chat"]["id"])
        if OWNER and chat != OWNER:
            call("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "غير مصرّح"})
            continue
        action, _, topic_id = cq["data"].partition(":")
        call("editMessageReplyMarkup", {"chat_id": chat, "message_id": msg["message_id"],
                                        "reply_markup": json.dumps({"inline_keyboard": []})})
        if action == "ok":
            set_status(topic_id, "approved")
            call("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "تمت الموافقة"})
            call("sendVideo", {"chat_id": chat, "video": msg["video"]["file_id"],
                               "caption": "✅ معتمد وجاهز للنشر:\n\n" + msg.get("caption", "")[:900]})
        elif action == "no":
            set_status(topic_id, "rejected")
            call("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "تم الرفض"})
            call("sendMessage", {"chat_id": chat, "text": "❌ تم رفض هذا الفيديو ولن يُنشر."})
    if last is not None:
        call("getUpdates", {"offset": last + 1, "timeout": 0, "limit": 1})
    print(f"processed {len(updates)} updates")


if __name__ == "__main__":
    main()
