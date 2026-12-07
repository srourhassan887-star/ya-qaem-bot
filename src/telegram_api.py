import os
import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
BASE = os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org") + f"/bot{TOKEN}"


def call(method, data=None, files=None, timeout=120):
    r = requests.post(f"{BASE}/{method}", data=data, files=files, timeout=timeout)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {j.get('description')}")
    return j["result"]
