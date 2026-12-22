from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db.models import Count, Prefetch, Q
from django.utils import timezone

from apps.conferences.models import (
    Article,
    ArticleStatus,
    Conference,
    Evaluation,
    ThematicLine,
    VersionStage,
)
from apps.schedule.models import ConferenciaConfig

BOGOTA = ZoneInfo("America/Bogota")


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
            .prefetch_related(
                Prefetch(
                    "versions__evaluations",
                    queryset=Evaluation.objects.select_related("assignment"),
                ),
                "reviewer_assignments",
            )
            .order_by("-submitted_at")
        )

        conference = Conference.objects.order_by("-event_start_date").first()
        agenda_config = ConferenciaConfig.objects.order_by("-id").first()
        today = timezone.now().astimezone(BOGOTA).date()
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
            evaluations = (
                sorted(
                    (
                        evaluation
                        for evaluation in latest_version.evaluations.all()
                        if evaluation.assignment.article_id == article.id
                    ),
                    key=lambda evaluation: evaluation.evaluated_at,
                )
                if latest_version
                else []
            )

            criteria_averages = None
            if evaluations:
                n = len(evaluations)
                orig = round(
                    sum(float(e.originality_score) for e in evaluations) / n, 2
                )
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

            corrected_version = next(
                (
                    version
                    for version in reversed(versions)
                    if version.stage == VersionStage.CORREGIDA_PRESENTACION
                ),
                None,
            )
            final_version = next(
                (
                    version
                    for version in reversed(versions)
                    if version.stage == VersionStage.FINAL_PUBLICACION
                ),
                None,
            )
            presentation_deadline = (
                conference.presentation_version_deadline if conference else None
            )
            publication_deadline = (
                conference.publication_version_deadline if conference else None
            )
            can_submit_correction = (
                article.responsible_author_id == user.id
                and article.is_enabled
                and article.status == ArticleStatus.ACEPTADO
                and presentation_deadline is not None
                and today <= presentation_deadline
            )
            can_submit_final = (
                article.responsible_author_id == user.id
                and article.is_enabled
                and article.status == ArticleStatus.AVAL_PRESENTACION
                and conference is not None
                and today >= conference.event_end_date + timedelta(days=1)
                and publication_deadline is not None
                and today <= publication_deadline
            )

            if article.status == ArticleStatus.POSTULADO:
                current_stage = "Asignación de jurados"
            elif article.status == ArticleStatus.EN_REVISION:
                current_stage = "Evaluación"
            elif article.status == ArticleStatus.ACEPTADO:
                current_stage = "Corrección para presentación"
            elif article.status == ArticleStatus.AVAL_PRESENTACION:
                current_stage = "Entrega final y copyright"
            elif article.status == ArticleStatus.AVAL_PUBLICACION:
                current_stage = "Publicación"
            elif article.status == ArticleStatus.RECHAZADO:
                current_stage = "Proceso finalizado"
            else:
                current_stage = "Proceso inactivo"

            assigned_at = max(
                (
                    assignment.assigned_at
                    for assignment in article.reviewer_assignments.all()
                ),
                default=None,
            )
            last_evaluated_at = (
                evaluations[-1].evaluated_at if evaluations else assigned_at
            )
            evaluation_completed = article.status not in {
                ArticleStatus.POSTULADO,
                ArticleStatus.EN_REVISION,
            }
            correction_completed = corrected_version is not None or article.status in {
                ArticleStatus.AVAL_PRESENTACION,
                ArticleStatus.AVAL_PUBLICACION,
            }
            final_completed = final_version is not None or (
                article.status == ArticleStatus.AVAL_PUBLICACION
            )
            timeline = [
                {
                    "id": "submission",
                    "label": "Postulación",
                    "date": article.submitted_at,
                    "status": "COMPLETED",
                },
                {
                    "id": "evaluation",
                    "label": "Evaluación por jurados",
                    "date": last_evaluated_at,
                    "status": (
                        "COMPLETED"
                        if evaluation_completed
                        else "CURRENT"
                        if article.status == ArticleStatus.EN_REVISION
                        else "PENDING"
                    ),
                },
                {
                    "id": "correction",
                    "label": "Versión corregida para presentación",
                    "date": corrected_version.uploaded_at if corrected_version else None,
                    "status": (
                        "COMPLETED"
                        if correction_completed
                        else "CURRENT"
                        if article.status == ArticleStatus.ACEPTADO
                        else "PENDING"
                    ),
                },
                {
                    "id": "final-submission",
                    "label": "Entrega final y copyright",
                    "date": final_version.uploaded_at if final_version else None,
                    "status": (
                        "COMPLETED"
                        if final_completed
                        else "CURRENT"
                        if article.status == ArticleStatus.AVAL_PRESENTACION
                        else "PENDING"
                    ),
                },
            ]

            article_metrics.append(
                {
                    "id": article.id,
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
                    "current_stage": current_stage,
                    "timeline": timeline,
                    "deadlines": {
                        "corrected_version": {
                            "due_at": presentation_deadline,
                            "completed_at": (
                                corrected_version.uploaded_at
                                if corrected_version
                                else None
                            ),
                        },
                        "final_submission": {
                            "due_at": publication_deadline,
                            "completed_at": (
                                final_version.uploaded_at if final_version else None
                            ),
                        },
                    },
                    "evaluation": (
                        {
                            criterion: {
                                "score": criteria_averages[criterion],
                                "max_score": 5.0,
                            }
                            for criterion in (
                                "originality",
                                "technical_quality",
                                "relevance",
                            )
                        }
                        if criteria_averages
                        else None
                    ),
                    "feedback": [],
                    "permissions": {
                        "can_submit_correction": can_submit_correction,
                        "can_submit_final": can_submit_final,
                    },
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
            "generated_at": timezone.now(),
            "total_articles": len(articles),
            "status_summary": status_counts,
            "radar_averages": radar_summary,
            "deadlines": deadlines,
            "articles": article_metrics,
        }


class AdminDashboardAnalyticsService:
    EVALUATION_STATUSES = (
        ArticleStatus.POSTULADO,
        ArticleStatus.EN_REVISION,
    )
    ACCEPTED_STATUSES = (
        ArticleStatus.ACEPTADO,
        ArticleStatus.AVAL_PRESENTACION,
        ArticleStatus.AVAL_PUBLICACION,
    )
    EVALUATIONS_PER_ARTICLE = 3

    @classmethod
    def get_metrics(cls):
        status_distribution = list(
            Article.objects.values("status")
            .annotate(count=Count("id"))
            .order_by("status")
        )
        articles_by_thematic_line = list(
            ThematicLine.objects.annotate(
                postulated_count=Count(
                    "articles",
                    filter=Q(
                        articles__is_enabled=True,
                        articles__status=ArticleStatus.POSTULADO,
                    ),
                ),
                accepted_count=Count(
                    "articles",
                    filter=Q(
                        articles__is_enabled=True,
                        articles__status__in=cls.ACCEPTED_STATUSES,
                    ),
                ),
            )
            .order_by("id")
            .values(
                "id",
                "name",
                "postulated_count",
                "accepted_count",
            )
        )

        articles_in_evaluation = Article.objects.filter(
            is_enabled=True,
            status__in=cls.EVALUATION_STATUSES,
        )
        expected_evaluations = (
            articles_in_evaluation.count() * cls.EVALUATIONS_PER_ARTICLE
        )
        completed_evaluations = Evaluation.objects.filter(
            version__article__in=articles_in_evaluation,
            version__stage=VersionStage.INICIAL,
        ).count()

        return {
            "generated_at": timezone.now(),
            "editorial_status_distribution": status_distribution,
            "articles_by_thematic_line": [
                {
                    "thematic_line_id": row["id"],
                    "thematic_line": row["name"],
                    "postulated_count": row["postulated_count"],
                    "accepted_count": row["accepted_count"],
                }
                for row in articles_by_thematic_line
            ],
            "evaluation_progress": {
                "expected_total": expected_evaluations,
                "completed_total": completed_evaluations,
            },
        }
