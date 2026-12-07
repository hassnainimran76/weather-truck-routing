"""Place name -> coordinates with the free Open-Meteo geocoding API (no key)."""
import re

import requests
from django.conf import settings
from django.core.cache import cache

URL = "https://geocoding-api.open-meteo.com/v1/search"
LATLON = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")

STATES = {
    "AL": "Alabama", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida",
    "GA": "Georgia", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}


class GeocodeError(ValueError):
    pass


def geocode(text):
    text = (text or "").strip()
    if not text:
        raise GeocodeError("Location is empty.")
    m = LATLON.match(text)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        return {"label": f"{lat:.4f}, {lon:.4f}", "lat": lat, "lon": lon}

    key = "geo:" + re.sub(r"[^a-z0-9]+", "_", text.lower())
    hit = cache.get(key)
    if hit:
        return hit

    name, state = text, None
    if "," in text:
        name, st = [p.strip() for p in text.rsplit(",", 1)]
        state = STATES.get(st.upper()) or next((v for v in STATES.values() if v.lower() == st.lower()), None)

    try:
        resp = requests.get(URL, params={"name": name, "count": 10, "countryCode": "US", "language": "en"},
                            timeout=settings.TRUCK["HTTP_TIMEOUT"])
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise GeocodeError(f"Geocoding service error: {exc}") from exc

    results = resp.json().get("results") or []
    if state:
        results = [r for r in results if r.get("admin1") == state]
    if not results:
        raise GeocodeError(f"Could not find '{text}' in the USA. Try 'City, ST'.")
    best = max(results, key=lambda r: r.get("population") or 0)
    abbr = next((k for k, v in STATES.items() if v == best.get("admin1")), best.get("admin1", ""))
    loc = {"label": f"{best['name']}, {abbr}", "lat": best["latitude"], "lon": best["longitude"]}
    cache.set(key, loc, 24 * 3600)
    return loc
