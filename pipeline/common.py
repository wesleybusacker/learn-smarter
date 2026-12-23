"""Shared paths, config and helpers for the pipeline."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "channel.yaml"
PRODUCTS_PATH = ROOT / "config" / "products.yaml"
VIDEOS_DIR = ROOT / "content" / "videos"
DATA_DIR = ROOT / "data"
MODELS_DIR = ROOT / "models"

STATUSES = ["idea", "scripted", "voiced", "rendered", "approved", "uploaded-private", "scheduled",
            "published", "rejected"]


def load_env() -> None:
    """Load KEY=VALUE pairs from .env into os.environ (no extra dependency)."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def products() -> dict[str, dict]:
    if not PRODUCTS_PATH.exists():
        return {}
    data = yaml.safe_load(PRODUCTS_PATH.read_text(encoding="utf-8")) or {}
    return {p["id"]: p for p in data.get("products", []) if p.get("id")}


def offer_link(product: dict, slug: str) -> str:
    """The product URL, with a per-video tracking tag when the product asks for one."""
    url = (product.get("url") or "").strip()
    if not url or not product.get("tracking", True):
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}utm_source=youtube&utm_medium=video&utm_campaign={slug}"


def slugify(text: str, max_len: int = 60) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].rstrip("-") or "video"


def video_dir(slug: str) -> Path:
    return VIDEOS_DIR / slug


def load_spec(slug: str) -> dict:
    path = video_dir(slug) / "script.json"
    if not path.exists():
        raise SystemExit(f"No script at {path}. Run /make first.")
    return json.loads(path.read_text(encoding="utf-8"))


def save_spec(slug: str, spec: dict) -> None:
    path = video_dir(slug) / "script.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def golive_notes(slug: str) -> dict:
    """golive.json: the pinned comment text, and proof of the steps only Studio can show."""
    path = video_dir(slug) / "golive.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def set_status(slug: str, status: str) -> None:
    if status not in STATUSES:
        raise ValueError(f"Unknown status {status}")
    spec = load_spec(slug)
    spec["status"] = status
    save_spec(slug, spec)


def fmt_settings(spec: dict, cfg: dict) -> dict:
    return cfg["shorts"] if spec.get("format", "short") == "short" else cfg["long"]


def visuals(seg: dict) -> list:
    """A segment's shots as a list: stock searches (strings) and drawn graphics (dicts, see graphics.py)."""
    v = seg.get("visual")
    items = v if isinstance(v, list) else [v] if v else []
    out = [x if isinstance(x, dict) else str(x).strip() for x in items]
    out = [x for x in out if x]
    return out or [seg.get("text", "")[:60]]


def run(cmd: list[str], cwd: Path | None = None) -> None:
    """Run a command, raising with its stderr tail on failure."""
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        raise RuntimeError(f"Command failed: {' '.join(str(c) for c in cmd[:6])} ...\n{tail}")


def media_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def media_size(path: Path) -> tuple[int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
         "-of", "csv=p=0:s=x", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip().splitlines()[0]
    w, h = out.split("x")[:2]
    return int(w), int(h)


def all_specs() -> list[dict]:
    specs = []
    for path in sorted(VIDEOS_DIR.glob("*/script.json")):
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
            spec.setdefault("slug", path.parent.name)
            specs.append(spec)
        except json.JSONDecodeError:
            pass
    return specs
