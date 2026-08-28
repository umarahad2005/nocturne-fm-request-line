"""Nocturne FM's house band.

The model never sends audio. It sends a *score* — key, mode, tempo, chord
progression, instrument textures — and everything you hear is synthesized right
here from the standard library. No numpy, no ffmpeg, no sample packs, which is
what keeps the Lambda deploy a dependency-free zip.

Everything runs at 16 kHz mono because that is the ceiling for Amazon Polly's
generative PCM output, and the whole episode has to share one sample rate.
"""

from __future__ import annotations

import math
import random
from array import array

SR = 16000
BEATS_PER_BAR = 4

SCALES = {
    "ionian": (0, 2, 4, 5, 7, 9, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "aeolian": (0, 2, 3, 5, 7, 8, 10),
    "harmonic_minor": (0, 2, 3, 5, 7, 8, 11),
}

NOTES = {
    "c": 0, "c#": 1, "db": 1, "d": 2, "d#": 3, "eb": 3, "e": 4, "f": 5,
    "f#": 6, "gb": 6, "g": 7, "g#": 8, "ab": 8, "a": 9, "a#": 10, "bb": 10, "b": 11,
}

ROMAN = {"i": 0, "ii": 1, "iii": 2, "iv": 3, "v": 4, "vi": 5, "vii": 6}

_TABLE_BITS = 12
_TABLE_SIZE = 1 << _TABLE_BITS
_SINE = [math.sin(2.0 * math.pi * i / _TABLE_SIZE) for i in range(_TABLE_SIZE)]


def render_bed(score: dict, seconds: float) -> array:
    """Render `seconds` of music from a score. Returns float samples in -1..1."""
    bpm = _clamp(score.get("bpm", 72), 48, 104)
    root = _root_midi(score.get("key", "A"))
    scale = SCALES.get(str(score.get("mode", "aeolian")).lower(), SCALES["aeolian"])
    progression = score.get("progression") or ["i", "VI", "III", "VII"]
    texture = score.get("texture") or {}
    tape = score.get("tape") or {}
    rng = random.Random(score.get("seed") or 7)

    spb = 60.0 / bpm
    bar_len = int(spb * BEATS_PER_BAR * SR)
    total = int(seconds * SR)
    bars = max(2, total // bar_len + 2)

    master = array("d", bytes(8 * total))
    pad_bus = array("d", bytes(8 * total))
    lead_bus = array("d", bytes(8 * total))

    chords = [_chord(root, scale, sym) for sym in progression]
    pad_cache: dict[int, array] = {}
    note_cache: dict[tuple, array] = {}

    swell = _clamp(float(tape.get("swell", 0.5) or 0.5), 0.0, 1.0)
    brush = str(texture.get("percussion", "brush")).lower() != "none"

    for bar in range(bars):
        at = bar * bar_len
        if at >= total:
            break
        chord = chords[bar % len(chords)]

        # Pads are the expensive voice, so each distinct chord is rendered once
        # for one bar and then reused for the rest of the episode.
        key = bar % len(chords)
        if key not in pad_cache:
            pad_cache[key] = _pad(chord, bar_len, swell, rng)
        _add(pad_bus, pad_cache[key], at, 1.0)

        if bar >= 1:
            bass_note = chord[0] - 24
            _add(master, _cached(note_cache, _bass, bass_note, int(bar_len * 0.92)), at, 0.42)
            if bar % 2 == 1:
                _add(
                    master,
                    _cached(note_cache, _bass, bass_note + 7, int(bar_len * 0.28)),
                    at + int(bar_len * 0.62),
                    0.24,
                )

        if bar >= 2:
            for beat, pitch in _melody(chord, bar, rng):
                off = at + int(beat * spb * SR)
                if off < total:
                    _add(lead_bus, _cached(note_cache, _bell, pitch, int(spb * SR * 1.6)), off, 0.30)

        if brush and bar >= 3:
            for beat in (1, 3):
                off = at + int(beat * spb * SR)
                if off < total:
                    _add(master, _cached(note_cache, _brush, 0, int(SR * 0.16)), off, 0.11)
            _add(master, _cached(note_cache, _kick, 0, int(SR * 0.22)), at, 0.20)

    _wobble(pad_bus, rng)
    _delay(lead_bus, int(spb * 0.75 * SR), 0.34)

    for i in range(total):
        master[i] += pad_bus[i] * 0.52 + lead_bus[i]

    _rain(master, _clamp(float(score.get("rain", 0.3) or 0.0), 0.0, 1.0), rng)
    _hiss(master, _clamp(float(tape.get("hiss", 0.3) or 0.0), 0.0, 1.0), rng)
    _lowpass(master, 0.34 + 0.3 * (1.0 - _clamp(float(tape.get("drive", 0.3) or 0.0), 0.0, 1.0)))
    _saturate(master, _clamp(float(tape.get("drive", 0.3) or 0.0), 0.0, 1.0))
    # The bed deliberately sits well below the voice; the mixer lifts the whole
    # episode afterwards, so leaving headroom here costs nothing.
    _normalize(master, 0.44)
    _fade(master, int(SR * 1.5), int(SR * 3.0))
    return master


def _pad(chord: list[int], length: int, swell: float, rng: random.Random) -> array:
    """A slow, detuned chord swell — the thing that makes it sound like 2 a.m."""
    buf = array("d", bytes(8 * length))
    attack = int(length * (0.18 + 0.22 * swell))
    release = int(length * 0.45)
    for voice, midi in enumerate(chord):
        base = _freq(midi)
        for detune in (-0.09, 0.0, 0.11):
            freq = base * (1.0 + detune / 100.0)
            step = freq * _TABLE_SIZE / SR
            phase = rng.random() * _TABLE_SIZE
            amp = 0.30 / (1.0 + voice * 0.45)
            for i in range(length):
                idx = int(phase)
                frac = phase - idx
                a = _SINE[idx & (_TABLE_SIZE - 1)]
                b = _SINE[(idx + 1) & (_TABLE_SIZE - 1)]
                buf[i] += (a + (b - a) * frac) * amp
                phase += step
    _shape(buf, attack, release)
    return buf


def _bass(midi: int, length: int) -> array:
    buf = array("d", bytes(8 * length))
    freq = _freq(midi)
    step = freq * _TABLE_SIZE / SR
    phase = 0.0
    for i in range(length):
        idx = int(phase) & (_TABLE_SIZE - 1)
        s = _SINE[idx]
        buf[i] = s + 0.18 * s * s * s
        phase += step
    _shape(buf, int(SR * 0.02), int(length * 0.6))
    return buf


def _bell(midi: int, length: int) -> array:
    """Short plucked tone with an inharmonic shimmer — a Rhodes that has seen things."""
    buf = array("d", bytes(8 * length))
    freq = _freq(midi)
    for partial, gain, decay in ((1.0, 1.0, 3.2), (2.0, 0.34, 5.0), (3.01, 0.14, 7.5)):
        step = freq * partial * _TABLE_SIZE / SR
        phase = 0.0
        for i in range(length):
            idx = int(phase) & (_TABLE_SIZE - 1)
            buf[i] += _SINE[idx] * gain * math.exp(-decay * i / length)
            phase += step
    _shape(buf, int(SR * 0.006), int(length * 0.75))
    return buf


def _brush(_midi: int, length: int) -> array:
    rng = random.Random(4242)
    buf = array("d", bytes(8 * length))
    prev = 0.0
    for i in range(length):
        prev = prev * 0.6 + (rng.random() * 2.0 - 1.0) * 0.4
        buf[i] = prev * math.exp(-9.0 * i / length)
    return buf


def _kick(_midi: int, length: int) -> array:
    buf = array("d", bytes(8 * length))
    phase = 0.0
    for i in range(length):
        t = i / length
        freq = 92.0 * math.exp(-4.5 * t) + 38.0
        phase += freq * _TABLE_SIZE / SR
        buf[i] = _SINE[int(phase) & (_TABLE_SIZE - 1)] * math.exp(-5.5 * t)
    return buf


def _melody(chord: list[int], bar: int, rng: random.Random) -> list[tuple[float, int]]:
    """Sparse, deterministic-per-bar phrases. Silence is part of the arrangement."""
    local = random.Random(rng.randint(0, 1 << 30) ^ bar)
    if local.random() < 0.24:
        return []
    slots = [0.0, 1.5, 2.0, 3.0, 3.5]
    picks = local.sample(slots, local.choice((1, 2, 2, 3)))
    out = []
    for beat in sorted(picks):
        pitch = local.choice(chord) + 12 * local.choice((0, 0, 1))
        out.append((beat, pitch))
    return out


def _chord(root: int, scale: tuple, symbol: str) -> list[int]:
    token = str(symbol).strip()
    body = "".join(c for c in token if c.isalpha() or c == "#").lower()
    degree = ROMAN.get(body[:3]) if body[:3] in ROMAN else ROMAN.get(body[:2]) or ROMAN.get(body[:1])
    if degree is None:
        degree = 0
    tones = []
    for step in (0, 2, 4, 6):
        idx = degree + step
        tones.append(root + scale[idx % 7] + 12 * (idx // 7))
    # Voice it where a piano would actually sit rather than wherever the maths lands.
    while tones[0] < 52:
        tones = [t + 12 for t in tones]
    while tones[0] > 64:
        tones = [t - 12 for t in tones]
    return tones


def _cached(cache: dict, fn, midi: int, length: int) -> array:
    key = (fn.__name__, midi, length)
    if key not in cache:
        cache[key] = fn(midi, length)
    return cache[key]


def _add(dst: array, src: array, at: int, gain: float) -> None:
    if at < 0:
        src = src[-at:]
        at = 0
    n = min(len(src), len(dst) - at)
    for i in range(n):
        dst[at + i] += src[i] * gain


def _shape(buf: array, attack: int, release: int) -> None:
    n = len(buf)
    attack = max(1, min(attack, n // 2))
    release = max(1, min(release, n - attack))
    for i in range(attack):
        buf[i] *= i / attack
    start = n - release
    for i in range(release):
        buf[start + i] *= 1.0 - i / release


def _wobble(buf: array, rng: random.Random) -> None:
    """Tape flutter, faked as a slow amplitude drift. Cheap, and the ear buys it."""
    n = len(buf)
    rate = 0.31 + rng.random() * 0.2
    depth = 0.06
    for i in range(n):
        buf[i] *= 1.0 + depth * math.sin(2.0 * math.pi * rate * i / SR)


def _delay(buf: array, samples: int, feedback: float) -> None:
    if samples <= 0:
        return
    for i in range(samples, len(buf)):
        buf[i] += buf[i - samples] * feedback


def _rain(buf: array, amount: float, rng: random.Random) -> None:
    if amount <= 0.01:
        return
    prev = 0.0
    gain = amount * 0.05
    for i in range(len(buf)):
        prev = prev * 0.86 + (rng.random() * 2.0 - 1.0) * 0.14
        buf[i] += prev * gain


def _hiss(buf: array, amount: float, rng: random.Random) -> None:
    if amount <= 0.01:
        return
    gain = amount * 0.012
    for i in range(len(buf)):
        buf[i] += (rng.random() * 2.0 - 1.0) * gain


def _lowpass(buf: array, coeff: float) -> None:
    coeff = _clamp(coeff, 0.05, 0.95)
    prev = 0.0
    for i in range(len(buf)):
        prev += coeff * (buf[i] - prev)
        buf[i] = prev


def _saturate(buf: array, drive: float) -> None:
    k = 1.0 + drive * 2.5
    for i in range(len(buf)):
        x = buf[i] * k
        buf[i] = x / (1.0 + abs(x))


def _normalize(buf: array, target: float) -> None:
    peak = 0.0
    for v in buf:
        if v > peak:
            peak = v
        elif -v > peak:
            peak = -v
    if peak < 1e-6:
        return
    gain = target / peak
    for i in range(len(buf)):
        buf[i] *= gain


def _fade(buf: array, fade_in: int, fade_out: int) -> None:
    n = len(buf)
    fade_in = min(fade_in, n // 2)
    fade_out = min(fade_out, n // 2)
    for i in range(fade_in):
        buf[i] *= i / fade_in
    for i in range(fade_out):
        buf[n - 1 - i] *= i / fade_out


def _freq(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def _root_midi(key: str) -> int:
    token = str(key).strip().lower().replace("minor", "").replace("major", "").strip()
    token = token[:2] if token[:2] in NOTES else token[:1]
    return 57 + NOTES.get(token, 9) - 9


def _clamp(value, low, high):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return low
    return max(low, min(high, value))
