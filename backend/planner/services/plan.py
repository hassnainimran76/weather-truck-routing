"""
Build the full trip analysis:

1. Geocode origin/destination.
2. Get three route options (OSRM, see routing.py).
3. Put a checkpoint every `interval` miles (10/25/50) on each route, plus the destination,
   with the ETA from the route's own per-segment durations and the departure time.
4. One batched Open-Meteo pull for every checkpoint and every heatmap cell, for the hours
   from departure to departure + max(48 h, trip length).
5. Classify each checkpoint at its ETA hour with the brief's risk + load rules.
6. Summarise each route (miles per risk level, mile-weighted average risk) and recommend:
   fewest No Travel miles, then fewest Severe miles, fewest High miles, lowest average risk,
   shortest time.
7. Heatmap: a grid along the trip corridor with a risk intensity per hour for 0-48 h.
"""
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from django.conf import settings

from .geo import interpolate, offset_point, simplify
from .geocoding import geocode
from .risk import LEVEL_NAMES, NO_TRAVEL, SEVERE, HIGH, classify
from .routing import fetch_routes
from .weather import hourly_forecasts

HEATMAP_HOURS = 48
MAX_DEPARTURE_DAYS = 5


class PlanError(ValueError):
    pass


CELL = 0.25   # degrees; forecast models are ~10-25 km, so nearby points share one forecast


def _key(lat, lon):
    return (round(lat / CELL) * CELL, round(lon / CELL) * CELL)


def _checkpoints(route, interval):
    total = route["cum_miles"][-1]
    marks = [i * interval for i in range(int(total // interval) + 1)]
    if total - marks[-1] > 0.5:
        marks.append(total)
    out = []
    for m in marks:
        (lat, lon), idx = interpolate(route["coords"], route["cum_miles"], m)
        # hours at this mile, interpolated within the segment
        c0, c1 = route["cum_miles"][idx], route["cum_miles"][min(idx + 1, len(route["cum_miles"]) - 1)]
        h0, h1 = route["cum_hours"][idx], route["cum_hours"][min(idx + 1, len(route["cum_hours"]) - 1)]
        t = 0 if c1 == c0 else (m - c0) / (c1 - c0)
        out.append({"mile": m, "lat": lat, "lon": lon, "hours": h0 + (h1 - h0) * t})
    return out


def _corridor_grid(routes, max_points=160):
    """Points along every route plus 30-mile offsets either side, de-duplicated on a ~0.25 deg grid."""
    longest = max(r["cum_miles"][-1] for r in routes)
    step = max(25.0, longest / 35)
    seen, pts = set(), []
    for r in routes:
        total = r["cum_miles"][-1]
        m = 0.0
        while m <= total:
            (lat, lon), idx = interpolate(r["coords"], r["cum_miles"], m)
            j = min(idx + 3, len(r["coords"]) - 1)
            dn = r["coords"][j][0] - r["coords"][idx][0]
            de = (r["coords"][j][1] - r["coords"][idx][1]) * math.cos(math.radians(lat))
            norm = math.hypot(dn, de) or 1.0
            pn, pe = -de / norm, dn / norm
            for side in (0, 30, -30):
                p = offset_point(lat, lon, pn * side, pe * side) if side else (lat, lon)
                cell = (round(p[0] * 4) / 4, round(p[1] * 4) / 4)
                if cell not in seen:
                    seen.add(cell)
                    pts.append(p)
            m += step
    if len(pts) > max_points:
        k = math.ceil(len(pts) / max_points)
        pts = pts[::k]
    return pts


def _intensity(wind, rain, snow):
    """0..1 heat value: share of the way to the No Travel threshold for the worst condition."""
    return round(min(1.0, max(wind / 55.0, rain / 1.0, snow / 3.0)), 3)


def build_plan(origin, destination, departure_iso, load_lb, interval):
    if interval not in (10, 25, 50):
        raise PlanError("interval must be 10, 25 or 50 miles.")
    if not 0 < load_lb <= 80_000:
        raise PlanError("Load weight must be between 1 and 80,000 lb.")
    try:
        departure = datetime.fromisoformat(departure_iso.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        raise PlanError("departure must be an ISO date-time, e.g. 2026-12-08T09:00:00-06:00.")
    if departure.tzinfo is None:
        raise PlanError("departure must include a timezone offset.")
    departure = departure.astimezone(timezone.utc).replace(microsecond=0)
    now = datetime.now(timezone.utc)
    if departure < now - timedelta(hours=2) or departure > now + timedelta(days=MAX_DEPARTURE_DAYS):
        raise PlanError(f"Departure must be between now and {MAX_DEPARTURE_DAYS} days ahead (forecast range).")

    with ThreadPoolExecutor(max_workers=2) as pool:
        start, finish = pool.map(geocode, [origin, destination])
    routes = fetch_routes(start, finish)

    start_hour = departure.replace(minute=0, second=0, microsecond=0)
    longest_h = max(r["cum_hours"][-1] for r in routes)
    window = max(HEATMAP_HOURS, math.ceil((departure - start_hour).total_seconds() / 3600 + longest_h) + 1)

    cps = [_checkpoints(r, interval) for r in routes]
    grid = _corridor_grid(routes)

    # one de-duplicated weather pull for checkpoints + heatmap cells
    uniq, index = [], {}
    for p in [(c["lat"], c["lon"]) for cl in cps for c in cl] + grid:
        k = _key(*p)
        if k not in index:
            index[k] = len(uniq)
            uniq.append(k)          # query the cell centre, shared by every point in the cell
    wx = hourly_forecasts(uniq, start_hour, window)

    out_routes = []
    for n, (route, checkpoints) in enumerate(zip(routes, cps)):
        for c in checkpoints:
            eta = (departure + timedelta(hours=c["hours"])).replace(microsecond=0)
            h = int(round((eta - start_hour).total_seconds() / 3600))
            f = wx[index[_key(c["lat"], c["lon"])]]
            h = max(0, min(h, len(f["wind_speed_10m"]) - 1))
            wind, gust = f["wind_speed_10m"][h], f["wind_gusts_10m"][h]
            rain, snow = f["rain"][h], f["snowfall"][h]
            level, driver = classify(wind, rain, snow, load_lb)
            c.update({"eta": eta.isoformat().replace("+00:00", "Z"), "wind_mph": round(wind, 1),
                      "gust_mph": round(gust, 1), "rain_in_hr": round(rain, 3), "snow_in_hr": round(snow, 2),
                      "level": level, "risk": LEVEL_NAMES[level], "driver": driver})

        miles_by_level = [0.0] * 5
        weighted = 0.0
        for a, b in zip(checkpoints, checkpoints[1:]):
            seg = b["mile"] - a["mile"]
            lvl = max(a["level"], b["level"])     # conservative: a segment is as bad as its worse end
            miles_by_level[lvl] += seg
            weighted += lvl * seg
        total = checkpoints[-1]["mile"] or 1.0
        out_routes.append({
            "id": n,
            "distance_miles": round(route["miles"], 1),
            "duration_hours": round(route["cum_hours"][-1], 2),
            "arrival": (departure + timedelta(hours=route["cum_hours"][-1])).replace(microsecond=0)
                       .isoformat().replace("+00:00", "Z"),
            "miles_by_risk": {LEVEL_NAMES[i]: round(m, 1) for i, m in enumerate(miles_by_level)},
            "average_risk": round(weighted / total, 3),
            "worst_risk": LEVEL_NAMES[max(c["level"] for c in checkpoints)],
            "checkpoints": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in c.items()}
                            for c in checkpoints],
            "geometry": [[round(lon, 5), round(lat, 5)] for lat, lon in simplify(route["coords"])],
        })

    def rank(r):
        m = r["miles_by_risk"]
        return (m["No Travel"], m["Severe"], m["High"], r["average_risk"], r["duration_hours"])

    ordered = sorted(out_routes, key=rank)
    best = ordered[0]
    for r in out_routes:
        r["recommended"] = r is best
        r["rank"] = ordered.index(r) + 1

    reason = _reason(best, ordered)

    heat_hours = HEATMAP_HOURS + 1
    heat = {
        "start": start_hour.isoformat().replace("+00:00", "Z"),
        "points": [[round(lat, 3), round(lon, 3)] for lat, lon in grid],
        "intensity": [],     # [hour][point] 0..1
        "level": [],         # [hour][point] 0..4 (load rules applied)
    }
    grid_wx = [wx[index[_key(*p)]] for p in grid]
    for h in range(heat_hours):
        row_i, row_l = [], []
        for f in grid_wx:
            hh = min(h, len(f["wind_speed_10m"]) - 1)
            w, rn, sn = f["wind_speed_10m"][hh], f["rain"][hh], f["snowfall"][hh]
            row_i.append(_intensity(w, rn, sn))
            row_l.append(classify(w, rn, sn, load_lb)[0])
        heat["intensity"].append(row_i)
        heat["level"].append(row_l)

    return {
        "origin": start,
        "destination": finish,
        "departure": departure.isoformat().replace("+00:00", "Z"),
        "load_lb": load_lb,
        "interval_miles": interval,
        "routes": out_routes,
        "recommended_route": best["id"],
        "recommendation_reason": reason,
        "heatmap": heat,
        "risk_levels": LEVEL_NAMES,
        "notes": [
            "Weather: Open-Meteo hourly forecast at each checkpoint's ETA hour (wind 10 m, rain and snowfall per hour).",
            f"Truck travel time = OSRM driving time x {settings.TRUCK['DURATION_FACTOR']}.",
            "A segment between two checkpoints is counted at the worse of its two checkpoint levels.",
        ],
    }


def _reason(best, ordered):
    if len(ordered) == 1:
        return "Only one route was found."
    other = ordered[1]
    b, o = best["miles_by_risk"], other["miles_by_risk"]
    for label in ("No Travel", "Severe", "High"):
        if b[label] < o[label]:
            return f"Fewest {label} miles ({b[label]:g} vs {o[label]:g} on the next best route)."
    if best["average_risk"] < other["average_risk"]:
        return (f"Same Severe/High exposure; lower average risk "
                f"({best['average_risk']:.2f} vs {other['average_risk']:.2f}).")
    return (f"Risk is equal across options, so the fastest route wins "
            f"({best['duration_hours']:.1f} h vs {other['duration_hours']:.1f} h).")
