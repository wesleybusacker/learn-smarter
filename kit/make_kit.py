"""Export a clean, niche-free copy of this channel machine for a new channel.

    python kit/make_kit.py <output folder> [--zip]

Copies the pipeline, the Claude commands, the playbook and the production lessons, and swaps every
channel-specific file (channel bible, products, lessons, ideas, CLAUDE.md, upload notes) for the
templates in kit/templates. Videos, data, music and brand files of this channel are left out.
Read-only for this repository: it never changes anything here.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "kit" / "templates"

COPY = [
    "pipeline", ".claude/commands", "assets/fonts", "requirements.txt", ".gitignore",
    "docs/cinematic-playbook.md", "docs/process-lessons.md",
]
EMPTY_DIRS = ["models", "assets/music", "assets/sfx", "content/videos", "data/stats", "data/trends"]
EXAMPLE = "content/videos/greek-memory-palace/script.json"   # a full cinematic script, for the format

# Channel-specific strings inside copied files: (file, old, new)
SWAPS = [
    ("pipeline/stage.py", 'DATASET = "ll-uploads"',
     'DATASET = os.environ.get("KAGGLE_UPLOAD_DATASET", "channel-uploads")'),
    ("pipeline/stage.py", "<KAGGLE_USERNAME>/ll-uploads", "<KAGGLE_USERNAME>/<KAGGLE_UPLOAD_DATASET>"),
    ("pipeline/kaggle_image_kernel.py", "LearnLikeTheAncients/1.0", "ChannelPipeline/1.0"),
]


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    out = Path(args[0]).resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)

    for rel in COPY:
        src, dst = ROOT / rel, out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(src, dst)
    for rel in EMPTY_DIRS:
        (out / rel).mkdir(parents=True, exist_ok=True)
        (out / rel / ".gitkeep").touch()
    for src in TEMPLATES.rglob("*"):
        if src.is_file():
            dst = out / src.relative_to(TEMPLATES)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    if (ROOT / EXAMPLE).exists():
        shutil.copy2(ROOT / EXAMPLE, out / "docs" / "example-script.json")

    for rel, old, new in SWAPS:
        p = out / rel
        text = p.read_text(encoding="utf-8")
        if old not in text:
            raise SystemExit(f"kit is out of date: '{old}' not found in {rel}")
        p.write_text(text.replace(old, new), encoding="utf-8")

    lessons = out / "docs" / "process-lessons.md"
    lessons.write_text(lessons.read_text(encoding="utf-8").replace(
        "# Process lessons\n",
        "# Process lessons\n\n> Carried over from the first channel (its videos are named as examples). "
        "The rules apply to every channel; add this channel's own lessons on top.\n", 1), encoding="utf-8")

    print(f"Kit written to {out}")
    if "--zip" in sys.argv:
        z = shutil.make_archive(str(out), "zip", out.parent, out.name)
        print(f"Zip: {z}")


if __name__ == "__main__":
    main()
