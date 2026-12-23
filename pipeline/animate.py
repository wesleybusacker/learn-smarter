"""Turn the AI stills into real moving shots, free, on Kaggle's GPUs (an open image-to-video model).

    python -m pipeline.animate <slug> [--only seg_00,seg_02_b] [--wait]

How it works (nothing runs on your own computer):
1. The stills (footage/seg_*.jpg) and a motion prompt for each go up to a private Kaggle dataset.
2. A private Kaggle notebook with a free GPU runs the open LTX-Video model on each still and makes a
   short clip (about 5 seconds, 24 fps) that starts on the still itself, so it matches what the
   image check approved.
3. The clips come back as footage/seg_*.mp4; the stills move to footage/stills/ (kept for reruns).
   Render then uses the clips; a still without a clip keeps its 3D camera move.

Needs KAGGLE_USERNAME and KAGGLE_API_TOKEN (or legacy KAGGLE_KEY) (a free Kaggle account with a verified phone, for GPU access).
Kaggle gives roughly 30 free GPU hours a week; a 10-minute video's 60 or so clips take a few hours.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .common import ROOT, config, load_env, load_spec, video_dir
from .footage import load_prompts

KERNEL_SCRIPT = ROOT / "pipeline" / "kaggle_animate_kernel.py"

# Words in a shot note that suggest what should move, and how.
MOTION_HINTS = [
    (("fire", "flame", "torch", "lamp", "candle", "hearth"), "flames flicker and the light dances softly"),
    (("dust", "smoke", "mist", "fog", "haze"), "dust and haze drift slowly through the light"),
    (("sea", "ocean", "wave", "water", "river"), "water moves gently"),
    (("crowd", "guests", "families", "people"), "people move naturally and subtly, small gestures"),
    (("collaps", "falling", "caving", "crash"), "debris falls and dust bursts outward"),
    (("wind", "cloak", "robe", "banner", "flag"), "fabric stirs in a light breeze"),
    (("bird", "sky", "cloud", "sunrise", "sunset"), "clouds drift and birds glide"),
]
CAMERA = {
    "close-up": "slow push in toward the face",
    "wide": "slow cinematic dolly forward",
    "extreme-wide": "slow drifting aerial camera",
    "aerial": "slow drifting aerial camera",
    "medium": "gentle handheld drift",
    "detail": "very slow push in",
    "low-angle": "slow tilt up",
}


def motion_prompt(note: str, image_prompt: str) -> str:
    low = note.lower()
    shot = low.split(":", 1)[0].strip() if ":" in low else ""
    moves = [m for keys, m in MOTION_HINTS if any(k in low for k in keys)][:2]
    camera = CAMERA.get(shot, "slow, steady cinematic camera move")
    scene = image_prompt.split(" Setting and period:")[0]
    return (f"{scene} {camera}; " + ("; ".join(moves) + "; " if moves else "")
            + "realistic natural motion, cinematic film footage, stable faces and hands, no text")


MOTION_ASK = """You write the prompt for an image-to-video model (LTX-Video) that animates this still into
a 5-second shot of a cinematic history documentary. The shot was meant to show: {note}

Write ONE paragraph, 50-90 words, present tense, in this order: what the shot shows (main subject first,
as it looks in the image); the ONE main movement that brings it to life, chosen to fit the moment (a
person's small action, an expression change, fire, cloth, dust, water, crowds); one slow camera move
(push in, dolly, pan, tilt or a gentle drift); the light and mood. Keep movement subtle and physically
plausible: nothing that needs new people, objects, text or a cut to appear, no fast action, no talking.
People keep facing and moving the way they do in the image: never turn around, turn to the camera, change
direction, stand up or sit down. Prefer small motions (breathing, a glance, a hand gesture, hair or cloth in the
wind) over walking; if someone walks, it is a few slow steps in the same direction they already face.
Answer JSON: {{"prompt": "..."}}"""


def smart_motion(still: Path, note: str, fallback: str, key: str) -> str:
    """Gemini looks at the approved still and writes a motion prompt that fits it; keywords if it can't."""
    if not key:
        return fallback
    from .imagecheck import ask, small_jpeg
    for attempt in range(3):
        try:
            ans = ask([{"text": MOTION_ASK.format(note=note)},
                       {"inline_data": {"mime_type": "image/jpeg", "data": small_jpeg(still)}}], key)
            text = (ans.get("prompt") if isinstance(ans, dict) else "") or ""
            if len(text) > 40:
                return text.strip() + " Realistic natural motion, stable faces and hands, no text."
        except Exception:
            time.sleep(5 * (attempt + 1))
    return fallback


def kaggle(*args: str, capture: bool = True) -> str:
    cli = Path(sys.executable).parent / "kaggle"
    out = subprocess.run([str(cli) if cli.exists() else "kaggle", *args], capture_output=capture, text=True)
    text = (out.stdout or "") + (out.stderr or "")
    if "429" in text or "rate limited" in text.lower():  # never loop on Kaggle's rate limit
        raise SystemExit("Kaggle says too many requests (429). Stop; retrying only extends the block.")
    if out.returncode or "error:" in text.lower():  # the CLI sometimes reports errors with exit code 0
        raise RuntimeError(f"kaggle {' '.join(args[:2])} failed: {text[-600:].strip()}")
    return out.stdout


def animate(slug: str, only: list[str] | None = None, wait: bool = True) -> None:
    load_env()
    user = os.environ.get("KAGGLE_USERNAME")
    if not user or not (os.environ.get("KAGGLE_KEY") or os.environ.get("KAGGLE_API_TOKEN")):
        raise SystemExit("KAGGLE_USERNAME and KAGGLE_API_TOKEN are not set (free Kaggle account, Settings > API Tokens)")
    cfg = config().get("animation", {})
    folder = video_dir(slug) / "footage"
    log = load_prompts(folder)
    # Stills made elsewhere (Kaggle Z-Image, Commons) have no entry in prompts.json: use the script's shot note.
    spec = load_spec(slug)
    for i, seg in enumerate(spec["segments"]):
        shots = seg.get("visual") or []
        for j, q in enumerate(shots if isinstance(shots, list) else [shots]):
            name = f"seg_{i:02d}" + ("" if j == 0 else "_" + chr(97 + j))
            if isinstance(q, str) and (name not in log or log[name].get("note") != q):
                log[name] = {"note": q, "prompt": q}
    jobs = []
    for name, info in sorted(log.items()):
        still = folder / f"{name}.jpg"
        if only and name not in only:
            continue
        if not still.exists() or (folder / f"{name}.mp4").exists():
            continue
        fallback = motion_prompt(info.get("note", ""), info.get("prompt", ""))
        jobs.append({"name": name, "image": f"{name}.jpg",
                     "prompt": smart_motion(still, info.get("note", ""), fallback, os.environ.get("GEMINI_API_KEY", ""))})
        print(f"  {name}: {jobs[-1]['prompt'][:110]}...")
    if not jobs:
        print("  nothing to animate (no stills without a clip)")
        return

    tag = f"ls-{slug}"[:45].lower()
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        data.mkdir()
        for j in jobs:
            shutil.copy(folder / j["image"], data / j["image"])
        settings = {"seconds": float(cfg.get("seconds", 5)), "width": int(cfg.get("width", 768)),
                    "height": int(cfg.get("height", 448)), "steps": int(cfg.get("steps", 30)),
                    "model": cfg.get("model", "Lightricks/LTX-Video")}
        (data / "jobs.json").write_text(json.dumps({"jobs": jobs, "settings": settings}, indent=1))
        shutil.copy(KERNEL_SCRIPT, data / "animate_kernel.py")  # lets a website notebook run it too
        (data / "dataset-metadata.json").write_text(json.dumps(
            {"title": tag, "id": f"{user}/{tag}", "licenses": [{"name": "CC0-1.0"}]}))
        try:
            kaggle("datasets", "version", "-p", str(data), "-m", "new shots", "--dir-mode", "zip")
        except RuntimeError:
            kaggle("datasets", "create", "-p", str(data), "--dir-mode", "zip")  # private by default
        print(f"  uploaded {len(jobs)} stills to a private Kaggle dataset")

        kern = Path(tmp) / "kernel"
        kern.mkdir()
        shutil.copy(KERNEL_SCRIPT, kern / "animate.py")
        (kern / "kernel-metadata.json").write_text(json.dumps({
            "id": f"{user}/{tag}-animate", "title": f"{tag}-animate", "code_file": "animate.py",
            "language": "python", "kernel_type": "script", "is_private": True, "enable_gpu": True,
            "enable_internet": True, "dataset_sources": [f"{user}/{tag}"], "competition_sources": [],
            "kernel_sources": []}))
        time.sleep(20)  # let the new dataset version settle before the notebook mounts it
        try:
            kaggle("kernels", "push", "-p", str(kern))
        except RuntimeError as e:
            if "too new" not in str(e).lower():
                raise
            print("  Kaggle won't start notebooks from the API for new accounts yet. On kaggle.com: new\n"
                  f"  notebook, GPU T4, add input {user}/{tag}, run:\n"
                  "  exec(open(__import__('glob').glob('/kaggle/input/**/animate_kernel.py', recursive=True)[0]).read())")
            return
        print("  started the free GPU notebook on Kaggle")
    if wait:
        fetch(slug, user, tag)


CLIP_ASK = """These are 3 frames (start, middle, end) from one 4-second AI-animated shot for a history
documentary. Judge only whether the motion is believable. Reject it if: a face changes, melts or becomes a
different person; a person turns around, turns to the camera or reverses direction; hands, limbs or
bodies distort or merge; objects morph or appear from nowhere; readable text appears. Small natural motion,
camera moves, flicker and drifting dust are fine. Answer JSON: {"ok": true or false, "problem": "short reason"}"""


def clip_problem(clip: Path, key: str) -> str:
    """Free check with Gemini vision: an empty string when the clip looks natural, else the reason."""
    if not key:
        return ""
    from .imagecheck import ask, small_jpeg
    parts = [{"text": CLIP_ASK}]
    with tempfile.TemporaryDirectory() as tmp:
        for k, sel in enumerate((r"eq(n\,0)", r"eq(n\,48)", r"eq(n\,96)")):
            frame = Path(tmp) / f"f{k}.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-vf", f"select={sel}",
                            "-frames:v", "1", str(frame)], check=False)
            if frame.exists():
                parts.append({"inline_data": {"mime_type": "image/jpeg", "data": small_jpeg(frame)}})
        if len(parts) < 4:
            return ""  # couldn't read the frames: never judge a clip blind
        for attempt in range(3):
            try:
                ans = ask(parts, key)
                ans = ans[0] if isinstance(ans, list) and ans else ans
                if isinstance(ans, dict) and "ok" in ans:
                    return "" if ans["ok"] else (ans.get("problem") or "looks unnatural")
            except Exception as e:  # noqa: BLE001
                print(f"  clip check retry ({e})")
            time.sleep(5 * (attempt + 1))
    return ""  # check unavailable: keep the clip, and say so in the review


def fetch(slug: str, user: str | None = None, tag: str | None = None, timeout_min: int = 300) -> None:
    load_env()
    user = user or os.environ["KAGGLE_USERNAME"]
    tag = tag or f"ls-{slug}"[:45].lower()
    ref = f"{user}/{tag}-animate"
    start = time.time()
    while True:
        status = kaggle("kernels", "status", ref)
        low = status.lower()
        if "complete" in low:
            break
        if "error" in low or "cancel" in low:
            raise SystemExit(f"Kaggle notebook stopped: {status.strip()}  (log: kaggle kernels output {ref})")
        if time.time() - start > timeout_min * 60:
            raise SystemExit(f"still running after {timeout_min} min; run `python -m pipeline.animate {slug} --fetch` later")
        print(f"  {status.strip()} ({(time.time() - start) / 60:.0f} min)")
        time.sleep(600)  # clips take hours; a check a minute helped get this server blocked (Dec 2026)
    folder = video_dir(slug) / "footage"
    stills = folder / "stills"
    stills.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        kaggle("kernels", "output", ref, "-p", tmp)
        got = 0
        rejected = folder / "rejected_clips"
        key = os.environ.get("GEMINI_API_KEY", "")
        for clip in sorted(Path(tmp).glob("seg_*.mp4")):
            problem = clip_problem(clip, key)
            if problem:
                rejected.mkdir(exist_ok=True)
                shutil.move(str(clip), rejected / clip.name)
                print(f"  {clip.stem}: clip rejected ({problem}); the still keeps its camera move")
                continue
            still = folder / f"{clip.stem}.jpg"
            if still.exists():
                shutil.move(str(still), stills / still.name)
            shutil.move(str(clip), folder / clip.name)
            got += 1
        log = Path(tmp) / "animate.log"
        if log.exists():
            print(log.read_text()[-1500:])
    print(f"Animated {got} shots -> {folder}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    s = sys.argv[1]
    if "--fetch" in sys.argv:
        fetch(s)
    else:
        only = None
        if "--only" in sys.argv:
            only = sys.argv[sys.argv.index("--only") + 1].split(",")
        animate(s, only, wait="--no-wait" not in sys.argv)
