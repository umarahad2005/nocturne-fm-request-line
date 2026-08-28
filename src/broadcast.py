"""The producer. EventBridge wakes this; nothing else can.

One invocation makes one complete episode: read the sky, take the oldest request
off the board, write the show and its score, play the score, speak the script,
mix the two, publish, and leave a note for its own next shift.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import time

import audio
import llm
import music
import show as show_mod
import store
import voice
from weather import fetch_weather

INTRO_SECONDS = 5.5
OUTRO_SECONDS = 9.0

# A dedication is answering someone who is awake and waiting, so it opens and
# closes faster than the scheduled hour, which is written for an empty room.
DEDICATION_INTRO_SECONDS = 3.0
DEDICATION_OUTRO_SECONDS = 5.0


def handler(event, _context=None):
    """Two callers, one producer.

    EventBridge asks for the hour. The request line asks for a dedication, and
    is the only thing in the system allowed to wake this function on demand.
    """
    started = time.time()
    event = event or {}

    if event.get("trigger") == "request" and event.get("request_id"):
        episode = dedication(str(event["request_id"]))
    else:
        episode = broadcast(_trigger(event))

    return {
        "ok": True,
        "trigger": episode["trigger"],
        "episode": episode["number"],
        "title": episode["title"],
        "duration": episode["duration"],
        "writer": episode["writer"],
        "seconds": round(time.time() - started, 1),
    }


def dedication(request_id: str) -> dict:
    """Cut a dedication for one listener, now.

    Deliberately does not touch the station state. The producer_note loop is how
    the scheduled show criticises and improves itself hour after hour; a
    dedication borrows the microphone, it does not get a vote on that.
    """
    request = store.get_request(request_id)
    if not request:
        raise ValueError(f"no such request: {request_id}")

    try:
        store.update_request(request_id, status="writing")
        number = store.next_episode_number()
        city = os.environ.get("CITY_NAME", "Karachi")
        weather = fetch_weather()

        written = show_mod.trim(
            llm.write_dedication(
                {
                    "episode": number,
                    "city": city,
                    "weather": weather,
                    "request": request.get("word"),
                    "dedication": request.get("dedication") or "",
                    "local_time": _local_time(),
                }
            )
        )

        store.update_request(request_id, status="scoring")
        score = dict(written.get("score") or {})
        score.setdefault("seed", number * 977)

        pcm, voice_meta = voice.speak(
            show_mod.narration_ssml(written), show_mod.narration_text(written)
        )
        spoken = audio.pcm_to_floats(pcm)
        bed_seconds = DEDICATION_INTRO_SECONDS + len(spoken) / audio.SR + DEDICATION_OUTRO_SECONDS
        bed = music.render_bed(score, bed_seconds)
        mixed = audio.mix(bed, spoken, offset=int(DEDICATION_INTRO_SECONDS * audio.SR))

        key = f"episodes/{number:04d}-{_slug(written['episode_title'])}.wav"
        url = _publish(audio.to_wav(mixed), key)

        episode = {
            "number": number,
            "at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "title": written["episode_title"],
            "form": "dedication",
            "segments": show_mod.running_order(written),
            "transcript": show_mod.transcript(written),
            "words": show_mod.word_count(written),
            "score": score,
            "weather": weather,
            "city": city,
            "request": request.get("word"),
            "dedication": request.get("dedication") or "",
            "producer_note": written.get("producer_note"),
            "mood": _read_mood(written.get("piece", "")),
            "audio_url": url,
            "audio_key": key,
            "duration": audio.duration(mixed),
            "peaks": audio.peaks(mixed),
            "voice": voice_meta,
            "writer": written.get("source", "unknown"),
            "provider_error": written.get("provider_error"),
            "trigger": "request",
        }
        store.put_episode(episode)
        store.update_request(
            request_id,
            status="on-air",
            episode=number,
            title=written["episode_title"],
            audio_url=url,
        )
        return episode
    except Exception as exc:  # noqa: BLE001 — the listener is watching a spinner
        store.update_request(
            request_id, status="failed", error=f"{type(exc).__name__}: {exc}"[:200]
        )
        raise


def broadcast(trigger: str = "eventbridge") -> dict:
    state = store.get_state()
    number = store.next_episode_number()
    city = os.environ.get("CITY_NAME", "Karachi")

    weather = fetch_weather()
    request = store.take_request()
    form = llm.FORMS[int(state.get("form_index", 0) or 0) % len(llm.FORMS)]

    context = {
        "episode": number,
        "city": city,
        "weather": weather,
        "request": request,
        "form": form,
        "producer_note": state.get("producer_note"),
        "recent_titles": (state.get("recent_titles") or [])[-6:],
        "local_time": _local_time(),
    }

    written = show_mod.trim(llm.write_show(context))
    score = dict(written.get("score") or {})
    score.setdefault("seed", number * 977)

    pcm, voice_meta = voice.speak(show_mod.narration_ssml(written), show_mod.narration_text(written))
    spoken = audio.pcm_to_floats(pcm)

    bed_seconds = INTRO_SECONDS + len(spoken) / audio.SR + OUTRO_SECONDS
    bed = music.render_bed(score, bed_seconds)
    mixed = audio.mix(bed, spoken, offset=int(INTRO_SECONDS * audio.SR))

    key = f"episodes/{number:04d}-{_slug(written['episode_title'])}.wav"
    url = _publish(audio.to_wav(mixed), key)

    episode = {
        "number": number,
        "at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "title": written["episode_title"],
        "form": written.get("piece_form") or form,
        "segments": show_mod.running_order(written),
        "transcript": show_mod.transcript(written),
        "words": show_mod.word_count(written),
        "score": score,
        "weather": weather,
        "city": city,
        "request": request,
        "producer_note": written.get("producer_note"),
        "answers_note": state.get("producer_note") or "",
        "mood": _read_mood(written.get("piece", "")),
        "audio_url": url,
        "audio_key": key,
        "duration": audio.duration(mixed),
        "peaks": audio.peaks(mixed),
        "voice": voice_meta,
        "writer": written.get("source", "unknown"),
        "provider_error": written.get("provider_error"),
        "trigger": trigger,
    }
    store.put_episode(episode)

    store.put_state(
        {
            "producer_note": written.get("producer_note") or "",
            "recent_titles": ((state.get("recent_titles") or []) + [written["episode_title"]])[-10:],
            "form_index": int(state.get("form_index", 0) or 0) + 1,
            "last_at": episode["at"],
            "last_writer": episode["writer"],
        }
    )
    return episode


def _publish(wav: bytes, key: str) -> str:
    """Audio goes to S3, never through the Function URL — that caps responses at 6 MB."""
    bucket = os.environ.get("AUDIO_BUCKET")
    if not bucket:
        out_dir = os.environ.get("LOCAL_OUT", "out")
        os.makedirs(out_dir, exist_ok=True)
        name = os.path.basename(key)
        with open(os.path.join(out_dir, name), "wb") as fh:
            fh.write(wav)
        return f"episodes/{name}"

    import boto3

    boto3.client("s3").put_object(
        Bucket=bucket,
        Key=key,
        Body=wav,
        ContentType="audio/wav",
        CacheControl="public, max-age=31536000, immutable",
    )
    base = os.environ.get("AUDIO_BASE_URL") or f"https://{bucket}.s3.amazonaws.com"
    return f"{base.rstrip('/')}/{key}"


def _read_mood(text: str) -> dict:
    """Amazon Comprehend grades the station's own writing; the grade feeds tomorrow."""
    if not text or os.environ.get("SKIP_COMPREHEND") == "1":
        return {}
    try:
        import boto3

        resp = boto3.client("comprehend").detect_sentiment(Text=text[:4500], LanguageCode="en")
        scores = resp.get("SentimentScore") or {}
        return {
            "sentiment": resp.get("Sentiment"),
            "positive": round(float(scores.get("Positive", 0)), 3),
            "negative": round(float(scores.get("Negative", 0)), 3),
            "neutral": round(float(scores.get("Neutral", 0)), 3),
            "mixed": round(float(scores.get("Mixed", 0)), 3),
        }
    except Exception:  # noqa: BLE001 — a mood reading is a nicety, not the show
        return {}


def _trigger(event) -> str:
    event = event or {}
    if event.get("source") == "aws.events" or event.get("detail-type") == "Scheduled Event":
        return "eventbridge"
    return str(event.get("trigger") or "manual")


def _local_time() -> str:
    offset = float(os.environ.get("CITY_UTC_OFFSET", "5"))
    now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=offset)
    return now.strftime("%A %H:%M")


def _slug(title: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", (title or "hour").lower())).strip("-")[:48] or "hour"


if __name__ == "__main__":
    print(json.dumps(handler({"trigger": "cli"}), indent=2))
