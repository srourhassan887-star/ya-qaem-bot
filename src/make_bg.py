"""Pre-generate the AI background of one topic on Kaggle (long wait) and keep it in content/bg/<id>.png."""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(__file__))
from kaggle_run import run_kernel

tid = sys.argv[1]
data = json.load(open("content/topics.json", encoding="utf-8"))
topic = next(t for t in data["topics"] if t["id"] == tid)
bgc = dict(data.get("bg_ai", {})); bgc.update(topic.get("bg_ai", {}))
tpl = open(os.path.join(os.path.dirname(__file__), "kaggle_image_template.py"), encoding="utf-8").read()
tpl = tpl.replace("__SEEDS__", json.dumps([bgc.get("seed", 23)])).replace("__PROMPT__", repr(bgc.get("prompt")))
out = run_kernel("ya-qaem-img3", tpl, "/tmp/mkbg", max_wait_min=110, queue_limit_min=100)
os.makedirs("content/bg", exist_ok=True)
shutil.copy(os.path.join(out, "bg_0.png"), f"content/bg/{tid}.png")
print("saved", tid)
