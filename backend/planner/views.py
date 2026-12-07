from django.conf import settings
from django.http import HttpResponse
from django.template import TemplateDoesNotExist
from django.template.loader import render_to_string
from rest_framework.response import Response
from rest_framework.views import APIView

from .services.geocoding import GeocodeError
from .services.plan import PlanError, build_plan
from .services.routing import RoutingError
from .services.weather import WeatherError


class PlanView(APIView):
    """
    POST /api/plan/
    {"origin": "Chicago, IL", "destination": "Denver, CO",
     "departure": "2026-12-08T08:00:00-06:00", "load_lb": 38000, "interval_miles": 25}
    """

    def post(self, request):
        d = request.data
        try:
            load = float(d.get("load_lb", 0))
            interval = int(d.get("interval_miles", 25))
        except (TypeError, ValueError):
            return Response({"error": "load_lb and interval_miles must be numbers."}, status=400)
        try:
            result = build_plan(d.get("origin", ""), d.get("destination", ""), d.get("departure", ""),
                                load, interval)
        except (GeocodeError, PlanError) as exc:
            return Response({"error": str(exc)}, status=400)
        except (RoutingError, WeatherError) as exc:
            return Response({"error": str(exc)}, status=502)
        return Response(result)


def spa(request):
    """Serve the built React app (index.html) for any non-API path."""
    try:
        return HttpResponse(render_to_string("index.html"))
    except TemplateDoesNotExist:
        return HttpResponse(
            "Frontend not built. Run `npm run build` in /frontend, or use the Vite dev server.",
            content_type="text/plain", status=503)
