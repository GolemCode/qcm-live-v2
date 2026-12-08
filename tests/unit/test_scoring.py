from decimal import Decimal as D

import pytest

from quiz.scoring import Item, ScoringError, max_score, parse_scoring, score


def single(directives="", points=()):
    return Item(False, (True, False, False), points, parse_scoring(directives))


def multiple(directives="", correct=(True, True, False, False), none=False):
    return Item(True, correct, (), parse_scoring(directives), none)


def test_parse_ignores_empty_parts_and_spaces():
    assert parse_scoring(" b=2, m=-0.5,,") == {"b": D(2), "m": D("-0.5")}


@pytest.mark.parametrize("text", ["x=1", "b", "b=1+1", "b=nan", "b=1e3", "formula=2", "b=inf"])
def test_parse_refuses_unknown_or_computed(text):
    with pytest.raises(ScoringError):
        parse_scoring(text)


@pytest.mark.parametrize("value", ["1_0", "٣", "２", "1_000.5", "١.٥", ".5x", "+-1"])
def test_parse_refuses_values_that_are_not_plain_decimal_numbers(value):
    with pytest.raises(ScoringError, match="Valeur non numérique"):
        parse_scoring(f"b={value}")


@pytest.mark.parametrize(
    ("value", "number"), [("10", "10"), ("-0.5", "-0.5"), ("+2", "2"), (".5", "0.5")]
)
def test_parse_accepts_plain_decimal_numbers(value, number):
    assert parse_scoring(f"b={value}") == {"b": D(number)}


def test_single_default():
    item = single()
    assert (score(item, {0}), score(item, {1}), score(item, set())) == (1, 0, 0)
    assert max_score(item) == 1


def test_single_directives_and_mz():
    assert score(single("b=2,m=-1,v=-0.5"), {1}) == -1
    assert score(single("b=2,m=-1,v=-0.5"), set()) == D("-0.5")
    assert score(single("mz=3"), {0}) == 3


def test_single_choice_points_win_and_count_in_max():
    item = single(points=(None, D(5), D(-2)))
    assert score(item, {1}) == 5 and score(item, {2}) == -2 and score(item, {0}) == 1
    assert max_score(item) == 5


def test_multiple_default_one_per_box():
    item = multiple()
    assert score(item, {0, 1}) == 4
    assert score(item, {0}) == 3
    assert score(item, {2, 3}) == 0
    assert score(item, set()) == 0
    assert max_score(item) == 4


def test_multiple_haut():
    item = multiple("haut=2")
    assert score(item, {0, 1}) == 2
    assert score(item, {0}) == 1
    assert score(item, {2}) == 0  # trois cases mal traitées : bornée à p = 0
    assert max_score(item) == 2


def test_multiple_mz_all_or_floor():
    item = multiple("mz=3")
    assert score(item, {0, 1}) == 3
    assert score(item, {0}) == 0
    assert score(multiple("mz=3,p=-1"), {0}) == -1


def test_floor_p_does_not_bound_v():
    assert score(multiple("p=0,v=-2"), set()) == -2
    assert score(multiple("m=-1,p=-1"), {2, 3}) == -1


def test_none_of_these():
    item = multiple(correct=(False, False, False), none=True)
    assert score(item, {3}) == 3
    assert max_score(item) == 3
    assert score(multiple(none=True), {4}) == 2  # justes non cochées : mal traitées
    assert score(multiple("e=-5", none=True), {0, 4}) == -5


def test_max_directive():
    assert max_score(multiple("MAX=10")) == 10
