"""Open-Meteo has no API key. Weather becomes the day's climate ink."""

from __future__ import annotations

import json
import os
import urllib.request

KIND = {
    0: "clear",
    1: "clear",
    2: "clouds",
    3: "clouds",
    45: "fog",
    48: "fog",
    51: "rain",
    53: "rain",
    55: "rain",
    61: "rain",
    63: "rain",
    65: "rain",
    71: "snow",
    73: "snow",
    75: "snow",
    80: "rain",
    81: "rain",
    82: "storm",
    95: "storm",
    96: "storm",
    99: "storm",
}

SUMMARY = {
    "clear": "clear sky",
    "clouds": "clouded over",
    "rain": "rain on the plate",
    "storm": "thunder at the margin",
    "fog": "a white fog",
    "snow": "snow in the rigging",
}


def fetch_weather() -> dict:
    lat = os.environ.get("CITY_LAT", "24.8607")
    lon = os.environ.get("CITY_LON", "67.0011")
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}&current=temperature_2m,weather_code,wind_speed_10m"
    )
    try:
        with urllib.request.urlopen(url, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cur = data.get("current") or {}
        code = int(cur.get("weather_code") or 0)
        kind = KIND.get(code, "clouds")
        return {
            "kind": kind,
            "summary": SUMMARY[kind],
            "temp_c": round(float(cur.get("temperature_2m") or 0), 1),
            "wind_kmh": round(float(cur.get("wind_speed_10m") or 0), 1),
            "code": code,
        }
    except Exception:  # noqa: BLE001
        return {
            "kind": "clouds",
            "summary": "unobserved weather (fallback)",
            "temp_c": None,
            "wind_kmh": None,
            "code": None,
        }
