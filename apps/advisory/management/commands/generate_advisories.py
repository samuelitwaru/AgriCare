from datetime import date

from django.core.management.base import BaseCommand, CommandError

from apps.advisory.tasks import generate_advisories


class Command(BaseCommand):
    help = (
        "Run rule-based advisory generation synchronously (no Celery worker needed). "
        "By default advisories are computed as of the last date on which every zone has "
        "rainfall data; validity is counted from that date."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--as-of",
            type=str,
            default=None,
            help="Evaluate as of this date (YYYY-MM-DD) instead of the last date with complete data.",
        )

    def handle(self, *args, **options):
        as_of = options["as_of"]
        if as_of:
            try:
                date.fromisoformat(as_of)
            except ValueError:
                raise CommandError("--as-of must be a date in YYYY-MM-DD format")
        result = generate_advisories(as_of=as_of)
        style = self.style.WARNING if result.get("error") else self.style.SUCCESS
        self.stdout.write(style(str(result)))
