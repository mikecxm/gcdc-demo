from hashlib import sha256

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.articles import storage
from apps.articles.test_article_pdf_versioning import (
    FakeBucket,
    FakeSupabaseClient,
    authenticated_client,
    download_bytes,
    make_valid_pdf,
)
from apps.conferences.models import (
    Article,
    ArticleStatus,
    ArticleVersion,
    PublicacionAval,
    ThematicLine,
    VersionStage,
)
from apps.users.models import CustomUser, RoleName


pytestmark = pytest.mark.django_db(transaction=True)

FINAL_PDF_URL = "/api/v1/articles/{article_id}/pdf/"
COPYRIGHT_PDF_URL = "/api/v1/articles/{article_id}/copyright-pdf/"
FINAL_SUBMISSION_URL = "/api/v1/articles/{article_id}/final-submission/"
PUBLICATION_AVAL_URL = "/api/v1/reviews/publication-aval/"


@pytest.fixture
def hu15_case(monkeypatch, settings):
    settings.ARTICLE_PDF_STORAGE_BACKEND = "supabase"
    bucket = FakeBucket()
    client = FakeSupabaseClient(bucket)
    monkeypatch.setattr(storage, "_get_client", lambda: client)
    monkeypatch.setattr(
        storage,
        "config",
        lambda key, default=None: "qa-article-pdfs"
        if key == "SUPABASE_BUCKET"
        else default,
    )

    author = CustomUser.objects.create_user(
        email="hu15.final.author@example.test",
        password="test-password",
        full_name="Autor HU-15",
        affiliation="Universidad QA",
        roles=[RoleName.AUTOR],
    )
    other_author = CustomUser.objects.create_user(
        email="hu15.final.other@example.test",
        password="test-password",
        full_name="Autor ajeno HU-15",
        affiliation="Universidad QA",
        roles=[RoleName.AUTOR],
    )
    committee = CustomUser.objects.create_user(
        email="hu15.final.committee@example.test",
        password="test-password",
        full_name="Comité HU-15",
        affiliation="Universidad QA",
        roles=[RoleName.COMITE],
    )
    line = ThematicLine.objects.create(name="QA HU-15 publicación")
    article = Article.objects.create(
        title="Artículo final HU-15",
        abstract="Resumen de la prueba de entrega final.",
        keywords="qa, publicación, copyright",
        thematic_line=line,
        responsible_author=author,
        status=ArticleStatus.AVAL_PRESENTACION,
    )
    ArticleVersion.objects.create(
        article=article,
        version_number=1,
        stage=VersionStage.INICIAL,
        pdf_url=f"articles/{article.id}/v1.pdf",
    )

    final_path = f"articles/{article.id}/v2-final.pdf"
    copyright_path = f"articles/{article.id}/v2-copyright.pdf"
    final_bytes = make_valid_pdf("HU-15 final PDF")
    copyright_bytes = make_valid_pdf("HU-15 copyright PDF")

    return {
        "article": article,
        "author": author,
        "other_author": other_author,
        "committee": committee,
        "final_path": final_path,
        "copyright_path": copyright_path,
        "final_bytes": final_bytes,
        "copyright_bytes": copyright_bytes,
        "bucket": bucket,
    }


def test_final_documents_download_access_integrity_and_publication_approval(
    hu15_case,
):
    article = hu15_case["article"]
    author_client = authenticated_client(hu15_case["author"])

    submission_response = author_client.post(
        FINAL_SUBMISSION_URL.format(article_id=article.id),
        {
            "final_pdf": SimpleUploadedFile(
                "final.pdf",
                hu15_case["final_bytes"],
                content_type="application/pdf",
            ),
            "copyright_pdf": SimpleUploadedFile(
                "copyright.pdf",
                hu15_case["copyright_bytes"],
                content_type="application/pdf",
            ),
        },
        format="multipart",
        HTTP_X_ACTIVE_ROLE=RoleName.AUTOR,
    )
    assert submission_response.status_code == 201
    version = ArticleVersion.objects.get(pk=submission_response.json()["version"]["id"])
    version_params = {"version_number": version.version_number}
    assert version.final_pdf == hu15_case["final_path"]
    assert version.copyrightpdf == hu15_case["copyright_path"]
    assert hu15_case["bucket"].files == {
        hu15_case["final_path"]: hu15_case["final_bytes"],
        hu15_case["copyright_path"]: hu15_case["copyright_bytes"],
    }

    final_response = author_client.get(
        FINAL_PDF_URL.format(article_id=article.id),
        version_params,
        HTTP_X_ACTIVE_ROLE=RoleName.AUTOR,
    )
    assert final_response.status_code == 200
    assert final_response["Content-Type"] == "application/pdf"
    final_download = download_bytes(final_response)
    assert final_download == hu15_case["final_bytes"]
    assert sha256(final_download).digest() == sha256(
        hu15_case["final_bytes"]
    ).digest()

    copyright_url = COPYRIGHT_PDF_URL.format(article_id=article.id)
    copyright_response = author_client.get(
        copyright_url,
        version_params,
        HTTP_X_ACTIVE_ROLE=RoleName.AUTOR,
    )
    assert copyright_response.status_code == 200
    assert copyright_response["Content-Type"] == "application/pdf"
    copyright_download = download_bytes(copyright_response)
    assert copyright_download == hu15_case["copyright_bytes"]
    assert sha256(copyright_download).digest() == sha256(
        hu15_case["copyright_bytes"]
    ).digest()

    anonymous_response = APIClient().get(copyright_url, version_params)
    assert anonymous_response.status_code == 401

    other_author_response = authenticated_client(hu15_case["other_author"]).get(
        copyright_url,
        version_params,
        HTTP_X_ACTIVE_ROLE=RoleName.AUTOR,
    )
    assert other_author_response.status_code == 403

    approval_response = authenticated_client(hu15_case["committee"]).post(
        PUBLICATION_AVAL_URL,
        {"article_id": article.id, "is_approved": True},
        format="json",
        HTTP_X_ACTIVE_ROLE=RoleName.COMITE,
    )
    assert approval_response.status_code == 201
    assert approval_response.json()["article_status"] == ArticleStatus.AVAL_PUBLICACION

    article.refresh_from_db()
    assert article.status == ArticleStatus.AVAL_PUBLICACION
    approval = PublicacionAval.objects.get(article=article)
    assert approval.version_id == version.id
    assert approval.is_approved is True
    assert hu15_case["bucket"].files == {
        hu15_case["final_path"]: hu15_case["final_bytes"],
        hu15_case["copyright_path"]: hu15_case["copyright_bytes"],
    }
