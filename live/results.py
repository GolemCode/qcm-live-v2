"""Notes d'une session terminée (RES-01), calculées sur la copie figée."""

from __future__ import annotations

from decimal import Decimal

from live.models import Session
from quiz.models import item_of
from quiz.scoring import max_score, score


def french(number: Decimal) -> str:
    """1,75 ; 3 ; -0,5 : virgule décimale, sans zéro inutile."""
    text = f"{number.normalize():f}"
    return text.replace(".", ",")


def results(session: Session) -> tuple[list[dict], Decimal]:
    items = [item_of(q) for q in session.questions]
    total_max = sum((max_score(i) for i in items), Decimal(0))
    answers: dict[int, dict[int, set[int]]] = {}
    for p in session.participants.prefetch_related("answers"):
        answers[p.number] = {a.question: set(a.choices) for a in p.answers.all()}
    rows = []
    for student in session.students:
        given = answers.get(student["number"])
        note = None
        if given is not None:
            note = sum(
                (score(item, given.get(i, set())) for i, item in enumerate(items)), Decimal(0)
            )
        rows.append({**student, "note": note})
    return rows, total_max
