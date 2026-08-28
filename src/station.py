"""The Function URL side of the station: a desk, and now one button.

In August this file was deliberately powerless. Listeners could read the archive
and pin a word, and nothing they did could put the station on air — only the
EventBridge schedule could, and keeping that door shut was the whole point.

The showcase adds exactly one door, and keeps it narrow: a *live* request may
wake the producer for a dedication. It is rationed per listener and per station,
it is invoked asynchronously so this function stays a 15-second web tier, and it
cannot touch the scheduled hour. The station still runs itself; it just answers
the phone now.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import os

import store
from web import station_html

CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
    "Access-Control-Allow-Headers": "content-type",
}


def handler(event, _context=None):
    method, path = _http(event)
    path = path.rstrip("/") or "/"

    if method == "OPTIONS":
        return _resp(204, "")

    if method == "GET" and path == "/":
        return _resp(200, station_html(), "text/html; charset=utf-8")

    if method == "GET" and path == "/api/station":
        return _json(200, _snapshot())

    if method == "GET" and path == "/api/request":
        rid = (_query(event).get("id") or "").strip()
        request = store.get_request(rid) if rid else None
        if not request:
            return _json(404, {"error": "no such request"})
        return _json(200, request)

    if method == "POST" and path == "/api/request":
        return _take_request(event)

    return _json(404, {"error": "no such frequency"})


def _take_request(event: dict) -> dict:
    body = _body(event)
    word = (body.get("word") or "").strip()
    dedication = (body.get("dedication") or "").strip()
    live = bool(body.get("live"))

    if live and not _live_enabled():
        return _json(503, {"error": "the request line is closed; the board is still open"})

    try:
        if live:
            # Rationed before anything is written, so a rejected caller costs
            # one conditional-free counter update and nothing else.
            store.claim_live_slot(_listener(event))
        request = store.create_request(word, dedication, mode="live" if live else "board")
    except ValueError as exc:
        return _json(429 if live else 400, {"error": str(exc)})

    if not live:
        return _json(200, {"ok": True, "word": request["word"], "queued": True, "live": False})

    try:
        _wake_producer(request["id"])
    except Exception as exc:  # noqa: BLE001 — tell the caller, do not 500 at them
        store.update_request(
            request["id"], status="failed", error=f"{type(exc).__name__}: {exc}"[:200]
        )
        return _json(502, {"error": "could not reach the producer; your word is on the board"})

    return _json(
        200,
        {
            "ok": True,
            "id": request["id"],
            "word": request["word"],
            "dedication": request["dedication"],
            "live": True,
            "status": "accepted",
        },
    )


def _wake_producer(request_id: str) -> None:
    """Async invoke: the producer takes ~40-90s and this function has 15."""
    name = os.environ.get("BROADCAST_FUNCTION")
    if not name:
        raise RuntimeError("BROADCAST_FUNCTION is not set")

    import boto3

    boto3.client("lambda").invoke(
        FunctionName=name,
        InvocationType="Event",
        Payload=json.dumps({"trigger": "request", "request_id": request_id}).encode(),
    )


def _snapshot() -> dict:
    episodes = store.list_episodes(limit=12)
    state = store.get_state()
    return {
        "station": {
            "name": os.environ.get("STATION_NAME", "Nocturne FM"),
            "city": os.environ.get("CITY_NAME", "Karachi"),
            "episode": state.get("episode", 0),
            "producer_note": state.get("producer_note") or "",
            "schedule": os.environ.get("SCHEDULE_LABEL", "every 3 hours"),
            "next_broadcast": _next_broadcast(state.get("last_at")),
            "writer": state.get("last_writer") or "offline",
            "live_requests": _live_enabled(),
            "live_per_listener": store.PER_LISTENER_PER_HOUR,
        },
        "episodes": episodes,
        "requests": store.list_requests(limit=18),
    }


def _live_enabled() -> bool:
    return bool(os.environ.get("BROADCAST_FUNCTION")) and os.environ.get("LIVE_REQUESTS") != "0"


def _listener(event: dict) -> str:
    ctx = (event or {}).get("requestContext") or {}
    return str((ctx.get("http") or {}).get("sourceIp") or "unknown")


def _next_broadcast(last_at: str | None) -> str | None:
    minutes = int(os.environ.get("SCHEDULE_MINUTES", "180") or 180)
    if not last_at:
        return None
    try:
        last = dt.datetime.fromisoformat(last_at)
    except ValueError:
        return None
    return (last + dt.timedelta(minutes=minutes)).isoformat()


def _http(event: dict) -> tuple[str, str]:
    ctx = (event or {}).get("requestContext") or {}
    http = ctx.get("http") or {}
    method = (http.get("method") or event.get("httpMethod") or "GET").upper()
    path = http.get("path") or event.get("rawPath") or event.get("path") or "/"
    return method, path


def _query(event: dict) -> dict:
    return (event or {}).get("queryStringParameters") or {}


def _body(event: dict) -> dict:
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}


def _json(status: int, payload: dict) -> dict:
    return _resp(status, json.dumps(payload), "application/json")


def _resp(status: int, body: str, content_type: str = "text/plain") -> dict:
    return {
        "statusCode": status,
        "headers": {**CORS, "Content-Type": content_type, "Cache-Control": "no-store"},
        "body": body,
    }
