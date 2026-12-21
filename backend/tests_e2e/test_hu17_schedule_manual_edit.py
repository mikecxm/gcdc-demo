from pathlib import Path

import pytest
from playwright.sync_api import Page, expect, sync_playwright
from rest_framework_simplejwt.tokens import RefreshToken

from apps.conferences.models import ArticleStatus, CoAuthor
from apps.reviews.tests.factories import ArticleFactory, ThematicLineFactory, UserFactory


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIRECTORY = REPOSITORY_ROOT / "backend" / "qa-results" / "hu17"
pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def hu17_case():
    committee = UserFactory(committee=True)
    shared_coauthor_email = "hu17-e2e-shared@example.test"
    articles = []
    for index in range(3):
        articles.append(
            ArticleFactory(
                title=f"HU17 E2E Ponencia {index + 1}",
                status=ArticleStatus.AVAL_PRESENTACION,
                thematic_line=ThematicLineFactory(name=f"HU17 E2E Línea {index + 1}"),
                responsible_author=UserFactory(),
                is_enabled=True,
            )
        )
    for article in (articles[0], articles[2]):
        CoAuthor.objects.create(
            article=article,
            full_name="Coautor compartido HU17",
            email=shared_coauthor_email,
            affiliation="Universidad QA",
        )
    return {"committee": committee, "articles": articles}


@pytest.fixture
def hu17_page(app_url):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1200})
        page.set_default_timeout(30_000)
        try:
            yield page
        finally:
            browser.close()


def sign_in_as_committee(page: Page, app_url, user):
    refresh = RefreshToken.for_user(user)
    page.goto(app_url)
    page.evaluate(
        """auth => {
          localStorage.clear();
          for (const [key, value] of Object.entries(auth)) {
            localStorage.setItem(key, value);
          }
        }""",
        {
            "symposia_auth_token": str(refresh.access_token),
            "symposia_refresh_token": str(refresh),
            "symposia_active_role": "COMITE",
            "symposia_user_roles": '["COMITE"]',
            "symposia_user_full_name": user.full_name,
        },
    )
    page.goto(f"{app_url}/#agenda")


def fetch_public_schedule(page: Page, public_url):
    return page.evaluate(
        """async url => {
          const response = await fetch(url, {
            headers: {Accept: 'application/json'}
          });
          return {status: response.status, body: await response.json()};
        }""",
        public_url,
    )


def card_for_article(page: Page, title: str):
    return page.get_by_test_id("hu17-session-card").filter(has_text=title).first


def fill_schedule_form(page: Page):
    page.locator("#schedule-start-date").fill("2026-12-21")
    page.locator("#schedule-end-date").fill("2026-12-25")
    page.locator("#schedule-duration").fill("45")
    page.locator("#schedule-hora_inicio_jornada").fill("08:00")
    page.locator("#schedule-hora_fin_jornada").fill("18:00")
    page.locator("#schedule-hora_inicio_almuerzo").fill("12:00")
    page.locator("#schedule-hora_fin_almuerzo").fill("14:00")
    for index, room_name in enumerate(
        ("Sala E2E A", "Sala E2E B", "Sala E2E C", "Sala E2E D")
    ):
        if index:
            page.get_by_role("button", name="Agregar sala").click()
        page.locator(f'input[name="salas.{index}.nombre_sala"]').fill(room_name)
        page.locator(f'input[name="salas.{index}.capacidad"]').fill("40")
    page.get_by_role("button", name="Generar agenda").click()


def save_capture(page: Page, filename: str):
    EVIDENCE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(EVIDENCE_DIRECTORY / filename), full_page=True)


def test_schedule_drag_drop_persists_rolls_back_and_publishes(
    hu17_case, hu17_page, app_url, live_server
):
    page = hu17_page
    user = hu17_case["committee"]
    public_url = f"{live_server.url}/api/v1/schedule/public/"

    sign_in_as_committee(page, app_url, user)
    expect(page.locator("#schedule-start-date")).to_be_visible()

    unpublished = fetch_public_schedule(page, public_url)
    assert unpublished["status"] == 200
    assert unpublished["body"]["publication"]["status"] == "unpublished"
    assert unpublished["body"]["sessions"] == []

    fill_schedule_form(page)
    expect(page.get_by_test_id("hu17-schedule-editor")).to_be_visible()
    expect(page.get_by_test_id("hu17-session-card")).to_have_count(3)
    save_capture(page, "schedule-generated.png")

    first_title = hu17_case["articles"][0].title
    third_title = hu17_case["articles"][2].title
    first_card = card_for_article(page, first_title)
    first_session_id = int(first_card.get_attribute("data-session-id"))
    room_a_id = int(first_card.get_attribute("data-room-id"))
    room_b_id = int(
        card_for_article(page, hu17_case["articles"][1].title).get_attribute(
            "data-room-id"
        )
    )
    assert room_a_id != room_b_id

    open_slot = page.locator(
        '[data-testid="hu17-schedule-slot"]'
        '[data-room-name="Sala E2E D"][data-start-time="09:30"]'
    )
    expect(open_slot).to_be_visible()
    room_d_id = int(open_slot.get_attribute("data-room-id"))
    assert room_d_id not in {room_a_id, room_b_id}
    with page.expect_response(
        lambda response: "/schedule/sessions/" in response.url
        and "/reassign/" in response.url
    ) as successful_move:
        first_card.drag_to(open_slot)
    move_response = successful_move.value
    assert move_response.status == 200, move_response.text()
    saved_session = move_response.json()
    assert saved_session["id"] == first_session_id
    assert saved_session["sala_id"] == room_d_id
    assert saved_session["hora_inicio"] == "09:30:00"
    expect(page.get_by_test_id("hu17-move-status")).to_contain_text(
        "Sesión reubicada correctamente."
    )
    moved_card = card_for_article(page, first_title)
    expect(moved_card).to_have_attribute("data-room-id", str(room_d_id))
    expect(moved_card).to_have_attribute("data-start-time", "09:30")
    save_capture(page, "schedule-reassignment-success.png")

    room_conflict_card = card_for_article(
        page, hu17_case["articles"][1].title
    )
    with page.expect_response(
        lambda response: "/schedule/sessions/" in response.url
        and "/reassign/" in response.url
    ) as rejected_room_move:
        moved_card.drag_to(room_conflict_card.locator("xpath=.."))
    assert rejected_room_move.value.status == 400
    expect(page.get_by_test_id("hu17-move-error")).to_be_visible()
    expect(card_for_article(page, first_title)).to_have_attribute(
        "data-room-id", str(room_d_id)
    )
    expect(card_for_article(page, first_title)).to_have_attribute(
        "data-start-time", "09:30"
    )
    save_capture(page, "schedule-room-collision-rollback.png")

    conflict_card = card_for_article(page, third_title)
    conflict_slot = conflict_card.locator("xpath=..")
    with page.expect_response(
        lambda response: "/schedule/sessions/" in response.url
        and "/reassign/" in response.url
    ) as rejected_move:
        moved_card.drag_to(conflict_slot)
    assert rejected_move.value.status == 400
    expect(page.get_by_test_id("hu17-move-error")).to_be_visible()
    expect(card_for_article(page, first_title)).to_have_attribute(
        "data-room-id", str(room_d_id)
    )
    expect(card_for_article(page, first_title)).to_have_attribute(
        "data-start-time", "09:30"
    )
    save_capture(page, "schedule-speaker-collision-rollback.png")

    with page.expect_response(
        lambda response: response.url.endswith("/schedule/publish/")
    ) as publication:
        page.get_by_test_id("hu17-publish-schedule-btn").click()
    assert publication.value.status == 200
    publication_body = publication.value.json()
    assert publication_body["published"] is True
    assert publication_body["published_sessions"] == 3
    expect(page.get_by_test_id("hu17-move-status")).to_contain_text(
        "Agenda publicada correctamente."
    )
    published = fetch_public_schedule(page, public_url)
    assert published["status"] == 200
    assert published["body"]["publication"]["status"] == "published"
    assert published["body"]["total_sessions"] == 3
    assert {
        session["paper"]["title"] for session in published["body"]["sessions"]
    } == {article.title for article in hu17_case["articles"]}
    published_session = next(
        session
        for session in published["body"]["sessions"]
        if session["session_id"] == first_session_id
    )
    assert published_session["room"]["id"] == room_d_id
    assert published_session["start_time"] == "09:30:00"
    save_capture(page, "schedule-published.png")
