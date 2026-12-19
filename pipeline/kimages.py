"""Make AI stills on Kaggle's free GPU with an open model (no daily image cap).

    python -m pipeline.kimages <slug> --only seg_00,seg_06 [--out footage_test] [--fetch]

Uses the same prompts as pipeline.footage (without reference portraits: the open model has none),
so it suits places, objects, silhouettes and shots without a recurring face.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from .animate import kaggle
from .common import ROOT, config, load_env, load_spec, video_dir, visuals
from .footage import shot_name
from .prompts import build, video_seed

KERNEL = ROOT / "pipeline" / "kaggle_image_kernel.py"


def jobs_for(slug: str, only: list[str]) -> list[dict]:
    spec, cfg = load_spec(slug), config()
    vertical = spec.get("format") == "short"
    # 1024x576: 1280x720 runs out of memory on a 16GB T4 next to the 6B model (render upscales)
    w, h = (576, 1024) if vertical else (1024, 576)
    out = []
    for i, seg in enumerate(spec["segments"]):
        for j, q in enumerate(visuals(seg)):
            name = shot_name(i, j)
            if name in only and isinstance(q, str) and q.lower().startswith("commons:"):
                out.append({"name": name, "commons": q.split(":", 1)[1].strip(), "landscape": not vertical})
            elif name in only and isinstance(q, str):
                prompt, _ = build(q, spec, cfg, with_refs=False, seg_index=i, positive=True)
                out.append({"name": name, "prompt": prompt, "width": w, "height": h,
                            "seed": video_seed(slug) + i * 31 + j})
    return out


def push(slug: str, only: list[str]) -> str:
    load_env()
    user = os.environ["KAGGLE_USERNAME"]
    cfg = config().get("kaggle_images", {})
    tag = f"li-{slug}"[:45].lower()
    jobs = jobs_for(slug, only)
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        data.mkdir()
        (data / "jobs.json").write_text(json.dumps({"jobs": jobs, "settings": {
            "model": cfg.get("model", "Tongyi-MAI/Z-Image-Turbo"), "pipeline": cfg.get("pipeline", "ZImagePipeline"),
            "steps": int(cfg.get("steps", 9)), "guidance": float(cfg.get("guidance", 0.0))}}, indent=1))
        (data / "dataset-metadata.json").write_text(json.dumps(
            {"title": tag, "id": f"{user}/{tag}", "licenses": [{"name": "CC0-1.0"}]}))
        try:
            kaggle("datasets", "version", "-p", str(data), "-m", "new jobs", "--dir-mode", "zip")
        except RuntimeError:
            kaggle("datasets", "create", "-p", str(data), "--dir-mode", "zip")
        kern = Path(tmp) / "kernel"
        kern.mkdir()
        shutil.copy(KERNEL, kern / "images.py")
        (kern / "kernel-metadata.json").write_text(json.dumps({
            "id": f"{user}/{tag}-images", "title": f"{tag}-images", "code_file": "images.py",
            "language": "python", "kernel_type": "script", "is_private": True, "enable_gpu": True,
            "enable_internet": True, "dataset_sources": [f"{user}/{tag}"], "competition_sources": [],
            "kernel_sources": []}))
        time.sleep(20)
        kaggle("kernels", "push", "-p", str(kern))
    print(f"  {len(jobs)} image jobs started on Kaggle ({user}/{tag}-images)")
    return f"{user}/{tag}-images"


def fetch(slug: str, out_dir: str = "footage") -> None:
    load_env()
    ref = f"{os.environ['KAGGLE_USERNAME']}/{f'li-{slug}'[:45].lower()}-images"
    status = kaggle("kernels", "status", ref)
    if "complete" not in status.lower():
        raise SystemExit(f"not finished yet: {status.strip()}")
    folder = video_dir(slug) / out_dir
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        kaggle("kernels", "output", ref, "-p", tmp)
        got = 0
        for f in Path(tmp).glob("seg_*.jpg"):
            shutil.move(str(f), folder / f.name)
            got += 1
        cred = Path(tmp) / "credits.json"
        if cred.exists():
            book = folder / "credits.json"
            have = json.loads(book.read_text()) if book.exists() else {}
            have.update(json.loads(cred.read_text()))
            book.write_text(json.dumps(have, indent=1))
        log = Path(tmp) / "images.log"
        if log.exists():
            print(log.read_text()[-1500:])
    print(f"  {got} images -> {folder}")


if __name__ == "__main__":
    s = sys.argv[1]
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "footage"
    if "--fetch" in sys.argv:
        fetch(s, out)
    else:
        push(s, sys.argv[sys.argv.index("--only") + 1].split(","))
