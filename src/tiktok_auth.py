"""One-time TikTok authorization. No code -> send the login link. With code -> send the refresh token (private chat only)."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import tiktok_api  # noqa: E402
from telegram_api import call  # noqa: E402

CHAT = os.environ["TELEGRAM_CHAT_ID"]


def say(text):
    call("sendMessage", {"chat_id": CHAT, "text": text, "disable_web_page_preview": "true"})


def main():
    code = os.environ.get("TT_CODE", "").strip()
    if not code:
        say("افتح هذا الرابط، سجّل دخول بتيك توك واضغط Authorize. بعدها بيفتح موقعك وبالرابط فوق في كلمة code=... انسخ كل اللي بعد code= وقبل &scope:\n\n" + tiktok_api.authorize_url())
        return
    j = tiktok_api.exchange_code(code)
    say("✅ تم الربط. انسخ هذه القيمة وضعها في GitHub Secrets باسم TIKTOK_REFRESH_TOKEN، ثم احذف هذه الرسالة:\n\n" + j["refresh_token"])
    print("scopes:", j.get("scope"))


if __name__ == "__main__":
    main()
