import re

import pytest
from playwright.sync_api import Page, expect

from live.models import Session
from quiz.models import Question
from tests import factories
from tests.e2e.conftest import STUDENTS, identify

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def launched(teacher_page: Page, base) -> Session:
    """Lancement par l'interface, puis tableau en attente."""
    qz = factories.numbered_quiz(3)
    factories.group("L1 Sciences", STUDENTS)
    page = teacher_page
    page.goto(base + "/enseignant/sessions/lancer/")
    page.get_by_label("QCM").select_option(label=qz.title)
    page.get_by_label("Groupe").select_option(label="L1 Sciences")
    page.get_by_label("Questions affichées en même temps").fill("2")
    page.get_by_label("Temps par question (s)").fill("30")
    page.get_by_role("button", name="Lancer").click()
    return Session.objects.get()


@pytest.mark.spec("SES-01")
def test_launch_generates_code_and_lists_session(teacher_page: Page, launched: Session, base):
    page = teacher_page
    assert re.fullmatch(r"\d{6}", launched.code)
    assert (launched.per_group, launched.seconds) == (2, 30)
    page.goto(base + "/enseignant/sessions/")
    row = page.locator("tbody tr", has_text=launched.code)
    expect(row).to_contain_text("QCM d'essai")
    expect(row).to_contain_text("en attente")
    # Limites refusées
    page.goto(base + "/enseignant/sessions/lancer/")
    page.get_by_label("QCM").select_option(label="QCM d'essai")
    page.get_by_label("Groupe").select_option(label="L1 Sciences")
    page.get_by_label("Questions affichées en même temps").fill("7")
    page.get_by_label("Temps par question (s)").fill("4")
    page.locator("main form").evaluate("f => f.noValidate = true")
    page.get_by_role("button", name="Lancer").click()
    expect(page.locator(".errorlist")).to_have_count(2)
    assert Session.objects.count() == 1


@pytest.mark.spec("SES-02")
def test_board_waiting_lists_connected_names_live(
    teacher_page: Page, launched: Session, new_phone, base
):
    page = teacher_page
    expect(page.get_by_text(base + "/")).to_be_visible()
    expect(page.locator(".code")).to_have_text(launched.code)
    expect(page.get_by_text("QCM d'essai · L1 Sciences")).to_be_visible()
    expect(page.get_by_text("0 / 3 connectés")).to_be_visible()
    identify(new_phone(), base, launched.code, "MARTIN Paul")
    expect(page.locator("#connected li")).to_have_text(["MARTIN Paul"], timeout=2500)
    expect(page.get_by_text("1 / 3 connectés")).to_be_visible()
    expect(page.locator("#connected")).not_to_contain_text("2")  # noms seuls, sans numéro
    expect(page.get_by_role("button", name="Démarrer")).to_be_visible()


@pytest.mark.spec("SES-03")
def test_content_frozen_at_launch(teacher_page: Page, launched: Session, base):
    Question.objects.filter(text="Énoncé 1").update(text="Énoncé modifié")
    factories.group("Autre", ["X"]).students.update(name="Y")
    page = teacher_page
    page.get_by_role("button", name="Démarrer").click()
    expect(page.locator("#questions li").first).to_contain_text("Énoncé 1")
    assert Session.objects.get().students[0]["name"] == "DUPONT Jeanne"


@pytest.mark.spec("ETU-01")
@pytest.mark.spec("ETU-13")
def test_student_types_code_then_picks_name(launched: Session, new_phone, base):
    phone = new_phone()
    phone.goto(base + "/")
    phone.get_by_label("Code de session").fill(launched.code)
    phone.get_by_role("button", name="Rejoindre").click()
    expect(phone.locator("#students li")).to_have_text(
        ["1 · DUPONT Jeanne", "2 · MARTIN Paul", "3 · ÉLÈVE Zoé"]
    )
    phone.get_by_label("Rechercher votre nom").fill("eleve")
    expect(phone.locator("#students li:visible")).to_have_text(["3 · ÉLÈVE Zoé"])
    phone.get_by_role("link", name="3 · ÉLÈVE Zoé").click()
    expect(phone.get_by_role("heading")).to_have_text("Vous êtes ÉLÈVE Zoé ?")
    phone.get_by_role("link", name="Non, revenir à la liste").click()
    phone.get_by_role("link", name="2 · MARTIN Paul").click()
    phone.get_by_role("button", name="Oui, c'est moi").click()
    expect(phone.get_by_text("MARTIN Paul", exact=True)).to_be_visible()
    expect(phone.locator("footer")).to_have_text("MARTIN Paul · n° 2")
    expect(phone.locator("body")).not_to_contain_text("21000002")  # jamais le numéro étudiant


@pytest.mark.spec("ETU-02")
@pytest.mark.spec("ETU-13")
def test_unknown_code_and_taken_student_refused(launched: Session, new_phone, base):
    first, second = new_phone(), new_phone()
    second.goto(base + "/")
    second.get_by_label("Code de session").fill("000000" if launched.code != "000000" else "111111")
    second.get_by_role("button", name="Rejoindre").click()
    expect(second.get_by_role("alert")).to_have_text("Session inconnue.")
    # Le second téléphone ouvre la confirmation, puis le premier prend l'étudiant.
    second.goto(f"{base}/s/{launched.code}/")
    second.get_by_role("link", name="1 · DUPONT Jeanne").click()
    identify(first, base, launched.code, "1 · DUPONT Jeanne")
    second.get_by_role("button", name="Oui, c'est moi").click()
    expect(second.get_by_role("alert")).to_have_text(
        "DUPONT Jeanne est déjà connecté sur un autre appareil."
    )
    expect(second.locator("#students li").first).to_have_text("1 · DUPONT Jeanne — déjà connecté")
    expect(second.get_by_role("link", name="1 · DUPONT Jeanne")).to_have_count(0)


@pytest.mark.spec("ETU-03")
def test_reload_and_code_again_keep_identity(launched: Session, new_phone, base):
    phone = new_phone()
    identify(phone, base, launched.code, "2 · MARTIN Paul")
    # Wait for the confirmation POST and its redirect to settle before reloading.
    expect(phone.locator("footer")).to_have_text("MARTIN Paul · n° 2")
    phone.reload()
    expect(phone.locator("footer")).to_have_text("MARTIN Paul · n° 2")
    phone.goto(base + "/")
    phone.get_by_label("Code de session").fill(launched.code)
    phone.get_by_role("button", name="Rejoindre").click()
    expect(phone.locator("footer")).to_have_text("MARTIN Paul · n° 2")
