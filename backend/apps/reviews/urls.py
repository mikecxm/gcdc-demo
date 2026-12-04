from django.urls import path

from .views import (
    ArticleEvaluationSummaryView,
    ArticlePresentationAvalSummaryView,
    AssignReviewersView,
    EvaluateArticleView,
    MyReviewerAssignmentsView,
    PublicationAvalView,
    PresentationAvalView,
    SuggestReviewersView,
)

# Rutas para el módulo reviews (GCDC-161 / GCDC-165 / GCDC-173 / GCDC-168)
urlpatterns = [
    path("presentation-aval/", PresentationAvalView.as_view(), name="presentation-aval"),
    path("assign-reviewers/", AssignReviewersView.as_view(), name="assign-reviewers"),
    path("suggest-reviewers/", SuggestReviewersView.as_view(), name="suggest-reviewers"),
    path("evaluate/", EvaluateArticleView.as_view(), name="evaluate-article"),
    path("assignments/", MyReviewerAssignmentsView.as_view(), name="reviewer-assignments"),
    path("publication-aval/", PublicationAvalView.as_view(), name="publication-aval"),
    path(
        "articles/<int:article_id>/evaluations/summary/",
        ArticleEvaluationSummaryView.as_view(),
        name="article-evaluations-summary",
    ),
    path(
        "articles/<int:article_id>/presentation-aval/summary/",
        ArticlePresentationAvalSummaryView.as_view(),
        name="article-presentation-aval-summary",
    ),
]
