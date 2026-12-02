from datetime import timedelta
from itertools import product

import pytest
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from apps.conferences.models import Conference, Evaluation
from apps.reviews.tests.factories import evaluation_case

pytestmark = pytest.mark.django_db(transaction=True)


def element(driver, test_id):
    return WebDriverWait(driver, 20).until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, f'[data-testid="{test_id}"]')))


def click(driver, test_id):
    target = element(driver, test_id)
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", target)
    target.click()


@pytest.fixture
def case(app_url, settings):
    version, reviewers = evaluation_case()
    future = timezone.localdate() + timedelta(days=30)
    Conference.objects.create(
        edition_name="QA HU13", submission_deadline=future,
        evaluation_deadline=future, presentation_version_deadline=future,
        publication_version_deadline=future, event_start_date=future,
        event_end_date=future,
    )
    path = settings.ARTICLE_PDF_ROOT / version.pdf_url
    path.parent.mkdir(parents=True, exist_ok=True)
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << >> >>']
    pdf = b'%PDF-1.4\n'
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f'{index} 0 obj\n'.encode() + obj + b'\nendobj\n'
    start = len(pdf)
    pdf += b'xref\n0 4\n0000000000 65535 f \n'
    pdf += b''.join(f'{offset:010d} 00000 n \n'.encode() for offset in offsets[1:])
    pdf += f'trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode()
    path.write_bytes(pdf)
    return version, reviewers


def enter_as(driver, app_url, reviewer, article_id):
    # Authentication is a precondition: use real signed JWTs for test-only users.
    # The evaluation, PDF request and submission all use the real HTTP API.
    token = RefreshToken.for_user(reviewer)
    driver.get(app_url)
    driver.execute_script("""
        localStorage.clear();
        for (const [key, value] of Object.entries(arguments[0])) localStorage.setItem(key, value);
    """, {"symposia_auth_token": str(token.access_token),
          "symposia_refresh_token": str(token), "symposia_active_role": "COMITE",
          "symposia_user_roles": '["COMITE"]', "symposia_user_full_name": reviewer.full_name})
    driver.get(app_url + "/#evaluaciones")
    driver.refresh()
    click(driver, f"hu13-open-evaluate-btn-{article_id}")
    viewer = element(driver, "hu13-assignment-pdf-viewer")
    pdf = viewer.find_element(By.CSS_SELECTOR, 'object[type="application/pdf"]')
    assert pdf.get_attribute("data").startswith("blob:")
    # Verify the retrieved blob really contains a readable PDF, not an HTML error.
    result = driver.execute_async_script("""
        const done = arguments[arguments.length - 1];
        fetch(arguments[0]).then(async r => done({type: r.headers.get('content-type'),
          header: (await r.text()).slice(0, 5)})).catch(e => done({error: String(e)}));
    """, pdf.get_attribute("data"))
    assert result == {"type": "application/pdf", "header": "%PDF-"}
    assert not driver.find_elements(By.CSS_SELECTOR, '[data-testid="hu13-pdf-error-alert"]')
    assert not [entry for entry in driver.get_log("browser") if "cors" in entry["message"].lower()]


def fill(driver, relevance=True, comments="La metodología es clara y sus resultados están debidamente sustentados."):
    for name in ("originalidad", "calidad-tecnica", "pertinencia"):
        if name == "pertinencia" and not relevance:
            continue
        field = element(driver, f"hu13-rubric-input-{name}")
        field.send_keys("4")
    element(driver, "hu13-comments-textarea").send_keys(comments)


@pytest.mark.parametrize("invalid", ["missing-relevance", "short-comment"])
def test_invalid_rubric_blocks_submission(browser, app_url, case, invalid):
    version, reviewers = case
    enter_as(browser, app_url, reviewers[0], version.article_id)
    fill(browser, relevance=invalid != "missing-relevance",
         comments="Corto" if invalid == "short-comment" else "Comentario válido de más de treinta caracteres.")
    assert not element(browser, "hu13-submit-evaluation-btn").is_enabled()
    assert element(browser, "hu13-validation-alert").get_attribute("role") == "alert"
    assert Evaluation.objects.filter(version=version).count() == 0


@pytest.mark.parametrize("votes", list(product(("ACEPTADO", "RECHAZADO"), repeat=3)),
                         ids=lambda votes: "-".join(votes))
def test_consensus_from_reviewer_interface(browser, app_url, case, votes):
    version, reviewers = case
    expected = "ACEPTADO" if votes.count("ACEPTADO") >= 2 else "RECHAZADO"
    for index, (reviewer, vote) in enumerate(zip(reviewers, votes), 1):
        enter_as(browser, app_url, reviewer, version.article_id)
        fill(browser)
        click(browser, "hu13-vote-accept-btn" if vote == "ACEPTADO" else "hu13-vote-reject-btn")
        WebDriverWait(browser, 10).until(lambda d: element(d, "hu13-submit-evaluation-btn").is_enabled())
        click(browser, "hu13-submit-evaluation-btn")
        WebDriverWait(browser, 10).until(EC.alert_is_present()).accept()
        assert "Evaluación enviada" in element(browser, "hu13-evaluation-submitted-summary").text
        assert not browser.find_elements(By.CSS_SELECTOR, '[data-testid="hu13-submit-evaluation-btn"]')
        version.article.refresh_from_db()
        assert version.article.status == (expected if index == 3 else "EN_REVISION")
        click(browser, "hu13-cancel-evaluation-btn")
        if index < 3:
            assert not browser.find_elements(By.CSS_SELECTOR, f'[data-testid="hu13-verdict-badge-{version.article_id}"]')
    badge = element(browser, f"hu13-verdict-badge-{version.article_id}")
    assert ("Aceptado" if expected == "ACEPTADO" else "Rechazado") in badge.text
    browser.refresh()
    assert ("Aceptado" if expected == "ACEPTADO" else "Rechazado") in element(browser, f"hu13-verdict-badge-{version.article_id}").text
    audit = version.article.metadata_audits.get(field_name="status")
    assert (audit.old_value, audit.new_value) == ("EN_REVISION", expected)
