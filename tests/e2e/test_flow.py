"""Déroulement d'une session réelle : un tableau, des téléphones, de vrais créneaux de 5 s."""

import json
import re

import pytest
from playwright.sync_api import Page, expect

from live.models import Session
from tests import factories
from tests.e2e.conftest import STUDENTS, identify

pytestmark = pytest.mark.django_db(transaction=True)
SLOT = 5  # secondes par question
LATE = (SLOT + 2) * 1000  # fin d'un créneau + 2 s, en ms


@pytest.fixture
def session(teacher) -> Session:
    qz = factories.numbered_quiz(3, multiple_at={2})
    return factories.session(
        qz, factories.group("L1 Sciences", STUDENTS), per_group=2, seconds=SLOT
    )


def start(board: Page, base: str, session: Session) -> None:
    board.goto(f"{base}/enseignant/sessions/{session.code}/")
    board.get_by_role("button", name="Démarrer").click()


def choices(phone: Page):
    return phone.locator("#choices button")


@pytest.mark.spec("DER-01")
@pytest.mark.spec("DER-02")
def test_groups_of_n_slots_follow_on_board_and_phones(teacher_page: Page, session, new_phone, base):
    board, phone = teacher_page, new_phone()
    identify(phone, base, session.code, "DUPONT Jeanne")
    start(board, base, session)
    questions = board.locator("#questions li")
    expect(questions).to_have_count(2)
    expect(questions.nth(0).locator(".number")).to_have_text("1")
    expect(questions.nth(0).locator(".statement")).to_have_text("Énoncé 1")
    expect(questions.nth(1).locator(".statement")).to_have_text("Énoncé 2")
    expect(questions.nth(0)).to_have_class("color-1")
    expect(board.locator("#band")).to_have_text(re.compile(r"Questions 1–2 sur 3 · 0:0[0-5]"))
    expect(phone.locator("#remaining")).to_have_text(re.compile(r"0:0[0-5]"))
    first = choices(phone).all_text_contents()
    expect(choices(phone)).not_to_have_text(first, timeout=LATE)  # 2e créneau du groupe
    expect(questions.locator(".statement")).to_have_text(["Énoncé 3"], timeout=LATE)
    expect(board.locator("#band")).to_have_text(re.compile(r"Question 3 sur 3"))
    expect(board.get_by_text("Session terminée.")).to_be_visible(timeout=LATE)
    expect(phone.get_by_text("Session terminée.")).to_be_visible(timeout=2000)


@pytest.mark.spec("ETU-04")
@pytest.mark.spec("ETU-06")
def test_phone_shows_only_choices_of_its_own_question(teacher_page: Page, session, new_phone, base):
    jeanne, paul = new_phone(), new_phone()
    identify(jeanne, base, session.code, "DUPONT Jeanne")
    identify(paul, base, session.code, "MARTIN Paul")
    start(teacher_page, base, session)
    expect(choices(jeanne)).to_have_count(2)
    expect(choices(paul)).to_have_count(2)
    mine, theirs = choices(jeanne).all_text_contents(), choices(paul).all_text_contents()
    assert {mine[0][:10], theirs[0][:10]} == {"Réponse 1.", "Réponse 2."}  # rotation : pas la même
    for phone in (jeanne, paul):
        expect(phone.locator("main")).not_to_contain_text("Énoncé")
        expect(phone.locator("#color")).to_have_text(re.compile(r"Couleur [12]"))
    single = jeanne if mine[0].startswith("Réponse 1") else paul
    multiple = paul if single is jeanne else jeanne
    expect(single.locator("body")).to_have_attribute("data-color", "1")
    # Simple : un seul choix ; chaque clic est enregistré aussitôt.
    choices(single).nth(0).click()
    expect(single.get_by_role("status")).to_have_text("Réponse enregistrée")
    choices(single).nth(1).click()
    expect(choices(single).nth(0)).to_have_attribute("aria-pressed", "false")
    expect(choices(single).nth(1)).to_have_attribute("aria-pressed", "true")
    # Multiple : plusieurs cases.
    choices(multiple).nth(0).click()
    choices(multiple).nth(1).click()
    expect(choices(multiple).nth(0)).to_have_attribute("aria-pressed", "true")
    expect(choices(multiple).nth(1)).to_have_attribute("aria-pressed", "true")
    expect(multiple.get_by_role("status")).to_have_text("Réponse enregistrée")
    # Créneau suivant : chacun a l'autre question du groupe.
    expect(choices(jeanne)).to_have_text(theirs, timeout=LATE)
    expect(choices(paul)).to_have_text(mine, timeout=2000)


@pytest.fixture
def single_session(teacher) -> Session:
    """Questions simples seulement : la rotation dépend du rang du participant (ETU-06)."""
    return factories.session(
        factories.numbered_quiz(3),
        factories.group("L1 Sciences", STUDENTS),
        per_group=2,
        seconds=SLOT,
    )


@pytest.mark.spec("ETU-07")
def test_change_until_end_then_refused(teacher_page: Page, single_session, new_phone, base):
    session = single_session
    phone = new_phone()
    identify(phone, base, session.code, "DUPONT Jeanne")
    start(teacher_page, base, session)
    expect(choices(phone)).to_have_count(2)
    question = json.loads(phone.request.get(f"{base}/s/{session.code}/etat.json").text())[
        "question"
    ]
    choices(phone).nth(0).click()
    expect(phone.get_by_role("status")).to_have_text("Réponse enregistrée")
    choices(phone).nth(1).click()
    expect(phone.get_by_role("status")).to_have_text("Réponse enregistrée")
    phone.reload()
    expect(choices(phone).nth(1)).to_have_attribute("aria-pressed", "true")
    expect(choices(phone).nth(0)).to_have_attribute("aria-pressed", "false")
    answer = Session.objects.get().participants.get().answers.get()
    assert answer.choices == [1]
    first = choices(phone).all_text_contents()
    expect(choices(phone)).not_to_have_text(first, timeout=LATE)
    late = phone.request.post(
        f"{base}/s/{session.code}/repondre/",
        data=json.dumps({"question": question, "choices": [0]}),
        headers={
            "Content-Type": "application/json",
            "X-CSRFToken": phone.locator("#phone").get_attribute("data-csrf") or "",
        },
    )
    assert late.status == 409
    assert "non enregistrée" in late.json()["error"]
    assert Session.objects.get().participants.get().answers.get(question=question).choices == [1]


@pytest.mark.spec("AFF-01")
def test_board_never_receives_choices_phone_never_receives_statements(
    teacher_page: Page, session, new_phone, base
):
    board, phone = teacher_page, new_phone()
    seen: dict[str, list[str]] = {"board": [], "phone": []}

    def record(who: str):
        # JSON décodé : le serveur échappe les accents (« \u00c9nonc\u00e9 »).
        def handler(response) -> None:
            if response.url.endswith(".json"):
                seen[who].append(json.dumps(response.json(), ensure_ascii=False))

        return handler

    board.on("response", record("board"))
    phone.on("response", record("phone"))
    identify(phone, base, session.code, "DUPONT Jeanne")
    start(board, base, session)
    expect(board.get_by_text("Session terminée.")).to_be_visible(timeout=3 * SLOT * 1000 + 3000)
    expect(phone.get_by_text("Session terminée.")).to_be_visible(timeout=3000)
    assert any("Énoncé" in body for body in seen["board"])
    assert any("Réponse" in body for body in seen["phone"])
    assert not any("Réponse" in body for body in seen["board"])
    assert not any("Énoncé" in body for body in seen["phone"])
    board.goto(f"{base}/enseignant/sessions/{session.code}/resultats/")
    expect(board.locator("main")).not_to_contain_text("Énoncé")
    expect(board.locator("main")).not_to_contain_text("Réponse")


@pytest.mark.spec("RES-01")
def test_results_after_end_with_absent_and_french_numbers(
    teacher_page: Page, teacher, new_phone, base
):
    qz = factories.quiz(
        "Notes",
        [
            factories.question("A", [("A.ok", True), ("A.ko", False)], scoring="b=1.5,m=-0.5"),
            factories.question("B", [("B.ok", True), ("B.ko", False)]),
        ],
    )
    session = factories.session(
        qz, factories.group("L1 Sciences", STUDENTS), per_group=1, seconds=SLOT
    )
    board = teacher_page
    jeanne, paul = new_phone(), new_phone()
    identify(jeanne, base, session.code, "DUPONT Jeanne")
    identify(paul, base, session.code, "MARTIN Paul")
    board.goto(f"{base}/enseignant/sessions/{session.code}/resultats/")
    expect(
        board.get_by_text("Les résultats seront disponibles à la fin de la session.")
    ).to_be_visible()
    expect(board.locator("table")).to_have_count(0)
    start(board, base, session)
    expect(board.get_by_role("link", name="Résultats")).to_be_hidden()
    jeanne.get_by_role("button", name="A.ok").click()
    paul.get_by_role("button", name="A.ko").click()
    expect(paul.get_by_role("status")).to_have_text("Réponse enregistrée")
    expect(jeanne.get_by_role("status")).to_have_text("Réponse enregistrée")
    jeanne.get_by_role("button", name="B.ok").click(timeout=LATE)
    expect(jeanne.get_by_role("status")).to_have_text("Réponse enregistrée")
    board.get_by_role("link", name="Résultats").click(timeout=LATE + 3000)
    rows = board.locator("#results tbody tr")
    expect(rows).to_have_text(["1DUPONT Jeanne2,52,5", "2MARTIN Paul-0,52,5", "3ÉLÈVE ZoéAbsent"])
    board.goto(f"{base}/enseignant/sessions/")
    expect(board.locator("tbody tr", has_text=session.code)).to_contain_text("terminée")
    expect(board.get_by_role("link", name="Résultats")).to_be_visible()


@pytest.mark.spec("ETU-12")
@pytest.mark.spec("BAN-09")
def test_none_of_these_last_exclusive_and_counted_as_answer(
    teacher_page: Page, teacher, new_phone, base
):
    none = "Aucune de ces réponses n'est correcte"
    q = factories.question(
        "Pairs ?",
        [("1", False), ("3", False)],
        multiple=True,
        scoring="v=-1",
        none_of_these=True,
        ordered=True,  # l'ordre affiché est vérifié tel quel (BAN-10)
    )
    session = factories.session(
        factories.quiz("Aucune", [q]),
        factories.group("L1 Sciences", STUDENTS),
        per_group=1,
        seconds=SLOT,
    )
    board, jeanne, paul = teacher_page, new_phone(), new_phone()
    identify(jeanne, base, session.code, "DUPONT Jeanne")
    identify(paul, base, session.code, "MARTIN Paul")
    start(board, base, session)
    expect(choices(jeanne)).to_have_text(["1", "3", none])
    pressed = lambda name: jeanne.get_by_role("button", name=name)  # noqa: E731
    # Cocher « Aucune… » décoche les autres ; cocher une autre case la décoche.
    pressed("1").click()
    pressed(none).click()
    expect(pressed(none)).to_have_attribute("aria-pressed", "true")
    expect(pressed("1")).to_have_attribute("aria-pressed", "false")
    pressed("3").click()
    expect(pressed("3")).to_have_attribute("aria-pressed", "true")
    expect(pressed(none)).to_have_attribute("aria-pressed", "false")
    # La cocher seule est une réponse, enregistrée et confirmée.
    pressed("3").click()
    pressed(none).click()
    expect(jeanne.get_by_role("status")).to_have_text("Réponse enregistrée")
    answer = Session.objects.get().participants.get(number=1).answers.get()
    assert answer.choices == [2]
    # Le serveur refuse de la combiner avec une autre proposition.
    mixed = jeanne.request.post(
        f"{base}/s/{session.code}/repondre/",
        data=json.dumps({"question": 0, "choices": [0, 2]}),
        headers={
            "Content-Type": "application/json",
            "X-CSRFToken": jeanne.locator("#phone").get_attribute("data-csrf") or "",
        },
    )
    assert mixed.status == 400
    answer.refresh_from_db()
    assert answer.choices == [2]
    # Notée comme une réponse : 2 cases bien traitées, pas v (Paul, sans réponse : -1).
    board.get_by_role("link", name="Résultats").click(timeout=LATE + 3000)
    rows = board.locator("#results tbody tr")
    expect(rows).to_have_text(["1DUPONT Jeanne22", "2MARTIN Paul-12", "3ÉLÈVE ZoéAbsent"])


COLORS = [
    ("Rouge", True),
    ("Vert", False),
    ("Bleu", True),
    ("Jaune", False),
    ("Orange", False),
    ("Violet", False),
    ("Gris", False),
]


@pytest.mark.spec("ETU-05")
def test_choices_shuffled_per_student_stable_and_scored_by_choice(
    teacher_page: Page, teacher, new_phone, base
):
    none = "Aucune de ces réponses n'est correcte"
    q = factories.question("Primaires ?", COLORS, multiple=True, none_of_these=True)
    session = factories.session(
        factories.quiz("Mélange", [q]),
        factories.group("L1 Sciences", STUDENTS),
        per_group=1,
        seconds=2 * SLOT,
    )
    board = teacher_page
    phones = [new_phone() for _ in STUDENTS]
    for phone, name in zip(phones, STUDENTS, strict=True):
        identify(phone, base, session.code, name)
    start(board, base, session)
    for phone in phones:
        expect(choices(phone)).to_have_count(len(COLORS) + 1)
    orders = [choices(phone).all_text_contents() for phone in phones]
    bank = [text for text, _ in COLORS]
    for order in orders:
        assert sorted(order[:-1]) == sorted(bank)
        assert order[-1] == none  # « Aucune… » reste en dernier (ETU-12)
    # Mélangées, et pas de la même façon pour chacun (7! ordres possibles).
    assert any(order[:-1] != bank for order in orders)
    assert len({tuple(order) for order in orders}) > 1
    # Stable : après un rechargement, et en revenant sur la session.
    jeanne, paul = phones[0], phones[1]
    jeanne.reload()
    expect(choices(jeanne)).to_have_text(orders[0])
    paul.goto(base + "/")
    paul.get_by_label("Code de session").fill(session.code)
    paul.get_by_role("button", name="Rejoindre").click()
    expect(choices(paul)).to_have_text(orders[1])
    # Une réponse désigne une proposition, pas sa place à l'écran.
    jeanne.get_by_role("button", name="Rouge").click()
    jeanne.get_by_role("button", name="Bleu").click()
    expect(jeanne.get_by_role("status")).to_have_text("Réponse enregistrée")
    paul.get_by_role("button", name="Vert").click()
    expect(paul.get_by_role("status")).to_have_text("Réponse enregistrée")
    participants = Session.objects.get().participants
    assert participants.get(number=1).answers.get().choices == [0, 2]
    assert participants.get(number=2).answers.get().choices == [1]
    board.get_by_role("link", name="Résultats").click(timeout=2 * LATE + 3000)
    rows = board.locator("#results tbody tr")
    # Jeanne : toutes les cases bien traitées ; Paul : Rouge, Vert, Bleu mal traitées.
    expect(rows).to_have_text(["1DUPONT Jeanne77", "2MARTIN Paul47", "3ÉLÈVE Zoé07"])


def by_question(phones: list[Page], prefix: str) -> Page:
    """Le téléphone dont la question du créneau a les propositions « prefix… »."""
    return next(p for p in phones if (choices(p).first.text_content() or "").startswith(prefix))


COUNTED = 3 * SLOT  # créneau des tests du décompte : plusieurs clics à y loger, même sur la CI
COUNTED_LATE = (COUNTED + 2) * 1000


@pytest.fixture
def counted_session(teacher) -> Session:
    qz = factories.numbered_quiz(3, multiple_at={2})
    return factories.session(
        qz, factories.group("L1 Sciences", STUDENTS), per_group=2, seconds=COUNTED
    )


@pytest.mark.spec("DER-04")
def test_board_counts_connected_who_answered_the_current_slot(
    teacher_page: Page, counted_session, new_phone, base
):
    session = counted_session
    board, jeanne, paul = teacher_page, new_phone(), new_phone()
    identify(jeanne, base, session.code, "DUPONT Jeanne")
    identify(paul, base, session.code, "MARTIN Paul")  # Zoé ne se connecte pas : n = 2
    start(board, base, session)
    band = board.locator("#band")
    expect(band).to_have_text(re.compile(r"Questions 1–2 sur 3 · 0:1[0-5] · 0 / 2 ont répondu$"))
    for phone in (jeanne, paul):
        expect(choices(phone)).to_have_count(2)
    single, multiple = (
        by_question([jeanne, paul], "Réponse 1"),
        by_question([jeanne, paul], "Réponse 2"),
    )
    choices(multiple).nth(0).click()
    expect(band).to_have_text(re.compile(r"· 1 / 2 ont répondu$"), timeout=2000)
    # Tout décocher efface la réponse (ETU-09) : elle ne compte plus.
    choices(multiple).nth(0).click()
    expect(choices(multiple).nth(0)).to_have_attribute("aria-pressed", "false")
    expect(band).to_have_text(re.compile(r"· 0 / 2 ont répondu$"), timeout=2000)
    choices(single).nth(0).click()
    expect(band).to_have_text(re.compile(r"· 1 / 2 ont répondu$"), timeout=2000)
    choices(multiple).nth(1).click()
    expect(band).to_have_text(re.compile(r"· 2 / 2 ont répondu$"), timeout=2000)
    # Créneau suivant : le décompte repart de zéro, pour la nouvelle question de chacun.
    expect(band).to_have_text(
        re.compile(r"Questions 1–2 sur 3 · 0:1[0-5] · 0 / 2 ont répondu$"), timeout=COUNTED_LATE
    )
    expect(choices(single).first).to_have_text("Réponse 2.a", timeout=2000)
    choices(single).nth(0).click()
    expect(band).to_have_text(re.compile(r"· 1 / 2 ont répondu$"), timeout=2000)
    expect(band).to_have_text(
        re.compile(r"Question 3 sur 3 · 0:1[0-5] · 0 / 2 ont répondu$"), timeout=COUNTED_LATE
    )


@pytest.mark.spec("DER-03")
def test_board_shows_neither_correction_nor_statistics_only_the_count(
    teacher_page: Page, counted_session, new_phone, base
):
    session = counted_session
    board, jeanne, paul = teacher_page, new_phone(), new_phone()
    identify(jeanne, base, session.code, "DUPONT Jeanne")
    identify(paul, base, session.code, "MARTIN Paul")
    start(board, base, session)
    for phone in (jeanne, paul):
        expect(choices(phone)).to_have_count(2)
        choices(phone).nth(1).click()  # une réponse fausse pour la question simple
        expect(phone.get_by_role("status")).to_have_text("Réponse enregistrée")
    band = board.locator("#band")
    expect(band).to_have_text(re.compile(r"· 2 / 2 ont répondu$"), timeout=2000)
    # Le seul chiffre de réponses est le décompte : ni correction, ni pourcentage, ni répartition.
    shown = board.locator("body").inner_text()
    for forbidden in ("Réponse", "%", "correct", "juste", "faux", "fausse", "bonne", "note"):
        assert forbidden not in shown
    assert re.findall(r"\d+ / \d+", band.inner_text()) == ["2 / 2"]
    state = json.loads(
        board.request.get(f"{base}/enseignant/sessions/{session.code}/etat.json").text()
    )
    assert set(state) == {
        "phase",
        "remaining",
        "first",
        "last",
        "count",
        "questions",
        "answered",
        "present",
    }
    assert {key for q in state["questions"] for key in q} == {"color", "shape", "text", "multiple"}


ROOMY = 2 * SLOT  # créneau des tests ci-dessous : une identification complète doit y tenir
ROOMY_LATE = (ROOMY + 2) * 1000


@pytest.fixture
def blank_session(teacher) -> Session:
    """Une simple puis une multiple, une par créneau ; non-réponse (v) distincte d'une erreur (m)."""
    qz = factories.quiz(
        "Non-réponses",
        [
            factories.question(
                "A", [("A.ok", True), ("A.ko", False)], scoring="b=2,m=-1,v=0.5", ordered=True
            ),
            factories.question(
                "B",
                [("B.ok", True), ("B.ko", False)],
                multiple=True,
                scoring="b=2,m=-1,v=0.5",
                ordered=True,
            ),
        ],
    )
    return factories.session(
        qz, factories.group("L1 Sciences", STUDENTS), per_group=1, seconds=ROOMY
    )


def results_rows(board: Page, base: str, session: Session):
    board.goto(f"{base}/enseignant/sessions/{session.code}/resultats/")
    return board.locator("#results tbody tr")


@pytest.mark.spec("ETU-08")
def test_late_student_joins_running_session_missed_slots_are_blank(
    teacher_page: Page, blank_session, new_phone, base
):
    session = blank_session
    board = teacher_page
    start(board, base, session)
    expect(board.locator("#band")).to_have_text(re.compile(r"Question 2 sur 2"), timeout=ROOMY_LATE)
    # Paul arrive pendant le 2e créneau : il rejoint comme les autres et répond aussitôt.
    paul = new_phone()
    identify(paul, base, session.code, "MARTIN Paul")
    expect(paul.locator("#color")).to_have_text("Couleur 1")
    expect(choices(paul)).to_have_text(["B.ok", "B.ko"])
    expect(paul.get_by_text("En attente du démarrage")).to_be_hidden()
    choices(paul).nth(0).click()
    expect(paul.get_by_role("status")).to_have_text("Réponse enregistrée")
    expect(paul.get_by_text("Session terminée.")).to_be_visible(timeout=ROOMY_LATE)
    # Le créneau manqué compte comme non-réponse : 0,5 (v) + 4 (multiple, b par case) = 4,5 sur 6.
    rows = results_rows(board, base, session)
    expect(rows).to_have_text(["1DUPONT JeanneAbsent", "2MARTIN Paul4,56", "3ÉLÈVE ZoéAbsent"])


@pytest.mark.spec("ETU-09")
def test_erase_answer_until_end_counts_as_blank(
    teacher_page: Page, blank_session, new_phone, base
):
    session = blank_session
    board, jeanne = teacher_page, new_phone()
    identify(jeanne, base, session.code, "DUPONT Jeanne")
    start(board, base, session)
    erase = jeanne.get_by_role("button", name="Effacer ma réponse")
    status = jeanne.get_by_role("status")
    # Question simple : bouton inactif tant que rien n'est choisi.
    expect(choices(jeanne)).to_have_text(["A.ok", "A.ko"])
    expect(erase).to_be_visible()
    expect(erase).to_be_disabled()
    choices(jeanne).nth(1).click()
    expect(status).to_have_text("Réponse enregistrée")
    expect(erase).to_be_enabled()
    erase.click()
    expect(status).to_have_text("Réponse effacée")
    expect(jeanne.locator('#choices button[aria-pressed="true"]')).to_have_count(0)
    expect(erase).to_be_disabled()
    answers = Session.objects.get().participants.get().answers
    assert answers.get(question=0).choices == []
    jeanne.reload()
    expect(choices(jeanne)).to_have_text(["A.ok", "A.ko"])
    expect(jeanne.locator('#choices button[aria-pressed="true"]')).to_have_count(0)
    expect(erase).to_be_disabled()
    # Question multiple : pas de bouton, décocher toutes les cases revient au même.
    expect(choices(jeanne)).to_have_text(["B.ok", "B.ko"], timeout=ROOMY_LATE)
    expect(erase).to_be_hidden()
    choices(jeanne).nth(1).click()
    expect(status).to_have_text("Réponse enregistrée")
    choices(jeanne).nth(1).click()
    expect(status).to_have_text("Réponse effacée")
    assert answers.get(question=1).choices == []
    # Après la fin du créneau, l'effacement est refusé comme toute réponse (ETU-07).
    choices(jeanne).nth(0).click()
    expect(status).to_have_text("Réponse enregistrée")
    expect(jeanne.get_by_text("Session terminée.")).to_be_visible(timeout=ROOMY_LATE)
    late = jeanne.request.post(
        f"{base}/s/{session.code}/repondre/",
        data=json.dumps({"question": 1, "choices": []}),
        headers={
            "Content-Type": "application/json",
            "X-CSRFToken": jeanne.locator("#phone").get_attribute("data-csrf") or "",
        },
    )
    assert late.status == 409
    assert answers.get(question=1).choices == [0]
    # Effacée = non-réponse (v = 0,5), pas une erreur (m = -1) : 0,5 + 4 = 4,5 sur 6.
    rows = results_rows(board, base, session)
    expect(rows).to_have_text(["1DUPONT Jeanne4,56", "2MARTIN PaulAbsent", "3ÉLÈVE ZoéAbsent"])
