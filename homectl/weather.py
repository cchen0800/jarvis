"""The forecast, as something to look at rather than something to listen to.

Chris asked for this in one sentence: "if I ask him to show the weather, I
want him to pull up a forecast, not just tell me." A week of weather read
aloud is the wall of speech `CLAUDE.md` warns about, and it is the exact thing
a screen is for. So this returns rows, and the room draws them.

Open-Meteo, because it needs no API key and no account. One less secret to
keep off a public URL, and one less thing to expire at 2am.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

from . import config

# West LA, 90025. In the env because the man moves house: he moved here on
# 2026-08-01 and a hard-coded latitude would have quietly reported Beverly
# Grove's weather ever since.
LAT = float(config.ENV.get("WEATHER_LAT", "34.045"))
LON = float(config.ENV.get("WEATHER_LON", "-118.445"))
PLACE = config.ENV.get("WEATHER_PLACE", "West LA")
TZ = config.ENV.get("WEATHER_TZ", "America/Los_Angeles")

CACHE = config.APP_DIR / "var" / "weather.json"
# The forecast does not change faster than this, and a screen that redraws
# every time somebody glances at it costs a request for nothing.
FRESH_S = 900.0
TIMEOUT_S = 8.0
# Every fetch asks for the whole week and a caller is handed the days it
# asked for. The file on disk is shared: when the home screen asked for one
# day and that was what was kept, the TV's forecast panel got one day too.
WEEK = 7

# Open-Meteo's WMO codes, in the words a person uses. Grouped on purpose:
# "light drizzle" and "dense drizzle" are both "drizzle" to somebody deciding
# whether to take a board out.
_SKY = {
    0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast",
    45: "fog", 48: "fog",
    51: "drizzle", 53: "drizzle", 55: "drizzle",
    56: "freezing drizzle", 57: "freezing drizzle",
    61: "light rain", 63: "rain", 65: "heavy rain",
    66: "freezing rain", 67: "freezing rain",
    71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains",
    80: "showers", 81: "showers", 82: "heavy showers",
    85: "snow showers", 86: "snow showers",
    95: "thunderstorms", 96: "thunderstorms", 99: "thunderstorms",
}


def sky(code) -> str:
    try:
        return _SKY.get(int(code), "unsettled")
    except (TypeError, ValueError):
        return "unsettled"


def _fetch(days: int) -> dict:
    query = urllib.parse.urlencode({
        "latitude": LAT, "longitude": LON, "timezone": TZ,
        "current": "temperature_2m,weather_code,wind_speed_10m",
        "hourly": "temperature_2m,weather_code,precipitation_probability",
        "daily": ("weather_code,temperature_2m_max,temperature_2m_min,"
                  "precipitation_probability_max"),
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        "forecast_days": max(1, min(int(days), WEEK)),
    })
    url = f"https://api.open-meteo.com/v1/forecast?{query}"
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as r:
        return json.loads(r.read())


def forecast(days: int = 5, force: bool = False) -> dict:
    """Now and the next few days. Falls back to the last good answer.

    A stale forecast is worth far more than an error card: yesterday's high is
    approximately today's high, and "the internet was slow" is not weather.
    The age rides along so nothing downstream has to pretend it is fresh.
    """
    want = max(1, min(int(days), WEEK))
    cut = lambda data: {**data, "days": (data.get("days") or [])[:want]}
    cached = {}
    try:
        cached = json.loads(CACHE.read_text())
    except Exception:
        cached = {}
    age = time.time() - float(cached.get("at") or 0)
    # A file kept by older code may hold fewer days than this caller wants.
    enough = len(cached.get("days") or []) >= want
    if enough and age < FRESH_S and not force:
        return {**cut(cached), "age_s": round(age), "fresh": True}
    try:
        raw = _fetch(WEEK)
    except Exception as e:
        if cached.get("days"):
            return {**cut(cached), "age_s": round(age), "fresh": False,
                    "why": f"{type(e).__name__}: {e}"}
        return {"ok": False, "why": f"could not reach the forecast: {e}",
                "days": []}

    cur = raw.get("current") or {}
    daily = raw.get("daily") or {}
    dates = daily.get("time") or []
    out = {
        "ok": True, "at": time.time(), "place": PLACE,
        "now": {"temp": round(float(cur.get("temperature_2m", 0))),
                "sky": sky(cur.get("weather_code")),
                "wind": round(float(cur.get("wind_speed_10m", 0)))},
        "days": [], "hours": [],
    }
    # The next twelve hours, starting from the one we are in. A page can show
    # a shape over the day; a card deck and a spoken sentence cannot, and this
    # is the difference Chris asked for.
    hourly = raw.get("hourly") or {}
    stamps = hourly.get("time") or []
    now_hour = time.strftime("%Y-%m-%dT%H:00", time.localtime())
    start = next((i for i, t in enumerate(stamps) if t >= now_hour), 0)
    for i in range(start, min(start + 12, len(stamps))):
        out["hours"].append({
            "at": stamps[i],
            "temp": round(float(hourly["temperature_2m"][i])),
            "sky": sky(hourly["weather_code"][i]),
            "rain": int((hourly.get("precipitation_probability")
                         or [0] * len(stamps))[i] or 0),
        })

    for i, day in enumerate(dates):
        out["days"].append({
            "date": day,
            "high": round(float(daily["temperature_2m_max"][i])),
            "low": round(float(daily["temperature_2m_min"][i])),
            "sky": sky(daily["weather_code"][i]),
            "rain": int(daily.get("precipitation_probability_max",
                                  [0] * len(dates))[i] or 0),
        })
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(out))
    except Exception:
        pass
    return {**cut(out), "age_s": 0, "fresh": True}


def spoken(data: dict | None = None) -> str:
    """One sentence, because the rest of it is on the screen.

    This is the half Chris was complaining about. A week of weather read out
    is forty words nobody can hold; the screen holds it for him, so the voice
    says the one thing he asked and stops.
    """
    data = data or forecast()
    if not data.get("days"):
        return "I cannot get the forecast right now."
    now, first = data.get("now") or {}, data["days"][0]
    lead = (f"{now['temp']}, {now['sky']}" if now
            else f"{first['high']} and {first['sky']}")
    out = f"{lead}, high of {first['high']}."
    if first.get("rain", 0) >= 30:
        out += f" {first['rain']} percent chance of rain."
    return out
