from django.urls import path
from django.views.decorators.csrf import csrf_exempt

from .disable_views import ArticleDisableView
from .correction_views import ArticleCorrectionView
from .download_views import ArticleCopyrightPdfDownloadView, ArticlePdfDownloadView
from .final_submission_views import ArticleFinalSubmissionView
from .submission_views import ArticleSubmissionView
from .version_views import ArticleVersionView
from .views import ArticleDetailView, ArticleListView


@csrf_exempt
def article_collection(request, *args, **kwargs):
    """GET lista los artículos (HU-08); POST postula un artículo (HU-07)."""
    view = ArticleSubmissionView if request.method == "POST" else ArticleListView
    return view.as_view()(request, *args, **kwargs)


# Rutas para el módulo articles (consulta, postulación, versiones y deshabilitación)
urlpatterns = [
    path("<int:pk>/submit-correction/", ArticleCorrectionView.as_view(), name="article-submit-correction"),
    path("", article_collection, name="article-list"),
    path("<int:pk>/", ArticleDetailView.as_view(), name="article-detail"),
    path("<int:pk>/disable/", ArticleDisableView.as_view(), name="article-disable"),
    path("<int:pk>/versions/", ArticleVersionView.as_view(), name="article-versions"),
    path("<int:pk>/final-submission/", ArticleFinalSubmissionView.as_view(), name="article-final-submission"),
    path("<int:pk>/pdf/", ArticlePdfDownloadView.as_view(), name="article-pdf"),
    path("<int:pk>/copyright-pdf/", ArticleCopyrightPdfDownloadView.as_view(), name="article-copyright-pdf"),
]
