from datetime import date, time
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test import TransactionTestCase

from apps.conferences.models import (
    Article,
    ArticleReviewer,
    ArticleStatus,
    ArticleVersion,
    Decision,
    Evaluation,
    ThematicLine,
)
from apps.schedule.models import AgendaSesion, ConferenciaConfig, Sala

User = get_user_model()


class DashboardMaterializedViewTests(TransactionTestCase):
    def test_refresh_updates_article_aggregates(self):
        if connection.vendor != "postgresql":
            self.skipTest("Dashboard materialized views require PostgreSQL.")

        author = User.objects.create_user(
            email="dashboard.author@example.com",
            password="Password123!",
            full_name="Dashboard Author",
            affiliation="Universidad del Valle",
        )
        reviewer = User.objects.create_user(
            email="dashboard.reviewer@example.com",
            password="Password123!",
            full_name="Dashboard Reviewer",
            affiliation="Universidad del Valle",
        )
        thematic_line = ThematicLine.objects.create(name="Dashboard Testing")
        article = Article.objects.create(
            title="Dashboard article",
            abstract="Article for dashboard aggregation.",
            keywords="dashboard",
            thematic_line=thematic_line,
            responsible_author=author,
            status=ArticleStatus.AVAL_PRESENTACION,
        )
        version = ArticleVersion.objects.create(
            article=article,
            version_number=1,
            pdf_url="https://example.com/dashboard-article.pdf",
        )
        assignment = ArticleReviewer.objects.create(
            article=article,
            reviewer=reviewer,
        )
        Evaluation.objects.create(
            version=version,
            assignment=assignment,
            originality_score=8,
            technical_quality_score=9,
            relevance_score=7,
            comments="Dashboard test evaluation.",
            decision=Decision.ACEPTADO,
        )

        conference = ConferenciaConfig.objects.create(
            fecha_inicio_evento_lunes=date(2026, 12, 7),
            fecha_fin_evento_viernes=date(2026, 12, 11),
            duracion_ponencia_minutos=45,
            hora_inicio_jornada=time(8),
            hora_fin_jornada=time(18),
            hora_inicio_almuerzo=time(12),
            hora_fin_almuerzo=time(14),
        )
        room = Sala.objects.create(
            id_conferencia=conference,
            nombre_sala="Dashboard Room",
            capacidad=50,
        )
        event_date = date(2026, 12, 9)
        AgendaSesion.objects.create(
            articulo=article,
            sala=room,
            dia_semana=event_date,
            hora_inicio=time(10),
            hora_fin=time(10, 45),
        )

        call_command("refresh_dashboard_materialized_views")

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT total_articles, enabled_articles
                FROM dashboard_article_status_mv
                WHERE status = %s
                """,
                [ArticleStatus.AVAL_PRESENTACION],
            )
            self.assertEqual(cursor.fetchone(), (1, 1))

            cursor.execute(
                """
                SELECT article_count, enabled_article_count
                FROM dashboard_articles_by_thematic_line_mv
                WHERE thematic_line_id = %s
                """,
                [thematic_line.pk],
            )
            self.assertEqual(cursor.fetchone(), (1, 1))

            cursor.execute(
                """
                SELECT evaluation_count, average_originality_score,
                       average_technical_quality_score, average_relevance_score
                FROM dashboard_evaluation_decisions_mv
                WHERE decision = %s
                """,
                [Decision.ACEPTADO],
            )
            self.assertEqual(
                cursor.fetchone(),
                (1, Decimal("8.0"), Decimal("9.0"), Decimal("7.0")),
            )

            cursor.execute(
                """
                SELECT session_count, rooms_used
                FROM dashboard_schedule_by_day_mv
                WHERE event_date = %s
                """,
                [event_date],
            )
            self.assertEqual(cursor.fetchone(), (1, 1))

            cursor.execute(
                """
                SELECT submission_count, enabled_submission_count
                FROM dashboard_submissions_by_day_mv
                WHERE submission_date = %s
                """,
                [article.submitted_at.date()],
            )
            self.assertEqual(cursor.fetchone(), (1, 1))
