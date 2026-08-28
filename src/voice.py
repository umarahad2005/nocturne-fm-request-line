"""Amazon Polly is the presenter.

The generative engine only emits PCM at 8 or 16 kHz, so 16 kHz is the ceiling
for the whole episode — which is why the band upstream is tuned for a warm,
band-limited sound instead of fighting a rolloff it cannot win.
"""

from __future__ import annotations

import os

DEFAULT_VOICE = "Ruth"
SAMPLE_RATE = "16000"


def speak(ssml: str, plain: str) -> tuple[bytes, dict]:
    """Synthesize the show. Degrades SSML -> plain, generative -> neural, never raises."""
    import boto3

    client = boto3.client("polly")
    voice = os.environ.get("VOICE_ID", DEFAULT_VOICE)
    attempts = (
        (ssml, "ssml", "generative"),
        (plain, "text", "generative"),
        (plain, "text", "neural"),
    )

    last = None
    for text, text_type, engine in attempts:
        try:
            resp = client.synthesize_speech(
                Text=text,
                TextType=text_type,
                Engine=engine,
                VoiceId=voice,
                OutputFormat="pcm",
                SampleRate=SAMPLE_RATE,
            )
            pcm = resp["AudioStream"].read()
            if pcm:
                return pcm, {"voice": voice, "engine": engine, "text_type": text_type}
        except Exception as exc:  # noqa: BLE001 — try the next fallback
            last = f"{type(exc).__name__}: {exc}"

    raise RuntimeError(f"Polly refused every attempt: {last}")
