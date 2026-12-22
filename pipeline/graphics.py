"""Drawn, animated visuals for the moments stock footage can't show.

A segment's `visual` list can mix stock searches (strings) with graphics (objects):

  {"graphic": "title",  "text": "THE FORGETTING CURVE", "sub": "Ebbinghaus, 1885"}
  {"graphic": "number", "value": "2/3", "label": "of the effort, one day later"}
  {"graphic": "curve",  "title": "How fast we forget", "x_label": "Time", "y_label": "Remembered",
                        "marks": ["20 min", "1 hour", "1 day"], "reviews": false}
  {"graphic": "bars",   "title": "Remembered a week later", "items": [["Rereading", 40], ["Recall practice", 60]],
                        "unit": "%", "show_values": false}
  {"graphic": "steps",  "title": "Try it tonight", "items": ["Close your notes", "Write what you remember"]}
  {"graphic": "quote",  "text": "Recall feels hard. That's why it works.", "source": "optional credit"}
  {"graphic": "squares", "side": 3, "label": "3 x 3 = 9"}   (or "diagonal": true: the square on the diagonal)

Only draw numbers your sources support: `bars` hides the values unless `show_values` is true, and
`curve` draws the general shape, not data, unless you pass `points` ([[x, y], ...], y from 0-100).
Set "reviews": true on a curve to show spaced reviews pushing memory back up (a sawtooth).
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .common import ROOT

FPS = 30
FONT = ROOT / "assets" / "fonts" / "Montserrat-ExtraBold.ttf"
BG_TOP, BG_BOTTOM = (13, 20, 38), (28, 38, 66)
WHITE, GOLD, MUTED, ACCENT2 = (255, 255, 255), (255, 200, 40), (150, 165, 195), (90, 200, 250)


def ease_out(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def ease_back(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), max(8, int(size)))


def background(w: int, h: int) -> Image.Image:
    top = Image.new("RGB", (w, h), BG_TOP)
    bottom = Image.new("RGB", (w, h), BG_BOTTOM)
    mask = Image.linear_gradient("L").resize((w, h))
    img = Image.composite(bottom, top, mask)
    d = ImageDraw.Draw(img)
    step = max(40, w // 18)
    for x in range(step // 2, w, step):  # faint dot grid
        for y in range(step // 2, h, step):
            d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(40, 52, 84))
    return img


def wrap(text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if f.getlength(trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def centered(d: ImageDraw.ImageDraw, text: str, f, cx: float, y: float, fill, alpha: float = 1.0, bg=None) -> None:
    w = f.getlength(text)
    col = tuple(int(c * alpha + b * (1 - alpha)) for c, b in zip(fill, bg or BG_TOP))
    d.text((cx - w / 2, y), text, font=f, fill=col)


class Layout:
    """Content box that keeps clear of the captions (bottom) and the label (top)."""

    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.vertical = h > w
        self.x0 = int(w * 0.08)
        self.x1 = int(w * 0.92)
        self.y0 = int(h * (0.14 if self.vertical else 0.10))
        self.y1 = int(h * (0.64 if self.vertical else 0.80))
        # vertical frames have room to spare: draw everything about 20% bigger
        self.unit = int(min(w, h) * (1.2 if self.vertical else 1.0))

    @property
    def cw(self):
        return self.x1 - self.x0

    @property
    def cx(self):
        return (self.x0 + self.x1) / 2


# ---------- the graphics: each draws one frame at time t (seconds) ----------

def draw_title(img, L: Layout, g: dict, t: float, dur: float) -> None:
    d = ImageDraw.Draw(img)
    f = font(L.unit * 0.11)
    lines = wrap(g.get("text", ""), f, L.cw)
    words_total = sum(len(x.split()) for x in lines)
    line_h = f.size * 1.2
    y = (L.y0 + L.y1) / 2 - line_h * len(lines) / 2
    k = 0
    for line in lines:
        words = line.split()
        x = L.cx - f.getlength(line) / 2
        for word in words:
            p = ease_back((t - 0.12 * k) / 0.35)
            if p > 0:
                size = f.size * (0.6 + 0.4 * min(p, 1.15))
                fw = font(size)
                wx = x + (f.getlength(word) - fw.getlength(word)) / 2
                wy = y + (f.size - size) / 2
                d.text((wx, wy), word, font=fw, fill=GOLD if k == words_total - 1 else WHITE)
            x += f.getlength(word + " ")
            k += 1
        y += line_h
    if g.get("sub"):
        a = ease_out((t - 0.12 * words_total - 0.2) / 0.4)
        if a > 0:
            centered(d, g["sub"], font(L.unit * 0.045), L.cx, y + f.size * 0.4, MUTED, a)


def draw_number(img, L: Layout, g: dict, t: float, dur: float) -> None:
    d = ImageDraw.Draw(img)
    value = str(g.get("value", ""))
    p = ease_back(t / 0.5)
    shown = value
    num = value.rstrip("%x")
    if num.replace(".", "", 1).isdigit():  # count up plain numbers and percentages
        target = float(num)
        cur = target * ease_out(t / 0.9)
        shown = (f"{cur:.0f}" if target.is_integer() else f"{cur:.1f}") + value[len(num):]
    size = L.unit * 0.30
    full = font(size).getlength(value)
    if full > L.cw:  # "30 min" was cut off at the edges of a vertical Short: shrink to fit the width
        size *= L.cw / full
    f = font(size * (0.5 + 0.5 * min(p, 1.1)))
    cy = (L.y0 + L.y1) / 2 - L.unit * 0.12
    centered(d, shown, f, L.cx, cy - f.size / 2, GOLD)
    if g.get("label"):
        a = ease_out((t - 0.4) / 0.4)
        fl = font(L.unit * 0.055)
        for i, line in enumerate(wrap(g["label"], fl, L.cw)):
            centered(d, line, fl, L.cx, cy + L.unit * 0.2 + i * fl.size * 1.25, WHITE, a)


def curve_points(g: dict) -> list[tuple[float, float]]:
    if g.get("points"):
        pts = [(float(x), float(y)) for x, y in g["points"]]
        xmax = max(x for x, _ in pts) or 1
        return [(x / xmax, y / 100) for x, y in pts]
    n = 120
    if g.get("reviews"):  # spaced reviews: each one restores memory and slows the next drop
        out, level, start, rate = [], 1.0, 0.0, 6.0
        reviews = [0.18, 0.42, 0.75]
        for i in range(n + 1):
            x = i / n
            if reviews and x >= reviews[0]:
                reviews.pop(0)
                start, level, rate = x, 1.0, rate / 2.2
            out.append((x, 0.25 + 0.75 * level * math.exp(-rate * (x - start))))
        return out
    return [(i / n, 0.22 + 0.78 * math.exp(-6 * (i / n) ** 0.6)) for i in range(n + 1)]


def draw_curve(img, L: Layout, g: dict, t: float, dur: float) -> None:
    d = ImageDraw.Draw(img)
    ft = font(L.unit * 0.06)
    top = L.y0
    if g.get("title"):
        for i, line in enumerate(wrap(g["title"], ft, L.cw)):
            centered(d, line, ft, L.cx, top + i * ft.size * 1.2, WHITE, ease_out(t / 0.3))
        top += ft.size * 1.3 * len(wrap(g["title"], ft, L.cw)) + L.unit * 0.04
    fa = font(L.unit * 0.04)
    gx0, gx1 = L.x0 + fa.size * 1.6, L.x1
    gy0, gy1 = top, L.y1 - fa.size * 1.8
    lw = max(3, L.unit // 220)
    d.line((gx0, gy0, gx0, gy1, gx1, gy1), fill=MUTED, width=lw)
    d.text((gx1 - fa.getlength(g.get("x_label", "Time")), gy1 + fa.size * 0.4), g.get("x_label", "Time"), font=fa, fill=MUTED)
    ylab = Image.new("RGBA", (int(fa.getlength(g.get("y_label", "Remembered"))) + 4, fa.size + 8), (0, 0, 0, 0))
    ImageDraw.Draw(ylab).text((0, 0), g.get("y_label", "Remembered"), font=fa, fill=MUTED)
    ylab = ylab.rotate(90, expand=True)
    img.paste(ylab, (int(gx0 - fa.size * 1.5), int(gy0)), ylab)
    pts = curve_points(g)
    p = ease_out((t - 0.2) / max(0.8, min(2.2, dur * 0.6)))
    k = max(2, int(len(pts) * p))
    xy = [(gx0 + x * (gx1 - gx0), gy1 - y * (gy1 - gy0)) for x, y in pts[:k]]
    if len(xy) >= 2:
        d.line(xy, fill=GOLD, width=lw * 3, joint="curve")
        hx, hy = xy[-1]
        r = lw * 4
        d.ellipse((hx - r, hy - r, hx + r, hy + r), fill=WHITE)
    marks = g.get("marks") or []
    for i, label in enumerate(marks):  # evenly spaced labels along the time axis
        mx = gx0 + (gx1 - gx0) * (i + 1) / (len(marks) + 1)
        a = ease_out((p * (len(marks) + 1) - (i + 1)) * 2)
        if a > 0:
            d.line((mx, gy1 - lw * 3, mx, gy1 + lw * 3), fill=WHITE, width=lw)
            centered(d, label, fa, mx, gy1 + fa.size * 0.4, WHITE, a)


def draw_bars(img, L: Layout, g: dict, t: float, dur: float) -> None:
    d = ImageDraw.Draw(img)
    items = g.get("items") or []
    ft = font(L.unit * 0.06)
    top = L.y0
    if g.get("title"):
        lines = wrap(g["title"], ft, L.cw)
        for i, line in enumerate(lines):
            centered(d, line, ft, L.cx, top + i * ft.size * 1.2, WHITE, ease_out(t / 0.3))
        top += ft.size * 1.3 * len(lines) + L.unit * 0.05
    if not items:
        return
    fl = font(L.unit * 0.05)
    vmax = max(float(v) for _, v in items) or 1
    row_h = (L.y1 - top) / len(items)
    bar_h = min(row_h * 0.42, L.unit * 0.09)
    colors = [MUTED, GOLD, ACCENT2, WHITE]
    for i, (label, value) in enumerate(items):
        y = top + i * row_h
        a = ease_out((t - 0.2 - 0.25 * i) / 0.3)
        d.text((L.x0, y), str(label), font=fl, fill=tuple(int(c * a + b * (1 - a)) for c, b in zip(WHITE, BG_TOP)))
        grow = ease_out((t - 0.35 - 0.25 * i) / 0.8)
        bw = (L.cw * 0.85) * float(value) / vmax * grow
        by = y + fl.size * 1.35
        if bw > 2:
            d.rounded_rectangle((L.x0, by, L.x0 + bw, by + bar_h), radius=int(bar_h / 3), fill=colors[i % len(colors)])
        if g.get("show_values") and grow > 0.05:
            unit = g.get("unit", "")
            d.text((L.x0 + bw + L.unit * 0.02, by + (bar_h - fl.size) / 2), f"{float(value) * grow:.0f}{unit}", font=fl, fill=WHITE)


def draw_steps(img, L: Layout, g: dict, t: float, dur: float) -> None:
    d = ImageDraw.Draw(img)
    items = g.get("items") or []
    ft = font(L.unit * 0.065)
    top = L.y0
    if g.get("title"):
        centered(d, g["title"], ft, L.cx, top, GOLD, ease_out(t / 0.3))
        top += ft.size * 1.6
    fi = font(L.unit * 0.055)
    # every item is on screen by about half way, so the last one is read too
    gap = min(1.2, (dur * 0.5) / max(1, len(items)))
    block = sum(max(fi.size * 1.5, fi.size * 1.2 * len(wrap(it, fi, L.cw - fi.size * 1.5 - L.unit * 0.04)))
                + L.unit * 0.05 for it in items)
    y = max(top, (top + L.y1) / 2 - block / 2)
    for i, item in enumerate(items):
        p = ease_out((t - 0.3 - gap * i) / 0.35)
        if p <= 0:
            break
        x = L.x0 + (1 - p) * L.unit * 0.15
        r = fi.size * 0.75
        d.ellipse((x, y, x + 2 * r, y + 2 * r), fill=GOLD)
        num = str(i + 1)
        d.text((x + r - fi.getlength(num) / 2, y + r - fi.size * 0.62), num, font=fi, fill=BG_TOP)
        lines = wrap(item, fi, L.cw - 2 * r - L.unit * 0.04)
        for j, line in enumerate(lines):
            d.text((x + 2 * r + L.unit * 0.035, y + r - fi.size * 0.62 + j * fi.size * 1.2), line, font=fi, fill=WHITE)
        y += max(2 * r, fi.size * 1.2 * len(lines)) + L.unit * 0.05


def draw_quote(img, L: Layout, g: dict, t: float, dur: float) -> None:
    d = ImageDraw.Draw(img)
    f = font(L.unit * 0.075)
    lines = wrap(g.get("text", ""), f, L.cw)
    lh = f.size * 1.25
    y = (L.y0 + L.y1) / 2 - lh * len(lines) / 2
    bar_a = ease_out(t / 0.3)
    d.rectangle((L.x0, y, L.x0 + L.unit * 0.012, y + lh * len(lines) * bar_a), fill=GOLD)
    for i, line in enumerate(lines):
        a = ease_out((t - 0.15 - 0.15 * i) / 0.35)
        d.text((L.x0 + L.unit * 0.05, y + i * lh), line, font=f,
               fill=tuple(int(c * a + b * (1 - a)) for c, b in zip(WHITE, BG_TOP)))
    if g.get("source"):
        fs = font(L.unit * 0.04)
        for j, line in enumerate(wrap(g["source"], fs, L.cw - L.unit * 0.05)):
            d.text((L.x0 + L.unit * 0.05, y + lh * len(lines) + fs.size * (1 + 1.25 * j)), line, font=fs, fill=MUTED)


def draw_squares(img, L: Layout, g: dict, t: float, dur: float) -> None:
    """A square drawn on a grid, for geometry steps (Meno): side n fills n*n cells one by one.
    With "diagonal": true, a 4x4 grid made of four 2x2 squares, and the tilted square on their
    diagonals (area 8) is drawn in gold."""
    d = ImageDraw.Draw(img, "RGBA")
    label = g.get("label", "")
    fl = font(L.unit * 0.055)
    label_h = (fl.size * 1.6) if label else 0
    diag = bool(g.get("diagonal"))
    n = 4 if diag else int(g.get("side", 2))
    grid = 4  # always draw on a 4x4 board so the sizes compare between shots
    box = min(L.cw, (L.y1 - L.y0) - label_h) * 0.92
    cell = box / grid
    x0 = L.cx - box / 2
    y0 = L.y0 + ((L.y1 - L.y0) - label_h - box) / 2
    faint = (60, 76, 112, 255)
    for i in range(grid + 1):  # the faint board
        d.line((x0 + i * cell, y0, x0 + i * cell, y0 + box), fill=faint, width=2)
        d.line((x0, y0 + i * cell, x0 + box, y0 + i * cell), fill=faint, width=2)
    w = max(3, int(L.unit * 0.008))
    if not diag:
        cells = [(r, c) for r in range(n) for c in range(n)]
        step = min(0.25, (dur * 0.55) / max(1, len(cells)))
        for k, (r, c) in enumerate(cells):
            a = ease_out((t - 0.2 - step * k) / 0.25)
            if a > 0:
                d.rectangle((x0 + c * cell + 3, y0 + r * cell + 3, x0 + (c + 1) * cell - 3, y0 + (r + 1) * cell - 3),
                            fill=(255, 200, 40, int(110 * a)))
        p = ease_out(t / 0.4)
        d.rectangle((x0, y0, x0 + n * cell * p, y0 + n * cell * p), outline=WHITE, width=w)
    else:
        for (r, c) in [(0, 0), (0, 2), (2, 0), (2, 2)]:
            d.rectangle((x0 + c * cell, y0 + r * cell, x0 + (c + 2) * cell, y0 + (r + 2) * cell), outline=WHITE, width=w)
        pts = [(x0 + 2 * cell, y0), (x0 + 4 * cell, y0 + 2 * cell), (x0 + 2 * cell, y0 + 4 * cell), (x0, y0 + 2 * cell)]
        a = ease_out((t - 0.5) / 0.6)
        if a > 0:
            d.polygon(pts, fill=(255, 200, 40, int(120 * a)))
        drawn = ease_out((t - 0.3) / 1.0) * 4
        for k in range(4):
            seg = min(max(drawn - k, 0), 1)
            if seg > 0:
                (ax, ay), (bx, by) = pts[k], pts[(k + 1) % 4]
                d.line((ax, ay, ax + (bx - ax) * seg, ay + (by - ay) * seg), fill=GOLD, width=w + 2)
    if label:
        a = ease_out((t - 0.5) / 0.4)
        centered(d, label, fl, L.cx, y0 + box + fl.size * 0.6, WHITE, a)


DRAWERS = {"title": draw_title, "number": draw_number, "curve": draw_curve, "bars": draw_bars,
           "steps": draw_steps, "quote": draw_quote, "squares": draw_squares}


def render_graphic(g: dict, frames: int, width: int, height: int, out: Path, x264: list[str]) -> None:
    kind = g.get("graphic", "title")
    draw = DRAWERS.get(kind)
    if draw is None:
        raise SystemExit(f"Unknown graphic '{kind}'. Use one of: {', '.join(DRAWERS)}")
    L = Layout(width, height)
    base = background(width, height)
    dur = frames / FPS
    proc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{width}x{height}", "-r", str(FPS), "-i", "-", *x264, str(out)],
                            stdin=subprocess.PIPE)
    try:
        for n in range(frames):
            img = base.copy()
            draw(img, L, g, n / FPS, dur)
            proc.stdin.write(img.tobytes())
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"FFmpeg failed while drawing the '{kind}' graphic")
