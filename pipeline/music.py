"""Make original background music for free with Google's Lyria RealTime model (Gemini API key).

    python -m pipeline.music "<mood description>" <name> [seconds]

Writes assets/music/<name>.mp3 (instrumental, fades in and out). Lyria RealTime is experimental and
free on the Gemini API free tier; the tracks are watermarked with Google's inaudible SynthID.
A script can pick a track with "music": "<name>"; otherwise render picks one at random.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from .common import ROOT, load_env

MOODS = {
    "epic-ancient": "Epic cinematic documentary score, ancient world mystery, deep cello and low strings, slow solo "
                    "piano motif, distant choir pads, soft taiko pulse, instrumental, no vocals",
    "inspiring": "Inspiring cinematic discovery music, warm strings, gentle piano arpeggios, uplifting slow build, "
                 "documentary underscore, instrumental, no vocals",
    "suspense": "Dark suspenseful cinematic underscore, low drones, ticking pulse, tense strings, mysterious "
                "documentary, instrumental, no vocals",
}


async def _stream(prompt: str, seconds: float, bpm: int) -> bytes:
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options={"api_version": "v1alpha"})
    buf = bytearray()
    async with client.aio.live.music.connect(model="models/lyria-realtime-exp") as session:
        await session.set_weighted_prompts(prompts=[types.WeightedPrompt(text=prompt, weight=1.0)])
        await session.set_music_generation_config(
            config=types.LiveMusicGenerationConfig(bpm=bpm, temperature=1.0, density=0.4, brightness=0.35))
        await session.play()
        async for msg in session.receive():
            if msg.server_content and msg.server_content.audio_chunks:
                for chunk in msg.server_content.audio_chunks:
                    buf += chunk.data
            if len(buf) >= seconds * 48000 * 4:  # 48 kHz, stereo, 16-bit
                break
    return bytes(buf)


def make(prompt: str, name: str, seconds: float = 180.0, bpm: int = 72) -> Path:
    load_env()
    if not os.environ.get("GEMINI_API_KEY"):
        raise SystemExit("GEMINI_API_KEY is not set")
    pcm = asyncio.run(asyncio.wait_for(_stream(prompt, seconds, bpm), timeout=seconds * 3 + 120))
    out = ROOT / "assets" / "music" / f"{name}.mp3"
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "m.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(pcm)
        length = len(pcm) / 192000
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-af",
                        f"afade=t=in:d=2,afade=t=out:st={max(0, length - 4):.2f}:d=4,loudnorm=I=-16",
                        "-ar", "48000", "-b:a", "192k", str(out)], check=True)
    print(f"Music ({length:.0f}s) -> {out}")
    return out


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__ + "\nMood presets: " + ", ".join(MOODS))
    prompt = MOODS.get(sys.argv[1], sys.argv[1])
    make(prompt, sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 180.0)


if __name__ == "__main__":
    main()
