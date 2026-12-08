from __future__ import annotations

import random
import secrets
from typing import TYPE_CHECKING

from django.db import IntegrityError, models, transaction
from django.utils import timezone

from live.schedule import Slot, current_slot

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager

WAITING, RUNNING, FINISHED = "waiting", "running", "finished"


class Session(models.Model):
    code = models.CharField(max_length=6, unique=True)
    quiz_title = models.CharField(max_length=200)
    group_name = models.CharField(max_length=100)
    # Contenu figé au lancement (SES-03) : jamais les lignes de la banque ni du groupe.
    questions = (
        models.JSONField()
    )  # [{"text", "kind", "scoring", "choices": [{"text", "correct", "points"}]}]
    students = models.JSONField()  # [{"number", "student_id", "name"}], par n° croissant
    per_group = models.PositiveSmallIntegerField()
    seconds = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)  # jamais décalé

    if TYPE_CHECKING:
        participants: RelatedManager[Participant]

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.code

    @classmethod
    def launch(cls, **fields) -> Session:
        """Crée la session sous un code de 6 chiffres libre (SES-01)."""
        for _ in range(20):
            try:
                with transaction.atomic():
                    return cls.objects.create(code=f"{secrets.randbelow(10**6):06d}", **fields)
            except IntegrityError:
                continue
        raise RuntimeError("Aucun code de session libre.")

    def slot(self) -> Slot | None:
        assert self.started_at is not None
        elapsed = (timezone.now() - self.started_at).total_seconds()
        return current_slot(len(self.questions), self.per_group, self.seconds, elapsed)

    def remaining(self, slot: Slot) -> float:
        assert self.started_at is not None
        return max(0.0, slot.end - (timezone.now() - self.started_at).total_seconds())

    def phase(self) -> str:
        if self.started_at is None:
            return WAITING
        return RUNNING if self.slot() else FINISHED

    def state_label(self) -> str:
        return {WAITING: "en attente", RUNNING: "en cours", FINISHED: "terminée"}[self.phase()]

    def is_finished(self) -> bool:
        return self.phase() == FINISHED

    def student(self, number: int) -> dict | None:
        return next((s for s in self.students if s["number"] == number), None)


def new_seed() -> int:
    return secrets.randbits(31)


class Participant(models.Model):
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="participants")
    number = models.PositiveSmallIntegerField()
    seed = models.PositiveIntegerField(default=new_seed)  # tirage de l'ordre des propositions
    joined_at = models.DateTimeField(auto_now_add=True)

    if TYPE_CHECKING:
        answers: RelatedManager[Answer]

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "number"], name="one_device_per_student")
        ]

    def order(self, index: int, question: dict) -> list[int]:
        """Ordre des propositions de la question `index` sur son téléphone (ETU-05).

        Tiré au hasard pour cet étudiant, mais toujours le même pour cette question ;
        l'ordre de la banque si la question est à ordre fixe (BAN-10).
        """
        order = list(range(len(question["choices"])))
        if not question.get("ordered"):
            random.Random(f"{self.seed}:{index}").shuffle(order)  # noqa: S311 - pas de sécurité
        return order


class Answer(models.Model):
    participant = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name="answers")
    question = models.PositiveSmallIntegerField()  # indice dans la copie figée
    choices = models.JSONField(default=list)  # indices des propositions choisies
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["participant", "question"], name="one_answer")
        ]
