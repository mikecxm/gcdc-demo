import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.utils import timezone
from playwright.sync_api import Page, expect, sync_playwright
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from apps.conferences.models import (
    Article,
    ArticleStatus,
    ArticleVersion,
    Conference,
    ThematicLine,
)
from apps.users.models import Role, RoleName


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIRECTORY = REPOSITORY_ROOT / "backend" / "qa-results" / "hu20"
BOGOTA = ZoneInfo("America/Bogota")
pytestmark = pytest.mark.django_db(transaction=True)
User = get_user_model()


def create_tokens(user):
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


@pytest.fixture
def author_dashboard_data():
    for role_name in RoleName.values:
        Role.objects.get_or_create(name=role_name)

    today = timezone.now().astimezone(BOGOTA).date()
    conference = Conference.objects.create(
        edition_name="HU-20 QA",
        submission_deadline=today + timedelta(days=1),
        evaluation_deadline=today + timedelta(days=2),
        presentation_version_deadline=today + timedelta(days=7),
        publication_version_deadline=today + timedelta(days=20),
        event_start_date=today + timedelta(days=10),
        event_end_date=today + timedelta(days=12),
    )
    author = User.objects.create_user(
        email="hu20.author@example.test",
        password="Password123!",
        full_name="Autora HU-20",
        affiliation="Universidad QA",
        roles=[RoleName.AUTOR],
    )
    committee = User.objects.create_user(
        email="hu20.committee@example.test",
        password="Password123!",
        full_name="Comité HU-20",
        affiliation="Universidad QA",
        roles=[RoleName.COMITE],
    )
    reviewers = [
        User.objects.create_user(
            email=f"hu20.reviewer-{index}@example.test",
            password="Password123!",
            full_name=f"Jurado HU-20 {index}",
            affiliation="Universidad QA",
            roles=[RoleName.COMITE],
        )
        for index in range(3)
    ]
    unassigned_reviewer = User.objects.create_user(
        email="hu20.unassigned@example.test",
        password="Password123!",
        full_name="Jurado no asignado HU-20",
        affiliation="Universidad QA",
        roles=[RoleName.COMITE],
    )
    line = ThematicLine.objects.create(name="HU-20 QA - Ciencia de datos")
    article = Article.objects.create(
        title="Artículo E2E de seguridad HU-20",
        abstract="Validación E2E del dashboard privado de autor.",
        keywords="dashboard, privacidad",
        thematic_line=line,
        responsible_author=author,
        status=ArticleStatus.POSTULADO,
    )
    version = ArticleVersion.objects.create(
        article=article,
        version_number=1,
        pdf_url="https://example.test/hu20-initial.pdf",
    )
    users = [author, committee, *reviewers, unassigned_reviewer]
    tokens = {user.id: create_tokens(user) for user in users}

    return {
        "article": article,
        "author": author,
        "committee": committee,
        "conference": conference,
        "reviewers": reviewers,
        "today": today,
        "tokens": tokens,
        "unassigned_reviewer": unassigned_reviewer,
        "version": version,
    }


@pytest.fixture
def hu20_page(app_url, author_dashboard_data):
    author = author_dashboard_data["author"]
    token = author_dashboard_data["tokens"][author.id]
    session = {
        "accessToken": token["access"],
        "refreshToken": token["refresh"],
        "roles": [RoleName.AUTOR],
        "activeRole": RoleName.AUTOR,
        "fullName": author.full_name,
    }
    session_json = json.dumps(session)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        page.set_default_timeout(30_000)
        page.add_init_script(
            f"""
            (() => {{
              const session = {session_json};
              localStorage.setItem('symposia_auth_token', session.accessToken);
              localStorage.setItem('symposia_refresh_token', session.refreshToken);
              localStorage.setItem('symposia_user_roles', JSON.stringify(session.roles));
              localStorage.setItem('symposia_active_role', session.activeRole);
              localStorage.setItem('symposia_user_full_name', session.fullName);
            }})();
            """
        )
        try:
            yield page
        finally:
            browser.close()


def save_evidence(page: Page, filename: str):
    EVIDENCE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(EVIDENCE_DIRECTORY / filename), full_page=True)


def request_headers(data, user, role):
    return {
        "Authorization": f"Bearer {data['tokens'][user.id]['access']}",
        "X-Active-Role": role,
    }


def test_author_dashboard_live_status_averages_and_expired_upload_block(
    app_url, live_server, author_dashboard_data, hu20_page
):
    data = author_dashboard_data
    page = hu20_page
    page_errors = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    page.goto(f"{app_url}/#author-dashboard")
    expect(page.get_by_role("heading", name="Mi dashboard")).to_be_visible()

    article = data["article"]
    status_badge = page.get_by_test_id(f"author-article-status-{article.id}")
    expect(status_badge).to_have_text("Postulado")
    dashboard_requests = []
    page.on(
        "request",
        lambda request: dashboard_requests.append(request.url)
        if "/analytics/author-dashboard/" in request.url
        else None,
    )
    page.evaluate(
        """() => {
          let visibility = 'visible';
          Object.defineProperty(document, 'visibilityState', {
            configurable: true,
            get: () => visibility,
          });
          window.setHu20Visibility = (nextVisibility) => {
            visibility = nextVisibility;
            document.dispatchEvent(new Event('visibilitychange'));
          };
          window.setHu20Visibility('hidden');
        }"""
    )

    api_base = f"{live_server.url}/api/v1"
    initial_dashboard_request_count = len(dashboard_requests)
    assignment_response = page.request.post(
        f"{api_base}/reviews/assign-reviewers/",
        headers=request_headers(data, data["committee"], RoleName.COMITE),
        data={
            "article_id": article.id,
            "reviewer_ids": [reviewer.id for reviewer in data["reviewers"]],
        },
    )
    assert assignment_response.status == status.HTTP_200_OK, assignment_response.text()
    page.wait_for_timeout(15_500)
    assert len(dashboard_requests) == initial_dashboard_request_count
    expect(status_badge).to_have_text("Postulado")
    page.evaluate("window.setHu20Visibility('visible')")
    expect(status_badge).to_have_text("En evaluación", timeout=25_000)

    evaluation_payload = {
        "version_id": data["version"].id,
        "originality_score": "4.0",
        "technical_quality_score": "4.0",
        "relevance_score": "4.0",
        "comments": "Evaluación completa de criterios académicos y técnicos.",
        "decision": "ACEPTADO",
    }
    rejected_evaluation = page.request.post(
        f"{api_base}/reviews/evaluate/",
        headers=request_headers(
            data, data["unassigned_reviewer"], RoleName.COMITE
        ),
        data=evaluation_payload,
    )
    assert rejected_evaluation.status == status.HTTP_403_FORBIDDEN

    scores = (
        ("5.0", "4.0", "3.0"),
        ("3.0", "4.0", "5.0"),
        ("4.0", "4.0", "4.0"),
    )
    for reviewer, reviewer_scores in zip(data["reviewers"], scores):
        response = page.request.post(
            f"{api_base}/reviews/evaluate/",
            headers=request_headers(data, reviewer, RoleName.COMITE),
            data={
                **evaluation_payload,
                "originality_score": reviewer_scores[0],
                "technical_quality_score": reviewer_scores[1],
                "relevance_score": reviewer_scores[2],
            },
        )
        assert response.status == status.HTTP_201_CREATED, response.text()

    expect(status_badge).to_have_text("Aceptado", timeout=25_000)
    expect(
        page.get_by_test_id("author-evaluation-values")
    ).to_contain_text("Originalidad: 4.00/5.00")
    expect(
        page.get_by_test_id("author-evaluation-values")
    ).to_contain_text("Calidad técnica: 4.00/5.00")
    expect(
        page.get_by_test_id("author-evaluation-values")
    ).to_contain_text("Pertinencia: 4.00/5.00")
    expect(
        page.get_by_test_id(f"author-deadline-alert-{article.id}-correction")
    ).to_be_visible()
    expect(
        page.get_by_test_id(f"author-deadline-alert-{article.id}-correction")
    ).to_contain_text("vence en 7 días")
    expect(
        page.get_by_role("button", name="Subir corrección")
    ).to_be_visible()
    save_evidence(page, "hu20-author-dashboard-accepted.png")

    author_headers = request_headers(data, data["author"], RoleName.AUTOR)
    dashboard_response = page.request.get(
        f"{api_base}/analytics/author-dashboard/",
        headers=author_headers,
    )
    assert dashboard_response.status == status.HTTP_200_OK
    dashboard_article = dashboard_response.json()["articles"][0]
    assert dashboard_article["status"] == ArticleStatus.ACEPTADO
    assert dashboard_article["permissions"]["can_submit_correction"] is True
    assert dashboard_article["evaluation"]["originality"]["score"] == 4.0
    assert dashboard_article["evaluation"]["technical_quality"]["score"] == 4.0
    assert dashboard_article["evaluation"]["relevance"]["score"] == 4.0

    conference_id = data["conference"].pk

    def expire_presentation_deadline():
        close_old_connections()
        try:
            return Conference.objects.filter(pk=conference_id).update(
                presentation_version_deadline=data["today"] - timedelta(days=1)
            )
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=1) as executor:
        assert executor.submit(expire_presentation_deadline).result() == 1

    expired_dashboard = page.request.get(
        f"{api_base}/analytics/author-dashboard/",
        headers=author_headers,
    )
    assert expired_dashboard.status == status.HTTP_200_OK
    assert (
        expired_dashboard.json()["articles"][0]["permissions"]["can_submit_correction"]
        is False
    )

    expect(
        page.get_by_role("button", name="Subir corrección")
    ).to_have_count(0, timeout=25_000)
    save_evidence(page, "hu20-author-dashboard-expired-deadline.png")

    expired_upload = page.request.post(
        f"{api_base}/articles/{article.id}/submit-correction/",
        headers=author_headers,
        multipart={
            "pdf": {
                "name": "correction.pdf",
                "mimeType": "application/pdf",
                "buffer": b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n",
            }
        },
    )
    assert expired_upload.status == status.HTTP_400_BAD_REQUEST
    error_response = expired_upload.json()
    assert isinstance(error_response, list), expired_upload.text()
    assert "ya venció" in error_response[0], expired_upload.text()
    assert not page_errors
