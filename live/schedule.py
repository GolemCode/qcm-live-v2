"""Déroulement d'une session, sans Django : créneaux synchronisés et rotation (DER-01, DER-02,
ETU-06). Tout se calcule à partir du temps écoulé depuis le démarrage : `started_at` n'est
jamais décalé."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Slot:
    first: int  # indice de la première question du groupe
    size: int  # nombre de questions du groupe (le dernier peut en compter moins)
    turn: int  # rang du créneau dans le groupe, de 0 à size - 1
    end: float  # fin du créneau, en secondes depuis le démarrage

    def question_for(self, rank: int) -> int:
        """Question de l'étudiant de rang `rank` : chacun a une autre question du groupe."""
        return self.first + (rank + self.turn) % self.size

    @property
    def questions(self) -> range:
        return range(self.first, self.first + self.size)


def current_slot(n_questions: int, per_group: int, seconds: int, elapsed: float) -> Slot | None:
    """Créneau en cours, ou None une fois le dernier terminé (n créneaux par groupe de n)."""
    if elapsed < 0:
        elapsed = 0.0
    index = int(elapsed // seconds)
    if index >= n_questions:
        return None
    first = index // per_group * per_group
    size = min(per_group, n_questions - first)
    return Slot(first, size, index - first, (index + 1) * seconds)
