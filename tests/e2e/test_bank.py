import pytest
from playwright.sync_api import Page, expect

from quiz.models import Question, Quiz
from tests import factories
from tests.e2e.conftest import STUDENTS, identify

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
    expect(page.locator("main ol li .statement")).to_have_text(["Première", "Troisième"])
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


NONE = "Aucune de ces réponses n'est correcte"
NONE_BOX = f"Proposer « {NONE} »"


@pytest.mark.spec("BAN-09")
def test_none_of_these_checkbox_for_multiple_questions(teacher_page: Page, base):
    page = teacher_page
    page.goto(base + "/enseignant/banque/questions/nouvelle/")
    expect(page.get_by_label(NONE_BOX)).not_to_be_checked()
    # Sans la case, une question multiple a au moins une proposition juste.
    fill_question(page, base, "Choix multiple", "Pairs ?", [("1", False), ("3", False)])
    expect(page.get_by_role("alert")).to_contain_text("au moins une proposition juste")
    # Avec la case, « Aucune… » est juste quand aucune autre ne l'est.
    page.get_by_label(NONE_BOX).check()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page).to_have_url(base + "/enseignant/banque/")
    card = page.locator(".card", has_text="Pairs ?")
    expect(card.locator("li")).to_have_text(["1", "3", f"{NONE} (juste)"])
    # Elle reste en dernier et n'est pas juste si une autre l'est ; hors des 8 propositions.
    eight = [(str(i), i == 2) for i in range(1, 9)]
    fill_question(page, base, "Choix multiple", "Huit ?", eight)
    expect(page).to_have_url(base + "/enseignant/banque/")
    page.locator(".card", has_text="Huit ?").get_by_role("link", name="Modifier").click()
    expect(page.get_by_label(NONE_BOX)).not_to_be_checked()
    page.get_by_label(NONE_BOX).check()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page).to_have_url(base + "/enseignant/banque/")
    labels = [str(i) for i in range(1, 9)]
    labels[1] = "2 (juste)"
    expect(page.locator(".card", has_text="Huit ?").locator("li")).to_have_text([*labels, NONE])
    page.locator(".card", has_text="Huit ?").get_by_role("link", name="Modifier").click()
    expect(page.get_by_label(NONE_BOX)).to_be_checked()
    # Une question simple ne la propose pas.
    page.get_by_label("Choix simple").check()
    page.get_by_role("button", name="Enregistrer").click()
    alert = page.get_by_role("alert")
    expect(alert).to_contain_text(f"Seule une question multiple propose « {NONE} »")
    assert [q.none_of_these for q in Question.objects.order_by("pk")] == [True, True]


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


def edit_question(page: Page, base: str, text: str) -> None:
    page.goto(base + "/enseignant/banque/")
    link = page.locator(".card", has_text=text).get_by_role("link", name="Modifier")
    expect(link).to_be_visible()
    link.click()


@pytest.mark.spec("BAN-04")
def test_question_shared_between_quizzes(teacher_page: Page, base):
    page = teacher_page
    factories.question("Partagée", [("a", True), ("b", False)])
    factories.question("Seule", [("a", True), ("b", False)])
    for title, checked in [("Premier", ["Partagée"]), ("Second", ["Seule", "Partagée"])]:
        page.goto(base + "/enseignant/banque/qcm/nouveau/")
        page.get_by_label("Titre").fill(title)
        for label in checked:
            page.get_by_label(label).check()
        page.get_by_role("button", name="Enregistrer").click()
        expect(page.get_by_role("heading", name=title)).to_be_visible()
    assert Question.objects.filter(text="Partagée").count() == 1
    # Une seule question : la modifier change les deux QCM.
    edit_question(page, base, "Partagée")
    page.get_by_label("Énoncé").fill("Partagée, modifiée")
    page.get_by_role("button", name="Enregistrer").click()
    expect(page).to_have_url(base + "/enseignant/banque/")
    shared = ["Partagée, modifiée"]
    for title, expected in [("Premier", shared), ("Second", [*shared, "Seule"])]:
        page.goto(base + f"/enseignant/banque/qcm/{Quiz.objects.get(title=title).pk}/")
        expect(page.locator("main ol li .statement")).to_have_text(expected)


@pytest.mark.spec("BAN-05")
def test_edit_question_same_rules_as_creation(teacher_page: Page, base):
    page = teacher_page
    q = factories.question("Capitale ?", [("Lyon", False), ("Paris", True), ("Nice", False)])
    q.choices.filter(text="Lyon").update(points="-1")
    Question.objects.filter(pk=q.pk).update(scoring="b=2")
    session = factories.session(factories.quiz("Géographie", [q]), factories.group("G", ["Ana"]))
    edit_question(page, base, "Capitale ?")
    # Le formulaire montre la question telle qu'enregistrée, barème compris.
    expect(page.get_by_role("heading", name="Modifier la question")).to_be_visible()
    expect(page.get_by_label("Choix simple")).to_be_checked()
    expect(page.get_by_label("Énoncé")).to_have_value("Capitale ?")
    expect(page.get_by_label("Barème (AMC)")).to_have_value("b=2")
    expect(page.get_by_label("Proposition 3", exact=True)).to_have_value("Nice")
    expect(page.get_by_label("Juste 2", exact=True)).to_be_checked()
    expect(page.get_by_label("Points 1", exact=True)).to_have_value("-1.000")
    # Mêmes règles qu'à la création.
    page.get_by_label("Juste 1", exact=True).check()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page.get_by_role("alert")).to_contain_text("exactement une proposition juste")
    page.get_by_label("Barème (AMC)").fill("b=2,x=1")
    page.get_by_role("button", name="Enregistrer").click()
    expect(page.get_by_text("Directive inconnue : « x=1 ».")).to_be_visible()
    # Type, énoncé, propositions, bonnes réponses et barème changent.
    page.get_by_label("Choix multiple").check()
    page.get_by_label("Énoncé").fill("Villes de France ?")
    page.get_by_label("Barème (AMC)").fill("b=3,m=-1")
    page.get_by_label("Points 1", exact=True).fill("")
    page.get_by_label("Proposition 2", exact=True).fill("Berlin")
    page.get_by_label("Juste 2", exact=True).uncheck()
    page.get_by_label("Proposition 3", exact=True).fill("")
    page.get_by_label("Proposition 4", exact=True).fill("Marseille")
    page.get_by_label("Juste 4", exact=True).check()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page).to_have_url(base + "/enseignant/banque/")
    card = page.locator(".card", has_text="Villes de France ?")
    expect(card).to_contain_text("Choix multiple · barème b=3,m=-1")
    expect(card.locator("li")).to_have_text(["Lyon (juste)", "Berlin", "Marseille (juste)"])
    expect(page.locator(".card")).to_have_count(1)
    q.refresh_from_db()
    assert q.kind == Question.MULTIPLE
    assert [(c.text, c.correct, c.points) for c in q.choices.all()] == [
        ("Lyon", True, None),
        ("Berlin", False, None),
        ("Marseille", True, None),
    ]
    # La session déjà lancée garde sa copie figée.
    session.refresh_from_db()
    assert session.questions[0]["text"] == "Capitale ?"
    assert [c["text"] for c in session.questions[0]["choices"]] == ["Lyon", "Paris", "Nice"]


def open_quiz(page: Page, base: str, title: str) -> None:
    page.goto(base + "/enseignant/banque/qcm/")
    page.get_by_role("link", name=title).click()
    expect(page.get_by_role("heading", name=title)).to_be_visible()


@pytest.mark.spec("BAN-06")
def test_edit_quiz_title_questions_and_order(teacher_page: Page, base):
    page = teacher_page
    first = factories.question("Première", [("a", True), ("b", False)])
    second = factories.question("Deuxième", [("a", True), ("b", False)])
    third = factories.question("Troisième", [("a", True), ("b", False)])
    qz = factories.quiz("Révisions", [third, first])
    other = factories.quiz("Autre", [first])
    session = factories.session(qz, factories.group("G", ["Ana"]))
    open_quiz(page, base, "Révisions")
    link = page.get_by_role("link", name="Modifier le QCM")
    expect(link).to_be_visible()
    link.click()
    # Le formulaire montre le QCM tel qu'enregistré.
    expect(page.get_by_role("heading", name="Modifier le QCM")).to_be_visible()
    expect(page.get_by_label("Titre")).to_have_value("Révisions")
    expect(page.get_by_label("Première")).to_be_checked()
    expect(page.get_by_label("Deuxième")).not_to_be_checked()
    expect(page.get_by_label("Troisième")).to_be_checked()
    # Titre et questions changent ; la question gardée reste en tête, l'ajout va à la fin.
    page.get_by_label("Titre").fill("Révisions de juin")
    page.get_by_label("Première").uncheck()
    page.get_by_label("Deuxième").check()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page.get_by_role("heading", name="Révisions de juin")).to_be_visible()
    expect(page.locator("main ol li .statement")).to_have_text(["Troisième", "Deuxième"])
    qz.refresh_from_db()
    assert qz.title == "Révisions de juin"
    assert [q.pk for q in qz.ordered_questions()] == [third.pk, second.pk]
    assert Quiz.objects.count() == 2
    # Les autres QCM et la session déjà lancée ne changent pas.
    assert [q.pk for q in other.ordered_questions()] == [first.pk]
    session.refresh_from_db()
    assert [q["text"] for q in session.questions] == ["Troisième", "Première"]


@pytest.mark.spec("CMP-04")
def test_edit_quiz_keeps_order_and_appends_in_bank_order(teacher_page: Page, base):
    page = teacher_page
    first = factories.question("Première", [("a", True), ("b", False)])
    second = factories.question("Deuxième", [("a", True), ("b", False)])
    third = factories.question("Troisième", [("a", True), ("b", False)])
    fourth = factories.question("Quatrième", [("a", True), ("b", False)])
    qz = factories.quiz("Mélange", [fourth, second])
    page.goto(base + f"/enseignant/banque/qcm/{qz.pk}/modifier/")
    # On coche deux questions : elles vont à la fin, dans l'ordre de la banque.
    page.get_by_label("Troisième").check()
    page.get_by_label("Première").check()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page.get_by_role("heading", name="Mélange")).to_be_visible()
    expect(page.locator("main ol li .statement")).to_have_text(
        ["Quatrième", "Deuxième", "Première", "Troisième"]
    )
    assert [q.pk for q in qz.ordered_questions()] == [fourth.pk, second.pk, first.pk, third.pk]


@pytest.mark.spec("CMP-04")
def test_compose_by_checkboxes_without_rank(teacher_page: Page, base):
    page = teacher_page
    factories.question("Première", [("a", True), ("b", False)])
    factories.question("Deuxième", [("a", True), ("b", False)])
    qz = factories.quiz("Composé", list(Question.objects.all()))
    for url in ["/enseignant/banque/qcm/nouveau/", f"/enseignant/banque/qcm/{qz.pk}/modifier/"]:
        page.goto(base + url)
        # Une case par question de la banque, aucun rang à saisir.
        expect(page.get_by_role("checkbox")).to_have_count(2)
        expect(page.get_by_role("spinbutton")).to_have_count(0)
        expect(page.get_by_role("textbox")).to_have_count(1)
    # Au moins une case cochée, à la modification aussi.
    page.get_by_label("Première").uncheck()
    page.get_by_label("Deuxième").uncheck()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page.get_by_text("Cochez au moins une question.")).to_be_visible()
    assert qz.items.count() == 2


@pytest.mark.spec("CMP-05")
def test_remove_question_from_one_quiz_only(teacher_page: Page, base):
    page = teacher_page
    shared = factories.question("Partagée", [("a", True), ("b", False)])
    kept = factories.question("Gardée", [("a", True), ("b", False)])
    factories.quiz("Premier", [shared, kept])
    second = factories.quiz("Second", [shared])
    open_quiz(page, base, "Premier")
    item = page.locator("main ol li", has_text="Partagée")
    button = item.get_by_role("button", name="Retirer du QCM")
    expect(button).to_be_visible()
    button.click()
    expect(page.get_by_role("heading", name="Premier")).to_be_visible()
    expect(page.locator("main ol li .statement")).to_have_text(["Gardée"])
    # Elle reste dans la banque et dans l'autre QCM.
    assert Question.objects.filter(pk=shared.pk).exists()
    assert [q.pk for q in second.ordered_questions()] == [shared.pk]
    page.goto(base + "/enseignant/banque/")
    expect(page.locator(".card", has_text="Partagée")).to_have_count(1)
    open_quiz(page, base, "Second")
    expect(page.locator("main ol li .statement")).to_have_text(["Partagée"])


@pytest.mark.spec("BAN-07")
def test_delete_question_after_confirmation_names_quizzes(teacher_page: Page, base):
    page = teacher_page
    doomed = factories.question("Condamnée", [("a", True), ("b", False)])
    kept = factories.question("Gardée", [("a", True), ("b", False)])
    first = factories.quiz("Premier", [doomed, kept])
    second = factories.quiz("Second", [doomed])
    factories.quiz("Étranger", [kept])
    session = factories.session(first, factories.group("G", ["Ana"]))
    page.goto(base + "/enseignant/banque/")
    card = page.locator(".card", has_text="Condamnée")
    expect(card.get_by_role("link", name="Supprimer")).to_be_visible()
    card.get_by_role("link", name="Supprimer").click()
    # La page de confirmation nomme les QCM qui l'utilisent, et eux seuls.
    expect(page.get_by_role("heading", name="Supprimer la question ?")).to_be_visible()
    expect(page.locator("main")).to_contain_text("Condamnée")
    expect(page.locator("main ul.quizzes li")).to_have_text(["Premier", "Second"])
    # Rien n'est supprimé avant la confirmation.
    page.get_by_role("link", name="Annuler").click()
    expect(page).to_have_url(base + "/enseignant/banque/")
    assert Question.objects.filter(pk=doomed.pk).exists()
    card.get_by_role("link", name="Supprimer").click()
    page.get_by_role("button", name="Supprimer").click()
    expect(page).to_have_url(base + "/enseignant/banque/")
    expect(page.locator(".card", has_text="Condamnée")).to_have_count(0)
    expect(page.locator(".card", has_text="Gardée")).to_have_count(1)
    assert not Question.objects.filter(pk=doomed.pk).exists()
    # Elle est retirée des QCM, qui gardent leurs autres questions.
    assert [q.pk for q in first.ordered_questions()] == [kept.pk]
    assert second.ordered_questions() == []
    open_quiz(page, base, "Premier")
    expect(page.locator("main ol li .statement")).to_have_text(["Gardée"])
    # La session déjà lancée garde sa copie figée.
    session.refresh_from_db()
    assert [q["text"] for q in session.questions] == ["Condamnée", "Gardée"]


@pytest.mark.spec("BAN-07")
def test_unused_question_confirmation_says_so(teacher_page: Page, base):
    page = teacher_page
    q = factories.question("Seule", [("a", True), ("b", False)])
    page.goto(base + f"/enseignant/banque/questions/{q.pk}/supprimer/")
    expect(page.locator("main")).to_contain_text("Aucun QCM n'utilise cette question.")
    assert Question.objects.filter(pk=q.pk).exists()


@pytest.mark.spec("BAN-08")
def test_delete_quiz_after_confirmation_keeps_questions(teacher_page: Page, base):
    page = teacher_page
    first = factories.question("Première", [("a", True), ("b", False)])
    second = factories.question("Deuxième", [("a", True), ("b", False)])
    doomed = factories.quiz("Condamné", [first, second])
    other = factories.quiz("Autre", [first])
    session = factories.session(doomed, factories.group("G", ["Ana"]))
    open_quiz(page, base, "Condamné")
    expect(page.get_by_role("link", name="Supprimer le QCM")).to_be_visible()
    page.get_by_role("link", name="Supprimer le QCM").click()
    expect(page.get_by_role("heading", name="Supprimer le QCM ?")).to_be_visible()
    expect(page.locator("main")).to_contain_text("Condamné")
    # Rien n'est supprimé avant la confirmation.
    page.get_by_role("link", name="Annuler").click()
    expect(page.get_by_role("heading", name="Condamné")).to_be_visible()
    assert Quiz.objects.filter(pk=doomed.pk).exists()
    page.get_by_role("link", name="Supprimer le QCM").click()
    page.get_by_role("button", name="Supprimer").click()
    expect(page).to_have_url(base + "/enseignant/banque/qcm/")
    expect(page.get_by_role("link", name="Condamné")).to_have_count(0)
    expect(page.get_by_role("link", name="Autre")).to_be_visible()
    assert not Quiz.objects.filter(pk=doomed.pk).exists()
    # Ses questions restent dans la banque et dans les autres QCM.
    assert Question.objects.count() == 2
    assert [q.pk for q in other.ordered_questions()] == [first.pk]
    page.goto(base + "/enseignant/banque/")
    expect(page.locator(".card .statement")).to_have_text(["Première", "Deuxième"])
    session.refresh_from_db()
    assert session.quiz_title == "Condamné"
    assert [q["text"] for q in session.questions] == ["Première", "Deuxième"]


ORDERED_BOX = "Ne pas mélanger les propositions"


@pytest.mark.spec("BAN-10")
def test_ordered_question_keeps_bank_order_on_phones(teacher_page: Page, new_phone, base):
    page = teacher_page
    page.goto(base + "/enseignant/banque/questions/nouvelle/")
    expect(page.get_by_label(ORDERED_BOX)).not_to_be_checked()
    page.get_by_label("Choix simple").check()
    page.get_by_label("Énoncé").fill("Première étape ?")
    eight = [f"Étape {i}" for i in range(1, 9)]
    for i, text in enumerate(eight, 1):
        page.get_by_label(f"Proposition {i}", exact=True).fill(text)
    page.get_by_label("Juste 1", exact=True).check()
    page.get_by_label(ORDERED_BOX).check()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page).to_have_url(base + "/enseignant/banque/")
    question = Question.objects.get()
    assert question.ordered
    # L'option se modifie (BAN-05).
    page.locator(".card", has_text="Première étape ?").get_by_role("link", name="Modifier").click()
    expect(page.get_by_label(ORDERED_BOX)).to_be_checked()
    page.get_by_label(ORDERED_BOX).uncheck()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page).to_have_url(base + "/enseignant/banque/")
    question.refresh_from_db()
    assert not question.ordered
    page.locator(".card", has_text="Première étape ?").get_by_role("link", name="Modifier").click()
    expect(page.get_by_label(ORDERED_BOX)).not_to_be_checked()
    page.get_by_label(ORDERED_BOX).check()
    page.get_by_role("button", name="Enregistrer").click()
    expect(page).to_have_url(base + "/enseignant/banque/")
    question.refresh_from_db()
    assert question.ordered
    # Sur chaque téléphone, l'ordre de la banque.
    session = factories.session(
        factories.quiz("Ordre fixe", [question]),
        factories.group("L1 Sciences", STUDENTS),
        per_group=1,
        seconds=10,
    )
    phones = [new_phone() for _ in STUDENTS]
    for phone, name in zip(phones, STUDENTS, strict=True):
        identify(phone, base, session.code, name)
    page.goto(f"{base}/enseignant/sessions/{session.code}/")
    page.get_by_role("button", name="Démarrer").click()
    for phone in phones:
        expect(phone.locator("#choices button")).to_have_text(eight)
