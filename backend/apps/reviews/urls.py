from django.urls import path

from .views import AssignReviewersView, EvaluateArticleView, SuggestReviewersView

# Rutas para el módulo reviews (GCDC-161 / GCDC-165)
urlpatterns = [
    path("assign-reviewers/", AssignReviewersView.as_view(), name="assign-reviewers"),
    path("suggest-reviewers/", SuggestReviewersView.as_view(), name="suggest-reviewers"),
    path("evaluate/", EvaluateArticleView.as_view(), name="evaluate-article"),
]
