"""Print the chat ids that have messaged the bot (run once from the setup workflow)."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from telegram_api import call  # noqa: E402

seen = {}
for u in call("getUpdates", {"timeout": 0}):
    m = u.get("message") or {}
    if m.get("chat"):
        seen[m["chat"]["id"]] = m["chat"].get("first_name", "")
print("Chat ids:", seen or "none yet: send /start to the bot then re-run")
