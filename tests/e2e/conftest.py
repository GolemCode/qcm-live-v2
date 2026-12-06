from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from django.contrib.auth.models import User
from django.test import Client
from playwright.sync_api import Browser, BrowserContext, Page, Playwright

STUDENTS = ["DUPONT Jeanne", "MARTIN Paul", "ÉLÈVE Zoé"]


@pytest.fixture
def base(live_server) -> str:
    return live_server.url


@pytest.fixture
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": {"width": 1920, "height": 1080}, "locale": "fr-FR"}


@pytest.fixture
def teacher(transactional_db) -> User:
    return User.objects.create_user("prof", password="mot-de-passe-fictif")


@pytest.fixture
def teacher_page(page: Page, teacher: User, base: str) -> Page:
    """Le tableau : navigateur de l'enseignant, connecté, en 1920x1080."""
    client = Client()
    client.force_login(teacher)
    cookie = client.cookies["sessionid"]
    page.context.add_cookies([{"name": "sessionid", "value": cookie.value, "url": base}])
    return page


@pytest.fixture
def new_phone(browser: Browser, playwright: Playwright, base: str) -> Iterator[Callable[[], Page]]:
    """Un nouveau téléphone (Pixel 7), avec son propre navigateur et ses cookies."""
    contexts: list[BrowserContext] = []

    def make() -> Page:
        context = browser.new_context(**playwright.devices["Pixel 7"], locale="fr-FR")
        contexts.append(context)
        return context.new_page()

    yield make
    for context in contexts:
        context.close()


def identify(phone: Page, base: str, code: str, name: str) -> None:
    """Parcours réel : code de session, choix du nom, confirmation."""
    phone.goto(base + "/")
    phone.get_by_label("Code de session").fill(code)
    phone.get_by_role("button", name="Rejoindre").click()
    phone.get_by_role("link", name=name).click()
    phone.get_by_role("button", name="Oui, c'est moi").click()
