"""Make the narration for a script.

Usage: python -m pipeline.tts <slug> [--test-tone]

Engines (config voice.engine):
  kokoro      free, runs on your computer (Apache-2.0 model)
  elevenlabs  paid, more natural; needs ELEVENLABS_API_KEY in .env and voice.elevenlabs_voice_id
  recorded    your own voice: record the whole script into content/videos/<slug>/audio/narration.wav
              (or .m4a / .mp3). Timings are measured later by the align step.

Writes audio/narration.wav and, for kokoro/elevenlabs, each segment's start and duration in script.json.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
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


def elevenlabs_engine(cfg: dict):
    load_env()
    key = os.environ.get("ELEVENLABS_API_KEY")
    voice_id = cfg.get("elevenlabs_voice_id")
    if not key or not voice_id:
        raise SystemExit("ElevenLabs needs ELEVENLABS_API_KEY in .env and voice.elevenlabs_voice_id in config/channel.yaml.")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128"

    def speak(text: str, prev: str, nxt: str) -> np.ndarray:
        # previous_text / next_text keep the intonation flowing between segments.
        body = {"text": text, "model_id": cfg.get("elevenlabs_model", "eleven_multilingual_v2")}
        if prev:
            body["previous_text"] = prev
        if nxt:
            body["next_text"] = nxt
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"xi-api-key": key, "Content-Type": "application/json",
                                              "Accept": "audio/mpeg"})
        with urllib.request.urlopen(req, timeout=120) as r:
            mp3 = r.read()
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "seg.mp3", Path(tmp) / "seg.wav"
            a.write_bytes(mp3)
            to_wav(a, b)
            return read_wav(b)

    return speak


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


def voice(slug: str, test_tone: bool = False) -> None:
    cfg_all = config()
    engine = cfg_all["voice"].get("engine", "kokoro")
    if test_tone:
        synthesize(slug, test_tone_engine(cfg_all))
    elif engine == "recorded":
        use_recording(slug)
    elif engine == "elevenlabs":
        synthesize(slug, elevenlabs_engine(cfg_all["voice"]))
    else:
        synthesize(slug, kokoro_engine(cfg_all["voice"]))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m pipeline.tts <slug> [--test-tone]")
    voice(sys.argv[1], "--test-tone" in sys.argv)
