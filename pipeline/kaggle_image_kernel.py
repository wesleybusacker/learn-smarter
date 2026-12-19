# Runs on Kaggle (free GPU), pushed by pipeline/kimages.py. Not run locally.
# Reads jobs.json from the attached private dataset and writes <name>.jpg to /kaggle/working with an
# open image model (default Z-Image Turbo: Apache 2.0, photoreal, 8 steps).
import gc
import glob
import json
import os
import subprocess
import sys
import time
import traceback

os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
LOG = open("/kaggle/working/images.log", "w")


def log(msg):
    print(msg, flush=True)
    LOG.write(msg + "\n")
    LOG.flush()


def commons(job):
    """Real art or photos from Wikimedia Commons, free licences only (fetched here: Wikimedia blocks our
    usual cloud server). Writes <name>.jpg and returns the credit line."""
    import re
    import requests
    from PIL import Image
    ua = {"User-Agent": "LearnLikeTheAncients/1.0 (educational documentary; low volume)"}
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 25,
              "gsrsearch": job["commons"] + " filetype:bitmap", "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1280,
              "iiextmetadatafilter": "LicenseShortName|Artist"}
    words = job["commons"].split()
    pages = []
    while not pages and len(words) >= 2:  # nothing found: drop the last word and search again
        params["gsrsearch"] = " ".join(words) + " filetype:bitmap"
        pages = list(requests.get("https://commons.wikimedia.org/w/api.php", params=params, headers=ua,
                                  timeout=60).json().get("query", {}).get("pages", {}).values())
        words = words[:-1]
        time.sleep(1)
    ok = ("public domain", "pd", "cc0", "cc by", "cc-by")
    found = []
    for pg in sorted(pages, key=lambda p: p.get("index", 99)):
        ii = (pg.get("imageinfo") or [{}])[0]
        lic = ii.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "")
        low = lic.lower()
        if not low.startswith(ok) or "nc" in low.split("-") or "nd" in low.replace(" ", "-").split("-"):
            continue
        if ii.get("mime") not in ("image/jpeg", "image/png") or ii.get("width", 0) < 1000:
            continue
        if job.get("landscape", True) and ii["height"] > ii["width"] * 1.15:
            continue
        found.append((pg, ii, lic))
        if len(found) == 3:
            break
    if not found:
        return None
    import io
    credits = []
    # The best match is <name>.jpg; up to two more are kept as <name>.alt2/.alt3 for the picture check.
    for k, (pg, ii, lic) in enumerate(found):
        raw = requests.get(ii.get("thumburl") or ii["url"], headers=ua, timeout=120).content
        out = job["name"] if k == 0 else f"{job['name']}.alt{k + 1}"
        Image.open(io.BytesIO(raw)).convert("RGB").save(f"/kaggle/working/{out}.jpg", quality=93)
        artist = re.sub(r"<[^>]+>", "", ii.get("extmetadata", {}).get("Artist", {}).get("value", "unknown")).strip()[:80]
        credits.append(f"{pg['title'].removeprefix('File:')} by {artist} ({lic}), Wikimedia Commons")
    for c in credits[1:]:
        log(f"  alternative: {c}")
    pg, ii, lic = found[0]
    artist = re.sub(r"<[^>]+>", "", ii.get("extmetadata", {}).get("Artist", {}).get("value", "unknown")).strip()[:80]
    return f"{pg['title'].removeprefix('File:')} by {artist} ({lic}), Wikimedia Commons"


subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "git+https://github.com/huggingface/diffusers",
                "transformers", "accelerate"], check=False)

import torch  # noqa: E402
import diffusers  # noqa: E402

jobs_file = glob.glob("/kaggle/input/**/jobs.json", recursive=True)[0]
spec = json.load(open(jobs_file))
cfg = spec["settings"]
credits = {}
for job in [j for j in spec["jobs"] if j.get("commons")]:
    try:
        c = commons(job)
        log(f"{job['name']}: {'commons ' + c if c else 'no free match on Commons'}")
        if c:
            credits[job["name"]] = c
    except Exception:
        log(f"{job['name']}: commons FAILED\n{traceback.format_exc()[-400:]}")
    time.sleep(2)
json.dump(credits, open("/kaggle/working/credits.json", "w"), indent=1)
spec["jobs"] = [j for j in spec["jobs"] if not j.get("commons")]
log(f"GPU: {torch.cuda.get_device_name(0)} x{torch.cuda.device_count()}; {len(spec['jobs'])} jobs; {cfg['model']}")
bf16 = torch.cuda.is_bf16_supported()
dtype = torch.bfloat16 if bf16 else torch.float16
Pipe = getattr(diffusers, cfg.get("pipeline", "ZImagePipeline"))
if torch.cuda.device_count() >= 2:  # Kaggle T4 x2: text encoder on one card, image model on the other
    pipe = Pipe.from_pretrained(cfg["model"], torch_dtype=dtype, device_map="balanced")
else:
    pipe = Pipe.from_pretrained(cfg["model"], torch_dtype=dtype)
    pipe.enable_model_cpu_offload()
if hasattr(pipe, "vae"):
    pipe.vae.enable_tiling()
log(f"devices: {getattr(pipe, 'hf_device_map', 'offload')}")


def make(job, k, dt):
    return pipe(prompt=job["prompt"], width=job["width"], height=job["height"],
                num_inference_steps=cfg.get("steps", 9), guidance_scale=cfg.get("guidance", 0.0),
                generator=torch.Generator("cpu").manual_seed(job.get("seed", k))).images[0]


for k, job in enumerate(spec["jobs"]):
    t = time.time()
    img = None
    for scale in (1.0, 0.8):  # out of memory at full size: make it smaller (render upscales)
        try:
            w = int(job["width"] * scale) // 16 * 16
            h = int(job["height"] * scale) // 16 * 16
            img = make(dict(job, width=w, height=h), k, dtype)
            break
        except torch.OutOfMemoryError:
            log(f"{job['name']}: out of memory at {job['width'] * scale:.0f}px, trying smaller")
        except Exception:
            log(f"{job['name']}: FAILED\n{traceback.format_exc()[-800:]}")
            break
        finally:
            gc.collect()
            torch.cuda.empty_cache()
    if img is None:
        continue
    lo, hi = img.convert("L").getextrema()
    if hi - lo < 10:
        log(f"{job['name']}: FAILED flat image (fp16 overflow)")
        continue
    img.convert("RGB").save(f"/kaggle/working/{job['name']}.jpg", quality=93)
    log(f"{job['name']}: ok {img.size} in {time.time() - t:.0f}s")
log("done")
