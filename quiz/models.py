from __future__ import annotations

import unicodedata
from typing import TYPE_CHECKING

from django.db import models
from django.db.models import Case, QuerySet, When

from quiz.scoring import Item, parse_scoring

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager


class Question(models.Model):
    SINGLE, MULTIPLE = "single", "multiple"
    KINDS = [(SINGLE, "Choix simple"), (MULTIPLE, "Choix multiple")]

    kind = models.CharField(max_length=8, choices=KINDS)
    text = models.TextField()
    scoring = models.CharField(max_length=200, blank=True)  # directives AMC (BAR-01)
    none_of_these = models.BooleanField(default=False)  # « Aucune… » en dernier (BAN-09)
    ordered = models.BooleanField(default=False)  # propositions non mélangées (BAN-10)
    created_at = models.DateTimeField(auto_now_add=True)

    if TYPE_CHECKING:
        choices: RelatedManager[Choice]

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self) -> str:
        return self.text[:80]

    def none_is_right(self) -> bool:
        """« Aucune… » est juste si et seulement si aucune autre ne l'est (BAN-09)."""
        return self.none_of_these and not any(c.correct for c in self.choices.all())

    def frozen(self) -> dict:
        """Copie figée au lancement d'une session (SES-03)."""
        return {
            "text": self.text,
            "kind": self.kind,
            "scoring": self.scoring,
            "none_of_these": self.none_of_these,
            "ordered": self.ordered,
            "choices": [
                {
                    "text": c.text,
                    "correct": c.correct,
                    "points": None if c.points is None else str(c.points),
                }
                for c in self.choices.all()
            ],
        }


NONE_OF_THESE = "Aucune de ces réponses n'est correcte"


class Choice(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="choices")
    position = models.PositiveSmallIntegerField()
    text = models.CharField(max_length=200)
    correct = models.BooleanField(default=False)
    points = models.DecimalField(max_digits=9, decimal_places=3, null=True, blank=True)

    class Meta:
        ordering = ["position"]


def title_key(title: str) -> str:
    """Clé de tri d'un titre, sans majuscules ni accents (BAN-14)."""
    text = unicodedata.normalize("NFKD", title.casefold())
    return "".join(c for c in text if not unicodedata.combining(c))


class Quiz(models.Model):
    title = models.CharField(max_length=200)
    questions = models.ManyToManyField(Question, through="QuizItem", related_name="quizzes")

    if TYPE_CHECKING:
        items: RelatedManager[QuizItem]

    class Meta:
        ordering = ["title", "pk"]

    def __str__(self) -> str:
        return self.title

    @staticmethod
    def by_title(quizzes: QuerySet[Quiz]) -> QuerySet[Quiz]:
        """Les QCM triés par titre, sans majuscules ni accents (BAN-14)."""
        rows = sorted(quizzes.values_list("title", "pk"), key=lambda r: (title_key(r[0]), r[1]))
        rank = [When(pk=pk, then=i) for i, (_, pk) in enumerate(rows)]
        return quizzes.order_by(Case(*rank, default=len(rows)), "pk")

    def ordered_questions(self) -> list[Question]:
        items = self.items.select_related("question").prefetch_related("question__choices")
        return [item.question for item in items.order_by("position")]


class QuizItem(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="items")
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    position = models.PositiveIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["quiz", "question"], name="unique_item")]


def item_of(frozen: dict) -> Item:
    """Question figée (JSON de la session) → barème calculable."""
    from decimal import Decimal

    choices = frozen["choices"]
    return Item(
        multiple=frozen["kind"] == Question.MULTIPLE,
        correct=tuple(c["correct"] for c in choices),
        points=tuple(None if c["points"] is None else Decimal(c["points"]) for c in choices),
        directives=parse_scoring(frozen["scoring"]),
        none_of_these=frozen.get("none_of_these", False),
    )
