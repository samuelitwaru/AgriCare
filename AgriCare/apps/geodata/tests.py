import json
import os
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import CommandError, call_command
from django.test import TestCase

from apps.geodata.models import AgroecologicalZone

# A 1x1 degree square with an extra point on each edge that lies almost on
# the line, so simplification has something to drop.
SQUARE_WITH_NOISE = {
    "type": "Polygon",
    "coordinates": [
        [[32.0, 1.0], [32.5, 1.00001], [33.0, 1.0], [33.0, 2.0], [32.5, 2.00001], [32.0, 2.0], [32.0, 1.0]]
    ],
}


_temp_files = []


def tearDownModule():
    for name in _temp_files:
        os.remove(name)


def write_geojson(features):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".geojson", delete=False, encoding="utf-8")
    json.dump({"type": "FeatureCollection", "features": features}, tmp)
    tmp.close()
    _temp_files.append(tmp.name)
    return tmp.name


def feature(properties, geometry=SQUARE_WITH_NOISE):
    return {"type": "Feature", "properties": properties, "geometry": geometry}


class LoadZonesCommandTests(TestCase):
    def run_command(self, *args):
        out, err = StringIO(), StringIO()
        call_command("load_zones", *args, stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()

    def test_default_fields(self):
        path = write_geojson([feature({"code": "z1", "name": "Zone 1", "region": "North", "description": "d"})])
        self.run_command(path)
        zone = AgroecologicalZone.objects.get(code="z1")
        self.assertEqual((zone.name, zone.region, zone.description), ("Zone 1", "North", "d"))
        self.assertEqual(zone.boundary_geojson, SQUARE_WITH_NOISE)

    def test_uganda_districts_preset(self):
        path = write_geojson(
            [feature({"adm2_pcode": "UG3064", "adm2_name": "Abim", "adm1_name": "Northern", "adm2_name1": None})]
        )
        out, _ = self.run_command(path, "--uganda-districts")
        zone = AgroecologicalZone.objects.get(code="UG3064")
        self.assertEqual((zone.name, zone.region), ("Abim", "Northern"))
        self.assertIn("COD-AB", zone.description)
        # The near-collinear edge points are simplified away; plain lists, not tuples.
        self.assertEqual(len(zone.boundary_geojson["coordinates"][0]), 5)
        self.assertIsInstance(zone.boundary_geojson["coordinates"][0][0], list)
        self.assertIn("1 created", out)

    def test_explicit_option_overrides_preset(self):
        path = write_geojson([feature({"adm2_pcode": "UG1", "adm2_name": "A", "adm1_name": "R", "other": "B"})])
        self.run_command(path, "--uganda-districts", "--name-field", "other")
        self.assertEqual(AgroecologicalZone.objects.get(code="UG1").name, "B")

    def test_rerun_updates_instead_of_duplicating(self):
        path = write_geojson([feature({"code": "z1", "name": "Old"})])
        self.run_command(path)
        path = write_geojson([feature({"code": "z1", "name": "New"})])
        out, _ = self.run_command(path)
        self.assertEqual(AgroecologicalZone.objects.count(), 1)
        self.assertEqual(AgroecologicalZone.objects.get().name, "New")
        self.assertIn("1 updated", out)

    def test_features_missing_code_or_name_are_skipped(self):
        path = write_geojson([feature({"name": "No code"}), feature({"code": "z2", "name": "Ok"})])
        out, err = self.run_command(path)
        self.assertEqual(list(AgroecologicalZone.objects.values_list("code", flat=True)), ["z2"])
        self.assertIn("1 skipped", out)
        self.assertIn("Skipping", err)

    def test_non_ascii_names_read_as_utf8(self):
        path = write_geojson([feature({"code": "z1", "name": "Ŋwoya"})])
        self.run_command(path)
        self.assertEqual(AgroecologicalZone.objects.get().name, "Ŋwoya")

    def test_errors(self):
        with self.assertRaises(CommandError):
            self.run_command(str(Path(tempfile.gettempdir()) / "does-not-exist.geojson"))
        with self.assertRaises(CommandError):
            self.run_command(write_geojson([]))
        with self.assertRaises(CommandError):
            self.run_command(write_geojson([feature({"code": "z", "name": "n"})]), "--simplify", "0")
