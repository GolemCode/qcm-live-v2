from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import models

from quiz.scoring import Item, parse_scoring

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager


class Question(models.Model):
    SINGLE, MULTIPLE = "single", "multiple"
    KINDS = [(SINGLE, "Choix simple"), (MULTIPLE, "Choix multiple")]

    kind = models.CharField(max_length=8, choices=KINDS)
    text = models.TextField()
    scoring = models.CharField(max_length=200, blank=True)  # directives AMC (BAR-01)
    created_at = models.DateTimeField(auto_now_add=True)

    if TYPE_CHECKING:
        choices: RelatedManager[Choice]

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self) -> str:
        return self.text[:80]

    def frozen(self) -> dict:
        """Copie figée au lancement d'une session (SES-03)."""
        return {
            "text": self.text,
            "kind": self.kind,
            "scoring": self.scoring,
            "choices": [
                {
                    "text": c.text,
                    "correct": c.correct,
                    "points": None if c.points is None else str(c.points),
                }
                for c in self.choices.all()
            ],
        }


class Choice(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="choices")
    position = models.PositiveSmallIntegerField()
    text = models.CharField(max_length=200)
    correct = models.BooleanField(default=False)
    points = models.DecimalField(max_digits=9, decimal_places=3, null=True, blank=True)

    class Meta:
        ordering = ["position"]


class Quiz(models.Model):
    title = models.CharField(max_length=200)
    questions = models.ManyToManyField(Question, through="QuizItem", related_name="quizzes")

    if TYPE_CHECKING:
        items: RelatedManager[QuizItem]

    class Meta:
        ordering = ["title", "pk"]

    def __str__(self) -> str:
        return self.title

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
    )
