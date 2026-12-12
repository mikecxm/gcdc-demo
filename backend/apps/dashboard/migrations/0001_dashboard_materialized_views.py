from django.db import migrations


MATERIALIZED_VIEWS = (
    (
        "dashboard_article_status_mv",
        """
        SELECT
            status,
            COUNT(*) AS total_articles,
            COUNT(*) FILTER (WHERE is_enabled) AS enabled_articles
        FROM articulo
        GROUP BY status
        """,
        ("status",),
    ),
    (
        "dashboard_articles_by_thematic_line_mv",
        """
        SELECT
            line.id AS thematic_line_id,
            line.name AS thematic_line_name,
            COUNT(article.id) AS article_count,
            COUNT(article.id) FILTER (WHERE article.is_enabled) AS enabled_article_count
        FROM linea_tematica AS line
        LEFT JOIN articulo AS article
            ON article.thematic_line_id = line.id
        GROUP BY line.id, line.name
        """,
        ("thematic_line_id",),
    ),
    (
        "dashboard_submissions_by_day_mv",
        """
        SELECT
            submitted_at::date AS submission_date,
            COUNT(*) AS submission_count,
            COUNT(*) FILTER (WHERE is_enabled) AS enabled_submission_count
        FROM articulo
        GROUP BY submitted_at::date
        """,
        ("submission_date",),
    ),
    (
        "dashboard_evaluation_decisions_mv",
        """
        SELECT
            decision,
            COUNT(*) AS evaluation_count,
            AVG(originality_score) AS average_originality_score,
            AVG(technical_quality_score) AS average_technical_quality_score,
            AVG(relevance_score) AS average_relevance_score
        FROM evaluacion_jurado
        GROUP BY decision
        """,
        ("decision",),
    ),
    (
        "dashboard_schedule_by_day_mv",
        """
        SELECT
            dia_semana AS event_date,
            COUNT(*) AS session_count,
            COUNT(DISTINCT sala_id) AS rooms_used
        FROM agenda_sesion
        GROUP BY dia_semana
        """,
        ("event_date",),
    ),
)


def create_materialized_views(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return

    with schema_editor.connection.cursor() as cursor:
        for view_name, query, unique_columns in MATERIALIZED_VIEWS:
            cursor.execute(
                f"CREATE MATERIALIZED VIEW {view_name} AS {query}"
            )
            columns = ", ".join(unique_columns)
            cursor.execute(
                f"CREATE UNIQUE INDEX {view_name}_uq "
                f"ON {view_name} ({columns})"
            )


def drop_materialized_views(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return

    with schema_editor.connection.cursor() as cursor:
        for view_name, _, _ in reversed(MATERIALIZED_VIEWS):
            cursor.execute(f"DROP MATERIALIZED VIEW IF EXISTS {view_name}")


class Migration(migrations.Migration):
    dependencies = [
        ("conferences", "0011_remove_presentacionaval_unique_article_presentation_assignment_and_more"),
        ("schedule", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            create_materialized_views,
            reverse_code=drop_materialized_views,
        ),
    ]
