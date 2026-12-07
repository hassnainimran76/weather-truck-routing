from datetime import datetime, timedelta, timezone
from unittest import mock

from django.test import SimpleTestCase

from .services import risk
from .services.plan import build_plan, PlanError


class RiskRuleTests(SimpleTestCase):
    def test_wind_bands(self):
        cases = [(10, 0), (24.9, 0), (25, 1), (34, 1), (35, 2), (44, 2), (45, 3), (54, 3), (55, 4)]
        for mph, lvl in cases:
            self.assertEqual(risk.wind_level(mph), lvl, mph)

    def test_rain_bands(self):
        cases = [(0.05, 0), (0.10, 1), (0.25, 2), (0.50, 3), (1.00, 3), (1.01, 4)]
        for v, lvl in cases:
            self.assertEqual(risk.rain_level(v), lvl, v)

    def test_snow_bands(self):
        cases = [(0.4, 0), (0.5, 1), (1.0, 2), (2.0, 3), (3.0, 3), (3.1, 4)]
        for v, lvl in cases:
            self.assertEqual(risk.snow_level(v), lvl, v)

    def test_load_rules(self):
        self.assertEqual(risk.load_adjusted_wind_level(56, 1000), risk.NO_TRAVEL)        # >=55 any load
        self.assertEqual(risk.load_adjusted_wind_level(50, 30_000), risk.SEVERE)         # not over 30k
        self.assertEqual(risk.load_adjusted_wind_level(50, 30_001), risk.NO_TRAVEL)      # 45-54 + >30k
        self.assertEqual(risk.load_adjusted_wind_level(40, 40_000), risk.HIGH)           # not over 40k
        self.assertEqual(risk.load_adjusted_wind_level(40, 40_001), risk.SEVERE)         # 35-44 + >40k

    def test_classify_takes_worst_condition(self):
        level, driver = risk.classify(wind_mph=12, rain_in_hr=0.3, snow_in_hr=0.6, load_lb=20_000)
        self.assertEqual((level, driver), (risk.HIGH, "rain"))
        self.assertEqual(risk.classify(5, 0, 0, 20_000), (risk.LOW, None))


def straight_route(lat, lon0, lon1, hours, n=200):
    """A route along one latitude, ~52 miles per degree of longitude at lat 40."""
    from .services.geo import haversine
    coords = [(lat, lon0 + (lon1 - lon0) * i / (n - 1)) for i in range(n)]
    miles = [0.0]
    for a, b in zip(coords, coords[1:]):
        miles.append(miles[-1] + haversine(a[0], a[1], b[0], b[1]))
    return {"coords": coords, "cum_miles": miles, "cum_hours": [hours * m / miles[-1] for m in miles],
            "miles": miles[-1], "hours": hours}


def fake_weather(windy_lat):
    """Calm everywhere except a band of 50 mph wind on routes at `windy_lat`."""
    def fetch(points, start_dt, hours):
        out = []
        for lat, _ in points:
            wind = 50.0 if abs(lat - windy_lat) < 0.2 else 10.0
            out.append({"wind_speed_10m": [wind] * (hours + 1), "wind_gusts_10m": [wind + 8] * (hours + 1),
                        "rain": [0.0] * (hours + 1), "snowfall": [0.0] * (hours + 1)})
        return out
    return fetch


class PlanTests(SimpleTestCase):
    def setUp(self):
        self.dep = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        self.geo = mock.patch("planner.services.plan.geocode",
                              side_effect=[{"label": "A", "lat": 40.0, "lon": -100.0},
                                           {"label": "B", "lat": 40.0, "lon": -95.0}])
        self.geo.start()
        self.addCleanup(self.geo.stop)

    def _plan(self, routes, windy_lat, load=35_000, interval=25):
        with mock.patch("planner.services.plan.fetch_routes", return_value=routes), \
             mock.patch("planner.services.plan.hourly_forecasts", side_effect=fake_weather(windy_lat)):
            return build_plan("A", "B", self.dep, load, interval)

    def test_recommends_route_avoiding_severe_wind_even_if_slower(self):
        fast_windy = straight_route(40.0, -100, -95, hours=5)
        slow_calm = straight_route(41.0, -100, -95, hours=7)
        plan = self._plan([fast_windy, slow_calm], windy_lat=40.0, load=25_000)
        self.assertEqual(plan["recommended_route"], 1)
        windy = plan["routes"][0]
        self.assertGreater(windy["miles_by_risk"]["Severe"], 0)
        self.assertIn("Severe", plan["recommendation_reason"])

    def test_heavy_load_turns_severe_wind_into_no_travel(self):
        plan = self._plan([straight_route(40.0, -100, -95, hours=5)], windy_lat=40.0, load=36_000)
        r = plan["routes"][0]
        self.assertGreater(r["miles_by_risk"]["No Travel"], 0)
        self.assertEqual(r["worst_risk"], "No Travel")

    def test_fastest_wins_when_risk_is_equal(self):
        plan = self._plan([straight_route(41.0, -100, -95, hours=7), straight_route(41.0, -100, -95, hours=6)],
                          windy_lat=0)
        self.assertEqual(plan["recommended_route"], 1)

    def test_checkpoints_every_interval_with_increasing_eta(self):
        plan = self._plan([straight_route(41.0, -100, -95, hours=6)], windy_lat=0, interval=50)
        cps = plan["routes"][0]["checkpoints"]
        self.assertEqual([c["mile"] for c in cps[:3]], [0, 50, 100])
        etas = [c["eta"] for c in cps]
        self.assertEqual(etas, sorted(etas))
        self.assertEqual(len(plan["heatmap"]["intensity"]), 49)        # 0..48 h

    def test_validation(self):
        with self.assertRaises(PlanError):
            build_plan("A", "B", self.dep, 30_000, 15)                   # bad interval
        with self.assertRaises(PlanError):
            build_plan("A", "B", "2020-01-01T00:00:00Z", 30_000, 25)     # past departure


class ApiTests(SimpleTestCase):
    def test_bad_request(self):
        r = self.client.post("/api/plan/", {"origin": "A", "destination": "B", "departure": "x",
                                            "load_lb": 1000, "interval_miles": 25}, content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("error", r.json())
