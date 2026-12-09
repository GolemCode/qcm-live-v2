import pytest
from playwright.sync_api import Page, expect

from roster.models import Group, Student
from tests import factories

pytestmark = pytest.mark.django_db(transaction=True)


def import_group(page: Page, base: str, name: str, content: str, tmp_path) -> None:
    path = tmp_path / "groupe.csv"
    path.write_text(content, encoding="utf-8")
    page.goto(base + "/enseignant/groupes/importer/")
    page.get_by_label("Nom du groupe").fill(name)
    page.get_by_label("Fichier CSV").set_input_files(path)
    page.get_by_role("button", name="Importer").click()


@pytest.mark.spec("GRP-01")
@pytest.mark.spec("GRP-05")
def test_import_shows_students_by_number(teacher_page: Page, base, tmp_path):
    page = teacher_page
    import_group(
        page,
        base,
        "L1 Sciences",
        "n°;numéro étudiant;nom\n12;0021904567;DUPONT Jeanne\n3;;MARTIN Paul\n",
        tmp_path,
    )
    expect(page.get_by_role("heading", name="L1 Sciences")).to_be_visible()
    rows = page.locator("tbody tr")
    expect(rows).to_have_text(["3MARTIN Paul", "120021904567DUPONT Jeanne"])
    page.goto(base + "/enseignant/groupes/")
    expect(page.get_by_role("link", name="L1 Sciences")).to_be_visible()


@pytest.mark.spec("GRP-05")
def test_seventy_students_at_most(teacher_page: Page, base, tmp_path):
    rows = "".join(f"{i};;Étudiant {i}\n" for i in range(1, 72))
    import_group(teacher_page, base, "Trop", "n°;numéro étudiant;nom\n" + rows, tmp_path)
    expect(teacher_page.get_by_role("alert")).to_contain_text("71 étudiants : 70 au plus")
    assert not Group.objects.exists()


@pytest.mark.spec("GRP-02")
def test_invalid_csv_refused_entirely_with_lines(teacher_page: Page, base, tmp_path):
    page = teacher_page
    bad = "n°;numéro étudiant;nom\n1;;A\n1;;B\n2;x;\nseul\n"
    import_group(page, base, "G", bad, tmp_path)
    alert = page.get_by_role("alert")
    expect(alert).to_contain_text("Ligne 3 : n° 1 en double.")
    expect(alert).to_contain_text("Ligne 4 : nom vide ou invalide.")
    expect(alert).to_contain_text("Ligne 5 : format incorrect")
    import_group(page, base, "G", "1;;A\n", tmp_path)
    expect(page.get_by_role("alert")).to_contain_text("en-tête attendu")
    import_group(page, base, "G", "n°;numéro étudiant;nom\n", tmp_path)
    expect(page.get_by_role("alert")).to_contain_text("aucun étudiant")
    assert not Group.objects.exists()
    import_group(page, base, "G", "n°;numéro étudiant;nom\n1;;A\n", tmp_path)
    import_group(page, base, "G", "n°;numéro étudiant;nom\n1;;A\n", tmp_path)
    expect(page.get_by_text("Un groupe porte déjà ce nom.")).to_be_visible()
    assert Group.objects.count() == 1


@pytest.mark.spec("GRP-02")
def test_very_long_line_refused_without_server_error(teacher_page: Page, base, tmp_path):
    page = teacher_page
    content = "n°;numéro étudiant;nom\n1;;A\n2;;" + "B" * 200_000 + "\n"
    import_group(page, base, "Long", content, tmp_path)
    expect(page.get_by_role("alert")).to_contain_text("Ligne 3 : champ trop long")
    assert not Group.objects.exists()


@pytest.mark.spec("GRP-03")
def test_delete_group_after_confirmation_then_reimport(teacher_page: Page, base, tmp_path):
    page = teacher_page
    doomed = factories.group("L1 Sciences", ["Ana", "Bob"])
    factories.group("L2 Maths", ["Chloé"])
    session = factories.session(
        factories.quiz("Q", [factories.question("?", [("a", True), ("b", False)])]), doomed
    )
    page.goto(base + "/enseignant/groupes/")
    page.get_by_role("link", name="L1 Sciences").click()
    expect(page.get_by_role("link", name="Supprimer le groupe")).to_be_visible()
    page.get_by_role("link", name="Supprimer le groupe").click()
    expect(page.get_by_role("heading", name="Supprimer le groupe ?")).to_be_visible()
    expect(page.locator("main")).to_contain_text("L1 Sciences")
    # Rien n'est supprimé avant la confirmation.
    page.get_by_role("link", name="Annuler").click()
    expect(page.get_by_role("heading", name="L1 Sciences")).to_be_visible()
    assert Group.objects.filter(pk=doomed.pk).exists()
    page.get_by_role("link", name="Supprimer le groupe").click()
    page.get_by_role("button", name="Supprimer").click()
    expect(page).to_have_url(base + "/enseignant/groupes/")
    expect(page.get_by_role("link", name="L1 Sciences")).to_have_count(0)
    expect(page.get_by_role("link", name="L2 Maths")).to_be_visible()
    assert not Group.objects.filter(pk=doomed.pk).exists()
    assert not Student.objects.filter(group_id=doomed.pk).exists()
    # La session déjà lancée garde sa liste figée.
    session.refresh_from_db()
    assert [s["name"] for s in session.students] == ["Ana", "Bob"]
    # Pour corriger la liste, il réimporte le groupe sous le même nom.
    import_group(page, base, "L1 Sciences", "n°;numéro étudiant;nom\n1;;Ana\n2;;Bruno\n", tmp_path)
    expect(page.get_by_role("heading", name="L1 Sciences")).to_be_visible()
    expect(page.locator("tbody tr")).to_have_text(["1Ana", "2Bruno"])
