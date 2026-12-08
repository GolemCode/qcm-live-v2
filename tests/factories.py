"""Préconditions des tests. Une création testée en tant que telle passe par l'interface."""

from __future__ import annotations

from live.forms import LaunchForm
from live.models import Session
from quiz.models import Choice, Question, Quiz, QuizItem
from roster.models import Group, Student


def question(
    text: str,
    choices: list[tuple[str, bool]],
    *,
    multiple=False,
    scoring="",
    none_of_these=False,
    ordered=False,
) -> Question:
    q = Question.objects.create(
        text=text,
        kind=Question.MULTIPLE if multiple else Question.SINGLE,
        scoring=scoring,
        none_of_these=none_of_these,
        ordered=ordered,
    )
    for i, (label, ok) in enumerate(choices):
        Choice.objects.create(question=q, position=i, text=label, correct=ok)
    return q


def quiz(title: str, questions: list[Question]) -> Quiz:
    qz = Quiz.objects.create(title=title)
    for i, q in enumerate(questions):
        QuizItem.objects.create(quiz=qz, question=q, position=i)
    return qz


def group(name: str, names: list[str]) -> Group:
    g = Group.objects.create(name=name)
    for i, n in enumerate(names, 1):
        Student.objects.create(group=g, number=i, student_id=f"2100{i:04d}", name=n)
    return g


def session(qz: Quiz, g: Group, *, per_group=4, seconds=30) -> Session:
    form = LaunchForm({"quiz": qz.pk, "group": g.pk, "per_group": per_group, "seconds": seconds})
    assert form.is_valid(), form.errors
    return form.save()


def numbered_quiz(n: int, *, multiple_at=()) -> Quiz:
    """n questions « Énoncé k », propositions « Réponse k.a » (juste) et « Réponse k.b ».

    À ordre fixe (BAN-10) : les tests qui s'en servent désignent une proposition par sa place.
    """
    questions = [
        question(
            f"Énoncé {k}",
            [(f"Réponse {k}.a", True), (f"Réponse {k}.b", k in multiple_at)],
            multiple=k in multiple_at,
            ordered=True,
        )
        for k in range(1, n + 1)
    ]
    return quiz("QCM d'essai", questions)
