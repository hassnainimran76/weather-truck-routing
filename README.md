# Weather-Aware Truck Routing (React + Django)

**Live app:** https://weather-truck-routing-drab.vercel.app

A truck driver enters origin, destination, departure time and load weight. The app finds
three route options, checks the forecast at every checkpoint for the time the truck will
actually be there, scores each checkpoint with the brief's weather and load rules, and
recommends the safest route. Routes, checkpoints, risk levels, ETAs and summaries are on
one map, with a weather heatmap along the corridor and a 0-48 hour slider.

All third-party services are free and need no API key: OSRM (routing), Open-Meteo
(geocoding and hourly forecasts), Esri World Street Map tiles.

## Run locally

Backend (Python 3.12):

```bash
cd backend
python -m venv .venv && .venv/Scripts/activate       # or: source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver 8001
```

Frontend (Node 20+), in a second terminal:

```bash
cd frontend
npm install
npm run dev            # http://localhost:5173, proxies /api to :8001
```

Single-server mode (what the hosted app does): `npm run build` in `frontend`, then
`python manage.py runserver 8001` serves the built app at http://localhost:8001.

Tests: `cd backend && python manage.py test planner` (11 tests, no network: routing and
weather are mocked).

## How it works

**Routes.** One OSRM request with `alternatives=3`. OSRM often returns only one or two, so
extra candidates are requested through a via point to the left and right of the trip's
midpoint (15%, then 30%, then 50% of the trip length away). A candidate is kept only if it is
less than 2x the fastest time and under 90% overlap with routes already chosen. Each route
keeps OSRM's per-segment distance and duration; truck time = car time x 1.15
(`TRUCK_DURATION_FACTOR`).

**Checkpoints and ETAs.** A checkpoint every 10, 25 or 50 miles (user's choice) plus the
destination. Its ETA is departure + the route's own cumulative driving time at that mile, so
slow stretches (cities, mountains) push later checkpoints later.

**Weather.** One batched Open-Meteo call (100+ locations per request) for every checkpoint and
heatmap cell, hourly wind speed, gusts, rain and snowfall in mph and inches, from the departure
hour to departure + max(48 h, trip length). Points are snapped to a 0.25 degree cell (about the
forecast model's resolution) so nearby checkpoints share one forecast; this keeps a
cross-country plan to roughly 200 forecast locations and within the free tier.
Each checkpoint reads the forecast hour nearest its ETA.

**Risk rules** (`backend/planner/services/risk.py`, exactly as in the brief):

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind | <25 mph | 25-34 | 35-44 | 45-54 | >=55 |
| Rain | <0.10 in/hr | 0.10-0.25 | 0.25-0.50 | 0.50-1.00 | >1.00 |
| Snow | <0.5 in/hr | 0.5-1.0 | 1.0-2.0 | 2.0-3.0 | >3.0 |

Load rules on top of wind: 45-54 mph with more than 30,000 lb is No Travel; 35-44 mph with
more than 40,000 lb is Severe. A checkpoint's level is the worst of wind, rain and snow; the
driving condition is shown in the tooltip. A shared boundary value goes to the higher band.

**Route summary and recommendation.** The stretch between two checkpoints counts at the worse of
its two levels (conservative), giving miles per level and a mile-weighted average risk (0-4).
Routes are ranked by: fewest No Travel miles, then fewest Severe miles, fewest High miles,
lowest average risk, shortest time. The response says which rule decided it.

**Heatmap.** Points along every route plus 30 miles either side, de-duplicated on a 0.25 degree
grid. Each point has an intensity per hour (0-48 h): the worst of wind/55, rain/1.0 and
snow/3.0, so the colour stops line up with the risk table (25 mph is yellow, 35 orange, 45 red,
55 purple). All 49 hours arrive with the plan, and the slider only swaps values on one canvas
layer, so scrubbing and the Play animation make no network calls.

## API

`POST /api/plan/`

```json
{"origin": "Chicago, IL", "destination": "Denver, CO",
 "departure": "2026-12-08T14:00:00Z", "load_lb": 38000, "interval_miles": 25}
```

Returns `routes` (geometry, checkpoints with ETA / wind / gust / rain / snow / level,
`miles_by_risk`, `average_risk`, `duration_hours`, `rank`, `recommended`),
`recommended_route`, `recommendation_reason` and `heatmap` (`points`, `intensity[hour][point]`,
`level[hour][point]`). Errors: 400 bad input, 502 upstream service problem.

Departure must be between now and 5 days ahead (forecast range).

## Project layout

```
backend/planner/services/
  routing.py     OSRM: 3 options, per-segment miles/hours
  weather.py     Open-Meteo batched hourly forecasts (cached 30 min)
  risk.py        the brief's risk + load rules
  plan.py        checkpoints, ETAs, scoring, recommendation, heatmap grid
  geocoding.py   Open-Meteo geocoding ("City, ST" or "lat,lon")
frontend/src/
  App.jsx, components/TripForm, MapView, HeatLayer, HeatSlider, RouteCards
vercel.json            Vercel services: frontend (Vite) + backend (Django), /api routed to Django
render.yaml, build.sh  alternative single Render web service
```

## Deploy

**Vercel (live):** `vercel.json` defines two services in one project: `frontend/` built with Vite and
served as static files, and `backend/` running Django (`config.wsgi:application`) as a Python
function. Requests to `/api/*` go to Django, everything else to the React app. Deploy with
`npx vercel deploy --prod`.

**Render (alternative):** `render.yaml` + `build.sh` build the React app and let Django serve it
with WhiteNoise from a single gunicorn web service.
