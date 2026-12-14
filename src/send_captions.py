"""Send clean TikTok captions for the last N sent topics (one message each)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import daily  # noqa: E402
from telegram_api import call  # noqa: E402

CHAT = os.environ["TELEGRAM_CHAT_ID"]


def main():
    n = int(os.environ.get("N", "2") or 2)
    with open(os.path.join(os.path.dirname(__file__), "..", "content", "topics.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    sent = [t for t in cfg["topics"] if t["status"] == "sent"][-n:]
    for t in sent:
        daily.send_long(CHAT, "📝 وصف تيك توك: " + t["title"])
        daily.send_long(CHAT, daily.tiktok_caption(t, cfg))
    print("sent", len(sent))


if __name__ == "__main__":
    main()
