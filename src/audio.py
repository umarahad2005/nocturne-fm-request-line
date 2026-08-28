"""Mixdown: put the voice on top of the band, duck the band under the voice.

Amazon Polly hands back raw signed 16-bit little-endian mono PCM. The music bed
arrives as floats. Everything meets here at 16 kHz and leaves as a WAV that a
browser can play with no plugin and no transcode step.
"""

from __future__ import annotations

import io
import wave
from array import array

SR = 16000


def pcm_to_floats(pcm: bytes) -> array:
    raw = array("h")
    raw.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    out = array("d", bytes(8 * len(raw)))
    for i, v in enumerate(raw):
        out[i] = v / 32768.0
    return out


def speech_envelope(voice: array, attack: float = 0.010, release: float = 0.32) -> array:
    """Follow the voice so the music knows when to get out of the way."""
    env = array("d", bytes(8 * len(voice)))
    a = 1.0 - pow(2.718281828, -1.0 / (attack * SR))
    r = 1.0 - pow(2.718281828, -1.0 / (release * SR))
    level = 0.0
    for i in range(len(voice)):
        mag = voice[i]
        if mag < 0:
            mag = -mag
        level += (a if mag > level else r) * (mag - level)
        env[i] = level
    peak = max(env) if len(env) else 0.0
    if peak > 1e-6:
        for i in range(len(env)):
            v = env[i] / peak * 2.4
            env[i] = 1.0 if v > 1.0 else v
    return env


def mix(bed: array, voice: array, offset: int, duck: float = 0.80, target: float = 0.89) -> array:
    """Lay the narration over the bed starting at `offset`, ducking as it speaks."""
    total = max(len(bed), offset + len(voice))
    out = array("d", bytes(8 * total))
    env = speech_envelope(voice)

    for i in range(len(bed)):
        out[i] = bed[i]

    for i in range(len(voice)):
        j = offset + i
        if j >= total:
            break
        out[j] = out[j] * (1.0 - duck * env[i]) + voice[i] * 1.12

    peak = 0.0
    for v in out:
        if v > peak:
            peak = v
        elif -v > peak:
            peak = -v
    if peak > 1e-6:
        gain = target / peak
        for i in range(total):
            out[i] *= gain
    return out


def to_wav(samples: array) -> bytes:
    pcm = array("h", bytes(2 * len(samples)))
    for i, v in enumerate(samples):
        s = int(v * 32767.0)
        pcm[i] = 32767 if s > 32767 else (-32768 if s < -32768 else s)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def peaks(samples: array, buckets: int = 220) -> list[float]:
    """Downsample to a tiny amplitude array so the station page can draw a waveform."""
    if not len(samples):
        return []
    size = max(1, len(samples) // buckets)
    out = []
    for start in range(0, len(samples), size):
        chunk = samples[start : start + size]
        hi = 0.0
        for v in chunk:
            if v > hi:
                hi = v
            elif -v > hi:
                hi = -v
        out.append(round(hi, 3))
        if len(out) >= buckets:
            break
    return out


def duration(samples: array) -> float:
    return round(len(samples) / SR, 1)
