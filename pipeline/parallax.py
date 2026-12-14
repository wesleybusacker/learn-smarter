"""Turn a still into a moving shot: a 2.5D camera move with real depth (near things move more than far ones).

A small depth model (Depth Anything V2 small, Apache-2.0, runs on the CPU) guesses how far away every
pixel is. Each frame then moves a virtual camera a little: a dolly in, a dolly out or a sideways slide,
so people and pillars slide past the background the way they would in filmed footage.

The model (about 100 MB) downloads the first time to models/depth_anything_v2_small.onnx.
If it or OpenCV is missing, render.py falls back to the flat zoom.
"""
from __future__ import annotations

import subprocess
import urllib.request
from pathlib import Path

import numpy as np

from .common import ROOT

MODEL = ROOT / "models" / "depth_anything_v2_small.onnx"
MODEL_URL = "https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx"
_session = None


def available() -> bool:
    try:
        import cv2  # noqa: F401
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    if not MODEL.exists():
        try:
            print("  downloading the depth model (about 100 MB, once)")
            MODEL.parent.mkdir(exist_ok=True)
            urllib.request.urlretrieve(MODEL_URL, MODEL)
        except Exception as exc:
            print(f"  depth model download failed ({exc}); using flat zooms")
            return False
    return True


def depth_map(img: np.ndarray) -> np.ndarray:
    """0 = far, 1 = near, same size as img (RGB uint8)."""
    import cv2
    import onnxruntime as ort
    global _session
    if _session is None:
        _session = ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])
    h, w = img.shape[:2]
    ih = 518
    iw = max(14, round(w / h * ih / 14) * 14)
    x = cv2.resize(img, (iw, ih), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    d = _session.run(None, {_session.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype(np.float32)})[0][0]
    d = (d - d.min()) / (d.max() - d.min() + 1e-6)
    d = cv2.resize(d, (w, h), interpolation=cv2.INTER_CUBIC)
    return cv2.GaussianBlur(d, (0, 0), max(w, h) / 300)  # soft edges hide stretching at outlines


def render(src: Path, out: Path, width: int, height: int, frames: int, fps: int, kind: int,
           strength: float, x264: list[str]) -> None:
    import cv2
    img = cv2.imread(str(src), cv2.IMREAD_COLOR)[:, :, ::-1]
    margin = 1.0 + 0.10 * strength / 0.06 if strength > 0 else 1.08
    mw, mh = int(width * margin), int(height * margin)
    scale = max(mw / img.shape[1], mh / img.shape[0])
    img = cv2.resize(img, (round(img.shape[1] * scale), round(img.shape[0] * scale)), interpolation=cv2.INTER_LANCZOS4)
    depth = depth_map(img)
    ih, iw = img.shape[:2]
    cx, cy = iw / 2, ih / 2
    u, v = np.meshgrid(np.arange(width, dtype=np.float32) - width / 2, np.arange(height, dtype=np.float32) - height / 2)
    # Depth seen from the output's point of view (good enough for small moves).
    d_out = cv2.resize(depth[int(cy - height / 2):int(cy + height / 2), int(cx - width / 2):int(cx + width / 2)],
                       (width, height)).astype(np.float32)
    slide = (iw - width) * 0.42            # widest sideways move the margin allows
    push = strength * 1.6                  # how far a dolly travels
    proc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", *x264, str(out)],
                            stdin=subprocess.PIPE)
    for n in range(frames):
        p = n / max(frames - 1, 1)
        e = 0.5 - 0.5 * np.cos(np.pi * p)  # ease in and out
        if kind == 0:      # dolly in: near things grow faster than far ones
            z = 1.0 + push * e * (0.35 + 0.65 * d_out)
            sx, sy = u / z, v / z
        elif kind == 1:    # dolly out
            z = 1.0 + push * (1 - e) * (0.35 + 0.65 * d_out)
            sx, sy = u / z, v / z
        else:              # slide sideways: near things pass faster than far ones
            dirn = 1 if kind == 2 else -1
            off = dirn * slide * (e - 0.5)
            sx = u / (1 + push * 0.4) + off * (0.25 + 0.75 * d_out)
            sy = v / (1 + push * 0.4)
        frame = cv2.remap(img, (sx + cx).astype(np.float32), (sy + cy).astype(np.float32),
                          interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        proc.stdin.write(np.ascontiguousarray(frame).tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError(f"ffmpeg failed writing {out}")
