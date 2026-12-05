import logging
from datetime import date, datetime, time, timedelta

from celery import shared_task
from django.db.models import Count
from django.utils import timezone

from apps.farms.models import Farm
from apps.geodata.models import AgroecologicalZone, WeatherObservation

from .models import Advisory
from .rules import evaluate_zone

logger = logging.getLogger(__name__)


def latest_complete_date():
    """The most recent date on which every zone with a boundary has a
    rainfall observation, or None.

    Rainfall drives the daily rules and its sources lag behind real time
    (CHIRPS by weeks), so "today" usually has no data. Evaluating as of the
    last fully-covered date means every zone is judged on the same, complete
    information rather than on a window that silently runs past the data.
    """
    zone_count = AgroecologicalZone.objects.exclude(boundary_geojson__isnull=True).count()
    if zone_count == 0:
        return None
    row = (
        WeatherObservation.objects.filter(rainfall_mm__isnull=False, zone__boundary_geojson__isnull=False)
        .values("observed_date")
        .annotate(zones=Count("zone", distinct=True))
        .filter(zones__gte=zone_count)
        .order_by("-observed_date")
        .first()
    )
    return row["observed_date"] if row else None


def valid_until_for(as_of, validity_days):
    """End of the last day the advisory applies to, counted from the data date."""
    last_day = as_of + timedelta(days=validity_days)
    return timezone.make_aware(datetime.combine(last_day, time(23, 59, 59)))


def _should_create(farm, finding, as_of):
    """Avoid duplicates: never twice for the same farm, type and data date
    (so re-running is safe), and otherwise only re-notify when the risk level
    has changed or the previous advisory had lapsed by this data date.
    """
    previous = Advisory.objects.filter(farm=farm, advisory_type=finding.advisory_type)
    if previous.filter(data_as_of=as_of).exists():
        return False
    latest = previous.order_by("-data_as_of", "-generated_at").first()
    if latest is None:
        return True
    if latest.valid_until and latest.valid_until.date() < as_of:
        return True
    return latest.risk_level != finding.risk_level


@shared_task
def generate_advisories(as_of: str | None = None):
    """Evaluate rule-based findings per zone (see rules.py) as of the given
    date - by default the last date with complete data - and fan them out to
    every farm registered in that zone.
    """
    as_of_date = date.fromisoformat(as_of) if as_of else latest_complete_date()
    if as_of_date is None:
        logger.warning("No date with complete rainfall data; no advisories generated.")
        return {"as_of": None, "zones_with_findings": 0, "advisories_created": 0, "error": "no_complete_data"}

    created, zones_with_findings = 0, 0

    for zone in AgroecologicalZone.objects.all():
        findings = evaluate_zone(zone, as_of_date)
        if not findings:
            continue
        zones_with_findings += 1

        for farm in Farm.objects.filter(zone=zone):
            for finding in findings:
                if not _should_create(farm, finding, as_of_date):
                    continue
                Advisory.objects.create(
                    farm=farm,
                    advisory_type=finding.advisory_type,
                    title=finding.title,
                    message=finding.message,
                    risk_level=finding.risk_level,
                    source=Advisory.Source.RULE_BASED,
                    data_as_of=as_of_date,
                    valid_until=valid_until_for(as_of_date, finding.validity_days),
                )
                created += 1

    return {"as_of": as_of_date.isoformat(), "zones_with_findings": zones_with_findings, "advisories_created": created}
