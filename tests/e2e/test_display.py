"""Lisibilité du tableau et des téléphones : mention des questions multiples, formes, couleurs."""

import re

import pytest
from playwright.sync_api import Page, expect

from live.models import Session
from tests import factories
from tests.e2e.conftest import identify

pytestmark = pytest.mark.django_db(transaction=True)

SHAPES = {1: "●", 2: "▲", 3: "■", 4: "◆", 5: "★", 6: "✚"}
PALETTE = {
    1: (0xF0, 0xE4, 0x42),
    2: (0x00, 0x72, 0xB2),
    3: (0x00, 0x9E, 0x73),
    4: (0x56, 0xB4, 0xE9),
    5: (0xCC, 0x79, 0xA7),
    6: (0xE6, 0x9F, 0x00),
}
NAMES = [f"ÉTUDIANT{k} Fictif" for k in range(1, 7)]

# Pour chaque élément visible portant du texte : sa couleur et le fond effectif derrière lui.
TEXT_COLORS = """root => {
  const out = [];
  const background = (el) => {
    for (; el; el = el.parentElement) {
      const bg = getComputedStyle(el).backgroundColor;
      if (!/^rgba\\(.*, 0\\)$/.test(bg) && bg !== "transparent") return bg;
    }
    return "rgb(255, 255, 255)";
  };
  for (const el of [root, ...root.querySelectorAll("*")]) {
    const own = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (own && el.checkVisibility()) {
      out.push([el.textContent.trim(), getComputedStyle(el).color, background(el)]);
    }
  }
  return out;
}"""


def rgb(css: str) -> tuple[int, ...]:
    return tuple(int(v) for v in re.findall(r"\d+", css)[:3])


def luminance(color: tuple[int, ...]) -> float:
    def channel(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in color)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: tuple[int, ...], b: tuple[int, ...]) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def assert_readable(page: Page, selector: str) -> int:
    """Tout texte affiché sur une couleur a un contraste d'au moins 4,5:1 ; renvoie leur nombre."""
    checked = 0
    for element in page.locator(selector).all():
        for text, color, background in element.evaluate(TEXT_COLORS):
            ratio = contrast(rgb(color), rgb(background))
            assert ratio >= 4.5, f"« {text} » : {color} sur {background}, contraste {ratio:.2f}"
            checked += 1
    return checked


def start(board: Page, base: str, session: Session) -> None:
    board.goto(f"{base}/enseignant/sessions/{session.code}/")
    board.get_by_role("button", name="Démarrer").click()


@pytest.mark.spec("AFF-02")
def test_multiple_question_has_mention_under_statement(teacher_page: Page, base):
    qz = factories.numbered_quiz(2, multiple_at={2})
    session = factories.session(qz, factories.group("L1 Sciences", NAMES[:1]), per_group=2)
    start(teacher_page, base, session)
    questions = teacher_page.locator("#questions li")
    expect(questions).to_have_count(2)
    expect(questions.nth(0)).not_to_contain_text("Plusieurs réponses possibles")
    multiple = questions.nth(1)
    expect(multiple).to_contain_text("Plusieurs réponses possibles")
    statement = multiple.locator(".statement").bounding_box()
    mention = multiple.get_by_text("Plusieurs réponses possibles").bounding_box()
    assert statement and mention
    assert mention["y"] >= statement["y"] + statement["height"]  # sous l'énoncé


@pytest.fixture
def six(teacher) -> Session:
    """Six questions affichées ensemble, six étudiants : chaque couleur sur un téléphone."""
    qz = factories.numbered_quiz(6, multiple_at={3})
    return factories.session(qz, factories.group("L1 Sciences", NAMES), per_group=6, seconds=60)


@pytest.mark.spec("AFF-03")
@pytest.mark.spec("AFF-04")
def test_each_color_has_its_shape_palette_and_readable_text(
    teacher_page: Page, six: Session, new_phone, base
):
    phones = []
    for name in NAMES:
        phone = new_phone()
        identify(phone, base, six.code, name)
        phones.append(phone)
    board = teacher_page
    start(board, base, six)
    questions = board.locator("#questions li")
    expect(questions).to_have_count(6)
    for color in range(1, 7):
        li = questions.nth(color - 1)
        expect(li.locator(".number")).to_have_text(str(color))
        expect(li.locator(".shape")).to_have_text(SHAPES[color])
        expect(li.locator(".shape")).to_be_visible()
        background = li.evaluate("el => getComputedStyle(el).backgroundColor")
        assert rgb(background) == PALETTE[color], (color, background)
    assert assert_readable(board, "#questions li") >= 13  # 6 numéros, 6 énoncés, 1 mention

    seen = set()
    for phone in phones:
        expect(phone.locator("#choices button").first).to_be_visible()
        color = int(phone.locator("body").get_attribute("data-color") or 0)
        seen.add(color)
        expect(phone.locator("#color")).to_have_text(f"Couleur {color}")
        expect(phone.locator("#shape")).to_have_text(SHAPES[color])
        expect(phone.locator("#shape")).to_be_visible()
        expect(phone.locator("main")).not_to_contain_text(
            re.compile("[" + "".join(s for c, s in SHAPES.items() if c != color) + "]")
        )
        background = phone.locator("main").evaluate("el => getComputedStyle(el).backgroundColor")
        assert rgb(background) == PALETTE[color], (color, background)
        assert assert_readable(phone, "main") >= 3  # forme, couleur, temps restant
    assert seen == set(range(1, 7))
