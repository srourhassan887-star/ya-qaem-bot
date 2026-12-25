# Runs INSIDE a private Kaggle GPU notebook. Voice-over with VoxCPM2 (openbmb), cloned from his cleaned voice note.
import base64, json, os, subprocess, sys
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "voxcpm", "soundfile"], check=True)
import soundfile as sf
import voxcpm.model.voxcpm2 as vm
vm.pick_runtime_dtype = lambda device, dtype: "float32"   # Kaggle T4 has no native bfloat16; float32 fits in 16 GB
from voxcpm import VoxCPM

JOB = json.loads(base64.b64decode("__JOB_B64__").decode("utf-8"))
open("/tmp/ref.ogg", "wb").write(base64.b64decode("__REF_B64__"))
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/ref.ogg", "-ar", "16000", "-ac", "1",
                "-af", "afftdn=nr=20:nf=-35,highpass=f=80,lowpass=f=7500,silenceremove=start_periods=1:start_threshold=-45dB,loudnorm=I=-18",
                "-t", "15", "/tmp/ref.wav"], check=True)
model = VoxCPM.from_pretrained("openbmb/VoxCPM2", load_denoiser=False, optimize=False)
sr = model.tts_model.sample_rate
os.makedirs("/kaggle/working", exist_ok=True)
for it in JOB["items"]:
    text = (f"({it['style']})" if it.get("style") else "") + it["text"]
    wav = model.generate(text=text, reference_wav_path="/tmp/ref.wav",
                         cfg_value=it.get("cfg", 2.0), inference_timesteps=it.get("steps", 10))
    sf.write(f"/kaggle/working/slide_{it['i']}.wav", wav, sr)
    print("done", it["i"], len(wav) / sr, flush=True)
print("DONE")
