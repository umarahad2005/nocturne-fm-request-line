"""Turn the writers' room JSON into a running order and a speakable script.

The running order is the same every hour — ident, sky, piece, request, signoff —
because that is what makes it feel like a station rather than a text generator
with a play button. What changes inside those slots is everything.
"""

from __future__ import annotations

import re

SEGMENTS = (
    ("ident", "Station ident"),
    # Only dedications carry this, and it has to land before the piece it
    # introduces. Scheduled shows simply have no such key and skip the slot.
    ("dedication_line", "The dedication"),
    ("sky", "The sky report"),
    ("piece", "The main piece"),
    ("request_line", "The request line"),
    ("signoff", "Sign-off"),
)

# Polly bills at most 3000 characters per request; SSML tags are not billed, but
# staying well under keeps a single call safe even when the model runs long.
MAX_CHARS = 2600


def running_order(show: dict) -> list[dict]:
    out = []
    for key, label in SEGMENTS:
        text = (show.get(key) or "").strip()
        if text:
            out.append({"key": key, "label": label, "text": text})
    return out


def narration_ssml(show: dict) -> str:
    """Pauses between segments are what stop it sounding like one long paragraph."""
    blocks = []
    for seg in running_order(show):
        body = _escape(seg["text"])
        if seg["key"] == "piece":
            # Let the main piece breathe at its own sentence boundaries.
            body = re.sub(r"(?<=[.!?])\s+", ' <break time="620ms"/> ', body)
        blocks.append(body)
    joined = ' <break time="1100ms"/> '.join(blocks)
    return f'<speak><prosody rate="94%">{joined}</prosody></speak>'


def narration_text(show: dict) -> str:
    return "  ".join(seg["text"] for seg in running_order(show))


def transcript(show: dict) -> str:
    return "\n\n".join(f"[{seg['label']}]\n{seg['text']}" for seg in running_order(show))


def word_count(show: dict) -> int:
    return len(narration_text(show).split())


def fits(show: dict) -> bool:
    return len(narration_text(show)) <= MAX_CHARS


def trim(show: dict) -> dict:
    """Last line of defence: keep the script inside Polly's single-call budget."""
    if fits(show):
        return show
    piece = show.get("piece") or ""
    overflow = len(narration_text(show)) - MAX_CHARS
    sentences = re.split(r"(?<=[.!?])\s+", piece)
    while overflow > 0 and len(sentences) > 3:
        overflow -= len(sentences.pop()) + 1
    return {**show, "piece": " ".join(sentences).strip()}


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
