"""AI-generated stills for the cinematic look, made free with Cloudflare Workers AI.

Used by the footage step when `footage.source` is "ai" (config) or a script sets "footage_source": "ai".
Each `visual` string becomes an image prompt; the channel's `ai_images.style` is added to every
prompt so the whole video shares one look. The render step moves each still (slow push-in).

Free tier: 10,000 neurons a day (resets 00:00 UTC). Roughly: flux-2-klein-4b at 1344x768 costs
~160 neurons (about 60 images a day, native 16:9, the default); flux-1-schnell ~60 neurons (about 170
a day, but square only, so the render crops it); flux-2-klein-9b ~1,500 (only about 6 a day). Needs CLOUDFLARE_ACCOUNT_ID and
CLOUDFLARE_API_TOKEN (a token made from the "Workers AI" template).
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path

API = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"


class QuotaReached(Exception):
    pass


def _post(url: str, token: str, data: bytes, content_type: str) -> dict:
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            raw = r.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")[:400]
        if exc.code == 429 or "neuron" in body.lower() or "limit" in body.lower():
            raise QuotaReached(body)
        raise RuntimeError(f"Cloudflare {exc.code}: {body}")
    if raw[:2] == b"\xff\xd8" or raw[:4] == b"\x89PNG":  # some models answer with the image itself
        return {"_bytes": raw}
    return json.loads(raw)


def _multipart(fields: dict, files: dict | None = None) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    out = b""
    for k, v in fields.items():
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n").encode()
    for k, path in (files or {}).items():
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{Path(path).name}\"\r\n"
                f"Content-Type: image/jpeg\r\n\r\n").encode() + Path(path).read_bytes() + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return out, f"multipart/form-data; boundary={boundary}"


def generate(prompt: str, width: int, height: int, out: Path, cfg: dict, refs: list[Path] | None = None,
             seed: int | None = None) -> Path:
    """Make one image. `prompt` is used as given (pipeline/prompts.py builds it).
    `refs`: up to 4 reference images (FLUX.2 only) so a character looks the same in every shot."""
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    token = os.environ.get("CLOUDFLARE_API_TOKEN")
    if not account or not token:
        raise RuntimeError("CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN are not set")
    model = cfg.get("model", "@cf/black-forest-labs/flux-1-schnell")
    full = prompt
    url = API.format(account=account, model=model)
    if "flux-2" in model:  # FLUX.2 models take multipart form fields
        fields = {"prompt": full, "width": width, "height": height}
        if seed is not None:
            fields["seed"] = seed
        files = {f"input_image_{i}": r for i, r in enumerate((refs or [])[:4])}
        data, ctype = _multipart(fields, files)
    else:  # FLUX.1 schnell takes JSON and only makes 1024x1024 squares (render crops them to fit)
        data, ctype = json.dumps({"prompt": full, "steps": int(cfg.get("steps", 4))}).encode(), "application/json"
    res = _post(url, token, data, ctype)
    if "_bytes" in res:
        raw = res["_bytes"]
    else:
        result = res.get("result", res)
        img = result.get("image") if isinstance(result, dict) else None
        if not img:
            raise RuntimeError(f"no image in answer: {str(res)[:300]}")
        raw = base64.b64decode(img)
    out = out.with_suffix(".jpg" if raw[:2] == b"\xff\xd8" else ".png")
    out.write_bytes(raw)
    return out
