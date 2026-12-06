import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.django_db(transaction=True)


def no_horizontal_scroll(page: Page) -> bool:
    return page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


@pytest.mark.spec("GEN-01")
def test_home_on_pc_and_phone_without_horizontal_scroll(page: Page, new_phone, base):
    page.goto(base + "/")
    expect(page.get_by_role("heading", name="Rejoindre une session")).to_be_visible()
    assert no_horizontal_scroll(page)
    phone = new_phone()
    phone.goto(base + "/")
    expect(phone.get_by_label("Code de session")).to_be_visible()
    assert no_horizontal_scroll(phone)


@pytest.mark.spec("ENS-01")
def test_login_redirect_wrong_password_and_logout(page: Page, teacher, base):
    page.goto(base + "/enseignant/")
    expect(page).to_have_url(base + "/connexion/?next=/enseignant/")
    page.get_by_label("Identifiant").fill("prof")
    page.get_by_label("Mot de passe").fill("faux")
    page.get_by_role("button", name="Se connecter").click()
    expect(page.get_by_role("alert")).to_have_text("Identifiant ou mot de passe incorrect.")
    page.get_by_label("Mot de passe").fill("mot-de-passe-fictif")
    page.get_by_role("button", name="Se connecter").click()
    expect(page.get_by_role("heading", name="Espace enseignant")).to_be_visible()
    page.get_by_role("button", name="Se déconnecter").click()
    page.goto(base + "/enseignant/banque/")
    expect(page).to_have_url(base + "/connexion/?next=/enseignant/banque/")
