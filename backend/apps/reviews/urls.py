from django.urls import path

from .views import (
    ArticleEvaluationSummaryView,
    AssignReviewersView,
    EvaluateArticleView,
    MyReviewerAssignmentsView,
    SuggestReviewersView,
)

# Rutas para el módulo reviews (GCDC-161 / GCDC-165)
urlpatterns = [
    path("assign-reviewers/", AssignReviewersView.as_view(), name="assign-reviewers"),
    path("suggest-reviewers/", SuggestReviewersView.as_view(), name="suggest-reviewers"),
    path("evaluate/", EvaluateArticleView.as_view(), name="evaluate-article"),
    path("assignments/", MyReviewerAssignmentsView.as_view(), name="reviewer-assignments"),
    path(
        "articles/<int:article_id>/evaluations/summary/",
        ArticleEvaluationSummaryView.as_view(),
        name="article-evaluations-summary",
    ),
]
