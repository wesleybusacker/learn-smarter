"""Stage a rendered video for upload through Zapier's YouTube "Upload Video" action.

    python -m pipeline.stage <slug>

Zapier fetches the video from a link. This puts final.mp4 into the owner's PRIVATE Kaggle dataset
(<KAGGLE_USERNAME>/ll-uploads, as a new version holding only this file) and prints a signed Google
Storage link that works for 3 days, plus the title, description, tags and schedule time to send.
Nobody can open the dataset without the owner's Kaggle login; the signed link is the only way in.

After the Zapier upload, set the AI disclosure with Zapier's raw request (PUT videos?part=status with
containsSyntheticMedia) and add playlists. See docs/upload-zapier.md.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

from .common import config, load_spec, video_dir
from .upload import build_description

DATASET = "ll-uploads"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def signed_url(name: str) -> str:
    user, token = os.environ["KAGGLE_USERNAME"], os.environ["KAGGLE_API_TOKEN"]
    url = f"https://www.kaggle.com/api/v1/datasets/download/{user}/{DATASET}/{name}"
    opener = urllib.request.build_opener(_NoRedirect)
    for _ in range(5):
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            opener.open(req)
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307) and e.headers.get("Location"):
                return e.headers["Location"]
            if e.code == 429:  # Kaggle limits this server's address; retrying only extends the block
                raise SystemExit("Kaggle says too many requests (429). Stop and use the Studio drag-in route.")
        time.sleep(60)  # the new version is still processing; few, slow checks (Kaggle limits this server)
    raise SystemExit(f"Kaggle did not serve {name} yet; rerun in a minute.")


def stage(slug: str) -> dict:
    spec = load_spec(slug)
    spec.setdefault("slug", slug)
    src = video_dir(slug) / "final.mp4"
    name = f"{slug}.mp4"
    with tempfile.TemporaryDirectory() as d:
        shutil.copy(src, f"{d}/{name}")
        meta = {"title": DATASET, "id": f"{os.environ['KAGGLE_USERNAME']}/{DATASET}",
                "licenses": [{"name": "other"}], "isPrivate": True}
        with open(f"{d}/dataset-metadata.json", "w") as f:
            json.dump(meta, f)
        subprocess.run(["kaggle", "datasets", "version", "-p", d, "-m", slug], check=True)
    time.sleep(20)
    cfg = config()
    out = {
        "video": signed_url(name),
        "title": spec["title"] + (" #shorts" if spec.get("format") == "short" else ""),
        "description": build_description(spec, cfg),
        "tags": spec.get("tags", []),
        "publish_at": spec.get("publish_at"),  # set it in script.json (UTC, e.g. 2026-12-21T16:00:00Z = 6 PM SAST)
        "ai_realistic": bool(spec.get("ai_realistic") or spec.get("footage_source") == "ai"),
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return out


if __name__ == "__main__":
    stage(sys.argv[1])
