"""Thumbnails: one striking AI image in the film's style + bold text, in 3 versions for the owner to pick.

script.json:
  "thumbnail": {"scene": "close-up: [simonides] in the dust of the collapsed hall, eyes closed",
                "text_options": ["HE SAW THE DEAD", "THE GREEK MEMORY TRICK", "2,500 YEARS OLD"]}
Text: 2-4 words, never the title repeated. The scene: one face or one object, big, high contrast,
readable at phone size. Writes thumbnails/thumb_1.jpg ... and thumbnails/scene.jpg.
Usage: python -m pipeline.thumbnail <slug> [--remake]
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from .common import config, load_env, load_spec, video_dir
from .graphics import font

W, H = 1280, 720


def wrap(text: str, max_chars: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return lines + ([cur] if cur else [])


def compose(scene: Path, text: str, out: Path, side: str) -> None:
    im = Image.open(scene).convert("RGB")
    im = im.resize((W, int(im.height * W / im.width)))
    im = im.crop((0, (im.height - H) // 2, W, (im.height - H) // 2 + H))
    im = ImageEnhance.Contrast(im).enhance(1.15)
    im = ImageEnhance.Color(im).enhance(1.1)
    # darken the side the text sits on so it reads at phone size
    shade = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(shade)
    for x in range(W):
        t = x / W if side == "right" else 1 - x / W
        d.line([(x, 0), (x, H)], fill=int(190 * max(0.0, t - 0.25) / 0.75))
    im = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), im, shade)
    lines = wrap(text.upper(), 9)
    size = 124 if len(lines) <= 2 else 100
    f = font(size)
    d = ImageDraw.Draw(im)
    block_h = len(lines) * int(size * 1.05)
    y = (H - block_h) // 2
    for i, line in enumerate(lines):
        w = d.textlength(line, font=f)
        x = W - 60 - w if side == "right" else 60
        col = (255, 196, 64) if i == len(lines) - 1 else (255, 255, 255)
        d.text((x, y), line, font=f, fill=col, stroke_width=6, stroke_fill=(0, 0, 0))
        y += int(size * 1.05)
    im.filter(ImageFilter.SHARPEN).save(out, "JPEG", quality=92)


def make(slug: str, remake: bool = False) -> list[Path]:
    load_env()
    cfg = config()
    spec = load_spec(slug)
    thumb = spec.get("thumbnail") or {}
    if not thumb.get("scene") or not thumb.get("text_options"):
        raise SystemExit('Add "thumbnail": {"scene": ..., "text_options": [3 short texts]} to script.json')
    folder = video_dir(slug) / "thumbnails"
    folder.mkdir(exist_ok=True)
    scene = folder / "scene.jpg"
    if remake or not scene.exists():
        from .aiimages import generate
        from .prompts import build, video_seed
        ai_cfg = cfg.get("ai_images", {})
        refs = {}
        cast_dir = video_dir(slug) / "footage"
        other = "left" if thumb.get("text_side", "right") == "right" else "right"
        prompt, names = build(thumb["scene"] + f", the subject placed in the {other} third of the frame, "
                              f"the {thumb.get('text_side', 'right')} half dark and empty, dramatic lighting, "
                              "strong contrast, one clear subject", spec, cfg,
                              with_refs="flux-2" in ai_cfg.get("model", ""), seg_index=0)
        for n in names:
            p = cast_dir / f"cast_{n}.jpg"
            if p.exists():
                refs[n] = p
        scene = generate(prompt, 1344, 768, scene, ai_cfg, refs=list(refs.values()), seed=video_seed(slug) + 7)
    outs = []
    for i, text in enumerate(thumb["text_options"][:3], 1):
        out = folder / f"thumb_{i}.jpg"
        compose(scene, text, out, side=thumb.get("text_side", "right"))
        outs.append(out)
        print(f"  thumbnail {i}: '{text}' -> {out}")
    return outs


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m pipeline.thumbnail <slug> [--remake]")
    make(sys.argv[1], remake="--remake" in sys.argv)
