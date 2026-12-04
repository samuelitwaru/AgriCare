import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.geodata.models import AgroecologicalZone

UGANDA_DISTRICTS_DESCRIPTION = (
    "Uganda district administrative boundary (COD-AB v01, Uganda Bureau of Statistics via "
    "OCHA/HDX, reviewed 2026-09-21). Used as a pragmatic zone unit pending a verified "
    "agroecological/farming-system boundary layer."
)


class Command(BaseCommand):
    help = (
        "Load or update AgroecologicalZone records from a GeoJSON FeatureCollection. "
        "By default each feature's properties must include 'code' and 'name'; 'region' and "
        "'description' are optional. Use the --*-field options to read other property names "
        "(e.g. the Uganda admin2 file). The feature geometry is stored as boundary_geojson. "
        "Safe to re-run: zones are matched and updated by code.\n\n"
        "Uganda districts (as currently loaded):\n"
        "  manage.py load_zones ../uga_admin_boundaries.geojson/uga_admin2.geojson --uganda-districts"
    )

    def add_arguments(self, parser):
        parser.add_argument("geojson_path", type=str, help="Path to a GeoJSON FeatureCollection file")
        parser.add_argument("--code-field", default="code", help="Property holding the zone code (default: code)")
        parser.add_argument("--name-field", default="name", help="Property holding the zone name (default: name)")
        parser.add_argument("--region-field", default="region", help="Property holding the region (default: region)")
        parser.add_argument(
            "--description",
            default=None,
            help="Description applied to every zone, overriding each feature's 'description' property",
        )
        parser.add_argument(
            "--simplify",
            type=float,
            default=None,
            metavar="TOLERANCE",
            help=(
                "Simplify boundaries (Douglas-Peucker, topology preserved) with this tolerance in "
                "the file's coordinate units (degrees for WGS84). Keeps the Earth Engine request "
                "payloads small; 0.001 (~110m) cuts the Uganda district file ~15x."
            ),
        )
        parser.add_argument(
            "--uganda-districts",
            action="store_true",
            help=(
                "Preset for uga_admin2.geojson: code=adm2_pcode, name=adm2_name, region=adm1_name, "
                "simplify=0.001 and the standard COD-AB description. Explicit options still win."
            ),
        )

    def handle(self, *args, **options):
        if options["uganda_districts"]:
            # Only fill in options the user left at their defaults.
            preset = {
                "code_field": ("code", "adm2_pcode"),
                "name_field": ("name", "adm2_name"),
                "region_field": ("region", "adm1_name"),
                "simplify": (None, 0.001),
                "description": (None, UGANDA_DISTRICTS_DESCRIPTION),
            }
            for key, (default, value) in preset.items():
                if options[key] == default:
                    options[key] = value

        path = Path(options["geojson_path"])
        if not path.exists():
            raise CommandError(f"File not found: {path}")

        data = json.loads(path.read_text(encoding="utf-8"))
        features = data.get("features", [])
        if not features:
            raise CommandError("No features found in GeoJSON file")

        simplify = options["simplify"]
        if simplify is not None:
            if simplify <= 0:
                raise CommandError("--simplify must be a positive tolerance")
            from shapely.geometry import mapping, shape

        created, updated, skipped = 0, 0, 0
        for feature in features:
            props = feature.get("properties") or {}
            code = props.get(options["code_field"])
            name = props.get(options["name_field"])
            if not code or not name:
                self.stderr.write(
                    self.style.WARNING(
                        f"Skipping feature missing '{options['code_field']}' or '{options['name_field']}': {props}"
                    )
                )
                skipped += 1
                continue

            geometry = feature.get("geometry")
            if geometry and simplify is not None:
                # mapping() yields tuples; round-trip through JSON so the stored
                # value is plain lists, matching unsimplified loads.
                geometry = json.loads(json.dumps(mapping(shape(geometry).simplify(simplify, preserve_topology=True))))

            description = options["description"]
            if description is None:
                description = props.get("description") or ""

            zone, was_created = AgroecologicalZone.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "region": props.get(options["region_field"]) or "",
                    "description": description,
                    "boundary_geojson": geometry,
                },
            )
            created += int(was_created)
            updated += int(not was_created)

        self.stdout.write(
            self.style.SUCCESS(f"Zones loaded: {created} created, {updated} updated, {skipped} skipped.")
        )
