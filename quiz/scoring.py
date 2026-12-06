"""Barème d'Auto Multiple Choice (AMC), sans Django : SPEC.md §3.

Une question figée est un `Item` ; une réponse est l'ensemble des indices choisis, l'indice
`len(correct)` désignant « Aucune de ces réponses n'est correcte » (BAN-09).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

DIRECTIVES = ("b", "m", "v", "e", "d", "p", "haut", "mz", "MAX")
BASE = {"b": Decimal(1), "m": Decimal(0), "v": Decimal(0), "e": Decimal(0), "d": Decimal(0)}


class ScoringError(ValueError):
    """Barème refusé ; le message, en français, donne la raison."""


def parse_scoring(text: str) -> dict[str, Decimal]:
    """`b=2,m=-0.5` → {"b": 2, "m": -0.5}. Une partie vide est ignorée, comme dans AMC."""
    directives: dict[str, Decimal] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        name, sep, value = (s.strip() for s in part.partition("="))
        if not sep or name not in DIRECTIVES:
            raise ScoringError(f"Directive inconnue : « {part} ».")
        try:
            number = Decimal(value)
        except InvalidOperation:
            number = None
        if number is None or not number.is_finite() or value.lower() != value or "e" in value:
            raise ScoringError(f"Valeur non numérique : « {part} ».")
        directives[name] = number
    return directives


@dataclass(frozen=True)
class Item:
    multiple: bool
    correct: tuple[bool, ...]
    points: tuple[Decimal | None, ...] = ()  # valeur propre d'une proposition (simple seulement)
    directives: dict[str, Decimal] = field(default_factory=dict)
    none_of_these: bool = False

    @property
    def none_index(self) -> int:
        return len(self.correct)


def score(item: Item, chosen: set[int]) -> Decimal:
    if not chosen:
        return {**BASE, **item.directives}["v"]
    return _multiple(item, chosen) if item.multiple else _single(item, chosen)


def _single(item: Item, chosen: set[int]) -> Decimal:
    k = {**BASE, **item.directives}
    (index,) = chosen
    own = item.points[index] if index < len(item.points) else None
    if own is not None:
        return own
    if item.correct[index]:
        return k.get("mz", k["b"])
    return k["m"]


def _multiple(item: Item, chosen: set[int]) -> Decimal:
    k = {**BASE, **item.directives}
    n = len(item.correct)
    if item.none_index in chosen and len(chosen) > 1:
        return k["e"]
    if k.get("haut"):
        k["d"] = k["haut"] - n
        k.setdefault("p", Decimal(0))
    elif k.get("mz"):
        k["d"] = k["mz"]
        k.setdefault("p", Decimal(0))
        k["b"] = Decimal(0)
        k["m"] = -(abs(k["mz"]) + abs(k["p"]) + 1)
    total = sum(
        (k["b"] if (i in chosen) == item.correct[i] else k["m"] for i in range(n)), Decimal(0)
    )
    total += k["d"]
    return max(total, k["p"]) if "p" in k else total


def max_score(item: Item) -> Decimal:
    if "MAX" in item.directives:
        return item.directives["MAX"]
    best = {i for i, ok in enumerate(item.correct) if ok}
    if not best and item.none_of_these:
        best = {item.none_index}
    if not item.multiple:
        # Une proposition qui porte sa valeur peut rapporter plus qu'une juste.
        return max(score(item, {i}) for i in range(len(item.correct)))
    return score(item, best)
