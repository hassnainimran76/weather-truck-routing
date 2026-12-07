"""
Three route options from the free public OSRM server.

OSRM's `alternatives` usually returns 1-2 routes. When it returns fewer than three,
extra candidates are requested through a via point placed to the left and right of
the trip's midpoint; candidates that mostly overlap an existing route are dropped.
Each route keeps per-point cumulative miles and hours (OSRM's per-segment
annotations), so a checkpoint's ETA comes from the actual road speeds.
"""
import math
from concurrent.futures import ThreadPoolExecutor

import requests
from django.conf import settings

from .geo import haversine, interpolate

METERS_PER_MILE = 1609.344


class RoutingError(RuntimeError):
    pass


def _osrm(points, alternatives):
    cfg = settings.TRUCK
    path = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in points)
    params = {"overview": "full", "geometries": "geojson", "annotations": "distance,duration",
              "alternatives": str(alternatives).lower() if isinstance(alternatives, bool) else str(alternatives)}
    try:
        r = requests.get(f"{cfg['OSRM_URL'].rstrip('/')}/route/v1/driving/{path}", params=params,
                         timeout=cfg["HTTP_TIMEOUT"])
    except requests.RequestException as exc:
        raise RoutingError(f"Routing service unreachable: {exc}") from exc
    if r.status_code != 200:
        raise RoutingError(f"Routing service returned HTTP {r.status_code}.")
    data = r.json()
    if data.get("code") != "Ok":
        raise RoutingError(f"No route found ({data.get('code')}).")
    return [_to_route(rt) for rt in data["routes"]]


def _to_route(rt):
    factor = settings.TRUCK["DURATION_FACTOR"]
    coords = [(lat, lon) for lon, lat in rt["geometry"]["coordinates"]]
    miles, hours = [0.0], [0.0]
    for leg in rt["legs"]:
        ann = leg["annotation"]
        for d, t in zip(ann["distance"], ann["duration"]):
            miles.append(miles[-1] + d / METERS_PER_MILE)
            hours.append(hours[-1] + t * factor / 3600.0)
    # via-point routes repeat the via coordinate between legs; keep arrays aligned
    n = min(len(coords), len(miles))
    return {"coords": coords[:n], "cum_miles": miles[:n], "cum_hours": hours[:n],
            "miles": rt["distance"] / METERS_PER_MILE,
            "hours": rt["duration"] * factor / 3600.0}


def _overlap(a, b, step=20.0, tol=3.0):
    """Share of route a's sample points that lie within `tol` miles of route b."""
    samples = [interpolate(a["coords"], a["cum_miles"], m)[0]
               for m in [i * step for i in range(int(a["cum_miles"][-1] // step) + 1)]]
    pts = b["coords"][:: max(1, len(b["coords"]) // 2000)]
    near = 0
    for lat, lon in samples:
        if min(haversine(lat, lon, p[0], p[1]) for p in pts) <= tol:
            near += 1
    return near / max(1, len(samples))


def _via_points(start, finish, base, share=0.15):
    """Two via points: either side of the base route's midpoint, `share` of the trip length away."""
    mid, idx = interpolate(base["coords"], base["cum_miles"], base["cum_miles"][-1] / 2)
    j = min(idx + 5, len(base["coords"]) - 1)
    dlat = base["coords"][j][0] - base["coords"][idx][0]
    dlon = (base["coords"][j][1] - base["coords"][idx][1]) * math.cos(math.radians(mid[0]))
    norm = math.hypot(dlat, dlon) or 1.0
    # perpendicular unit vector (north, east)
    pn, pe = -dlon / norm, dlat / norm
    dist = max(25.0, min(200.0, share * base["miles"]))
    out = []
    for sign in (1, -1):
        lat = mid[0] + sign * pn * dist / 69.0
        lon = mid[1] + sign * pe * dist / (69.0 * max(0.2, math.cos(math.radians(mid[0]))))
        out.append((lat, lon))
    return out


def fetch_routes(start, finish, want=3):
    s, f = (start["lat"], start["lon"]), (finish["lat"], finish["lon"])
    routes = _osrm([s, f], alternatives=3)
    for share in (0.15, 0.30, 0.50):     # widen the detour if the first try found nothing new
        if len(routes) >= want:
            break
        vias = _via_points(s, f, routes[0], share)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda v: _safe_osrm([s, v, f]), vias))
        candidates = sorted((r for res in results for r in res), key=lambda r: r["hours"])
        for cand in candidates:
            if len(routes) >= want:
                break
            if cand["hours"] > routes[0]["hours"] * 2.0:
                continue  # an absurd detour is not a real option
            if all(_overlap(cand, r) < 0.90 for r in routes):
                routes.append(cand)
    routes.sort(key=lambda r: r["hours"])
    return routes[:want]


def _safe_osrm(points):
    try:
        return _osrm(points, alternatives=False)
    except RoutingError:
        return []
