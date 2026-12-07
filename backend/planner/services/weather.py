"""
Hourly forecasts from Open-Meteo (free, no key) for many points at once.

One request covers up to CHUNK locations and only the hours we need
(departure hour .. departure + N hours), in mph and inches. Values are hourly
totals for rain/snowfall, i.e. inches per hour, matching the risk table.
"""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import requests
from django.conf import settings
from django.core.cache import cache

URL = "https://api.open-meteo.com/v1/forecast"
CHUNK = 120
FIELDS = ["wind_speed_10m", "wind_gusts_10m", "rain", "snowfall"]


class WeatherError(RuntimeError):
    pass


def _fetch_chunk(points, start_hour, end_hour):
    key = "wx:" + str(hash((tuple((round(a, 2), round(b, 2)) for a, b in points), start_hour, end_hour)))
    hit = cache.get(key)
    if hit is not None:
        return hit
    params = {
        "latitude": ",".join(f"{lat:.3f}" for lat, _ in points),
        "longitude": ",".join(f"{lon:.3f}" for _, lon in points),
        "hourly": ",".join(FIELDS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "UTC",
        "start_hour": start_hour,
        "end_hour": end_hour,
    }
    for attempt in range(3):
        try:
            r = requests.get(URL, params=params, timeout=settings.TRUCK["HTTP_TIMEOUT"])
            if r.status_code == 429 and attempt < 2:      # free tier per-minute limit: back off once or twice
                time.sleep(3 * (attempt + 1))
                continue
            r.raise_for_status()
            break
        except requests.RequestException as exc:
            if attempt == 2:
                raise WeatherError(f"Weather service error: {exc}") from exc
            time.sleep(1)
    data = r.json()
    if isinstance(data, dict):
        data = [data]
    out = []
    for loc in data:
        h = loc["hourly"]
        out.append({f: [v if v is not None else 0.0 for v in h[f]] for f in FIELDS} | {"time": h["time"]})
    cache.set(key, out, settings.TRUCK["WEATHER_CACHE_SECONDS"])
    return out


def hourly_forecasts(points, start_dt, hours):
    """
    points: [(lat, lon)], start_dt: aware UTC datetime (truncated to the hour by the caller),
    hours: how many hours to cover. Returns a list (one per point) of dicts with
    per-field lists indexed by hour offset from start_dt.
    """
    start_hour = start_dt.strftime("%Y-%m-%dT%H:00")
    end_hour = (start_dt + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:00")
    chunks = [points[i:i + CHUNK] for i in range(0, len(points), CHUNK)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        parts = list(pool.map(lambda c: _fetch_chunk(c, start_hour, end_hour), chunks))
    return [p for part in parts for p in part]
