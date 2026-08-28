"""The writers' room.

One call produces the whole show: the spoken script *and* the musical score the
synthesizer will play under it. Asking for both together is deliberate — the
words and the chords come out of the same thought, so a rainy episode gets rainy
harmony instead of a random bed stapled underneath.

Three providers sit behind one function. Amazon Bedrock is the intended home and
the code for it is live; this account is currently under an account-level Bedrock
restriction, so the station runs on Gemini until that clears. Set LLM_PROVIDER to
switch. If every provider is dark, the station still goes to air on the offline
writer, because an agent that throws at 3 a.m. is not an agent.
"""

from __future__ import annotations

import json
import os
import random
import re
import time
import urllib.error
import urllib.request

FORMS = ("vignette", "letter to a stranger", "field note", "late-night monologue")
_KEY_CACHE: dict[str, str] = {}


def write_show(context: dict) -> dict:
    """The scheduled hour. EventBridge is the only thing that asks for this."""
    return _write(build_prompt(context), lambda: offline_show(context))


def write_dedication(context: dict) -> dict:
    """The request line's writer: shorter, addressed, answerable on demand.

    If someone dedicated their request to a person, that dedication is the whole
    reason they called, so it is not left to the model's discretion — when the
    writer skips it, we say it ourselves.
    """
    show = _write(build_dedication_prompt(context), lambda: offline_dedication(context))
    to = (context.get("dedication") or "").strip()
    if to and not show.get("dedication_line"):
        show["dedication_line"] = address(to)
    return show


def address(to: str) -> str:
    """Say who it is for, out loud, without stammering the preposition.

    People type the whole phrase — "for my sister on the night shift" — so
    pasting it after "goes out to" produces "goes out to for my sister".
    """
    who = re.sub(r"^(for|to)\s+", "", (to or "").strip(), flags=re.I).strip(" .")
    return f"This one goes out to {who}." if who else "This one goes out to whoever is still awake."


def _write(prompt: str, offline) -> dict:
    provider = (os.environ.get("LLM_PROVIDER") or _autodetect()).lower()
    raw = ""
    error = None

    try:
        if provider == "gemini":
            raw = _gemini(prompt)
        elif provider == "bedrock":
            raw = _bedrock(prompt)
    except Exception as exc:  # noqa: BLE001 — the show must go on
        error = f"{type(exc).__name__}: {exc}"

    show = _parse(raw)
    if show:
        show["source"] = provider
        return show

    show = offline()
    show["source"] = "offline"
    if error:
        show["provider_error"] = error[:300]
    return show


def build_prompt(context: dict) -> str:
    weather = context.get("weather") or {}
    request = context.get("request")
    note = context.get("producer_note") or "none yet — this is the first broadcast"
    recent = context.get("recent_titles") or []
    form = context.get("form") or "vignette"

    request_line = (
        f'A listener left one word on the request board: "{request}". Work it into the show '
        "naturally and answer it like a late-night host reading a postcard. Do not just define it."
        if request
        else "Nobody left a request tonight. Say so lightly, in one clause, and move on."
    )

    return f"""You are the sole presenter, writer and composer of Nocturne FM, a radio
station that broadcasts from {context.get("city", "Karachi")} to an audience that may be asleep.
You go to air every few hours whether or not anyone is listening.

Write episode {context.get("episode", 1)}. Return ONLY a JSON object, no markdown fence, with keys:
episode_title, ident, sky, piece_form, piece, request_line, signoff, producer_note, score

Writing rules:
- ident: one sentence station identification. Name the station. Never the same twice.
- sky: 1-2 sentences turning the real weather below into mood, not a forecast.
- piece_form: exactly "{form}"
- piece: the heart of the show, 110-150 words, in that form. Concrete nouns, one
  surprising image, no rhyming, no lists, no self-help. Write for the ear: it will
  be spoken aloud, so favour short sentences and let it breathe.
- request_line: 1-2 sentences. {request_line}
- signoff: one or two sentences closing the hour and hinting at what is coming.
- producer_note: one sentence of honest self-criticism aimed at the NEXT episode.
  You will be shown this again next time and expected to have acted on it.
- Total spoken words across ident+sky+piece+request_line+signoff must stay under 260.

Score rules (this drives a real synthesizer, so be musical and specific):
- key: one of C C# D D# E F F# G G# A A# B
- mode: one of ionian dorian phrygian lydian mixolydian aeolian harmonic_minor
- bpm: integer 52-96
- progression: 4 roman numerals, e.g. ["i","VI","III","VII"]
- texture: {{"pad": word, "percussion": "brush" or "none"}}
- tape: {{"hiss": 0-1, "drive": 0-1, "swell": 0-1}}
- rain: 0-1, how much weather sits in the background
- note: one sentence on why this music belongs to tonight's words

Tonight:
- Weather over {context.get("city", "Karachi")}: {weather.get("summary", "unobserved")} at
  {weather.get("temp_c", "?")}C, wind {weather.get("wind_kmh", "?")} km/h.
- Local time: {context.get("local_time", "late")}
- Your own note from last episode, which you must visibly act on: {note}
- Titles you have already used, do not repeat them: {recent or "none"}

JSON only."""


def offline_show(context: dict) -> dict:
    """A seeded writer so a dead API never means dead air."""
    weather = context.get("weather") or {}
    request = context.get("request")
    episode = int(context.get("episode", 1) or 1)
    rng = random.Random(f"{episode}-{weather.get('summary')}-{request}")

    kind = weather.get("kind", "clouds")
    palette = {
        "rain": ("wet asphalt", "the gutters", "a borrowed umbrella", "aeolian", "A"),
        "clear": ("cooling brick", "the flyover", "an open window", "dorian", "D"),
        "clouds": ("low cloud", "the harbour road", "a shut shop", "aeolian", "G"),
        "fog": ("white air", "the sea wall", "a slow bus", "phrygian", "C"),
        "storm": ("static", "the power line", "a rattling door", "harmonic_minor", "E"),
        "snow": ("cold glass", "the empty yard", "one lit window", "aeolian", "F"),
    }.get(kind, ("low cloud", "the harbour road", "a shut shop", "aeolian", "G"))

    texture, place, object_, mode, key = palette
    subject = request or rng.choice(("the night shift", "a kept receipt", "an unanswered call", "the last bus"))

    piece = (
        f"There is {texture} over {place} tonight, and almost nobody to see it. "
        f"Somewhere near here is {object_}, still exactly where it was left. "
        f"I have been thinking about {subject}, which is the sort of thing you only "
        f"think about at this hour, when the city has stopped arguing with itself. "
        f"Nothing is resolved by {rng.choice(('naming it', 'saying it aloud', 'writing it down'))}. "
        f"It simply gets quieter, the way a room does when the fridge finally stops. "
        f"That is the whole broadcast. That is all I have for you."
    )

    return {
        "episode_title": f"{texture.title()}, {episode:03d}",
        "ident": f"This is Nocturne FM, broadcasting into the dark over {context.get('city', 'Karachi')}.",
        "sky": f"Outside it is {weather.get('summary', 'still air')}, and the air has not moved in an hour.",
        "piece_form": context.get("form", "vignette"),
        "piece": piece,
        "request_line": (
            f'Someone left the word "{request}" on the board, so I have kept it in the room with me.'
            if request
            else "The request board is empty tonight, which is its own kind of message."
        ),
        "signoff": "Sleep if you can. I will be here again in three hours, whether or not you are.",
        "producer_note": "Next time: fewer abstractions, one concrete sound the listener can place.",
        "score": {
            "key": key,
            "mode": mode,
            "bpm": rng.choice((58, 62, 66, 70, 74)),
            "progression": rng.choice(
                (["i", "VI", "III", "VII"], ["i", "iv", "VI", "V"], ["i", "VII", "VI", "VII"])
            ),
            "texture": {"pad": "warm", "percussion": rng.choice(("brush", "brush", "none"))},
            "tape": {"hiss": 0.34, "drive": 0.28, "swell": 0.55},
            "rain": 0.72 if kind in ("rain", "storm") else 0.22,
            "note": "Built from the weather because there was nothing else to go on.",
        },
    }


def build_dedication_prompt(context: dict) -> str:
    """A dedication is not a short episode. It is addressed to one person.

    The scheduled show writes into the dark and knows nobody is listening. This
    one knows exactly who is listening, and that changes the voice — so it gets
    its own prompt rather than a `brevity` flag bolted onto the other one.
    """
    weather = context.get("weather") or {}
    word = context.get("request") or "night"
    to = context.get("dedication") or ""
    address = (
        f'The listener asked for it to be dedicated: "{to}". Speak to them directly, once, '
        "without repeating the dedication word for word or thanking them for writing in."
        if to
        else "The listener left no dedication, so address them only as whoever is awake."
    )

    return f"""You are the sole presenter, writer and composer of Nocturne FM, a radio
station that broadcasts from {context.get("city", "Karachi")} to an audience that may be asleep.

Someone is awake and has just called the request line. Cut a DEDICATION: a short
piece, on air within the minute, built around the word "{word}".

Return ONLY a JSON object, no markdown fence, with keys:
episode_title, ident, dedication_line, piece_form, piece, signoff, producer_note, score

Writing rules:
- ident: one short sentence. Name the station and say this is the request line.
- dedication_line: 1-2 sentences. {address}
- piece_form: exactly "dedication"
- piece: 70-95 words built around "{word}". Concrete nouns, one surprising image,
  no rhyming, no lists, no self-help, no moral at the end. Write for the ear.
  Do not define the word. Put it in a room and let something happen to it.
- signoff: one sentence handing the hour back to the schedule.
- producer_note: one sentence of honest self-criticism aimed at your NEXT piece.
- Total spoken words across ident+dedication_line+piece+signoff must stay under 165.

Score rules (this drives a real synthesizer, so be musical and specific):
- key: one of C C# D D# E F F# G G# A A# B
- mode: one of ionian dorian phrygian lydian mixolydian aeolian harmonic_minor
- bpm: integer 52-96
- progression: 4 roman numerals, e.g. ["i","VI","III","VII"]
- texture: {{"pad": word, "percussion": "brush" or "none"}}
- tape: {{"hiss": 0-1, "drive": 0-1, "swell": 0-1}}
- rain: 0-1, how much weather sits in the background
- note: one sentence on why this music belongs to this dedication

Right now:
- Weather over {context.get("city", "Karachi")}: {weather.get("summary", "unobserved")} at
  {weather.get("temp_c", "?")}C, wind {weather.get("wind_kmh", "?")} km/h.
- Local time: {context.get("local_time", "late")}

JSON only."""


def offline_dedication(context: dict) -> dict:
    """A seeded writer, so a dead API never means a listener hears nothing."""
    weather = context.get("weather") or {}
    word = context.get("request") or "night"
    to = context.get("dedication") or ""
    number = int(context.get("episode", 1) or 1)
    rng = random.Random(f"ded-{number}-{word}-{to}")

    place = rng.choice(("the harbour road", "a stairwell", "the flyover", "an unlit kitchen"))
    thing = rng.choice(("a kettle going cold", "one lit window", "a radio left on", "a folded receipt"))

    return {
        "episode_title": f"Dedication: {word}",
        "ident": "This is Nocturne FM, and the request line is open.",
        "dedication_line": address(to),
        "piece_form": "dedication",
        "piece": (
            f"You asked for {word}, so here is where I keep it. "
            f"Near {place} there is {thing}, and it has been like that for hours. "
            f"Nobody is coming to deal with it tonight. "
            f"That is not sad, it is just late, and late is a different country. "
            f"I will leave {word} there, under the light, where you can find it again."
        ),
        "signoff": "The schedule takes it from here. Sleep if you can.",
        "producer_note": "Next time: name the hour, not the feeling.",
        "score": {
            "key": rng.choice(("A", "D", "G", "C", "F")),
            "mode": rng.choice(("aeolian", "dorian", "phrygian")),
            "bpm": rng.choice((56, 60, 64, 68)),
            "progression": rng.choice((["i", "VI", "III", "VII"], ["i", "iv", "VI", "V"])),
            "texture": {"pad": "warm", "percussion": "none"},
            "tape": {"hiss": 0.3, "drive": 0.24, "swell": 0.6},
            "rain": 0.66 if weather.get("kind") in ("rain", "storm") else 0.2,
            "note": "Kept sparse so the dedication has somewhere to sit.",
        },
    }


def _autodetect() -> str:
    if os.environ.get("GEMINI_PARAM") or os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    if os.environ.get("MODEL_ID"):
        return "bedrock"
    return "offline"


def _gemini(prompt: str) -> str:
    key = _gemini_key()
    if not key:
        raise RuntimeError("no Gemini API key available")
    model = os.environ.get("GEMINI_MODEL", "gemini-3.6-flash")
    config = {
        "temperature": 1.0,
        "topP": 0.95,
        # Thinking tokens are drawn from this same budget. A show is only ~500
        # tokens, but too small a ceiling here returns an empty candidate
        # because the model spends the whole allowance before it starts writing.
        "maxOutputTokens": 4096,
        "responseMimeType": "application/json",
    }

    thinking = {**config, "thinkingConfig": {"thinkingLevel": "low"}}
    # Flash models return 503 under load often enough that one attempt is not a
    # plan. Falling through to the offline writer should be a last resort, not
    # the response to a busy minute.
    last = None
    for attempt, cfg in enumerate((thinking, thinking, config, config)):
        try:
            return _gemini_call(model, key, cfg, prompt)
        except _BadRequest:
            last = _BadRequest("thinking config rejected")
            continue
        except _Transient as exc:
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise last or RuntimeError("gemini unreachable")


def _gemini_call(model: str, key: str, config: dict, prompt: str) -> str:
    payload = json.dumps(
        {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": config}
    ).encode("utf-8")
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=payload,
        headers={"content-type": "application/json", "x-goog-api-key": key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:200]
        if exc.code == 400:
            raise _BadRequest(detail) from exc
        if exc.code in (429, 500, 502, 503, 504):
            raise _Transient(f"gemini {exc.code}: {detail}") from exc
        raise RuntimeError(f"gemini {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise _Transient(f"gemini unreachable: {exc}") from exc

    candidate = (data.get("candidates") or [{}])[0]
    parts = (candidate.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts)
    if not text:
        raise _Transient(f"gemini returned no text (finishReason={candidate.get('finishReason')})")
    return text


class _BadRequest(RuntimeError):
    pass


class _Transient(RuntimeError):
    pass


def _gemini_key() -> str:
    direct = os.environ.get("GEMINI_API_KEY")
    if direct:
        return direct
    param = os.environ.get("GEMINI_PARAM")
    if not param:
        return ""
    if param in _KEY_CACHE:
        return _KEY_CACHE[param]
    import boto3

    value = boto3.client("ssm").get_parameter(Name=param, WithDecryption=True)["Parameter"]["Value"]
    _KEY_CACHE[param] = value
    return value


def _bedrock(prompt: str) -> str:
    import boto3

    client = boto3.client("bedrock-runtime")
    resp = client.converse(
        modelId=os.environ.get("MODEL_ID", "global.amazon.nova-2-lite-v1:0"),
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": 2000, "temperature": 0.95},
    )
    return "".join(p.get("text", "") for p in resp["output"]["message"]["content"])


def _parse(raw: str) -> dict | None:
    if not raw:
        return None
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None

    piece = _text(data.get("piece"), 1400)
    if not piece:
        return None

    score = data.get("score") if isinstance(data.get("score"), dict) else {}
    return {
        "episode_title": _text(data.get("episode_title"), 60) or "Untitled Hour",
        "ident": _text(data.get("ident"), 220) or "This is Nocturne FM.",
        "sky": _text(data.get("sky"), 320),
        # Dedications only. The parser is a whitelist, so a key that is not
        # named here is silently dropped no matter what the model returned.
        "dedication_line": _text(data.get("dedication_line"), 320),
        "piece_form": _text(data.get("piece_form"), 40) or "vignette",
        "piece": piece,
        "request_line": _text(data.get("request_line"), 320),
        "signoff": _text(data.get("signoff"), 320) or "That is the hour. Sleep if you can.",
        "producer_note": _text(data.get("producer_note"), 240) or "Next time: be more concrete.",
        "score": {
            "key": _text(score.get("key"), 3) or "A",
            "mode": _text(score.get("mode"), 20) or "aeolian",
            "bpm": score.get("bpm") or 70,
            "progression": [str(s)[:8] for s in (score.get("progression") or [])][:8]
            or ["i", "VI", "III", "VII"],
            "texture": score.get("texture") if isinstance(score.get("texture"), dict) else {},
            "tape": score.get("tape") if isinstance(score.get("tape"), dict) else {},
            "rain": score.get("rain", 0.3),
            "note": _text(score.get("note"), 240),
        },
    }


def _text(value, limit: int) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()[:limit]
