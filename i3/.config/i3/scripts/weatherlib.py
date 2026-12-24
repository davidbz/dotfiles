"""Weather for weather-status (the bar) and weather-popup.

The place is "latitude longitude" in ~/.config/weather-location (kept out of the
repo). Data comes from open-meteo.com, which needs no key, and is kept in
~/.cache/weather.json so the popup opens at once.
"""
import datetime as dt
import json
import os
import time
import urllib.request

EVERY, RETRY, STALE = 900, 60, 7200  # seconds
LOCATION = os.path.expanduser("~/.config/weather-location")
CACHE = os.path.expanduser("~/.cache/weather.json")
URL = ("https://api.open-meteo.com/v1/forecast?latitude={}&longitude={}"
       "&current=temperature_2m,apparent_temperature,relative_humidity_2m,"
       "wind_speed_10m,weather_code,is_day"
       "&hourly=temperature_2m,precipitation_probability,weather_code,is_day"
       "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
       "precipitation_probability_max,sunrise,sunset"
       "&timezone=auto&forecast_days=7")


def icon(code, day=True):
    if code is None:
        return ""
    if code <= 1:
        return "\U000F0599" if day else "\U000F0594"  # sun, moon
    if code == 2:
        return "\U000F0595" if day else "\U000F0F31"  # partly cloudy
    if code == 3:
        return "\U000F0590"  # cloudy
    if code in (45, 48):
        return "\U000F0591"  # fog
    if code >= 95:
        return "\U000F067E"  # thunderstorm
    if 71 <= code <= 77 or code in (85, 86):
        return "\U000F0598"  # snow
    if code in (65, 67, 82):
        return "\U000F0596"  # heavy rain
    return "\U000F0597"  # drizzle, rain


def describe(code):
    names = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy",
             45: "Fog", 48: "Fog", 65: "Heavy rain", 67: "Freezing rain",
             66: "Freezing rain", 80: "Showers", 81: "Showers", 82: "Heavy showers",
             85: "Snow showers", 86: "Snow showers"}
    if code is None:
        return ""
    if code in names:
        return names[code]
    if code >= 95:
        return "Thunderstorm"
    if 71 <= code <= 77:
        return "Snow"
    return "Drizzle" if code < 60 else "Rain"


def degrees(value):
    return "–" if value is None else f"{round(value)}°"


def location():
    try:
        with open(LOCATION) as f:
            lat, lon = map(float, f.read().split()[:2])
        return [lat, lon]
    except (OSError, ValueError):
        return None


def load():
    """The last reading for the current place, or None if missing or too old."""
    try:
        with open(CACHE) as f:
            saved = json.load(f)
        if saved["place"] == location() and time.time() - saved["time"] < STALE:
            return saved
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def check():
    """Fetch a new reading into the cache. True if it worked."""
    place = location()
    if not place:
        return False
    try:
        with urllib.request.urlopen(URL.format(*place), timeout=15) as r:
            data = json.load(r)
        if not all(k in data for k in ("current", "hourly", "daily")):
            return False
        tmp = f"{CACHE}.{os.getpid()}"
        with open(tmp, "w") as f:
            json.dump({"place": place, "time": time.time(), "data": data}, f)
        os.replace(tmp, CACHE)
        return True
    except (OSError, ValueError, TypeError):
        return False


def local_now(data):
    """The time at the place, without a zone, like the times in the data."""
    utc = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    return utc + dt.timedelta(seconds=data["utc_offset_seconds"])
