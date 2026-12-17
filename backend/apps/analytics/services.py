from django.db.models import Q

from apps.conferences.models import Article, Conference
from apps.schedule.models import ConferenciaConfig


class AuthorMetricsService:
    """
    HU-20 (GCDC-193): Analítica privada para autores autenticados.
    Garantiza aislamiento estricto de datos por usuario (autor responsable o coautor)
    y excluye comentarios internos entre jurados.
    """

    @staticmethod
    def get_metrics_for_user(user):
        articles = list(
            Article.objects.filter(
                Q(responsible_author=user) | Q(coauthors__email__iexact=user.email),
                is_enabled=True,
            )
            .distinct()
            .select_related("thematic_line")
            .prefetch_related("versions__evaluations")
            .order_by("-submitted_at")
        )

        status_counts = {}
        article_metrics = []
        radar_totals = {"originality": 0.0, "technical_quality": 0.0, "relevance": 0.0}
        evaluated_articles_count = 0

        for article in articles:
            status_counts[article.status] = status_counts.get(article.status, 0) + 1

            versions = list(article.versions.all())
            latest_version = (
                max(versions, key=lambda v: v.version_number) if versions else None
            )
            evaluations = list(latest_version.evaluations.all()) if latest_version else []

            criteria_averages = None
            if evaluations:
                n = len(evaluations)
                orig = round(sum(float(e.originality_score) for e in evaluations) / n, 2)
                tech = round(
                    sum(float(e.technical_quality_score) for e in evaluations) / n, 2
                )
                rel = round(sum(float(e.relevance_score) for e in evaluations) / n, 2)
                criteria_averages = {
                    "originality": orig,
                    "technical_quality": tech,
                    "relevance": rel,
                }
                radar_totals["originality"] += orig
                radar_totals["technical_quality"] += tech
                radar_totals["relevance"] += rel
                evaluated_articles_count += 1

            article_metrics.append(
                {
                    "article_id": article.id,
                    "title": article.title,
                    "thematic_line": article.thematic_line.name,
                    "status": article.status,
                    "role": (
                        "responsible"
                        if article.responsible_author_id == user.id
                        else "coauthor"
                    ),
                    "submitted_at": article.submitted_at,
                    "evaluations_count": len(evaluations),
                    "criteria_averages": criteria_averages,
                }
            )

        if evaluated_articles_count > 0:
            radar_summary = {
                "originality": round(
                    radar_totals["originality"] / evaluated_articles_count, 2
                ),
                "technical_quality": round(
                    radar_totals["technical_quality"] / evaluated_articles_count, 2
                ),
                "relevance": round(
                    radar_totals["relevance"] / evaluated_articles_count, 2
                ),
            }
        else:
            radar_summary = {
                "originality": 0.0,
                "technical_quality": 0.0,
                "relevance": 0.0,
            }

        conference = Conference.objects.order_by("-event_start_date").first()
        agenda_config = ConferenciaConfig.objects.order_by("-id").first()

        deadlines = {
            "edition_name": conference.edition_name if conference else None,
            "submission_deadline": (
                conference.submission_deadline if conference else None
            ),
            "evaluation_deadline": (
                conference.evaluation_deadline if conference else None
            ),
            "presentation_version_deadline": (
                conference.presentation_version_deadline if conference else None
            ),
            "publication_version_deadline": (
                conference.publication_version_deadline if conference else None
            ),
            "event_start_date": (
                conference.event_start_date
                if conference
                else (
                    agenda_config.fecha_inicio_evento_lunes if agenda_config else None
                )
            ),
            "event_end_date": (
                conference.event_end_date
                if conference
                else (
                    agenda_config.fecha_fin_evento_viernes if agenda_config else None
                )
            ),
        }

        return {
            "total_articles": len(articles),
            "status_summary": status_counts,
            "radar_averages": radar_summary,
            "deadlines": deadlines,
            "articles": article_metrics,
        }
