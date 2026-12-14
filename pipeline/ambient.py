"""Make an original, royalty-free ambient music bed (slow cinematic pad), so videos never go out silent.

    python -m pipeline.ambient [seconds] [seed]

Writes assets/music/ambient_<seed>.mp3. It is synthesised here from scratch (no samples), so there is
nothing to license. Real tracks from YouTube Studio > Audio Library sound better: drop them in
assets/music and delete these files when you have some.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

from .common import ROOT

SR = 48000
# Slow minor progressions (semitones from A2), four chords each, eight to ten seconds a chord.
PROGRESSIONS = [
    [[0, 3, 7, 12], [-4, 0, 3, 8], [-9, -5, 0, 3], [-2, 2, 5, 10]],   # Am F C G
    [[0, 3, 7, 10], [5, 8, 12, 15], [-4, 0, 3, 7], [-2, 2, 5, 9]],     # Am7 Dm F G
    [[0, 3, 7, 12], [-2, 2, 5, 10], [-4, 0, 3, 8], [-5, -1, 2, 7]],    # Am G F E-ish
]


def pad_voice(freq: float, n: int, rng: np.random.Generator) -> np.ndarray:
    t = np.arange(n) / SR
    out = np.zeros(n)
    for detune in (-0.12, 0.0, 0.11):  # a few detuned partials make it breathe like strings
        f = freq * (2 ** (detune / 12))
        phase = rng.uniform(0, 2 * np.pi)
        for h, amp in ((1, 1.0), (2, 0.35), (3, 0.12), (4, 0.05)):
            out += amp * np.sin(2 * np.pi * f * h * t + phase * h)
    return out


def make(seconds: float = 180.0, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    prog = PROGRESSIONS[seed % len(PROGRESSIONS)]
    chord_len = 9.0
    n_total = int(seconds * SR)
    mix = np.zeros(n_total + int(chord_len * SR * 2))
    base = 110.0  # A2
    n_chord = int(chord_len * SR)
    fade = int(3.5 * SR)
    pos, k = 0, 0
    while pos < n_total:
        chord = prog[k % len(prog)]
        n = n_chord + fade
        env = np.ones(n)
        env[:fade] = np.sin(np.linspace(0, np.pi / 2, fade)) ** 2
        env[-fade:] = np.cos(np.linspace(0, np.pi / 2, fade)) ** 2
        tone = sum(pad_voice(base * 2 ** (s / 12), n, rng) for s in chord)
        tone += 0.8 * pad_voice(base / 2 * 2 ** (chord[0] / 12), n, rng)  # low root
        mix[pos:pos + n] += tone * env
        pos += n_chord
        k += 1
    mix = mix[:n_total]
    t = np.arange(n_total) / SR
    mix *= 0.75 + 0.25 * np.sin(2 * np.pi * t / 23.0)  # slow swell
    # A simple stereo reverb from a few delays.
    lp = mix
    left, right = lp.copy(), lp.copy()
    for d, g in ((0.031, 0.5), (0.047, 0.45), (0.071, 0.4), (0.113, 0.33), (0.167, 0.27), (0.241, 0.2)):
        s = int(d * SR)
        left[s:] += g * lp[:-s]
        right[int(s * 1.13):] += g * lp[:-int(s * 1.13)]
    st = np.stack([left, right], axis=1)
    edge = int(4 * SR)
    st[:edge] *= np.linspace(0, 1, edge)[:, None]
    st[-edge:] *= np.linspace(1, 0, edge)[:, None]
    st /= np.abs(st).max() + 1e-9
    return (st * 0.7 * 32767).astype(np.int16)


def main() -> None:
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 180.0
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    out = ROOT / "assets" / "music" / f"ambient_{seed}.mp3"
    data = make(seconds, seed)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "bed.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(data.tobytes())
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-b:a", "160k", str(out)], check=True)
    print(f"Ambient bed ({seconds:.0f}s) -> {out}")


if __name__ == "__main__":
    main()
