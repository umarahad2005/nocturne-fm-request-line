"""DynamoDB: the station's memory.

Four record types share one table. STATE is the station itself — what episode we
are on and what the producer told itself to fix next time. EPISODE is the
archive. REQUEST is the board listeners pin words to. THROTTLE is the doorman on
the request line.

August's rule was that nothing here could start a broadcast. That rule now has
exactly one door in it: a request marked `live` may wake the producer for a
*dedication* — a short, separate piece. The scheduled show is untouched by this
and still owns the hour.

Falls back to an in-memory store when TABLE_NAME is unset so the whole station
can be rehearsed on a laptop with no AWS resources at all.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
import uuid
from decimal import Decimal

try:
    import boto3
    from boto3.dynamodb.conditions import Key
except ImportError:  # local without AWS
    boto3 = None
    Key = None

STATE_PK, STATE_SK = "STATION", "STATE"
EPISODE_PK = "EPISODE"
REQUEST_PK = "REQUEST"
THROTTLE_PK = "THROTTLE"

# The request line is a public endpoint that spends money and CPU every time it
# is pressed, so it is rationed twice: per listener, and across the whole station.
PER_LISTENER_PER_HOUR = int(os.environ.get("LIVE_PER_LISTENER", "3") or 3)
PER_STATION_PER_HOUR = int(os.environ.get("LIVE_PER_STATION", "40") or 40)

_MEM: dict = {"STATE": None, "EPISODES": [], "REQUESTS": {}, "SEQ": 0, "THROTTLE": {}}


def _table():
    name = os.environ.get("TABLE_NAME")
    if not name or boto3 is None:
        return None
    return boto3.resource("dynamodb").Table(name)


# ---------------------------------------------------------------- station state


def get_state() -> dict:
    table = _table()
    if table is None:
        return dict(_MEM["STATE"] or _blank_state())
    item = table.get_item(Key={"pk": STATE_PK, "sk": STATE_SK}).get("Item")
    if not item:
        return _blank_state()
    state = _from_ddb(item.get("doc") or {}) or _blank_state()
    state["episode"] = int(item.get("seq") or state.get("episode") or 0)
    return state


def next_episode_number() -> int:
    """Allocate the episode number atomically.

    Written defensively in August, when only EventBridge could call it and any
    overlap was theoretical. The request line made it load-bearing: a listener
    can now press the button while the scheduled producer is already mid-render,
    and two concurrent runs must not both publish episode seven.
    """
    table = _table()
    if table is None:
        _MEM["SEQ"] = int(_MEM.get("SEQ", 0)) + 1
        return _MEM["SEQ"]
    resp = table.update_item(
        Key={"pk": STATE_PK, "sk": STATE_SK},
        UpdateExpression="ADD seq :one",
        ExpressionAttributeValues={":one": 1},
        ReturnValues="UPDATED_NEW",
    )
    return int(resp["Attributes"]["seq"])


def put_state(state: dict) -> None:
    table = _table()
    if table is None:
        _MEM["STATE"] = state
        return
    # SET rather than PutItem, so the atomic `seq` counter survives the write.
    table.update_item(
        Key={"pk": STATE_PK, "sk": STATE_SK},
        UpdateExpression="SET doc = :doc",
        ExpressionAttributeValues={":doc": _ddb(state)},
    )


# --------------------------------------------------------------------- episodes


def put_episode(episode: dict) -> None:
    table = _table()
    if table is None:
        _MEM["EPISODES"].insert(0, episode)
        _MEM["EPISODES"] = _MEM["EPISODES"][:40]
        return
    table.put_item(
        Item={
            "pk": EPISODE_PK,
            "sk": f"{episode['at']}#{uuid.uuid4().hex[:6]}",
            "doc": _ddb(episode),
        }
    )


def list_episodes(limit: int = 12) -> list[dict]:
    table = _table()
    if table is None:
        return _MEM["EPISODES"][:limit]
    resp = table.query(
        KeyConditionExpression=Key("pk").eq(EPISODE_PK),
        ScanIndexForward=False,
        Limit=limit,
    )
    return [_from_ddb(i.get("doc") or {}) for i in resp.get("Items", [])]


# --------------------------------------------------------------------- requests


def create_request(word: str, dedication: str = "", mode: str = "board") -> dict:
    """Pin a word. `board` waits for the schedule; `live` may wake the producer."""
    cleaned = clean_word(word)
    if not cleaned:
        raise ValueError("one word please — letters only, 3 to 24 characters")
    mode = "live" if mode == "live" else "board"
    now = int(time.time())
    rid = f"{now}#{uuid.uuid4().hex[:8]}"
    item = {
        "id": rid,
        "word": cleaned,
        "dedication": clean_line(dedication),
        "mode": mode,
        "status": "accepted" if mode == "live" else "queued",
        # A live request answers itself, so the scheduled show must skip it.
        "used": mode == "live",
        "at": _now(),
    }

    table = _table()
    if table is None:
        _MEM["REQUESTS"][rid] = dict(item)
        return item

    table.put_item(
        Item={
            "pk": REQUEST_PK,
            "sk": rid,
            **{k: v for k, v in item.items() if k != "id" and v != ""},
            "ttl": now + 60 * 60 * 24 * 30,
        }
    )
    return item


def get_request(rid: str) -> dict | None:
    table = _table()
    if table is None:
        row = _MEM["REQUESTS"].get(rid)
        return dict(row) if row else None
    item = table.get_item(Key={"pk": REQUEST_PK, "sk": rid}).get("Item")
    if not item:
        return None
    out = _from_ddb({k: v for k, v in item.items() if k not in ("pk", "sk", "ttl")})
    out["id"] = rid
    return out


def update_request(rid: str, **fields) -> None:
    """Move a live request along its status track so the page can narrate it."""
    fields = {k: v for k, v in fields.items() if v is not None}
    if not fields:
        return
    table = _table()
    if table is None:
        _MEM["REQUESTS"].setdefault(rid, {}).update(fields)
        return
    names = {f"#f{i}": k for i, k in enumerate(fields)}
    values = {f":v{i}": _ddb(v) for i, v in enumerate(fields.values())}
    expr = "SET " + ", ".join(f"{n} = {v}" for n, v in zip(names, values))
    table.update_item(
        Key={"pk": REQUEST_PK, "sk": rid},
        UpdateExpression=expr,
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )


def list_requests(limit: int = 24) -> list[dict]:
    table = _table()
    if table is None:
        rows = sorted(_MEM["REQUESTS"].values(), key=lambda r: r["at"], reverse=True)
        return rows[:limit]
    resp = table.query(
        KeyConditionExpression=Key("pk").eq(REQUEST_PK),
        ScanIndexForward=False,
        Limit=limit,
    )
    return [
        {
            "word": i.get("word"),
            "used": bool(i.get("used")),
            "mode": i.get("mode") or "board",
            "status": i.get("status") or ("used" if i.get("used") else "queued"),
            "dedication": i.get("dedication") or "",
            "episode": int(i["episode"]) if i.get("episode") is not None else None,
            "at": i.get("at"),
        }
        for i in resp.get("Items", [])
    ]


def take_request() -> str | None:
    """Claim the oldest unread *board* request. Live ones answer themselves."""
    table = _table()
    if table is None:
        for row in sorted(_MEM["REQUESTS"].values(), key=lambda r: r["at"]):
            if not row.get("used") and row.get("mode") != "live":
                row["used"] = True
                row["status"] = "on-air"
                return row["word"]
        return None

    resp = table.query(
        KeyConditionExpression=Key("pk").eq(REQUEST_PK),
        ScanIndexForward=True,
        Limit=40,
    )
    for item in resp.get("Items", []):
        if item.get("used") or item.get("mode") == "live":
            continue
        table.update_item(
            Key={"pk": item["pk"], "sk": item["sk"]},
            UpdateExpression="SET used = :t, #s = :s",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":t": True, ":s": "on-air"},
        )
        return item.get("word")
    return None


# --------------------------------------------------------------------- throttle


def claim_live_slot(listener: str) -> None:
    """Ration the request line. Raises ValueError when the line is busy.

    Two counters, both bucketed by the hour and both self-deleting via TTL: one
    for this listener, one for the whole station. The station-wide cap is the
    one that matters — it is what stops a public button running up a bill.
    """
    hour = int(time.time()) // 3600
    for key, cap, message in (
        (
            f"LISTENER#{listener}#{hour}",
            PER_LISTENER_PER_HOUR,
            f"the line is yours again next hour — {PER_LISTENER_PER_HOUR} dedications per listener per hour",
        ),
        (
            f"STATION#{hour}",
            PER_STATION_PER_HOUR,
            "the request line is busy this hour. Pin your word to the board instead and the next scheduled show will take it.",
        ),
    ):
        if _bump(key) > cap:
            raise ValueError(message)


def _bump(key: str) -> int:
    table = _table()
    if table is None:
        _MEM["THROTTLE"][key] = _MEM["THROTTLE"].get(key, 0) + 1
        return _MEM["THROTTLE"][key]
    resp = table.update_item(
        Key={"pk": THROTTLE_PK, "sk": key},
        UpdateExpression="SET #ttl = :exp ADD n :one",
        ExpressionAttributeNames={"#ttl": "ttl"},
        ExpressionAttributeValues={":one": 1, ":exp": int(time.time()) + 7200},
        ReturnValues="UPDATED_NEW",
    )
    return int(resp["Attributes"]["n"])


# ----------------------------------------------------------------------- helpers


def clean_word(word: str) -> str:
    token = re.sub(r"[^A-Za-z\-]", "", (word or "").strip())
    return token.lower() if 3 <= len(token) <= 24 else ""


def clean_line(text: str, limit: int = 120) -> str:
    """A dedication is read aloud by Polly, so it is text, never markup."""
    line = re.sub(r"\s+", " ", (text or "").strip())
    line = re.sub(r"[<>&\"\\{}\[\]|`]", "", line)
    return line[:limit]


def _blank_state() -> dict:
    return {"episode": 0, "producer_note": "", "recent_titles": [], "form_index": 0}


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _ddb(value):
    return _drop_none(json.loads(json.dumps(value), parse_float=Decimal))


def _drop_none(value):
    if isinstance(value, dict):
        return {k: _drop_none(v) for k, v in value.items() if v is not None and v != ""}
    if isinstance(value, list):
        return [_drop_none(v) for v in value if v is not None]
    return value


def _from_ddb(value):
    return json.loads(json.dumps(value, cls=_NumberEncoder))


class _NumberEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return int(o) if o % 1 == 0 else float(o)
        return super().default(o)
