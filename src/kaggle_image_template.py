import subprocess, sys
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "diffusers", "transformers", "accelerate", "safetensors"], check=True)
import torch
from diffusers import StableDiffusionXLPipeline

pipe = StableDiffusionXLPipeline.from_pretrained(
    "stabilityai/stable-diffusion-xl-base-1.0", torch_dtype=torch.float16, variant="fp16", use_safetensors=True).to("cuda")
PROMPT_OVERRIDE = __PROMPT__
prompt = PROMPT_OVERRIDE or ("cinematic photo of an ancient open leather-bound book lying on a dark wooden table, "
          "warm glow of an old oil lamp, old parchment pages with small hand-drawn miniature illustrations "
          "of desert dunes, palm trees, mosque domes and crossed swords, scattered old scrolls and leather, "
          "golden hour warm light, dust particles, shallow depth of field, rich detail, moody, "
          "large empty dark space at the top of the frame")
neg = "people, person, human, face, hands, text, letters, writing, watermark, logo, cartoon, blurry, deformed"
for k, seed in enumerate(__SEEDS__):
    g = torch.Generator("cuda").manual_seed(seed)
    img = pipe(prompt, negative_prompt=neg, width=768, height=1344, num_inference_steps=32,
               guidance_scale=6.5, generator=g).images[0]
    img.save(f"/kaggle/working/bg_{k}.png")
print("done")
