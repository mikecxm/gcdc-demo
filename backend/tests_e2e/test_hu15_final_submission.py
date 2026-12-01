from datetime import timedelta
import time

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from apps.conferences.models import (
    Article,
    ArticleReviewer,
    ArticleStatus,
    ArticleVersion,
    Conference,
    Decision,
    Evaluation,
    PublicacionAval,
    ThematicLine,
    VersionStage,
)
from apps.users.models import Role, RoleName

pytestmark = pytest.mark.django_db(transaction=True)

User = get_user_model()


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
    token = RefreshToken.for_user(user)
    driver.get(app_url)
    driver.execute_script(
        """
        localStorage.clear();
        for (const [key, value] of Object.entries(arguments[0])) {
          localStorage.setItem(key, value);
        }
        """,
        {
            "symposia_auth_token": str(token.access_token),
            "symposia_refresh_token": str(token),
            "symposia_active_role": role,
            "symposia_user_roles": f'["{role}"]',
            "symposia_user_full_name": user.full_name,
        },
    )
    driver.get("about:blank")
    driver.get(f"{app_url}/#{view_hash}")


def wait_for_download(path):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if path.exists() and not list(path.parent.glob("*.crdownload")):
            return
        time.sleep(0.1)
    raise AssertionError(f"El archivo no se descargó: {path.name}")


@pytest.fixture
def hu15_case(app_url, settings, tmp_path):
    today = timezone.localdate()
    for role_name in RoleName.values:
        Role.objects.get_or_create(name=role_name)

    author = User.objects.create_user(
        email="hu15.selenium.author@example.test",
        password="test-password",
        full_name="Autor E2E HU-15",
        affiliation="Universidad QA",
        roles=[RoleName.AUTOR],
    )
    committee = User.objects.create_user(
        email="hu15.selenium.committee@example.test",
        password="test-password",
        full_name="Comité E2E HU-15",
        affiliation="Universidad QA",
        roles=[RoleName.COMITE],
    )
    conference = Conference.objects.create(
        edition_name="HU-15 Selenium QA",
        submission_deadline=today - timedelta(days=30),
        evaluation_deadline=today - timedelta(days=2),
        presentation_version_deadline=today - timedelta(days=1),
        publication_version_deadline=today + timedelta(days=10),
        event_start_date=today - timedelta(days=10),
        event_end_date=today - timedelta(days=1),
    )
    thematic_line = ThematicLine.objects.create(name="HU-15 Selenium QA")
    article = Article.objects.create(
        title="Artículo E2E entrega final HU-15",
        abstract="Artículo creado para validar entrega y aval mediante navegador.",
        keywords="HU-15, Selenium, QA",
        thematic_line=thematic_line,
        responsible_author=author,
        status=ArticleStatus.AVAL_PRESENTACION,
    )
    initial_version = ArticleVersion.objects.create(
        article=article,
        version_number=1,
        stage=VersionStage.INICIAL,
        pdf_url=f"articles/{article.id}/v1.pdf",
    )
    assignment = ArticleReviewer.objects.create(
        article=article,
        reviewer=committee,
    )
    Evaluation.objects.create(
        version=initial_version,
        assignment=assignment,
        originality_score="4.0",
        technical_quality_score="4.0",
        relevance_score="4.0",
        comments="Evaluación E2E previa para habilitar la revisión de publicación.",
        decision=Decision.ACEPTADO,
    )

    final_bytes = b"%PDF-1.4\nHU-15 Selenium final PDF integrity\n%%EOF\n"
    copyright_bytes = b"%PDF-1.4\nHU-15 Selenium copyright integrity\n%%EOF\n"
    final_file = tmp_path / "final-e2e.pdf"
    copyright_file = tmp_path / "copyright-e2e.pdf"
    final_file.write_bytes(final_bytes)
    copyright_file.write_bytes(copyright_bytes)

    download_dir = tmp_path / "downloads"
    download_dir.mkdir()
    return {
        "article": article,
        "author": author,
        "committee": committee,
        "final_bytes": final_bytes,
        "copyright_bytes": copyright_bytes,
        "final_file": final_file,
        "copyright_file": copyright_file,
        "download_dir": download_dir,
    }


def test_author_final_submission_committee_downloads_and_approval(
    browser, app_url, hu15_case
):
    article = hu15_case["article"]
    browser.execute_cdp_cmd(
        "Page.setDownloadBehavior",
        {"behavior": "allow", "downloadPath": str(hu15_case["download_dir"])},
    )

    sign_in_as(browser, app_url, hu15_case["author"], "AUTOR", "entrega-final")
    assert element(browser, "hu15-final-submission-view")
    assert element(browser, f"hu15-final-submission-card-{article.id}")
    assert not browser.find_elements(
        By.CSS_SELECTOR, '[data-testid="hu15-role-denied-alert"]'
    )

    element(browser, "hu15-final-pdf-input").send_keys(
        str(hu15_case["final_file"].resolve())
    )
    element(browser, "hu15-copyright-pdf-input").send_keys(
        str(hu15_case["copyright_file"].resolve())
    )
    submit_button = element(browser, "hu15-submit-final-docs-btn")
    WebDriverWait(browser, 15).until(lambda driver: submit_button.is_enabled())
    click(browser, "hu15-submit-final-docs-btn")
    assert "cargaron correctamente" in element(
        browser, "hu15-success-alert"
    ).text

    final_version = article.versions.get(stage=VersionStage.FINAL_PUBLICACION)
    assert final_version.version_number == 2
    assert final_version.final_pdf
    assert final_version.copyrightpdf

    sign_in_as(browser, app_url, hu15_case["committee"], "COMITE", "aval-publicacion")
    assert element(browser, "hu15-publication-aval-view")
    card = element(browser, f"hu15-publication-aval-card-{article.id}")
    assert article.title in card.text

    expected_downloads = (
        (
            "hu15-view-final-pdf-btn",
            f"article-{article.id}-v{final_version.version_number}-final.pdf",
            hu15_case["final_bytes"],
        ),
        (
            "hu15-view-copyright-pdf-btn",
            f"article-{article.id}-v{final_version.version_number}-copyright.pdf",
            hu15_case["copyright_bytes"],
        ),
    )
    for preview_button, filename, expected_bytes in expected_downloads:
        click(browser, preview_button)
        element(browser, "hu15-document-preview-modal")
        frame = element(browser, "hu15-document-preview-frame")
        result = browser.execute_async_script(
            """
            const done = arguments[arguments.length - 1];
            fetch(arguments[0]).then(async response => ({
              contentType: response.headers.get('content-type'),
              bytes: Array.from(new Uint8Array(await response.arrayBuffer()))
            })).then(done).catch(error => done({error: String(error)}));
            """,
            frame.get_attribute("src"),
        )
        assert result["contentType"] == "application/pdf"
        assert bytes(result["bytes"]) == expected_bytes

        click(browser, "hu15-download-preview-pdf-btn")
        downloaded = hu15_case["download_dir"] / filename
        wait_for_download(downloaded)
        assert downloaded.read_bytes() == expected_bytes
        click(browser, "hu15-close-document-preview-btn")

    click(browser, "hu15-grant-publication-approval-btn")
    element(browser, "hu15-approval-confirm-modal")
    click(browser, "hu15-confirm-approval-btn")
    assert "Se otorgó el aval de publicación" in element(
        browser, "hu15-success-alert"
    ).text
    status_badge = element(browser, f"hu15-status-badge-{article.id}")
    assert status_badge.text == "CON AVAL PARA PUBLICACIÓN"

    article.refresh_from_db()
    assert article.status == ArticleStatus.AVAL_PUBLICACION
    approval = PublicacionAval.objects.get(article=article)
    assert approval.version_id == final_version.id
    assert approval.is_approved is True
