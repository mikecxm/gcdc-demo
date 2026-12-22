from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test import TransactionTestCase

from apps.conferences.models import Article, ArticleStatus, ThematicLine

User = get_user_model()


class DashboardConsistencyTests(TransactionTestCase):
    def setUp(self):
        if connection.vendor != "postgresql":
            self.skipTest("Dashboard materialized views require PostgreSQL.")
        self.author = User.objects.create_user(
            email="qa.consistency@example.com",
            password="Password123!",
            full_name="QA Consistency",
            affiliation="Universidad del Valle",
        )
        self.line = ThematicLine.objects.create(name="QA Consistencia")

    def _article(self, title, status, enabled=True):
        article = Article.objects.create(
            title=title,
            abstract="Articulo para QA de consistencia.",
            keywords="qa",
            thematic_line=self.line,
            responsible_author=self.author,
            status=status,
        )
        if not enabled:
            Article.objects.filter(pk=article.pk).update(is_enabled=False)
        return article

    def _query(self, sql):
        with connection.cursor() as cursor:
            cursor.execute(sql)
            return cursor.fetchall()

    def test_status_view_matches_articulo_table(self):
        self._article("A1", ArticleStatus.POSTULADO)
        self._article("A2", ArticleStatus.AVAL_PRESENTACION)
        self._article("A3", ArticleStatus.AVAL_PRESENTACION, enabled=False)

        call_command("refresh_dashboard_materialized_views")

        direct = self._query(
            "SELECT status, COUNT(*), COUNT(*) FILTER (WHERE is_enabled) "
            "FROM articulo GROUP BY status ORDER BY status"
        )
        from_view = self._query(
            "SELECT status, total_articles, enabled_articles "
            "FROM dashboard_article_status_mv ORDER BY status"
        )
        self.assertEqual(from_view, direct)

    def test_thematic_line_view_matches_orm_counts(self):
        ThematicLine.objects.create(name="QA Linea vacia")
        self._article("B1", ArticleStatus.POSTULADO)
        self._article("B2", ArticleStatus.ACEPTADO)
        self._article("B3", ArticleStatus.POSTULADO, enabled=False)

        call_command("refresh_dashboard_materialized_views")

        expected = sorted(
            (
                line.pk,
                line.name,
                Article.objects.filter(thematic_line=line).count(),
                Article.objects.filter(
                    thematic_line=line, is_enabled=True
                ).count(),
            )
            for line in ThematicLine.objects.all()
        )
        from_view = self._query(
            "SELECT thematic_line_id, thematic_line_name, article_count, "
            "enabled_article_count FROM dashboard_articles_by_thematic_line_mv "
            "ORDER BY thematic_line_id"
        )
        self.assertEqual(from_view, expected)

    def test_evaluation_view_matches_orm_averages(self):
        from django.db.models import Avg, Count

        from apps.conferences.models import (
            ArticleReviewer,
            ArticleVersion,
            Decision,
            Evaluation,
        )

        article = self._article("C1", ArticleStatus.EN_REVISION)
        version = ArticleVersion.objects.create(
            article=article,
            version_number=1,
            pdf_url="https://example.com/qa-consistencia.pdf",
        )
        scores = [(8, 9, 7), (6, 5, 10)]
        for index, (orig, tech, rel) in enumerate(scores):
            reviewer = User.objects.create_user(
                email=f"qa.reviewer{index}@example.com",
                password="Password123!",
                full_name=f"QA Reviewer {index}",
                affiliation="Universidad del Valle",
            )
            assignment = ArticleReviewer.objects.create(
                article=article, reviewer=reviewer
            )
            Evaluation.objects.create(
                version=version,
                assignment=assignment,
                originality_score=orig,
                technical_quality_score=tech,
                relevance_score=rel,
                comments="QA consistencia.",
                decision=Decision.ACEPTADO,
            )

        call_command("refresh_dashboard_materialized_views")

        expected = Evaluation.objects.filter(
            decision=Decision.ACEPTADO
        ).aggregate(
            total=Count("pk"),
            orig=Avg("originality_score"),
            tech=Avg("technical_quality_score"),
            rel=Avg("relevance_score"),
        )
        rows = self._query(
            "SELECT evaluation_count, average_originality_score, "
            "average_technical_quality_score, average_relevance_score "
            "FROM dashboard_evaluation_decisions_mv WHERE decision = '%s'"
            % Decision.ACEPTADO
        )
        self.assertEqual(len(rows), 1)
        total, orig, tech, rel = rows[0]
        self.assertEqual(total, expected["total"])
        self.assertAlmostEqual(float(orig), expected["orig"], places=2)
        self.assertAlmostEqual(float(tech), expected["tech"], places=2)
        self.assertAlmostEqual(float(rel), expected["rel"], places=2)

    def test_submissions_view_matches_orm_counts(self):
        from collections import Counter
        from datetime import timezone as dt_timezone

        self._article("D1", ArticleStatus.POSTULADO)
        self._article("D2", ArticleStatus.POSTULADO)
        self._article("D3", ArticleStatus.RECHAZADO, enabled=False)

        call_command("refresh_dashboard_materialized_views")

        total = Counter()
        enabled = Counter()
        rows = Article.objects.values_list("submitted_at", "is_enabled")
        for submitted_at, is_enabled in rows:
            day = submitted_at.astimezone(dt_timezone.utc).date()
            total[day] += 1
            if is_enabled:
                enabled[day] += 1
        expected = sorted((day, total[day], enabled[day]) for day in total)

        from_view = self._query(
            "SELECT submission_date, submission_count, "
            "enabled_submission_count FROM dashboard_submissions_by_day_mv "
            "ORDER BY submission_date"
        )
        self.assertEqual(from_view, expected)

    def test_schedule_view_matches_orm_counts(self):
        from datetime import date, time

        from django.db.models import Count

        from apps.schedule.models import AgendaSesion, ConferenciaConfig, Sala

        conference = ConferenciaConfig.objects.create(
            fecha_inicio_evento_lunes=date(2026, 12, 7),
            fecha_fin_evento_viernes=date(2026, 12, 11),
            duracion_ponencia_minutos=45,
            hora_inicio_jornada=time(8),
            hora_fin_jornada=time(18),
            hora_inicio_almuerzo=time(12),
            hora_fin_almuerzo=time(14),
        )
        room_a = Sala.objects.create(
            id_conferencia=conference, nombre_sala="QA Sala A", capacidad=50
        )
        room_b = Sala.objects.create(
            id_conferencia=conference, nombre_sala="QA Sala B", capacidad=50
        )
        day_one = date(2026, 12, 9)
        day_two = date(2026, 12, 10)
        sessions = [
            ("E1", room_a, day_one, time(10), time(10, 45)),
            ("E2", room_a, day_one, time(11), time(11, 45)),
            ("E3", room_b, day_one, time(10), time(10, 45)),
            ("E4", room_a, day_two, time(10), time(10, 45)),
        ]
        for title, room, day, start, end in sessions:
            AgendaSesion.objects.create(
                articulo=self._article(title, ArticleStatus.AVAL_PRESENTACION),
                sala=room,
                dia_semana=day,
                hora_inicio=start,
                hora_fin=end,
            )

        call_command("refresh_dashboard_materialized_views")

        expected = sorted(
            (row["dia_semana"], row["sessions"], row["rooms"])
            for row in AgendaSesion.objects.values("dia_semana").annotate(
                sessions=Count("pk"),
                rooms=Count("sala", distinct=True),
            )
        )
        from_view = self._query(
            "SELECT event_date, session_count, rooms_used "
            "FROM dashboard_schedule_by_day_mv ORDER BY event_date"
        )
        self.assertEqual(from_view, expected)

    def test_admin_status_distribution_matches_articulo_table(self):
        from apps.analytics.services import AdminDashboardAnalyticsService

        self._article("F1", ArticleStatus.POSTULADO)
        self._article("F2", ArticleStatus.POSTULADO)
        self._article("F3", ArticleStatus.ACEPTADO)
        self._article("F4", ArticleStatus.RECHAZADO, enabled=False)

        metrics = AdminDashboardAnalyticsService.get_metrics()

        expected = dict(
            self._query("SELECT status, COUNT(*) FROM articulo GROUP BY status")
        )
        actual = {
            row["status"]: row["count"]
            for row in metrics["editorial_status_distribution"]
        }
        self.assertEqual(actual, expected)

    def test_admin_line_totals_match_global_status_counts(self):
        from apps.analytics.services import AdminDashboardAnalyticsService

        self._article("G1", ArticleStatus.POSTULADO)
        self._article("G2", ArticleStatus.DESHABILITADO, enabled=False)
        self._article("G3", ArticleStatus.ACEPTADO)
        self._article("G4", ArticleStatus.AVAL_PUBLICACION)

        metrics = AdminDashboardAnalyticsService.get_metrics()

        counts = {
            row["status"]: row["count"]
            for row in metrics["editorial_status_distribution"]
        }
        lines = metrics["articles_by_thematic_line"]
        accepted_statuses = (
            ArticleStatus.ACEPTADO,
            ArticleStatus.AVAL_PRESENTACION,
            ArticleStatus.AVAL_PUBLICACION,
        )
        self.assertEqual(
            sum(line["postulated_count"] for line in lines),
            counts.get(ArticleStatus.POSTULADO, 0),
        )
        self.assertEqual(
            sum(line["accepted_count"] for line in lines),
            sum(counts.get(status, 0) for status in accepted_statuses),
        )
