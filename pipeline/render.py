"""Assemble the final video with FFmpeg.

Usage: python -m pipeline.render <slug>
Output: content/videos/<slug>/final.mp4, preview.jpg and build/frames/*.jpg (for a quick look)

What it does:
- cuts each segment into shots of about footage.shot_seconds, cutting on word boundaries
- frames every clip properly: vertical clips and 4K clips are cropped, smaller landscape clips sit
  on a blurred copy of themselves instead of being cropped and stretched
- adds a slow push-in to every shot
- burns in captions that follow the voice word by word, highlighting the word being spoken
- mixes narration, music (ducked under the voice) and optional cut sounds, levelled to -14 LUFS
"""
from __future__ import annotations

import json
import math
import os
import random
import sys
from pathlib import Path

from .common import (ROOT, config, fmt_settings, load_spec, media_duration, media_size, run, save_spec, video_dir,
                     visuals)
from .footage import MEDIA_EXT, shot_files, shot_name
from .graphics import render_graphic

FPS = 30
IMAGE_EXT = (".png", ".jpg", ".jpeg")
X264 = ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]
# The upload file: capped near YouTube's recommended 1080p bitrate so film grain can't balloon the size.
X264_FINAL = ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "12M", "-bufsize", "24M",
              "-pix_fmt", "yuv420p"]


# ---------- timing ----------

def load_words(folder: Path, spec: dict, pause: float) -> list[dict]:
    path = folder / "audio" / "words.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    from .align import estimate  # no align step run: estimate on the fly
    return estimate(spec, pause)


def segment_sources(seg: dict, i: int, footage: Path) -> list:
    """The segment's shots in order: drawn graphics (dicts) and footage files (yours or downloaded)."""
    own = shot_files(footage, i)
    out, used = [], set()
    for j, v in enumerate(visuals(seg)):
        if isinstance(v, dict):
            out.append(v)
            continue
        match = next((p for p in own if p.stem == shot_name(i, j) and p.suffix.lower() in MEDIA_EXT), None)
        if match:
            out.append(match)
            used.add(match)
    out += [p for p in own if p not in used]  # extra files you dropped in
    return out


def animated_still(f) -> bool:
    """A short clip made from one of our stills (pipeline.animate keeps the still in footage/stills/)."""
    return isinstance(f, Path) and f.suffix.lower() == ".mp4" and (f.parent / "stills" / f"{f.stem}.jpg").exists()


def plan_shots(spec: dict, words: list[dict], footage: Path, shot_seconds: float) -> list[dict]:
    """Split every segment into shots, cutting on word starts. Returns shots with absolute start/end."""
    shots = []
    for i, seg in enumerate(spec["segments"]):
        start, end = float(seg["start"]), float(seg["start"]) + float(seg["duration"])
        files = segment_sources(seg, i, footage)
        n = max(len(files), math.ceil((end - start) / shot_seconds), 1)
        if files and any(isinstance(f, Path) and (f.suffix.lower() in IMAGE_EXT or animated_still(f)) for f in files):
            # stills, and stills animated into short clips: one shot each, no repeats (a 4 s clip cut into
            # three shots jumped back to its start at every cut: "jumping and glitching", Dec 2026)
            n = len(files)
        n = min(n, max(1, int((end - start) / 1.2)))  # never shorter than ~1.2 s a shot
        if any(isinstance(f, dict) for f in files):  # graphics need time to animate: one shot per item
            n = max(1, min(len(files), n))
        seg_word_starts = [w["s"] for w in words if w["seg"] == i and start + 0.6 < w["s"] < end - 0.6]
        cuts = [start]
        for k in range(1, n):
            ideal = start + (end - start) * k / n
            cut = min(seg_word_starts, key=lambda s: abs(s - ideal)) if seg_word_starts else ideal
            if cut - cuts[-1] >= 0.8:
                cuts.append(cut)
        cuts.append(end)
        for k in range(len(cuts) - 1):
            src = files[k % len(files)] if files else None
            repeat = k // len(files) if files else 0
            if animated_still(src) and cuts[k + 1] - cuts[k] > 1.8 * media_duration(src) + 1:
                # too long for the clip even slowed down: the clip, then the still with a camera move
                mid = cuts[k] + 1.6 * media_duration(src)
                shots.append({"seg": i, "start": cuts[k], "end": mid, "src": src, "repeat": repeat})
                shots.append({"seg": i, "start": mid, "end": cuts[k + 1],
                              "src": src.parent / "stills" / f"{src.stem}.jpg", "repeat": repeat})
                continue
            shots.append({"seg": i, "start": cuts[k], "end": cuts[k + 1], "src": src, "repeat": repeat})
    return shots


# ---------- video ----------

def motion(width: int, height: int, seconds: float, zoom: float) -> str:
    if zoom <= 0:
        return ""
    return (f",scale=w='trunc({width}*(1+{zoom}*t/{max(seconds, 0.5):.3f})/2)*2':h=-2:eval=frame,"
            f"crop={width}:{height}")


def still_motion(src: Path, width: int, height: int, frames: int, zoom: float, index: int) -> str:
    """Slow, smooth camera move over a still: push in, pull out or drift sideways, taking turns.
    The still is enlarged 3x first so the move glides instead of stepping a pixel at a time."""
    w, h = media_size(src)
    big_w, big_h = width * 3, height * 3
    if (w > h) == (width > height) or abs(w - h) < 0.05 * max(w, h):  # same shape or square: fill
        base = f"scale={big_w}:{big_h}:force_original_aspect_ratio=increase:flags=lanczos,crop={big_w}:{big_h}"
    else:  # other orientation: fit over a blurred copy of itself
        # A wide picture in a vertical Short is cut to its 4:5 centre first, so it fills most of the phone
        # screen instead of sitting as a thin strip between two blurred bands.
        pre = "crop=ih*4/5:ih," if height > width and w > h else ""
        base = (f"{pre}split[a][b];[a]scale={big_w}:{big_h}:force_original_aspect_ratio=increase,crop={big_w}:{big_h},"
                f"gblur=sigma=60,eq=brightness=-0.1[bg];[b]scale={big_w}:{big_h}:force_original_aspect_ratio=decrease"
                f":flags=lanczos[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
    z = max(zoom, 0.0) * 1.5 or 0.0001
    ease = f"(0.5-0.5*cos(PI*on/{max(frames - 1, 1)}))"   # starts and ends gently
    kind = index % 4
    if kind == 0:    # push in
        zexpr, xexpr, yexpr = f"1+{z}*{ease}", "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
    elif kind == 1:  # pull out
        zexpr, xexpr, yexpr = f"1+{z}-{z}*{ease}", "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
    elif kind == 2:  # drift right
        zexpr, xexpr, yexpr = f"1+{z}", f"(iw-iw/zoom)*{ease}", "(ih-ih/zoom)/2"
    else:            # drift left
        zexpr, xexpr, yexpr = f"1+{z}", f"(iw-iw/zoom)*(1-{ease})", "(ih-ih/zoom)/2"
    return (f"{base},zoompan=z='{zexpr}':x='{xexpr}':y='{yexpr}':d=1:s={big_w}x{big_h}:fps={FPS},"
            f"scale={width}:{height}:flags=bicubic,setsar=1,format=yuv420p")


def render_shot(shot: dict, frames: int, width: int, height: int, zoom: float, out: Path) -> None:
    src = shot["src"]
    seconds = frames / FPS
    if isinstance(src, dict):
        render_graphic(src, frames, width, height, out, X264)
        return
    cover = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1"
    if src is None:
        run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c=0x101826:s={width}x{height}:r={FPS}",
             "-frames:v", str(frames), *X264, str(out)])
        return
    if src.suffix.lower() in IMAGE_EXT:
        if shot.get("parallax"):
            from . import parallax
            if parallax.available():
                parallax.render(src, out, width, height, frames, FPS, shot.get("index", 0) % 4, zoom, X264)
                return
        run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(src),
             "-filter_complex", still_motion(src, width, height, frames, zoom, shot.get("index", 0)),
             "-frames:v", str(frames), *X264, str(out)])
        return

    w, h = media_size(src)
    target_vertical = height > width
    src_vertical = h > w
    can_crop = (src_vertical == target_vertical) or (target_vertical and w >= 3840)
    if can_crop:
        vf = f"{cover},fps={FPS}{motion(width, height, seconds, zoom)},setsar=1"
    else:  # wrong orientation and not sharp enough to crop: blurred background fill
        pre = "crop=ih*4/5:ih," if target_vertical and not src_vertical else ""  # see still_motion
        vf = (f"{pre}split[a][b];[a]{cover},gblur=sigma=40,eq=brightness=-0.12[bg];"
              f"[b]scale={width}:{height}:force_original_aspect_ratio=decrease[fg];"
              f"[bg][fg]overlay=(W-w)/2:(H-h)/2,fps={FPS}{motion(width, height, seconds, zoom)},setsar=1")
    try:
        clip_len = media_duration(src)
    except Exception:
        clip_len = 0
    offset = (shot["repeat"] * seconds * 1.3) % clip_len if clip_len > seconds + 1 else 0
    if 0 < clip_len < seconds:  # a short clip (e.g. an animated still) plays slower instead of jumping back
        stretch = min(seconds / clip_len, 1.8)
        vf = f"setpts={stretch:.3f}*PTS," + vf
    if animated_still(src):  # play once, slowed to fit, then hold the last frame: never jump back to the start
        run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-filter_complex", vf + ",tpad=stop_mode=clone:stop=-1",
             "-an", "-frames:v", str(frames), *X264, str(out)])
        return
    run(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-ss", f"{offset:.2f}", "-i", str(src),
         "-filter_complex", vf, "-an", "-frames:v", str(frames), *X264, str(out)])


# ---------- captions ----------

def ass_time(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def ass_escape(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def chunk_words(words: list[dict], n: int) -> list[list[dict]]:
    chunks, cur = [], []
    for w in words:
        if cur and (w["seg"] != cur[-1]["seg"] or len(cur) >= n or cur[-1]["w"][-1:] in ".?!:;,"):
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return chunks


def build_captions(spec: dict, words: list[dict], cfg: dict, width: int, height: int, path: Path) -> None:
    cap = cfg["captions"]
    short = spec.get("format", "short") == "short"
    size = cap["size_short"] if short else cap["size_long"]
    margin_v = int(height * 0.28) if short else int(height * 0.07)
    upper = short and cap.get("uppercase_short", True)
    hi, base = cap["highlight_colour"], cap["primary_colour"]
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}", "WrapStyle: 0",
        "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{cap['font']},{size},{base},&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,{cap['outline']},3,2,70,70,{margin_v},1",
        f"Style: Top,{cap['font']},{int(size * 0.7)},{base},&H000000FF,&H00000000,&H99000000,0,0,0,0,100,100,0,0,3,16,0,8,80,80,{int(height * 0.1)},1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    chunks = list(chunk_words(words, int(cap["words_per_chunk"])))
    for ci, chunk in enumerate(chunks):
        next_start = chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else float("inf")
        texts = [ass_escape(w["w"].upper() if upper else w["w"]) for w in chunk]
        for k, w in enumerate(chunk):
            start = w["s"]
            end = chunk[k + 1]["s"] if k + 1 < len(chunk) else min(w["e"] + 0.15, next_start)
            parts = [f"{{\\c{hi}&}}{t}{{\\c{base}&}}" if j == k else t for j, t in enumerate(texts)]
            lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Cap,,0,0,0,,{' '.join(parts)}")
    for seg in spec["segments"]:
        if seg.get("on_screen"):
            t0, t1 = float(seg["start"]), float(seg["start"]) + float(seg["duration"])
            lines.append(f"Dialogue: 1,{ass_time(t0)},{ass_time(t1)},Top,,0,0,0,,{ass_escape(seg['on_screen'])}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------- audio ----------

def pick(folder: Path) -> list[Path]:
    return [p for p in folder.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg")] if folder.exists() else []


def audio_graph(cfg: dict, music: Path | None, sfx: Path | None, cut_times: list[float]) -> tuple[list[str], str]:
    """Extra inputs and the filter graph. Input 1 is the narration."""
    inputs, parts, mix = [], ["[1:a]aresample=48000,asplit=2[voice][key]"], ["[voice]"]
    idx = 2
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        chain = f"[{idx}:a]aresample=48000,volume={cfg['music']['volume_db']}dB[mus]"
        if cfg["music"].get("duck", True):
            chain += ";[mus][key]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=500[musd]"
            mix.append("[musd]")
        else:
            mix.append("[mus]")
            parts[0] = "[1:a]aresample=48000[voice]"
        parts.append(chain)
        idx += 1
    else:
        parts[0] = "[1:a]aresample=48000[voice]"
    if sfx and cut_times:
        inputs += ["-i", str(sfx)]
        n = len(cut_times)
        parts.append(f"[{idx}:a]aresample=48000,volume={cfg['sfx']['volume_db']}dB,asplit={n}" + "".join(f"[s{k}]" for k in range(n)))
        for k, t in enumerate(cut_times):
            ms = max(0, int((t - 0.08) * 1000))
            parts.append(f"[s{k}]adelay={ms}|{ms}[d{k}]")
            mix.append(f"[d{k}]")
    lufs = cfg.get("audio", {}).get("loudness_lufs", -14)
    parts.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:dropout_transition=0:normalize=0,"
                 f"loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000[a]")
    return inputs, ";".join(parts)


# ---------- main ----------

def dissolve(parts: list[Path], shots: list[dict], fade: float, out: Path) -> None:
    """Join the shots with soft dissolves. Each part (but the last) runs `fade` seconds long, and the
    next shot fades in over that tail, so every shot still starts on the word it was cut on."""
    batch = 40  # join in batches so very long videos don't build one enormous filter graph
    pieces, k = [], 0
    while k < len(parts):
        group = list(range(k, min(k + batch, len(parts))))
        piece = out.with_name(f"dissolve_{len(pieces):02d}.mp4")
        last_group = group[-1] == len(parts) - 1
        inputs, chain, label = [], [], "[0:v]"
        for i in group:
            inputs += ["-i", str(parts[i])]
        t0 = shots[group[0]]["start"]
        for j, i in enumerate(group[1:], start=1):
            offset = shots[i]["start"] - t0
            chain.append(f"{label}[{j}:v]xfade=transition=fade:duration={fade:.3f}:offset={offset:.3f}[x{j}]")
            label = f"[x{j}]"
        graph = ";".join(chain) if chain else "[0:v]null[x0]"
        if not chain:
            label = "[x0]"
        run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", graph, "-map", label, *X264, str(piece)])
        pieces.append((piece, group, last_group))
        k = group[-1] + 1
    if len(pieces) == 1:
        pieces[0][0].replace(out)
        return
    # Batches meet with the same dissolve: each batch but the last ends `fade` seconds long.
    inputs, chain, label = [], [], "[0:v]"
    for j, (piece, group, _) in enumerate(pieces):
        inputs += ["-i", str(piece)]
        if j:
            chain.append(f"{label}[{j}:v]xfade=transition=fade:duration={fade:.3f}:offset={shots[group[0]]['start']:.3f}[y{j}]")
            label = f"[y{j}]"
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(chain), "-map", label, *X264, str(out)])
    for piece, _, _ in pieces:
        piece.unlink(missing_ok=True)


def music_bed(spec: dict, tracks: list[Path], default: Path | None, total: float, work: Path) -> Path | None:
    """Music that changes with the story: a segment with "music": "suspense" starts that track there,
    and it plays until the next segment that names another. Tracks cross-fade over 2.5 seconds."""
    by_name = {t.stem: t for t in tracks}
    sections = []  # (start, track)
    current = by_name.get(spec.get("music")) or default
    for seg in spec["segments"]:
        t = by_name.get(seg.get("music") or "")
        if seg.get("music") and not t:
            print(f"  music '{seg['music']}' not found in assets/music; keeping the current track")
        if t and t != current or not sections:
            current = t or current
            if current:
                sections.append((float(seg["start"]), current))
    if len(sections) < 2:
        return None
    xf = 2.5
    inputs, labels, chain = [], [], []
    for k, (start, track) in enumerate(sections):
        end = sections[k + 1][0] if k + 1 < len(sections) else total
        dur = max(end - start, 1.0) + (xf if k + 1 < len(sections) else 1.0)
        inputs += ["-stream_loop", "-1", "-t", f"{dur:.2f}", "-i", str(track)]
        labels.append(f"[{k}:a]")
    label = labels[0]
    for k in range(1, len(labels)):
        chain.append(f"{label}{labels[k]}acrossfade=d={xf}:c1=tri:c2=tri[m{k}]")
        label = f"[m{k}]"
    out = work / "music_bed.wav"
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(chain), "-map", label,
         "-ar", "48000", "-ac", "2", str(out)])
    print("  music: " + " -> ".join(f"{t.stem} at {s:.0f}s" for s, t in sections))
    return out


def render(slug: str) -> Path:
    cfg = config()
    spec = load_spec(slug)
    if any("duration" not in s or "start" not in s for s in spec["segments"]):
        raise SystemExit("Segments have no timings yet. Run the voice step (and the align step for a recorded voice).")
    fmt = fmt_settings(spec, cfg)
    width, height = int(fmt["width"]), int(fmt["height"])
    foot_cfg = cfg.get("footage", {})
    pause = float(cfg["voice"].get("pause_between_segments", 0.25))

    folder = video_dir(slug)
    work = folder / "build"
    work.mkdir(exist_ok=True)
    for old in work.glob("part_*.mp4"):
        old.unlink()
    words = load_words(folder, spec, pause)
    shots = plan_shots(spec, words, folder / "footage", float(foot_cfg.get("shot_seconds", 2.5)))

    fade = float(foot_cfg.get("crossfade", 0.0))
    use_parallax = bool(foot_cfg.get("parallax", False))
    parts = []
    for k, shot in enumerate(shots):
        frames = max(1, round(shot["end"] * FPS) - round(shot["start"] * FPS))
        if fade > 0 and k + 1 < len(shots):
            frames += round(fade * FPS)  # the next shot dissolves in over this tail
        out = work / f"part_{k:03d}.mp4"
        shot["index"] = k
        src_name = Path(str(shot.get("src") or "")).stem
        shot["parallax"] = use_parallax and src_name not in spec.get("no_parallax", [])  # e.g. a face that warps
        render_shot(shot, frames, width, height, float(foot_cfg.get("motion_zoom", 0.06)), out)
        parts.append(out)
    print(f"  {len(parts)} shots rendered")

    concat_list = work / "parts.txt"
    concat_list.write_text("".join(f"file '{p.name}'\n" for p in parts))
    video = work / "video.mp4"
    if fade > 0 and len(parts) > 1:
        dissolve(parts, shots, fade, video)
    else:
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(video)])

    captions = work / "captions.ass"
    build_captions(spec, words, cfg, width, height, captions)

    total = sum(float(s["duration"]) for s in spec["segments"])
    narration = folder / "audio" / "narration.wav"
    final = folder / "final.mp4"
    fonts_rel = os.path.relpath(ROOT / "assets" / "fonts", work).replace("\\", "/")
    # Relative paths, run from the build folder: Windows drive letters (C:) break FFmpeg filter syntax.
    look = "noise=alls=4:allf=t,vignette=PI/5," if foot_cfg.get("film_look") else ""
    vf = f"[0:v]{look}ass={captions.name}:fontsdir={fonts_rel}[v]"

    tracks = pick(ROOT / cfg["music"]["folder"])
    wanted = [t for t in tracks if t.stem == spec.get("music")]
    music = (wanted or [random.choice(tracks)])[0] if tracks else None
    if tracks and any(seg.get("music") for seg in spec["segments"]):
        music = music_bed(spec, tracks, music, total, work) or music
    sounds = pick(ROOT / cfg.get("sfx", {}).get("folder", "assets/sfx"))
    sfx = random.choice(sounds) if sounds else None
    cut_times = [float(s["start"]) for s in spec["segments"][1:]]
    extra_inputs, af = audio_graph(cfg, music, sfx, cut_times)

    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(video.resolve()), "-i", str(narration.resolve()), *extra_inputs,
           "-filter_complex", f"{vf};{af}", "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
           *X264_FINAL, "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
           str(final.resolve())]
    run(cmd, cwd=work)

    frames_dir = work / "frames"
    frames_dir.mkdir(exist_ok=True)
    for old in frames_dir.glob("*.jpg"):
        old.unlink()
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{min(1.5, total / 2):.2f}", "-i", str(final), "-frames:v", "1",
         str(folder / "preview.jpg")])
    for pct in (10, 30, 50, 70, 90):
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{total * pct / 100:.2f}", "-i", str(final), "-frames:v", "1",
             "-vf", "scale=-2:720", str(frames_dir / f"at_{pct:02d}pct.jpg")])

    chapters = [{"time": f"{int(s['start'] // 60)}:{int(s['start'] % 60):02d}", "title": s["chapter"]}
                for s in spec["segments"] if s.get("chapter")]
    if chapters:
        chapters[0]["time"] = "0:00"
        spec["chapters"] = chapters
    spec["status"] = "rendered"
    spec["final_seconds"] = round(total, 2)
    spec["music_track"] = music.name if music else None
    save_spec(slug, spec)
    print(f"Rendered {final} ({total:.1f}s, {len(shots)} shots, captions {spec.get('word_timing', 'estimated')})")
    return final


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m pipeline.render <slug>")
    render(sys.argv[1])
