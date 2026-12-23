"""Make the narration for a script.

Usage: python -m pipeline.tts <slug> [--test-tone]

Engines (config voice.engine):
  kokoro      free, runs on your computer (Apache-2.0 model)
  elevenlabs  paid, more natural; needs ELEVENLABS_API_KEY in .env and voice.elevenlabs_voice_id
  gemini      free tier, natural, takes a style direction; needs GEMINI_API_KEY
  recorded    your own voice: record the whole script into content/videos/<slug>/audio/narration.wav
              (or .m4a / .mp3). Timings are measured later by the align step.

Writes audio/narration.wav and, for kokoro/elevenlabs, each segment's start and duration in script.json.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import wave
from pathlib import Path

import numpy as np

from .common import MODELS_DIR, config, load_env, load_spec, run, save_spec, video_dir

RATE = 24000
MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL_FILES = {"full": "kokoro-v1.0.onnx", "small": "kokoro-v1.0.int8.onnx"}
VOICES_FILE = "voices-v1.0.bin"
RECORDED_EXT = (".wav", ".m4a", ".mp3", ".aac", ".flac", ".ogg")


def write_wav(path: Path, samples: np.ndarray, rate: int = RATE) -> None:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        data = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    return data.astype(np.float32) / 32767


def to_wav(src: Path, dest: Path) -> None:
    """Any audio file -> mono 24 kHz 16-bit wav (FFmpeg)."""
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le", str(dest)])


def ensure_kokoro(model_choice: str) -> tuple[Path, Path]:
    MODELS_DIR.mkdir(exist_ok=True)
    paths = []
    for name in (MODEL_FILES.get(model_choice, MODEL_FILES["full"]), VOICES_FILE):
        path = MODELS_DIR / name
        if not path.exists():
            print(f"Downloading {name} (one time)...")
            urllib.request.urlretrieve(MODEL_URL + name, path)
        paths.append(path)
    return paths[0], paths[1]


def kokoro_engine(cfg: dict):
    from kokoro_onnx import Kokoro  # imported here so other steps work without it

    model, voices = ensure_kokoro(cfg.get("kokoro_model", "full"))
    kokoro = Kokoro(str(model), str(voices))

    def speak(text: str, prev: str, nxt: str) -> np.ndarray:
        samples, rate = kokoro.create(text, voice=cfg["voice"], speed=float(cfg.get("speed", 1.0)), lang="en-us")
        samples = np.asarray(samples, dtype=np.float32)
        if rate != RATE:  # resample by FFmpeg if the model ever changes rate
            with tempfile.TemporaryDirectory() as tmp:
                a, b = Path(tmp) / "a.wav", Path(tmp) / "b.wav"
                write_wav(a, samples, rate)
                to_wav(a, b)
                samples = read_wav(b)
        return samples

    return speak


def elevenlabs_request(cfg: dict, key: str, text: str, prev: str, nxt: str, cache: Path) -> tuple[np.ndarray, dict]:
    """One ElevenLabs call with timestamps: returns the audio and the per-character timings.

    Answers are kept in audio/elevenlabs_cache/, so re-running the voice step with the same text,
    voice and settings costs no characters. Change one segment and only its chunk is re-voiced.
    """
    url = (f"https://api.elevenlabs.io/v1/text-to-speech/{cfg['elevenlabs_voice_id']}/with-timestamps"
           "?output_format=mp3_44100_128")
    body = {"text": text, "model_id": cfg.get("elevenlabs_model", "eleven_multilingual_v2"),
            "voice_settings": dict(cfg.get("elevenlabs_settings") or {})}
    if prev:  # previous_text / next_text keep the intonation flowing across requests
        body["previous_text"] = prev[-1000:]
    if nxt:
        body["next_text"] = nxt[:1000]
    cache.mkdir(parents=True, exist_ok=True)
    hit = cache / (hashlib.sha1(json.dumps([cfg["elevenlabs_voice_id"], body], sort_keys=True).encode()).hexdigest()[:16] + ".json")
    if hit.exists():
        data = json.loads(hit.read_text())
        print("  (from cache: no characters used)")
        return read_wav(hit.with_suffix(".wav")), data
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"xi-api-key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"ElevenLabs said {e.code}: {e.read().decode(errors='replace')[:400]}")
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "seg.mp3", Path(tmp) / "seg.wav"
        a.write_bytes(base64.b64decode(data["audio_base64"]))
        to_wav(a, b)
        audio = read_wav(b)
    write_wav(hit.with_suffix(".wav"), audio)
    alignment = data.get("normalized_alignment") or data["alignment"]
    hit.write_text(json.dumps(alignment))
    return audio, alignment


def tighten_pauses(audio: np.ndarray, words: list[dict], max_pause: float) -> tuple[np.ndarray, list[dict]]:
    """Shorten silences between words to max_pause seconds (0 = keep them), cutting from the middle of
    each gap so breaths stay natural. Word timings move with the cuts. Free: no extra voice characters."""
    if max_pause <= 0:
        return audio, words
    keep, shift, cursor, out = [], 0.0, 0, []
    for k, w in enumerate(words):
        if k:
            gap = w["s"] - words[k - 1]["e"]
            if gap > max_pause:
                cut = gap - max_pause
                a = int((words[k - 1]["e"] + max_pause / 2) * RATE)
                keep.append(audio[cursor:a])
                cursor = a + int(cut * RATE)
                shift += cut
        out.append({**w, "s": round(w["s"] - shift, 3), "e": round(w["e"] - shift, 3)})
    keep.append(audio[cursor:])
    print(f"  tightened pauses longer than {max_pause}s: {shift:.1f}s shorter")
    return np.concatenate(keep), out


def elevenlabs_synthesize(slug: str, cfg: dict) -> None:
    """Read the script in as few requests as possible so the voice flows like one take.

    Segments are joined into chunks (under elevenlabs_chunk_chars each) and spoken in one go; the
    character timings ElevenLabs returns give exact word and segment timings, so no align step is needed.
    """
    load_env()
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key or not cfg.get("elevenlabs_voice_id"):
        raise SystemExit("ElevenLabs needs ELEVENLABS_API_KEY in .env and voice.elevenlabs_voice_id in config/channel.yaml.")
    spec = load_spec(slug)
    segs = spec["segments"]
    limit = int(cfg.get("elevenlabs_chunk_chars", 2000))
    chunks: list[list[int]] = [[]]
    for i, seg in enumerate(segs):
        size = sum(len(segs[j]["text"]) + 1 for j in chunks[-1])
        if chunks[-1] and size + len(seg["text"]) > limit:
            chunks.append([])
        chunks[-1].append(i)

    pieces, words, offset, chars = [], [], 0.0, 0
    for n, idx in enumerate(chunks):
        texts = [segs[i]["text"].strip() for i in idx]
        text = " ".join(texts)
        prev = " ".join(segs[i]["text"] for i in chunks[n - 1]) if n else ""
        nxt = " ".join(segs[i]["text"] for i in chunks[n + 1]) if n + 1 < len(chunks) else ""
        cached = len(list((video_dir(slug) / "audio" / "elevenlabs_cache").glob("*.json")))
        audio, al = elevenlabs_request(cfg, key, text, prev, nxt, video_dir(slug) / "audio" / "elevenlabs_cache")
        if len(list((video_dir(slug) / "audio" / "elevenlabs_cache").glob("*.json"))) > cached:
            chars += len(text)
        starts, ends = al["character_start_times_seconds"], al["character_end_times_seconds"]
        spoken = "".join(al["characters"])
        pos = 0
        for i, t in zip(idx, texts):
            for w in t.split():
                k = spoken.find(w, pos) if spoken == text else -1
                if k < 0:  # alignment text differs (normalised): spread by position instead
                    k = min(len(starts) - 1, round(pos * len(starts) / max(1, len(text))))
                    last = min(len(ends) - 1, k + len(w) - 1)
                else:
                    last = k + len(w) - 1
                words.append({"seg": i, "w": w, "s": round(offset + starts[k], 3), "e": round(offset + ends[last], 3)})
                pos = (k + len(w)) if spoken == text else pos + len(w) + 1
        pieces.append(audio)
        offset += len(audio) / RATE
        print(f"  chunk {n + 1}/{len(chunks)}: {len(text)} characters, {len(audio) / RATE:.1f}s")

    audio, words = tighten_pauses(np.concatenate(pieces), words, float(cfg.get("max_pause", 0)))
    tail = np.zeros(int(RATE * float(cfg.get("pause_between_segments", 0.25)) * 2), dtype=np.float32)
    audio = np.concatenate([audio, tail])
    total = len(audio) / RATE
    firsts = {}
    for w in words:
        firsts.setdefault(w["seg"], w["s"])
    bounds = [0.0] + [max(0.0, firsts[i] - 0.08) for i in range(1, len(segs))] + [total]  # cut just before the word
    for i, seg in enumerate(segs):
        seg["start"] = round(bounds[i], 3)
        seg["duration"] = round(bounds[i + 1] - bounds[i], 3)

    out_dir = video_dir(slug) / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    write_wav(out_dir / "narration.wav", audio)
    (out_dir / "words.json").write_text(json.dumps(words, indent=1), encoding="utf-8")
    spec["status"] = "voiced"
    spec["narration_seconds"] = round(total, 2)
    spec["word_timing"] = "voice"  # measured by ElevenLabs: the align step keeps these
    save_spec(slug, spec)
    wps = len(words) / max(0.1, words[-1]["e"] - words[0]["s"])
    print(f"Narration: {total:.1f}s, {wps:.2f} words/s, {chars} characters used -> {out_dir / 'narration.wav'}")


def test_tone_engine(cfg_all: dict):
    wps = cfg_all["shorts"]["words_per_second"]

    def speak(text: str, prev: str, nxt: str) -> np.ndarray:
        secs = max(1.2, len(text.split()) / wps)
        t = np.arange(int(RATE * secs)) / RATE
        return (0.05 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)

    return speak


def synthesize(slug: str, speak) -> None:
    cfg = config()["voice"]
    spec = load_spec(slug)
    out_dir = video_dir(slug) / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    pause = float(cfg.get("pause_between_segments", 0.25))
    silence = np.zeros(int(RATE * pause), dtype=np.float32)

    segs = spec["segments"]
    pieces, t = [], 0.0
    for i, seg in enumerate(segs):
        prev = segs[i - 1]["text"] if i else ""
        nxt = segs[i + 1]["text"] if i + 1 < len(segs) else ""
        samples = speak(seg["text"], prev, nxt)
        seg["start"] = round(t, 3)
        seg["duration"] = round(len(samples) / RATE + pause, 3)
        t += seg["duration"]
        pieces.extend([samples, silence])
        print(f"  segment {i}: {seg['duration']:.2f}s")

    write_wav(out_dir / "narration.wav", np.concatenate(pieces))
    spec["status"] = "voiced"
    spec["narration_seconds"] = round(t, 2)
    spec.pop("word_timing", None)
    (out_dir / "words.json").unlink(missing_ok=True)
    save_spec(slug, spec)
    print(f"Narration: {spec['narration_seconds']}s -> {out_dir / 'narration.wav'}")


def use_recording(slug: str) -> None:
    out_dir = video_dir(slug) / "audio"
    found = sorted((p for p in out_dir.glob("narration.*") if p.suffix.lower() in RECORDED_EXT),
                   key=lambda p: p.stat().st_mtime, reverse=True) if out_dir.exists() else []  # newest recording wins
    if not found:
        raise SystemExit(f"voice.engine is 'recorded': record the script and save it as {out_dir / 'narration.wav'} "
                         "(.m4a and .mp3 work too). Read the segments in order; small slips are fine.")
    src = found[0]
    if src.suffix.lower() != ".wav":
        to_wav(src, out_dir / "narration.wav")
        print(f"Converted {src.name} -> narration.wav")
    else:  # normalise format in place
        tmp = out_dir / "narration_tmp.wav"
        to_wav(src, tmp)
        tmp.replace(out_dir / "narration.wav")
    spec = load_spec(slug)
    for seg in spec["segments"]:  # real timings come from the align step
        seg.pop("start", None)
        seg.pop("duration", None)
    spec["status"] = "voiced"
    spec.pop("word_timing", None)
    (out_dir / "words.json").unlink(missing_ok=True)
    save_spec(slug, spec)
    print("Recording ready. Run the align step to measure segment timings.")


def _find_audio(obj):
    """The base64 audio in a Gemini answer, wherever the API version puts it."""
    if isinstance(obj, dict):
        if isinstance(obj.get("data"), str) and len(obj["data"]) > 1000:
            return obj["data"]
        obj = list(obj.values())
    if isinstance(obj, list):
        for item in obj:
            found = _find_audio(item)
            if found:
                return found
    return None


def _gemini_request(model: str, voice_name: str, style: str, text: str) -> tuple[str, dict]:
    if not model.startswith("gemini-3.8"):
        # Older models: the style rides in the prompt text.
        return (f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", {
            "contents": [{"parts": [{"text": f"Narrate this as a {style}:\n\n{text}"}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
            },
        })
    # Gemini 3.8 TTS reads the text field word for word, so the style goes in speech_metadata.
    return ("https://generativelanguage.googleapis.com/v1beta/interactions", {
        "model": model,
        "input": [{"type": "user_input", "content": [{"type": "text", "text": text, "annotations": [
            {"type": "speech_metadata", "style": style}]}]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice_name}]},
    })


class NoAudio(Exception):
    """The voice model answered, but with no audio (usually a false safety stop)."""


def _gemini_take(models: list, voice_name: str, style: str, text: str, key: str, cache: Path) -> bytes:
    """One part of the narration, from the first model that answers; cached so a rerun costs nothing."""
    errors = []
    for model in models:
        url, body = _gemini_request(model, voice_name, style, text)
        digest = hashlib.sha256(json.dumps([model, body], sort_keys=True).encode()).hexdigest()[:16]
        cached = cache / f"{digest}.pcm"
        if cached.exists():
            return cached.read_bytes()
        for attempt in range(3):
            req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json", "x-goog-api-key": key})
            try:
                with urllib.request.urlopen(req, timeout=600) as r:
                    data = json.loads(r.read())
            except urllib.error.HTTPError as exc:
                errors.append(f"{model}: {exc.code} {exc.read().decode()[:200]}")
                if exc.code in (429, 404, 503):  # daily limit, retired model or overloaded: try the next one
                    break
                raise SystemExit(f"Gemini TTS failed: {errors[-1]}")
            audio = _find_audio(data)
            if audio is None:
                reason = (data.get("candidates") or [{}])[0].get("finishReason", "")
                errors.append(f"{model}: answered without audio {reason}")
                if reason == "SAFETY":
                    raise NoAudio(errors[-1])
                continue
            pcm = base64.b64decode(audio)
            if pcm[:4] == b"RIFF":  # a WAV file: keep only the samples
                import io
                with wave.open(io.BytesIO(pcm)) as w:
                    pcm = w.readframes(w.getnframes())
            cached.write_bytes(pcm)
            return pcm
    raise SystemExit("Gemini TTS failed on every model (free daily limits reset at midnight Pacific time):\n  "
                     + "\n  ".join(errors))


def gemini_synthesize(slug: str, cfg: dict) -> None:
    """Free Gemini text-to-speech: the whole script in one take, read with a style direction.

    Saves audio/narration.wav, then works like a recorded voice: the align step measures timings.
    """
    load_env()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("voice.engine is 'gemini' but GEMINI_API_KEY is not set (free key: aistudio.google.com)")
    spec = load_spec(slug)
    out_dir = video_dir(slug) / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    text = "\n\n".join(seg["text"].strip() for seg in spec["segments"])
    style = cfg.get("gemini_style", "warm, relaxed documentary narrator, calm and natural, steady pace")
    models = [cfg.get("gemini_model", "gemini-3.8-flash-tts")] + list(cfg.get("gemini_fallback_models", []))
    voice_name = cfg.get("gemini_voice", "Algenib")
    cache = out_dir / "gemini_cache"
    cache.mkdir(exist_ok=True)
    # One request can't hold a whole long script: an 8-minute take came back with no audio (Dec 2026).
    # Read it in parts of about 300 words, split between segments, with the same voice and direction.
    max_words = int(cfg.get("gemini_chunk_words", 300))
    parts, cur = [], []
    for seg in spec["segments"]:
        if cur and sum(len(t.split()) for t in cur) + len(seg["text"].split()) > max_words:
            parts.append(cur)
            cur = []
        cur.append(seg["text"].strip())
    if cur:
        parts.append(cur)
    gap = np.zeros(int(24000 * 0.45), dtype="<i2").tobytes()  # the pause between two parts
    def voice_part(part: list) -> bytes:
        # The voice model sometimes stops a part with a false "SAFETY" flag (Dec 2026, a history script about
        # a collapsed roof). Then read it in two halves, down to one segment, so a single line can be found.
        try:
            return _gemini_take(models, voice_name, style, "\n\n".join(part), key, cache)
        except NoAudio:
            if len(part) == 1:
                raise SystemExit(f"The voice model refuses this line; reword it in script.json:\n  {part[0]}")
            half = len(part) // 2
            print(f"  no audio for {len(part)} segments: reading them in two halves")
            return voice_part(part[:half]) + gap + voice_part(part[half:])

    def halves(part: list) -> bytes:
        # Parts over about 160 words are read as two halves: long takes often stop with a false safety flag,
        # and every retry spends one of only 10 free requests a day.
        if len(part) > 1 and sum(len(t.split()) for t in part) > 160:
            h = len(part) // 2
            return voice_part(part[:h]) + gap + voice_part(part[h:])
        return voice_part(part)

    takes = []
    for n, part in enumerate(parts, 1):
        takes.append(halves(part))
        print(f"  part {n} of {len(parts)} voiced")
    pcm = gap.join(takes)
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
    write_wav(out_dir / "narration.wav", samples, 24000)
    # Pace: a clearly slow take is nudged up a little (max 6%, pitch kept), never enough to sound sped up.
    wpm = len(text.split()) / (len(samples) / 24000) * 60
    target = float(cfg.get("target_wpm", 0) or 0)
    if target and wpm < target * 0.97:
        tempo = min(target / wpm, 1.06)
        tmp = out_dir / "narration_slow.wav"
        (out_dir / "narration.wav").replace(tmp)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp), "-af", f"atempo={tempo:.3f}", str(out_dir / "narration.wav")],
                       check=True)
        tmp.unlink()
        samples = samples[: int(len(samples) / tempo)]  # for the length printed below
        print(f"  sped up {wpm:.0f} -> {wpm * tempo:.0f} words a minute")
    for seg in spec["segments"]:  # real timings come from the align step
        seg.pop("start", None)
        seg.pop("duration", None)
    spec["status"] = "voiced"
    spec.pop("word_timing", None)
    (out_dir / "words.json").unlink(missing_ok=True)
    save_spec(slug, spec)
    print(f"Gemini narration: {len(samples) / 24000:.1f}s -> {out_dir / 'narration.wav'}")


def voice(slug: str, test_tone: bool = False) -> None:
    cfg_all = config()
    engine = cfg_all["voice"].get("engine", "kokoro")
    if test_tone:
        synthesize(slug, test_tone_engine(cfg_all))
    elif engine == "recorded":
        use_recording(slug)
    elif engine == "elevenlabs":
        elevenlabs_synthesize(slug, cfg_all["voice"])
    elif engine == "gemini":
        gemini_synthesize(slug, cfg_all["voice"])
    else:
        synthesize(slug, kokoro_engine(cfg_all["voice"]))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m pipeline.tts <slug> [--test-tone]")
    voice(sys.argv[1], "--test-tone" in sys.argv)
