from django.core.management.base import BaseCommand, CommandError
from django.db import connection

MATERIALIZED_VIEW_NAMES = (
    "dashboard_article_status_mv",
    "dashboard_articles_by_thematic_line_mv",
    "dashboard_submissions_by_day_mv",
    "dashboard_evaluation_decisions_mv",
    "dashboard_schedule_by_day_mv",
)


class Command(BaseCommand):
    help = "Refresh PostgreSQL materialized views used by the conference dashboard."

    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            raise CommandError(
                "Dashboard materialized views require PostgreSQL."
            )

        with connection.cursor() as cursor:
            for view_name in MATERIALIZED_VIEW_NAMES:
                cursor.execute(
                    f"REFRESH MATERIALIZED VIEW CONCURRENTLY {view_name}"
                )

        self.stdout.write(
            self.style.SUCCESS("Dashboard materialized views refreshed.")
        )
