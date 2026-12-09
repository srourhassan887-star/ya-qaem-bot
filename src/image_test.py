"""Generate book-style background images on Kaggle GPU, add the Arabic title in code, send to Telegram."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from kaggle_run import run_kernel
from telegram_api import call
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import render

HERE = os.path.dirname(__file__)
work = "/tmp/imgtest"
os.makedirs(work, exist_ok=True)
script = open(os.path.join(HERE, "kaggle_image_template.py")).read().replace("__SEEDS__", "[11, 23, 37]")
out = run_kernel("ya-qaem-img2", script, work)
font = render.find_font()
chat = os.environ["TELEGRAM_CHAT_ID"]
for k in range(3):
    p = os.path.join(out, f"bg_{k}.png")
    if not os.path.exists(p):
        continue
    im = Image.open(p).convert("RGB").resize((1080, 1920), Image.LANCZOS)
    top = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(top)
    for y in range(0, 700):
        d.line([(0, y), (1080, y)], fill=(8, 5, 3, int(190 * (1 - y / 700))))
    im = Image.alpha_composite(im.convert("RGBA"), top)
    d = ImageDraw.Draw(im)
    f1, f2 = ImageFont.truetype(font, 92), ImageFont.truetype(font, 52)
    d.text((540, 230), render.shape("إقصاء النص وتأسيس الشورى"), font=f1, fill=render.GOLD_LIGHT, anchor="mm")
    d.text((540, 360), render.shape("سلسلة المكيدة الكبرى · الحلقة الخامسة"), font=f2, fill=render.GOLD, anchor="mm")
    fp = os.path.join(work, f"final_{k}.png")
    im.convert("RGB").save(fp)
    with open(fp, "rb") as f:
        call("sendPhoto", {"chat_id": chat, "caption": f"تجربة صورة {k+1} من 3 (خلفية مولّدة على Kaggle والعنوان بالكود)"}, files={"photo": f})
