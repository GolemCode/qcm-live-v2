import pytest
from playwright.sync_api import Page, expect

from quiz.models import Question, Quiz
from tests import factories

pytestmark = pytest.mark.django_db(transaction=True)


def fill_question(page: Page, base: str, kind: str, text: str, choices, scoring="") -> None:
    page.goto(base + "/enseignant/banque/questions/nouvelle/")
    page.get_by_label(kind).check()
    page.get_by_label("Énoncé").fill(text)
    page.get_by_label("Barème (AMC)").fill(scoring)
    for i, (label, ok, *points) in enumerate(choices, 1):
        page.get_by_label(f"Proposition {i}", exact=True).fill(label)
        page.get_by_label(f"Juste {i}", exact=True).set_checked(ok)
        if points:
            page.get_by_label(f"Points {i}", exact=True).fill(points[0])
    page.get_by_role("button", name="Enregistrer").click()


@pytest.mark.spec("BAN-01")
def test_simple_question_exactly_one_right(teacher_page: Page, base):
    page = teacher_page
    fill_question(page, base, "Choix simple", "2 + 2 ?", [("3", True), ("4", True)])
    expect(page.get_by_role("alert")).to_contain_text("exactement une proposition juste")
    fill_question(page, base, "Choix simple", "Seule ?", [("Une", True)])
    expect(page.get_by_role("alert")).to_contain_text("de 2 à 8 propositions")
    fill_question(page, base, "Choix simple", "2 + 2 ?", [("3", False), ("4", True), ("5", False)])
    expect(page).to_have_url(base + "/enseignant/banque/")
    card = page.locator(".card", has_text="2 + 2 ?")
    expect(card).to_contain_text("Choix simple")
    expect(card.locator("li")).to_have_text(["3", "4 (juste)", "5"])
    assert Question.objects.get().kind == Question.SINGLE


@pytest.mark.spec("BAN-02")
def test_multiple_question_at_least_one_right(teacher_page: Page, base):
    page = teacher_page
    fill_question(page, base, "Choix multiple", "Pairs ?", [("1", False), ("3", False)])
    expect(page.get_by_role("alert")).to_contain_text("au moins une proposition juste")
    fill_question(page, base, "Choix multiple", "Pairs ?", [("2", True), ("4", True), ("5", False)])
    card = page.locator(".card", has_text="Pairs ?")
    expect(card).to_contain_text("Choix multiple")
    expect(card.locator("li")).to_have_text(["2 (juste)", "4 (juste)", "5"])


@pytest.mark.spec("BAN-03")
def test_quiz_title_and_checked_questions_in_bank_order(teacher_page: Page, base):
    page = teacher_page
    first = factories.question("Première", [("a", True), ("b", False)])
    factories.question("Deuxième", [("a", True), ("b", False)])
    third = factories.question("Troisième", [("a", True), ("b", False)])
    page.goto(base + "/enseignant/banque/qcm/nouveau/")
    page.get_by_label("Titre").fill("Sans question")
    page.get_by_role("button", name="Enregistrer").click()
    expect(page.get_by_text("Cochez au moins une question.")).to_be_visible()
    page.get_by_label("Troisième").check()
    page.get_by_label("Première").check()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page.get_by_role("heading", name="Sans question")).to_be_visible()
    expect(page.locator("main ol li")).to_have_text(["Première", "Troisième"])
    assert [q.pk for q in Quiz.objects.get().ordered_questions()] == [first.pk, third.pk]
    # Un QCM sans question n'est pas proposé au lancement.
    Quiz.objects.create(title="Vide")
    page.goto(base + "/enseignant/sessions/lancer/")
    expect(page.get_by_label("QCM").locator("option:not([value=''])")).to_have_text(
        ["Sans question"]
    )


@pytest.mark.spec("BAR-01")
def test_scoring_directives_and_choice_points(teacher_page: Page, base):
    page = teacher_page
    fill_question(page, base, "Choix simple", "Q", [("a", True), ("b", False)], "b=2,x=1")
    expect(page.get_by_text("Directive inconnue : « x=1 ».")).to_be_visible()
    fill_question(page, base, "Choix simple", "Q", [("a", True), ("b", False)], "b=1+1")
    expect(page.get_by_text("Valeur non numérique : « b=1+1 ».")).to_be_visible()
    fill_question(page, base, "Choix multiple", "M", [("a", True, "2"), ("b", False)])
    expect(page.get_by_role("alert")).to_contain_text("Seule une question simple")
    fill_question(page, base, "Choix simple", "Q", [("a", True), ("b", False, "-2")], "b=2,m=-0.5")
    expect(page.locator(".card", has_text="Q")).to_contain_text("barème b=2,m=-0.5")
    question = Question.objects.get()
    assert question.scoring == "b=2,m=-0.5"
    assert [str(c.points) for c in question.choices.all()] == ["None", "-2.000"]


@pytest.mark.spec("BAN-14")
def test_quizzes_sorted_by_title_ignoring_case_and_accents(teacher_page: Page, base):
    page = teacher_page
    q = factories.question("Q", [("a", True), ("b", False)])
    # « effet » entre « Écologie » et « Électricité » : accents conservés, il passerait avant.
    for title in ["zoologie", "Écologie", "Biologie", "algèbre", "Électricité", "effet"]:
        factories.quiz(title, [q])
    expected = ["algèbre", "Biologie", "Écologie", "effet", "Électricité", "zoologie"]
    page.goto(base + "/enseignant/banque/qcm/")
    expect(page.locator("main ul li")).to_have_text(expected)
    page.goto(base + "/enseignant/sessions/lancer/")
    expect(page.get_by_label("QCM").locator("option:not([value=''])")).to_have_text(expected)
