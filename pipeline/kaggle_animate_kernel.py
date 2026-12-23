# Runs on Kaggle (free GPU), pushed by pipeline/animate.py. Not run locally.
# Reads jobs.json + stills from the attached private dataset, writes seg_*.mp4 to /kaggle/working.
import glob
import json
import os
import subprocess
import sys
import time
import traceback

os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

LOG = open("/kaggle/working/animate.log", "w")


def log(msg):
    print(msg, flush=True)
    LOG.write(msg + "\n")
    LOG.flush()


subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "diffusers", "transformers", "accelerate",
                "sentencepiece", "imageio", "imageio-ffmpeg"], check=False)

import torch  # noqa: E402
from diffusers import LTXImageToVideoPipeline  # noqa: E402
from diffusers.utils import export_to_video, load_image  # noqa: E402

jobs_file = glob.glob("/kaggle/input/**/jobs.json", recursive=True)[0]
root = os.path.dirname(jobs_file)
spec = json.load(open(jobs_file))
cfg = spec["settings"]
log(f"GPU: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'none'}; {len(spec['jobs'])} jobs")

dtype = torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported() else torch.float16
pipe = LTXImageToVideoPipeline.from_pretrained(cfg["model"], torch_dtype=dtype)
if torch.cuda.device_count() and torch.cuda.get_device_properties(0).total_memory < 20e9:
    pipe.enable_model_cpu_offload()  # 16 GB cards (T4, P100)
else:
    pipe.to("cuda")
pipe.vae.enable_tiling()
pipe.vae.enable_slicing()
if hasattr(pipe.vae, "use_framewise_decoding"):
    pipe.vae.use_framewise_decoding = True  # decode a few frames at a time: the big memory spike on 16 GB cards
small_gpu = torch.cuda.get_device_properties(0).total_memory < 20e9
if small_gpu:  # T4: 16 GB. Fewer pixels and frames keep each clip under the memory limit.
    cfg["width"], cfg["height"] = min(cfg["width"], 704), min(cfg["height"], 416)
    cfg["seconds"] = min(cfg["seconds"], 4)

fps = 24
frames = int(round(cfg["seconds"] * fps / 8)) * 8 + 1  # LTX wants 8k+1 frames
negative = ("worst quality, inconsistent motion, blurry, jittery, distorted, deformed face, extra fingers, "
            "morphing, text, watermark, turning around, sudden change of direction, face changing")
for k, job in enumerate(spec["jobs"]):
    t = time.time()
    try:
        image = load_image(os.path.join(root, job["image"])).resize((cfg["width"], cfg["height"]))
        video = pipe(image=image, prompt=job["prompt"], negative_prompt=negative, width=cfg["width"],
                     height=cfg["height"], num_frames=frames, num_inference_steps=cfg["steps"],
                     guidance_scale=3.0, max_sequence_length=256,
                     generator=torch.Generator("cpu").manual_seed(k)).frames[0]
        export_to_video(video, f"/kaggle/working/{job['name']}.mp4", fps=fps)
        log(f"{job['name']}: ok in {time.time() - t:.0f}s")
    except Exception:
        log(f"{job['name']}: FAILED\n{traceback.format_exc()[-800:]}")
    import gc
    gc.collect()
    torch.cuda.empty_cache()
log("done")
