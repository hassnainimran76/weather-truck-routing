"""Geometry helpers. Distances in statute miles."""
import math

R_MILES = 3958.8


def haversine(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_MILES * math.asin(min(1.0, math.sqrt(a)))


def offset_point(lat, lon, north_miles, east_miles):
    dlat = north_miles / 69.0
    dlon = east_miles / (69.0 * max(0.2, math.cos(math.radians(lat))))
    return lat + dlat, lon + dlon


def interpolate(coords, cum, target):
    """Point at distance `target` along a polyline with cumulative distances `cum`."""
    if target <= 0:
        return coords[0], 0
    if target >= cum[-1]:
        return coords[-1], len(coords) - 1
    lo, hi = 0, len(cum) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if cum[mid] < target:
            lo = mid
        else:
            hi = mid
    seg = cum[hi] - cum[lo] or 1e-9
    t = (target - cum[lo]) / seg
    (a_lat, a_lon), (b_lat, b_lon) = coords[lo], coords[hi]
    return (a_lat + (b_lat - a_lat) * t, a_lon + (b_lon - a_lon) * t), lo


def simplify(coords, max_points=900):
    if len(coords) <= max_points:
        return list(coords)
    k = math.ceil(len(coords) / max_points)
    out = coords[::k]
    if out[-1] != coords[-1]:
        out.append(coords[-1])
    return out
