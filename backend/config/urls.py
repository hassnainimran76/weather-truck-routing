from django.urls import path, re_path

from planner.views import PlanView, spa

urlpatterns = [
    path("api/plan/", PlanView.as_view(), name="plan"),
    re_path(r"^(?!api/|static/).*$", spa, name="spa"),
]
