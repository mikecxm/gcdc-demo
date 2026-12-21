from pathlib import Path

import pytest
from playwright.sync_api import Page, expect, sync_playwright

from apps.conferences.models import ArticleStatus
from apps.reviews.tests.factories import ArticleFactory, ThematicLineFactory, UserFactory
from apps.schedule.models import AgendaSesion, ConferenciaConfig, Sala


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIRECTORY = REPOSITORY_ROOT / "backend" / "qa-results" / "hu18"
VIEWPORTS = (
    (360, 800, "mobile"),
    (768, 1024, "tablet"),
    (1440, 1000, "desktop"),
)
pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def published_schedule():
    author = UserFactory()
    line = ThematicLineFactory(name="HU18 QA - Sistemas")
    config = ConferenciaConfig.objects.create(
        fecha_inicio_evento_lunes="2026-12-21",
        fecha_fin_evento_viernes="2026-12-25",
        duracion_ponencia_minutos=45,
        hora_inicio_jornada="08:00",
        hora_fin_jornada="18:00",
        hora_inicio_almuerzo="12:00",
        hora_fin_almuerzo="14:00",
    )
    room = Sala.objects.create(
        id_conferencia=config, nombre_sala="Auditorio HU18", capacidad=120
    )
    sessions = []
    for day, title in (
        ("2026-12-21", "HU18 QA — Agenda del lunes"),
        ("2026-12-22", "HU18 QA — Agenda del martes"),
        ("2026-12-23", "HU18 QA — Agenda del miércoles"),
    ):
        article = ArticleFactory(
            title=title,
            status=ArticleStatus.AVAL_PRESENTACION,
            thematic_line=line,
            responsible_author=author,
            is_enabled=True,
        )
        sessions.append(
            AgendaSesion.objects.create(
                articulo=article,
                sala=room,
                dia_semana=day,
                hora_inicio="08:00",
                hora_fin="08:45",
                agenda_publicada=True,
            )
        )
    return sessions


@pytest.fixture
def hu18_page(app_url):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.set_default_timeout(30_000)
        try:
            yield page
        finally:
            browser.close()


def save_capture(page: Page, filename: str):
    EVIDENCE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(EVIDENCE_DIRECTORY / filename), full_page=True)


def page_widths(page: Page):
    return page.evaluate(
        """() => ({
          viewport: document.documentElement.clientWidth,
          document: document.documentElement.scrollWidth,
          body: document.body.scrollWidth
        })"""
    )


def test_public_schedule_navigation_and_responsive_layout(
    published_schedule, hu18_page, app_url
):
    page = hu18_page
    page_errors = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    page.goto(f"{app_url}/#registro")
    page.get_by_role("button", name="Agenda pública").click()
    expect(page).to_have_url(f"{app_url}/#agenda-publica")
    expect(page.get_by_role("heading", name="Agenda pública")).to_be_visible()
    tabs = page.get_by_role("tab")
    expect(tabs).to_have_count(3)

    for index, (width, height, label) in enumerate(VIEWPORTS):
        page.set_viewport_size({"width": width, "height": height})
        tab = tabs.nth(index)
        tab.click()
        expect(tab).to_have_attribute("aria-selected", "true")
        expect(
            page.get_by_role(
                "button",
                name=f"Ver detalle de HU18 QA — Agenda del "
                f"{('lunes', 'martes', 'miércoles')[index]}, 08:00–08:45, "
                "Auditorio HU18",
            )
        ).to_be_visible()

        widths = page_widths(page)
        assert widths["document"] <= widths["viewport"], (
            f"Desbordamiento horizontal en {label}: {widths}"
        )
        assert widths["body"] <= widths["viewport"], (
            f"El body desborda horizontalmente en {label}: {widths}"
        )
        save_capture(page, f"public-schedule-{label}.png")

    page.get_by_role("button", name="Volver al portal").click()
    expect(page).to_have_url(f"{app_url}/#registro")
    assert not page_errors, f"Errores JavaScript del navegador: {page_errors}"
