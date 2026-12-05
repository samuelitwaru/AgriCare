from django.urls import path

from .views import (
    AdvisoryListView,
    DashboardLoginView,
    DashboardLogoutView,
    FarmerCreateView,
    FarmerListView,
    FarmListView,
    FarmOutcomeListView,
    HomeView,
    ZoneListView,
)

app_name = "dashboard"

urlpatterns = [
    path("login/", DashboardLoginView.as_view(), name="login"),
    path("logout/", DashboardLogoutView.as_view(), name="logout"),
    path("", HomeView.as_view(), name="home"),
    path("zones/", ZoneListView.as_view(), name="zones"),
    path("farmers/", FarmerListView.as_view(), name="farmers"),
    path("farmers/add/", FarmerCreateView.as_view(), name="farmer-add"),
    path("farms/", FarmListView.as_view(), name="farms"),
    path("advisories/", AdvisoryListView.as_view(), name="advisories"),
    path("outcomes/", FarmOutcomeListView.as_view(), name="outcomes"),
]
