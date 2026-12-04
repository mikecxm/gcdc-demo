import os
from datetime import timedelta
from pathlib import Path

import pytest
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken
from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from apps.articles import storage
from apps.articles.submission_views import BOGOTA
from apps.conferences.models import (
    ArticleReviewer,
    ArticleStatus,
    ArticleVersion,
    Conference,
    PresentationApprovalStatus,
    PresentacionAval,
    VersionStage,
)
from apps.reviews.tests.factories import (
    ArticleFactory,
    UserFactory,
    VersionFactory,
)
from apps.users.models import Role, RoleName, UserRole


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPOSITORY_ROOT / "backend"
EVIDENCE_DIRECTORY = BACKEND_ROOT / "qa-results" / "hu14"
MAX_PDF_SIZE = 10 * 1024 * 1024


def _integration_blockers():
    frontend = REPOSITORY_ROOT / "frontend" / "src"
    required_files = (
        frontend / "components" / "articles" / "CorrectedSubmissionView.tsx",
        frontend / "components" / "reviews" / "PresentationAvalView.tsx",
        frontend / "components" / "reviews" / "PresentationComparisonModal.tsx",
        frontend / "services" / "presentationAvalApi.ts",
    )
    blockers = [
        str(path.relative_to(REPOSITORY_ROOT))
        for path in required_files
        if not path.is_file()
    ]

    app_file = frontend / "App.jsx"
    if not app_file.is_file():
        blockers.append("frontend/src/App.jsx")
    else:
        app_source = app_file.read_text(encoding="utf-8")
        if "CorrectedSubmissionView" not in app_source or "PresentationAvalView" not in app_source:
            blockers.append("frontend/src/App.jsx (HU-14 views are not mounted)")

    reviews_urls = BACKEND_ROOT / "apps" / "reviews" / "urls.py"
    summary_route = 'articles/<int:article_id>/presentation-aval/summary/'
    if not reviews_urls.is_file() or summary_route not in reviews_urls.read_text(encoding="utf-8"):
        blockers.append("backend/apps/reviews/urls.py (missing presentation-aval summary route)")

    return blockers


INTEGRATION_BLOCKERS = _integration_blockers()
BLOCKED_REASON = (
    "HU-14 E2E bloqueado hasta integrar la UI y su endpoint de resumen: "
    + ", ".join(INTEGRATION_BLOCKERS)
)
pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(bool(INTEGRATION_BLOCKERS), reason=BLOCKED_REASON),
]


def _minimal_pdf():
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << >> >>",
    ]
    pdf = b"%PDF-1.4\n"
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    start = len(pdf)
    pdf += b"xref\n0 4\n0000000000 65535 f \n"
    pdf += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:])
    pdf += f"trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    return pdf


@pytest.fixture
def hu14_case(app_url, settings):
    author = UserFactory()
    author_role, _ = Role.objects.get_or_create(name=RoleName.AUTOR)
    UserRole.objects.get_or_create(user=author, role=author_role)

    reviewers = UserFactory.create_batch(3, committee=True)
    unassigned_committee = UserFactory(committee=True)
    today = timezone.now().astimezone(BOGOTA).date()
    conference = Conference.objects.create(
        edition_name="QA HU14 presentación",
        submission_deadline=today + timedelta(days=30),
        evaluation_deadline=today + timedelta(days=30),
        presentation_version_deadline=today + timedelta(days=30),
        publication_version_deadline=today + timedelta(days=60),
        event_start_date=today + timedelta(days=45),
        event_end_date=today + timedelta(days=46),
    )
    article = ArticleFactory(
        responsible_author=author,
        status=ArticleStatus.ACEPTADO,
    )
    assignments = [
        ArticleReviewer.objects.create(article=article, reviewer=reviewer)
        for reviewer in reviewers
    ]

    initial_pdf = _minimal_pdf()
    initial_pdf_url = f"articles/{article.pk}/v1.pdf"
    initial_version = VersionFactory(
        article=article,
        version_number=1,
        stage=VersionStage.INICIAL,
        pdf_url=initial_pdf_url,
    )
    initial_pdf_path = Path(settings.ARTICLE_PDF_ROOT) / initial_pdf_url
    initial_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    initial_pdf_path.write_bytes(initial_pdf)

    return {
        "article": article,
        "author": author,
        "reviewers": reviewers,
        "assignments": assignments,
        "unassigned_committee": unassigned_committee,
        "conference": conference,
        "initial_version": initial_version,
        "initial_pdf": initial_pdf,
    }


@pytest.fixture
def hu14_browser(app_url):
    # Keep the shared conftest hook from writing HU-14 screenshots under hu13.
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1200")
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    service = (
        Service(executable_path=os.environ["CHROMEDRIVER"])
        if os.environ.get("CHROMEDRIVER")
        else Service()
    )
    driver = webdriver.Chrome(options=options, service=service)
    driver.set_page_load_timeout(30)
    try:
        yield driver
    finally:
        driver.quit()


def element(driver, test_id):
    return WebDriverWait(driver, 20).until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, f'[data-testid="{test_id}"]')
        )
    )


def click(driver, test_id):
    target = element(driver, test_id)
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center'});", target
    )
    target.click()


def sign_in_as(driver, app_url, user, role, view_hash):
    refresh_token = RefreshToken.for_user(user)
    access_token = str(refresh_token.access_token)
    driver.get(app_url)
    driver.execute_script(
        """
        localStorage.clear();
        for (const [key, value] of Object.entries(arguments[0])) {
          localStorage.setItem(key, value);
        }
        """,
        {
            "symposia_auth_token": access_token,
            "symposia_refresh_token": str(refresh_token),
            "symposia_active_role": role,
            "symposia_user_roles": f'["{role}"]',
            "symposia_user_full_name": user.full_name,
        },
    )
    driver.get("about:blank")
    driver.get(f"{app_url}/#{view_hash}")
    return access_token


def save_capture(driver, filename):
    EVIDENCE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    capture_path = EVIDENCE_DIRECTORY / filename
    assert driver.save_screenshot(str(capture_path)), (
        f"No se pudo guardar la captura {capture_path}."
    )
    return capture_path


def wait_for_pdf_viewer(driver, test_id):
    viewer = element(driver, test_id)

    def object_url(_):
        try:
            pdf_object = viewer.find_element(
                By.CSS_SELECTOR, 'object[type="application/pdf"]',
            )
        except NoSuchElementException:
            return False
        value = pdf_object.get_attribute("data")
        return value if value and value.startswith("blob:") else False

    blob_url = WebDriverWait(driver, 20).until(object_url)
    result = driver.execute_async_script(
        """
        const done = arguments[arguments.length - 1];
        fetch(arguments[0]).then(async response => {
          const bytes = new Uint8Array(await response.arrayBuffer());
          done({
            contentType: response.headers.get('content-type'),
            header: new TextDecoder().decode(bytes.slice(0, 5))
          });
        }).catch(error => done({error: String(error)}));
        """,
        blob_url,
    )
    assert result == {"contentType": "application/pdf", "header": "%PDF-"}


def open_comparison(driver, article_id):
    click(driver, f"hu14-open-presentation-aval-btn-{article_id}")
    element(driver, "hu14-comparison-modal")
    wait_for_pdf_viewer(driver, "hu14-pdf-initial-viewer")
    wait_for_pdf_viewer(driver, "hu14-pdf-corrected-viewer")


def submit_favorable_vote(driver, reviewer, app_url, article_id):
    sign_in_as(driver, app_url, reviewer, "COMITE", "aval-presentacion")
    element(driver, "hu14-presentation-aval-view")
    element(driver, f"hu14-aval-card-{article_id}")
    open_comparison(driver, article_id)

    comments = element(driver, "hu14-comments-textarea")
    comments.clear()
    comments.send_keys("La versión corregida atiende las observaciones.")
    click(driver, "hu14-vote-avalado-btn")
    assert element(driver, "hu14-vote-avalado-btn").get_attribute("aria-pressed") == "true"
    submit = element(driver, "hu14-submit-aval-btn")
    WebDriverWait(driver, 10).until(lambda _: submit.is_enabled())
    click(driver, "hu14-submit-aval-btn")
    element(driver, "hu14-success-alert")


def test_author_correction_rejects_non_pdf(hu14_browser, app_url, hu14_case, tmp_path):
    article = hu14_case["article"]
    sign_in_as(hu14_browser, app_url, hu14_case["author"], "AUTOR", "version-corregida")
    element(hu14_browser, "hu14-correction-view")
    element(hu14_browser, f"hu14-correction-card-{article.pk}")

    invalid_file = tmp_path / "not-a-pdf.txt"
    invalid_file.write_text("not a PDF", encoding="utf-8")
    element(
        hu14_browser, f"hu14-correction-pdf-input-{article.pk}",
    ).send_keys(str(invalid_file.resolve()))

    error = element(hu14_browser, "hu14-error-alert")
    assert error.text == "El archivo debe tener extensión .pdf."
    assert not element(
        hu14_browser, f"hu14-submit-correction-btn-{article.pk}",
    ).is_enabled()
    assert ArticleVersion.objects.filter(article=article).count() == 1
    save_capture(hu14_browser, "hu14_correction_invalid_file.png")


def test_author_correction_rejects_pdf_over_10mb(
    hu14_browser, app_url, hu14_case, tmp_path,
):
    article = hu14_case["article"]
    sign_in_as(hu14_browser, app_url, hu14_case["author"], "AUTOR", "version-corregida")
    element(hu14_browser, "hu14-correction-view")
    element(hu14_browser, f"hu14-correction-card-{article.pk}")

    oversized_file = tmp_path / "over-10mb.pdf"
    prefix = b"%PDF-1.4\n"
    oversized_file.write_bytes(prefix + b"0" * (MAX_PDF_SIZE + 1 - len(prefix)))
    assert oversized_file.stat().st_size == MAX_PDF_SIZE + 1
    element(
        hu14_browser, f"hu14-correction-pdf-input-{article.pk}",
    ).send_keys(str(oversized_file.resolve()))

    error = element(hu14_browser, "hu14-error-alert")
    assert error.text == "El PDF no puede superar 10 MB."
    assert not element(
        hu14_browser, f"hu14-submit-correction-btn-{article.pk}",
    ).is_enabled()
    assert ArticleVersion.objects.filter(article=article).count() == 1
    save_capture(hu14_browser, "hu14_correction_over_10mb.png")


def test_unassigned_committee_cannot_open_or_submit_presentation_aval(
    hu14_browser, app_url, live_server, settings, hu14_case,
):
    article = hu14_case["article"]
    corrected_pdf = _minimal_pdf()
    corrected_pdf_url = f"articles/{article.pk}/v2-correction.pdf"
    corrected_version = VersionFactory(
        article=article,
        version_number=2,
        stage=VersionStage.CORREGIDA_PRESENTACION,
        pdf_url=corrected_pdf_url,
    )
    corrected_path = Path(settings.ARTICLE_PDF_ROOT) / corrected_pdf_url
    corrected_path.parent.mkdir(parents=True, exist_ok=True)
    corrected_path.write_bytes(corrected_pdf)

    access_token = sign_in_as(
        hu14_browser,
        app_url,
        hu14_case["unassigned_committee"],
        "COMITE",
        "aval-presentacion",
    )
    element(hu14_browser, "hu14-presentation-aval-view")
    assert "No tienes artículos aceptados pendientes de aval" in hu14_browser.find_element(
        By.CSS_SELECTOR, '[role="status"]',
    ).text
    assert not hu14_browser.find_elements(
        By.CSS_SELECTOR, f'[data-testid="hu14-aval-card-{article.pk}"]',
    )
    assert not hu14_browser.find_elements(
        By.CSS_SELECTOR, f'[data-testid="hu14-open-presentation-aval-btn-{article.pk}"]',
    )

    response = hu14_browser.execute_async_script(
        """
        const done = arguments[arguments.length - 1];
        fetch(arguments[0], {
          method: 'POST',
          headers: {
            'Authorization': `Bearer ${arguments[1]}`,
            'Content-Type': 'application/json',
            'X-Active-Role': 'COMITE'
          },
          body: JSON.stringify(arguments[2])
        }).then(async response => done({
          status: response.status,
          body: await response.json()
        })).catch(error => done({error: String(error)}));
        """,
        f"{live_server.url}/api/v1/reviews/presentation-aval/",
        access_token,
        {
            "article_id": article.pk,
            "decision": "AVALADO",
            "comments": "Intento de voto desde un usuario no asignado.",
        },
    )
    assert response["status"] == 403
    assert response["body"]["detail"] == (
        "Solo un jurado asignado puede registrar este aval."
    )
    assert not PresentacionAval.objects.filter(article=article).exists()
    assert corrected_version.stage == VersionStage.CORREGIDA_PRESENTACION
    save_capture(hu14_browser, "hu14_unassigned_committee_rejected.png")


def test_author_and_two_reviewers_complete_presentation_aval_flow(
    hu14_browser, app_url, hu14_case, settings, tmp_path,
):
    article = hu14_case["article"]
    corrected_pdf = _minimal_pdf()
    corrected_file = tmp_path / "corrected-v2.pdf"
    corrected_file.write_bytes(corrected_pdf)

    sign_in_as(hu14_browser, app_url, hu14_case["author"], "AUTOR", "version-corregida")
    element(hu14_browser, "hu14-correction-view")
    element(hu14_browser, f"hu14-correction-card-{article.pk}")
    element(
        hu14_browser, f"hu14-correction-pdf-input-{article.pk}",
    ).send_keys(str(corrected_file.resolve()))
    submit_correction = element(
        hu14_browser, f"hu14-submit-correction-btn-{article.pk}",
    )
    WebDriverWait(hu14_browser, 15).until(lambda _: submit_correction.is_enabled())
    click(hu14_browser, f"hu14-submit-correction-btn-{article.pk}")
    assert "versión corregida se cargó correctamente" in element(
        hu14_browser, "hu14-success-alert",
    ).text

    corrected_version = ArticleVersion.objects.get(
        article=article,
        version_number=2,
        stage=VersionStage.CORREGIDA_PRESENTACION,
    )
    with storage.open_pdf(corrected_version.pdf_url) as stored_pdf:
        assert stored_pdf.read() == corrected_pdf

    first_reviewer, second_reviewer = hu14_case["reviewers"][:2]
    submit_favorable_vote(
        hu14_browser, first_reviewer, app_url, article.pk,
    )
    first_progress = WebDriverWait(hu14_browser, 15).until(
        lambda driver: (
            element(driver, "hu14-aval-progress")
            if "1 de 3" in element(driver, "hu14-aval-progress").text
            else False
        )
    )
    assert "1 de 3" in first_progress.text
    assert PresentacionAval.objects.filter(
        article=article,
        version=corrected_version,
        assignment__reviewer=first_reviewer,
        status=PresentationApprovalStatus.AVALADO,
    ).exists()
    article.refresh_from_db()
    assert article.status == ArticleStatus.ACEPTADO
    save_capture(hu14_browser, "hu14_happy_after_first_vote.png")

    submit_favorable_vote(
        hu14_browser, second_reviewer, app_url, article.pk,
    )
    second_progress = WebDriverWait(hu14_browser, 15).until(
        lambda driver: (
            element(driver, "hu14-aval-progress")
            if "2 de 3" in element(driver, "hu14-aval-progress").text
            else False
        )
    )
    assert "2 de 3" in second_progress.text
    hu14_browser.find_element(
        By.CSS_SELECTOR,
        '[data-testid="hu14-comparison-modal"] button[aria-label="Cerrar panel comparativo"]',
    ).click()
    final_badge = element(hu14_browser, f"hu14-status-badge-{article.pk}")
    assert final_badge.text.strip() == "Aval para presentación"
    assert "2 de 3" in element(
        hu14_browser, f"hu14-aval-progress-{article.pk}",
    ).text
    assert PresentacionAval.objects.filter(
        article=article,
        version=corrected_version,
        status=PresentationApprovalStatus.AVALADO,
    ).count() == 2
    article.refresh_from_db()
    assert article.status == ArticleStatus.AVAL_PRESENTACION
    save_capture(hu14_browser, "hu14_happy_consensus_2_of_3.png")
