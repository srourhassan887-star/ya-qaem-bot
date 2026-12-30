"""Run voice-over generation on a free Kaggle GPU (private kernel) and fetch the wav files back."""
import base64
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from telegram_api import download  # noqa: E402

HERE = os.path.dirname(__file__)


def generate(items, tone, workdir, model="omnivoice", style=None, item_styles=None):
    """items: list of (index, spoken_text). item_styles: {index: style} for segments read in another tone
    (a Quran verse). Returns {index: wav_path}."""
    user = os.environ["KAGGLE_USERNAME"]
    slug = "ya-qaem-tts"
    voices = json.load(open(os.path.join(HERE, "..", "content", "voice_ref.json")))["voices"]
    ref = os.path.join(workdir, "ref.oga")
    download(voices[tone - 1]["file_id"], ref)
    small = os.path.join(workdir, "ref_small.ogg")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", ref, "-t", "20", "-ac", "1", "-ar", "24000",
                    "-c:a", "libopus", "-b:a", "48k" if model == "voxcpm" else "32k", small], check=True)
    ref = small
    item_styles = item_styles or {}
    job = {"items": [dict({"i": i, "text": t}, **({"style": item_styles[i]} if i in item_styles else {})) for i, t in items],
           "style": style}
    name = {"chatterbox": "kaggle_cb_template.py", "voxcpm": "kaggle_voxcpm_template.py"}.get(model, "kaggle_kernel_template.py")
    tpl = open(os.path.join(HERE, name), encoding="utf-8").read()
    tpl = tpl.replace("__JOB_B64__", base64.b64encode(json.dumps(job, ensure_ascii=False).encode()).decode())
    tpl = tpl.replace("__REF_B64__", base64.b64encode(open(ref, "rb").read()).decode())
    out = run_kernel("ya-qaem-voxcpm" if model == "voxcpm" else slug, tpl, workdir)
    return {i: os.path.join(out, f"slide_{i}.wav") for i, _ in items}


def run_kernel(slug, script_text, workdir, gpu=True, max_wait_min=90, queue_limit_min=None):
    """Push a private GPU script kernel, wait for it, download output; returns output dir."""
    user = os.environ["KAGGLE_USERNAME"]
    kdir = os.path.join(workdir, "kernel_" + slug)
    out = os.path.join(workdir, "kout_" + slug)
    shutil.rmtree(kdir, ignore_errors=True)
    os.makedirs(kdir)
    open(os.path.join(kdir, "script.py"), "w", encoding="utf-8").write(script_text)
    json.dump({"id": f"{user}/{slug}", "title": slug, "code_file": "script.py", "language": "python",
               "kernel_type": "script", "is_private": True, "enable_gpu": gpu, "machine_shape": "NvidiaTeslaT4", "enable_internet": True,
               "dataset_sources": [], "competition_sources": [], "kernel_sources": []},
              open(os.path.join(kdir, "kernel-metadata.json"), "w"))
    env = dict(os.environ)
    tok = (os.environ.get("KAGGLE_API_TOKEN") or "").strip()
    if not (env.get("KAGGLE_KEY") or "").strip():
        env.pop("KAGGLE_KEY", None)
        if tok:
            env["KAGGLE_KEY"] = tok  # legacy-style key with username
    if tok.startswith("KGAT_"):
        env["KAGGLE_API_TOKEN"] = tok
    else:
        env.pop("KAGGLE_API_TOKEN", None)
    r = subprocess.run(["python", "-c", (
        "import sys,traceback\n"
        "from kaggle.api.kaggle_api_extended import KaggleApi\n"
        "a=KaggleApi(); a.authenticate()\n"
        "try:\n"
        "    r=a.kernels_push(sys.argv[1]); print('PUSHED', r)\n"
        "except Exception as e:\n"
        "    print('PUSHERR', type(e).__name__, getattr(e,'body',None) or getattr(getattr(e,'response',None),'text',None) or e); sys.exit(1)\n"), kdir], env=env)
    if r.returncode:
        raise SystemExit("kaggle push failed")
    deadline = time.time() + 60 * max_wait_min
    t_start = time.time()
    while time.time() < deadline:
        time.sleep(45)
        st = subprocess.run(["kaggle", "kernels", "status", f"{user}/{slug}"], capture_output=True, text=True, env=env).stdout
        print(st.strip(), flush=True)
        if queue_limit_min and "queued" in st.lower() and time.time() - t_start > 60 * queue_limit_min:
            raise RuntimeError("Kaggle kernel stuck in queue")
        if "complete" in st.lower():
            break
        if "error" in st.lower() or "cancel" in st.lower():
            subprocess.run(["kaggle", "kernels", "output", f"{user}/{slug}", "-p", out], env=env)
            import glob
            for lf in glob.glob(os.path.join(out, "*.log")):
                print("KAGGLE LOG TAIL:", open(lf, encoding="utf-8", errors="ignore").read()[-5000:])
            raise RuntimeError("Kaggle kernel failed: " + st)
    else:
        raise RuntimeError("Kaggle kernel timed out")
    shutil.rmtree(out, ignore_errors=True)
    subprocess.run(["kaggle", "kernels", "output", f"{user}/{slug}", "-p", out], check=True, env=env)
    try:
        print("KAGGLE CHUNKS:", open(os.path.join(out, "chunks.json"), encoding="utf-8").read()[:6000])
    except Exception:
        pass
    return out
