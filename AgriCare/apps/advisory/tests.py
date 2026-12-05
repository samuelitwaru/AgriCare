from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.advisory.models import Advisory
from apps.advisory.tasks import generate_advisories, latest_complete_date
from apps.farms.models import Farm
from apps.geodata.models import AgroecologicalZone, WeatherObservation

BOUNDARY = {"type": "Polygon", "coordinates": [[[32, 2], [33, 2], [33, 3], [32, 3], [32, 2]]]}
AS_OF = date(2026, 9, 30)


class GenerateAdvisoriesTests(TestCase):
    def setUp(self):
        self.gulu = AgroecologicalZone.objects.create(code="UG3074", name="Gulu", boundary_geojson=BOUNDARY)
        self.lira = AgroecologicalZone.objects.create(code="UG3083", name="Lira", boundary_geojson=BOUNDARY)
        owner = get_user_model().objects.create_user("farmer", password="x")
        self.farm = Farm.objects.create(owner=owner, name="Farm 1", crop_type="maize", zone=self.gulu)

    def add_days(self, zone, end, days, rainfall_mm=0.5, ndvi=None):
        for offset in range(days):
            WeatherObservation.objects.update_or_create(
                zone=zone,
                observed_date=end - timedelta(days=offset),
                defaults={"rainfall_mm": rainfall_mm, "ndvi": ndvi},
            )

    def test_latest_complete_date_requires_every_zone(self):
        self.add_days(self.gulu, AS_OF, 3)
        self.add_days(self.lira, AS_OF - timedelta(days=1), 2)  # Lira is missing 30 Sep
        self.assertEqual(latest_complete_date(), AS_OF - timedelta(days=1))

    def test_no_complete_data(self):
        result = generate_advisories()
        self.assertEqual(result["error"], "no_complete_data")
        self.assertFalse(Advisory.objects.exists())

    def test_advisory_dated_from_data_not_run_time(self):
        self.add_days(self.gulu, AS_OF, 14)  # 7mm over 14 days: dry
        self.add_days(self.lira, AS_OF, 14, rainfall_mm=10)

        result = generate_advisories()

        self.assertEqual(result["as_of"], "2026-09-30")
        advisory = Advisory.objects.get(farm=self.farm)
        self.assertEqual(advisory.advisory_type, "drought_risk")
        self.assertEqual(advisory.data_as_of, AS_OF)
        # 7-day rainfall validity counted from the data date, through the end of that day.
        self.assertEqual(advisory.valid_until.date(), date(2026, 10, 7))
        self.assertIn("16 Sep 2026 and 30 Sep 2026", advisory.message)

    def test_rerun_for_same_date_does_not_duplicate(self):
        self.add_days(self.gulu, AS_OF, 14)
        self.add_days(self.lira, AS_OF, 14)
        generate_advisories()
        result = generate_advisories()
        self.assertEqual(result["advisories_created"], 0)
        self.assertEqual(Advisory.objects.filter(farm=self.farm).count(), 1)

    def test_new_data_date_after_expiry_creates_new_advisory(self):
        later = AS_OF + timedelta(days=10)
        self.add_days(self.gulu, later, 24)
        self.add_days(self.lira, later, 24)
        generate_advisories(as_of=AS_OF.isoformat())
        generate_advisories(as_of=later.isoformat())  # first one lapsed on 7 Oct
        self.assertEqual(
            list(Advisory.objects.order_by("data_as_of").values_list("data_as_of", flat=True)), [AS_OF, later]
        )

    def test_stale_ndvi_is_ignored(self):
        self.add_days(self.gulu, AS_OF, 14, rainfall_mm=10)
        self.add_days(self.lira, AS_OF, 14, rainfall_mm=10)
        WeatherObservation.objects.create(zone=self.gulu, observed_date=AS_OF - timedelta(days=60), ndvi=0.1)
        generate_advisories()
        self.assertFalse(Advisory.objects.exists())

        WeatherObservation.objects.filter(zone=self.gulu, observed_date=AS_OF).update(ndvi=0.1)
        generate_advisories()
        self.assertEqual(Advisory.objects.get().advisory_type, "vegetation_stress")

    def test_api_exposes_dates_and_expiry(self):
        self.add_days(self.gulu, AS_OF, 14)
        self.add_days(self.lira, AS_OF, 14)
        generate_advisories()
        self.client.force_login(self.farm.owner)
        item = self.client.get("/api/v1/advisories/", HTTP_HOST="localhost").json()["results"][0]
        self.assertEqual(item["data_as_of"], "2026-09-30")
        self.assertTrue(item["valid_until"].startswith("2026-10-07T23:59:59"))
        self.assertFalse(item["is_active"])  # it's past 7 Oct 2026 now
